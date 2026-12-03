"""Trace stock resource 0x50 transfer requests and compare an offline DMA model with no fill."""

import argparse
from pathlib import Path
from typing import NamedTuple

from unicorn import (UC_ERR_READ_UNMAPPED, UC_HOOK_MEM_READ, UC_HOOK_MEM_READ_UNMAPPED,
                     UC_HOOK_MEM_WRITE, UC_PROT_READ, UcError)
from unicorn.arm_const import UC_ARM_REG_PC as PC, UC_ARM_REG_R0 as R0

from analyze_frame_producer import BASE, BUILDS, RAM, STACK, STOP, load_master
from trace_card_avc import CAPTURE, prepare_mutex_pool, source_probe
from trace_card_wait import enter
from trace_mipu_registration import SITES as REGISTRATION, initialise
from trace_mipu_wait import INFINITE, WAIT, NativeFlags, SITES as KERNEL, WaitTrace, ensure_page, word
from trace_resource50 import SITES as ARENA


class FillSites(NamedTuple):
    group_lookup: int
    whole_call: int
    slice_return: int
    footer_load: int
    count_store: int
    start_store: int


SITES = {
    'C1.70': FillSites(0x10248498, 0x104b6c1e, 0x103a6f30, 0x103e322e, 0x10295ec6, 0x10295f82),
    'C1.62': FillSites(0x1024835c, 0x104b315a, 0x103a6204, 0x103e2356, 0x10295c9a, 0x10295d56),
}
OFFSET = 0xca0f0
MMIO = 0x04251000


def prepare(trace, version):
    """Run native allocation, channel reservation, device registration and binding windows."""
    flags = NativeFlags(trace, KERNEL[version])
    prepare_mutex_pool(trace, flags, version, 2, RAM + 0xc0000)
    # The kernel can reject IRQ registration in this partial boot. No IRQ is delivered.
    irq = 0x80430200
    table = word(trace, word(trace, word(trace, 0x10100024) + 0x3c) + 0x1bc)
    flags.services[irq] = word(trace, table + 4 * ((irq >> 16) - 0x10000))
    arena, capture = ARENA[version], CAPTURE[version]
    ensure_page(trace, MMIO)
    for start, stop in (
        (0x102000ba, 0x102000be), (arena.build_call, arena.write + 4),
        (0x1020004a, 0x102001aa), (0x1020009a, 0x102000a2),  # IRQ and channel tables
        (0x102015b6, 0x102015be), (0x10200fee, 0x10200ff2), (0x102015fa, 0x102015fe),
        (capture.bind, capture.bind + 10),
    ):
        enter(trace, start, stop, STACK, ())
    row = word(trace, capture.table_literal) + 0x50 * 0x1c
    resource_id, offset, backing, length, _, group_id, _ = trace.unpack(row, '7I')
    assert (resource_id, offset, backing, length, group_id) == (0x50, 0, 0xc7f00000, 0x168000, 0x20)
    assert word(trace, capture.field) == backing
    enter(trace, SITES[version].group_lookup, STOP, STACK, (group_id,))
    source, alternate, extent, used = trace.unpack(trace.cpu.reg_read(R0), '4I')
    assert (source, alternate, extent, used) == (0x13e80000, 0, 0x180000, length)
    return backing, length, source, extent, flags


def replay(master, version, route, case, tag=0):
    s, capture = SITES[version], CAPTURE[version]
    trace = WaitTrace(master, BUILDS[version][1])
    cpu = trace.cpu
    initialise(trace, REGISTRATION[version])
    with source_probe(trace):
        backing, length, source, extent, flags = prepare(trace, version)
        assert BASE + len(master) <= source
        footer = source + extent - 4
        cpu.mem_map(backing, length)  # Identical zeroed destination in every case.
        if case != 'master only':
            cpu.mem_map(source, extent)
            if case != 'bad footer':
                cpu.mem_write(footer, b'ENDM')
            cpu.mem_write(source + OFFSET, tag.to_bytes(2, 'little'))
            cpu.mem_protect(source, extent, UC_PROT_READ)

        writes, reads, cpu_data_accesses = [], [], []

        def observe_write(cpu, access, addr, width, value, unused):
            assert width == 4
            writes.append((cpu.reg_read(PC), addr, value))

        def observe_read(cpu, access, addr, width, value, unused):
            reads.append((cpu.reg_read(PC), addr, width))
            return False  # Leave a missing external page unmapped.

        def observe_payload(cpu, access, addr, width, value, unused):
            cpu_data_accesses.append((cpu.reg_read(PC), addr, width))

        cpu.hook_add(UC_HOOK_MEM_WRITE, observe_write, begin=MMIO, end=MMIO + 0xff)
        cpu.hook_add(UC_HOOK_MEM_WRITE, observe_payload, begin=backing, end=backing + length - 1)
        cpu.hook_add(UC_HOOK_MEM_READ, observe_payload, begin=source + OFFSET, end=source + OFFSET + 1)
        read_hook = UC_HOOK_MEM_READ_UNMAPPED if case == 'master only' else UC_HOOK_MEM_READ
        cpu.hook_add(read_hook, observe_read, begin=footer, end=footer + 3)
        start = 0x10200aec if route == 'phase 8' else s.whole_call
        # The negative marker returns from the resource-0x50 call before the next ID.
        rejected = s.slice_return if route == 'phase 8' else s.whole_call + 6
        stop = rejected if case == 'bad footer' else s.start_store + 2
        caller = cpu.context_save()
        try:
            enter(trace, start, stop, STACK, ())
        except UcError as exc:
            if case != 'master only' or exc.errno != UC_ERR_READ_UNMAPPED:
                raise
            assert reads == [(s.footer_load, footer, 4)], reads
            assert not writes and not cpu_data_accesses, (writes, cpu_data_accesses)
            assert cpu.reg_read(PC) == s.footer_load
            return f'BLOCKED at {s.footer_load:#010x}: external footer {footer:#010x} unavailable'
        assert case != 'master only' and reads == [(s.footer_load, footer, 4)], reads
        assert not cpu_data_accesses, cpu_data_accesses
        if case == 'bad footer':
            assert not writes and cpu.reg_read(R0) == 0
            return 'PASS: rejected footer, zero transfer commands'

        bank = MMIO + (0x40 if route == 'phase 8' else 0x70)
        count = 0xca100 if route == 'phase 8' else length
        assert writes[:3] == [
            (s.count_store, bank, count - 1),
            (s.count_store + 8, bank + 4, source),
            (s.count_store + 0x10, bank + 8, backing),
        ], writes
        assert writes[-1] == (s.start_store, bank + 0x18, 0x11109003), writes
        n_minus_one, src, dst = trace.unpack(bank, '3I')
        assert OFFSET + 2 <= n_minus_one + 1 <= min(extent, length)
        assert trace.unpack(dst + OFFSET, 'H') == (0,)
        # Continue from the issued command to the native wait service. The tag
        # measurement below starts at the producer in a separate caller window.
        trace.advance(s.start_store + 2, flags.services[WAIT], thumb=True)
        _, selector, (handle, mask, _, _), timeout = flags.calls[-1]
        assert selector == WAIT and timeout == INFINITE and flags.bits(handle) & mask == 0
        assert mask == (2 if route == 'phase 8' else 4)
        assert not cpu_data_accesses, cpu_data_accesses
        if case == 'modeled transfer':
            # Only the bench performs this bus operation, using the programmed registers.
            cpu.mem_write(dst, bytes(cpu.mem_read(src, n_minus_one + 1)))

        cpu.context_restore(caller)
        observed = []

        def sample(cpu, access, addr, width, value, unused):
            observed.append((cpu.reg_read(PC), addr, width))

        cpu.hook_add(UC_HOOK_MEM_READ, sample, begin=dst + OFFSET, end=dst + OFFSET + 1)
        enter(trace, capture.entry, capture.read + 4, STACK, ())
        assert observed == [(capture.read, dst + OFFSET, 2)], observed
        result = cpu.reg_read(R0)
        assert result == (tag if case == 'modeled transfer' else 0), hex(result)
        return (f'PASS: command {src:#010x} -> {dst:#010x}, length {n_minus_one + 1:#x}; '
                f'wait mask {mask:#x}; LDRH {capture.read:#010x} [{dst + OFFSET:#010x}] = {result:#06x} '
                f'(source tag {tag:#06x} at {src + OFFSET:#010x})')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('version', choices=SITES)
    parser.add_argument('master', type=Path, help='Exact extracted EG master for this build')
    args = parser.parse_args()
    if not __debug__:
        parser.exit(1, 'BLOCKED: run without -O to enable trace assertions\n')
    try:
        master = load_master(args.master, args.version)
    except (OSError, ValueError) as exc:
        parser.exit(1, f'{args.version} BLOCKED: {exc}\n')
    failed = False
    for route in ('phase 8', 'whole resource'):
        cases = [('master only', 0), ('bad footer', 0x5217), ('no fill', 0x5217),
                 ('modeled transfer', 0x5217), ('modeled transfer', 0xa6c3)]
        for case, tag in cases:
            try:
                result = replay(master, args.version, route, case, tag)
            except (AssertionError, UcError) as exc:
                result = f'FAIL: {exc}'
                failed = True
            print(f'{args.version} | {route} | {case} | {result}')
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
