"""Replay two EG-master header reads from an unmodified local Z6 II package."""
import argparse
from hashlib import sha256
from pathlib import Path
import struct
from typing import NamedTuple

from unicorn import (Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_MODE_THUMB,
                     UC_PROT_EXEC, UC_PROT_READ)
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_SP

from analyze_frame_producer import ARG_REGS, BASE, RAM, STACK
from check_group20_source import FOOTER, ROOT, SAMPLE, decode_package, release


class Sites(NamedTuple):
    after_directory: int
    first_fragment: int
    end: int
    parser: int
    config: int
    buffer_slot: int
    version_scratch: int
    seek: int
    read: int
    cache_before: int
    cache_after: int
    ctype: int
    format_selector: int
    transform: int
    first_decoded: int
    second_decoded: int
    first_byte_filter: int
    compare: int
    format_call: int


SITES = {
    'C1.70': Sites(
        after_directory=0x1039e076, first_fragment=0x1039e406, end=0x1039e1b0,
        parser=0xc25d84e0, config=0xc25d821c,
        buffer_slot=0xc1887c00, version_scratch=0xc25d88f4, seek=0x104d6934, read=0x104d6926,
        cache_before=0x1034bde8, cache_after=0x1034bdac, ctype=0x103f9888,
        format_selector=0x1039ce74, transform=0x103af6c6, first_decoded=0x1039e466,
        second_decoded=0x1039e508, first_byte_filter=0x1039e484, compare=0x103e321e,
        format_call=0x1039e608),
    'C1.62': Sites(
        after_directory=0x1039d362, first_fragment=0x1039d6f2, end=0x1039d49c,
        parser=0xc25d5820, config=0xc25d555c,
        buffer_slot=0xc1887780, version_scratch=0xc25d5c34, seek=0x104d3044, read=0x104d3036,
        cache_before=0x1034aec4, cache_after=0x1034ae88, ctype=0x103f89a0,
        format_selector=0x1039c160, transform=0x103ae99a, first_decoded=0x1039d752,
        second_decoded=0x1039d7f4, first_byte_filter=0x1039d770, compare=0x103e2346,
        format_call=0x1039d8f4),
}
# Synthetic open file handle, allocated buffer, reference header and locale.
HANDLE, BUFFER, REFERENCE, LOCALE = (RAM + n for n in (0x100, 0x400, 0x800, 0xc00))


def replay(s, raw, master, body_offset, short_read):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    rom_size = (len(master) + 4095) & ~4095
    cpu.mem_map(BASE, rom_size)
    cpu.mem_write(BASE, master)
    cpu.mem_protect(BASE, rom_size, UC_PROT_READ | UC_PROT_EXEC)
    cpu.mem_map(RAM, 0x10000)
    for page in {addr & ~4095 for addr in (s.parser, s.config, s.buffer_slot, s.version_scratch)}:
        cpu.mem_map(page, 4096)

    def word(address):
        return struct.unpack('<I', cpu.mem_read(address, 4))[0]

    def put(address, value):
        cpu.mem_write(address, struct.pack('<I', value))

    # Enter immediately after name matching, with just the verified master entry.
    put(s.parser + 0x54, len(master))
    put(s.parser + 0x68, body_offset)
    put(s.config + 0x10, len(master) + 1)
    put(s.config + 4, REFERENCE)
    cpu.mem_write(REFERENCE + 0x10, b'_')
    put(LOCALE, LOCALE + 4)  # Class zero for NUL. The reference '_' passes the native guard.
    put(s.buffer_slot, BUFFER)
    put(STACK + 0x68, HANDLE)
    cpu.reg_write(UC_ARM_REG_SP, STACK)
    # The formatter copies ten bytes. Tag the two which are outside the file read.
    cpu.mem_write(s.version_scratch, b'\xa5' * 10)
    catalog = s.version_scratch - 0x78
    seeks, reads, transforms, decoded = [], [], [], []
    visited = set()
    # Bound every native store, including stores inside the original ARM copy routine.
    # Modeled file I/O writes the work buffer and the stack out-parameters directly.
    destinations = [(STACK - 0x100, STACK + 0x14), (s.parser + 0x78, s.parser + 0x7c),
                    (BUFFER, BUFFER + 8), (s.version_scratch, s.version_scratch + 8),
                    (catalog + 4, catalog + 0x17)]

    def check_store(uc, access, address, width, value, unused):
        assert any(lo <= address and address + width <= hi for lo, hi in destinations), hex(address)

    def return_from_call(value=None):
        if value is not None:
            cpu.reg_write(UC_ARM_REG_R0, value)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    def observe(uc, pc, width, unused):
        visited.add(pc)
        if pc == s.seek:
            handle, offset, origin, result = (uc.reg_read(reg) for reg in ARG_REGS)
            assert handle == HANDLE and origin == 0
            seeks.append(offset)
            put(result, offset)
            return_from_call(1)
        elif pc == s.read:
            handle, descriptor, length, count = (uc.reg_read(reg) for reg in ARG_REGS)
            assert handle == HANDLE and length == 8 and word(descriptor + 8) == length
            assert word(descriptor + 4) == BUFFER and uc.mem_read(descriptor, 1) == b'\x01'
            assert len(seeks) == len(reads) + 1
            start = seeks[-1]
            size = 7 if len(seeks) == short_read else length
            chunk = raw[start:start + size]
            assert len(chunk) == size
            uc.mem_write(BUFFER, chunk)
            put(count, size)
            reads.append(size)
            return_from_call(0x043a0080)  # Native file-read success status.
        elif pc in (s.cache_before, s.cache_after):
            assert [uc.reg_read(reg) for reg in ARG_REGS[:2]] == [BUFFER, 8]
            return_from_call()
        elif pc == s.ctype:
            return_from_call(LOCALE)
        elif pc == s.format_selector:
            return_from_call(1)  # Use the long version field.
        elif pc == s.transform:
            dst, coord, length = (uc.reg_read(reg) for reg in ARG_REGS[:3])
            assert uc.mem_read(dst, 8) == raw[seeks[-1]:seeks[-1] + 8]
            transforms.append((dst, coord, length))
        elif pc == s.first_decoded:
            assert uc.mem_read(BUFFER, 4) == master[0x10:0x14]
            assert uc.mem_read(BUFFER + 4, 4) == raw[seeks[0] + 4:seeks[0] + 8]
            decoded.append('id')
        elif pc == s.second_decoded:
            assert uc.mem_read(s.version_scratch, 8) == master[0x24:0x2c]
            decoded.append('version')
        elif pc == s.format_call:
            assert [uc.reg_read(r) for r in ARG_REGS[:3]] == [3, catalog + 0xd, s.version_scratch]

    cpu.hook_add(UC_HOOK_CODE, observe)
    cpu.hook_add(UC_HOOK_MEM_WRITE, check_store)
    cpu.emu_start(s.after_directory | 1, s.end, count=20000)
    assert cpu.reg_read(UC_ARM_REG_PC) == s.end, 'parser did not reach its return'
    status = cpu.reg_read(UC_ARM_REG_R0)
    assert s.first_fragment in visited
    expected_seeks = [body_offset + 0x30, body_offset + 0x44]
    expected_transforms = [(BUFFER, body_offset + 0x10, 4), (s.version_scratch, body_offset + 0x24, 8)]
    complete = 2 if short_read == 0 else short_read - 1
    assert seeks == expected_seeks[:len(reads)]
    assert reads == ([8, 8] if not short_read else [8] * complete + [7])
    assert transforms == expected_transforms[:complete] and decoded == ['id', 'version'][:complete]
    assert (s.first_byte_filter in visited) == (complete >= 1) and s.compare not in visited
    assert (s.format_call in visited) == (short_read == 0)
    if short_read:
        assert status == 0xd and word(catalog + 8) == 0
        assert cpu.mem_read(s.version_scratch, 10) == b'\xa5' * 10
    else:
        assert status == 1 and word(catalog + 8) == 1 and word(catalog + 4) == 2
        assert cpu.mem_read(catalog + 0xc, 11) == b'\x03' + master[0x24:0x2c] + b'\xa5\x00'
        print(f'Type 3, version={master[0x24:0x2c].decode("ascii")}, '
              f'scratch={s.version_scratch:#x}, catalog={catalog:#x}')
        for seek in seeks:
            linked = BASE + seek - (body_offset + 32)
            for address, width in ((SAMPLE, 2), (FOOTER, 4)):
                assert linked + 8 <= address or address + width <= linked
            print(f'Linked source [{linked:#x}, {linked + 8:#x}) is disjoint from both target spans')
    print(f'PASS reads={reads} file offsets={[hex(p) for p in seeks]} consumed={decoded} '
          f'status={status:#x} catalog entries={word(catalog + 8)}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('version', choices=SITES)
    parser.add_argument('--package', required=True, type=Path)
    parser.add_argument('--work-dir', type=Path, default=ROOT / 'work')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run without -O to enable evidence assertions')
    digest, manifest = release(args.version)
    try:
        raw, body, directory = decode_package(args.package, digest, args.work_dir)
    except (OSError, ValueError) as exc:
        parser.exit(1, f'{args.version} input verification failed: {exc}\n')
    name = next(n for n in manifest if n.startswith('eg1850_mas'))
    offset, size = next((p, n) for member, p, n in directory if member == name)
    master = body[offset:offset + size]
    assert size == manifest[name]['size'] and sha256(master).hexdigest() == manifest[name]['sha256']
    print(f'{args.version} {name} body offset={offset:#x}, raw file offset={offset + 32:#x}')
    for short_read in (0, 1, 2):
        replay(SITES[args.version], raw, master, offset, short_read)
    print('BLOCKED 0x13F4A0F0..0x13F4A0F1: installation destination unknown for both fragments')
    print('BLOCKED 0x13FFFFFC..0x13FFFFFF: installation destination unknown for both fragments')


if __name__ == '__main__':
    main()
