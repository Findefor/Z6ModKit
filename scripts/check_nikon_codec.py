"""Verify independent padded-source fixtures and optional existing UHD8 negatives."""

import argparse
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from nikon_codec import Geometry, encode_movie, inspect_geometry, verify_movie

CASES = {
    'FHD': (1920, 1080, 'nv12'),
    'UHD': (3840, 2160, 'yuv420p'),
    'OG-1920': (1920, 1280, 'yuv420p'),
    'OG-3008': (3008, 2000, 'nv12'),
    'OG-photo-proxy': (6048, 4024, 'nv12'),
}


def fixture(geometry, ordinal):
    """Construct an independent tight reference, then surround it with poison."""
    left, top, width, height = geometry.crop
    tight = []
    for index in range(3):
        plane_width, plane_height = (width, height) if index == 0 else (width // 2, height // 2)
        center = bytes([20 + 53 * index + ordinal % 53])
        row = bytes([60 + index]) + center * (plane_width - 2) + bytes([70 + index])
        tight.append(bytes([80 + index]) * plane_width + row * (plane_height - 2) +
                     bytes([90 + index]) * plane_width)
    source = tight
    if geometry.layout == 'nv12':
        uv = bytearray(len(tight[1]) * 2)
        uv[::2], uv[1::2] = tight[1], tight[2]
        source = [tight[0], uv]
    result = []
    for index, (plane, pitch) in enumerate(zip(source, geometry.pitches)):
        y_divisor = 2 if index else 1
        x_divisor = 2 if index and geometry.layout == 'yuv420p' else 1
        poison = bytes([231 + index])
        row_bytes = width // x_divisor
        leading = poison * (left // x_divisor)
        trailing = poison * (pitch - len(leading) - row_bytes)
        rows = [leading + plane[pos:pos + row_bytes] + trailing
                for pos in range(0, len(plane), row_bytes)]
        result.append(poison * (pitch * (top // y_divisor)) + b''.join(rows) +
                      poison * (pitch * ((geometry.source_height - top - height) // y_divisor)))
    return tuple(result), sha256(b''.join(tight)).hexdigest()


def check_case(path, width, height, layout, count):
    pitches = (width + 80, width + 128) if layout == 'nv12' else (
        width + 80, width // 2 + 64, width // 2 + 96)
    geometry = Geometry(width + 8, height + 12, (4, 6, width, height), layout, pitches)
    expected = []

    def frames():
        for ordinal in range(count):
            data, digest = fixture(geometry, ordinal)
            if sha256(b''.join(geometry.packed_planes(data))).hexdigest() != digest:
                raise ValueError(f'padded source/crop mismatch at fixture {ordinal + 1}')
            expected.append(digest)
            yield data

    fps = Fraction(30000, 1001) if width == 1920 and height == 1080 else Fraction(25)
    report = encode_movie(frames(), geometry, path, frame_count=count, fps=fps)
    verify_movie(path, width=width, height=height, fps=fps, sar=Fraction(1), expected=expected)
    if report['distinct'] != count or report['key_packets'] != (count + 11) // 12:
        raise ValueError('fixture lost distinct pictures or expected GOP boundaries')
    return dict(report, status='PASS', layout=layout, pitches=pitches)


UHD_GUESTS = {
    'C1.70': '8134c446b2c3d0ea226f488621ba9c0a3a46079637ea00960931e44201f2590a',
    'C1.62': '1f57b6e136043b7fa847ded3bd63e23a203bf25f643569bf9c914c8c5d48b3dd',
}


def uhd_negative(path, build):
    if sha256(path.read_bytes()).hexdigest() != UHD_GUESTS[build]:
        raise ValueError(f'{build}: wrong UHD8 guest movie')
    # The previously checked guest must remain rejected by the new reader.
    try:
        inspect_geometry(path)
    except ValueError as exc:
        if str(exc) != 'avc1/SPS mismatch: (3840, 2160) vs (1920, 1080)':
            raise
        return dict(control='PASS', guest_geometry='FAIL', reason=str(exc))
    raise ValueError('mismatched UHD8 accepted')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scratch', type=Path, required=True, help='existing local scratch directory')
    parser.add_argument('--frames', type=int, default=25, choices=range(3, 54), metavar='3..53')
    parser.add_argument('--uhd-162', type=Path)
    parser.add_argument('--uhd-170', type=Path)
    args = parser.parse_args()
    results = {}
    with TemporaryDirectory(prefix='bench-', dir=args.scratch) as work:
        for name, sizes in CASES.items():
            results[name] = check_case(Path(work) / f'{name}.mov', *sizes, args.frames)
    for build, path in [('C1.62', args.uhd_162), ('C1.70', args.uhd_170)]:
        results[build] = uhd_negative(path, build) if path else dict(control='BLOCKED', reason='no guest supplied')
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
