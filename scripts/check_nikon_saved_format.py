"""Verify saved movie size/rate propagation through the stock settings scheduler.

Supply settings edits to the stock batch service rather than writing 0x16xx
runtime cells. No flash journal is generated/restored and no camera is used.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from

from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_LR

from analyze_frame_producer import BASE, BUILDS
from avc_producer_config import map_avc_preset
from check_nikon_joint import Input, Replay
from check_w8_selector import LAYOUT
from trace_mipu_registration import initialise
from trace_mipu_wait import REGISTRATION, WaitTrace

SAVED_KEYS = (0x0c01, 0x0c02, 0x0c03)
LIVE_KEYS = (0x161e, 0x1620, 0x1624)
# Record traversal adapted from pinned qemu-expeed settings_region.records
# 663416a2eebf9ea67c6e4fd3bfe5e05606525975; the stock scatter header supplies
# the actual run-time to file-offset mapping. Each case tests a different guest.
JOURNAL = {'C1.70': (0xc1873968, 0xc25614e4), 'C1.62': (0xc18734e8, 0xc255e838)}
PUBLISH = {'C1.70': (0x1032c43c, 0x1032c5de, 0x1032cf88),
           'C1.62': (0x1032bac8, 0x1032bc6a, 0x1032c614)}
CASES = {
    'unchanged': ((), (0, 0, 4), ()),
    'size_only': (((0x0c01, 1),), (1, 0, 4), (0x161e,)),
    'rate_only': (((0x0c02, 4),), (0, 4, 0), (0x1620, 0x1624)),
    'fhd30': (((0x0c01, 1), (0x0c02, 4)), (1, 4, 0), (0x161e, 0x1624, 0x1620)),
    'uhd30': (((0x0c01, 2), (0x0c02, 4)), (2, 4, 0), (0x161e, 0x1624, 0x1620)),
    'uhd30_c03_control': (((0x0c01, 2), (0x0c02, 4), (0x0c03, 2)), (2, 4, 4), (0x161e, 0x1620)),
    'fhd25': (((0x0c01, 1), (0x0c02, 5)), (1, 5, 0), (0x161e, 0x1624, 0x1620)),
}
ENCODER = {'fhd30': ((1, 2, 0), (1920, 1080), (30000, 1001)),
           'uhd30': ((0, 2, 0), (3840, 2160), (30000, 1001)),
           'uhd30_c03_control': ((0, 2, 0), (3840, 2160), (30000, 1001)),
           'fhd25': ((1, 3, 0), (1920, 1080), (25000, 1000))}


def journal_layout(image, build):
    table, start = JOURNAL[build]
    source, dest, length, copy = unpack_from('<4I', image, 0x10034000 - BASE)
    assert copy == 0x1002006c and dest <= table and table + 0x5e * 12 <= dest + length
    file_offset = source - BASE + table - dest
    rows = [unpack_from('<3I', image, file_offset + 12 * n) for n in range(0x5e)]
    end = start
    for address, size, _ in rows:
        assert address == end and size > 0
        end += size
    assert end - start == 0x18d94
    return rows, (start, end), file_offset


def record_location(address, width, records):
    for index, (start, size, _) in enumerate(records):
        if start <= address and address + width <= start + size:
            return index, address - start
    return None


class SavedReplay(Replay):
    def __init__(self, build, image, inputs):
        super().__init__(build, image, Input())
        self.saved_inputs = inputs
        self.publications = []
        publish = LAYOUT[build][4]
        self.hooks.append(self.cpu.hook_add(UC_HOOK_CODE, self.observe_publications, begin=publish, end=publish))

    def live_values(self):
        return tuple(self.word(self.cell(key)) for key in LIVE_KEYS)

    def observe_publications(self, cpu, _pc, _width, _unused):
        count, keys, values = (self.reg(i) for i in range(3))
        assert count <= 512
        caller = (cpu.reg_read(UC_ARM_REG_LR) & ~1) - 4
        for i in range(count):
            key = self.word(keys + 4 * i)
            if key in LIVE_KEYS:
                self.publications.append((key, self.word(values + 4 * i), caller))

    def apply_format_request(self):
        # Reset only the host trace; retain all native state from preparation.
        self.publications.clear()
        self.before = self.live_values()
        if self.saved_inputs:
            assert all(key in SAVED_KEYS for key, _ in self.saved_inputs)
            super().apply_format_request(self.saved_inputs)


def verify_case(build, name, live, snapshot, publications):
    _, expected, sequence = CASES[name]
    assert live == expected
    assert snapshot == (live[2], *live[:2])
    values_and_sites = dict(zip(LIVE_KEYS, zip(expected, PUBLISH[build])))
    assert publications == [(key, *values_and_sites[key]) for key in sequence]


def inspect(image, build):
    assert sha256(image).hexdigest() == BUILDS[build][0]
    records, bounds, offset = journal_layout(image, build)
    avc_trace = WaitTrace(image, BUILDS[build][1])
    initialise(avc_trace, REGISTRATION[build])
    cells, outcomes = {}, {}
    for name, (inputs, _, _) in CASES.items():
        replay = SavedReplay(build, image, inputs)
        try:
            if not cells:
                for key in (*SAVED_KEYS, *LIVE_KEYS):
                    address = replay.cell(key)
                    record = record_location(address, 4, records)
                    assert (record is not None) == (key in SAVED_KEYS)
                    cells[hex(key)] = dict(address=address, record=record)
                assert [cells[hex(key)]['record'] for key in SAVED_KEYS] == [(0x1e, n) for n in (4, 8, 12)]
            row = replay.replay()
            live = replay.live_values()
            snapshot = tuple(row['snapshot']['format'])
            assert replay.before == (0, 0, 4)
            verify_case(build, name, live, snapshot, replay.publications)
            outcome = dict(inputs=inputs, live_before=replay.before, live_after=live, snapshot=snapshot,
                           native_publications=replay.publications)
            if name in ENCODER:
                avc = map_avc_preset(avc_trace, build, *live[:2])
                assert tuple(avc[key] for key in ('preset', 'size', 'rate')) == ENCODER[name]
                outcome['independent_avc_mapper'] = avc
            outcomes[name] = outcome
        finally:
            replay.detach()
    return dict(status='PASS', sha256=BUILDS[build][0], load_base=BASE, cells=cells,
                journal=dict(table=JOURNAL[build][0], file_offset=offset, bounds=bounds), cases=outcomes,
                limits='Batch edits to persistent cells in RAM only; no journal restore, menu traversal, '
                       'active HDMI timing, recording or physical camera.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--master-170', type=Path)
    parser.add_argument('--master-162', type=Path)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    if not (args.master_170 or args.master_162):
        parser.error('supply at least one pinned stock EG master')
    if not __debug__:
        parser.error('do not run with -O')
    images = {}
    for build, path in (('C1.70', args.master_170), ('C1.62', args.master_162)):
        if path is not None:
            try:
                image = path.read_bytes()
            except OSError as error:
                parser.error(str(error))
            if sha256(image).hexdigest() != BUILDS[build][0]:
                parser.error(f'{build}: unsupported master image')
            images[build] = image
    results = {build: inspect(image, build) for build, image in images.items()}
    if args.json:
        print(json.dumps(results, sort_keys=True))
    else:
        for build in results:
            print(f'{build}: PASS saved FHD30/UHD30 size and rate; original runtime publications and ROM mapping')


if __name__ == '__main__':
    main()
