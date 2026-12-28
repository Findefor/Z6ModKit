"""Conditional stock checkpoints, not saved settings, live mode selection or queue injection."""
import argparse
import json
from pathlib import Path
import struct

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_THUMB
from unicorn.arm_const import (UC_ARM_REG_R0 as R0, UC_ARM_REG_R1 as R1, UC_ARM_REG_R2 as R2,
                               UC_ARM_REG_R4 as R4, UC_ARM_REG_R5 as R5, UC_ARM_REG_R6 as R6,
                               UC_ARM_REG_SP as SP, UC_ARM_REG_LR as LR, UC_ARM_REG_PC as PC)

from avc_producer_config import AVC_PROPERTIES
from check_nikon_reroute import BASE, MASTERS, fidelity, require

ARG, FMT, REQUEST, RETURN = 0x20000000, 0x20001000, 0x20002000, 0x20003000


def machine(image, build):
    require(fidelity.digest(image) == MASTERS[build], 'unknown EG master')
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    size = (len(image)+4095) & ~4095
    cpu.mem_map(BASE, size)
    cpu.mem_write(BASE, image)
    cpu.mem_protect(BASE, size, 5)
    cpu.mem_map(ARG, 0x20000)
    cpu.mem_map(0xc1800000, 0x2000000)

    def lock(cpu, pc, width, unused):
        cpu.reg_write(PC, cpu.reg_read(LR))

    for pc in AVC_PROPERTIES[build][2:4]:
        cpu.hook_add(UC_HOOK_CODE, lock, begin=pc, end=pc)
    return cpu


def run(cpu, pc, stop=RETURN, regs=()):
    cpu.reg_write(SP, ARG+0x1f000)
    cpu.reg_write(LR, RETURN+1)
    for reg, value in regs:
        cpu.reg_write(reg, value)
    try:
        cpu.emu_start(pc | 1, stop, count=50000)
    except Exception as e:
        raise ValueError(f'failed at {cpu.reg_read(PC):08x}') from e
    require(cpu.reg_read(PC) == stop, 'checkpoint not reached')
    return cpu.reg_read(R0)


def word(cpu, p):
    return struct.unpack('<I', cpu.mem_read(p, 4))[0]



def layout(cpu, image, build):
    """Check Thumb call edges and both live-property descriptors, not just nearby constants."""
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
    from check_nikon_saved_format import journal_layout, record_location

    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    i = int(build == 'C1.62')
    upper, lower = 0xed4*i, 0xed0*i
    veneer = (0x10662e50, 0x10665b64)[i]
    edges = [(0x103197cc-0x974*i, 'movs', 'r0, #0'),
             (0x103197ce-0x974*i, 'bl', veneer),
             (0x103198be-0x974*i, 'b.w', veneer),
             (veneer, 'b.w', 0x1045b978-upper),
             (0x1045b97e-upper, 'strb', 'r0, [r2, #2]'),
             (0x1045a964-upper, 'movw', 'r0, #0x1623'),
             (0x1045a968-upper, 'bl', 0x10100490),
             (0x1045a96c-upper, 'strb', 'r0, [r4, #0x17]'),
             (0x1045a73c-upper, 'bl', 0x1045a4e4-upper),
             (0x1045a880-upper, 'bl', 0x10492892-lower)]
    for pc, op, arg in ((0x10488a7a, 'movs', 'r3, #0x20'), (0x10488a7c, 'movs', 'r2, #0x3c'),
                        (0x10488a7e, 'movs', 'r1, #2'), (0x10488a82, 'bl', 0x105537a4-0x3bc4*i),
                        (0x1048821c, 'bl', 0x10553a00-0x3bc4*i),
                        (0x10488228, 'blx', (0x1035d1ec, 0x1035c294)[i]),
                        (0x10488234, 'bl', 0x105539b2-0x3bc4*i),
                        (0x10488286, 'bl', 0x104a5210-lower),
                        (0x104a5210, 'b.w', 0x104a43ca-lower),
                        (0x104a43e2, 'bl', 0x104a50ea-lower),
                        (0x104883ce, 'bl', 0x10553852-0x3bc4*i)):
        edges.append((pc-lower, op, arg))
    for pc, op, arg in edges:
        ins = next(md.disasm(image[pc-BASE:pc-BASE+4], pc))
        require(ins.mnemonic == op and ins.op_str == (f'#{arg:#x}' if isinstance(arg, int) else arg),
                f'unexpected instruction {pc:x}')
    record = (0x11906c88, 0x118ee3d0)[i]
    keys = word(cpu, record+8)
    require(word(cpu, record+16) == 0x1032c92b-0x974*i and word(cpu, keys) == 9
            and struct.unpack('<9I', cpu.mem_read(word(cpu, keys+4), 36)) ==
            (0x1b0c, 2, 0x1623, 0x2014, 0x40000100, 0x4000032c, 0x4000012c, 0x1042, 0x1043),
            'wrong rule or argument layout')
    journal = journal_layout(image, build)[0]
    descriptors = {}
    for key in (2, 0x1623):
        page = word(cpu, 0x10101f94)+28*(key >> 8)
        start, size = struct.unpack('<HH', cpu.mem_read(page+12, 4))
        pc = word(cpu, 0x10101be0)+16*(start+(key & 255))
        kind, width, address, factory = struct.unpack('<4I', cpu.mem_read(pc, 16))
        require((key & 255) < size and (kind, width) == (7, 4)
                and record_location(address, width, journal) is None, 'not a live cell')
        descriptors[hex(key)] = [hex(x) for x in (pc, address, factory, word(cpu, factory))]
    return dict(properties=descriptors, edges=len(edges))


def message(cpu, i, value, override, snapshot):
    # A conditional nine-word input to the rule. Stop before publishing. Pass the
    # actual computed key/value into a separate one-entry notification fixture.
    cpu.mem_write(ARG+0x100, struct.pack('<9I', 0, value, 0, 1, 0, 0, override, override, 0))
    n = run(cpu, 0x1032c92a-0x974*i, 0x1032c970-0x974*i, ((R1, ARG+0x100),))
    k, v = [word(cpu, cpu.reg_read(r)) for r in (R1, R2)]
    require((n, k, v) == (1, 0x1623, 29 if override else value), 'rule output')
    cpu.mem_write(ARG+4, struct.pack('<III', n, k, v))
    run(cpu, 0x1045ae92-0xed4*i, 0x1045b250-0xed4*i, ((R0, 0), (R1, ARG)))
    require(cpu.mem_read(snapshot+0x17, 1)[0] == v, 'notification not delivered')
    return v


def compatible(cpu, upper):
    # Synthetic matching dimension, rate and option fields; vary only the pointed mode byte.
    cpu.mem_write(ARG, struct.pack('<I', ARG+0x4000)+bytes([0, 1, 4, 0, 0, 1])+bytes(11))
    passed = []
    for mode in (17, 18, 19):
        cpu.mem_write(ARG+0x41c0, bytes([mode]))
        passed.append(run(cpu, 0x1045a4e4-upper, regs=((R0, FMT), (R1, ARG))))
    return passed


def trial(cpu, build, prop, kind, override=0):
    i = int(build == 'C1.62')
    upper, lower = 0xed4*i, 0xed0*i
    mapper, lock = AVC_PROPERTIES[build][:2]
    snapshot = word(cpu, ((lock+8) & ~3)+0x3f8)
    cpu.mem_write(snapshot, bytes(0x190))
    cpu.mem_write(snapshot, bytes([1, 4, 4]))
    for off, value in ((7, 1), (0x18c, 1)):
        cpu.mem_write(snapshot+off, bytes([value]))
    value = message(cpu, i, prop, override, snapshot)
    cpu.mem_write(FMT, bytes(0xf0))
    run(cpu, mapper, regs=((R0, kind), (R1, FMT)))
    fmt = cpu.mem_read(FMT, 28)
    special = int(value == 18)
    require(word(cpu, FMT) == 1 and word(cpu, FMT+16) == special, 'different format')
    passed = None if kind else compatible(cpu, upper)
    if not kind:
        require(passed == [1-special, 1, 1-special], 'different compatibility check')
    cpu.mem_write(REQUEST+2, bytes([kind]))
    run(cpu, 0x1045a7e2-upper, 0x104893f6-lower, ((R4, FMT), (R5, REQUEST), (R6, FMT+0x40)))
    session = 0xc1f59078-i*0x2a80
    result = cpu.mem_read(session, 128)
    require(result[0x66:0x69] == (bytes([2, 5, 0]) if kind else bytes([1, 2, 0])), 'different preset')
    require(result == cpu.mem_read(cpu.reg_read(R6), 128), 'session copy mismatch')
    run(cpu, 0x1048905c-lower, 0x10488bda-lower)
    require(result == cpu.mem_read(session-0x228, 128), 'worker copy mismatch')
    flags = [result[j] for j in (0x64, 0x65, 0x70)]
    require(flags == ([1, 0, 0] if kind or special else [0, 1, 0]), 'different opener')
    return dict(input=prop, override=override, received=value, request=kind, format10=special,
                compatibility=passed, preset=list(result[0x66:0x69]), flags=flags)


def check(image, build):
    cpu = machine(image, build)
    result = layout(cpu, image, build)
    trials = [trial(cpu, build, value, 0) for value in (0, 17, 18, 19)]
    trials.append(trial(cpu, build, 18, 0, 1))
    trials.extend(trial(cpu, build, 0, k) for k in (1, 2))
    require(trial(cpu, build, 0, 0) == trials[0], 'mapper carry-over')
    return dict(build=build, master=MASTERS[build], base=hex(BASE), cases=trials, **result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=AVC_PROPERTIES)
    parser.add_argument('image', type=Path)
    args = parser.parse_args()
    print(json.dumps(check(args.image.read_bytes(), args.build), sort_keys=True))
