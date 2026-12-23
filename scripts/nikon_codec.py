"""Lossless, offline host-AVC diagnostic. Does not execute Nikon code."""

import argparse
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import json
from mmap import ACCESS_READ, mmap
import os
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter

from analyze_video_path import Bits
from verify_movie_file import boxes, one


@dataclass(frozen=True)
class Geometry:
    source_width: int
    source_height: int
    crop: tuple[int, int, int, int]
    layout: str
    pitches: tuple[int, ...]

    def __post_init__(self):
        x, y, width, height = self.crop
        if any(type(n) is not int or n % 2 for n in
               (self.source_width, self.source_height, x, y, width, height)):
            raise ValueError('8-bit 4:2:0 needs even source and crop coordinates/sizes')
        if (min(width, height) <= 0 or min(x, y) < 0 or
                x + width > self.source_width or y + height > self.source_height or
                max(width, height) > 65534):
            raise ValueError('invalid crop bounds')
        if self.layout not in ('yuv420p', 'nv12'):
            raise ValueError('unsupported 8-bit 4:2:0 layout')
        if len(self.pitches) != len(self.plane_widths) or any(
                type(pitch) is not int or pitch < row
                for pitch, row in zip(self.pitches, self.plane_widths)):
            raise ValueError('invalid byte pitch for source plane')

    @property
    def plane_widths(self):
        width = self.source_width
        return (width, width) if self.layout == 'nv12' else (width, width // 2, width // 2)

    def packed_planes(self, planes):
        """Return cropped planar Y, Cb, Cr bytes without padding or rescaling."""
        x, y, width, height = self.crop
        if len(planes) != len(self.pitches):
            raise ValueError('wrong number of input planes')
        result = []
        for index, (plane, pitch) in enumerate(zip(planes, self.pitches)):
            row_divisor = 2 if index else 1
            col_divisor = 2 if index and self.layout == 'yuv420p' else 1
            view = memoryview(plane).cast('B')
            if len(view) < pitch * (self.source_height // row_divisor):
                raise ValueError(f'truncated input plane {index}')
            start = y // row_divisor * pitch + x // col_divisor
            row_bytes = width // col_divisor
            end = start + pitch * (height // row_divisor)
            result.append(b''.join(view[pos:pos + row_bytes] for pos in range(start, end, pitch)))
        if self.layout == 'nv12':
            luma, uv = result
            return luma, uv[::2], uv[1::2]
        return tuple(result)


def _sps_geometry(nal, *, depth=8):
    """Read geometry of the progressive 8- or 10-bit 4:2:0 SPS subset used here."""
    if not nal or nal[0] & 31 != 7:
        raise ValueError('missing SPS NAL')
    bits = Bits(nal[1:].replace(b'\x00\x00\x03', b'\x00\x00'))
    profile = bits.read(8)
    bits.read(8)
    level = bits.read(8)
    bits.ue()  # seq_parameter_set_id
    if (depth not in (8, 10) or profile not in ((100, 244) if depth == 8 else (244,))
            or bits.ue() != 1 or bits.ue()+8 != depth or bits.ue()+8 != depth):
        raise ValueError('unsupported SPS profile/chroma/depth')
    bits.read(1)  # transform_bypass
    if bits.read(1):
        raise ValueError('unsupported SPS scaling matrices')
    bits.ue()  # log2_max_frame_num_minus4
    poc = bits.ue()
    if poc == 0:
        bits.ue()
    elif poc != 2:
        raise ValueError('unsupported SPS POC type')
    bits.ue()  # max_num_ref_frames
    bits.read(1)  # gaps_in_frame_num_value_allowed_flag
    coded_width, coded_height = 16 * (bits.ue() + 1), 16 * (bits.ue() + 1)
    if not bits.read(1):
        raise ValueError('not progressive AVC')
    bits.read(1)  # direct_8x8_inference_flag
    left, right, top, bottom = [bits.ue() for _ in range(4)] if bits.read(1) else [0] * 4
    sar = Fraction(1)
    if bits.read(1) and bits.read(1):  # VUI and aspect ratio present
        aspect_id = bits.read(8)
        aspects = [(1, 1), (12, 11), (10, 11), (16, 11), (40, 33), (24, 11),
                   (20, 11), (32, 11), (80, 33), (18, 11), (15, 11), (64, 33),
                   (160, 99), (4, 3), (3, 2), (2, 1)]
        if aspect_id == 255:
            sar = Fraction(bits.read(16), bits.read(16))
        elif 1 <= aspect_id <= len(aspects):
            sar = Fraction(*aspects[aspect_id - 1])
        elif aspect_id != 0:
            raise ValueError('unsupported SPS SAR')
    return dict(width=coded_width - 2 * (left + right), height=coded_height - 2 * (top + bottom),
                coded_width=coded_width, coded_height=coded_height, sar=str(sar),
                crop_units=[left, right, top, bottom], profile=profile, level=level)


def inspect_geometry(path, *, depth=8):
    """Compare QuickTime avc1 dimensions with the SPS stored in avcC."""
    def child(data, parent, kind, skip=0):
        return one(boxes(data, parent.body + skip, parent.end), kind)

    try:
        with Path(path).open('rb') as stream, mmap(stream.fileno(), 0, access=ACCESS_READ) as data:
            moov = one(boxes(data), 'moov')
            entries = []
            for track in boxes(data, moov.body, moov.end):
                if track.kind != 'trak':
                    continue
                media = child(data, track, 'mdia')
                handler = child(data, media, 'hdlr')
                if data[handler.body + 8:handler.body + 12] == b'vide':
                    table = child(data, child(data, media, 'minf'), 'stbl')
                    entries.append(child(data, child(data, table, 'stsd'), 'avc1', skip=8))
            entry, = entries
            declared = struct.unpack_from('>HH', data, entry.body + 24)
            config = child(data, entry, 'avcC', skip=78)
            avcc = data[config.body:config.end]
            if len(avcc) < 8 or avcc[0] != 1 or avcc[5] & 31 != 1:
                raise ValueError('expected one SPS in avcC')
            size, = struct.unpack_from('>H', avcc, 6)
            if not size or 8 + size >= len(avcc):
                raise ValueError('truncated avcC SPS')
            sps = _sps_geometry(avcc[8:8 + size], depth=depth)
    except (AssertionError, struct.error, IndexError) as exc:
        raise ValueError('invalid or unsupported MOV atom') from exc
    if declared != (sps['width'], sps['height']):
        raise ValueError(f'avc1/SPS mismatch: {declared} vs {(sps["width"], sps["height"])}')
    return sps


def verify_movie(path, *, width, height, fps, sar, expected):
    """Require exact MOV geometry, ordered packet times and every decoded hash."""
    sps = inspect_geometry(path)
    path = str(Path(path).resolve())
    dar = Fraction(width, height) * sar
    probe = json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', '-protocol_whitelist', 'file,pipe', '-select_streams', 'v:0',
        '-show_streams', '-show_packets', '-of', 'json', path]))
    stream, = probe['streams']
    if ((sps['width'], sps['height']) != (width, height) or Fraction(sps['sar']) != sar or
            (stream['width'], stream['height'], stream['codec_tag_string'], stream['pix_fmt']) !=
            (width, height, 'avc1', 'yuv420p') or
            Fraction(stream['sample_aspect_ratio'].replace(':', '/')) != sar or
            Fraction(stream['display_aspect_ratio'].replace(':', '/')) != dar or
            Fraction(stream['avg_frame_rate']) != fps):
        raise ValueError('movie geometry, SAR/DAR or frame rate mismatch')
    packets = probe['packets']
    tick = Fraction(stream['time_base'])
    if len(packets) != len(expected) or int(stream['duration_ts']) * tick != len(expected) / fps:
        raise ValueError('video packet count or total duration mismatch')
    for ordinal, packet in enumerate(packets):
        pts, dts, duration = (int(packet[key]) * tick for key in ('pts', 'dts', 'duration'))
        if (pts, dts, duration) != (ordinal / fps, ordinal / fps, 1 / fps):
            raise ValueError(f'packet timing mismatch at sample {ordinal + 1}')
    decoded = subprocess.check_output([
        'ffmpeg', '-v', 'error', '-xerror', '-nostdin', '-protocol_whitelist', 'file,pipe',
        '-i', path, '-map', '0:v:0', '-pix_fmt', 'yuv420p', '-fps_mode', 'passthrough',
        '-f', 'framehash', '-hash', 'sha256', 'pipe:1'], text=True)
    rows = [line.split(',') for line in decoded.splitlines() if not line.startswith('#')]
    if len(rows) != len(expected):
        raise ValueError('decoded picture count mismatch')
    for ordinal, (row, digest) in enumerate(zip(rows, expected)):
        if int(row[-2]) != width * height * 3 // 2 or row[-1].strip() != digest:
            raise ValueError(f'decoded pixel mismatch at sample {ordinal + 1}')
    return dict(sps, dar=str(dar), fps=str(fps), samples=len(rows), distinct=len(set(expected)),
                key_packets=sum('K' in packet['flags'] for packet in packets))


def encode_movie(frames, geometry, destination, *, frame_count, fps=Fraction(25), sar=Fraction(1)):
    """Encode a declared number of plane tuples and publish only verified output."""
    fps, sar = Fraction(fps), Fraction(sar)
    if (type(frame_count) is not int or frame_count <= 0 or fps <= 0 or sar <= 0 or
            fps.numerator > 2**31 - 1 or fps.denominator > 2**31 - 1 or
            sar.numerator > 65535 or sar.denominator > 65535):
        raise ValueError('invalid frame count, CFR or SAR')
    destination = Path(destination).absolute()
    if destination.exists():
        raise FileExistsError(destination)
    _, _, width, height = geometry.crop
    expected = []
    with TemporaryDirectory(prefix='.nikon-codec-', dir=destination.parent) as scratch:
        intermediate = Path(scratch) / 'diagnostic.mov'
        start = perf_counter()
        with subprocess.Popen([
            'ffmpeg', '-v', 'error', '-xerror', '-nostdin', '-protocol_whitelist', 'file,pipe',
            '-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-video_size', f'{width}x{height}',
            '-framerate', str(fps), '-i', 'pipe:0', '-vf', f'setsar={sar}:max=65535',
            '-c:v', 'libx264', '-preset', 'ultrafast', '-qp', '0', '-g', '12', '-bf', '0',
            '-sc_threshold', '0', '-threads', '4', '-tag:v', 'avc1', '-use_editlist', '0',
            '-video_track_timescale', str(fps.numerator), str(intermediate)],
            stdin=subprocess.PIPE) as encoder:
            try:
                for planes in frames:
                    if len(expected) == frame_count:
                        raise ValueError('extra input frame')
                    picture = b''.join(geometry.packed_planes(planes))
                    expected.append(sha256(picture).hexdigest())
                    encoder.stdin.write(picture)
                if len(expected) != frame_count:
                    raise ValueError(f'input ended at {len(expected)} of {frame_count} frames')
                encoder.stdin.close()
                if encoder.wait():
                    raise ValueError('FFmpeg encoding failed')
            except BaseException:
                encoder.kill()
                encoder.wait()
                # Avoid flushing a buffered partial frame on context exit.
                try:
                    encoder.stdin.close()
                except BrokenPipeError:
                    pass
                raise
        encode_seconds = perf_counter() - start
        report = verify_movie(intermediate, width=width, height=height, fps=fps, sar=sar, expected=expected)
        total_seconds = perf_counter() - start
        os.link(intermediate, destination)  # atomic, never replace an existing file
    return dict(report, encode_seconds=encode_seconds, total_seconds=total_seconds,
                encode_fps=frame_count / encode_seconds, total_fps=frame_count / total_seconds)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path, help='JSON geometry, frame_count, CFR, SAR and plane paths')
    parser.add_argument('destination', type=Path, help='new MOV file in an existing directory')
    args = parser.parse_args()
    try:
        manifest = json.loads(args.manifest.read_text())
        geometry = Geometry(**manifest['geometry'])
        frames = (tuple((args.manifest.parent / plane).read_bytes() for plane in frame)
                  for frame in manifest['frames'])
        report = encode_movie(frames, geometry, args.destination, frame_count=manifest['frame_count'],
                              fps=manifest.get('fps', '25'), sar=manifest.get('sar', '1'))
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        parser.exit(1, f'{exc}\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
