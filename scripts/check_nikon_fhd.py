"""Verify bounded FHD and 4K HDMI descriptors, not live output or card admission."""
import argparse
import json
from pathlib import Path
import sys

from analyze_frame_producer import BASE, BUILDS, OBJ, Trace, load_master
from compare_hdmi_card import SITES, construct_hdmi_descriptor

ALLOCATIONS = (0x58000001, 0x5C0001FF)
VECTORS = (
    ('fhd', (1920, 1080), (0, 1, 0), 1088, 3389696),
    ('uhd_control', (3840, 2160), (2, 2, 4), 2176, 13045248),
    ('fhd_with_uhd_mode_control', (1920, 1080), (2, 2, 4), 1088, 13045248),
)


def inspect(data, build):
    trace = Trace(data, BUILDS[build][1])
    sites = SITES[build]
    rows = []
    for fixture, size, mode_bytes, storage_rows, gap in VECTORS:
        width, height = size
        # Internal codes 0/1 are the configured HDMI depth request (10/8).
        for depth, nominal_bits in ((0, 10), (1, 8)):
            expected_format = (1, 2) if depth == 0 else (2, 0)
            pitch = width * 3 // 2 if depth == 0 else width
            for nlog, hlg in ((0, 0), (1, 0), (0, 1)):
                for allocation in ALLOCATIONS:
                    trace.cpu.mem_write(OBJ + 0x18, b'\xa5' * 0x1c)
                    dims, fields = construct_hdmi_descriptor(
                        trace, sites, depth, nlog, hlg, allocation, size, mode_bytes)
                    y = (allocation + 511) & ~511
                    case = (build, fixture, depth, nlog, hlg, hex(allocation))
                    assert dims == (width, storage_rows, width, height), case
                    assert (fields['YCbCrFormat'], fields['DataFormat']) == expected_format, case
                    assert (fields['LineBytesY'], fields['LineBytesC']) == (pitch, pitch), case
                    assert (fields['AddressY'], fields['AddressC']) == (y, y + gap), case
                    rows.append({
                        'fixture': fixture,
                        'size': size,
                        'mode_bytes_4d4_4d6': mode_bytes,
                        'depth_code': depth,
                        'requested_depth_bits': nominal_bits,
                        'injected_effective_flags_nlog_hlg': (nlog, hlg),
                        'allocation': hex(allocation),
                        'shape_storage_then_active': dims,
                        'descriptor': fields,
                    })
    return rows


def compare(masters):
    # Check both inputs before executing any firmware-derived code.
    images = {build: load_master(masters[build], build) for build in SITES}
    results = {build: inspect(images[build], build) for build in SITES}
    assert results['C1.62'] == results['C1.70'], 'descriptor differs across builds'
    return {
        'description': 'HDMI descriptor constructor with explicit synthetic inputs',
        'evidence': 'emulated',
        'limits': [
            'No camera, output negotiation, transport or pixels.',
            'Mode bytes, depth callback input, effective curve flags and allocator base are fixtures.',
            'The 8-bit arms with injected nonzero flags are controls, not supported menu states.',
            'No selected Picture Control, card admission or concurrent recording observation.',
        ],
        'load_base': hex(BASE),
        'builds': {
            build: {
                'sha256': BUILDS[build][0],
                'constructor': hex(SITES[build].surface),
                'status': 'PASS',
                'rows': rows,
            }
            for build, rows in results.items()
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--master-162', type=Path, required=True)
    parser.add_argument('--master-170', type=Path, required=True)
    args = parser.parse_args()
    if not __debug__:
        parser.error('run without -O to enable trace assertions')
    try:
        report = compare({'C1.62': args.master_162, 'C1.70': args.master_170})
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
