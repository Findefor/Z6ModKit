"""One group of modeled AVC results through native queues, movie writer and FS."""

import argparse
from collections import Counter
from contextlib import contextmanager, ExitStack
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_READ

from analyze_frame_input import NATIVE_ENCODER, prepare_native_encoder
from analyze_frame_producer import BASE, load_master
from avc_output_source import SITES as SOURCE, publish_output
from avc_stop_timer import StopAlarm
from check_avc_stop_pending import LAST_TICK, SITES as STOP_SITES
from check_movie_jpeg_consumer import FileTasks
from check_movie_teardown import MovieTask
from movie_mux_worker import MUX_STATE
from trace_avc_service import CONTROLLER, TCB, TIMER_STACK, prepare_service
from trace_card_avc import AVC_ACTIVE, prepare_encoder
from trace_card_wait import enter, select_task
from trace_iip_completion import completion_fixture, wait_state
from trace_mipu_wait import (LR, PC, R0, R1, R2, R3, R5, SET, SP, STOP, WAIT, code_hooks, ensure_page,
                             registers, return_from_service, word)

TRACE = Path(__file__).resolve().parents[1] / 'docs/experiments/avc-output-trace.json'


def vectors():
    """Generate identifiable 3840x2160 Annex B intra pictures, not a sensor capture."""
    def ue(number):
        value = f'{number + 1:b}'
        return '0' * (len(value) - 1) + value

    def nal(header, bits):
        # RBSP stop bit, byte alignment, then emulation prevention.
        bits += '1'
        bits += '0' * (-len(bits) % 8)
        out = bytearray(b'\0\0\0\1' + bytes([header]))
        for byte in int(bits, 2).to_bytes(len(bits) // 8, 'big'):
            if byte <= 3 and out[-2:] == b'\0\0':
                out.append(3)
            out.append(byte)
        return bytes(out)

    # Baseline, level 5.1, picture order type 2, one reference, progressive 4:2:0.
    sps = f'{66:08b}{192:08b}{51:08b}' + ue(0) * 2 + ue(2) + ue(1) + '0' + ue(239) + ue(134) + '1100'
    pps = ue(0) * 2 + '00' + ue(0) * 3 + '000' + ue(0) * 3 + '100'
    # I_16x16 DC, chroma DC, QP delta 0, CAVLC zero luma DC coefficients.
    blocks = (ue(3) + ue(0) + ue(0) + '1') * (240 * 135)
    units = []
    for i in range(15):
        # Slice types 7 and 2 are both intra. Distinct idr_pic_id fields
        # survive repacking even though every decoded picture is neutral.
        header = ue(0) + ue(7 if not i else 2) + ue(0) + '0000' + ue(i) + '00' + ue(0) + ue(1)
        sets = nal(0x67, sps) + nal(0x68, pps) if not i else b''
        units.append(nal(9, '000') + sets + nal(0x65, header + blocks))
    assert len(set(units)) == 15 and list(map(len, units)) == [32436] + [32414] * 14
    return units


def decode(data, pictures=1):
    result = subprocess.run(['ffmpeg', '-v', 'error', '-xerror', '-f', 'h264', '-i', 'pipe:0',
                             '-pix_fmt', 'yuv420p', '-f', 'framehash', '-hash', 'sha256', 'pipe:1'],
                            input=data, stdout=subprocess.PIPE, check=True).stdout.decode()
    expected = sha256(bytes([128]) * (3840 * 2160 * 3 // 2)).hexdigest()
    assert '#dimensions 0: 3840x2160' in result
    assert [line.split(',')[-1].strip() for line in result.splitlines()
            if line and not line.startswith('#')] == [expected] * pictures
    return expected


@contextmanager
def before_open(data, build, event_capacity, model, prepare_card):
    """Construct the cyclic service without entering AVC or FS OPEN."""
    sites = STOP_SITES[build]
    with ExitStack() as stack:
        options = {} if prepare_card is None else dict(prepare_card=prepare_card)
        t, flags, card, *_ = stack.enter_context(completion_fixture(
            data, build, event_capacity=event_capacity, **options))
        if model is not None:
            stack.enter_context(model.attach(t))
        ring = prepare_encoder(t, build, create_flags=False)
        prepare_native_encoder(t, build)
        # Platform workspace #4: the original opener splits it into two
        # 0x400-byte parameter-set buffers. Do not initialize their contents.
        ensure_page(t, 0x93000000)
        t.run(NATIVE_ENCODER[build].buffers, 4, 0x93000000, 0x1000)
        service = prepare_service(t, flags, build, ring)
        service.card = card
        alarm = StopAlarm(service, build)
        # Include the following registration of the writer -> AVC release callback.
        start, end = sites.callback_binding
        t.run(start, stop=end + 6)
        assert t.unpack(CONTROLLER + 8, '2I') == (sites.output_receiver | 1,) * 2
        yield service, alarm


@contextmanager
def session(data, build, rows, limit, *, initialize=True, file_tasks=FileTasks, movie_task=MovieTask,
            event_capacity=32, media_alignment=0, preset=(0, 2, 0), model=None, open_hooks=None,
            duration_ms=None, prepare_card=None):
    sites = STOP_SITES[build]
    with before_open(data, build, event_capacity, model, prepare_card) as (service, alarm):
        t = service.trace
        # The lower AVC and writer openers copy the same 0x80-byte input.
        # Modeled media properties, NOT an FS success or free-space reply.
        t.put(TCB + 0x300 + 0x48, 'QI', limit, media_alignment)
        if duration_ms is not None:
            assert t.unpack(TCB + 0x300 + 0x58, '2I') == (0, 0)
            t.put(TCB + 0x300 + 0x5c, 'I', duration_ms)
        with code_hooks(t, open_hooks or {}):
            service.open_session(NATIVE_ENCODER[build], preset)
        movie = movie_task(service, build)  # includes the native second queue constructor
        mux = file_tasks(service, build, rows, 'main')
        assert word(t, MUX_STATE + 0x18) == 0
        # The previous FS replay started at the registrar. Run the skipped
        # initialization before OPEN, including the writer sequence seed.
        if initialize:
            t.run(mux.s.fs_bind - 0x10, stop=mux.s.fs_bind)
        assert word(t, MUX_STATE + 0x38) == int(initialize)
        mux.open()
        assert t.unpack(mux.s.queue + 0xf8, '6I') == (0x93000000, 1024, 0, 0x93000400, 1024, 0)
        assert word(t, MUX_STATE + 8) == (sites.output_receiver - 0x26) | 1
        for config in (service.encoder.queue + 0x4c, mux.s.queue + 0x48):
            assert t.unpack(config + 0x48, 'QI') == (limit, media_alignment)
        assert word(t, MUX_STATE + 0x18) == 0
        yield service, alarm, mux, movie


def counts(t, q):
    # Same index list/count as the native depth accessor. Also check the
    # allocator's separate in-use bits, not the contents of freed slots.
    lanes, capacity, _, lists, slots = t.unpack(q, '5I')
    depth = [word(t, lists + i * 32 + 8) for i in range(lanes)]
    used = [i for i in range(capacity) if word(t, slots + i * 8)]
    assert sum(depth) == len(used)
    return depth, used


class Flow:
    group_size = 15

    def __init__(self, service, mux, build, payload, *, container=False):
        self.service, self.t, self.mux = service, service.trace, mux
        self.units, self.build = payload, build
        self.s = STOP_SITES[build]
        self.q = service.encoder.queue + 0x24
        self.w = mux.s.queue
        self.rows, self.notices, self.io = [], [], []
        self.occupied = {}
        self.pending = None
        self.bundle = self.packet = None
        for queue, shape in ((self.q - 0x24, (2, 60, 32)), (self.q, (2, 20, 0x3f0)),
                             (self.w, (3, 20, 0x3f8))):
            assert self.t.unpack(queue, '3I') == shape
            assert counts(self.t, queue) == ([0] * shape[0], [])
        self.busy = SOURCE[build].result_ring - 0x30 + 0x14
        self.release = word(self.t, MUX_STATE + 8) & ~1
        self.misses = 0
        self.fs = word(self.t, 0xc1811550)
        self.slot = self.fs + 0x3f0 + 0x88  # logical handle 1
        assert bool(word(self.t, self.slot + 0x2c)) == container

    def add(self, event, **info):
        self.rows.append(dict(event=event, **info))

    def observe_data(self, cpu, access, addr, width, value, unused):
        kind = 'read' if access == UC_MEM_READ else 'write'
        self.io.append((cpu.reg_read(PC), kind, addr, width))

    def snapshot(self, event):
        t = self.t
        self.add(event, output=counts(t, self.q), writer=counts(t, self.w),
                 debit=word(t, self.busy), writer_state=t.unpack(MUX_STATE, 'B')[0],
                 writer_error=word(t, MUX_STATE + 0x18), avc_state=t.unpack(AVC_ACTIVE, '4B'),
                 receiver_latch=word(t, self.q + 0x174), fs_errors=t.unpack(self.slot + 0x20, '2I'))

    def queue_call(self, cpu, pc, width, unused):
        t = self.t
        q, lane, arg = registers(cpu, R0, R1, R2)
        if q == self.q - 0x24:
            assert self.methods[pc] == 'pop' and lane == 1 and arg == 0
            self.pending = (q, lane, arg, 0, 'input', 'pop')
            return
        if q not in (self.q, self.w):
            return
        assert self.pending is None
        kind = self.methods[pc]
        obj = 'output' if q == self.q else 'writer'
        caller = (cpu.reg_read(LR) & ~1) - 4
        self.pending = (q, lane, arg, caller, obj, kind)
        if kind == 'enqueue':
            size = word(t, q + 8)
            copy = bytes(cpu.mem_read(arg, size))
            if q == self.q:
                assert copy == self.bundle
            else:
                self.packet = copy
                self.add('writer packet', pc=caller, src=arg, header=t.unpack(arg, '3I'),
                         spans=t.unpack(arg + 12, '4I'), tail=t.unpack(arg + 0x3cc, '11I'),
                         sha256=sha256(copy).hexdigest())
                assert copy[8:0x3f4] == self.bundle[4:]
                self.check_data()

    def queue_return(self, cpu, pc, width, unused):
        if self.pending is None:
            return
        q, lane, arg, caller, obj, kind = self.pending
        self.pending = None
        t, result = self.t, cpu.reg_read(R0)
        if obj == 'input':
            assert result == 0 and counts(t, q) == ([0, 0], [])
            self.misses += 1
            return
        depth, used = counts(t, q)
        row = dict(pc=caller, lane=lane, result=result, depth=depth, used=used)
        if kind == 'move':
            row.update(to=arg)
        if result == 1:
            raw = self.bundle if q == self.q else self.packet
            if kind in ('enqueue', 'peek'):
                address = word(t, arg) if kind == 'peek' else word(t, q + 0x14) + word(t, q + 0x1c) * len(raw)
                index, = used
                assert address == word(t, word(t, q + 0x10) + index * 8 + 4)
                if kind == 'enqueue':
                    assert q not in self.occupied
                    self.occupied[q] = address
                row.update(storage=address)
                assert bytes(cpu.mem_read(address, len(raw))) == raw
            if kind == 'pop' and arg:
                assert bytes(cpu.mem_read(arg, len(raw))) == raw
                storage = self.occupied.pop(q)
                assert not any(cpu.mem_read(storage, len(raw))) and not used
                row.update(dst=arg, cleared=storage)
        self.add(obj + ' ' + kind, **row)

    def check_data(self):
        for i, (address, length, _, _) in enumerate(self.spans):
            assert bytes(self.t.cpu.mem_read(address, length)) == self.units[i]

    def notice(self, cpu, pc, width, unused):
        code, address = registers(cpu, R0, R1)
        self.notices.append(code)
        if code == 0x420c0002:
            if len(self.notices) == 1:
                self.add('input retirement attempts', pc=pc, sender=(cpu.reg_read(LR) & ~1) - 2,
                         code=code, lane=1, queue=self.q - 0x24)
            return
        self.add('notice', pc=pc, sender=(cpu.reg_read(LR) & ~1) - 2, code=code)
        if code != 0x420c0003:
            return
        t = self.t
        assert self.bundle is None
        self.bundle = bytes(cpu.mem_read(address, 0x3f0))
        status, charge = t.unpack(address, '2I')
        count = word(t, address + 0x3c8)
        self.spans = [t.unpack(address + 8 + 16 * i, '4I') for i in range(count)]
        self.rows[-1].update(src=address, status=status, charge=charge,
                             spans=self.spans,
                             tail=t.unpack(address + 0x3c8, '10I'), debit=word(t, self.busy),
                             sha256=sha256(self.bundle).hexdigest())
        if status == 1:
            assert count == self.group_size and word(t, address + 0x3cc) == 1
            assert not any(span[3] for span in self.spans)
            self.check_data()

    @contextmanager
    def watch(self):
        peek, enqueue = self.s.inlet_peek, self.service.encoder.enqueue
        self.methods = {enqueue: 'enqueue', peek: 'peek', peek - 0x4e: 'move', peek - 0xc8: 'pop'}
        # The queue primitives share the return epilogue for both success and miss.
        hooks = dict.fromkeys(self.methods, self.queue_call)
        hooks[enqueue + 0x40] = self.queue_return
        hooks[self.s.output_receiver] = self.notice
        hooks.update(self.landmarks())
        start = word(self.t, SOURCE[self.build].result_ring - 0x30) + 0x1000
        hook = self.t.cpu.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE,
                                   self.observe_data, begin=start, end=start + 15 * 0x8000 - 1)
        try:
            with code_hooks(self.t, hooks):
                yield
        finally:
            self.t.cpu.hook_del(hook)
        assert self.pending is None

    def landmarks(self):
        t, service, mux = self.t, self.service, self.mux
        # Sites are relative to the verified routine entries in each master.
        stage = {'C1.62': 0x104a6e4e, 'C1.70': 0x104a7d1e}[self.build]
        fs = {'C1.62': 0x104de434, 'C1.70': 0x104e1d24}[self.build]
        retire = {'C1.62': 0x104a3af2, 'C1.70': 0x104a49c2}[self.build]
        outer = {'C1.62': 0x10486de0, 'C1.70': 0x10487cb0}[self.build]
        null_params, null_sample = {'C1.62': (0x105200e8, 0x10520214),
                                    'C1.70': (0x10523a44, 0x10523b70)}[self.build]
        events = {
            null_params: 'no parameter context', null_sample: 'no sample context',
            service.s.outer_handler: 'outer dispatch', mux.s.handler: 'writer dispatch',
            mux.s.fs_constructor - 0x2e8: 'FS dispatch',
            SOURCE[self.build].format_group + 0x166: 'raw size compare',
            self.s.output_receiver + 0x64: 'member check', self.s.output_receiver + 0x5e: 'status check',
            self.s.output_receiver + 0x80: 'reject',
            SOURCE[self.build].format_group + 0x76: 'VCL type branch',
            outer: 'drain', outer + 0x1d8: 'budget', outer + 0x1ec: 'over budget',
            outer + 0x3c4: 'writer return', stage: 'writer select',
            stage + 0xe6: 'writer gate', stage + 0x158: 'parameter result',
            stage + 0x198: 'converted', stage + 0x212: 'sample request', stage + 0x216: 'FS admission',
            stage + 0x33c: 'writer select result', stage + 0x88e: 'writer error store',
            fs: 'FS worker', fs + 0x72: 'container parameters', fs + 0x76: 'parameters result',
            fs + 0x148: 'mapped error',
            stage - 0x6e0: 'sequence test',
            fs + 0xf4: 'container sample', fs + 0xf8: 'sample result',
            mux.s.fs_bind - 0x8e: 'FS callback', self.release: 'release callback',
            self.release + 0x1c: 'return bytes', retire + 0x12: 'credit check',
            retire + 0x18: 'credit store',
        }

        def hit(cpu, pc, width, unused):
            x, y, z, v = registers(cpu, R0, R1, R2, R3)
            name = events[pc]
            info = {}
            if name.endswith('dispatch'):
                info.update(mask=x)
            elif name == 'budget':
                info.update(total=x + (v << 32), limit=z + (y << 32),
                            reserved=word(t, self.q + 0x180))
            elif name in ('writer return', 'parameter result', 'FS admission', 'sample result',
                          'parameters result', 'mapped error', 'writer select result'):
                info.update(result=x)
            elif name == 'sequence test':
                info.update(sequence=x)
            elif name == 'member check':
                info.update(count=x)
            elif name == 'status check':
                info.update(status=x)
            elif name == 'raw size compare':
                info.update(limit=x, size=cpu.reg_read(R5))
            elif name == 'VCL type branch':
                info.update(reported=x)
            elif name == 'writer gate':
                info.update(flag=x)
            elif name == 'converted':
                self.converted = [t.unpack(cpu.reg_read(SP) + 12 + 16 * i, '4I')
                                  for i in range(len(self.spans))]
                info.update(spans=self.converted)
            elif name == 'sample request':
                info.update(handle=x, parameters=t.unpack(y, '4I') if y else None, count=z, table=v)
                self.table = [t.unpack(v + i * 24, '3IB3x2I') for i in range(z)]
                # With a null parameter argument the valid bit is cleared.
                # The four previous words in the FS mailbox are not a new request.
                params = info['parameters'] if y else t.unpack(self.fs + 0xe8, '4I')
                self.request = (x, int(bool(y)), *params, z, v)
                info.update(records=self.table)
                self.check_samples(info)
            elif name == 'FS worker':
                req = self.fs + 0xe0
                assert word(t, self.fs + 0x54) == 1 and t.unpack(req, '8I') == self.request, t.unpack(req, '8I')
                info.update(request=req, words=self.request, slot=self.slot)
            elif name == 'container parameters':
                info.update(context=x, first=y, length=z, second=v, other_length=word(t, cpu.reg_read(SP)))
            elif name == 'container sample':
                assert word(t, self.slot + 0x2c) == x
                info.update(context=x, descriptor=y, record=t.unpack(y, '3IB3x2I'))
            elif name == 'FS callback':
                info.update(message=x, fields=t.unpack(y, 'HBBII'))
            elif name == 'release callback':
                info.update(reason=x)
            elif name == 'return bytes':
                info.update(charge=x)
            elif name == 'credit check':
                info.update(repaid=x, previously=v)
            elif name == 'credit store':
                info.update(remaining=x)
            self.add(name, pc=pc, **info)

        return dict.fromkeys(events, hit)

    def check_samples(self, info):
        # Parse the lengths and rebuild Annex B from actual writer storage.
        t = self.t
        prefix = b'\x00\x00\x00\x01'
        sps, ns, pps, np = info['parameters']
        assert (sps, ns, pps, np) == (0x93000000, 10, 0x93000400, 4)
        sets = prefix + bytes(t.cpu.mem_read(sps, ns)) + prefix + bytes(t.cpu.mem_read(pps, np))
        assert sets == self.units[0][6:28]
        assert len(self.table) == len(self.converted) == 15
        data = bytearray()
        for i, record in enumerate(self.table):
            addr, size, _, _, second, extra = record
            assert (addr, size, second, extra) == self.converted[i]
            assert addr == self.spans[i][0] + (22 if i == 0 else 0)
            assert size == len(self.units[0]) - 22 and extra == 0
            raw = bytes(t.cpu.mem_read(addr, size))
            pos = 0
            for kind in (9, 5):
                n = int.from_bytes(raw[pos:pos + 4], 'big')
                assert raw[pos + 4] & 31 == kind and 0 < n <= size - pos - 4
                data += prefix + raw[pos + 4:pos + 4 + n]
                pos += 4 + n
            assert pos == size
        rebuilt = data[:6] + sets + data[6:]
        assert rebuilt == b''.join(self.units)
        table_bytes = b''.join(t.cpu.mem_read(addr, length) for addr, length, *_ in self.converted)
        self.storage_hash = sha256(table_bytes).hexdigest()
        info.update(sha256=self.storage_hash, annex_b_sha256=sha256(rebuilt).hexdigest(),
                    decoded_sha256=decode(rebuilt, pictures=15))


def arm_stop(service, alarm, movie):
    """Use the movie caller and the actual delayed STOP window, not a state write."""
    t = service.trace
    movie.start_stop()
    outer, inner = service.loops
    parked = (outer[1], outer[2], 0x21)
    assert service.resume_to_park(0) == parked
    with code_hooks(t, dict.fromkeys(service.encoder.ring_locks, return_from_service)):
        for _ in range(LAST_TICK):
            t.put(service.timer_status, 'I', 1)
            enter(t, service.irq_handler, STOP, TIMER_STACK, ())
            assert service.resume_to_park(0) == (service.reply, 0x10, 1)
            assert service.resume_to_park(1) == (inner[1], inner[2], 0x21)
            assert service.resume_to_park(0) == parked
        assert service.resume_to_park(1) == (inner[1], inner[2], 0x21)
    assert t.unpack(CONTROLLER, 'B') == (5,)
    assert t.unpack(AVC_ACTIVE, 'B') == (2,)
    assert alarm.snapshot()['armed'] == 1
    return dict(movie_handler=movie.s.handler, timer_irqs=LAST_TICK,
                outer_state=2, inner_state=5, **alarm.snapshot())


def resume_loop(service, index, *, alternate=None):
    # A prior lifecycle bit can already have woken the worker. Let its event
    # loop service coalesced bits via immediately satisfied waits, not a second
    # invocation of the receiver or a second injected wake.
    t, task, wait = service.trace, service.tasks[index], service.wait
    select_task(t, wait, task)
    t.cpu.context_restore(service.contexts[index])
    t.advance(wait.restore_wait, wait.parked)
    while t.unpack(task + 0x2b, 'B') == (1,):
        assert service.flags.calls[-1][1] == WAIT
        t.advance(wait.parked, wait.parked + 4)
        t.advance(wait.parked + 4, wait.parked)
    _, action, args, _ = service.flags.calls[-1]
    assert action == WAIT and args[:3] in ((*service.loops[index][1:3], 0x21), alternate)
    service.park(index, *args[:3])
    return args[:3]


def resume_outer(service):
    resume_loop(service, 0)


def execute(data, build, payload, case):
    rows = []
    required = 0x3200000 + sum(map(len, payload)) + 0x114
    limit = {'zero_budget': 0, 'equal': required, 'short': required - 1}.get(case, 0x4000000)
    source_case = 'main' if case in ('unseeded', 'zero_budget', 'equal', 'short') else case
    with session(data, build, rows, limit, initialize=case != 'unseeded') as (s, alarm, mux, movie):
        state = arm_stop(s, alarm, movie)
        f = Flow(s, mux, build, payload)
        t, flags = s.trace, s.flags

        def ready(wait):
            return wait_state(t, flags, wait)['state'] == 1

        with f.watch():
            f.snapshot('armed')
            src = publish_output(s, build, payloads=payload, case=source_case)
            src.update(inlet_lane1_misses=f.misses)
            f.snapshot('after source')
            start = len(flags.calls)
            tick = None
            for _ in range(12):
                if ready(s.waits[0]):
                    resume_outer(s)
                    f.snapshot('after outer')
                elif ready(s.waits[1]):
                    assert s.resume_to_park(1) == (*s.loops[1][1:3], 0x21)
                    f.snapshot('after credit')
                elif ready(mux.wait):
                    mux.run_ready()
                    f.snapshot('after writer')
                elif ready(mux.fs_wait):
                    mux.run_fs()
                    f.snapshot('after FS')
                elif tick is None:
                    tick = mux.tick(alarm)
                    f.add('cyclic IRQ', tick=tick)
                else:
                    break
            else:
                raise AssertionError('tasks did not repark')
            assert tick < state['deadline'] and alarm.snapshot()['armed'] == 1
            mux.check_empty(t)
            assert t.unpack(CONTROLLER, 'B') == (5,)
            f.snapshot('end')
            if hasattr(f, 'storage_hash'):
                # A released queue record and a returned debit do not erase
                # or prove continued ownership of the pointed-to storage.
                remaining = b''.join(t.cpu.mem_read(addr, n) for addr, n, *_ in f.converted)
                assert sha256(remaining).hexdigest() == f.storage_hash
                f.rows[-1].update(sample_storage_sha256=f.storage_hash)
            assert movie.snapshot()['state'] == 1
            assert wait_state(t, flags, s.waits[2])['state'] == 2
        posts = [(args[0], args[1]) for _, sel, args, _ in flags.calls[start:] if sel == SET]
        return f, dict(case=case, limit=limit, opening=rows, armed=state, source=src,
                       after_publication_posts=posts, timeline=f.rows)


def verify(flow, run):
    source, case, rows = run['source'], run['case'], run['timeline']
    offered = source['offered']
    complete = offered == 15
    enqueued = complete and case != 'reject'
    too_large = case in ('short', 'zero_budget')
    submitted = enqueued and not too_large
    credited = enqueued and case != 'unseeded'

    def values(event, key):
        return [r[key] for r in rows if r['event'] == event]

    names = [r['event'] for r in rows]
    assert source['source_releases'] == source['retire_notices'] == flow.misses == offered
    assert flow.notices == [0x420c0002] * offered + [0x420c0003] * complete
    assert values('VCL type branch', 'reported') == [0 if case == 'reject' else 5] * complete
    assert values('status check', 'status') == [int(enqueued)] * complete
    assert values('member check', 'count') == [15] * enqueued
    assert names.count('reject') == rows[-1]['receiver_latch'] == int(case == 'reject')
    assert values('output enqueue', 'result') == values('writer enqueue', 'result') == [1] * enqueued
    assert values('output peek', 'result') == [1, 0] * enqueued
    assert values('output move', 'depth') == [[0, 1]] * enqueued
    assert values('writer return', 'result') == [1] * enqueued
    assert values('writer peek', 'result') == ([1, 1] if enqueued else [0])
    assert values('writer move', 'depth') == [[0, 0, 1]] * enqueued
    assert values('writer gate', 'flag') == [int(too_large)] * enqueued
    assert values('writer select result', 'result') == [int(submitted)] * enqueued
    assert values('writer pop', 'lane') == [2] * enqueued
    assert values('sequence test', 'sequence') == [int(credited)] * enqueued
    assert values('output pop', 'lane') == [1] * credited
    assert values('release callback', 'reason') == [1] * credited
    assert values('credit store', 'remaining') == [0] * credited
    assert values('writer dispatch', 'mask') == [16] * enqueued + [256] + [512, 4096] * submitted
    assert values('FS dispatch', 'mask') == [2] * submitted
    assert values('FS admission', 'result') == [0] * submitted
    assert values('sample request', 'handle') == [1] * submitted
    assert values('container parameters', 'context') == values('container sample', 'context') == [0] * submitted
    assert values('parameters result', 'result') == values('sample result', 'result') == [3] * submitted
    assert names.count('no parameter context') == names.count('no sample context') == int(submitted)
    assert rows[-1]['fs_errors'] == ((2, 2) if submitted else (0, 0))
    assert values('mapped error', 'result') == [2] * submitted
    assert values('FS callback', 'message') == [0x43060002] * submitted
    assert values('FS callback', 'fields') == [(1, 0, 0, 2, 0)] * submitted
    assert rows[-1]['writer_error'] == names.count('writer error store') == int(submitted)
    assert rows[-1]['writer_state'] == 1 and rows[-1]['writer'] == ([0, 0, 0], [])
    assert rows[-1]['output'] == (([0, 1], [0]) if case == 'unseeded' else ([0, 0], []))
    assert rows[-1]['debit'] == (486508 if case == 'unseeded' else 0)

    if enqueued:
        assert values('writer packet', 'tail')[0][-1] == int(credited)
        assert values('raw size compare', 'size') == [486232]
        assert values('raw size compare', 'limit') == [source['raw_limit']]
        assert values('budget', 'reserved') == [0x3200000]
        assert values('budget', 'limit') == [run['limit']]
        assert values('budget', 'total') == [0x3200000 + source['accounted_bytes']]
        assert names.count('over budget') == int(too_large)
        assert values('writer packet', 'header') == [(int(too_large), 0, 486508)]
        assert values('after writer', 'writer')[0] == ([1, 0, 0], [0])
        assert names.index('writer enqueue') < names.index('cyclic IRQ') < names.index('writer move')
    if credited:
        assert values('return bytes', 'charge') == values('credit check', 'previously') == [486508]
        assert values('credit check', 'repaid') == [486508]
        assert names.index('writer pop') < names.index('output pop') < names.index('credit store')
    if submitted:
        assert values('container sample', 'record') == [flow.table[0]]
        assert names.index('FS callback') < names.index('writer pop') < names.index('writer error store')
        assert values('after FS', 'writer_error') == [0]
        assert values('after FS', 'debit') == [486508]
        assert all(r[2:] == (int(i == 0), 0, 0, 0) for i, r in enumerate(flow.table))
        # Verify the full byte footprint including same-value stores. Host reads
        # through mem_read do not trigger guest CPU access hooks.
        first = flow.spans[0][0]
        reads = sorted(a for _, op, addr, n in flow.io if op == 'read' for a in range(addr, addr + n))
        writes = sorted(a for _, op, addr, n in flow.io if op == 'write' for a in range(addr, addr + n))
        assert reads == [first + i for i in [4, 5, *range(10, 20), *range(24, 28)]]
        assert writes == [first + i for i in range(22, 32)] + [
            a + i for a, *_ in flow.spans[1:] for i in (0, 1, 2, 3, 6, 7, 8, 9)]
    else:
        assert not flow.io
    hist = Counter((pc, kind, n) for pc, kind, _, n in flow.io)
    run['guest_io'] = [dict(pc=pc, operation=kind, width=n, count=count)
                       for (pc, kind, n), count in hist.items()]


def encode(value):
    if isinstance(value, dict):
        return {key: encode(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [encode(item) for item in value]
    return hex(value) if isinstance(value, int) and value >= BASE else value


def replay(data, build):
    units = vectors()
    decoded = decode(b''.join(units), pictures=15)
    runs = {}
    for case in ('main', 'empty', 'below', 'reject', 'zero_budget', 'equal', 'short', 'unseeded'):
        flow, run = execute(data, build, units, case)
        verify(flow, run)
        if case == 'main':
            queues = dict(input_yc=flow.q - 0x24, output=flow.q, writer=flow.w)
        else:
            assert run['opening'] == runs['main']['opening'] and run['armed'] == runs['main']['armed']
            if run['source']['case'] == 'main':
                assert run['source'] == runs['main']['source']
                run['source'] = 'same as main'
            del run['opening'], run['armed']
        runs[case] = run
    # Keep one full timeline. For the controls retain actual ordered
    # observations, but do not repeat byte-identical descriptor tables.
    index = {r['event']: r for r in runs['main']['timeline']}
    for name in ('equal', 'short', 'unseeded', 'zero_budget'):
        for row in runs[name]['timeline']:
            for key in ('spans', 'records', 'tail'):
                if key in row and row[key] == index[row['event']][key]:
                    row[key] = 'same as main'
    return encode(dict(build=build, master_sha256=sha256(data).hexdigest(), load_base=BASE,
                       status='PASS', saved_sample='BLOCKED', queues=queues,
                       fixture='15 synthetic Annex B IDRs; original type-4 callback; no encoder or FS backend',
                       access_unit_sha256=[sha256(unit).hexdigest() for unit in units],
                       decoded_picture_sha256=decoded, runs=runs))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=STOP_SITES)
    parser.add_argument('master', type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--check-trace', action='store_true')
    modes.add_argument('--trace', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with assertions enabled')
    actual = replay(load_master(args.master, args.build), args.build)
    if args.trace:
        print(json.dumps(actual, indent=2))
        return
    if args.check_trace and actual != json.loads(TRACE.read_text())[args.build]:
        raise SystemExit(f'{args.build}: inspect --trace before changing the reference')
    print(f'{args.build} PASS: AVC group, writer readback, FS rejection, credit and seven controls')
    print(f'{args.build} BLOCKED: actual codec output, sample storage and MOV close')


if __name__ == '__main__':
    main()
