#!/usr/bin/env python3
"""Check the stock parameter +0x68 table upload on both local Z6 II masters."""

import argparse
from pathlib import Path
import struct

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_MEM_WRITE, UC_MODE_THUMB, UC_PROT_EXEC, UC_PROT_READ
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_SP

from analyze_frame_producer import BUILDS, C162_PACKAGE, load_master
from fw_inspect import BASE, PATH


SITES = {
    # Caller window, end, upload helper, ROM destination table, native word store.
    "C1.62": (0x102e74e8, 0x102e750a, 0x1036d8d4, 0x1078c5c8, 0x1036e3d6),
    "C1.70": (0x102e77f4, 0x102e7816, 0x1036e0d0, 0x1078f148, 0x1036ebd2),
}
MIPU = 0x20380000
INSTANCE_STRIDE = 0x40000
RAM = 0x40000000
PARAM, HANDLE, POINTERS, ROWS, STACK = (RAM + n for n in (0x100, 0x200, 0x300, 0x400, 0x3f00))
SLOT_COUNT = 22
ROW_BYTES = 64


def replay(image, build):
    entry, stop, helper, rom, store = SITES[build]
    destinations = struct.unpack_from("<22I", image, rom - BASE)
    assert destinations == tuple(MIPU + 0x1400 + ROW_BYTES * slot for slot in range(SLOT_COUNT))

    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    image_size = (len(image) + 4095) & ~4095
    cpu.mem_map(BASE, image_size)
    cpu.mem_write(BASE, image)
    cpu.mem_protect(BASE, image_size, UC_PROT_READ | UC_PROT_EXEC)
    cpu.mem_map(RAM, 0x4000)
    writes = []

    def observe(uc, access, addr, size, value, unused):
        assert size == 4 and uc.reg_read(UC_ARM_REG_PC) == store
        writes.append((addr, value & 0xffffffff))

    for instance in (0, 1):
        base = MIPU + instance * INSTANCE_STRIDE
        cpu.mem_map(base, 0x6000)
        cpu.hook_add(UC_HOOK_MEM_WRITE, observe, begin=base, end=base + 0x5fff)

    # Put an independent canary at index 22, outside the stock loop, and
    # leave holes in the 22-slot table to distinguish per-slot null checks.
    live_slots = (0, 1, 10, 11, 12, 21)
    for slot in (*live_slots, SLOT_COUNT):
        pos = ROWS + ROW_BYTES * slot
        words = tuple(0x80000000 | (slot << 16) | (word + 1) for word in range(ROW_BYTES // 4))
        cpu.mem_write(pos, struct.pack("<16I", *words))
        cpu.mem_write(POINTERS + 4 * slot, struct.pack("<I", pos))

    def run(pointer, instance):
        cpu.mem_write(PARAM + 0x68, struct.pack("<I", pointer))
        cpu.mem_write(HANDLE + 4, bytes([instance]))
        cpu.reg_write(UC_ARM_REG_R4, HANDLE)
        cpu.reg_write(UC_ARM_REG_R5, PARAM)
        cpu.reg_write(UC_ARM_REG_SP, STACK)
        writes.clear()
        cpu.emu_start(entry | 1, stop, count=10000)
        assert cpu.reg_read(UC_ARM_REG_PC) == stop

    for instance in (0, 1):
        expected = []
        for slot in live_slots:
            words = struct.unpack("<16I", cpu.mem_read(ROWS + ROW_BYTES * slot, ROW_BYTES))
            dest = destinations[slot] + instance * INSTANCE_STRIDE
            expected.extend((dest + 4 * offset, value) for offset, value in enumerate(words))
        run(POINTERS, instance)
        assert writes == expected, (build, instance, writes)
        run(0, instance)
        assert not writes, (build, instance, writes)

    print(f"{build} PASS master {BUILDS[build][0]}; parameter caller {entry:#x}, helper {helper:#x}, "
          f"table {rom:#x}, store {store:#x}")
    print(f"  MIPU0 and MIPU1: {len(live_slots)} tagged rows / {len(expected)} word writes each; "
          "zero writes with null +0x68; null slots and out-of-range slot 22 skipped")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-162", type=Path, default=C162_PACKAGE)
    parser.add_argument("--master-170", type=Path, default=PATH)
    args = parser.parse_args(argv)
    if not __debug__:
        parser.error("use Python without -O")
    for build, path in (("C1.62", args.source_162), ("C1.70", args.master_170)):
        replay(load_master(path, build), build)


if __name__ == "__main__":
    main()
