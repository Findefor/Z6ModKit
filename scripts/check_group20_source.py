"""Audit the mapped source of resource 0x50 in the two pinned Z6 II update releases."""

import argparse
from binascii import crc_hqx
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import re
import struct

from unicorn.arm_const import UC_ARM_REG_R0

from analyze_frame_producer import BASE, BUILDS, STACK, STOP
from trace_card_format import ensure_page
from trace_card_wait import enter
from trace_mipu_wait import WaitTrace


ROOT = Path(__file__).resolve().parents[1]
GROUP_BASE = 0x13e80000
SAMPLE = GROUP_BASE + 0xca0f0
FOOTER = GROUP_BASE + 0x180000 - 4
MARKER = b'ENDM'
# Master RAM group row and Thumb literal load of the expected comparison word.
GROUP_AND_MARKER = {'C1.70': (0xc185eb7c, 0x102a99cc), 'C1.62': (0xc185e708, 0x102a9618)}


def release(version):
    manifests = ROOT / 'work/analysis'
    catalog = json.loads((manifests / 'modules.json').read_text())['images']
    newer = next(item for item in catalog if item['name'] == 'Z6_2_0170.bin')
    versions = json.loads((manifests / 'version_comparison.json').read_text())['versions']
    filename = {'C1.62': 'Z6_2_0162.bin', 'C1.70': 'Z6_2_0170.bin'}[version]
    entry = next(item for item in versions if item['file'] == filename)
    # The five-member directory was verified for each release. The three
    # peripheral modules have the same names, sizes and digests on both.
    catalog_members = {item['name']: item for item in newer['modules']}
    members = {name: item for name, item in catalog_members.items() if not name.startswith('eg1850_')}
    for item in entry['modules']:
        name = item['name']
        if version == 'C1.70':
            assert all(item[key] == catalog_members[name][key] for key in ('sha256', 'size'))
        members[name] = item
    if version == 'C1.70':
        assert members.keys() == catalog_members.keys() and entry['sha256'] == newer['sha256']
    return entry['sha256'], members


def decode_package(path, expected_hash, work):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected_hash:
        raise ValueError('package SHA-256 differs from the selected release')
    decoder = work / 'vendor/key/decrypt_firmware.py'
    vendors = json.loads((ROOT / 'work/vendor/sources.json').read_text())
    pin = next(v for v in vendors if v['path'] == 'work/vendor/key/decrypt_firmware.py')
    if sha256(decoder.read_bytes()).hexdigest() != pin['sha256']:
        raise ValueError('local package decoder differs from the published pin')
    spec = importlib.util.spec_from_file_location('z6_package_reader', decoder)
    fw = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fw)
    body = fw.decrypt(raw, *fw.load_key(str(work / 'analysis/key.json')))[32:]
    directory = fw.validate_firmware(body)
    print(f'Package SHA-256 and CRC passed; {len(directory)} members. '
          'Directory offsets are relative to the body at raw file offset 0x20.')
    return raw, body, directory


def read_package(path, expected_hash, work):
    _, body, directory = decode_package(path, expected_hash, work)
    return {name: body[start:start + size] for name, start, size in directory}


def read_members(folder, members):
    result = {}
    for name in members:
        paths = [p for p in (folder / name, folder / (name + '.bin')) if p.is_file()]
        if len(paths) != 1:
            raise ValueError(f'expected one extracted member named {name} or {name}.bin')
        result[name] = paths[0].read_bytes()
    return result


def mapped(data, base, address, width):
    """Return all requested bytes from this one linear address space, or None."""
    offset = address - base
    if width <= 0 or offset < 0 or offset + width > len(data):
        return None
    return data[offset:offset + width]


def inspect_module(name, data, version):
    hits = [m.start() for m in re.finditer(MARKER, data)]
    offsets = ', '.join(hex(hit) for hit in hits) or 'none'
    print(f'{name}: {len(data)} bytes; SHA-256 {sha256(data).hexdigest()}; ENDM file offsets: {offsets}')
    if name.startswith('eg1850_'):
        source, ram, length, copier = struct.unpack_from('<4I', data, 0x14000)
        assert copier == BASE + 0x6c and BASE <= source < source + length <= BASE + len(data)
        print(f'  own EG linked range [{BASE:#010x}, {BASE + len(data):#010x}) counting the CRC')
        if name.startswith('eg1850_sla'):
            assert (source, ram, length) == (0x1085c054, 0xc1000000, 0x17dc8)
            return
        group, marker_load = GROUP_AND_MARKER[version]
        insn, = struct.unpack_from('<H', data, marker_load - BASE)
        assert insn >> 8 == 0x48  # ldr r0, [pc, #imm8 * 4]
        literal = ((marker_load + 4) & ~3) + 4 * (insn & 0xff)
        marker_ram, = struct.unpack_from('<I', data, literal - BASE)

        # Translate RAM fields back through the startup copy to actual ROM/file bytes.
        def initializer(address, width):
            assert ram <= address and address + width <= ram + length
            value = mapped(data, BASE, source + address - ram, width)
            assert value is not None
            return value

        assert struct.unpack('<4I', initializer(group, 16)) == (GROUP_BASE, 0, 0x180000, 0x168000)
        assert initializer(marker_ram, 4) == MARKER
        marker_rom = source + marker_ram - ram
        print(f'  expected ENDM: file +{marker_rom - BASE:#x} -> {marker_rom:#010x} -> RAM {marker_ram:#010x}')
        assert mapped(data, BASE, FOOTER, 4) is None and mapped(data, BASE, SAMPLE, 2) is None
        print(f'  external footer needs master file +{FOOTER - BASE:#x}; sample needs +{SAMPLE - BASE:#x}')
    elif name.startswith('ex1850'):
        assert struct.unpack_from('<2I', data) == (0x20000c08, 0x080002b5)
        print('  EX processor image; reset vector 0x080002b5 in its own space')
    else:
        print('  peripheral member; no verified mapping to the master group')


def trace_aliases(master, version):
    """Run the EG range-table initializer and both address converters in isolation."""
    digest, sites = BUILDS[version]
    if sha256(master).hexdigest() != digest:
        raise ValueError(f'{version}: unsupported master image')
    init, to_first, to_second = {
        'C1.62': (0x103c7158, 0x103c7376, 0x103c7392),
        'C1.70': (0x103c7f88, 0x103c81a6, 0x103c81c2),
    }[version]
    trace = WaitTrace(master, sites)
    table = sites.alias_table
    ensure_page(trace, table)
    enter(trace, init, STOP, STACK, ())
    first, following = trace.unpack(table, '3I'), trace.unpack(table + 12, '3I')
    assert first == (0, 0xffffffff, 0)
    assert following == (0x14000000, 0, 0xc6100000)

    results = {}
    for address in (GROUP_BASE, SAMPLE, SAMPLE + 1, *range(FOOTER, FOOTER + 4), following[0]):
        pair = []
        for converter in (to_first, to_second):
            enter(trace, converter, STOP, STACK, (address,))
            pair.append(trace.cpu.reg_read(UC_ARM_REG_R0))
        # The next range is a positive control for a non-identity conversion.
        expected = [address, following[2]] if address == following[0] else [address, address]
        assert pair == expected, (hex(address), pair)
        results[address] = pair
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('version', choices=GROUP_AND_MARKER)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument('--package', type=Path, help='Original stock update container')
    inputs.add_argument('--modules', type=Path, help='Directory of extracted stock update members')
    parser.add_argument('--work-dir', type=Path, default=ROOT / 'work',
                        help='Existing offline decoder and key workspace (package input only)')
    args = parser.parse_args()
    if not __debug__:
        parser.exit(1, 'Run without -O to enable evidence assertions.\n')
    digest, expected = release(args.version)
    try:
        if args.package:
            images = read_package(args.package, digest, args.work_dir)
        else:
            print('Checking the five pinned extracted members; original package CRC not rerun.')
            images = read_members(args.modules, expected)
        if images.keys() != expected.keys():
            raise ValueError('module directory differs from the five pinned members')
        for name, data in images.items():
            entry = expected[name]
            if len(data) != entry['size'] or sha256(data).hexdigest() != entry['sha256'] or crc_hqx(data, 0):
                raise ValueError(f'{name}: size, SHA-256 or CRC mismatch')
    except (OSError, ValueError) as exc:
        parser.exit(1, f'{args.version} input verification failed: {exc}\n')
    for name in sorted(images):
        inspect_module(name, images[name], args.version)
    master = next(data for name, data in images.items() if name.startswith('eg1850_mas'))
    aliases = trace_aliases(master, args.version)
    for address, pair in aliases.items():
        print(f'  native conversions of {address:#010x}: {pair[0]:#010x}, {pair[1]:#010x}')
    print(f'{args.version} PASS: five member hashes/CRCs, linked mappings, expected literal and alias controls')
    print(f'{args.version} BLOCKED: no verified source view covering footer {FOOTER:#010x} '
          f'or sample {SAMPLE:#010x}..{SAMPLE + 1:#010x} in these update members')


if __name__ == '__main__':
    main()
