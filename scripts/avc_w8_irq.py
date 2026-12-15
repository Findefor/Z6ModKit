"""Offline delivery of IPCU levels through the original EG IRQ vectors and kernel."""

from contextlib import contextmanager
from typing import NamedTuple

from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_READ
from unicorn.arm_const import UC_ARM_REG_SPSR as SPSR
from trace_mipu_wait import (CPSR, PC, SP, LR, R0, R1, SET, STOP, code_hooks,
                             ensure_page, registers, word)


# Platform inputs from the pinned expeed6.h and expeed6_dsp.c. GIC interrupt
# IDs include the 32 private interrupts, unlike the qemu gpio input indices.
PERIPH = 0x04300000
GICD, GICC = PERIPH + 0x1000, PERIPH + 0x2000
IRQS = (195+32, 196+32)
IPCU = 0x24061000
DEFINE = 0x80430200


class Boot(NamedTuple):
    parameters: int
    gic: int
    irq_table_init: int
    processors: int
    irq_entry: int
    vectors: int
    handlers: int
    svc_return: int
    irq_exit: int
    callbacks: int
    mailbox: int


BOOT = {
    'C1.62': Boot(0x10103c0c, 0xc18aadd4, 0x10106ce4, 0x10106234, 0x10103674,
                   0xc2b284c8, 0xc2b445a0, 0x103a1c1e, 0x10107294, 0xc1cee734, 0x1078c998),
    'C1.70': Boot(0x10103c40, 0xc18ad854, 0x10106d18, 0x10106268, 0x101036a8,
                   0xc2b2b188, 0xc2b47260, 0x103a294a, 0x101072c8, 0xc1cf11b4, 0x1078f518),
}


def arm(t, pc, end, *args):
    for reg, value in zip((R0, R1), args):
        t.cpu.reg_write(reg, value)
    t.cpu.reg_write(SP, 0x3120c000)
    t.cpu.reg_write(LR, STOP | 1)
    t.advance(pc, end)


class Interrupts:
    def __init__(self, guest):
        self.r = guest
        self.t, self.b = guest.t, BOOT[guest.build]
        self.ops = []
        self.edges = []

    def init(self):
        r, t, b = self.r, self.t, self.b
        cpu = t.cpu
        ensure_page(t, GICD)
        ensure_page(t, GICC)
        # Model only the two reads of the CPU peripheral base. The firmware
        # constructs both GIC pointers and writes the interrupt count itself.
        def peripheral(cpu, pc, size, unused):
            assert word(t, pc) == 0xee9f1f10
            cpu.reg_write(R1, PERIPH)
            cpu.reg_write(PC, pc+4)
        with code_hooks(t, dict.fromkeys((0x10020324, 0x10020334), peripheral)):
            arm(t, b.parameters, b.parameters+0x68)
        assert t.unpack(b.gic, '4I') == (GICC, GICD, 29, 256)
        arm(t, b.irq_table_init, STOP)
        arm(t, b.processors, b.processors+16)
        assert cpu.reg_read(R0) == 1
        # Read the kernel's TKerPrNum setting, not a supplied target mask.
        assert word(t, b.gic-0x3c) == 2
        arm(t, b.irq_table_init+0x44, STOP, 0)
        r.call(0x1020004a, 0x102001d0)
        svc = word(t, 0x10100024)
        table = word(t, word(t, svc+0x3c)+0x1bc)
        kernel = word(t, table+4*((DEFINE >> 16)-0x10000))
        r.flags.services[DEFINE] = kernel
        self.registered = []

        def observe(cpu, pc, width, unused):
            if pc == kernel:
                n, p = registers(cpu, R0, R1)
                if n in IRQS:
                    self.registered.append((n, *t.unpack(p, '3I')))
            else:
                assert cpu.reg_read(R0) == 0
        with code_hooks(t, dict.fromkeys((kernel, b.svc_return), observe)):
            r.call(0x102011f8, 0x10201200)
        assert [v[0] for v in self.registered] == list(IRQS)
        assert word(t, 0xc1806edc) == 0xf00ff
        r.call(r.route.port+0xd0)
        bindings = []
        for n, attr, handler, target in self.registered:
            vector = word(t, b.vectors+4*n)
            assert word(t, b.handlers+4*n) == handler and handler & 1
            assert word(t, GICD+0x100+4*(n//32)) & (1 << (n % 32))
            assert t.unpack(GICD+0x800+n, 'B')[0] & 1 and target == 1
            bindings.append((n, attr, target, vector, handler))
        row = b.mailbox+0x64
        assert t.unpack(row, '2I') == (IPCU+0x80, IPCU+0x84)
        self.init_record = dict(mailbox_row=row, kernel=kernel, boot=b.parameters, gic=t.unpack(b.gic, '4I'),
                                definition=DEFINE, entry=b.irq_entry, vectors=b.vectors,
                                handlers=b.handlers, irq=bindings,
                                rom=word(t, 0xc1800024), mask=word(t, 0xc1806edc))

    @contextmanager
    def attached(self, peer):
        self.peer = peer
        t = self.t
        def transfer(cpu, access, addr, width, value, unused):
            assert width == 4 and addr % 4 == 0
            offset = addr-IPCU
            if access == UC_MEM_READ:
                value = peer.read(offset)
                t.put(addr, 'I', value)
            else:
                peer.write(offset, value)
            self.ops.append((cpu.reg_read(PC), 'R' if access == UC_MEM_READ else 'W', offset, value))

        hook = t.cpu.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, transfer, begin=IPCU, end=IPCU+0xfff)
        try:
            yield
        finally:
            t.cpu.hook_del(hook)

    def deliver(self, line):
        """Present an asserted interrupt through IAR. Never call a port ISR."""
        t, b, peer, flags = self.t, self.b, self.peer, self.r.flags
        cpu = t.cpu
        n = IRQS[line]
        assert peer.irq[line] and word(t, GICD+0x100+4*(n//32)) & (1 << (n % 32))
        e = dict(line=line, intid=n, before=peer.irq, first=len(self.ops), trace=[])
        call_start = len(flags.calls)
        _, _, _, vector, entry = self.init_record['irq'][line]
        port = self.r.route.port
        device = self.r.route.device
        top = word(t, 0xc1806ebc) & ~1
        sites = {b.irq_entry: 'irq', vector: 'wrapper', entry & ~1: 'isr',
                 port-0xd6: 'dispatch', device+0x22: 'callback',
                 device+0x96: 'ack_set', top: 'notify', top+10: 'reply_set'}
        def visit(cpu, pc, width, unused):
            e['trace'].append((sites[pc], pc, *registers(cpu, R0, R1)))
            if pc == top:
                packet = cpu.reg_read(R0)
                assert t.unpack(packet, 'B') == (9,)
                e.update(packet=packet, words=t.unpack(packet+4, '9I'))
        saved = cpu.context_save()
        try:
            t.put(GICC+12, 'I', n)
            # Present the architecture exception frame on dedicated SVC/IRQ stacks.
            cpu.reg_write(CPSR, 0x93)
            cpu.reg_write(SP, 0x3120e000)
            cpu.reg_write(CPSR, 0x92)
            cpu.reg_write(SP, 0x3120f000)
            cpu.reg_write(SPSR, 0x13)
            cpu.reg_write(LR, STOP+4)
            with code_hooks(t, dict.fromkeys(sites, visit)):
                t.advance(0x10100018, b.irq_exit)
            # Bridge SVC 7 (the harness SVC hook handles only SVC 6).
            assert word(t, b.irq_exit) == 0xef000007
            psr = cpu.reg_read(CPSR)
            cpu.reg_write(CPSR, 0x93)
            cpu.reg_write(LR, b.irq_exit+4)
            cpu.reg_write(SPSR, psr)
            ret = word(t, word(t, 0x10100024)+0x40)
            t.advance(0x10100008, ret+0x44)
            assert word(t, GICC+16) == n
        finally:
            cpu.context_restore(saved)
        e.update(last=len(self.ops), after=peer.irq, eoi=word(t, GICC+16),
                 calls=[(op, args[:2]) for _, op, args, _ in flags.calls[call_start:]])
        assert e['calls'] == [(SET, (word(t, (0xc1806ec0, 0xc1808d24)[line]), 1))]
        assert not peer.irq[line] and e['trace'][4][2:] == (line, 7*line)
        self.edges.append(e)
        return e
