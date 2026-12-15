"""Mode-6 node 2 with the pinned stream or two explicit bank hypotheses."""

import ctypes as ct
from functools import lru_cache

import numpy as np
from unicorn.arm_const import UC_ARM_REG_R1 as R1, UC_ARM_REG_SP as SP

from avc_pixel_planes import digest
from avc_w8_mipu import BASE, FILL, H, META, Mipu, PITCH, RAW, RH, STRIDE, W, pack12, scene
from trace_card_avc import SCHEDULER
from trace_mipu_registration import STATE
from trace_mipu_wait import (LR, PC, R0, SET, STACK, STOP, code_hooks, ensure_page,
                             registers, word)

# Runtime EG PCs: node 2 operation, +8C test, return from four-object
# builder, START sender's active store, bank publisher.
SITES = {
    'C1.62': (0x10269d1c, 0x10269e98, 0x10269ea6, 0x102c1440, 0x102c1576),
    'C1.70': (0x10269e58, 0x10269fd4, 0x10269fe2, 0x102c17f4, 0x102c192a),
}


@lru_cache(maxsize=2)
def expected(label):
    # This series changes scene pixels, not exposure. No gain scaling for B.
    raw = scene(label)
    grid = raw[4:4+H, 4:4+W].astype(np.uint32)
    y = ((255 * grid + 8192) // 16384).astype(np.uint8)
    return pack12(raw), y.tobytes(), y[:1080, :1920].tobytes()


def target(label):
    return expected(label)[2]


def transactions(raw, pair, changed):
    if changed:
        for base in RAW:
            yield 'W', base, PITCH * RH
    y, c = pair
    for i in range(H):
        yield 'R', raw + (i+4) * PITCH, PITCH
        if i % 2:
            yield 'W', y + (i-1)*STRIDE, W
            yield 'W', y + i*STRIDE, W
            yield 'W', c + (i//2)*STRIDE, W
    if changed:
        for i in range(H):
            yield 'R', raw + (i+4) * PITCH, PITCH


class Boundary(Exception):
    """Stop a negative control at the first uncommitted input."""


class WindowEnd(Exception):
    """Intentional end of a diagnostic window, not a stalled device."""


class Stream(Mipu):
    def __init__(self, r):
        self.banked = r.case not in ('pinned', 'zero98')
        self.held = None
        self.delay = []
        self.sites = SITES[r.build]
        self.short = r.case == 'short'
        self.lead = r.case == 'early'
        self.banks, self.updates, self.calls, self.irqs = [], [], [], []
        self.read_end = [0, 0]
        self.last_write = [0, 0]
        self.tags = [None, None]
        self.ordinals = []
        self.timeline = []
        self.fault = None
        super().__init__(r)
        self.ctx = self.reg.handler_context
        if self.banked:
            self.lib.bank_reset.restype = None
            self.lib.bank_reset(self.lead)
        self.t.run(r.gs.list_init, SCHEDULER + 0xb0)

    def store(self, cpu, action, addr, width, value, unused):
        super().store(cpu, action, addr, width, value, unused)
        if self.banked and addr < BASE + 0x40000:
            result = self.lib.bank_observe(addr - BASE, value)
            if result < 0:
                self.fault = (result, addr, value)
            if result > 0:
                self.banks.append(result - 1)

    def resume_sender(self):
        # The OS send boundary passes the very same queued packet to the
        # receiver. Resume the guest sender first so its stack is still live.
        t, cpu = self.t, self.t.cpu
        if self.r.case == 'inactive':
            return super().resume_sender()
        old = cpu.context_save()
        field = self.reg.request_base + 4
        assert not word(t, field)
        self.enabled = []

        def observe(c, pc, width, unused):
            self.enabled.append((pc, field, c.reg_read(R0)))

        with code_hooks(t, {self.sites[3]: observe}):
            cpu.reg_write(R0, 0)  # mailbox transport, not a device result
            t.advance(cpu.reg_read(LR), self.reg.caller + 0x1f8, thumb=True)
        assert word(t, field) == 1 and self.enabled == [(self.sites[3], field, 1)]
        cpu.context_restore(old)

    def start(self):
        super().start()
        assert self.banks == ([0] if self.banked else []) and not self.fault
        assert self.lib.w8_read(0xfc) == 0 and not word(self.t, self.ctx+0x8c)
        self.raw_mask = word(self.t, STATE + 0x18)
        assert self.raw_mask == 0x1402
        self.tags[0] = 'A'
        self.config = [row for row in self.writes if row[1] in (0x98, 0x9c, 0xa0, 0xfc, 0x400)]
        assert self.lib.w8_read(0x98) == 0x400
        if self.r.case == 'zero98':
            self.lib.w8_write(0x98, 0)  # isolated, model-only configuration control

    def read(self, _, address, out, length):
        if not self.banked:
            return super().read(_, address, out, length)
        try:
            assert length == PITCH and any(base <= address and
                address + length <= base + RH*PITCH for base in RAW)
            self.io.append(('R', address, length))
            ct.memmove(out, bytes(self.t.cpu.mem_read(address, length)), length)
        except Exception as error:
            self.error = error
            ct.memset(out, 0, length)

    def publish_raw(self, first, stop):
        # Separate, synthetic RAW admission. Use the same input descriptors
        # only after both native RAW lists have dropped their previous refs.
        t = self.t
        with self.owner.services():
            for i in range(first, stop):
                obj = META + 0x1000 + i*0x100
                assert word(t, obj+0x34) == RAW[i]
                for lane in (0x90, 0xb0):
                    assert word(t, META+lane+8) == i
                    t.run(self.owner.surface.list_push, META+lane, obj)

    def run_worker(self, n):
        self.t.advance(self.r.gs.worker, self.r.gs.complete, thumb=True)

    def dispatch(self, n):
        """Schedule the preceding graph packet when the next frame is ready.

        The fourth worker can therefore see the newly published quartet.
        No guest wake, gate, list pop or bank field is supplied.
        """
        r, t, gs = self.r, self.t, self.r.gs
        cpu = t.cpu
        saved = cpu.context_save()
        frame, graph, arg = r.frames[n-1][:3]
        assert word(t, arg+0xc) == frame
        t.put(frame+0x12c, 'I', META)  # supplied RAW list, not the W8 pool
        assert word(t, META+0x138) == 0  # no alternate RAW-only request
        node = word(t, word(t, graph+4) + 2*4)
        task, ops = word(t, node+4), word(t, node+0x14)
        ensure_page(t, task)
        assert word(t, ops+8) == self.sites[0] | 1
        t.run(gs.list_init, graph+8)
        t.run(gs.list_init+0x18, graph+8, graph)
        t.run(gs.construct, graph, 0, 2, stop=self.reg.os_send)
        queue, packet = registers(cpu, R0, R1)
        assert queue == word(t, task+0x20)
        assert t.unpack(word(t, packet+0x14), '2I') == (arg, ops)
        assert word(t, packet+0xc) == gs.complete | 1
        before = self.owner.members(0x70)
        saw, gate, raw = [], word(t, self.ctx+0x8c), word(t, META+0x98)
        assert r.flags.bits(r.group) & 0x400000 and word(t, self.m.counter) == 1
        k = len(self.writes)
        entry, predicate, result, _, publisher = self.sites

        def observe(c, pc, width, unused):
            saw.append((pc, c.reg_read(R0)))
            if pc == publisher:
                req = self.reg.configuration
                assert word(t, req+4) == 4
                for i, obj in enumerate(before[:4]):
                    assert cpu.mem_read(req+0x1ac+i*0x68, 0x68) == cpu.mem_read(obj, 0x68)

        hooks = dict.fromkeys((entry, predicate, result, publisher), observe)
        with self.owner.services(), code_hooks(t, hooks):
            for reg, value in ((R0, task), (R1, packet), (SP, STACK), (LR, STOP | 1)):
                cpu.reg_write(reg, value)
            self.run_worker(n)
        assert not word(t, arg+4) and not word(t, self.m.counter), (n, saw)
        assert not r.flags.bits(r.group) & 0x400000
        assert saw[0] == (entry, arg) and saw[1][0] == predicate
        assert not self.fault, self.fault
        after = self.owner.members(0x70)
        new_gate = word(t, self.ctx+0x8c)
        stores = self.writes[k:]
        success = len(before) != len(after)
        if gate:
            assert saw[2] == (result, int(success))
        if success:
            assert gate and raw == 4 and len(before) == 4 and not after and not new_gate
            assert saw[3:] == [(publisher, 0)]
            bank, = t.unpack(self.ctx+2, 'B')
            vectors = [(off, v) for pc, off, v in stores if off in (0xfc, 0x10)
                       or 0x310 <= off < 0x330 or 0x488 <= off < 0x4c8]
            first = len(self.updates)*4 + 5
            members = self.owner.issued[first-1:first+3]
            assert before == [m['object'] for m in members]
            if r.case == 'inactive':
                assert not stores and not word(t, self.reg.request_base+4)
                assert bank == 1 and n == 4 and not new_gate
                self.calls.append((n, gate, raw, len(before), len(after), new_gate))
                cpu.context_restore(saved)
                return
            assert bank == 1 - len(self.updates) % 2 and self.banks[-1] == bank
            assert vectors == ([(0xfc, bank)] +
                [(0x310+bank*16+i*4, a) for i, a in enumerate(RAW)] +
                [(base+bank*32+i*4, m['planes'][j]) for j, base in enumerate((0x488, 0x498))
                 for i, m in enumerate(members)] + [(0x10, 1)]), vectors
            self.updates.append((n, first, bank))
            if len(self.updates) <= 2:
                self.timeline.append(dict(after=n, first=first, bank=bank, stores=stores))
        else:
            assert not any(off == 0xfc for _, off, _ in stores)
            assert before == after and gate == new_gate
        self.calls.append((n, gate, raw, len(before), len(after), new_gate))
        cpu.context_restore(saved)


    def check_planes(self):
        for label, (ya, ca) in zip(self.tags, self.pairs):
            y = expected(label)[1] if label else FILL * (H*W)
            c = (b'\x80' if label else FILL) * (H*W//2)
            for address, rows, content in ((ya, H, y), (ca, H//2, c)):
                actual = self.t.cpu.mem_read(address, STRIDE * rows)
                a = np.frombuffer(actual, np.uint8).reshape((rows, STRIDE))
                assert a[:, :W].tobytes() == content
                assert a[:, W:].tobytes() == FILL * (rows*(STRIDE-W))

    def step(self, n):
        """One channel callback. Only control 'redelivery' redelivers the saved IRQ."""
        r, t = self.r, self.t
        assert not self.lib.w8_read(0x24)
        if n == 61:
            self.raw[:] = scene('B')
        self.io.clear()
        if r.case == 'redelivery' and n == 61:
            status = self.irqs[-1]
            assert not self.io and self.lib.w8_generation() == 1
        elif not self.banked:
            # Unmodified stream callback, with the original #26 exposure cue.
            assert self.lib.w8_fire(0, 0.5 if n >= 61 else 1) == 1
            stage = 'first' if n == 1 else 'change' if n == 61 else 'steady'
            self.check_bus(stage)
            if n in (1, 61):
                self.surfaces('A' if n == 1 else 'B')
            status = self.lib.w8_read(0x24)
            assert status == 0x1000
        else:
            index, raw = (n-1) % 2, RAW[(n-1) % 4]
            assert self.last_write[index] == self.read_end[index]
            outcome = self.lib.bank_fire()
            if outcome == 0:
                assert not self.io and not self.lib.w8_read(0x24)
                raise Boundary(n)
            assert outcome == 1 and not self.error, (outcome, self.error)
            status = self.lib.w8_read(0x24)
            assert status == (0x1400 if (n + self.lead) % 4 == 0 else 0x1000)
            pair = self.pairs[index]
            assert self.io == list(transactions(raw, pair, n == 61)), (n, self.io[:6])
            label = 'A' if n <= 60 else 'B'
            assert t.cpu.mem_read(raw, PITCH*RH) == expected(label)[0]
            self.tags[index] = label
            self.last_write[index] = n
            self.check_planes()
            self.ordinals.append((n, self.banks[(n-1)//4], raw, index, self.lib.w8_generation()))
        if self.error:
            raise self.error
        self.irqs.append(status)
        if r.case == 'delay' and n == 4:
            self.held = status
            self.delay.append(self.pending())
            return
        self.deliver_irq(status)

    def pending(self):
        return (self.lib.w8_read(0x24), self.r.flags.bits(self.r.group) & 0x400000,
                word(self.t, self.ctx+0x8c), len(self.owner.members(0x70)))

    def deliver_irq(self, status):
        r, t = self.r, self.t
        first = len(r.flags.calls)
        t.put(BASE + 0x24, 'I', status)
        t.on_irq_stack(self.m.irq[0])
        sets = [(args[0], args[1]) for _, op, args, _ in r.flags.calls[first:] if op == SET]
        assert (r.group, 0x400000) in sets and word(t, self.m.counter) == 1
        assert self.writes[-1][1:] == (0x24, status) and not self.lib.w8_read(0x24)
        if status & 0x400:
            assert word(t, self.ctx+0x8c) == 1

    def tick(self, n):
        if n > 1:
            if self.held is not None:
                self.delay.append(self.pending())
                self.deliver_irq(self.held)
                self.delay.append(self.pending())
                self.held = None
            if n % 4 == 1 and (self.banked or n == 5):
                self.publish_raw(0, 3 if n == 5 and self.short else 4)
            self.dispatch(n-1)
            if (self.r.case, n) in (('zero98', 5), ('delay', 9)):
                raise WindowEnd(n)
        self.step(n)
