"""Replay a native movie OPEN, AVC delivery and STOP with a local file endpoint."""

import argparse
from contextlib import ExitStack
import errno
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from analyze_frame_producer import ARG, BASE, load_master
from avc_output_source import publish_output
from check_avc_output import Flow, arm_stop, counts, encode, resume_outer, session, vectors
from check_movie_jpeg_consumer import FileTasks
from movie_extent_probe import extent_probe
from movie_file_backend import DiskTasks
from movie_jpeg_consumer import SITES
from movie_mode2_upper import Mode2Movie
from movie_mode2_work import Mode2Work, SLOT
from movie_mux_worker import MUX_STATE, MovieMuxWorker
from movie_tail_inventory import FirstRecordOwner
from trace_card_wait import select_task
from trace_iip_completion import wait_state
from trace_mipu_wait import R0, R1, R4, R5, SET, SP, WAIT, code_hooks, registers, watch_writes, word
from verify_movie_file import boxes, inspect, verify

TRACE = Path(__file__).resolve().parents[1] / 'docs/experiments/movie-file-trace.json'
LIMIT = 0x4000000
ALIGNMENT = 0x20000  # modeled active media slot, not the size of a supplied header


class FileFlow(Flow):
    def queue_return(self, cpu, pc, width, unused):
        # One real input receipt for mode 2, not the source of the 15 encoded units.
        if self.pending and self.pending[4] == 'input' and cpu.reg_read(R0) == 1:
            assert counts(self.t, self.pending[0]) == ([0, 0], [])
            self.pending = None
            self.add('inlet retire', result=1)
            return
        super().queue_return(cpu, pc, width, unused)


class Recording(Mode2Movie):
    def finish_outer_teardown(self, inventory):
        # The lifecycle notices have already retired the queued descriptor.
        s, t = self.service, self.trace
        assert wait_state(t, self.flags, s.waits[0])['state'] == 1
        resume_outer(s)
        assert wait_state(t, self.flags, s.waits[2])['bits'] == 8
        snapshot = inventory(t, self.build, s.ring)
        assert not snapshot['inlet'] and not snapshot['ring']['entries']
        return snapshot

    def writer_phase4(self, alarm):
        mux, s, t = self.mux, self.service, self.trace
        if not self.flags.bits(mux.reply) & 2:
            return super().writer_phase4(alarm)
        # A previous sample error may already have posted ACK 2. Execute
        # the kernel's immediate WAIT return rather than waking the waiter.
        start = len(self.flags.calls)
        assert wait_state(t, self.flags, s.waits[2])['state'] == 1
        select_task(t, s.wait, s.tasks[2])
        t.cpu.context_restore(s.contexts[2])
        t.advance(s.wait.restore_wait, s.wait.parked)
        assert self.operations(start) == [(SET, mux.handle, 2), (WAIT, mux.reply, 2)]
        assert t.unpack(self.tcb + 0x2b, 'B') == (1,) and word(t, t.cpu.reg_read(SP)) == 0
        t.advance(s.wait.parked, s.wait.parked + 4)
        t.advance(s.wait.parked + 4, s.wait.parked)
        s.park(2, self.handle, self.mask, 0x21)
        assert self.higher.pending() == 4
        self.log('writer ACK 2 already pending', operations=self.operations(start),
                 writer_error=word(t, MUX_STATE + 0x18))
        mux.run_ready()
        return dict(early=True)


class Dispatch:
    """Resume FS only on actual posts; preserve both success and error replies."""

    def run_ready(self):
        super().run_ready()
        t, flags = self.service.trace, self.service.flags
        while self.wait['mask'] in (0x20000, 0x80000):
            mask = self.wait['mask']
            assert wait_state(t, flags, self.fs_wait)['state'] == 1
            pattern = word(t, self.fs_wait['pattern_output'])
            assert pattern == {0x20000: 8, 0x80000: 0x20}[mask]
            fs = word(t, 0xc1811550)
            slot = fs + 0x478
            req = fs + (0x114 if pattern == 8 else 0x14c)
            args = t.unpack(req, 'I' if pattern == 8 else '5I')
            assert args[0] & 0xffff == 1
            self.rows.append(dict(event='FS ready', bits=pattern, wait=mask, request=req, words=args,
                                  descriptor=word(t, slot), container=word(t, slot + 0x2c)))
            replies = []

            def reply(cpu, pc, width, unused):
                message, address = registers(cpu, R0, R1)
                pair = t.unpack(address, '2I')
                replies.append(message)
                self.rows.append(dict(event='FS callback', pc=pc, message=message, words=pair,
                                      errors=t.unpack(slot + 0x20, '2I')))

            with code_hooks(t, {self.s.fs_bind - 0x8e: reply}):
                self.run_fs()
            assert replies == [0x43060004 if pattern == 8 else 0x43060006]
            wake = wait_state(t, flags, self.wait)
            assert wake['state'] == 1 and wake['bits'] & mask
            self.rows.append(dict(event='FS reply ready', bits=wake['bits'], mask=mask))
            super().run_ready()


class Unbound(FileTasks):
    # Keep FileTasks.open's exact negative control, not the JPEG-only scheduler.
    run_ready = MovieMuxWorker.run_ready


class Disabled(Dispatch, Unbound):
    pass


class Live(Dispatch, DiskTasks):
    def open(self):
        t = self.service.trace
        low, client = {'C1.62': (0x1053463e, 0x10535e90),
                       'C1.70': (0x105380fa, 0x1053994c)}[self.build]
        create = self.s.fs_constructor - 0x358
        markers = {low: 'open path', client + 0x12: 'open raw', create: 'create container',
                   create + 4: 'created container', self.s.fs_bind - 0x8e: 'open callback'}
        seen = []

        def capture(cpu, pc, width, unused):
            x, y = registers(cpu, R0, R1)
            row = dict(event=markers[pc], pc=pc)
            seen.append(pc)
            if pc == low:
                row.update(name_ptr=x, mode=y)
            elif pc == client + 0x12:
                row.update(result=x)
            elif pc == create:
                assert x == word(t, self.slot) and not word(t, self.slot + 0x2c)
                row.update(handle=x, workspace=y)
            elif pc == create + 4:
                assert x == 0 and word(t, self.slot + 0x2c)
                row.update(result=x, container=word(t, self.slot + 0x2c))
            else:
                pair = t.unpack(y, '2I')
                assert (x, pair) == (0x43060001, (1, 0))
                row.update(message=x, words=pair)
            self.rows.append(row)

        with code_hooks(t, dict.fromkeys(markers, capture)):
            result = super().open()
        assert seen == list(markers)
        return result


def deliver(flow, alarm, movie):
    s, t, mux = flow.service, flow.t, flow.mux

    def ready(wait):
        return wait_state(t, s.flags, wait)['state'] == 1

    state = arm_stop(s, alarm, movie)
    with flow.watch():
        flow.add('STOP armed', **state)
        source = publish_output(s, flow.build, payloads=flow.units, case='main')
        tick = None
        for _ in range(16):
            if ready(s.waits[0]):
                resume_outer(s)
            elif ready(s.waits[1]):
                assert s.resume_to_park(1) == (*s.loops[1][1:3], 0x21)
            elif ready(mux.wait):
                mux.run_ready()
            elif ready(mux.fs_wait):
                mux.run_fs()
            elif tick is None:
                tick = mux.tick(alarm)
                flow.add('cyclic IRQ', tick=tick)
            else:
                break
        else:
            raise AssertionError('tasks did not repark')
        assert tick < state['deadline'] and alarm.snapshot()['armed'] == 1
        assert flow.misses == 14 and flow.notices == [0x420c0002] * 15 + [0x420c0003]
        assert source['source_releases'] == source['retire_notices'] == 15
        assert counts(t, flow.q) == ([0, 0], []) and counts(t, flow.w) == ([0, 0, 0], [])
        assert word(t, flow.busy) == 0
        flow.snapshot('after sample reply')
    return source


def finish(movie, alarm):
    s, t = movie.service, movie.trace
    outer, inner = s.loops
    deadline = alarm.deadline()
    assert alarm.dispatch_at(deadline)
    assert s.resume_to_park(1) == (inner[1], inner[2], 0x21)
    assert s.resume_to_park(0) == (outer[1], outer[2], 0x21)
    return finish_after_avc(movie, alarm, deadline)


def finish_after_avc(movie, alarm, deadline=None):
    """Same caller continuation after the timeout or a real device END reply."""
    s, t = movie.service, movie.trace
    assert wait_state(t, s.flags, s.waits[2])['bits'] == 4
    select_task(t, s.wait, s.tasks[2])
    t.cpu.context_restore(s.contexts[2])
    t.advance(s.wait.restore_wait, alarm.s.delay_park)
    context = t.cpu.context_save()
    wake = t.unpack(s.tasks[2] + 0x60, 'Q')[0]
    t.on_irq_stack(s.wait.unlock, s.wait.lock, thumb=False)
    assert not alarm.dispatch_at(wake)
    select_task(t, s.wait, s.tasks[2])
    t.cpu.context_restore(context)
    movie.log('STOP alarm and delayed resume' if deadline is not None else 'END and delayed resume',
              deadline=deadline, wake=wake)
    movie.finish_stop(alarm.s.delay_resume)
    movie.reach_work()
    work = movie.work.run_ready(alarm)
    assert work['result'] == 1
    upper = movie.finish_upper(alarm, work['result'])
    assert movie.movie_posts() == [2, 4, 8, 4, 0x10]
    return dict(movie_posts=movie.movie_posts(), upper_state=upper['higher_idle']['higher_state'],
                phase10=upper['closed']['phase10_output'], writer_error=word(t, MUX_STATE + 0x18))


def finalization(flow):
    s, mux = SITES[flow.build], flow.mux
    change = s.fs_close + 0x9a
    align = {'C1.62': 0x10537138, 'C1.70': 0x1053abf4}[flow.build]
    events = {mux.s.close_return: 'first FS submit', mux.s.close_return + 0x46: 'first FS status',
              s.writer4 + 0x26: 'final FS submit', s.writer4 + 0x48: 'final FS status',
              s.fs_close: 'final FS handler', s.udta: 'udta', s.fs_close + 0x74: 'udta result',
              s.fs_close + 0x90: 'media size result', change: 'switch request',
              change + 4: 'switch result', s.finalize: 'finalizer', align: 'header alignment',
              s.fs_close + 0xc2: 'finalizer result', s.fs_close + 0xfa: 'descriptor close result'}

    def capture(cpu, pc, width, unused):
        x, y = registers(cpu, R0, R1)
        info = {}
        if pc == align:
            info.update(before_padding=cpu.reg_read(R5), context=cpu.reg_read(R4))
        if pc == change + 4:
            info.update(handles=flow.t.unpack(flow.slot, '2I'))
        flow.add(events[pc], pc=pc, r0=x, r1=y, writer_error=word(flow.t, MUX_STATE + 0x18), **info)

    return code_hooks(flow.t, dict.fromkeys(events, capture))


def execute(data, build, units, case, path):
    rows = []
    with ExitStack() as stack:
        def files(service, version, timeline, variant):
            if case == 'disabled':
                return Disabled(service, version, timeline, variant)
            disk = Live(service, version, timeline, path, fail=case == 'write_error',
                        split=case != 'no_switch')
            stack.callback(disk.cleanup)
            return disk

        s, alarm, mux, movie = stack.enter_context(session(
            data, build, rows, LIMIT, event_capacity=40, media_alignment=ALIGNMENT, file_tasks=files,
            movie_task=lambda service, version: Recording(service, version, rows)))
        t = s.trace
        movie.mux = mux
        movie.owner = FirstRecordOwner(s, build, subscribe=True)
        movie.work = Mode2Work(s, build, rows)
        flow = FileFlow(s, mux, build, units, container=case != 'disabled')
        flow.rows = rows
        if case != 'disabled':
            container = word(t, flow.slot + 0x2c)
            assert word(t, flow.slot + 0x50) == word(t, container + 0x4d4) == ALIGNMENT
        stack.enter_context(movie.owner.observe())
        stack.enter_context(movie.work.observe(allow_output=True))
        stack.enter_context(movie.observe())
        stack.enter_context(finalization(flow))
        changes = stack.enter_context(watch_writes(t, [(MUX_STATE + 0x18, 4)]))
        arg = ARG + 0xd00
        t.put(arg, '3I', SLOT + 0x18, 1, 0)
        t.run(t.s.submit, arg)
        assert counts(t, s.encoder.queue)[0] == [1, 0]
        source = deliver(flow, alarm, movie)
        outcome = finish(movie, alarm)
        mux.check_empty(t)
        if case != 'disabled':
            assert mux.fd is mux.media_fd is mux.prefix is None
        else:
            assert not path.exists()
    return dict(source=source, stop=outcome, latch_changes=changes, timeline=rows)


def validate(run, case, path, units):
    rows = run['timeline']

    def values(event, key):
        return [r[key] for r in rows if r['event'] == event]

    def entry(event):
        row, = [r for r in rows if r['event'] == event]
        return row

    disabled = case == 'disabled'
    error = case == 'write_error'
    assert run['source']['members'] == 15 and run['source']['input_total_bytes'] == 486232
    assert values('output enqueue', 'result') == values('writer enqueue', 'result') == [1]
    assert values('budget', 'limit') == [LIMIT] and values('budget', 'total') == [52915308]
    assert values('FS admission', 'result') == values('credit store', 'remaining') == [0]
    assert values('FS callback', 'message') == [0x43060002, 0x43060004, 0x43060006]
    sample, drain, final = [r for r in rows if r['event'] == 'FS callback']
    assert sample['fields'] == ((1, 0, 0, 2, 0) if disabled else (1, 0, 0, 0, 15))
    assert drain['words'] == (1, 2 if disabled else 4 if error else 0)
    assert final['words'] == (1, int(disabled or error))
    assert values('first FS status', 'r0') == [drain['words'][1]]
    assert values('final FS status', 'r0') == [final['words'][1]]
    assert values('sample result', 'result') == ([3] if disabled else [0] * 15)
    assert values('media size result', 'r0') == [3 if disabled else 5 if error else 0]
    assert values('finalizer result', 'r0') == [3 if disabled else 0]
    assert values('higher handles', 'bits') == [0x20, 0x40, 0x80]
    assert run['stop']['writer_error'] == run['stop']['phase10'] == int(disabled or error)
    assert [w[-1] for w in run['latch_changes']] == ([1] if disabled or error else [])
    assert [n for _, n in entry('work_callback')['views']] == [0] * 4
    if disabled:
        assert values('open raw', 'result') == [0xffffffff]
        assert values('container sample', 'context') == [0] and not path.exists()
        return
    assert entry('file opening')['container'] == entry('finalizer')['r0'] == 0x93000800
    assert values('container sample', 'record') == entry('sample request')['records']
    transfers = [(r['src'], r['dst'], r['length']) for r in rows if r['event'] == 'modeled DMA copy']
    assert transfers[:15] == [(a, 0xa0000008 + i * n, n)
                               for i, (a, n, *_) in enumerate(entry('sample request')['records'])]
    assert values('descriptor close result', 'r0') == [1]
    assert values('close', 'result') == [0]
    split = case != 'no_switch'
    assert values('switch result', 'r0') == [int(split)]
    handle = entry('open')['result']
    assert entry('switch result')['handles'] == (handle, handle)
    assert values('split', 'result') == ([handle] if split else [])
    assert values('flush', 'boundary') == (['switch', 'close'] if split else [])
    assert all(r['host_only'] and r['result'] == 0 for r in rows if r['event'] == 'flush')
    assert values('extent join', 'actual') == ([0 if error else 486218] if split else [])
    writes = [r for r in rows if r['event'] == 'write']
    assert rows.index(entry('credit store')) < rows.index(writes[0]) < rows.index(drain)
    assert writes[0]['requested'] == 486218 and writes[0]['guest_ptr'] == 0xa0000000
    failed = [r for r in writes if r['actual'] != r['requested'] or r['result']]
    payload = path.read_bytes()
    if error:
        assert failed == [writes[0]] and failed[0]['errno'] == errno.EBADF
        assert failed[0]['actual'] == 0 and failed[0]['result'] == -1
    else:
        assert not failed
    if not split:
        assert len(payload) == writes[0]['actual']
        assert writes[-1]['position'] == 0 and writes[-1]['extent'] == 'media'
        assert writes[-1]['sha256'] == sha256(payload[:ALIGNMENT]).hexdigest()
        assert payload[ALIGNMENT + 4:ALIGNMENT + 8] != b'mdat'
    if case != 'main':
        try:
            inspect(payload, units)
        except AssertionError:
            run['rejected_file'] = dict(bytes=len(payload), sha256=sha256(payload).hexdigest())
        else:
            raise AssertionError('negative control produced a verified movie')
        return
    info = verify(path, units)
    assert [b.kind for b in boxes(payload)] == ['ftyp', 'moov', 'free', 'mdat']
    first = info['samples'][0]['pos']
    assert first - 8 == ALIGNMENT and entry('header alignment')['r0'] == ALIGNMENT
    assert entry('extent join')['position'] == first - 8
    assert values('write', 'extent') == ['media', 'media', 'prefix']
    assert values('seek', 'position') == values('write', 'position') == [0, 0, 0]
    assert [w['actual'] for w in writes] == [486218, 8, first - 8]
    # Compare each write with the independently parsed file, including the
    # provisional zero-size mdat header later patched by the guest.
    for row, data in zip(writes, (bytes(4) + payload[first - 4:], payload[first - 8:first], payload[:first - 8])):
        assert row['sha256'] == sha256(data).hexdigest()
    assert entry('sample request')['sha256'] == sha256(payload[first:]).hexdigest()
    run['verified_file'] = info


def replay(data, build, directory):
    units = vectors()
    runs = {}
    for case in ('main', 'disabled', 'write_error', 'no_switch'):
        path = directory / (case + '.MOV')
        run = execute(data, build, units, case, path)
        validate(run, case, path, units)
        if case != 'main':
            assert run.pop('source') == runs['main']['source']
            if case in ('no_switch', 'write_error'):
                positive = (directory / 'main.MOV').read_bytes()
                # With no switch the last write targets the original extent at
                # offset zero. With EBADF, the only surviving extent is the prefix.
                expected = positive[:ALIGNMENT]
                if case == 'no_switch':
                    expected += positive[2 * ALIGNMENT:]
                assert path.read_bytes() == expected
            # Keep ordered control evidence without duplicating the input tables.
            run['timeline'] = [r for r in run['timeline'] if r['event'] in {
                'open raw', 'backend missing', 'open callback', 'open', 'file opening',
                'FS waits for drain', 'buffer worker ready',
                'after sample reply', 'FS callback', 'first FS status', 'final FS status',
                'FS ready', 'switch request', 'switch result', 'header alignment',
                'media size result', 'finalizer result', 'descriptor close result',
                'seek', 'write', 'split', 'flush', 'extent join', 'close', 'higher handles', 'movie ACK 0x10',
                'writer ACK 2 already pending', 'writer ACK 2', 'credit store'}]
        runs[case] = run
    lower = extent_probe(data, build, ALIGNMENT)
    return encode(dict(build=build, master_sha256=sha256(data).hexdigest(), load_base=BASE,
                       separate_extent_probe=lower,
                       status='PASS', budget=LIMIT, media_alignment=ALIGNMENT,
                       fixture='check_avc_output.vectors; 15 synthetic Annex B IDRs, not encoded Y/C',
                       annex_b_sha256=sha256(b''.join(units)).hexdigest(), runs=runs))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=SITES)
    parser.add_argument('master', type=Path)
    parser.add_argument('--output', type=Path, help='keep the verified local MOV at this path')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--check-trace', action='store_true')
    modes.add_argument('--trace', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with assertions enabled')
    data = load_master(args.master, args.build)
    if args.output:
        args.output.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=args.output.parent if args.output else None) as temp:
        result = replay(data, args.build, Path(temp))
        if args.check_trace and result != json.loads(TRACE.read_text())[args.build]:
            raise SystemExit(f'{args.build}: inspect --trace before changing the reference')
        if args.output:
            source = Path(temp) / 'main.MOV'
            try:
                os.link(source, args.output)
            except FileExistsError:
                if args.output.is_symlink() or source.read_bytes() != args.output.read_bytes():
                    parser.error('output already exists and differs; use a new path')
    if args.trace:
        print(json.dumps(result, indent=2))
    else:
        print(f"{args.build} PASS: {result['runs']['main']['verified_file']['sha256']}, "
              "15 matching samples and decoded pictures; controls passed")


if __name__ == '__main__':
    main()
