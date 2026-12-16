"""F12 from the bound IPCU guest through the two live IIP reports.

No direct listener call or event injection. The optional single-source IRQ
probe is a separate, terminal control, never a continuation input.
"""

import ctypes as ct
from hashlib import sha256

from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_READ

from avc_producer_config import descriptor
from avc_producer_stream import Producer, frame_addresses
from avc_w8_graph import states
from avc_w8_mipu import H, Mipu, PITCH, RH, RW, STRIDE, W
from avc_w8_port import ARG, FOLLOW, FRAME, GRAPH, NEXT_WAIT, PLANE_SPAN, Port
from avc_w8_prepared import SCRATCH
from movie_iip_model import IIP, ports
from trace_card_wait import select_task
from trace_frame_identity import IIP as IRQ, MIPU
from trace_iip_completion import parked_wait, wait_state
from trace_mipu_wait import (CLEAR, LR, PC, R0, R1, R2, R3, R4, R5, SET, SP, STOP,
                             WAIT, code_hooks, registers, word)

# Type-8 builder, stream reset, IIP scheduler dispatch, request bank 0.
SITES = {
    'C1.62': (0x102bb34c, 0x10265898, 0x10389f74, 0xc1d4f5c8),
    'C1.70': (0x102bb700, 0x102659d4, 0x1038ac88, 0xc1d52048),
}
MASK = 0x81000000
BIT = 0x01000000
META = 0xc18094e4
IRQ_MAP = 0xc1801e38


def digest(buf):
    return sha256(buf).hexdigest()


def surface(t, base, pitch, width, rows):
    data = bytes(t.cpu.mem_read(base, pitch*rows))
    return data if pitch == width else b''.join(data[y*pitch:y*pitch+width] for y in range(rows))


def image(t, pair, width=W, rows=H, pitch=STRIDE):
    return [digest(surface(t, a, pitch, width, n)) for a, n in zip(pair, (rows, rows//2))]


def services(flags, first):
    return [(op, args[:3] if op == WAIT else args[:2], limit)
            for _, op, args, limit in flags.calls[first:] if op in (SET, WAIT, CLEAR)]


class ObservedPort(Port):
    """Fingerprint both request windows at the actual SEND boundary."""

    def inspect(self, variant):
        self.payloads = []
        return super().inspect(variant)

    def mark(self, label, **extra):
        super().mark(label, **extra)
        if label not in ('parked', 'next_send'):
            return
        t, report = self.t, self.payload.report()
        ref = report['payload']
        addr, size = ref['address'], ref['size']
        raw, _, frame = t.unpack(report['pack_source'], '3I')
        assert frame == frame_addresses(self.subject)[0] and raw == word(t, frame+0x68)
        self.payloads.append(dict(frame=frame, raw=raw, start=addr, size=size,
                                  sha256=digest(t.cpu.mem_read(addr, size)),
                                  rows=digest(t.cpu.mem_read(ref['first_row'], report['table']['rows_span'])),
                                  status=word(t, addr+8), ns=self.peer_device.now))

    def stop(self, **extra):
        super().stop(payloads=self.payloads, **extra)


class AckCut(ObservedPort):
    second_ack_only = True


class Lane(ObservedPort):
    def inspect(self, variant):
        self.trial = variant
        self.type8, self.reset, self.dispatch, self.bank = SITES[self.build]
        self.callback, _, self.binding, self.cell0 = FOLLOW[self.build]
        self.cleared = self.starting = False
        self.listeners, self.writes, self.suspended = [], [], []
        self.calls_irq, self.resets, self.packets = [], [], []
        self.decisions = []
        self.irqs, self.live, self.flow = [], [], []
        self.saved, self.replies, self.gates = {}, [], []
        self.config_callbacks = (MIPU[self.build].image_event, self.callback+0x1518)
        # Observe both mailbox publications, including re-use by START.
        t, a = self.t, self.aux
        sites = (self.type8+0x20, self.type8+0x22, self.type8+0x2c,
                 self.reset, self.reset+0x7e, a.receive, a.activate, *self.config_callbacks,
                 self.callback, a.image_handler, a.irq_dispatch, self.worker+0x32a,
                 self.dispatch, self.dispatch+0x72, self.dispatch+0x7e,
                 a.dispatch_request-0x226a, self.callback+0x16, self.callback+0x2c,
                 a.dispatch_request, a.dispatch_request+0x18)
        self.frame_flags = []

        def observe(cpu, kind, addr, width, value, unused):
            read = kind == UC_MEM_READ
            v = int.from_bytes(cpu.mem_read(addr, width), 'little') if read else value
            self.frame_flags.append((self.stage, cpu.reg_read(PC), 'R' if read else 'W', addr, width, v))

        hook = t.cpu.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, observe,
                              begin=FRAME+0x30, end=FRAME+0x37)
        try:
            with code_hooks(t, dict.fromkeys(sites, self.trace_site)):
                return super().inspect('bind')
        finally:
            t.cpu.hook_del(hook)

    def trace_site(self, cpu, pc, width, unused):
        t, a = self.t, self.aux
        args = registers(cpu, R0, R1, R2, R3)
        if pc in self.config_callbacks:
            self.replies.append((pc, *args, cpu.reg_read(LR) & ~1))
        elif pc == self.reset:
            self.resets.append(dict(entry=pc, caller=cpu.reg_read(LR) & ~1, args=args,
                                    frame=word(t, args[0]+12)))
        elif pc == self.reset+0x7e:
            self.resets[-1].update(store=pc, target=args[1]+0x48, value=args[2])
        elif pc in (self.type8+0x20, self.type8+0x22, self.type8+0x2c):
            desc = cpu.reg_read(R5)
            self.listeners.append((pc, args[0], desc, t.unpack(desc, '3I')))
        elif pc in (self.callback+0x16, self.callback+0x2c):
            self.decisions.append((pc, *args, cpu.reg_read(R5), word(t, self.cell0+0xac)))
        elif pc == a.receive:
            msg = args[0]
            self.packets.append(dict(receive=pc, message=msg, words=t.unpack(msg+8, '5I')))
        elif pc == a.activate:
            self.packets[-1].update(job=args[0], command=args[1], activate=pc)
        else:
            self.calls_irq.append((pc, *args, cpu.reg_read(LR) & ~1))

    def until(self, start, stop):
        # Observe the actual BL and return. A monolithic Unicorn window can
        # skip the first three instructions after the Thumb IT/STM clear on
        # C1.62. Do not repair the missing stores by filling in a callback.
        if stop == self.aux.send and not self.cleared:
            call = self.type8+14
            super().until(start, call)
            cpu = self.t.cpu
            address, length = registers(cpu, R0, R1)
            assert length == 64
            super().until(call, call+4)
            assert registers(cpu, PC, R0) == (call+4, address+length)
            assert not any(cpu.mem_read(address, length))
            self.cleared = (call, address, length, call+4)
            start = call+4
        super().until(start, stop)
        if self.starting and stop in (self.worker+0x102, self.reg.task_setup-0xad6):
            t, task = self.t, self.current
            tc = word(t, self.wait.current)
            assert t.unpack(tc+0x2b, 'B') == (1,)
            assert t.cpu.reg_read(PC) == stop
            item = dict(task=task, tc=tc, pc=stop, sp=t.cpu.reg_read(SP), state=1,
                        request=self.transfers[-1]['header'], queue=self.transfers[-1]['queue'])
            self.suspended.append(item)
            self.saved[task] = t.cpu.context_save()

    def call(self, start, stop=STOP, *args, **kw):
        if self.starting and start in (self.p.job_loop, self.p.aux_loop) and args[0] in (*self.jobs, self.primary):
            self.current = args[0]
            select_task(self.t, self.wait, self.start_tcbs[self.current])
        super().call(start, stop, *args, **kw)

    def start_stream(self):
        # Separate bootstrap storage, like the controller guest. Never turn
        # an existing waiter into a runnable thread.
        self.start_tcbs = {obj: SCRATCH+0x100*i for i, obj in enumerate((*self.jobs, self.primary), 8)}
        for tc in self.start_tcbs.values():
            assert not any(self.t.cpu.mem_read(tc, 0x100))
            self.t.put(tc+0x2b, 'B', 1)
        self.starting = True
        super().start_stream()
        self.starting = False

    def builder(self, start):
        r = super().builder(start)
        t = self.t
        raw = r['raw']
        self.inputs = []
        for obj in raw:
            record, index, addr = t.unpack(obj+4, '3I')
            assert t.unpack(obj+0x24, 'BB7HI') == (2, 0, PITCH, RW, RH, RW, RH, 0, 0, addr)
            assert t.unpack(record, '2I') == (addr, 0x188dc00)
            self.inputs.append((obj, record, index, addr))
        copies = r['w8_pending']
        planes = [t.unpack(o+0x2c, '2I') for o in copies]
        assert len(set(copies)) == 4 and planes[2:] == planes[:2]
        slots = [dict(planes=p, span=t.unpack(word(t, o+4), '2I')) for o, p in zip(copies[:2], planes)]
        assert all(s['span'] == (s['planes'][0], PLANE_SPAN) for s in slots)
        # Bind before either MIPU worker runs its configuration. Only the FE
        # sensor scene, memory and model tables are supplied by the bench.
        self.sensor = Mipu(self, raw_addresses=tuple(v[3] for v in self.inputs), slots=slots)
        return r

    def more(self, first, last):
        super().more(first, last)
        if last == 12:
            self.gate_snapshot('factory')

    def gate_snapshot(self, stage):
        t = self.t
        self.gates.append((stage, word(t, FRAME+0x30), word(t, FRAME+0x34), word(t, FRAME+0x270),
                           word(t, ARG+4), word(t, ARG+0x6c), t.unpack(ARG+0x74, 'B')[0]))

    def resume_tasks(self):
        t, k = self.t, self.wait
        for item in self.suspended:
            obj, tc, pc = item['task'], item['tc'], item['pc']
            is_iip = obj in self.jobs
            handle = word(t, obj+(0x2c if is_iip else 0x14c))
            assert t.unpack(tc+0x2b, 'B') == (1,)
            select_task(t, k, tc)
            t.cpu.context_restore(self.saved[obj])
            assert registers(t.cpu, PC, SP) == (pc, item['sp'])
            off = len(self.flags.calls)
            self.until(pc, k.parked)
            wait = parked_wait(t, self.flags, handle, 10 if is_iip else 0x150, 1, task=tc)
            item.update(park=k.parked, wait=wait, state_at_wait=wait_state(t, self.flags, wait),
                        services=services(self.flags, off))
            t.on_irq_stack(k.unlock, k.lock, thumb=False)
            self.idle_task()

    def develop(self):
        s, t = self.sensor, self.t
        read = s.lib.w8_read
        raw = tuple(read(0x310+i*4) for i in range(4))
        pairs = [(read(0x488+i*4), read(0x498+i*4)) for i in range(4)]
        assert raw == s.raw_addresses and pairs == s.pairs*2
        before = [image(t, p) for p in s.pairs]
        assert s.writes[-1][1:] == (8, 1)
        registers_used = [(pc, off, v) for pc, off, v in s.writes if off in (
            8, 0x48, 0x300, 0x30c, 0x400, 0x40c, 0x4c8) or 0x310 <= off < 0x320 or 0x488 <= off < 0x4a8]
        events = []
        assert not s.io and s.lib.w8_generation() == 0
        for name in ('job', 'first'):
            if self.trial == 'no_develop' or (name == 'first' and self.trial == 'no_stream'):
                break
            s.io.clear()
            assert s.lib.w8_fire(int(name == 'job'), 1) == 1
            if s.error:
                raise s.error
            events.append(dict(io=s.check_bus(name), generation=s.lib.w8_generation(),
                               status=read(0x24), at_first_write=s.status_at_write[-1],
                               first=s.io[0], first_w8=next(x for x in s.io if x[1] == pairs[0][0]),
                               last=s.io[-1],
                               planes=[image(t, p) for p in s.pairs]))
        return dict(scene=digest(s.raw.tobytes()), raw=self.inputs, pairs=pairs,
                    setup=registers_used, before=before, events=events)

    def setup_live(self):
        # Decode the programmed ring, not an address list inferred from F12.
        t, d = self.t, self.dev
        read = lambda off: d.read(IIP+off)
        self.rows = [[read(0x2200+i*64+w*4) for w in range(9)] for i in range(4)]
        windows = ports(dict(mmio=[dict(address=IIP+o, value=v) for _, o, v in self.mmio]))
        self.win = {w['channel']: w for w in windows}
        self.targets = []
        d.targets = []
        self.map_rows(self.rows[:2])
        self.setup = dict(cards=[descriptor(t, r['card_a8']) for r in self.at_start['refs'][:2]],
                          rows=self.rows, windows=windows, channels=[(o, read(o)) for o in
                          (0x10, 0x14, 0x2000, 0x2010, 0x2014, 0x2100, 0x2110, 0x2114, 0x2608, 0x2648)],
                          masks=t.unpack(META+0x30, '2I'), adapter=word(t, META+0x20),
                          table=t.unpack(IRQ_MAP, '30I'), jobs=[])
        for i, job in enumerate(self.jobs, 8):
            cell = self.bank+0x30*i+0x28
            msg = word(t, cell)
            desc = word(t, msg+0x14)
            assert word(t, job+0x3c) == desc+0x40
            self.setup['jobs'].append(dict(index=i, task=job, config=t.unpack(job+0x34, '3B'),
                                           cell=cell, packet=msg, message=t.unpack(msg+8, '5I'),
                                           descriptor=desc, fields=t.unpack(desc, '3I'),
                                           list=word(t, job+0x3c), header=t.unpack(desc+0x40, '3I')))

    def map_rows(self, rows):
        t, d = self.t, self.dev
        for row in rows:
            outputs = []
            for ch in (3, 4, 5, 6):
                w = self.win[ch]
                width, h = w['extent']
                assert w['pitches'] == [width, width] and w['offsets'] == [0, 0]
                dst = [row[ch]+off for off in w['planes']]
                assert w['control'] == 0x9000201 and dst[0] == row[ch]
                for base, n in zip(dst, (h, h//2)):
                    lo, hi = base & ~4095, (base+n*width+4095) & ~4095
                    for a, b, _ in sorted(t.cpu.mem_regions()):
                        if b < lo or a >= hi:
                            continue
                        if a > lo:
                            t.cpu.mem_map(lo, a-lo)
                        lo = max(lo, b+1)
                    if hi > lo:
                        t.cpu.mem_map(lo, hi-lo)
                    d.targets.append((base, n*width))
                outputs.append((dst, width, h))
            self.targets.append(outputs)

    def active_outputs(self, index):
        return self.targets[index]

    def live_tick(self, index):
        d = self.dev
        assert not any(d.status()) and not any(self.avc.inputs)
        row = self.rows[index]
        src = self.sensor.pairs[index % 2]
        before = image(self.t, src)
        off = len(d.io)
        d.lib.probe_live((ct.c_uint32*64)(*self.avc.inputs))
        if d.error:
            raise d.error
        assert not d.denied and d.lib.probe_level() == 1
        rows = [[d.read(IIP+0x2040+ch*0x100+i*4) for i in range(9)] for ch in (0, 1)]
        assert rows == [row, row]
        outputs = [(i, d.lib.probe_output_path(i).decode(), d.lib.probe_output_result(i),
                    d.lib.probe_output_why(i).decode()) for i in range(8)]
        activity = d.io[off:]
        assert image(self.t, src) == before
        reads = [(i, a, n) for i, (op, a, n) in enumerate(activity)
                 if op == 'read' and src[0] <= a < src[0]+PLANE_SPAN]
        assert all(op == 'write' or src[0] <= a < src[0]+PLANE_SPAN or
                   0xc2bb0000 <= a < a+n <= 0xc2bc0000 for op, a, n in activity)
        # Match every scheduled row, including narrow/full-width passes and C.
        active = self.active_outputs(index)
        expected = [(base+y*STRIDE, width)
                    for _, w, height in active
                    for width, h in [(W, H) if w == 1024 else (w, height)]
                    for base, nr in zip(src, (h, h//2)) for y in range(nr)]
        assert sorted((a, n) for _, a, n in reads) == sorted(expected)
        writes = [(a, n) for op, a, n in activity if op == 'write']
        destinations = []
        for pair, width, h in self.targets[index]:
            destinations.append(dict(pair=pair, width=width, height=h, sha256=image(self.t, pair, width, h, width)))
        assert sorted(writes) == sorted((base+y*w, w) for pair, w, h in active
                                       for base, nr in zip(pair, (h, h//2)) for y in range(nr))
        crop = image(self.t, src, 1920, 1080, STRIDE)
        card = self.targets[index][0][0]
        card_io = [(i, a, n) for i, (op, a, n) in enumerate(activity)
                   if op == 'write' and card[0] <= a < card[1]+1920*540]
        self.live.append(dict(crop=crop, row=index, first_card=card_io[0], last_card=card_io[-1], selected=rows, status=d.status(), level=d.lib.probe_level(),
                              outputs=outputs, transfers=len(activity), bus=digest(repr(activity).encode()),
                              first_w8=reads[0], last_w8=reads[-1], reads=len(reads), writes=len(writes),
                              first_write=writes[0], src=src, sha256=before,
                              destinations=destinations, generation=self.sensor.lib.w8_generation(),
                              peer_hits=self.sensor.lib.w8_hits()))

    def event(self, label):
        t = self.t
        self.flow.append(dict(step=label, ticks=self.clock.snapshot()['now'], ns=self.peer_device.now,
                              group=self.group, state=wait_state(t, self.flags, self.barrier),
                              pattern=word(t, self.barrier['pattern_output']),
                              count=word(t, self.cell0+0xac), pending=word(t, self.cell0+0x90),
                              status=self.dev.status(), irq=self.dev.lib.probe_level(),
                              skip=word(t, ARG+4), worker_states=[t.unpack(r['tc']+0x2b, 'B')[0]
                                                               for r in self.suspended]))

    def deliver_image(self, name, conditional=None):
        t, d = self.t, self.dev
        start, first, before = len(self.calls_irq), len(self.flags.calls), len(self.mmio)
        decision = len(self.decisions)
        status = d.status()
        if conditional is None:
            assert d.lib.probe_level() and any(status)
        else:
            assert self.trial == 'filter' and not any(status)
            status = conditional
        saved = t.cpu.context_save()
        try:
            # Same IRQ boundary as Producer.tick: present the device's three
            # status words, not the listener or the scheduler's report.
            Producer.irq(self, status)
        finally:
            t.cpu.context_restore(saved)
        self.irqs.append(dict(name=name, ticks=self.clock.snapshot()['now'], ns=self.peer_device.now,
                              mark=word(t, self.cell0+0x78), count=word(t, self.cell0+0xac),
                              group_bits=self.flags.bits(self.group), pending=word(t, self.cell0+0x90),
                              entry=IRQ[self.build].irq, status=status, w1c=self.mmio[before:],
                              path=self.calls_irq[start:], decisions=self.decisions[decision:],
                              services=services(self.flags, first)))
        if name != 'after_terminal':
            self.event(name)

    def resolve_lane(self, wait):
        self.barrier = wait
        t = self.t
        self.event('parked')
        self.resume_tasks()
        self.event('workers')
        self.setup_live()
        self.deliver_image('start_flag')
        if self.trial == 'filter':
            # Isolated bit-2 listener arm: derive the raw IRQ source from
            # the actual table. Not an output emitted by the model.
            pairs = self.setup['table']
            assert (0x40, 4) in list(zip(pairs[::2], pairs[1::2]))
            self.deliver_image('conditional_bit6', (0, 0, 0x40))
            self.finish(None, None)
        self.producer = self.develop()
        self.event('before_lv')
        self.live_tick(0)
        self.deliver_image('first')
        self.live_tick(1)
        self.event('second_held')
        due = t.unpack(wait['task']+0x60, 'Q')[0]
        assert not self.clock.dispatch_at(due-1)
        self.event('last_tick')
        if self.trial in ('late', 'held'):
            assert not self.clock.dispatch_at(due)
            self.event('expired')
        else:
            self.deliver_image('second')

    def follow_next(self):
        # If the second LV interrupt was withheld, service it (or leave it
        # pending) only AFTER F12 has taken the timeout and cleared its bit.
        t, k = self.t, self.wait
        before = self.flags.bits(self.group)
        if self.trial == 'late':
            self.deliver_image('after_terminal')
        carry = self.flags.bits(self.group)
        first = self.send_next()
        self.fire()
        self.interrupt(0, 'ack13')
        self.resume_wait(first, self.route.post+0x4a)
        self.until(self.route.post+0x4a, k.parked)
        second = self.park(first[0]['task'], self.reply_group, timeout=10000)
        self.interrupt(1, 'rx13')
        self.resume_wait(second, self.payload.s.sender+0x4c)
        self.finish_sender()
        self.until(self.gs.complete, self.gs.receiver+0x20)
        f, g, a = frame_addresses(13)
        self.receiver(13, (2, 0), self.gs.complete)
        self.until(self.gs.complete, self.gs.receiver+0x20)
        branch = NEXT_WAIT[self.build]
        tc, packet = self.receiver(13, (3, 0), branch)
        dest = t.cpu.reg_read(SP)
        assert registers(t.cpu, R1, R2) == (MASK, dest) and word(t, dest) == MASK
        self.until(branch, k.parked)
        state = t.unpack(tc+0x2b, 'B')[0]
        result = dict(before=before, carry=carry, identity=(f, g, a), tc=tc, packet=packet,
                      wait=self.flags.calls[-1], initial=MASK, state=state,
                      pattern=word(t, dest), pending=self.dev.status())
        if state == 2:
            parked_wait(t, self.flags, self.group, MASK, 1, task=tc, timeout=1000)
        else:
            assert state == 1
            t.advance(k.parked, branch+4)
            result.update(returned=t.cpu.reg_read(R0), output=word(t, dest))
            self.until(branch+4, self.gs.complete)
            result.update(completion=registers(t.cpu, R0, R1), skip=word(t, a+4))
        result.update(bits=self.flags.bits(self.group), count=word(t, self.cell0+0xac))
        return result

    def continue_graph(self):
        t = self.t
        self.gate_snapshot('lane1_done')
        self.at_start = self.references()
        self.arm = self.hits[:]
        assert not self.calls_irq
        cut, end = len(self.pool_watch.events), len(self.observed)
        offset = len(self.flags.calls)
        gate, lane = t.s.event_a8, NEXT_WAIT[self.build]
        points = (lane+4, lane+0x20, lane+0x2c, lane+0x56, lane+0x6e, lane+0x82,
                  gate, gate+0x10, gate+0x12, gate+0x2c, t.s.submit, self.pool_watch.s.single_gate)
        self.route_log = []

        def observe(cpu, pc, width, unused):
            self.route_log.append((pc, *registers(cpu, R0, R1, R4), word(t, FRAME+0x30),
                                   word(t, ARG+4), word(t, self.cell0+0x90)))

        def write(cpu, kind, addr, width, value, unused):
            self.writes.append((cpu.reg_read(PC), addr, width, word(t, addr), value))

        def park_guard(cpu, pc, width, unused):
            tc = word(t, self.wait.current)
            if t.unpack(tc+0x2b, 'B') == (2,):
                raise AssertionError(('unexpected unserved wait', self.stage, self.flags.calls[-1]))

        hook = t.cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=self.cell0+0x90, end=self.cell0+0x93)
        try:
            # Explicit stops at k.parked are excluded by Unicorn; refuse
            # to run through a sleeping TCB on any subsequent node.
            with code_hooks(t, {**dict.fromkeys(points, observe), self.wait.parked: park_guard}):
                graph = super().continue_graph()
        finally:
            t.cpu.hook_del(hook)
        tail = self.references()
        assert states(t, GRAPH) == [3]*11
        changes = [r for l, r in zip(self.at_start['refs'], tail['refs']) if l != r]
        assert all(tail[k] == self.at_start[k] for k in ('ac', 'w8', 'pending', 'sources'))
        graph.update(changes=changes, active=tail['active'], route=self.route_log, writes=self.writes,
                     visits=self.observed[end:], operations=self.pool_watch.events[cut:],
                     flags=services(self.flags, offset), later_alias=tail['refs'][4],
                     final_bits=self.flags.bits(self.group))
        self.gate_snapshot('terminal')
        follow = self.follow_next() if self.trial not in ('no_stream', 'no_develop') else None
        self.finish(graph, follow)

    def finish(self, graph, follow):
        for item in self.suspended:
            item['final'] = wait_state(self.t, self.flags, item['wait'])
        self.stop(setup=self.setup, packets=self.packets, replies=self.replies, binding=self.arm,
                  cleared=self.cleared, gates=self.gates,
                  listeners=self.listeners, resets=self.resets, workers=self.suspended,
                  irqs=self.irqs, flow=self.flow, counter=self.counter, graph=graph,
                  follow=follow, live=self.live, producer=getattr(self, 'producer', None),
                  initial=self.at_start, fields=self.fields, frame_flags=self.frame_flags)
