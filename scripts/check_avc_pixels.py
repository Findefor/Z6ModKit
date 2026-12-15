"""Follow native Full HD submissions through the pinned H.264 core and movie writer."""

import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory

from unicorn import UC_HOOK_MEM_READ

from analyze_frame_producer import BASE, load_master
from avc_output_source import SITES, START_CODE, _map_span
from avc_pixel_model import MODEL_SHA256, Model, library
from avc_pixel_planes import CHROMA, Planes, addresses, digest, luma
from avc_pixel_request import DRIVER_FLAG, PixelRequests, descriptor_bytes
from check_avc_output import counts, encode, resume_outer, session
from check_movie_file import (ALIGNMENT, LIMIT, FileFlow, Live, Recording, finalization,
                              finish_after_avc)
from movie_mode2_work import Mode2Work, SLOT
from movie_mux_worker import MUX_STATE
from movie_tail_inventory import FirstRecordOwner
from trace_avc_service import CONTROLLER
from trace_iip_completion import wait_state
from trace_mipu_wait import LR, R0, R1, R2, code_hooks, registers, return_from_service, word
from verify_movie_file import verify

TRACE = Path(__file__).resolve().parents[1] / 'docs/experiments/avc-pixel-trace.json'
PRESET = (1, 5, 0)
COUNT = 60
ROM = {'C1.62': (0x105204c6, 0x1091ac94), 'C1.70': (0x10523e22, 0x1091d814)}


class PixelFlow(FileFlow):
    group_size = COUNT

    def check_samples(self, info):
        """Check converted bytes in place before the native FS service sees them."""
        sps, ns, pps, np = info['parameters']
        read = self.t.cpu.mem_read
        assert (sps, pps) == (0x93000000, 0x93000400)
        assert [bytes(read(sps, ns)), bytes(read(pps, np))] == self.units[0].split(START_CODE)[2:4]
        assert len(self.table) == len(self.converted) == COUNT
        converted = []
        for i, (address, size, _, _, second, extra) in enumerate(self.table):
            assert (address, size, second, extra) == self.converted[i]
            assert not extra and address == self.spans[i][0] + (ns + np + 8 if not i else 0)
            parts = self.units[i].split(START_CODE)
            sample = b''.join(len(nal).to_bytes(4, 'big') + nal for nal in (parts[1], parts[-1]))
            assert size == len(sample) and read(address, size) == sample
            converted.append(sample)
        info['sha256'] = digest(b''.join(converted))


def observe_results(stack, p, planes):
    """Compare native type-4 objects to the records still in the device ring."""
    t, sites = p.t, SITES[p.build]
    ring = sites.result_ring
    _map_span(t, ring, 8 + 0xc4 * COUNT)
    _map_span(t, ring + 0x89d8, 0x2df4 + 0x3f0)
    callbacks, released, reads = [], [], set()

    def ring_read(cpu, access, addr, size, value, unused):
        reads.update(range(addr, addr + size))

    def capture(cpu, pc, width, unused):
        x, y = registers(cpu, R0, R1)
        if pc == sites.release:
            assert x == callbacks[-1]['source']
            released.append(x)
            return
        if t.unpack(y, 'B') != (4,):
            return
        k = len(callbacks)
        assert x == word(t, CONTROLLER + 0x34) and word(t, x + 4) == pc | 1
        source = word(t, y + 4)
        assert t.unpack(source - 4, 'B') == (1,)
        n = word(t, source)
        items = [t.unpack(source + 4 + j * 12, 'B3xII') for j in range(n)]
        assert items == planes.records[k], (k, items, planes.records[k])
        assert t.unpack(ring, '2I') == (k, k)
        callbacks.append(dict(source=source, caller=(cpu.reg_read(LR) & ~1) - 4))

    hook = t.cpu.hook_add(UC_HOOK_MEM_READ, ring_read, begin=planes.ring,
                          end=planes.ring + planes.ring_size - 1)
    stack.callback(t.cpu.hook_del, hook)
    stack.enter_context(code_hooks(t, {sites.callback: capture, sites.release: capture}))
    return callbacks, released, reads


def pulse(p, m, expected):
    n, start = m.frames, len(m.events)
    assert m.armed and not m.irq and not m.status
    m.fire()
    assert m.frames == n and m.status == expected and m.irq
    assert not any(e['kind'] == 'dma' for e in m.events[start:])
    irq = p.capture_irq(m)
    assert irq['status'] == expected and not m.status and not m.irq
    return irq


def start_job(p, m):
    """Service both blocked waits. No IRQ is delivered merely because a task waited."""
    start = len(m.events)
    for enable in (2, 1):
        assert m.reg(0x454) == enable and not m.command_seen
        pulse(p, m, 0x80)
        assert p.finish_start() == (enable == 1)
    assert m.reg(0xc00) == 0x8000 and m.command_seen
    writes = [(v['offset'], v['value']) for v in m.events[start:]
              if v['kind'] == 'mmio' and v['direction'] == 'write']
    assert [(a, v) for a, v in writes if a in (0x454, 0xc00)] == [
        (0xc00, 0x1000), (0x454, 1), (0xc00, 0x8000)]
    return [v for a, v in writes if a == 0x43c]


def collect(p, m, planes, flow, alarm):
    t, s, sites = p.t, p.service, SITES[p.build]
    records = []
    with ExitStack() as stack:
        callbacks, releases, reads = observe_results(stack, p, planes)
        for k in range(COUNT):
            indexed = start_job(p, m)
            if k == COUNT - 1:
                stack.enter_context(flow.watch())
            au = planes.encode()
            irq = p.capture_irq(m)
            assert irq['status'] == au['status'] and not m.status
            assert len(callbacks) == len(releases) == k + 1
            assert t.unpack(releases[-1] - 4, 'B') == (0,)
            assert t.unpack(sites.result_ring, '2I') == (k + 1, k)
            work = p.resume_inner()
            assert work is not None
            assert t.unpack(sites.result_ring, '2I') == (k + 1, k + 1)
            assert wait_state(t, s.flags, s.waits[0])['state'] == 1
            with code_hooks(t, dict.fromkeys(s.encoder.ring_locks, return_from_service)):
                resume_outer(s)
            au.update(refill=indexed, callback=callbacks[-1], model_ns=m.now)
            records.append(au)
            if k + 1 < COUNT:
                ordinal = 7 + k
                row = p.request(ordinal, *planes.supply(ordinal)) if ordinal <= COUNT else p.tick()
                assert row['driver_wait']
        assert len(p.requests) == COUNT and not s.rows
        assert reads == set(range(planes.ring, planes.ring + m.ring_off))
        assert counts(t, s.encoder.queue) == ([0, 0], [])
        assert flow.notices == [0x420c0002, 0x420c0003]
        assert flow.spans == [(au['bank'], au['size'], 0, 0) for au in records]
        bounds = planes.check_tail()
        bounds.update(stock_ring_bytes_read=len(reads), released_objects=len(releases))
        run_writer(flow, alarm)
        return records, bounds


def run_writer(flow, alarm):
    s, t, mux = flow.service, flow.t, flow.mux

    def ready(wait):
        return wait_state(t, s.flags, wait)['state'] == 1

    assert word(t, flow.busy) == sum(map(len, flow.units)) + 0x114
    tick = None
    for _ in range(16):
        if ready(mux.wait):
            mux.run_ready()
        elif ready(mux.fs_wait):
            mux.run_fs()
        elif ready(s.waits[0]):
            resume_outer(s)
        elif ready(s.waits[1]):
            s.resume_to_park(1)
        elif tick is None:
            tick = mux.tick(alarm)
        else:
            break
    else:
        raise AssertionError('writer did not park')
    assert tick is not None and not word(t, flow.busy) and not word(t, MUX_STATE + 0x18)
    assert counts(t, flow.q) == ([0, 0], []) and counts(t, flow.w) == ([0, 0, 0], [])
    flow.snapshot('after sample reply')


def stop(p, m, movie, alarm):
    s, t = p.service, p.t
    movie.start_stop()
    assert s.resume_to_park(0) == (*s.loops[0][1:3], 0x21)
    for tick in range(1, 201):
        row = p.tick()
        assert not row['driver_wait']
        if wait_state(t, s.flags, s.waits[1])['state'] == 1:
            break
    assert tick == 135
    assert s.resume_to_park(1) == (word(t, DRIVER_FLAG), 1, 1)
    pulse(p, m, 0x80)
    assert s.resume_to_park(1) == (*s.loops[1][1:3], 0x21)
    armed = alarm.snapshot()
    assert m.reg(0xc00) == 0x2000 and armed['armed'] == 1
    pulse(p, m, 0x8080)
    assert m.reg(0x4ac) == m.bank_off and not m.armed and not any(m.inputs)
    assert s.resume_to_park(1) == (*s.loops[1][1:3], 0x21)
    assert s.resume_to_park(0) == (*s.loops[0][1:3], 0x21)
    assert not alarm.snapshot()['armed'] and alarm.snapshot()['now'] < armed['deadline']
    movie.log('model END', tick=tick, status=0x8080, bank_offset=m.bank_off, alarm=armed)
    outcome = finish_after_avc(movie, alarm)
    assert not any(outcome[key] for key in ('writer_error', 'upper_state', 'phase10'))
    return outcome


def execute(data, build, lib, variant, path):
    rows = []
    control = variant in ('pin', 'early')
    model = Model(lib, frame_ns=8_341_667, boundary_sync=variant != 'pin', gate_command=not control)
    copy, address = ROM[build]
    selected = []

    def preset_copy(cpu, pc, width, unused):
        source, size = registers(cpu, R1, R2)
        assert (source, size) == (address, 32)
        selected.append(struct.unpack('<HHIIIHHIII', cpu.mem_read(source, size)))

    with ExitStack() as stack:
        def files(service, version, timeline, case):
            disk = Live(service, version, timeline, path)
            stack.callback(disk.cleanup)
            return disk

        s, alarm, mux, movie = stack.enter_context(session(
            data, build, rows, LIMIT, event_capacity=48, media_alignment=ALIGNMENT, file_tasks=files,
            movie_task=lambda service, version: Recording(service, version, rows), preset=PRESET, model=model,
            open_hooks={copy: preset_copy}))
        p = PixelRequests(s, build)
        t = s.trace
        config = SITES[build].codec_config
        assert t.unpack(config, '4BH') == (1, 5, 1, 0, COUNT)
        assert selected == [(1920, 1080, 120000, 1001, 0, 1, 60, 144000000, 120000000, 0)]
        assert t.unpack(mux.s.queue + 0x48 + 0x66, '3B') == PRESET
        planes = Planes(t, model, build, 'A' if control else variant)
        flow = PixelFlow(s, mux, build, planes.units, container=True)
        flow.rows = rows
        movie.mux = mux
        movie.owner = FirstRecordOwner(s, build, subscribe=True)
        movie.work = Mode2Work(s, build, rows)
        # Match the model pool key and the first submitted descriptor.
        movie.work.source_planes = addresses(1)
        t.put(SLOT + 0xc, 'I', addresses(1)[0])
        t.cpu.mem_write(SLOT + 0x18, descriptor_bytes(*addresses(1)))
        stack.enter_context(movie.owner.observe())
        if not control:
            stack.enter_context(movie.work.observe(allow_output=True, running_encoder=True))
        stack.enter_context(movie.observe())
        stack.enter_context(finalization(flow))
        for i in range(1, 7):
            first = p.request(i, *planes.supply(i), descriptor=SLOT + 0x18 if i == 1 else None)
            if i < 6:
                assert not first['driver_wait'] and not model.armed and not model.frames
        assert first['driver_wait'] and model.reg(0x440) == 0x3000 and model.reg(0x454) == 2
        config = planes.configure()
        config.update(copy_pc=copy, rom=address, preset=PRESET, dimensions=selected[0][:2],
                      initial_440=model.reg(0x440), initial_454=model.reg(0x454),
                      rate=selected[0][2:4], grouping=selected[0][5], count=selected[0][6],
                      timer_reload=s.registration['timer_reload'], irq_binding=p.binding,
                      register_store=p.native.register_store, command_issue=p.native.command_issue)
        if variant == 'pin':
            assert not model.armed and not model.irq and not model.frames
            assert not any(e['kind'] == 'dma' for e in model.events) and not path.stat().st_size
            return dict(timer_armed=model.armed, irq=model.irq, frames=model.frames,
                        driver=first['driver_wait'], setup=config, inputs=planes.inputs)
        if variant == 'early':
            pulse(p, model, 0x80)
            assert not p.finish_start() and model.reg(0xc00) == 0x1000
            au = planes.encode()
            assert not model.command_seen and model.status == 0x1080
            return dict(command=model.reg(0xc00), au=au, timer_armed=model.armed)
        records, tail = collect(p, model, planes, flow, alarm)
        outcome = stop(p, model, movie, alarm)
        mux.check_empty(t)
        assert mux.fd is mux.media_fd is mux.prefix is None
        assert model.frames == COUNT and not model.armed
        assert all(e.get('origin') != 'host' for e in model.events)
    info = verify(path, planes.units, pixels=planes.y + CHROMA)
    validate(rows, info, path)
    writes = [(e['offset'], e['value']) for e in model.events
              if e['kind'] == 'mmio' and e['direction'] == 'write']
    slots = p.indexed_planes(writes)
    assert slots == [(((i // 3) % 2) * 32 + 4 * (i % 3) + plane, addr)
                     for i in range(COUNT) for plane, addr in enumerate(addresses(i + 1))]
    # Validate the ordering of guest commands against all device callbacks,
    # not just the number of frames. A bare bit 7 never counts as output.
    commands = []
    for event in model.events:
        if event['kind'] == 'mmio' and event['direction'] == 'write' and event['offset'] in (0x454, 0xc00):
            commands.append((hex(event['offset']), event['value']))
        elif event['kind'].endswith('fire'):
            commands.append(('irq', event['status']))
    commands = commands[commands.index(('0x454', 2)):]
    expected = []
    for au in records:
        expected.extend([('0x454', 2), ('irq', 0x80), ('0xc00', 0x1000), ('0x454', 1),
                         ('irq', 0x80), ('0xc00', 0x8000), ('irq', au['status'])])
    assert commands == expected + [('0x454', 2), ('irq', 0x80), ('0xc00', 0x2000),
                                   ('0x454', 2), ('irq', 0x8080)]
    config.update(first_job=commands[:7], end=commands[-5:])
    return dict(setup=config, results=records, bounds=tail, stop=outcome, file=info, slots=slots,
                requests=p.requests, interrupts=p.interrupts, timeline=rows, inputs=planes.inputs)



def validate(rows, info, path):
    def events(name):
        return [v for v in rows if v['event'] == name]

    def only(name):
        item, = events(name)
        return item

    # Mode2Work watches the entire session, unlike the focused final queue watch.
    assert [r['notice'] for r in events('avc_notice')] == [0x420c0002] * COUNT + [0x420c0003, 0x420c0001]
    for name in ('output enqueue', 'writer enqueue'):
        assert (only(name)['lane'], only(name)['result']) == (0, 1)
    assert only('notice')['status'] == 1 and only('FS admission')['result'] == 0
    assert [r['record'] for r in events('container sample')] == only('sample request')['records']
    assert [r['result'] for r in events('sample result')] == [0] * COUNT
    assert only('credit store')['remaining'] == only('finalizer result')['r0'] == 0
    assert only('switch result')['r0'] == only('descriptor close result')['r0'] == 1
    assert only('close')['result'] == 0
    assert [(r['boundary'], r['result']) for r in events('flush')] == [('switch', 0), ('close', 0)]
    raw = path.read_bytes()
    first = info['samples'][0]['pos']
    assert first == ALIGNMENT + 8
    assert digest(raw[first:]) == only('sample request')['sha256']
    writes = events('write')
    assert [v['extent'] for v in writes] == ['media', 'media', 'prefix']
    assert rows.index(only('credit store')) < rows.index(writes[0]) < rows.index(only('close'))
    for op, payload in zip(writes, (bytes(4) + raw[first - 4:], raw[first - 8:first], raw[:first - 8])):
        assert op['actual'] == op['requested'] == len(payload) and op['position'] == op['result'] == 0
        assert op['sha256'] == digest(payload)
    assert only('extent join')['actual'] == len(raw) - ALIGNMENT


def compact(run):
    """Keep the per-AU provenance, with repeated IRQ and FS evidence factored out."""
    irqs = run['interrupts']
    results = run['results']
    assert len(irqs) == 3 * COUNT + 2
    assert [r['status'] for r in irqs] == [
        code for au in results for code in (0x80, 0x80, au['status'])] + [0x80, 0x8080]
    requests = run['requests']
    taken = [item for row in requests for item in row['dequeued']]
    assert [v[1] for v in taken] == list(range(1, COUNT + 1))
    for req, (cursor, ordinal, raw) in zip(requests, taken):
        assert req['ring_append'][:2] == (cursor, raw)
    timeline = []
    for row in run['timeline']:
        if row['event'] in {'open', 'file opening', 'first_record', 'list_inserted', 'raw size compare',
                            'notice', 'output enqueue', 'writer enqueue', 'sample request', 'FS admission',
                            'credit store', 'after sample reply', 'owner STOP', 'model END', 'pool_cleanup',
                            'work_callback', 'write', 'switch result', 'flush', 'finalizer result',
                            'extent join', 'close', 'descriptor close result', 'movie ACK 0x10'}:
            timeline.append({k: v for k, v in row.items() if k not in ('spans', 'records')})
    return dict(setup=run['setup'], bounds=run['bounds'], idr_input=run['inputs'][0],
                first_request=requests[0]['ring_append'], first_slots=run['slots'][:12],
                irq_examples=[irqs[i] for i in (0, 1, 2, 8, 17, -2, -1)], irq_count=len(irqs),
                results=results, timeline=timeline, stop=run['stop'], file=run['file'])


def replay(data, build, lib, directory):
    pin = execute(data, build, lib, 'pin', directory / 'pin.tmp')
    early = execute(data, build, lib, 'early', directory / 'early.tmp')
    a, b = [execute(data, build, lib, v, directory / f'{build}-{v}.MOV') for v in 'AB']
    assert a['setup'] == b['setup']
    assert pin.pop('setup') == {k: v for k, v in a['setup'].items() if k not in ('first_job', 'end')}
    assert pin.pop('inputs') == a['inputs'][:6]
    assert early['au']['sha256'] == a['results'][0]['sha256']
    for key in ('slots', 'interrupts', 'requests', 'stop', 'bounds'):
        assert a[key] == b[key]
    assert a['inputs'][1:] == b['inputs'][1:]
    assert a['results'][1:] == b['results'][1:]
    assert a['file']['samples'][1:] == b['file']['samples'][1:]
    for key in ('decoded_sha256', 'sha256'):
        assert a['file'][key] != b['file'][key]
    assert a['results'][0]['sha256'] != b['results'][0]['sha256']
    changed = delta(luma('A'), luma('B'))
    return encode(dict(build=build, status='PASS', master_sha256=digest(data), load_base=BASE,
                       model_sha256=MODEL_SHA256, pin=pin, without_command_gate=early,
                       A=compact(a), B=compact(b), changed_y=changed))


def delta(a, b):
    """An independent spatial assertion in addition to two byte-exact decodes."""
    assert len(a) == len(b) == 1920 * 1080
    changed = 0
    for y in range(1080):
        i = y * 1920
        left, right = a[i:i + 1920], b[i:i + 1920]
        if 360 <= y < 720:
            assert left[:640] == right[:640] and left[1280:] == right[1280:]
            changed += sum(x != z for x, z in zip(left[640:1280], right[640:1280]))
        else:
            assert left == right
    assert changed > 0
    return dict(rectangle=[640, 360, 1280, 720], different=changed, outside=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=SITES)
    parser.add_argument('master', type=Path)
    parser.add_argument('--model', type=Path, required=True, help='local pinned expeed6_h264.c')
    parser.add_argument('--output', type=Path, help='directory for the two verified local MOVs')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--check-trace', action='store_true')
    modes.add_argument('--trace', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with assertions enabled')
    data = load_master(args.master, args.build)
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
    with library(args.model) as lib, TemporaryDirectory(dir=args.output) as temp:
        result = replay(data, args.build, lib, Path(temp))
        if args.check_trace and result != json.loads(TRACE.read_text())[args.build]:
            raise SystemExit(f'{args.build}: inspect --trace before changing the reference')
        if args.output:
            for src in Path(temp).glob('*.MOV'):
                dst = args.output / src.name
                try:
                    os.link(src, dst)
                except FileExistsError:
                    if dst.is_symlink() or src.read_bytes() != dst.read_bytes():
                        parser.error(f'refusing to overwrite {dst}')
    if args.trace:
        print(json.dumps(result, indent=2))
    else:
        print(f"{args.build} PASS: two MOVs, 60 samples each, two pixel-exact IDRs; "
              f"{result['changed_y']['different']} Y bytes differ, none outside the mark")


if __name__ == '__main__':
    main()
