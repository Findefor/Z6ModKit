"""Read back this fixture's MOV independently of guest memory and the FS log."""

import argparse
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess


FHD30_COUNT = 15
FHD30_RATE = 30000
FHD30_TICK = 1001
MODEL_AVCC = bytes.fromhex('01640028ffe1000c67640028acca80780227e54001000468ce3c80')


@dataclass(frozen=True)
class Box:
    kind: str
    start: int
    body: int
    end: int


def boxes(data, start=0, end=None):
    """Parse siblings inside one parent. Never search for signatures in mdat."""
    end = len(data) if end is None else end
    while start < end:
        assert start + 8 <= end
        size, kind = struct.unpack_from('>I4s', data, start)
        header = 8
        if size == 1:
            size, = struct.unpack_from('>Q', data, start + 8)
            header = 16
        elif size == 0:
            size = end - start
        assert header <= size <= end - start, (kind, start, size, end)
        yield Box(kind.decode('latin1'), start, start + header, start + size)
        start += size


def one(items, *names):
    matches = [item for item in items if item.kind in names]
    assert len(matches) == 1, (names, matches)
    return matches[0]


def idr_pic_id(nal):
    """Baseline fixture: first_mb, I slice, PPS 0, four-bit frame_num, idr_pic_id."""
    assert nal[0] & 31 == 5
    bits = iter(''.join(f'{b:08b}' for b in nal[1:12].replace(b'\0\0\3', b'\0\0')))

    def ue():
        zeros = 0
        while next(bits) == '0':
            zeros += 1
        return int('1' + ''.join(next(bits) for _ in range(zeros)), 2) - 1

    assert ue() == 0 and ue() in (2, 7) and ue() == 0
    assert ''.join(next(bits) for _ in range(4)) == '0000'
    return ue()


def offsets(sizes, chunks, mapping):
    """Expand stsc runs over one-based chunks, description index 1."""
    assert mapping and mapping[0][0] == 1
    assert all(1 <= first <= len(chunks) and count > 0 and desc == 1 for first, count, desc in mapping)
    assert all(a[0] < b[0] for a, b in zip(mapping, mapping[1:]))
    result = []
    run = 0
    for i, pos in enumerate(chunks, 1):
        if run + 1 < len(mapping) and mapping[run + 1][0] == i:
            run += 1
        for _ in range(mapping[run][1]):
            assert len(result) < len(sizes)
            result.append(pos)
            pos += sizes[len(result) - 1]
    assert len(result) == len(sizes)
    return result


def fhd30_timing(ticks, composition, edits, movie_scale, media_scale, movie_duration):
    """Read the 15-sample mode-2 reorder/trim contract in track ticks."""
    assert len(ticks) == FHD30_COUNT and all(tick == FHD30_TICK for tick in ticks)
    assert movie_scale == media_scale == FHD30_RATE and movie_duration == sum(ticks)
    assert edits == [(movie_duration, FHD30_TICK, 1, 0)], 'unexpected mode-2 edit'
    assert composition == [(1, 3 * FHD30_TICK), (2, 0)] * 5, 'unexpected mode-2 ctts'
    start = edits[0][1]
    cts = [offset for n, offset in composition for _ in range(n)]
    return [(i * FHD30_TICK + offset - start, i * FHD30_TICK - start)
            for i, offset in enumerate(cts)]


def inspect(data, units, *, pcm=False, gops=1, fhd30=False):
    assert gops == 1 or (pcm and gops == 2 and not fhd30)
    if fhd30:
        dimensions, expected_count, rate = (1920, 1080), FHD30_COUNT, FHD30_RATE
    elif pcm:
        dimensions, expected_count, rate = (1920, 1080), 60 * gops, 120000
    else:
        dimensions, expected_count, rate = (3840, 2160), 15, 30000
    def child(box, name, skip=0):
        return one(boxes(data, box.body + skip, box.end), name)

    def table(box, fmt):
        version, count = struct.unpack_from('>II', data, box.body)
        rows = list(struct.iter_unpack('>' + fmt, data[box.body + 8:box.end]))
        assert version == 0 and count == len(rows)
        return rows

    top = list(boxes(data))
    mdat = one(top, 'mdat')
    moov = one(top, 'moov')
    mvhd = child(moov, 'mvhd')
    udta = child(moov, 'udta')
    assert udta.body == udta.end  # the preview fixture is not active here
    trak = child(moov, 'trak')
    tkhd = child(trak, 'tkhd')
    mdia = child(trak, 'mdia')
    handler = child(mdia, 'hdlr').body + 8
    assert data[handler:handler + 4] == b'vide'
    mdhd = child(mdia, 'mdhd')
    assert all(data[box.body] == 0 for box in (mvhd, tkhd, mdhd))
    scale, duration = struct.unpack_from('>II', data, mdhd.body + 12)
    movie_scale, movie_duration = struct.unpack_from('>II', data, mvhd.body + 12)
    assert struct.unpack_from('>I', data, tkhd.body + 20) == (movie_duration,)
    edits = table(child(child(trak, 'edts'), 'elst'), 'Iihh')
    if not fhd30:
        assert (movie_scale, movie_duration) == (scale, duration)
        assert edits == [(duration, 0, 1, 0)]  # no offset, trim or playback-rate change
    stbl = child(child(mdia, 'minf'), 'stbl')
    tables = list(boxes(data, stbl.body, stbl.end))
    stsd = one(tables, 'stsd')
    assert struct.unpack_from('>II', data, stsd.body) == (0, 1)
    avc = child(stsd, 'avc1', 8)
    assert struct.unpack_from('>HH', data, avc.body + 24) == dimensions
    config = child(avc, 'avcC', 78)
    raw = data[config.body:config.end]
    start = b'\0\0\0\1'
    empty, _, sps, pps, _ = units[0].split(start)
    assert not empty and sps[0] & 31 == 7 and pps[0] & 31 == 8
    expected = b'\1' + sps[1:4] + b'\xff\xe1' + struct.pack('>H', len(sps)) + sps
    expected += b'\1' + struct.pack('>H', len(pps)) + pps
    assert raw == expected, raw.hex()
    if fhd30:
        assert raw == MODEL_AVCC, 'unexpected mode-2 AVC configuration'

    stsz = one(tables, 'stsz')
    version, fixed, count = struct.unpack_from('>III', data, stsz.body)
    assert version == 0 and count == len(units) == expected_count
    stored = data[stsz.body + 12:stsz.end]
    assert len(stored) == (0 if fixed else count * 4)
    sizes = [fixed] * count if fixed else struct.unpack(f'>{count}I', stored)
    stco = one(tables, 'stco', 'co64')
    chunks = [p for p, in table(stco, 'I' if stco.kind == 'stco' else 'Q')]
    mapping = table(one(tables, 'stsc'), 'III')
    positions = offsets(sizes, chunks, mapping)
    timing = table(one(tables, 'stts'), 'II')
    assert sum(n for n, delta in timing) == count and scale > 0
    ticks = [delta for n, delta in timing for _ in range(n)]
    assert min(ticks) > 0 and sum(ticks) == duration
    assert all(Fraction(delta, scale) == Fraction(1001, rate) for delta in ticks)
    if fhd30:
        composition = table(one(tables, 'ctts'), 'II')
        timeline = fhd30_timing(ticks, composition, edits, movie_scale, scale, movie_duration)
    else:
        assert not any(b.kind == 'ctts' for b in tables)
    if any(b.kind == 'stss' for b in tables):
        sync = table(one(tables, 'stss'), 'I')
    else:
        sync = [(i + 1,) for i in range(count)]
    assert sync == [(1 + 60 * group,) for group in range(gops)]  # one sync entry per group
    if pcm:
        assert scale == rate
    samples = []
    end, dts = mdat.body, 0
    for i, (pos, size, delta) in enumerate(zip(positions, sizes, ticks)):
        assert end == pos < pos + size <= mdat.end
        end = pos + size
        sample = data[pos:end]
        parts = []
        p = 0
        while p < size:
            n, = struct.unpack_from('>I', sample, p)
            p += 4
            assert 0 < n <= size - p
            parts.append(sample[p:p + n])
            p += n
        is_idr = i == 0 if fhd30 else not pcm or i % 60 == 0
        assert [x[0] & 31 for x in parts] == [9, 5 if is_idr else 1]
        ident = idr_pic_id(parts[1]) if is_idr else None
        if is_idr:
            assert ident == (i // 60 if pcm or fhd30 else i)
        if fhd30:
            assert parts[0] == b'\x09\xf0', 'unexpected access unit delimiter'
            # The pinned slice parser already verified the input bytes in
            # Planes.encode. Compare the entire reconstructed AU below.
        # Reconstruct each group's in-band SPS/PPS from this one avcC.
        rebuilt = [parts[0], sps, pps, parts[1]] if i % 60 == 0 else parts
        assert b''.join(start + n for n in rebuilt) == units[i]
        pts, decode_time = timeline[i] if fhd30 else (dts, dts)
        samples.append(dict(pos=pos, size=size, pts=pts, dts=decode_time, duration=delta,
                            idr_pic_id=ident, sha256=sha256(sample).hexdigest()))
        dts += delta
    assert end == mdat.end
    ftyp = one(top, 'ftyp')
    assert data[ftyp.body:ftyp.body + 4] == b'qt  '
    report = dict(bytes=len(data), sha256=sha256(data).hexdigest(),
                  boxes=[(b.kind, b.start, b.end - b.start) for b in top],
                  avcC=raw.hex(), timescale=scale, duration=duration, chunks=chunks,
                  stsc=mapping, stts=timing, sync=[i for i, in sync], samples=samples)
    if fhd30:
        report.update(ctts=composition, elst=edits, movie_timescale=movie_scale,
                      movie_duration=movie_duration, idr_count=1, p_skip_count=count-1)
    return report


class PixelMismatch(AssertionError):
    def __init__(self, index):
        self.index = index
        super().__init__(f'decoded pixel mismatch at {index}')


def decode_pixels(path, pictures, *, fhd30=False):
    """Compare every active byte. Finish decoding even on the negative control."""
    size = 1920 * 1080 * 3 // 2
    assert len(pictures) in ((1,) if fhd30 else (1, 2)) and all(len(p) == size for p in pictures)
    group = FHD30_COUNT if fhd30 else 60
    # Packet timestamps are verified separately. The byte pipe uses monotonic
    # output timestamps because the model's skip POC does not encode B frames.
    byte_timing = ['-vf', 'settb=1001/30000,setpts=N'] if fhd30 else []
    command = ['ffmpeg', '-v', 'error', '-xerror', '-i', str(path), '-map', '0:v:0',
               '-vsync', '0', *byte_timing, '-pix_fmt', 'yuv420p', '-f', 'rawvideo', 'pipe:1']
    first_bad, hashes = None, []
    with subprocess.Popen(command, stdout=subprocess.PIPE) as decoder:
        for i in range(group * len(pictures)):
            frame = decoder.stdout.read(size)
            assert len(frame) == size
            if frame != pictures[i // group] and first_bad is None:
                first_bad = i
            if i % group == 0:
                hashes.append(sha256(frame).hexdigest())
        assert not decoder.stdout.read(1) and decoder.wait() == 0
    if first_bad is not None:
        raise PixelMismatch(first_bad)
    return hashes


def verify(path, units, *, pixels=None, fhd30=False):
    """Cross-check the parsed track against a separate demux and strict full decode."""
    if isinstance(pixels, bytes):
        pixels = (pixels,)
    if fhd30:
        assert pixels is not None and len(pixels) == 1, 'provide the expected planar IDR input'
    info = inspect(Path(path).read_bytes(), units, pcm=pixels is not None,
                   gops=1 if pixels is None else len(pixels), fhd30=fhd30)
    stream_fields = 'codec_name,width,height,nb_frames,time_base'
    packet_fields = 'pts,dts,duration,size,pos'
    if fhd30:
        stream_fields += ',pix_fmt,avg_frame_rate'
        packet_fields += ',flags'
    report = subprocess.check_output([
        'ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
        f'stream={stream_fields}:packet={packet_fields}',
        '-of', 'json', str(path)])
    probe = json.loads(report)
    stream, = probe['streams']
    dimensions = (1920, 1080) if pixels is not None else (3840, 2160)
    assert (stream['codec_name'], stream['width'], stream['height'], int(stream['nb_frames'])) == (
        'h264', *dimensions, len(units))
    assert Fraction(stream['time_base']) == Fraction(1, info['timescale'])
    if fhd30:
        assert stream['pix_fmt'] == 'yuv420p'
        assert Fraction(stream['avg_frame_rate']) == Fraction(FHD30_RATE, FHD30_TICK)
    assert len(probe['packets']) == len(units)
    for sample, packet in zip(info['samples'], probe['packets']):
        for key in ('pos', 'size', 'pts', 'dts', 'duration'):
            assert sample[key] == int(packet[key]), (sample, packet)
        if fhd30:
            assert ('K' in packet['flags']) == (sample['idr_pic_id'] is not None)
            assert 'D' not in packet['flags'], (sample, packet)
    if pixels is not None:
        hashes = decode_pixels(path, pixels, fhd30=fhd30)
        return dict(info, ffprobe_packets=len(units), decoded=len(units),
                    decoded_sha256=hashes[0] if len(hashes) == 1 else hashes)
    hashes = subprocess.check_output([
        'ffmpeg', '-v', 'error', '-xerror', '-i', str(path), '-map', '0:v:0', '-vsync', '0',
        '-pix_fmt', 'yuv420p', '-f', 'framehash', '-hash', 'sha256', 'pipe:1'], text=True)
    expected = sha256(bytes([128]) * (3840 * 2160 * 3 // 2)).hexdigest()
    frames = [line.split(',')[-1].strip() for line in hashes.splitlines() if not line.startswith('#')]
    assert frames == [expected] * 15
    return dict(info, ffprobe_packets=15, decoded=len(frames), decoded_sha256=expected)


if __name__ == '__main__':
    from check_avc_output import vectors

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('movie', type=Path)
    if not __debug__:
        parser.error('run with assertions enabled')
    print(json.dumps(verify(parser.parse_args().movie.resolve(), vectors()), indent=2))
