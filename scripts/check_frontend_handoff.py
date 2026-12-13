"""Check output-2 slot readback and AVC bank notices on a stock offline Z6 II master."""
import argparse
from pathlib import Path
from typing import NamedTuple

from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_READ, UC_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R4, UC_ARM_REG_R5

from analyze_frame_producer import ARG, BUILDS, EVENT, STACK, Trace, load_master
from trace_card_format import ensure_page


class Sites(NamedTuple):
    write_bank: int
    front_callback: int
    pool_lookup: int
    notice: int
    latch: int
    signal: int


SITES = {
    'C1.62': Sites(0x1020c354, 0x10239068, 0x102cd7a2, 0x104a3d74, 0xc1d3f488, 0x1035ba38),
    'C1.70': Sites(0x1020c358, 0x10239128, 0x102cdb56, 0x104a4c44, 0xc1d41f08, 0x1035c98c),
}


def check_frontend(trace, sites):
    ensure_page(trace, 0x20069000)
    ensure_page(trace, 0xc18096c4)  # Wrapper reads a context word unused on these paths.
    # Distinct tables expose the bank selector. This is diagnostic MMIO.
    expected = []
    for bank in (0, 1):
        slots = [0x81000000 + (4 * bank + i) * 0x100000 for i in range(4)]
        trace.put(ARG, '4I', *slots)
        trace.run(sites.write_bank, 2, bank, ARG)
        expected.extend(slots)
    assert trace.unpack(0x20069a50, '8I') == tuple(expected)

    trace.put(0x20069870, 'I', 0x5a)
    trace.put(0x20069a70, '4I', 3, 0x102, expected[2], expected[2] + 0x300)
    trace.put(0x20069b78, '2I', 0x90200000, 0x90200400)
    local = STACK - 0x28  # Three saved registers and 0x1c bytes of locals.
    for status in (0, 1 << 26):
        trace.put(EVENT + 0x14, 'I', status)
        trace.cpu.mem_write(local, bytes([0xa5]) * 24)
        accesses = []

        def watch(cpu, access, addr, size, value, unused):
            accesses.append((access, addr, size))

        hook = trace.cpu.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, watch)
        try:
            trace.run(sites.front_callback, 0x41072803, EVENT)
        finally:
            trace.cpu.hook_del(hook)
        reads = [addr for op, addr, _ in accesses if op == UC_MEM_READ and 0x20069000 <= addr < 0x2006a000]
        assert reads == ([0x20069870, 0x20069a74, 0x20069a78, 0x20069a7c,
                          0x20069b78, 0x20069b7c] if status else [])
        assert all(STACK - 0x40 <= addr and addr + size <= STACK for op, addr, size in accesses
                   if op == UC_MEM_WRITE)
        assert not any(addr < local + 24 and addr + size > local for op, addr, size in accesses
                       if op == UC_MEM_READ)
        if status:
            assert trace.unpack(local, '6I') == (0x025a, expected[2], expected[2] + 0x300,
                                                  0, 0x90200000, 0x90200400)
        else:
            assert bytes(trace.cpu.mem_read(local, 24)) == bytes([0xa5]) * 24


def check_reused_key(trace, sites):
    pool, node = ARG + 0x100, ARG + 0x200
    free_head = pool + 0x24
    key = 0x81000000
    # Each epoch supplies one current descriptor. The lookup always receives the old key.
    for epoch, slot in enumerate((0, 1, 2, 3, 0)):
        descriptor = ARG + 0x300 + 0x40 * epoch
        trace.put(node, '3I', node, node, descriptor)
        trace.put(pool + 0x10, '8I', node, node, 1, 1, node, free_head, free_head, 0)
        trace.put(descriptor + 0x0c, 'I', key + 0x100000 * slot)
        trace.run(sites.pool_lookup, key, pool)
        assert trace.cpu.reg_read(UC_ARM_REG_R0) == (descriptor if slot == 0 else 0)
        assert trace.unpack(pool + 0x18, 'I') == ((0 if slot == 0 else 1),)


class OwnerSites(NamedTuple):
    load_backing: int
    align: int
    pick_head: int
    match_call: int
    lock: int
    unlock: int


OWNER = {
    'C1.62': OwnerSites(0x103062f8, 0x10306302, 0x1023b9b8, 0x1023b9e2,
                         0x1035c268, 0x1035c262),
    'C1.70': OwnerSites(0x10306b30, 0x10306b3a, 0x1023ba78, 0x1023baa2,
                         0x1035d1c0, 0x1035d1ba),
}


def put_one(trace, head, node, value):
    """Supply one ready list entry and its empty free-node sentinel."""
    free = head + 0x14
    trace.put(node, '3I', node, node, value)
    trace.put(head, '8I', node, node, 1, 1, node, free, free, 0)


def check_frame_assignment(trace, sites, lookup):
    frame, pool, node, backing = (ARG + n for n in (0x1000, 0x1200, 0x1400, 0x1500))
    match_pool, match_node = ARG + 0x1800, ARG + 0x1900
    trace.put(frame + 0x40, 'I', 1)
    # The getter takes and releases a mutex. This single-threaded test exercises
    # list removal, not kernel scheduling. Validate the actual lock object.
    def mutex(cpu, address, size, unused):
        assert cpu.reg_read(UC_ARM_REG_R0) == pool + 4
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    hooks = [trace.cpu.hook_add(UC_HOOK_CODE, mutex, begin=pc, end=pc)
             for pc in (sites.lock, sites.unlock)]
    keys = []
    try:
        # Distinct, bench-labelled descriptors over five publications. The
        # first and last backing starts and aligned keys are exactly equal.
        for epoch, offset in enumerate((1, 0x100001, 0x200001, 0x300001, 1)):
            desc = ARG + 0x2000 + epoch * 0x100
            address = 0x81000000 + offset
            trace.put(desc + 4, 'I', backing)
            trace.put(backing, 'I', address)
            trace.run(sites.load_backing, stop=sites.load_backing + 6,
                      regs=((UC_ARM_REG_R4, desc),))
            assert trace.cpu.reg_read(UC_ARM_REG_R5) == address
            # Omit the geometry initializer between these two windows. R5 is
            # retained explicitly from the original backing load.
            trace.run(sites.align, stop=sites.align + 10)
            key, = trace.unpack(desc + 0x34, 'I')
            assert key == ((address + 511) & ~511)
            put_one(trace, pool + 0x50, node, desc)
            trace.put(frame + 0x68, 'I', 0)
            trace.run(sites.pick_head, stop=sites.match_call,
                      regs=((UC_ARM_REG_R4, frame), (UC_ARM_REG_R5, pool)))
            assert trace.unpack(frame + 0x68, 'I') == (desc,)
            assert trace.unpack(pool + 0x58, 'I') == (0,)
            assert trace.cpu.reg_read(UC_ARM_REG_R0) == key
            keys.append(key)

            # A separate native lookup with the original A key. The host
            # chooses when it is delivered and when a new candidate exists.
            candidate = ARG + 0x2800 + epoch * 0x100
            trace.put(candidate + 0x0c, 'I', key)
            put_one(trace, match_pool + 0x10, match_node, candidate)
            trace.run(lookup, keys[0], match_pool)
            expected = candidate if epoch in (0, 4) else 0
            assert trace.cpu.reg_read(UC_ARM_REG_R0) == expected
            if expected:
                trace.run(lookup, key, match_pool)
                assert trace.cpu.reg_read(UC_ARM_REG_R0) == 0
        assert len(set(keys)) == 4 and keys[0] == keys[-1]
    finally:
        for hook in hooks:
            trace.cpu.hook_del(hook)


def check_notice(trace, sites):
    ensure_page(trace, sites.latch)
    ensure_page(trace, 0xc1808d54)  # AVC event handle, read before the signal call.
    for notice, initial, latched, first_mask in ((2, 0, 1, 0x80), (3, 0, 2, 0x80), (3, 1, 1, 0x200)):
        trace.put(EVENT, 'B', notice)
        trace.put(sites.latch, 'B', initial)
        trace.run(sites.notice, 0, EVENT, stop=sites.signal)
        assert trace.unpack(sites.latch, 'B') == (latched,)
        assert trace.cpu.reg_read(UC_ARM_REG_R1) == first_mask


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('version', choices=SITES)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error('run without optimization to keep trace assertions enabled')
    trace = Trace(load_master(args.master, args.version), BUILDS[args.version][1])
    check_frontend(trace, SITES[args.version])
    check_reused_key(trace, SITES[args.version])
    check_notice(trace, SITES[args.version])
    check_frame_assignment(trace, OWNER[args.version], SITES[args.version].pool_lookup)
    print(args.version, 'PASS: 5 ready-head assignments, delayed A takes new candidate; duplicate on empty misses')
    print(args.version, 'PASS: two MMIO banks, callback gate and stack lifetime, A/B/C/D/A lookup, three notice controls')
