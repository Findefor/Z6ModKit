"""Stock FHD live IIP setup, card delivery and a bus-level freshness probe."""

from contextlib import contextmanager
import ctypes as ct

import numpy as np
from unicorn import UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R5 as R5

from analyze_frame_producer import CFG
from avc_pixel_planes import Planes, CHROMA, C_SIZE, POISON, Y_SIZE, digest
from avc_producer_config import (SLOT_BYTES, acquire_fhd_slot, descriptor, prepare_fhd_pool,
                                 prepare_fhd_streaming, refill_fhd_streaming)
from movie_iip_model import Device, IIP, ports
from movie_mode2_work import Mode2Work
from trace_card_avc import GRAPH_SITES, PARAMETER, SCHEDULER, SB, enqueue_slot
from trace_card_wait import CALLER, CARD_STACK, CARD_TASK, enter, prepare_caller, select_task
from trace_frame_identity import IIP as IRQ
from trace_iip_completion import parked_wait, register_card_receiver, wait_state
from trace_mipu_image_wait import AUX, AUX_INDEX, run_slice
from trace_mipu_registration import resume
from trace_mipu_wait import (
    LR, PC, R0, R1, R4, R7, R8, REGISTRATION, SET, SITES, SP, STACK, STOP,
    TASK, WAIT, code_hooks, ensure_page, registers, return_from_service, word,
)

# Runtime PCs, not offsets in the master.
START = {'C1.62': 0x10265d86, 'C1.70': 0x10265ec2}
CARD = 0xce000000
SIZE = SLOT_BYTES
SOURCE = 0x97000000
GAP = 0x22c2c0
C_OFFSET = 0x1ffe00
FRAME = 0x30000000
STRIDE = 0x5000


def frame_addresses(n):
    f = FRAME + (n - 1) * STRIDE
    return f, f + 0x800, f + 0x1000


class Producer:
    # Legacy selector scratch overlaps event slot 54 in larger capture guests.
    seed_legacy_config = True

    def __init__(self, service, build, model, case):
        self.case = case
        self.t, self.flags, self.build, self.avc = service.trace, service.flags, build, model
        self.src, self.wait, self.reg = service.card, SITES[build], REGISTRATION[build]
        self.gs, self.aux = GRAPH_SITES[build], AUX[build]
        self.frames, self.mmio, self.events = [], [], []
        self.pool = self.src['pool']
        self.dev = Device(self.t, phase_y=True, chroma=True, live_row=case != 'pin',
                          w8_row='owner' in self.src and case != 'cache')
        lib = self.dev.lib
        for key in ('path', 'why', 'result'):
            func = getattr(lib, 'probe_output_' + key)
            func.argtypes = [ct.c_uint]
            func.restype = ct.c_int if key == 'result' else ct.c_char_p
        lib.probe_live.argtypes = [ct.POINTER(ct.c_uint32)]
        lib.probe_live.restype = None

    @contextmanager
    def attached(self):
        t, cpu = self.t, self.t.cpu
        assert self.src['backing'] + self.src['capacity'] * SIZE <= 1 << 32
        cpu.mem_map(self.src['backing'], SIZE * 120)
        if self.src['source'] is not None:
            cpu.mem_map(SOURCE, 0x800000)
        cpu.mem_map(FRAME, STRIDE * 120 + 0x3000)
        for addr in (PARAMETER, SCHEDULER):
            ensure_page(t, addr)
        t.put(PARAMETER + 0x10, 'I', SCHEDULER)
        t.run(self.gs.list_init, SCHEDULER + 0xb0 + 5 * 12)
        if self.seed_legacy_config:
            t.put(CFG + 0x16bc, 'I', 1)

        def store(cpu, action, addr, width, value, unused):
            self.dev.write(addr, width, value)
            self.mmio.append((cpu.reg_read(PC), addr - IIP, value))

        hook = cpu.hook_add(UC_HOOK_MEM_WRITE, store, begin=IIP, end=IIP + 0x40ff)
        try:
            self.bind()
            yield self
        finally:
            cpu.hook_del(hook)

    def bind(self):
        t, a = self.t, self.aux
        jobs = word(t, self.wait.iip_init + 0x3fc)
        self.cell = jobs + 0x910 + AUX_INDEX * 0x30 + 0x28
        for address in (jobs, self.cell, a.job):
            ensure_page(t, address)
        register_card_receiver(t, self.build)
        run_slice(t, a.register_image)
        t.run(a.register_scheduler)
        run_slice(t, (a.register_aux[0] - 12, a.register_aux[1] + 6))
        run_slice(t, a.init_job, regs=((R4, AUX_INDEX), (R5, jobs)))
        self.worker = t.cpu.reg_read(R1) & ~1
        assert word(t, jobs + 4 * AUX_INDEX) == a.job
        run_slice(t, a.init_device)
        t.run(a.bind_irq, a.job)
        run_slice(t, a.lookup_device)
        self.group = word(t, self.reg.handler_context + 0x1c)

    def frame_fields(self, frame, n):
        self.t.put(frame + 0x30, '2I', 1, n)
        self.t.put(frame + 0x270, 'I', 1)
        self.t.put(frame + 0xd, 'B', self.src['mode'])

    def acquire(self, n):
        t, src = self.t, self.src
        frame, graph, arg = frame_addresses(n)
        assert len(self.frames) + 1 == n
        for offset, value in ((0, n), (0xa0, src['hdmi']),
                              (0x144, CFG)):
            t.put(frame + offset, 'I', value)
        self.frame_fields(frame, n)
        if src['source'] is None:
            src['owner'].acquire(frame)
        else:
            t.put(frame + 0x94, 'I', src['source'])
        run_slice(t, self.gs.select_graph, regs=((R4, frame), (R5, arg), (R7, graph),
                                                (R8, PARAMETER), (SB, 0)))
        table = word(t, graph + 4)
        node = word(t, table + 4 * (15 * 5 + 2))
        task, ops = word(t, node + 4), word(t, node + 0x14)
        assert word(t, ops + 32) == t.s.event_a8 | 1
        ensure_page(t, task)
        slot = acquire_fhd_slot(t, self.build, frame, src)
        pair = descriptor(t, slot)['planes']
        assert src['seeded'][word(t, slot + 8)] == (slot, word(t, slot + 8), pair)
        assert pair[0] + SIZE <= src['backing'] + 120 * SIZE
        if not any(prev[3] == slot for prev in self.frames):
            t.cpu.mem_write(pair[0], POISON * SIZE)
        self.frames.append((frame, graph, arg, slot, pair))
        self.events.append(dict(event='acquire', n=n, slot=slot, planes=pair,
                                counts=self.counts(), table=table, task=task, ops=ops))

    def members(self, offset):
        node, tail, count = self.t.unpack(self.pool + offset, '3I')
        result = []
        for _ in range(count):
            if len(result) == count - 1:
                assert node == tail
            _, node, slot = self.t.unpack(node, '3I')
            result.append(slot)
        assert len(set(result)) == count
        return result

    def batch(self):
        slots = self.members(0x70)
        assert slots == [frame[3] for frame in self.frames[-4:]]
        assert not self.members(0x50)
        assert set(slots) <= set(self.members(0x10))

    def counts(self):
        return tuple(word(self.t, self.pool + x) for x in (0x18, 0x38, 0x78))

    def receive(self, packet, command):
        t, a = self.t, self.aux
        select_task(t, self.wait, TASK)
        for reg, value in ((R0, packet), (SP, STACK), (LR, STOP | 1)):
            t.cpu.reg_write(reg, value)
        t.cpu.ctl_flush_tb()
        resume(t, a.receive, a.activate, count=100000)
        assert registers(t.cpu, R0, R1) == (a.job, command)
        assert word(t, self.cell) == packet
        if command == 4:
            t.run(self.worker, a.job, command)
        else:
            enter(t, self.worker, self.wait.parked, FRAME + STRIDE * 120 + 0x3000, (a.job, command))
            self.lv_wait = parked_wait(t, self.flags, word(t, a.job + 0x2c), 10, 1)
            t.on_irq_stack(self.wait.unlock, self.wait.lock, thumb=False)

    def start(self):
        t, cpu, w = self.t, self.t.cpu, self.wait
        frame, _, arg, slot, _ = self.frames[0]
        static = self.reg.handler_context + 0x80 if self.src['source'] is not None else None
        prepare_caller(t, CALLER[self.build], static, frame, arg)
        if static is None:
            self.upstream.configure(frame, arg)
        select_task(t, w, CARD_TASK)
        req = prepare_fhd_streaming(t, self.build, frame, arg, mode=self.src['mode'])
        self.request = req
        assert not self.members(0x70)
        assert t.unpack(req['input'] + 0x738, '4I') == tuple(f[3] for f in self.frames)
        # Deliver the emitted packet at the OS mailbox boundary. Preserve
        # the caller's stack across the registered worker's separate turn.
        cpu.reg_write(R0, 0)
        t.advance(req['send_return'], req['after'], thumb=True)
        assert word(t, req['stream'] + 4) == 1
        context = cpu.context_save()
        first = len(self.flags.calls)
        self.receive(req['packet'], 4)
        assert any(op == SET and args[:2] == (self.group, 2)
                   for _, op, args, _ in self.flags.calls[first:])
        cpu.context_restore(context)
        select_task(t, w, CARD_TASK)
        ensure_page(t, word(t, 0x1026439c if self.build == 'C1.70' else 0x10264260))
        t.advance(req['after'], w.parked, thumb=True)
        assert self.flags.calls[-1][2][:2] == (self.group, 2) and word(t, cpu.reg_read(SP)) == 0
        t.advance(w.parked, req['after'] + 0x28)
        self.events.append(dict(event='rows', worker=self.worker, group=self.group,
                                job=self.aux.job, counts=self.counts()))
        start = START[self.build]
        idle = cpu.context_save()
        enter(t, start, self.reg.os_send, CARD_STACK, (self.src['mode'], 0))
        packet = cpu.reg_read(R1)
        assert packet == req['packet'] and word(t, packet + 0x10) == 0x42193083
        cpu.reg_write(R0, 0)
        t.advance(cpu.reg_read(LR) & ~1, w.parked, thumb=True)
        pending = parked_wait(t, self.flags, self.group, 0x20, 0, task=CARD_TASK, timeout=1000)
        context = cpu.context_save()
        t.on_irq_stack(w.unlock, w.lock, thumb=False)
        cpu.context_restore(idle)
        self.receive(packet, 1)
        assert wait_state(t, self.flags, pending)['state'] == 1
        select_task(t, w, CARD_TASK)
        cpu.context_restore(context)
        t.advance(w.restore_wait, start + 0x2a)
        assert not self.flags.bits(self.group) & 0x20
        rows = ports(dict(mmio=[dict(address=IIP + off, value=v) for _, off, v in self.mmio]))
        self.ports = [row for row in rows if row['channel'] in (8, 1)]
        assert [row['channel'] for row in self.ports] == [8, 1]
        wide = self.src['mode'] in (7, 21, 25)
        for port, surface, gap in zip(self.ports, ('source_descriptor', 'card_descriptor'),
                                      (0x342420 if wide else GAP, C_OFFSET)):
            desc = self.src[surface]
            control = 0x09010001 if wide and port['channel'] == 8 else 0x09000201
            assert port['control'] == control and port['offsets'] == [0, 0]
            assert port['planes'] == [0, gap] and port['extent'] == list(desc['active'])
            assert port['pitches'] == list(desc['pitch'])
        assert self.dev.read(IIP + 0x2000) == 0x121 and self.dev.read(IIP + 0x2608) == 3
        self.events.append(dict(event='start', packet=packet, opcode=0x42193083,
                                status=self.dev.status(), worker=self.worker))

    def irq(self, status):
        t, flags = self.t, self.flags
        first = len(flags.calls)
        for j, value in enumerate(status):
            t.put(IIP + 0x18 + 4 * j, 'I', value)
        t.on_irq_stack(IRQ[self.build].irq)
        assert not any(self.dev.status())
        return [(args[0], args[1]) for _, op, args, _ in flags.calls[first:] if op == SET]

    def tick(self):
        d, lib = self.dev, self.dev.lib
        assert not any(d.status())
        d.io.clear()
        lib.probe_live((ct.c_uint32 * 64)(*self.avc.inputs))
        if d.error:
            raise d.error
        status = d.status()
        assert lib.probe_level() == 1 and any(status)
        activity = dict(event='lv', path=lib.probe_output_path(4).decode(),
                        why=lib.probe_output_why(4).decode(), result=lib.probe_output_result(4),
                        status=status, sets=self.irq(status))
        self.events.append(activity)

    def enqueue(self, slot):
        return enqueue_slot(self.t, self.build, slot)

    def submit(self, n, trigger):
        t, cpu, g = self.t, self.t.cpu, self.gs
        frame, graph, arg, slot, pair = self.frames[n - 1]
        lane = graph + 8 + 5 * 12
        t.run(g.list_init, lane)
        t.run(g.list_init + 0x18, lane, graph)
        t.run(g.construct, graph, 5, 2, stop=self.reg.os_send)
        q, packet = registers(cpu, R0, R1)
        node = word(t, word(t, graph + 4) + 77 * 4)
        task = word(t, node + 4)
        assert word(t, task + 0x20) == q
        assert t.unpack(word(t, packet + 0x14), '2I') == (arg, word(t, node + 0x14))
        select_task(t, self.wait, CARD_TASK)
        first = len(self.flags.calls)
        enter(t, g.worker, self.wait.parked, CARD_STACK, (task, packet))
        pending = parked_wait(t, self.flags, self.group, 0x82000000, 1, task=CARD_TASK, timeout=1000)
        context = cpu.context_save()
        t.on_irq_stack(self.wait.unlock, self.wait.lock, thumb=False)
        if n == 1:
            # START also left status[0] pending. Deliver it separately and
            # verify it did not satisfy the card wait before the first DMA.
            assert self.dev.status() == (1, 0, 0)
            self.initial_sets = self.irq(self.dev.status())
            assert wait_state(t, self.flags, pending)['state'] == 2
        trigger()
        wake = wait_state(t, self.flags, pending)
        assert wake['state'] == 1 and wake['result'] == 0 and wake['head'] != CARD_TASK, wake
        cpu.context_restore(context)
        return self.dispatch(n, first, wake)

    def dispatch(self, n, first, wake):
        t = self.t
        slot, pair = self.frames[n - 1][3:]
        t.advance(self.wait.restore_wait, t.s.submit)
        submit, triple, payload, rc = self.enqueue(slot)
        assert triple[0] == slot + 0x18 and t.unpack(triple[0] + 20, '2I') == pair
        self.events.append(dict(event='submit', n=n, pc=submit, args=triple, result=rc, wake=wake,
                                waits=[(args[0], args[1]) for _, op, args, _ in self.flags.calls[first:]
                                       if op == WAIT]))
        return triple[0], payload


class PoolWork(Mode2Work):
    slot_width = 0x68
    pending_slots = 0
    list_growth = ()  # native pool already has list nodes

    def pool_size(self):
        return len(self.service.card['seeded'])

    def run_ready(self, alarm):
        # The allocator declines these fixture addresses. Record requests,
        # not returned memory, even when the native lists are now empty.
        seeded = self.service.card['seeded']
        expected = {slot: word(self.service.trace, slot + 4) for slot, _, _ in seeded}
        out = super().run_ready(alarm)
        released = out['heap_unmatched']
        assert len(released) == 2 * len(expected) + 2 and released[-1] == self.receipt
        self.retired = released[1:-2:2]
        assert set(self.retired) == set(expected)
        assert released[:-2:2] == [expected[slot] for slot in self.retired]
        return out


class Scenario:
    def __init__(self, case):
        assert case in ('good', 'pin', 'repeat', 'absent')
        self.case = case

    def prepare(self, trace, build):
        return prepare_fhd_pool(trace, build, backing=0x50000000 if self.case == 'absent' else CARD)

    def connect(self, service, model, build, variant):
        self.planes = Produced(service, model, build, variant, self.case)
        return self.planes


class Stale(Exception):
    """Reached a negative control after observing the native queue's decision."""


def source_bytes(y, divisor=1, *, pitch=2016, fill=0xf1):
    raw = np.full((1130 // divisor, pitch), fill, np.uint8)
    raw[:1080 // divisor, :1920] = np.frombuffer(y, np.uint8).reshape(-1, 1920)
    return raw.tobytes()


def transfers(pair, source=SOURCE, *, pitch=2016, gap=GAP):
    for base, dest, rows in zip((source, source + gap), pair, (1080, 540)):
        for row in range(rows):
            yield ('read', base + pitch * row, 1920)
            yield ('write', dest + 1920 * row, 1920)


def fresh_output(transactions, pair, expected_y, y, c, source=SOURCE, *, pitch=2016, gap=GAP,
                 expected_c=CHROMA):
    # Old bytes that happen to match, or writes from the wrong row, are
    # not a new generation. Compare the ordered bus log as well as payloads.
    return transactions == list(transfers(pair, source, pitch=pitch, gap=gap)) and y == expected_y and c == expected_c


class Produced(Planes):
    """One work item per live frame, not one transaction per IDR."""

    producer_type = Producer

    def __init__(self, service, model, build, variant, case):
        super().__init__(service.trace, model, build, variant)
        self.r = self.producer_type(service, build, model, case)
        self.service = service
        self.last = {}
        self.refills = []

    def attach(self, stack, rows):
        r = stack.enter_context(self.r.attached())
        work = PoolWork(self.service, r.build, rows)
        self.bind_source(stack)
        with self.locks():
            for n in range(1, 5):
                r.acquire(n)
            r.batch()
            r.start()
            self.start_source()
        work.slot = r.frames[0][3]
        work.region = word(self.t, work.slot + 4)
        work.source_planes = self.pair(1)
        self.work = work
        # Keep the card task's own interrupt mask, not the AVC IRQ caller's.
        self.idle = self.t.cpu.context_save()
        return work

    def bind_source(self, stack):
        pass

    def start_source(self):
        self.t.cpu.mem_write(SOURCE + GAP, source_bytes(CHROMA, 2))

    def cached(self, n, io, y, active, chroma):
        return False

    def source(self, n, base):
        assert base == SOURCE
        y = self.idr_y.get(n) or bytes([16 + (3 * n) % 220]) * Y_SIZE
        data = source_bytes(y)
        self.t.cpu.mem_write(SOURCE, data)
        return y, digest(data)

    def locks(self):
        return code_hooks(self.t, dict.fromkeys(self.service.encoder.ring_locks, return_from_service))

    def pair(self, generation):
        return self.r.frames[generation - 1][4]

    def deliver(self, p, n):
        r, cpu = self.r, self.t.cpu
        old, current = cpu.context_save(), word(self.t, r.wait.current)
        cpu.context_restore(self.idle)
        with self.locks():
            if n > 1 and n % 4 == 1:
                for j in range(n, n + 4):
                    r.acquire(j)
                r.batch()
                batch = refill_fhd_streaming(self.t, p.build, r.frames[n - 1][0], mode=r.src['mode'])
                assert batch['slots'] == tuple(f[3] for f in r.frames[-4:])
                assert not r.members(0x70)
                self.refills.append(batch)
            slot, pair = r.frames[n - 1][3:]
            ya, ca = pair
            row = 0x2200 + (n - 1) % 8 * 0x40
            assert r.dev.read(IIP + row + 4) == ya
            source = r.dev.read(IIP + row + 32)
            assert ca == ya + C_OFFSET
            if n > 1:
                assert r.members(0x30) == [self.work.slot]
                assert slot != self.work.slot and slot in r.members(0x10)
            prev = self.last.get(ya)
            # Observation only: do not wait here for reuse to become safe.
            assert not prev or self.m.frames >= prev
            if prev:
                assert digest(cpu.mem_read(ya, Y_SIZE)) == self.inputs[prev - 1]['y_sha256']
            else:
                assert cpu.mem_read(ya, SIZE) == POISON * SIZE
            y, source_hash = self.source(n, source)
            r.dev.targets = list(zip(pair, (Y_SIZE, C_SIZE)))

            def trigger():
                if r.case == 'repeat' and n == 31:
                    r.dev.io.clear()
                    status = self.inputs[-1]['status']
                    r.events.append(dict(event='repeat', status=status, sets=r.irq(status)))
                else:
                    r.tick()

            d, payload = r.submit(n, trigger)
            lv, submit = r.events[-2:]
            assert lv['status'] == (0, 0, 0x7fc if n % 4 == 0 else 0x7bc)
            assert word(self.t, r.reg.handler_context + 0x90) == int(n % 4 == 0)
            assert (r.group, 0x02000000) in lv['sets']
            # Reads of IIP control tables in guest RAM are not image transfers.
            io = [op for op in r.dev.io if not (op[0] == 'read' and 0xc0000000 <= op[1] < 0xc3000000)]
            active = bytes(cpu.mem_read(ya, Y_SIZE))
            chroma = bytes(cpu.mem_read(ca, C_SIZE))
            for start, end in ((ya + Y_SIZE, ca), (ca + C_SIZE, ya + SIZE)):
                assert cpu.mem_read(start, end - start) == POISON * (end - start)
            desc = r.src.get('source_descriptor')
            layout = {} if desc is None else dict(pitch=desc['pitch'][0],
                gap=desc['planes'][1] - desc['planes'][0])
            fresh = fresh_output(io, pair, y, active, chroma, source, expected_c=self.expected_c, **layout)
            self.inputs.append(dict(
                generation=n, y=ya, c=ca, y_sha256=digest(active), fresh=fresh,
                previous=prev, slot=slot, source_sha256=source_hash, c_sha256=digest(chroma),
                expected_y=digest(y), transactions=len(io), row=row, status=lv['status'],
                writes=sum(op[0] == 'write' for op in io), frames=self.m.frames,
                submit=submit, lv=lv, pool=r.counts()))
            if not fresh and not self.cached(n, io, y, active, chroma):
                raise Stale(n, self.inputs[-1], len(io), io[:2])
            assert lv['result'] == int(not fresh) and lv['path'] == 'w1<35<48<2d<(10000000)w8'
            self.last[ya] = n
        cpu.context_restore(old)
        select_task(self.t, r.wait, current)
        return p.accepted(n, d, payload)
