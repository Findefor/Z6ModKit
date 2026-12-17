"""L1 only: EX groups 2 and 3, including the first actual working-data load."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct

from unicorn import (UcError, UC_ERR_READ_PROT, UC_ERR_WRITE_UNMAPPED, UC_HOOK_CODE,
                     UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_PROT_EXEC,
                     UC_PROT_NONE, UC_PROT_READ)
from unicorn.arm_const import (UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6,
                               UC_ARM_REG_SP)

from check_safety_state_binding import (BASE, Model, RAM, READY, SIZE, SP, WORK,
                                        advance, fixture, words)

START, END = 0x0802138e, 0x080213ba
OUT1, OUT6 = 0x200135a6, 0x2001387c
COMPARE = 0x0804b994
FIELDS = (300, 302, 930)
# Call sites, in order, of the four dispatch loops (groups 2 then 3).
LOOPS = ((0x080420aa, 3), (0x080420c2, 2), (0x08041ed2, 4), (0x08041eea, 11))


def watch_pc(cpu, sites, callback):
    for pc in sites:
        cpu.hook_add(UC_HOOK_CODE, callback, begin=pc, end=pc)


def read_oracle(reads, stores, span):
    """Check actual load addresses, values and output stores, not just final RAM."""
    assert len(span) == SIZE
    for pc, offset, data in reads:
        assert 0 <= offset < offset + len(data) <= SIZE
        assert data == span[offset:offset+len(data)]
    prefix = []
    for offset in range(16, 20):
        prefix.append((COMPARE, offset, span[offset:offset+1]))
        if span[offset]:
            break
    if any(span[16:20]):
        prefix.extend((pc, off, span[off:off+1]) for pc, off in
                      zip((0x08036190, 0x08036198, 0x080361a0), FIELDS))
        writers = (0x08036194, 0x0803619c, 0x080361a4)
        values = [span[i] for i in FIELDS]
    else:
        writers = (0x080361ac, 0x080361ae, 0x080361b0)
        values = [0, 0, 0]
    # The second child comparison is nonzero at its first byte in these fixtures.
    assert span[4460]
    prefix.extend([(COMPARE, 4460, span[4460:4461]), (0x080361ec, 4508, span[4508:4509])])
    assert reads[:len(prefix)] == prefix
    expected = [(pc, OUT1+i, value) for i, (pc, value) in enumerate(zip(writers, values))]
    assert stores == expected + [(0x080361f0, OUT6, span[4508])]
    return values, span[4508]


def check_copy(calls, parents, source, prior, published, cuts, phase):
    """Use call registers and whole-span checkpoints, not input/write hooks."""
    if phase == 2:
        assert not calls and not cuts and published is None
        return
    assert calls == [(WORK+p.start, p.source, p.length) for p in parents]
    assert published == source
    for pc, n in ((0x0802f878, 3628), (0x0802f884, 8168)):
        assert cuts[pc][WORK-RAM:WORK-RAM+SIZE] == source[:n] + prior[n:]


# Registers just before the actual byte stores. Verify their destinations again at return.
STORES = {0x08036194: (0, UC_ARM_REG_R0), 0x0803619c: (1, UC_ARM_REG_R0),
          0x080361a4: (2, UC_ARM_REG_R0), 0x080361ac: (0, UC_ARM_REG_R5),
          0x080361ae: (1, UC_ARM_REG_R5), 0x080361b0: (2, UC_ARM_REG_R5),
          0x080361f0: (0, UC_ARM_REG_R0)}


class Trace:
    def __init__(self, cpu):
        self.transfers = []
        self.published = None
        self.calls, self.events, self.reads, self.stores = [], [], [], []
        self.cuts = {}
        watch_pc(cpu, [pc for pc, _ in LOOPS] + [0x08041eec, 0x0803617c,
                                                0x0802f86e, 0x0802f878, 0x0802f884, 0x0802f88a,
                                                *STORES], self.code)
        cpu.hook_add(UC_HOOK_MEM_READ, self.memory, begin=WORK, end=WORK+SIZE-1)

    def code(self, cpu, pc, size, _):
        index = cpu.reg_read(UC_ARM_REG_R4)
        result = cpu.reg_read(UC_ARM_REG_R0)
        if pc in STORES:
            delta, reg = STORES[pc]
            self.stores.append((pc, index+delta, cpu.reg_read(reg) & 255))
        elif pc == 0x0802f88a:
            assert result == cpu.reg_read(UC_ARM_REG_SP)
            assert cpu.reg_read(UC_ARM_REG_R5) + 0x24 == READY
            self.published = bytes(cpu.mem_read(WORK, SIZE))
            self.events.append(('ready', cpu.reg_read(UC_ARM_REG_R6), len(self.transfers)))
        elif pc in (0x0802f86e, 0x0802f878, 0x0802f884):
            self.transfers.append((result, cpu.reg_read(UC_ARM_REG_R1),
                                   cpu.reg_read(UC_ARM_REG_R2)))
            if pc != 0x0802f86e:
                self.cuts[pc] = bytes(cpu.mem_read(RAM, 0x40000))
        elif pc == 0x0803617c:
            self.events.append(('getter', result))
        elif pc == 0x08041eec:
            if index in (1, 3):
                self.events.append(('return', index, result))
        else:
            self.calls.append((pc, index, result))
            if pc == 0x08041eea and index in (1, 3):
                self.events.append(('slot', index, cpu.reg_read(UC_ARM_REG_R1)))

    def memory(self, cpu, access, addr, size, value, _):
        pc = cpu.reg_read(UC_ARM_REG_PC)
        data = bytes(cpu.mem_read(addr, size))
        if not self.reads:
            self.events.append(('load', pc))
        self.reads.append((pc, addr-WORK, data))

    def verify(self, phase, ready, span):
        assert self.calls == [(pc, i, phase) for pc, n in LOOPS for i in range(n)]
        events = [('slot', 1, 0x0802ea61)]
        if phase == 1:
            events.append(('ready', 1, 3))
        events += [('return', 1, 1), ('slot', 3, 0x08036089), ('getter', 0 if ready else 2)]
        if ready:
            events.append(('load', COMPARE))
        assert self.events == events + [('return', 3, 1)]
        if not ready:
            assert not self.reads and not self.stores
            return None, None
        return read_oracle(self.reads, self.stores, span)


class Consumer(Model):
    def guest(self, ram, source):
        cpu = super().guest(ram, source)
        # Additional original code and literals used by setup and earlier slots.
        for first, last in ((0x22, 0x25), (0x2b, 0x2c), (0x30, 0x41),
                            (0x44, 0x45), (0x4b, 0x4d), (0x4e, 0x4f)):
            lo, hi = first << 12, last << 12
            cpu.mem_map(BASE+lo, hi-lo, UC_PROT_READ | UC_PROT_EXEC)
            cpu.mem_write(BASE+lo, self.image.data[lo:hi])
        return cpu

    def prepare(self, ram, source):
        # Two separate stock setup slices, not a continuous boot. No MMIO.
        cpu = self.guest(ram, source)
        cpu.mem_protect(WORK, SIZE, UC_PROT_NONE)
        for row in self.parents:
            cpu.mem_protect(row.source, (row.length+4095) & ~4095, UC_PROT_NONE)
        cpu.reg_write(UC_ARM_REG_R6, 1)
        advance(cpu, 0x08021222, 0x0802122a)
        advance(cpu, 0x0802123c, 0x08021282)
        assert words(cpu, 0x2000f330) == (0x0804de78,)
        assert words(cpu, 0x2000f324) == (0x0804d9a0,)
        return self.snapshot(cpu)

    def entry(self, ram, source, phase):
        cpu = self.guest(ram, source)
        cpu.reg_write(UC_ARM_REG_R4, 2)
        cpu.reg_write(UC_ARM_REG_R5, 1)
        cpu.reg_write(UC_ARM_REG_R6, phase)
        return cpu

    def groups(self, ram, source, phase):
        cpu = self.entry(ram, source, phase)
        trace = Trace(cpu)
        # No resume, register override, replacement or reader call within this window.
        advance(cpu, START, END)
        after = self.snapshot(cpu)
        assert cpu.reg_read(UC_ARM_REG_R0) == 1 and cpu.reg_read(UC_ARM_REG_SP) == SP
        plain = self.entry(ram, source, phase)
        advance(plain, START, END)
        assert self.snapshot(plain) == after and plain.reg_read(UC_ARM_REG_R0) == 1
        if phase == 2:
            guard = self.entry(ram, source, phase)
            guard.mem_protect(WORK, SIZE, UC_PROT_READ)
            for row in self.parents:
                guard.mem_protect(row.source, (row.length+4095) & ~4095, UC_PROT_NONE)
            advance(guard, START, END)
            assert self.snapshot(guard) == after
            if words(cpu, READY)[0]:
                # Independent first-load check, without any memory hooks.
                blocked = self.entry(ram, source, phase)
                blocked.mem_protect(WORK, SIZE, UC_PROT_NONE)
                try:
                    advance(blocked, START, END)
                except UcError as error:
                    assert error.errno == UC_ERR_READ_PROT
                    assert blocked.reg_read(UC_ARM_REG_PC) == COMPARE
                    assert blocked.reg_read(UC_ARM_REG_R0) == WORK+16
                else:
                    raise AssertionError('missing child-1 read')
        span = after[WORK-RAM:WORK-RAM+SIZE]
        assert span == (source if phase == 1 else ram[WORK-RAM:WORK-RAM+SIZE])
        flags = words(cpu, READY, 2)
        assert flags == ((1, 1) if phase == 1 else struct.unpack_from('<2I', ram, READY-RAM))
        check_copy(trace.transfers, self.parents, source, ram[WORK-RAM:WORK-RAM+SIZE],
                   trace.published, trace.cuts, phase)
        first, later = trace.verify(phase, flags[0], span)
        if first is not None:
            assert list(cpu.mem_read(OUT1, 3)) == first and cpu.mem_read(OUT6, 1)[0] == later
        seen = {i for _, off, data in trace.reads for i in range(off, off+len(data))}
        assert len(trace.reads) == (69 if flags[0] else 0)
        assert not seen or (len(seen), max(seen)) == (75, 4932)
        result = dict(argument=phase, parent_copies=len(trace.transfers),
                      matching_bytes=sum(x == y for x, y in zip(source, span)),
                      ready=flags[0], loads=len(trace.reads), distinct_bytes=len(seen),
                      first_offset=trace.reads[0][1] if seen else None, max_offset=max(seen, default=None),
                      child1=first, child6_first=later, return_value=cpu.reg_read(UC_ARM_REG_R0))
        return after, trace, result

    def earlier(self, ram, source):
        # Run from group 0, stop at the third identical failed attempt, not a timeout.
        cpu = self.entry(ram, source, 1)
        trace = Trace(cpu)
        attempts = []

        def observe(cpu, pc, size, _):
            attempts.append((pc, cpu.reg_read(UC_ARM_REG_R0)))
            if len(attempts) == 9:
                cpu.emu_stop()

        watch_pc(cpu, (0x0804c9f0, 0x08041d1a, 0x0803eb14), observe)
        cpu.emu_start(0x0802138b, END, count=30000)
        assert attempts == [(0x0804c9f0, 0), (0x08041d1a, 0xffffffee), (0x0803eb14, 1)] * 3
        assert words(cpu, 0x2000f948) == (0,) and not trace.calls and not trace.reads
        assert not trace.transfers
        cpu = self.entry(ram, source, 2)
        trace = Trace(cpu)
        try:
            advance(cpu, 0x0802138a, END)
        except UcError as error:
            assert error.errno == UC_ERR_WRITE_UNMAPPED
            assert cpu.reg_read(UC_ARM_REG_PC) == 0x08044bc4
            assert cpu.reg_read(UC_ARM_REG_R0) == 0xe000e000
        else:
            raise AssertionError('unexpected mapped peripheral')
        assert not trace.calls and not trace.reads and not trace.transfers
        return {'argument1': 'three retries at 0803eb14, zero handle',
                'argument2': 'unmapped store at 08044bc4 to e000e100'}

    def observer(self, ram, source, baseline):
        # Keep the observer counterexamples out of the evidence path.
        rows = {}
        for label, mask, addr, size, count, ready in (
                ('working_read', UC_HOOK_MEM_READ, WORK, SIZE, 0, 1),
                ('working_write', UC_HOOK_MEM_WRITE, WORK, SIZE, 1, 1),
                ('last_input_read', UC_HOOK_MEM_READ, 0x0800c000, 24, 169, 0)):
            cpu = self.entry(ram, source, 1)
            cpu.hook_add(mask, lambda *args: None, begin=addr, end=addr+size-1)
            advance(cpu, START, END)
            changed = [RAM+i for i, (a, b) in enumerate(zip(baseline, self.snapshot(cpu)))
                       if a != b]
            assert len(changed) == count and words(cpu, READY) == (ready,)
            assert cpu.mem_read(WORK, SIZE) == source and cpu.reg_read(UC_ARM_REG_R0) == 1
            if label == 'working_write':
                assert changed == [WORK+SIZE] and words(cpu, WORK+SIZE) == (1,)
            rows[label] = dict(changed_ram_bytes=len(changed), ready=words(cpu, READY)[0],
                               child1_ram=list(cpu.mem_read(OUT1, 3)))
        return rows

    def run(self):
        a = fixture()
        b = bytes(v ^ 0xff for v in a)
        prior = bytes(v ^ 0x55 for v in a)
        ram = self.prepare(self.scatter[:WORK-RAM] + prior + self.scatter[WORK-RAM+SIZE:], a)
        cases = {}
        old, old_trace, cases['cold_1'] = self.groups(ram, a, 1)
        _, _, cases['cold_2'] = self.groups(ram, a, 2)
        _, fresh, cases['recopy'] = self.groups(old, b, 1)
        _, held, cases['retained'] = self.groups(old, b, 2)
        assert old_trace.reads == held.reads and old_trace.stores == held.stores
        _, same, cases['equal_recopy'] = self.groups(old, a, 1)
        assert same.reads == held.reads
        # Clones of the actual pre-publication RAM. No concurrent reader is injected.
        for pc, n in ((0x0802f878, 3628), (0x0802f884, 8168)):
            clone = fresh.cuts[pc]
            _, mixed, cases[f'prefix_{n}'] = self.groups(clone, b, 2)
            assert mixed.reads[:4] == fresh.reads[:4]
            assert mixed.reads[4:] == (held if n == 3628 else fresh).reads[4:]
        _, _, cases['zero_header'] = self.groups(ram, a[:16]+bytes(4)+a[20:], 1)
        return dict(build='C1.70', ex_sha256=sha256(self.image.data).hexdigest(),
                    earlier=self.earlier(ram, a), cases=cases,
                    observer_deltas=self.observer(ram, a, old))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--master-170', required=True, type=Path, help='EG identity only')
    parser.add_argument('--ex-170', required=True, type=Path, help='original EX 01.20.00')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run without -O to enable assertions')
    print(json.dumps(Consumer(args.master_170, args.ex_170).run(), sort_keys=True, indent=2))
