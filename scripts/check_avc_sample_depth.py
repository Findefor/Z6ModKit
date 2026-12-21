"""Synthetic AVC sample-depth witness; no files, firmware, or guest execution."""

import argparse
import json
import re
import struct
import subprocess

from analyze_video_path import Bits

WIDTH = HEIGHT = 32
COUNTS = (WIDTH * HEIGHT, WIDTH * HEIGHT // 4, WIDTH * HEIGHT // 4)
PLANES = ('Y', 'Cb', 'Cr')
FFMPEG = ('ffmpeg', '-nostdin', '-hide_banner', '-v', 'error', '-xerror')
FORMATS = {
    'nv12': (8, 'yuv420p'),
    'yuv420p10le': (10, 'yuv420p10le'),
    'yuv420p12le': (12, 'yuv420p12le'),
}


def sentinel_frames():
    """One base and two isolated bit flips per plane; upper eight bits stay fixed."""
    base = tuple(tuple(((offset + i * step) % 192 + 32) * 4 + (i + plane) % 4
                       for i in range(count))
                 for plane, (count, offset, step) in enumerate(
                     zip(COUNTS, (43, 9, 101), (7, 11, 17))))
    return [base] + [
        tuple(tuple(code ^ (1 << bit) for code in samples) if index == plane else samples
              for index, samples in enumerate(base))
        for plane in range(3) for bit in range(2)
    ]


def pack_frames(frames, layout):
    """Pack a tight little-endian fixture or interleave byte-valued NV12 chroma."""
    payload = bytearray()
    for y, cb, cr in frames:
        if layout == 'nv12':
            payload.extend(y)
            payload.extend(code for pair in zip(cb, cr) for code in pair)
            continue
        for plane in (y, cb, cr):
            if layout == 'yuv420p':
                payload.extend(plane)
            else:
                payload.extend(struct.pack(f'<{len(plane)}H', *plane))
    return bytes(payload)


def sps_format(stream):
    """Read format fields only, from the High-family SPS prefix of each IDR."""
    formats = set()
    for nal in re.split(rb'\x00\x00\x00?\x01', stream):
        if not nal or nal[0] & 31 != 7:
            continue
        bits = Bits(nal[1:].replace(b'\x00\x00\x03', b'\x00\x00'))
        profile = bits.read(8)
        bits.read(16)  # Constraints and level.
        bits.ue()     # seq_parameter_set_id.
        if profile not in (100, 110, 122, 244):
            raise ValueError(f'unexpected SPS profile_idc {profile}')
        chroma = bits.ue()
        if chroma != 1:
            raise ValueError(f'expected 4:2:0 SPS, got chroma_format_idc {chroma}')
        formats.add((profile, chroma, bits.ue() + 8, bits.ue() + 8))
    if len(formats) != 1:
        raise ValueError('missing or inconsistent SPS formats')
    profile, chroma, luma, chroma_bits = formats.pop()
    return dict(profile_idc=profile, chroma_format_idc=chroma,
                luma_bits=luma, chroma_bits=chroma_bits)


def run(command, data):
    return subprocess.run(command, input=data, capture_output=True, timeout=30)


def require_success(process, label):
    if process.returncode or process.stderr:
        raise ValueError(f'{label}: {process.stderr.decode(errors="replace").strip()}')
    return process.stdout


def encode(data, layout):
    return run((*FFMPEG, '-f', 'rawvideo', '-pixel_format', layout,
                '-video_size', f'{WIDTH}x{HEIGHT}', '-framerate', '30000/1001',
                '-i', 'pipe:0', '-c:v', 'libx264', '-threads', '1', '-preset', 'veryfast',
                '-qp', '0', '-g', '1', '-pix_fmt', f'+{layout}',
                '-f', 'h264', 'pipe:1'), data)


def check_samples(decoded, expected, bits):
    """Reject partial/extra frames and report bad sample counts per plane."""
    size = 1 if bits == 8 else 2
    if len(decoded) != len(expected) * sum(COUNTS) * size:
        raise ValueError('wrong decoded byte count')
    offset = 0
    mismatches = dict.fromkeys(PLANES, 0)
    for frame in expected:
        for name, count, plane in zip(PLANES, COUNTS, frame):
            samples = (decoded[offset:offset + count] if bits == 8
                       else struct.unpack_from(f'<{count}H', decoded, offset))
            mismatches[name] += sum(a != b for a, b in zip(samples, plane))
            offset += count * size
    if any(mismatches.values()):
        raise ValueError(f'decoded sample mismatch: {mismatches}')


def roundtrip(frames, layout):
    depth, planar = FORMATS[layout]
    stream = require_success(encode(pack_frames(frames, layout), layout), 'encode')
    sps = sps_format(stream)
    if (sps['luma_bits'], sps['chroma_bits']) != (depth, depth):
        raise ValueError(f'{layout}: unexpected SPS depth {sps}')
    probe = require_success(run(('ffprobe', '-v', 'error', '-f', 'h264',
                                 '-show_entries', 'stream=width,height,pix_fmt',
                                 '-of', 'json', 'pipe:0'), stream), 'ffprobe')
    if json.loads(probe)['streams'] != [dict(width=WIDTH, height=HEIGHT, pix_fmt=planar)]:
        raise ValueError(f'{layout}: wrong natural decoder geometry or pixel format')
    decoded = require_success(run((*FFMPEG, '-f', 'h264', '-i', 'pipe:0',
                                   '-pix_fmt', f'+{planar}', '-f', 'rawvideo', 'pipe:1'),
                                  stream), 'decode')
    check_samples(decoded, frames, depth)
    return dict(sps=sps, decoder_format=planar, frames=len(frames),
                samples_per_plane=dict(zip(PLANES, (n * len(frames) for n in COUNTS))))


def run_matrix():
    ten = sentinel_frames()
    eight = [tuple(tuple(code >> 2 for code in plane) for plane in frame) for frame in ten]
    if any(frame != eight[0] for frame in eight):
        raise ValueError('bad fixture: NV12 projection must erase both low-bit flips')
    twelve = [tuple(tuple(code * 4 + (i + mark) % 4 for i, code in enumerate(plane))
                    for plane in ten[0]) for mark in range(4)]
    # All four 12-bit source codes for every sample project to the same 10-bit code.
    projected = [tuple(tuple(code >> 2 for code in plane) for plane in frame)
                 for frame in twelve]
    if projected != [ten[0]] * len(twelve) or len(set(twelve)) != len(twelve):
        raise ValueError('bad fixture: 12-bit projection must erase both added bits')

    nv12 = roundtrip(eight, 'nv12')
    exact_ten = roundtrip(ten, 'yuv420p10le')
    projected_ten = roundtrip(projected, 'yuv420p10le')
    unsupported = encode(pack_frames(twelve, 'yuv420p12le'), 'yuv420p12le')
    if (not unsupported.returncode or unsupported.stdout
            or b'automatic conversion is disabled' not in unsupported.stderr):
        raise ValueError('expected strict 12-bit rejection without usable coded bytes')
    for count in (1, 2):
        interrupted = encode(pack_frames(ten[:count], 'yuv420p10le')[:-1], 'yuv420p10le')
        if not interrupted.returncode or b'corrupt input packet' not in interrupted.stderr:
            raise ValueError(f'truncated input frame {count} was not rejected')
        # Partial encoded bytes are never accepted, even after a complete input frame.
    return dict(nv12=nv12, exact_10_bit=exact_ten, projected_12_to_10_bit=projected_ten,
                native_12_bit='REJECTED', truncated_10_bit='REJECTED')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    try:
        print(json.dumps(run_matrix(), indent=2))
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
