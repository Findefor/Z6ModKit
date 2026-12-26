"""Isolate stock MIPU request matching, drain selection, and channel start.

Fixtures use synthetic control records, never writes to a running guest.
MMIO is a write log over local RAM. No peripheral response is assumed.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import pack

from check_nikon_cold import MASTERS, require
from run_nikon_producer import OWNER


def controls(build, image):
    require(sha256(image).hexdigest() == MASTERS[build], 'unknown master')
    from analyze_frame_producer import ARG, BUILDS, STACK, STOP, Trace
    from unicorn import UC_HOOK_MEM_WRITE
    from unicorn.arm_const import (UC_ARM_REG_R0 as R0, UC_ARM_REG_R1 as R1, UC_ARM_REG_R4 as R4,
                                   UC_ARM_REG_R10 as R10,
                                   UC_ARM_REG_SP as SP, UC_ARM_REG_LR as LR, UC_ARM_REG_PC as PC)
    i = int(build == 'C1.62')
    cpu = Trace(image, BUILDS[build][1]).cpu
    base = 0x20380000
    cpu.mem_map(base, 0x80000)
    writes = []
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda u, a, dst, size, value, data:
                 writes.append((dst-base, size, value)), begin=base, end=base+0x7ffff)

    def run(pc, end, arg0=0, arg1=0):
        cpu.reg_write(SP, STACK)
        cpu.reg_write(LR, STOP | 1)
        cpu.reg_write(R0, arg0)
        cpu.reg_write(R1, arg1)
        writes.clear()
        cpu.emu_start(pc | 1, end, count=512)
        require(cpu.reg_read(PC) == end, 'wrong Thumb exit')
        return cpu.reg_read(R0)

    # Sixteen triples; the first has a stale key in a vacant slot.
    pc = (0x1036add6, 0x1036a5da)[i]
    key = ARG+0x300
    cpu.mem_write(ARG+0x64, pack('<III', 0, key, 9)+pack('<III', 1, key+4, 2)
                  +bytes(13*12)+pack('<III', 1, key, 1))
    require([run(pc, STOP, ARG, p) for p in (key, key+4, key+8)] == [1, 2, 0],
            'wrong cancellation lookup')
    for channel in (0, 1):
        offset = channel << 18
        cpu.mem_write(key+4, bytes([channel]))
        for found, reason in ((1, 1), (1, 0), (1, 2), (0, 1)):
            pc = OWNER['match34'][i]
            cpu.reg_write(R10, key)
            cpu.mem_write(STACK+8, pack('<I', reason))
            run(pc, pc+(14 if found else 42), found)
            expect = [(0x84, 0), (0xf0, 0xfc400), (0x54, 1), (0x60, 1), (0x6c, 1), (0x78, 1)]
            require(writes == [(offset+d, 4, v) for d, v in expect]*int(found and reason == 1),
                    'different channel halt')
        run((0x1036c0f2, 0x1036b8f6)[i], STOP, key)
        require(writes == [(offset+0x10, 4, 1), (offset+8, 4, 1)], 'wrong channel start')
    # Stop at the call instruction, not inside the semaphore/reset implementation.
    pc = OWNER['drain34'][i]
    for word in (0x80, 0x190, 0x10, 0x100):
        cpu.mem_write(STACK+4, pack('<II', word, 1))
        run(pc, pc+(10 if word & 0x80 else 18))
        require(not writes, 'unexpected peripheral side effect')
    # Dispatch conditions and selection of the outgoing stream, not the next one.
    pc = (0x103ce302, 0x103cd4d2)[i]
    for state, command in ((4, 2), (3, 1), (6, 2), (2, 2), (4, 0)):
        cpu.reg_write(R4, ARG)
        cpu.mem_write(ARG, bytes([0, state, 29, 0, command, 21]))
        admitted = state in (3, 4, 6) and command in (1, 2)
        result = run(pc, pc+(34 if admitted else 40 if state == 2 else 44))
        require(not admitted or (result, cpu.reg_read(R1)) == (21, command-1),
                'different saved mode')
    mapping = [run((0x10264962, 0x10264826)[i], STOP, mode) for mode in (10, 11, 21, 25, 29)]
    require(mapping == [9, 9, 9, 9, 6], 'different outgoing stream')
    return dict(lookup=3, halt=8, start=2, drain=4, saved=5, stream=mapping)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=MASTERS)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    print(json.dumps(controls(args.build, args.master.read_bytes())))
