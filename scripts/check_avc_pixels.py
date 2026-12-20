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
from avc_pixel_planes import CHROMA, GOP, Planes, addresses, digest, luma, planar_chroma
from avc_pixel_request import DRIVER_FLAG, PixelRequests, descriptor_bytes
from check_avc_output import counts, encode, resume_outer, session
from check_movie_file import (ALIGNMENT, LIMIT, FileFlow, Live, Recording, finalization,
                              finish_after_avc)
from movie_mode2_work import Mode2Work, SLOT
from movie_mux_worker import MUX_STATE
from movie_tail_inventory import FirstRecordOwner
from trace_avc_service import CONTROLLER
from trace_iip_completion import wait_state
from trace_mipu_wait import LR, R0, R1, R2, R4, code_hooks, registers, return_from_service, word
from verify_movie_file import PixelMismatch, decode_pixels, verify

TRACE = Path(__file__).resolve().parents[1] / 'docs/experiments/avc-pixel-trace.json'
NEXT_TRACE = TRACE.with_name('avc-next-idr-trace.json')
PRESET = (1, 5, 0)
COUNT = GOP
ROM = {'C1.62': (0x105204c6, 0x1091ac94), 'C1.70': (0x10523e22, 0x1091d814)}


class PixelFlow(FileFlow):
    group_size = COUNT
    ahead = 0
    parameter_set = None

    def submit(self, p, planes, ordinal):
        row = planes.deliver(p, ordinal)
        if planes.count > COUNT:
            if ordinal in planes.idr_y:
                self.add('IDR input', after_frames=planes.m.frames, descriptor=row['descriptor'],
                         ring_slot=row['ring_append'][0], **planes.inputs[-1])
            for cursor, generation, raw in row['dequeued']:
                if generation in planes.idr_y:
                    self.add('IDR dequeue', during_request=ordinal, ring_slot=cursor,
                             generation=generation, record=raw)
            if ordinal == 6:
                self.add('slot 0/1', before_frame=planes.m.frames, stores=row['indexed_planes'][:2])
        return row

    def landmarks(self):
        hooks = super().landmarks()
        load, compare, reject = {'C1.62': (0x10486dca, 0x10486eb6, 0x10486ebc),
                                 'C1.70': (0x10487c9a, 0x10487d86, 0x10487d8c)}[self.build]

        def duration(cpu, pc, width, unused):
            x, y, state = registers(cpu, R0, R1, R4)
            if pc == load:
                assert not self.t.unpack(x + 0x58, 'B')[0]
                self.add('duration input', pc=pc, config=x, ms=word(self.t, x + 0x5c))
            elif pc == compare:
                self.add('duration compare', pc=pc, threshold=x, elapsed=y,
                         samples=word(self.t, state + 0x68), previous_flag=word(self.t, state + 0x6c))
            else:
                self.add('duration discard', pc=pc, flag=x)

        hooks.update(dict.fromkeys((load, compare, reject), duration))
        return hooks

    def queue_return(self, cpu, pc, width, unused):
        if self.pending and self.pending[4] == 'input' and self.ahead:
            # At the first group boundary five later submissions are still
            # live in lane 1. This is not the final retirement at STOP.
            depth, used = counts(self.t, self.pending[0])
            assert cpu.reg_read(R0) == 1 and depth == [0, self.ahead]
            self.pending = None
            self.add('inlet retire', result=1, depth=depth, used=used)
            return
        super().queue_return(cpu, pc, width, unused)

    def check_samples(self, info):
        """Check converted bytes in place before the native FS service sees them."""
        if self.parameter_set is None:
            assert info['parameters'] is not None
            self.parameter_set = info['parameters']
        else:
            assert info['parameters'] is None
        sps, ns, pps, np = self.parameter_set
        read = self.t.cpu.mem_read
        assert (sps, pps) == (0x93000000, 0x93000400)
        assert [bytes(read(sps, ns)), bytes(read(pps, np))] == self.units[0].split(START_CODE)[2:4]
        assert len(self.table) == len(self.converted) == self.group_size
        converted = []
        for i, (address, size, _, _, second, extra) in enumerate(self.table):
            assert (address, size, second, extra) == self.converted[i]
            assert not extra and address == self.spans[i][0] + (ns + np + 8 if not i else 0)
            parts = self.units[i].split(START_CODE)
            sample = b''.join(len(nal).to_bytes(4, 'big') + nal for nal in (parts[1], parts[-1]))
            assert size == len(sample) and read(address, size) == sample
            converted.append(sample)
        info['sha256'] = digest(b''.join(converted))


def observe_results(stack, p, planes, total):
    """Compare native type-4 objects to the records still in the device ring."""
    t, sites = p.t, SITES[p.build]
    ring = sites.result_ring
    assert 8 + 0xc4 * total <= 0x89d8
    _map_span(t, ring, 8 + 0xc4 * total)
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
    return p.indexed_planes(writes)


def collect(p, m, planes, flow, alarm, *, zero_limit):
    t, s, sites = p.t, p.service, SITES[p.build]
    total = planes.count
    records = []
    with ExitStack() as stack:
        callbacks, releases, reads = observe_results(stack, p, planes, total)
        for k in range(total):
            indexed = start_job(p, m)
            if total > COUNT and k == 57:
                assert indexed[:2] == list(enumerate(planes.pair(COUNT + 1)))
                flow.add('slot 0/1', before_frame=m.frames, stores=indexed[:2])
            au = planes.encode()
            last = (k + 1) % flow.group_size == 0
            if last:
                # Only reset the Python observer of the next packet. The guest
                # queues, FS context, model and writer remain live across GOPs.
                flow.bundle = flow.packet = None
                flow.notices = []
                flow.units = planes.units[-flow.group_size:]
                flow.ahead = len(p.requests) - (k + 1)
                watch = stack.enter_context(ExitStack())
                watch.enter_context(flow.watch())
            irq = p.capture_irq(m)
            assert irq['status'] == au['status'] and not m.status
            assert len(callbacks) == len(releases) == k + 1
            assert t.unpack(releases[-1] - 4, 'B') == (0,)
            assert t.unpack(sites.result_ring, '2I') == (k + 1, k)
            if total > COUNT and au['reads']:
                flow.add('IDR callback', index=k, frames=m.frames, status=irq['status'],
                         source=releases[-1], released=True, cursors=(k + 1, k))
            work = p.resume_inner()
            assert work is not None
            if work['driver_wait']:
                # With the old zero duration the guest also commands END
                # during this turn. Only fire the pending device timer.
                assert zero_limit and k + 1 == total and not m.command_seen
                pulse(p, m, 0x80)
                work = p.resume_inner()
                assert not work['driver_wait'] and m.reg(0xc00) == 0x2000
                flow.add('automatic END issued', frames=m.frames, command=m.reg(0xc00))
            assert t.unpack(sites.result_ring, '2I') == (k + 1, k + 1)
            assert wait_state(t, s.flags, s.waits[0])['state'] == 1
            with code_hooks(t, dict.fromkeys(s.encoder.ring_locks, return_from_service)):
                resume_outer(s)
            au.update(refill=[ptr for _, ptr in indexed], callback=callbacks[-1], model_ns=m.now)
            records.append(au)
            if last:
                assert flow.notices == [0x420c0002, 0x420c0003]
                assert flow.spans == [(a['bank'], a['size'], 0, 0) for a in records[-flow.group_size:]]
                run_writer(flow, alarm)
                assert not flow.occupied
                watch.close()
            if k + 1 < total:
                ordinal = 7 + k
                row = flow.submit(p, planes, ordinal) if ordinal <= total else p.tick()
                assert row['driver_wait']
        assert len(p.requests) == total and not s.rows
        assert reads == set(range(planes.ring, planes.ring + m.ring_off))
        assert counts(t, s.encoder.queue) == ([0, 0], [])
        bounds = planes.check_tail()
        bounds.update(stock_ring_bytes_read=len(reads), released_objects=len(releases))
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
    assert tick == {15: 180, COUNT: 135, 2 * COUNT: 1}[m.frames]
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


def execute(data, build, lib, variant, path, *, zero_limit=False, producer=None, target=luma,
            after_stop=None, event_capacity=48, mutex_capacity=16, capture_start=None, fhd30=False):
    rows = []
    control = variant in ('pin', 'early')
    if fhd30:
        assert producer and variant == 'A' and not zero_limit and capture_start is None
    group = 15 if fhd30 else COUNT
    preset = (1, 2, 0) if fhd30 else PRESET
    total = group if control else group * len(variant)
    assert not zero_limit or variant == 'AB'
    duration = 2000 if total > COUNT and not zero_limit else None
    model = Model(lib, frame_ns=33_366_667 if fhd30 else 8_341_667,
                  boundary_sync=variant != 'pin', gate_command=not control)
    copy, address = ROM[build]
    if fhd30:
        address = {'C1.70': 0x1091d754, 'C1.62': 0x1091abd4}[build]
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
            data, build, rows, LIMIT, event_capacity=event_capacity, media_alignment=ALIGNMENT, file_tasks=files,
            movie_task=lambda service, version: Recording(
                service, version, rows, mutex_capacity=mutex_capacity, recording_checkpoint=capture_start is None),
            preset=preset, model=model,
            open_hooks={copy: preset_copy}, duration_ms=duration,
            prepare_card=producer.prepare if producer else None))
        p = PixelRequests(s, build)
        t = s.trace
        config = SITES[build].codec_config
        if fhd30:
            assert t.unpack(config, '4BH') == (1, 2, 3, 0, 15)
            assert selected == [(1920, 1080, 30000, 1001, 0, 3, 15, 28000000, 24000000, 0)]
        else:
            assert t.unpack(config, '4BH') == (1, 5, 1, 0, COUNT)
            assert selected == [(1920, 1080, 120000, 1001, 0, 1, 60, 144000000, 120000000, 0)]
        assert t.unpack(mux.s.queue + 0x48 + 0x66, '3B') == preset
        s.alarm = alarm  # same guest clock for producer task delays before submit
        planes = (producer.connect(s, model, build, variant) if producer else
                  Planes(t, model, build, 'A' if control else variant))
        flow = PixelFlow(s, mux, build, planes.units, container=True)
        flow.group_size = group
        flow.rows = rows
        movie.mux = mux
        movie.owner = FirstRecordOwner(s, build, subscribe=True)
        if capture_start is not None:
            # The lower OPEN is unchanged. Let the capture guest run the
            # actual higher START and use this very same cyclic service.
            capture_start(planes, movie, p, flow)
        if producer:
            movie.work = planes.attach(stack, rows)
        else:
            movie.work = Mode2Work(s, build, rows)
            # Match the model pool key and the first submitted descriptor.
            movie.work.source_planes = addresses(1)
            t.put(SLOT + 0xc, 'I', addresses(1)[0])
            t.cpu.mem_write(SLOT + 0x18, descriptor_bytes(*addresses(1)))
        stack.enter_context(movie.owner.observe())
        # Mode2Work's full lifecycle observer requires the upper STOP.
        # The zero-duration probe ends earlier, at the writer discard.
        if not control and not zero_limit:
            stack.enter_context(movie.work.observe(allow_output=True, running_encoder=True))
        stack.enter_context(movie.observe())
        stack.enter_context(finalization(flow))
        for i in range(1, 7):
            first = flow.submit(p, planes, i)
            if i < 6:
                assert not first['driver_wait'] and not model.armed and not model.frames
        assert first['driver_wait'] and model.reg(0x440) == 0x3000 and model.reg(0x454) == 2
        config = planes.configure()
        config.update(copy_pc=copy, rom=address, preset=preset, dimensions=selected[0][:2],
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
        records, tail = collect(p, model, planes, flow, alarm, zero_limit=zero_limit)
        if total > COUNT:
            config.update(duration_ms=duration or 0, submit=t.s.submit,
                          take=s.encoder.ring_worker_take, callback=SITES[build].callback)
            check_duration(rows, duration or 0)
        if zero_limit:
            assert not any(e.get('origin') == 'host' for e in model.events)
            return dict(results=records, bounds=tail, timeline=rows, setup=config)
        outcome = stop(p, model, movie, alarm)
        mux.check_empty(t)
        assert mux.fd is mux.media_fd is mux.prefix is None
        assert model.frames == total and not model.armed
        assert not any(e.get('origin') == 'host' for e in model.events)
        if after_stop is not None:
            after_stop(p, model, movie, alarm, planes, flow, outcome)
    planar = planar_chroma(planes.expected_c)
    info = verify(path, planes.units, pixels=tuple(target(v) + planar for v in variant), fhd30=fhd30)
    validate(rows, info, path, group=group)
    writes = [(e['offset'], e['value']) for e in model.events
              if e['kind'] == 'mmio' and e['direction'] == 'write']
    slots = p.indexed_planes(writes)
    assert slots == [(((i // 3) % 2) * 32 + 4 * (i % 3) + plane, addr)
                     for i in range(total) for plane, addr in enumerate(planes.pair(3 * (i // 3) + planes.order[i % 3]))]
    assert not any(offset == 0x440 and value & 1 for offset, value in writes)
    assert writes.count((0xc00, 0x2000)) == 1
    completed = [e['frames'] for e in model.events if e['kind'] == 'fire' and e['status'] & 0x1000]
    assert completed == list(range(1, total + 1))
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


def check_duration(rows, duration):
    def values(event, key):
        return [r[key] for r in rows if r['event'] == event]

    assert values('duration input', 'ms') == [duration, duration]
    assert values('duration compare', 'threshold') == [duration + 1000] * 2
    assert values('duration compare', 'samples') == [60, 120]
    assert values('duration compare', 'elapsed') == [500, 1001]
    assert values('duration compare', 'previous_flag') == [0, 0]
    assert values('duration discard', 'flag') == ([] if duration else [1])
    assert values('budget', 'total') == [55_579_937, 58_731_074]
    assert values('budget', 'limit') == [LIMIT, LIMIT]
    assert values('writer gate', 'flag') == [0, int(not duration)]
    assert values('writer select result', 'result') == [1, int(bool(duration))]
    assert values('sequence test', 'sequence') == [1, 3]
    assert values('sample request', 'count') == [COUNT] * (2 if duration else 1)
    assert [r[1] for r in values('FS worker', 'words')] == ([1, 0] if duration else [1])
    assert len(values('container parameters', 'context')) == 1
    assert values('sample result', 'result') == [0] * (2 * COUNT if duration else COUNT)
    assert values('credit store', 'remaining') == [0, 0]
    assert values('automatic END issued', 'frames') == ([] if duration else [120])


def validate(rows, info, path, *, group=COUNT):
    def events(name):
        return [v for v in rows if v['event'] == name]

    def only(name):
        item, = events(name)
        return item

    samples = info['samples']
    groups = len(samples) // group
    # Mode2Work watches the entire session, including the gap between queue watches.
    assert [r['notice'] for r in events('avc_notice')] == (
        ([0x420c0002] * group + [0x420c0003]) * groups + [0x420c0001])
    for name in ('output enqueue', 'writer enqueue'):
        assert [(r['lane'], r['result']) for r in events(name)] == [(0, 1)] * groups
        assert [r['used'] for r in events(name)] == [[n] for n in range(groups)]
    assert [r['status'] for r in events('notice')] == [1] * groups
    assert [r['result'] for r in events('FS admission')] == [0] * groups
    assert [r['remaining'] for r in events('credit store')] == [0] * groups
    requests = events('sample request')
    assert [(r['handle'], r['count']) for r in requests] == [(1, group)] * groups
    assert [r['record'] for r in events('container sample')] == [v for r in requests for v in r['records']]
    context = only('file opening')['container']
    assert [r['context'] for r in events('container sample')] == [context] * len(samples)
    assert [r['result'] for r in events('sample result')] == [0] * len(samples)
    assert only('finalizer result')['r0'] == 0
    assert only('switch result')['r0'] == only('descriptor close result')['r0'] == 1
    assert only('close')['result'] == 0
    assert [(r['boundary'], r['result']) for r in events('flush')] == [('switch', 0), ('close', 0)]
    raw = path.read_bytes()
    first = samples[0]['pos']
    assert first == ALIGNMENT + 8
    for i, request in enumerate(requests):
        begin, end = samples[i * group], samples[(i + 1) * group - 1]
        assert digest(raw[begin['pos']:end['pos'] + end['size']]) == request['sha256']
    writes = events('write')
    assert [v['extent'] for v in writes] == ['media', 'media', 'prefix']
    assert [r['event'] for r in rows if r['event'] in {
        'file opening', 'sample request', 'credit store', 'owner STOP', 'model END', 'write', 'close'
    }] == (['file opening'] + ['sample request', 'credit store'] * groups +
           ['owner STOP', 'model END', 'write', 'write', 'write', 'close'])
    for op, payload in zip(writes, (bytes(4) + raw[first - 4:], raw[first - 8:first], raw[:first - 8])):
        assert op['actual'] == op['requested'] == len(payload) and op['position'] == op['result'] == 0
        assert op['sha256'] == digest(payload)
    assert only('extent join')['actual'] == len(raw) - ALIGNMENT


def check_sequence(run):
    """Join all requests to their dequeue, and every AU to its own data IRQ."""
    irqs = run['interrupts']
    results = run['results']
    total = len(results)
    assert len(irqs) == 3 * total + 2
    assert [r['status'] for r in irqs] == [
        code for au in results for code in (0x80, 0x80, au['status'])] + [0x80, 0x8080]
    requests = run['requests']
    taken = [item for row in requests for item in row['dequeued']]
    assert [v[1] for v in taken] == list(range(1, total + 1))
    for req, (cursor, ordinal, raw) in zip(requests, taken):
        assert req['ring_append'][:2] == (cursor, raw)
        assert req['ordinal'] == ordinal and req['planes'] == addresses(ordinal)


def compact(run):
    """Retain the original single-GOP reference format."""
    check_sequence(run)
    irqs, results, requests = run['interrupts'], run['results'], run['requests']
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


def timeline(run, names):
    return [{k: v for k, v in row.items() if k not in ('spans', 'records')}
            for row in run['timeline'] if row['event'] in names]


def next_idr(data, build, lib, directory):
    """Each case has one OPEN. No splice, second model, writer or STOP between groups."""
    ab = execute(data, build, lib, 'AB', directory / f'{build}-AB.MOV')
    control = directory / 'AA.MOV'
    aa = execute(data, build, lib, 'AA', control)
    zero = execute(data, build, lib, 'AB', directory / 'duration-zero.tmp', zero_limit=True)
    for run in (ab, aa):
        check_sequence(run)
    for key in ('setup', 'requests', 'slots', 'interrupts', 'bounds', 'stop'):
        assert ab[key] == aa[key]
    # Only the second marked generation, its encoded IDR and its stored sample differ.
    for left, right in ((ab['inputs'], aa['inputs']), (ab['results'], aa['results']),
                        (ab['file']['samples'], aa['file']['samples'])):
        assert len(left) == len(right) == 2 * COUNT
        assert [i for i in range(len(left)) if left[i] != right[i]] == [COUNT]
    for key in ('timescale', 'duration', 'sync', 'chunks', 'stsc', 'stts', 'avcC'):
        assert ab['file'][key] == aa['file'][key]
    assert [r['sha256'] for r in zero['results']] == [r['sha256'] for r in ab['results']]
    assert zero['bounds'] == ab['bounds']
    # AA already passed strict full readback as AA. Reopen that same valid
    # file with the exact AB oracle, not a check of file hash or IDR number.
    try:
        decode_pixels(control, (luma('A') + CHROMA, luma('B') + CHROMA))
    except PixelMismatch as mismatch:
        bad = mismatch.index
        assert bad == COUNT
    else:
        raise AssertionError('stale second picture accepted')
    control.unlink()

    selected = {'duration input', 'duration compare', 'duration discard', 'automatic END issued',
                'notice', 'writer gate', 'writer select result', 'budget', 'sample request',
                'credit store', 'sequence test'}
    events = selected | {'file opening', 'IDR input', 'IDR dequeue', 'slot 0/1', 'IDR callback',
                         'inlet retire', 'output enqueue', 'writer enqueue', 'FS admission', 'FS worker',
                         'container parameters', 'after sample reply', 'owner STOP', 'model END',
                         'write', 'flush', 'finalizer result', 'extent join', 'close', 'descriptor close result'}
    negative = dict(file_sha256=aa['file']['sha256'], decoded=aa['file']['decoded'],
                    decoded_sha256=aa['file']['decoded_sha256'], stop=aa['stop'],
                    second_idr=aa['results'][COUNT], sample=aa['file']['samples'][COUNT],
                    rejected_at_index=bad)
    # Report individual packets in display order. A P-skip has no generation of its own.
    columns = ['index', 'poc', 'bank', 'ring', 'status', 'au_sha256', 'pos', 'size',
               'pts', 'dts', 'sample_sha256']
    packets = [[a['index'], a['poc'], a['bank'], a['ring'], a['status'], a['sha256'],
                s['pos'], s['size'], s['pts'], s['dts'], s['sha256']]
               for a, s in zip(ab['results'], ab['file']['samples'])]
    idrs = [dict(au=ab['results'][i], sample=ab['file']['samples'][i],
                 irq=ab['interrupts'][3 * i + 2]) for i in (0, COUNT)]
    file = {k: v for k, v in ab['file'].items() if k != 'samples'}
    return encode(dict(build=build, status='PASS', master_sha256=digest(data), load_base=BASE,
                       model_sha256=MODEL_SHA256, setup=ab['setup'], bounds=ab['bounds'],
                       irq_count=len(ab['interrupts']), idrs=idrs, timeline=timeline(ab, events),
                       stop=ab['stop'], file=file, columns=columns, packets=packets,
                       changed_y=delta(luma('A'), luma('B')), AA=negative,
                       zero_duration=dict(through='second credit return, no upper STOP',
                                          timeline=timeline(zero, selected))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=SITES)
    parser.add_argument('master', type=Path)
    parser.add_argument('--model', type=Path, required=True, help='local pinned expeed6_h264.c')
    parser.add_argument('--output', type=Path, help='directory for verified local movies')
    parser.add_argument('--two-gops', action='store_true', help='one continuous AB movie and matched controls')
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
        run, reference = (next_idr, NEXT_TRACE) if args.two_gops else (replay, TRACE)
        result = run(data, args.build, lib, Path(temp))
        if args.check_trace and result != json.loads(reference.read_text())[args.build]:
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
    elif args.two_gops:
        print(f"{args.build} PASS: {result['file']['sha256']}, 60 A then 60 B, "
              "AA rejected at index 60; zero-duration writer discard reproduced")
    else:
        print(f"{args.build} PASS: two MOVs, 60 samples each, two pixel-exact IDRs; "
              f"{result['changed_y']['different']} Y bytes differ, none outside the mark")


if __name__ == '__main__':
    main()
