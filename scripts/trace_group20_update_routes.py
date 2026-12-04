"""Compare verified package consumers and stock group 0x20 resource arguments, offline."""
import argparse
from binascii import crc_hqx
from hashlib import sha256
from pathlib import Path
from typing import NamedTuple

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from unicorn.arm_const import UC_ARM_REG_R0 as R0, UC_ARM_REG_R1 as R1, UC_ARM_REG_R2 as R2

from analyze_frame_producer import BASE, BUILDS, STACK, STOP
from check_group20_source import FOOTER, GROUP_BASE, MARKER, ROOT, SAMPLE, decode_package, release
from fw_inspect import Firmware
from trace_card_avc import CAPTURE, source_probe
from trace_card_wait import enter
from trace_eg_ram_pair import PACKAGE_BASES, dispatch_pair, prepare_catalog
from trace_mipu_registration import SITES as REGISTRATION, initialise, registers
from trace_mipu_wait import WaitTrace
from trace_resource50_fill import SITES as FILL, prepare


class Sites(NamedTuple):
    consumers: tuple   # VR, TPJ, EX, slave, master
    resource: int      # Read the current resource backing and length
    guard: int         # Shared resource worker's length check
    lock: int          # Cut around the critical-section entry only
    prepare_call: int  # First sector operation
    data_call: int
    marker_call: int


SITES = {
    'C1.70': Sites((0x1039f0e4, 0x1039efea, 0x1039f014, 0x103af61e, 0x1039ef16),
                   0x103c258c, 0x103c1e1e, 0x103c1e82, 0x102a912c, 0x102a913a, 0x102a91dc),
    'C1.62': Sites((0x1039e3d0, 0x1039e2d6, 0x1039e300, 0x103ae8f2, 0x1039e202),
                   0x103c17f0, 0x103c1082, 0x103c10e6, 0x102a8d78, 0x102a8d86, 0x102a8e28),
}
SLOTS = (('vr', 4), ('_tpj', 9), ('ex', 2), ('eg1850_sla', 17), ('eg1850_mas', 3))


class Master(Firmware):
    """Use the existing direct-branch scanner with this release's verified bytes."""
    def __init__(self, data, version):
        assert sha256(data).hexdigest() == BUILDS[version][0]
        self.data = data
        self.cs = Cs(CS_ARCH_ARM, CS_MODE_THUMB)


def package_consumers(version, header, body, directory, master):
    base = PACKAGE_BASES[0]
    cpu, region, capacity = prepare_catalog(version, base, header, body, directory, master)
    assert region + capacity <= GROUP_BASE
    consumers = SITES[version].consumers
    assert len(consumers) == len(SLOTS) == len(directory)
    for slot, ((prefix, kind), consumer) in enumerate(zip(SLOTS, consumers)):
        name, offset, length = next(entry for entry in directory if entry[0].startswith(prefix))
        source, count = dispatch_pair(cpu, version, slot, consumer)
        expected = base + len(header) + offset
        if kind == 17:
            expected = (expected + 7) & ~7  # The catalog aligns the slave in RAM.
        assert (source, count) == (expected, length if kind == 17 else length - 2)
        assert cpu.mem_read(source, count) == body[offset:offset + count]
        print(f'  {name}: decoded file +{len(header) + offset:#x}, RAM {source:#010x}, '
              f'{count:#x} bytes -> type {kind} consumer {consumer:#010x}')


def inventory(trace, version, master):
    lookup = FILL[version].group_lookup
    image = Master(master, version)
    sites = image.branch_refs(lookup)
    assert len(sites) == 15, sites
    for pc in sites:
        # All direct sites obtain the ID from the selected resource row.
        candidates = [i for width in (2, 4) for i in image.instructions(pc - width, width)
                      if i.size == width and i.mnemonic in ('ldr', 'ldr.w')
                      and i.op_str.startswith('r0, [') and i.op_str.endswith(', #0x14]')]
        assert candidates, hex(pc)
    groups = {}
    for group in range(0x21):
        enter(trace, lookup, STOP, STACK, (group,))
        fields = trace.unpack(trace.cpu.reg_read(R0), '11I')
        first, alternate, extent = fields[:3]
        if any(start and extent and start < FOOTER + 4 and GROUP_BASE < start + extent
               for start in (first, alternate)):
            groups[group] = fields
    assert set(groups) == {0x1f, 0x20}
    resources = {}
    for resource in range(0x51):
        enter(trace, CAPTURE[version].lookup, STOP, STACK, (resource,))
        row = trace.unpack(trace.cpu.reg_read(R0), '7I')
        if row[5] in groups:
            assert row[0] == resource
            resources[resource] = row
    assert {key: row[5] for key, row in resources.items()} == {0x4f: 0x1f, 0x50: 0x20}
    for group, declared in ((0x1f, 0x180000), (0x20, 0x168000)):
        assert groups[group][:4] == (GROUP_BASE, 0, 0x180000, declared)
    print(f'  group getter {lookup:#010x}: {len(sites)} direct BL/B.W; '
          '33 groups, 81 resources; overlaps 0x4f/0x1f and 0x50/0x20')
    return resources


def resource_calls(version, master, member_offset, body):
    s = SITES[version]
    trace = WaitTrace(master, BUILDS[version][1])
    cpu = trace.cpu
    rom, ram, init_size, _ = initialise(trace, REGISTRATION[version])
    resources = inventory(trace, version, master)
    assert (resources[0x4f][3], resources[0x50][3]) == (0x248000, 0x168000)
    with source_probe(trace):
        backing, length, _, extent, _ = prepare(trace, version)
        # Compare resource IDs with their original declared lengths. Stop the
        # sibling at its rejection return, before any follow-on notifications.
        enter(trace, s.resource, s.guard, STACK, (0x4f,))
        trace.advance(s.guard, s.resource + 0x18, thumb=True)
        assert cpu.reg_read(R0) == 0
        enter(trace, s.resource, s.lock, STACK, (0x50,))
        trace.advance(s.lock + 4, s.prepare_call, thumb=True)
        assert registers(cpu, R0, R1) == (GROUP_BASE, extent // 0x20000)
        # Separate success-side instruction windows. Never enter a backend.
        cpu.reg_write(R0, 1)
        trace.advance(s.prepare_call + 4, s.data_call, thumb=True)
        dst, src, count = registers(cpu, R0, R1, R2)
        assert (dst, src, count) == (GROUP_BASE, backing, length)
        assert dst <= SAMPLE < SAMPLE + 2 <= dst + count <= FOOTER
        sample_source = src + SAMPLE - dst
        print(f'  preparation {s.prepare_call:#010x}: {dst:#010x}, {extent // 0x20000} sectors; '
              f'data {s.data_call:#010x}: {src:#010x} -> {dst:#010x}, {count:#x} bytes; '
              f'sample source {sample_source:#010x}..{sample_source + 1:#010x}')
        at_data = cpu.context_save()
        cpu.reg_write(R0, 0)  # A failed first data operation takes the retry path.
        trace.advance(s.data_call + 4, s.prepare_call, thumb=True)
        assert registers(cpu, R0, R1) == (GROUP_BASE, extent // 0x20000)
        print('  failed data return: back at preparation; checking the success alternative')
        cpu.context_restore(at_data)
        cpu.reg_write(R0, 1)  # Only this alternative reaches the marker call.
        trace.advance(s.data_call + 4, s.marker_call, thumb=True)
        dst, src, count = registers(cpu, R0, R1, R2)
        assert (dst, count) == (FOOTER, 4) and ram <= src <= ram + init_size - count
        linked = rom + src - ram
        offset = linked - BASE
        assert bytes(cpu.mem_read(src, count)) == master[offset:offset + count] == MARKER
        file_offset = 32 + member_offset + offset
        assert body[file_offset - 32:file_offset - 32 + count] == MARKER
        print(f'  marker {s.marker_call:#010x}: decoded file +{file_offset:#x}, master +{offset:#x}, '
              f'linked {linked:#010x} -> startup RAM {src:#010x} -> {dst:#010x}, {count} bytes')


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
    assert len(raw) - len(body) == 32 and len(directory) == len(manifest) == 5
    assert {name for name, _, _ in directory} == manifest.keys()
    for name, offset, length in directory:
        member = memoryview(body)[offset:offset + length]
        assert length == manifest[name]['size'] and crc_hqx(member, 0) == 0
        assert sha256(member).hexdigest() == manifest[name]['sha256']
    _, offset, length = next(entry for entry in directory if entry[0].startswith('eg1850_mas'))
    master = body[offset:offset + length]
    package_consumers(args.version, raw[:32], body, directory, master)
    resource_calls(args.version, master, offset, body)
    print(f'{args.version} PASS: package dispatch, resource guards and conditional data/footer arguments')
    print(f'{args.version} BLOCKED: incoming update span -> resource backing/sample; installed footer')


if __name__ == '__main__':
    main()
