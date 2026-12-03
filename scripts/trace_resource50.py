"""Follow resource 0x50 from stock table initialization up to the capture producer's halfword load."""

import argparse
from pathlib import Path
from typing import NamedTuple

from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_WRITE, UcError
from unicorn.arm_const import UC_ARM_REG_PC as PC, UC_ARM_REG_R0 as R0

from analyze_frame_producer import BUILDS, RAM, STACK, load_master
from trace_card_avc import (CAPTURE, MUTEX_CREATE, MUTEX_LOCK, MUTEX_UNLOCK,
                            prepare_mutex_pool, source_probe)
from trace_card_wait import enter
from trace_mipu_registration import SITES as REGISTRATION, initialise
from trace_mipu_wait import NativeFlags, SITES as KERNEL, WaitTrace, word


class ResourceSites(NamedTuple):
    seed: int           # Allocator initializer entry
    cursor: int         # Next free address in RAM
    allocate: int       # Allocator entry
    build_call: int     # Boot-phase caller of the bulk initializer
    builder: int        # Bulk resource-table initializer entry
    arena: int          # RAM word holding its allocation result
    write: int          # Store to descriptor + 8
    setter_store: int   # Store to the capture producer's global


SITES = {
    'C1.70': ResourceSites(0x103c8164, 0xc18ab558, 0x103c817a, 0x103a6c28, 0x1024821c,
                          0xc185e5f8, 0x10248250, 0x102fadba),
    'C1.62': ResourceSites(0x103c7334, 0xc18a8ad8, 0x103c734a, 0x103a5efc, 0x102480e0,
                          0xc185e184, 0x10248114, 0x102fa582),
}


def replay(master, version, run_builder):
    s, capture = SITES[version], CAPTURE[version]
    trace = WaitTrace(master, BUILDS[version][1])
    cpu = trace.cpu
    row = word(trace, capture.table_literal) + 0x50 * 0x1c
    events = []

    def observe(cpu, access, addr, width, value, unused):
        assert width == 4, f'unexpected access width {width} at {addr:#x}'
        if access == UC_MEM_WRITE:
            events.append(('write', cpu.reg_read(PC), addr, value))
        else:
            events.append(('read', cpu.reg_read(PC), addr, word(trace, addr)))

    words = (s.cursor, s.arena, row + 4, row + 8, capture.field)
    for addr in words:
        cpu.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, observe, begin=addr, end=addr)

    initialise(trace, REGISTRATION[version])
    assert sorted(events) == sorted(('write', 0x10020072, addr, 0) for addr in words), events
    assert trace.unpack(row, '7I') == (0x50, 0, 0, 0x168000, 0, 0x20, 0)
    events.clear()

    with source_probe(trace):
        flags = NativeFlags(trace, KERNEL[version])
        prepare_mutex_pool(trace, flags, version, 1, RAM + 0xc0000)
        # Same Thumb BL on both masters, including return to its caller.
        enter(trace, 0x102000ba, 0x102000be, STACK, ())
        seed = word(trace, s.cursor)
        expected = [('write', s.seed + 0xe, s.cursor, seed)]
        services = [MUTEX_CREATE]
        assert seed == 0xc7f00000
        backing = 0
        if run_builder:
            # First allocation after the native seed, through the row store inclusive.
            # Restore caller registers at the cut so only firmware RAM changes
            # carry into the identical bind and producer entry windows.
            caller = cpu.context_save()
            enter(trace, s.build_call, s.write + 4, STACK, ())
            cpu.context_restore(caller)
            offset = word(trace, row + 4)
            backing = seed + offset
            expected.extend([
                ('read', s.allocate + 0x12, s.cursor, seed),
                ('write', s.allocate + 0x16, s.cursor, seed + 0x3a0000),
                ('write', s.builder + 0xc, s.arena, seed),
                ('read', s.write - 8, s.arena, seed),
                ('read', s.write - 6, row + 4, offset),
                ('write', s.write, row + 8, backing),
            ])
            services.extend((MUTEX_LOCK, MUTEX_UNLOCK))

        enter(trace, capture.bind, capture.bind + 10, STACK, ())
        enter(trace, capture.entry, capture.read, STACK, ())
        expected.extend([
            ('read', capture.lookup_read, row + 8, backing),
            ('write', s.setter_store, capture.field, backing),
            ('read', capture.read - 6, capture.field, backing),
        ])
        assert events == expected, events
        assert [call[1] for call in flags.calls] == services, flags.calls
        # The stopped instruction is ldrh.w r0, [r0, #0xf0]. Observe its
        # effective address without reading or providing the addressed bytes.
        assert bytes(cpu.mem_read(capture.read, 4)) == bytes.fromhex('b0 f8 f0 00')
        effective = cpu.reg_read(R0) + 0xf0
        assert effective == backing + 0xca0f0
    return row, events, effective


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--master-170', required=True, type=Path)
    parser.add_argument('--master-162', required=True, type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.exit(1, 'BLOCKED: run without -O to enable trace assertions\n')
    failed = False
    for version, path in (('C1.70', args.master_170), ('C1.62', args.master_162)):
        try:
            master = load_master(path, version)
        except (OSError, ValueError) as exc:
            print(f'{version} BLOCKED: {exc}')
            failed = True
            continue
        for label, run_builder in (('zero control', False), ('stock table prefix', True)):
            try:
                row, events, effective = replay(master, version, run_builder)
            except (AssertionError, UcError) as exc:
                print(f'{version} {label} FAIL: {exc}')
                failed = True
                continue
            print(f'{version} {label} PASS; descriptor {row:#010x}; reset copy stored zero at +8')
            for access, pc, addr, value in events:
                print(f'  {pc:#010x}  {access:5} [{addr:#010x}]  {value:#010x}')
            print(f'  stopped before {CAPTURE[version].read:#010x}: halfword at {effective:#010x}')
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
