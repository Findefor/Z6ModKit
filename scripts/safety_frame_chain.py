"""One FIFO per experiment, with schedule labels assigned only by the observer."""

import ctypes as ct
import json

from unicorn import UC_HOOK_MEM_WRITE

from avc_producer_stream import frame_addresses
from avc_w8_graph import WORK_BASE, states
from avc_w8_lane import BIT, MASK, ObservedPort, image
from avc_w8_mipu import BASE as MIPU_BASE, MIPU, scene
from avc_w8_port import NEXT_WAIT, PLANE_SPAN
from avc_w8_prepared import SCRATCH
from avc_w8_wake import SOURCE_GATE
from check_pool_origin import contents
from check_w8_admission import Boundary, NODES
from movie_iip_model import IIP
from trace_iip_completion import wait_state
from trace_mipu_wait import PC, R0, R1, R2, R5, SET, SP, WAIT, code_hooks, registers, word
import check_safety_late_event as late
import check_w8_port as port

# Names describe host order only; there are no injected frame tags or guest result stores.
BURST = {'overlap17': 1, 'four': 4, 'five': 5, 'six': 6}
STREAM = ('current', 'shift', 'overlap', 'gap', 'change', *BURST)
REALIGN = {'gap': 15, 'overlap': 15, **dict.fromkeys(BURST, 17)}
RELEASE = {'long': 16, 'long18': 18, 'resume18': 18}
IMAGE = ('held', 'after_clear', 'after_store', 'timeout_first', 'irq_first', *RELEASE) + STREAM
REPLY = ('normal', 'silent', 'delay14', 'delay16', 'pipeline', 'drain', 'overwrite')
EXTEND = STREAM + ('pipeline', 'drain', 'long18', 'resume18')
LAST = 22
LANE4_COMPARE = {'C1.70': 0x1026a340, 'C1.62': 0x1026a204}
AUX_MASK = {(4, 2): 0x80800000, (0, 2): 0x80400000}


class Bypass(Exception):
    """Observed the non-waiting +90 decrement rather than a WAIT call."""


class DownstreamWait(Exception):
    """Stop *before* executing the sleep instruction for an additional real wait."""


class Continuation:
    last_factory = LAST + 1

    def call(self, start, *args, **kwargs):
        # The original factory uses WORK_BASE+0x1000 before workers become live.
        # Its scratch overlaps the now-live TCB slab. Move only this host stack.
        if getattr(self, 'extra_factory', False) and start == self.admission['factory']:
            kwargs['stack'] = SCRATCH + 0xb000
        return super().call(start, *args, **kwargs)

    def sample(self, n):
        f, _, a = frame_addresses(n)
        t = self.t
        return dict(owner=t.unpack(f+12, 'B')[0], member=word(t, a+0x6c),
                    skip=word(t, a+4), raw=word(t, f+0x68), mirror=word(t, f+0x130),
                    w8=word(t, f+0x94), ac=word(t, f+0xac), card=word(t, f+0xa8),
                    gate=word(t, f+0x30))

    def guard(self, cpu, pc, width, unused):
        # Deliberate stops at this PC are excluded by Unicorn. Never run through
        # a sleeping worker in a supposedly straight-through receiver call.
        if self.t.unpack(word(self.t, self.wait.current)+0x2b, 'B') == (2,):
            raise DownstreamWait

    def complete(self, n, key):
        g = frame_addresses(n)[1]
        assert registers(self.t.cpu, R0, R1) == (key[0] << 28 | key[1] << 24, g)
        self.until(self.gs.complete, self.gs.receiver+0x20)

    def terminal(self, n, row):
        t = self.t
        start = len(self.observed)
        row['down'] = []
        self.complete(n, (3, 0))
        self.scheduler()
        for batch in (NODES[4:5], ((4, 2), (0, 2), (5, 2)), ((5, 3), (0, 3))):
            for key in batch:
                offset = len(self.flags.calls)
                self.stage = 'node%d.%d' % key
                parked_at = None
                try:
                    self.receiver(n, key, self.gs.complete)
                except DownstreamWait:
                    assert key in AUX_MASK and t.cpu.reg_read(PC) == self.wait.parked
                    tc = word(t, self.wait.current)
                    assert tc == WORK_BASE+0x100*(NODES.index(key)+2)
                    # LR of the Thumb wait wrapper, not the inner SVC return.
                    sp = t.cpu.reg_read(SP)
                    pc = word(t, sp+0x3c) & ~1
                    parked_at = pc
                    parked = self.park(tc, self.group, AUX_MASK[key], timeout=1000)
                    if key == (0, 2) and (self.scenario in STREAM or
                                          (self.scenario == 'resume18' and n >= 18)):
                        self.mipu_service(row)
                    else:
                        self.expire(parked[0])
                    self.resume_wait(parked, pc)
                    self.until(pc, self.gs.complete)
                self.complete(n, key)
                for _, op, args, wait in self.flags.calls[offset:]:
                    if op == WAIT and args[0] == self.group and args[1] != 0xffffffff:
                        assert AUX_MASK[key] == args[1] and wait == 1000
                        row['down'].append((key[0], parked_at, word(t, frame_addresses(n)[2]+4)))
            self.scheduler()
        g = frame_addresses(n)[1]
        assert states(t, g) == [3]*11
        visits = self.observed[start:]
        assert [x[0] for x in visits] == [self.excluded['terminal']] and visits[0][2] == g
        post = self.sample(n)
        pre = self.before[n]
        assert pre['member'] == 4 and not pre['skip'] and not pre['gate']
        assert all(pre[k] for k in ('w8', 'ac', 'card'))
        assigned = self.ledger[n-8]
        assert assigned['n'] == n and pre['raw'] == assigned['frame_raw']
        assert all(pre[k] == assigned[k] for k in ('w8', 'ac', 'card'))
        assert post == dict(pre, owner=pre['owner'] & ~2, member=0, skip=post['skip'],
                            **({k: 0 for k in ('w8', 'ac', 'card')} if post['skip'] else {}))
        row.update(terminal_skip=post['skip'], owners=[pre['owner'], post['owner']],
                   tick=self.clock.snapshot()['now'])

    def supply(self, n):
        """One more stock factory invocation releases the previous FIFO head."""
        assert n >= 18 and not contents(self.t, self.s.ready)
        size = len(NODES)*0x100
        tcbs = bytes(self.t.cpu.mem_read(WORK_BASE+0x200, size))
        self.extra_factory = True
        self.more(n+1, n+1)
        self.extra_factory = False
        assert bytes(self.t.cpu.mem_read(WORK_BASE+0x200, size)) == tcbs
        assert contents(self.t, self.s.ready) == [frame_addresses(n)[0]]

    def send_frame(self, n):
        """As in Port.send_next, but use the observed FIFO head, not a fixed F13."""
        t = self.t
        self.subject, self.stage = n, f'F{n}'
        if self.flags.bits(self.admission['worker_group']):
            self.call(self.d.worker, self.d.worker+0x1c, self.d.worker_context)
        self.scheduler()
        f, g, a = frame_addresses(n)
        ready = contents(t, self.s.ready)
        assert ready and ready[0] == f
        self.call(self.cap.entry, SOURCE_GATE[self.build].send+2)
        assert contents(t, self.s.ready+32) == [f]
        for h, obj in zip(self.handles, self.tasks_ready):
            if self.flags.bits(h):
                self.call(self.d.worker, self.d.worker+0x1c, obj)
        self.receiver(n, (0, 0), self.gs.complete)
        self.complete(n, (0, 0))
        tc, packet = self.receiver(n, (1, 0), self.route.post)
        request = self.payload.report()
        assert word(t, request['pack_source']+8) == f
        command = t.unpack(t.cpu.reg_read(R1), '3I')
        assert command == (2, 0, request['payload']['address'])
        self.until(self.route.post, self.wait.parked)
        first = self.park(tc, self.port_group)
        self.mark('next_send', task=tc, packet=packet, identity=(f, g, a), command=command,
                  refs=self.references()['refs'][n-12], raw=word(t, request['pack_source']),
                  busy=word(t, self.payload.s.envelope), wait=first[0], state=first[1])
        return first

    def exchange(self, n, first):
        t, peer = self.t, self.peer_device
        case = self.scenario
        assert peer.deadline == (n-11)*50000 and not peer.irq[0]
        # IIP experiments use only normal, fresh command exchanges. IPCU
        # experiments have no LV turns. Never infer origin from a zero echo.
        early = case == 'pipeline' or (case == 'drain' and n <= 15)
        release = {'delay14': 14, 'delay16': 16}.get(case, 0)
        ack_only = case == 'silent' or n <= release or (case == 'drain' and n == 15)
        pending = peer.irq[1]
        start = len(self.effects)
        if early:
            assert pending and not self.flags.bits(self.reply_group)
            self.interrupt(1, 'old')
            assert wait_state(t, self.flags, first[0]) == first[1]
        peer.fire(ack_only=ack_only)
        level = peer.irq[1]
        self.interrupt(0, f'ack{n}')
        self.resume_wait(first, self.route.post+0x4a)
        assert t.cpu.reg_read(R0) == 1
        pc = self.payload.s.sender+0x4c
        assert bool(self.flags.bits(self.reply_group) & 1) == early
        fired = False
        if early:
            self.until(self.route.post+0x4a, pc)
        else:
            self.until(self.route.post+0x4a, self.wait.parked)
            second = self.park(first[0]['task'], self.reply_group, timeout=10000)
            if case == 'silent' or n < release:
                self.expire(second[0])
            else:
                self.interrupt(1, f'rx{n}')
                fired = True
            self.resume_wait(second, pc)
        ret = t.cpu.reg_read(R0)
        self.finish_sender()
        result = self.steps[-2]['result']
        writes = [pc for _, pc, op, addr, _, _ in self.effects[start:]
                  if addr == self.payload.s.envelope + 20 and op == 'W']
        assert len(writes) == result == ret == int(early or fired)
        assert not self.flags.bits(self.reply_group) and not self.steps[-2]['busy']
        self.complete(n, (1, 0))
        self.receiver(n, (2, 0), self.gs.complete)
        self.complete(n, (2, 0))
        return dict(incoming=pending, early=early, reply_generated=not ack_only, at_ack=level,
                    delivered=fired, builder=result, stores=writes, outgoing=peer.irq[1])

    def image_wait(self, n, row):
        t, branch = self.t, NEXT_WAIT[self.build]
        row.update(before=self.flags.bits(self.group), pending=self.count())

        def bypass(cpu, pc, width, unused):
            raise Bypass

        start = len(self.flags.calls)
        try:
            with code_hooks(t, {branch-0x14: bypass}):
                tc, _ = self.receiver(n, (3, 0), branch)
        except Bypass:
            assert t.cpu.reg_read(PC) == branch-0x14
            self.until(branch-0x14, self.gs.complete)
            assert all(op != WAIT or args[:2] != (self.group, MASK)
                       for _, op, args, _ in self.flags.calls[start:])
            row.update(parked=None, returned=None, output=None, lane_skip=self.sample(n)['skip'])
            return
        dest = t.cpu.reg_read(SP)
        assert registers(t.cpu, R1, R2) == (MASK, dest) and word(t, dest) == MASK
        self.until(branch, self.wait.parked)
        state = t.unpack(tc+0x2b, 'B')[0]
        assert self.flags.calls[-1][2][:3] == (self.group, MASK, 1)
        row['parked'] = state == 2
        if state == 2:
            parked = self.park(tc, self.group, MASK, timeout=1000)
            if self.scenario in STREAM or (self.scenario == 'resume18' and n > 18):
                self.turn('waiting', row)
            elif n == RELEASE.get(self.scenario):
                self.deliver_image('after_terminal')
                row['old_level'] = self.irqs[-1]['status']
            else:
                self.expire(parked[0])
            self.resume_wait(parked, branch+4)
        else:
            assert state == 1
            t.advance(self.wait.parked, branch+4)
        row.update(returned=t.cpu.reg_read(R0), output=word(t, dest))
        if state == 1 and self.scenario != 'gap' and n == REALIGN.get(self.scenario):
            for _ in range(BURST.get(self.scenario, 1)):
                self.turn('before_clear', row)
        self.until(branch+4, self.gs.complete)
        if state == 1 and (self.scenario == 'shift' or
                           n < REALIGN.get(self.scenario, 0)):
            self.turn('after_store', row)
        row['lane_skip'] = self.sample(n)['skip']

    def count(self):
        return None

    def walk(self, n, turns):
        t = self.t
        with code_hooks(t, {self.wait.parked: self.guard}):
            if turns:
                self.terminal(13, turns[0])
                self.snapshot_row(turns[0])
            end = LAST if self.scenario in EXTEND else 17
            while n <= end:
                if n >= 18:
                    self.supply(n)
                self.before[n] = self.sample(n)
                first = self.send_frame(n)
                result = self.exchange(n, first)
                row = dict(n=n)
                if self.scenario in REPLY:
                    row['ipcu'] = result
                else:
                    assert result['builder'] == 1 and not result['incoming'] and not result['outgoing']
                self.image_wait(n, row)
                self.terminal(n, row)
                self.snapshot_row(row)
                turns.append(row)
                n += 1
        tail = self.balance()
        assert not contents(t, self.s.ready)
        assert not any(self.avc.inputs) and not self.data
        assert len(self.payloads) == end-11
        assert all(a['start'] == self.payloads[0]['start'] for a in self.payloads)
        assert all(a['sha256'] != b['sha256'] for a, b in zip(self.payloads, self.payloads[1:]))
        ledger = [[r['n'], r['frame_raw'], r['ac'], r['w8'], r['card'], r['planes'][0]]
                  for r in self.ledger[4:]]
        raise Boundary(dict(turns=turns, active=tail['active'], pending=tail['pending'],
                            source=tail['sources'][:3], descriptors=ledger,
                            port=bool(self.peer_device.irq[1]), image_status=self.dev.status()))

    def snapshot_row(self, row):
        row.update(bits=self.flags.bits(self.group), final_count=self.count())


class Reply(Continuation, ObservedPort):
    def inspect(self, variant):
        self.scenario = variant
        self.before = {}
        return super().inspect({'normal': 'normal', 'silent': 'ack'}.get(variant, 'held'))

    def next_request(self, variant):
        # The original Port.progress calls this after F12 terminal. Defer
        # F13 until stop() below, so we can also compare the normal arm.
        pass

    def stop(self, **extra):
        old = json.loads(port.TRACE.read_text())[self.build]
        p = old['cases'][self.variant_port]
        assert late.encode(self.steps) == p['steps'][:len(self.steps)]
        assert self.steps[-1]['stage'] == 'terminal'
        assert late.encode(self.irq.ops) == p['operations'][:len(self.irq.ops)]
        assert late.encode(extra['graph']) == old['graph']
        self.walk(13, [])


class Image(Continuation, late.ParkedLane):
    def inspect(self, variant):
        self.scenario = variant
        self.lv = 2
        order = 'irq_first' if variant in STREAM else 'held' if variant in RELEASE else variant
        return super().inspect(order)

    def count(self):
        assert word(self.t, self.cell0+0xac) == 0
        return word(self.t, self.cell0+0x90)

    def mipu_tick(self, change=False):
        s = self.sensor
        assert not s.lib.w8_read(0x24)
        if change:
            s.raw[:] = scene('B')
        s.io.clear()
        gain = 0.5 if self.scenario == 'change' else 1
        assert s.lib.w8_fire(0, gain) == 1
        if s.error:
            raise s.error
        s.check_bus('change' if change else 'steady')

    def mipu_service(self, row):
        # Reuse the pre-existing completion at F13. Subsequent unchanged-key
        # ticks have no producer traffic. Never synthesize a group SET.
        t, s = self.t, self.sensor
        if not s.lib.w8_read(0x24):
            self.mipu_tick()
        status = s.lib.w8_read(0x24)
        assert status == 0x1000
        saved = t.cpu.context_save()
        off = len(self.flags.calls)
        try:
            t.put(MIPU_BASE+0x24, 'I', status)
            t.on_irq_stack(MIPU[self.build].irq[0])
        finally:
            t.cpu.context_restore(saved)
        assert not s.lib.w8_read(0x24)
        sets = [args[1] for _, op, args, _ in self.flags.calls[off:]
                if op == SET and args[0] == self.group]
        assert sets == [0x400000]
        row['mipu'] = s.lib.w8_generation()

    def map_outputs(self, programmed):
        """Extend Lane.setup_live's host mapping without writing guest descriptors."""
        t = self.t
        for ch in (3, 4, 5, 6):
            w = self.win[ch]
            width, h = w['extent']
            if not programmed[ch]:
                continue
            for addr, nr in zip(w['planes'], (h, h//2)):
                base = programmed[ch]+addr
                lo, hi = base & ~4095, (base+nr*width+4095) & ~4095
                for a, b, _ in sorted(t.cpu.mem_regions()):
                    if b < lo or a >= hi:
                        continue
                    if a > lo:
                        t.cpu.mem_map(lo, a-lo)
                    lo = max(lo, b+1)
                if hi > lo:
                    t.cpu.mem_map(lo, hi-lo)
                self.dev.targets.append((base, nr*width))

    def turn(self, slot, row):
        t, d, s = self.t, self.dev, self.sensor
        index = self.lv % 8
        programmed = [d.read(IIP+0x2200+index*64+w*4) for w in range(9)]
        self.map_outputs(programmed)
        if d.status() == (1, 0, 0):
            self.deliver_image('after_terminal')
            assert self.irqs[-1]['services'] == [(SET, (0x1000004, 2), None)]
            row['start_irq'] = True
        assert not any(d.status()) and not any(self.avc.inputs)
        if self.scenario == 'change' and row['n'] == 14:
            self.mipu_tick(change=True)
        hashes = [image(t, pair) for pair in s.pairs]
        assert hashes[0] == hashes[1]
        off = len(d.io)
        d.lib.probe_live((ct.c_uint32*64)(*self.avc.inputs))
        if d.error:
            raise d.error
        assert not d.denied and d.lib.probe_level() == 1
        selected = [[d.read(IIP+0x2040+ch*0x100+w*4) for w in range(9)] for ch in (0, 1)]
        assert selected == [programmed]*2, (index, selected, programmed)
        assert hashes == [image(t, pair) for pair in s.pairs]
        activity = d.io[off:]
        writes = sum(op == 'write' for op, _, _ in activity)
        reads = sum(op == 'read' and any(y <= addr < y+PLANE_SPAN for y, _ in s.pairs)
                    for op, addr, _ in activity)
        self.deliver_image('after_terminal')
        irq = self.irqs[-1]
        flags = [args[1] for op, args, _ in irq['services'] if op == SET and args[0] == self.group]
        assert flags.count(BIT) == flags.count(0x800000) == 1 and not any(d.status())
        self.lv += 1
        row.setdefault('lv', []).append([self.lv, slot, index, programmed[8], irq['status'][2],
                                         len(activity), writes, reads, s.lib.w8_generation(), hashes[0][0]])

    def follow_next(self):
        # Two different pending words. Trace the producers as well as both consumers.
        self.pending_writes = {0x8c: [], 0x90: []}
        self.prechecks = {}
        self.initial4 = word(self.t, self.cell0+0x8c)

        def observe(cpu, kind, addr, width, value, unused):
            assert width == 4
            self.pending_writes[addr-self.cell0].append([cpu.reg_read(PC), value & 0xffffffff])

        def compare(cpu, pc, width, unused):
            field = 0x8c if pc == LANE4_COMPARE[self.build] else 0x90
            assert cpu.reg_read(R5) == self.cell0+0x64
            assert field not in self.prechecks
            self.prechecks[field] = list(registers(cpu, R0, R1))

        hook = self.t.cpu.hook_add(UC_HOOK_MEM_WRITE, observe,
                                   begin=self.cell0+0x8c, end=self.cell0+0x93)
        try:
            with code_hooks(self.t, {NEXT_WAIT[self.build]-0x1a: compare,
                                     LANE4_COMPARE[self.build]: compare}):
                self.follow_image()
        finally:
            self.t.cpu.hook_del(hook)

    def snapshot_row(self, row):
        super().snapshot_row(row)
        assert len(self.suspended) == 3
        for worker in self.suspended:
            state = wait_state(self.t, self.flags, worker['wait'])
            assert state['state'] == 2 and state['head'] == worker['tc']
        row['stores90'] = self.pending_writes[0x90]
        row['arg64'] = word(self.t, frame_addresses(row['n'])[2]+0x64)
        if 0x90 in self.prechecks:
            row['compare'] = [self.prechecks[0x90]]
        final4 = word(self.t, self.cell0+0x8c)
        row['lane4'] = [self.initial4, self.pending_writes[0x8c], self.prechecks.get(0x8c), final4]
        self.initial4 = final4
        self.pending_writes = {0x8c: [], 0x90: []}
        self.prechecks = {}

    def follow_image(self):
        self.before = {13: self.sample(13)}
        initial = self.count()
        result = super().follow_next()
        old = json.loads(late.TRACE.read_text())[self.build]
        prefix = result.pop('prefix')
        assert late.encode(prefix) == old['held']
        expected = old['cases'][self.order]
        assert late.encode(result) == {k: v for k, v in expected.items() if k != 'job9_r3'}
        lane = json.loads(late.lane.TRACE.read_text())[self.build]
        assert late.encode(self.live) == lane['live'] and len(self.dev.io) == lane['transfers']
        assert late.encode(self.producer) == lane['producer']
        assert late.encode(self.payloads) == lane['payloads']
        assert late.encode(self.irqs[:2]) == lane['irqs'][:2]
        prefix_run = late.encode(dict(irqs=self.irqs, steps=self.steps, follow=result))
        assert late.check_delivery(prefix_run, lane, self.order) == expected['job9_r3']
        row = dict(n=13, before=prefix['bits'], pending=initial, parked=True,
                   returned=result['returned'], output=result['output'], lane_skip=result['skip'])
        if self.scenario == 'shift' or self.scenario in REALIGN:
            self.turn('after_store', row)
        self.walk(14, [row])
