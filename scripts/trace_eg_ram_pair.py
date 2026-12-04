"""Measure the EG master source pair and its CPU-visible destination in bounded offline windows."""
import argparse
from hashlib import sha256
from pathlib import Path
import struct
from typing import NamedTuple

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_THUMB, UC_PROT_EXEC, UC_PROT_READ
from unicorn.arm_const import (UC_ARM_REG_LR as LR, UC_ARM_REG_PC as PC, UC_ARM_REG_R0 as R0,
                               UC_ARM_REG_R1 as R1, UC_ARM_REG_R2 as R2, UC_ARM_REG_R3 as R3,
                               UC_ARM_REG_R4 as R4, UC_ARM_REG_R5 as R5, UC_ARM_REG_R6 as R6,
                               UC_ARM_REG_R9 as R9, UC_ARM_REG_R10 as R10, UC_ARM_REG_SP as SP)

from analyze_frame_producer import BASE, RAM, STACK, STOP
from check_group20_source import ROOT, decode_package, release
from trace_eg_member_fragments import SITES as HEADER


class Sites(NamedTuple):
    describe: int
    directory: int
    patterns: int
    mask_ready: int
    body_add: int
    select_body: int
    publish: int
    publish_return: int
    move: int
    format_version: int
    pack_types: int
    types_ready: int
    dispatch: int
    state: int
    type3: int
    getter: int
    delay: int
    pad: int
    configured: int
    saved_source: int
    callback_get: int
    registered: int
    worker_read: int


SITES = {
    'C1.70': Sites(describe=0x103a6c64, directory=0xc25d80e0, patterns=0x1039e032,
                   mask_ready=0x1039e174, body_add=0x1039ea62, select_body=0x1039eaae,
                   publish=0x1039eace, publish_return=0x1039eaca, move=0x10439c24,
                   format_version=0x1039d216, pack_types=0x103f74bc, types_ready=0x103f7552,
                   dispatch=0x103f6e98, state=0xc25dac9c, type3=0x1039ef16, getter=0x1039f608,
                   delay=0x103dec94, pad=0x103f9448, configured=0x1039ef78,
                   saved_source=0xc1887b78, callback_get=0x1039ef84, registered=0x10373682,
                   worker_read=0x10373418),
    'C1.62': Sites(describe=0x103a5f38, directory=0xc25d5420, patterns=0x1039d31e,
                   mask_ready=0x1039d460, body_add=0x1039dd4e, select_body=0x1039dd9a,
                   publish=0x1039ddba, publish_return=0x1039ddb6, move=0x10438d64,
                   format_version=0x1039c502, pack_types=0x103e5924, types_ready=0x103e59ba,
                   dispatch=0x103e5300, state=0xc25d7fdc, type3=0x1039e202, getter=0x1039e8f4,
                   delay=0x103dddbc, pad=0x103f84e8, configured=0x1039e264,
                   saved_source=0xc18876f8, callback_get=0x1039e270, registered=0x10372e86,
                   worker_read=0x10372c1c),
}
PACKAGE_BASES = (0x82000000, 0x86000000)
CALLBACK_SLOT = 0xc1809458
BLOCK = 0x20000


def page_size(size):
    return (size + 0xfff) & ~0xfff


def put(cpu, address, value):
    cpu.mem_write(address, struct.pack('<I', value))


def word(cpu, address):
    return struct.unpack('<I', cpu.mem_read(address, 4))[0]


def run(cpu, start, end):
    cpu.ctl_flush_tb()
    cpu.emu_start(start | 1, end, count=50000)
    assert cpu.reg_read(PC) == end, f'window {start:#x} stopped at {cpu.reg_read(PC):#x}'


def prepare_catalog(version, base, raw_header, body, directory, master):
    s, h = SITES[version], HEADER[version]
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    cpu.mem_map(BASE, page_size(len(master)))
    cpu.mem_write(BASE, master)
    cpu.mem_protect(BASE, page_size(len(master)), UC_PROT_READ | UC_PROT_EXEC)
    for row in (0x14000, 0x14010):
        source, dest, length, copier = struct.unpack_from('<4I', master, row)
        assert copier == 0x1002006c and BASE <= source <= source + length <= BASE + len(master)
        cpu.mem_map(dest, page_size(length))
        cpu.mem_write(dest, master[source - BASE:source - BASE + length])
        if row == 0x14010:
            assert dest == 0xc2b90000 and length == 0x105c
            cpu.mem_protect(dest, page_size(length), UC_PROT_READ | UC_PROT_EXEC)
    cpu.mem_map(RAM, 0x10000)
    cpu.mem_map(s.directory & ~0xffff, 0x10000)
    cpu.mem_map(base, page_size(len(raw_header) + len(body)))
    cpu.mem_write(base, raw_header)
    cpu.mem_write(base + len(raw_header), body)

    cpu.reg_write(SP, STACK)
    cpu.reg_write(LR, STOP | 1)
    cpu.reg_write(R0, 2)
    cpu.reg_write(R1, h.config)
    run(cpu, s.describe, STOP)
    assert cpu.reg_read(R0) == 1
    region, capacity = word(cpu, h.config + 4), word(cpu, h.config + 0x10)
    assert (region, capacity) == (BASE, 0x2940000)

    # Start with the five validated records in the parser's normalized representation.
    for i, (name, offset, size) in enumerate(directory):
        entry = s.directory + 0x3c + 32 * i
        cpu.mem_write(entry, name.upper().encode('ascii').ljust(16, b'\0'))
        put(cpu, entry + 16, offset)
        put(cpu, entry + 20, size)
    # The stock patterns are uppercase ASCII. They need no locale conversion.
    locale = RAM + 0x800
    put(cpu, locale, locale + 4)

    def locale_lookup(uc, pc, width, unused):
        uc.reg_write(R0, locale)
        uc.reg_write(PC, uc.reg_read(LR))

    cpu.hook_add(UC_HOOK_CODE, locale_lookup, begin=h.ctype, end=h.ctype)
    run(cpu, s.patterns, s.mask_ready)
    assert word(cpu, h.parser + 0x78) == 0x1f
    master_offset, master_size = next((p, n) for name, p, n in directory if '_mas_' in name)
    slave_offset, slave_size = next((p, n) for name, p, n in directory if '_sla_' in name)
    assert (word(cpu, h.parser + 0x68), word(cpu, h.parser + 0x54)) == (master_offset, master_size)
    assert (word(cpu, h.parser + 0x74), word(cpu, h.parser + 0x60)) == (slave_offset, slave_size)
    source = base + len(raw_header) + master_offset
    size = master_size - 2
    slave_source = base + len(raw_header) + slave_offset
    ptr_table, len_table = h.parser + 0x3e0, h.parser + 0x3f4
    slot = 4  # VR, TPJ, EX and slave slots precede the master in this full selection.

    def ram_move(uc, pc, width, unused):
        dst, src, count = (uc.reg_read(r) for r in (R0, R1, R2))
        assert (src, dst, count) == (slave_source, (slave_source + 7) & ~7, slave_size)
        uc.mem_write(dst, bytes(uc.mem_read(src, count)))
        uc.reg_write(PC, uc.reg_read(LR))

    cpu.hook_add(UC_HOOK_CODE, ram_move, begin=s.move, end=s.move)
    # Exercise the no-master control first. The same decoded package is restored for the pair.
    for mask in (0x1d, 0x1f):
        cpu.mem_write(base + len(raw_header), body)
        cpu.mem_write(ptr_table, bytes(40))
        put(cpu, h.parser + 0x78, mask)
        cpu.reg_write(R5, base)
        cpu.reg_write(R2, len(body))
        run(cpu, s.body_add, s.body_add + 10)  # Stop before the full-file transform, already decoded offline.
        assert cpu.reg_read(R6) == base + len(raw_header)
        run(cpu, s.select_body, s.select_body + 2)
        assert cpu.reg_read(R5) == cpu.reg_read(R6)
        run(cpu, s.publish, s.publish_return)
        assert cpu.reg_read(R0) == 0
        pair = word(cpu, ptr_table + slot * 4), word(cpu, len_table + slot * 4)
        assert pair == ((source, size) if mask == 0x1f else (0, 0))
        assert word(cpu, ptr_table + 12) == ((slave_source + 7) & ~7)
        assert word(cpu, len_table + 12) == slave_size
    assert cpu.mem_read(source, size) == master[:-2]

    # Rebuild the type catalog from the matched mask, then let its stock
    # consumer pack the five type bytes into the dispatcher's state.
    def skip_version_text(uc, pc, width, unused):
        # The preceding native store emitted this entry's type. Only the
        # human-readable version field would be filled by the formatter.
        assert uc.mem_read(uc.reg_read(R1) - 1, 1)[0] == uc.reg_read(R0)
        uc.reg_write(PC, uc.reg_read(LR))

    hook = cpu.hook_add(UC_HOOK_CODE, skip_version_text, begin=s.format_version, end=s.format_version)
    cpu.reg_write(R9, h.parser)
    cpu.reg_write(R10, 0)
    cpu.reg_write(SP, STACK)
    run(cpu, h.second_decoded, h.end)
    cpu.hook_del(hook)
    assert cpu.reg_read(R0) == 1
    cpu.reg_write(R4, 0)
    run(cpu, s.pack_types, s.types_ready)
    assert (word(cpu, s.state), word(cpu, s.state + 4)) == (5, 0)
    assert bytes(cpu.mem_read(s.state + 8, 5)) == bytes((4, 9, 2, 17, 3))
    return cpu, region, capacity


def dispatch_pair(cpu, version, slot, consumer):
    """Observe the stock getter and type dispatch for one indexed member of the native catalog."""
    s = SITES[version]
    put(cpu, s.state + 4, slot)
    cpu.reg_write(R4, s.state)
    cpu.reg_write(R5, s.state + 8)
    cpu.reg_write(SP, STACK)
    run(cpu, s.dispatch, s.getter)
    assert cpu.reg_read(R0) == slot
    run(cpu, s.getter, s.delay)
    pair = word(cpu, STACK), word(cpu, STACK + 4)
    table = HEADER[version].parser + slot * 4
    assert pair == (word(cpu, table + 0x3e0), word(cpu, table + 0x3f4))
    run(cpu, cpu.reg_read(LR) & ~1, consumer)  # Elide the scheduler delay.
    assert (cpu.reg_read(R0), cpu.reg_read(R1)) == pair
    return pair


def replay(version, base, raw_header, body, directory, master):
    s, h = SITES[version], HEADER[version]
    cpu, region, capacity = prepare_catalog(version, base, raw_header, body, directory, master)
    slot = 4
    pair = source, size = dispatch_pair(cpu, version, slot, s.type3)
    run(cpu, s.type3, s.pad)
    dst, length, value = (cpu.reg_read(r) for r in (R0, R1, R2))
    assert (dst, length, value) == (source + size, capacity - size, 0xff)
    assert dst + length <= base + len(raw_header) + len(body)
    cpu.mem_write(dst, b'\xff' * length)  # Model the stock RAM tail-fill call.
    run(cpu, cpu.reg_read(LR) & ~1, 0xc2b90d80)
    assert (cpu.reg_read(R0), cpu.reg_read(R1)) == pair
    assert word(cpu, cpu.reg_read(R2) + 8) == h.config - 0x28
    run(cpu, 0xc2b90d80, s.configured)
    assert word(cpu, s.saved_source) == source
    table = bytes(cpu.mem_read(h.config - 0x28, 40))
    assert all(struct.unpack('<9I', table[:36])) and table[36:] == bytes(4)
    assert cpu.mem_read(h.config - 0x50, 40) == table
    # Continue at the callback getter, past platform notification and delay.
    run(cpu, s.callback_get, s.registered)
    assert word(cpu, CALLBACK_SLOT) == 0xc2b90d37

    # Later worker window. Stop before device initialization and first prepare operation.
    cpu.reg_write(R4, CALLBACK_SLOT - 0x1c)
    cpu.reg_write(SP, STACK)
    run(cpu, s.worker_read, 0xc2b90d36)
    run(cpu, 0xc2b90d36, 0xc2b90d44)
    run(cpu, 0xc2b90d48, 0xc2b90d50)
    before_prepare = cpu.context_save()
    run(cpu, 0xc2b90d50, 0xc2b90e06)
    assert cpu.reg_read(R0) == (region - 0x10000000) // BLOCK == 1
    # Separate conditional window after successful preparation. Observe arguments only.
    cpu.context_restore(before_prepare)
    run(cpu, 0xc2b90d56, 0xc2b90ca6)
    target, payload, count = (cpu.reg_read(r) for r in (R0, R1, R2))
    assert (target, payload, count) == (region + BLOCK, source + BLOCK, BLOCK)
    assert cpu.mem_read(payload, BLOCK) == master[BLOCK:2 * BLOCK]
    assert target + count <= region + capacity <= 0x13e80000
    print(f'{version} package={base:#010x} slot={slot} source={source:#010x} length={size:#x} '
          f'group2=[{region:#010x},{region + capacity:#010x})')
    print(f'  prepared arguments: source={payload:#010x}, destination={target:#010x}, bytes={count:#x}')
    return source, size, target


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
    assert len(raw) - len(body) == 32 and len(directory) == 5
    name, offset, length = next(entry for entry in directory if '_mas_' in entry[0])
    master = body[offset:offset + length]
    assert length == manifest[name]['size'] and sha256(master).hexdigest() == manifest[name]['sha256']
    a, b = [replay(args.version, base, raw[:32], body, directory, master) for base in PACKAGE_BASES]
    assert b[0] - a[0] == PACKAGE_BASES[1] - PACKAGE_BASES[0] and a[1:] == b[1:]
    print('PASS: source moved by 0x04000000 with length and destination unchanged; master-mask control passed')
    print('BLOCKED: physical placement, operation completion and external group 0x20 bytes')


if __name__ == '__main__':
    main()
