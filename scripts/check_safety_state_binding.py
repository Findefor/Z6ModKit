"""L1: one post-scatter EX dispatch slot and two isolated readers; no devices."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct

from unicorn import (Uc, UcError, UC_ARCH_ARM, UC_ERR_WRITE_PROT, UC_MODE_THUMB,
                     UC_PROT_EXEC, UC_PROT_READ, UC_PROT_WRITE)
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
                               UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R4,
                               UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_SP)

from check_safety_restore_inventory import EG, EX, RAM, SIZE, TABLE, WORK, fixture, inputs, pinned
from ex_inspect import BASE, SHA256, ExFirmware

READY = 0x2001405c  # working flag, then source flag
SLOT, END = 0x08041ee0, 0x08041eec
SP = 0x2003ff00
PARENTS = (0, 2, 7)
ARGS = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)


def words(cpu, address, count=1):
    return struct.unpack('<' + 'I'*count, cpu.mem_read(address, 4*count))


def require_state(cpu, rows, prior, source, copied, ready, bound, destinations=False):
    """Check all bytes, including every parent edge outside the child views."""
    assert len(source) == len(prior) == SIZE and 0 <= copied <= SIZE
    assert all(a != b for a, b in zip(source, prior))
    span = cpu.mem_read(WORK, SIZE)
    assert span == source[:copied] + prior[copied:]
    flags = words(cpu, READY, 2)
    assert flags == (ready, bound)
    for row in rows:
        expected = (row.number, row.source if bound else 0,
                    WORK + row.start if ready or destinations else 0,
                    row.length, row.refresh)
        assert words(cpu, TABLE + row.number*20, 5) == expected
    return [sum(a == b for a, b in zip(span, source)), flags[0]]


def advance(cpu, start, stop):
    cpu.emu_start(start | 1, stop, count=30000)
    assert cpu.reg_read(UC_ARM_REG_PC) == stop, f'not at {stop:08x}'


class Model:
    def __init__(self, master, ex):
        modules, expected, self.rows = inputs()
        pinned(master, modules[EG]['sha256'], modules[EG]['size'])
        assert modules[EX]['sha256'] == SHA256

        class MatchedEX(ExFirmware):
            def __init__(self):
                self.data = pinned(ex, SHA256, modules[EX]['size'])

        self.image = MatchedEX()
        self.scatter = self.image.initial_ram()
        assert sha256(self.scatter).hexdigest() == expected
        self.parents = [self.rows[i] for i in PARENTS]
        assert [(r.start, r.end) for r in self.parents] == [(0, 3628), (3628, 8168), (8168, SIZE)]

    def guest(self, ram, source):
        # Original instructions and literals only. Distinct non-executable
        # fixture pages, not an edited firmware image or a device snapshot.
        cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        for offset, length in ((0x20000, 0x2000), (0x25000, 0x1000), (0x2e000, 0x2000),
                               (0x41000, 0x2000), (0x4d000, 0x1000)):
            cpu.mem_map(BASE + offset, length, UC_PROT_READ | UC_PROT_EXEC)
            cpu.mem_write(BASE + offset, self.image.data[offset:offset+length])
        for r in self.parents:
            cpu.mem_map(r.source, (r.length+4095) & ~4095, UC_PROT_READ)
            cpu.mem_write(r.source, source[r.start:r.end])
        cpu.mem_map(RAM, len(ram), UC_PROT_READ | UC_PROT_WRITE)
        cpu.mem_write(RAM, ram)
        cpu.reg_write(UC_ARM_REG_SP, SP)
        return cpu

    def snapshot(self, cpu):
        return bytes(cpu.mem_read(RAM, len(self.scatter)))

    def dispatch(self, ram, source, phase, protect=False):
        cpu = self.guest(ram, source)
        if protect:
            cpu.mem_protect(WORK, SIZE, UC_PROT_READ)
        for reg, value in ((UC_ARM_REG_R4, 1), (UC_ARM_REG_R5, phase), (UC_ARM_REG_R6, 0x2000d028)):
            cpu.reg_write(reg, value)
        return cpu

    def reader(self, ram, source, address, value):
        # Original fallback branch only. Stop immediately after the byte store.
        cpu = self.guest(ram, source)
        advance(cpu, 0x080427e6, 0x0804281a)
        pointer = cpu.reg_read(UC_ARM_REG_R5)
        sample = cpu.mem_read(0x2000f5a0, 1)[0]
        assert pointer == address and sample == value
        return self.snapshot(cpu), [hex(pointer), sample]

    def access(self, ram, source, ready):
        """Probe original working-pointer getter on a separate snapshot."""
        cpu = self.guest(ram, source)
        out = SP + 32
        accepted = 0
        for row in self.rows:
            cpu.mem_write(out, b'\xff'*4)
            cpu.reg_write(UC_ARM_REG_R0, row.number)
            cpu.reg_write(UC_ARM_REG_R1, out)
            cpu.reg_write(UC_ARM_REG_LR, END | 1)
            advance(cpu, 0x0802eee8, END)
            status = 1 if row.number in PARENTS else (0 if ready else 2)
            actual = cpu.reg_read(UC_ARM_REG_R0)
            assert actual == status
            accepted += actual == 0
            assert words(cpu, out) == ((WORK + row.start if not status else 0xffffffff),)
        return accepted

    def trial(self, ram, source, prior, phase, ready, bound):
        cpu = self.dispatch(ram, source, phase)
        require_state(cpu, self.rows, prior, source, 0, ready, bound)
        advance(cpu, SLOT, 0x0802ea60)
        assert cpu.reg_read(UC_ARM_REG_R0) == phase
        checkpoints = []
        pc = 0x0802ea60
        if phase == 1:
            advance(cpu, pc, 0x0802f84c)
            pc = 0x0802f84c
            if not bound:
                advance(cpu, pc, 0x0802ede0)
                pc = 0x0802ede0
            advance(cpu, pc, 0x0802f862)
            require_state(cpu, self.rows, prior, source, 0, ready, 1)
            pc = 0x0802f862
            for stop, row in zip((0x0802f86e, 0x0802f878, 0x0802f884, 0x0802f88a),
                                 [*self.parents, None]):
                advance(cpu, pc, stop)
                pc = stop
                n = row.start if row else SIZE
                state = require_state(cpu, self.rows, prior, source, n, ready, 1, destinations=True)
                accepted = self.access(self.snapshot(cpu), source, ready)
                checkpoints.append([*state, accepted])
                if row:
                    assert tuple(map(cpu.reg_read, ARGS)) == (WORK+row.start, row.source, row.length)
            advance(cpu, pc, 0x0802f88c)
            require_state(cpu, self.rows, prior, source, SIZE, 1, 1)
            pc, ready, bound = 0x0802f88c, 1, 1
        advance(cpu, pc, END)
        copied = SIZE if phase == 1 else 0
        state = require_state(cpu, self.rows, prior, source, copied, ready, bound)
        after = self.snapshot(cpu)
        assert cpu.reg_read(UC_ARM_REG_R0) == 1 and cpu.reg_read(UC_ARM_REG_SP) == SP
        assert words(cpu, 0x20015de8) == (0x0802eae5,)
        for addr in (WORK-32, WORK+SIZE):
            assert after[addr-RAM:addr-RAM+32] == ram[addr-RAM:addr-RAM+32]
        checkpoints.append([*state, self.access(after, source, ready)])
        # Compare with an uninterrupted slot. Protect both working pages
        # in phase 2 to catch same-value stores as well as changed bytes.
        plain = self.dispatch(ram, source, phase, protect=phase == 2)
        advance(plain, SLOT, END)
        assert self.snapshot(plain) == after and plain.reg_read(UC_ARM_REG_R0) == 1
        return after, checkpoints

    def run(self):
        a = fixture()
        b = bytes(v ^ 0xff for v in a)
        prior = bytes(v ^ 0x55 for v in a)
        initial = bytearray(self.scatter)
        initial[WORK-RAM:WORK-RAM+SIZE] = prior
        initial = bytes(initial)
        report = {}
        for phase in (1, 2):
            # Separate upstream group selection, NOT a boot or a continuous
            # trace through other callbacks. Stop before the first group row.
            cpu = self.guest(initial, a)
            cpu.reg_write(UC_ARM_REG_R4, 3)
            cpu.reg_write(UC_ARM_REG_R5, 1)
            cpu.reg_write(UC_ARM_REG_R6, phase)
            advance(cpu, 0x0802138e, 0x08041ec8)
            assert (cpu.reg_read(UC_ARM_REG_R5), cpu.reg_read(UC_ARM_REG_R6)) == (phase, 0x2000d018)
        cold, report['cold_1'] = self.trial(initial, a, prior, 1, 0, 0)
        skip, report['cold_2'] = self.trial(initial, a, prior, 2, 0, 0)
        row = self.rows[1]
        sample = row.start + 0x21d
        samples = {}
        prebound, samples['cold_2'] = self.reader(skip, a, row.source, a[sample])
        full, report['prebound_1'] = self.trial(prebound, a, prior, 1, 0, 1)
        _, samples['prebound_1'] = self.reader(full, a, WORK + row.start, a[sample])
        # Counterfactual input pair: fresh guests with unchanged RAM from
        # cold_1 and an independently supplied, different read-only source.
        held, report['retained_2'] = self.trial(cold, b, a, 2, 1, 1)
        _, samples['retained_2'] = self.reader(held, b, WORK + row.start, a[sample])
        recopy, report['retained_1'] = self.trial(cold, b, a, 1, 1, 1)
        _, samples['retained_1'] = self.reader(recopy, b, WORK + row.start, b[sample])
        guarded = self.dispatch(initial, a, 1, protect=True)
        try:
            advance(guarded, SLOT, END)
        except UcError as error:
            assert error.errno == UC_ERR_WRITE_PROT and guarded.reg_read(UC_ARM_REG_PC) == 0x08020560
        else:
            raise AssertionError('missing protected-write control')
        return dict(checkpoints=report, reader_offset=sample, synthetic_reads=samples,
                    write_guard_pc=f'{guarded.reg_read(UC_ARM_REG_PC):08x}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--master-170', required=True, type=Path, help='C1.70 EG pair, identity only')
    parser.add_argument('--ex-170', required=True, type=Path, help='original EX 01.20.00')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run without -O to enable assertions')
    print(json.dumps(Model(args.master_170, args.ex_170).run(), sort_keys=True))
