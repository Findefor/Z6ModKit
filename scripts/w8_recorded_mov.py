"""Audit one guest MOV (QEMU's I_PCM / all-skip AVC and optional sowt audio)."""

import argparse
from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess

from verify_movie_file import boxes, offsets, one

# Pinned expeed6_h264.c's config: CAVLC, one slice, 4-bit frame_num, 8-bit POC,
# 8-bit 4:2:0 and coded 1920x1088 with bottom crop to 1080.
SPS = bytes.fromhex('67640028acca80780227e540')
PPS = bytes.fromhex('68ce3c80')
AVCC = b'\x01' + SPS[1:4] + b'\xff\xe1\0\x0c' + SPS + b'\x01\0\x04' + PPS


def _child(data, parent, *kinds, skip=0):
    return one(boxes(data, parent.body + skip, parent.end), *kinds)


def _rows(data, box, fmt, *, versions=(0,)):
    version, count = struct.unpack_from('>II', data, box.body)
    assert version in versions, (box.kind, version)
    rows = list(struct.iter_unpack('>' + fmt, data[box.body+8:box.end]))
    assert len(rows) == count, (box.kind, count, len(rows))
    return rows


def _timeline(data, tables, samples):
    stts = _rows(data, one(tables, 'stts'), 'II')
    assert all(n and delta for n, delta in stts) and sum(n for n, _ in stts) == samples
    durations = [delta for count, delta in stts for _ in range(count)]
    ctts = next((b for b in tables if b.kind == 'ctts'), None)
    if ctts:
        fmt = 'Ii' if data[ctts.body] == 1 else 'II'
        composition = _rows(data, ctts, fmt, versions=(0, 0x01000000))
    else:
        composition = []
    counted = sum(n for n, _ in composition)
    # This capture has short, effectively zero composition runs. Zero-count
    # entries assign nothing. Do not silently enable reorder in this checker.
    assert counted <= samples and all(not n or not delta for n, delta in composition)
    return durations, stts, composition


def _track(data, trak):
    mdia = _child(data, trak, 'mdia')
    mdhd = _child(data, mdia, 'mdhd')
    assert data[mdhd.body] == 0
    scale, duration = struct.unpack_from('>II', data, mdhd.body+12)
    assert scale > 0
    hdlr = _child(data, mdia, 'hdlr')
    kind = data[hdlr.body+8:hdlr.body+12]
    stbl = _child(data, _child(data, mdia, 'minf'), 'stbl')
    tables = list(boxes(data, stbl.body, stbl.end))
    stsd = one(tables, 'stsd')
    assert struct.unpack_from('>II', data, stsd.body) == (0, 1)
    if kind == b'vide':
        entry = _child(data, stsd, 'avc1', skip=8)
        width, height = struct.unpack_from('>HH', data, entry.body+24)
        avcc = _child(data, entry, 'avcC', skip=78)
        assert data[avcc.body:avcc.end] == AVCC and (width, height) == (1920, 1080)
        sample_multiplier = 1
        detail = dict(width=width, height=height, avcC=AVCC.hex())
    else:
        assert kind == b'soun'
        entry = _child(data, stsd, 'sowt', skip=8)
        version, = struct.unpack_from('>H', data, entry.body+8)
        channels, depth = struct.unpack_from('>HH', data, entry.body+16)
        sample_rate, = struct.unpack_from('>I', data, entry.body+24)
        assert version == 1 and depth == 16 and channels > 0 and sample_rate == scale << 16
        sample_multiplier = channels * (depth // 8)
        detail = dict(channels=channels, depth=depth, sample_rate=scale)
    stsz = one(tables, 'stsz')
    version, fixed, count = struct.unpack_from('>III', data, stsz.body)
    assert version == 0 and 0 < count <= len(data) // sample_multiplier
    payload = data[stsz.body+12:stsz.end]
    assert len(payload) == (0 if fixed else 4*count)
    units = [fixed]*count if fixed else struct.unpack(f'>{count}I', payload)
    sizes = [n*sample_multiplier for n in units]
    assert min(sizes) > 0
    chunk_box = one(tables, 'stco', 'co64')
    chunks = [pos for pos, in _rows(data, chunk_box, 'I' if chunk_box.kind == 'stco' else 'Q')]
    stsc = _rows(data, one(tables, 'stsc'), 'III')
    starts = offsets(sizes, chunks, stsc)
    intervals = [(pos, pos+size) for pos, size in zip(starts, sizes)]
    durations, stts, ctts = _timeline(data, tables, count)
    assert sum(durations) == duration
    return dict(detail, kind=kind.decode(), timescale=scale, duration=duration,
                sample_count=count, stts=stts, ctts=ctts, stsc=stsc,
                **({} if kind == b'soun' else {'tables': tables, 'durations': durations})), intervals


def _edit(data, trak, movie_scale, media_scale, duration):
    edts = [b for b in boxes(data, trak.body, trak.end) if b.kind == 'edts']
    if not edts:
        return [], Fraction(0), Fraction(duration)
    elst = _child(data, one(edts, 'edts'), 'elst')
    fmt = 'Qqhh' if data[elst.body] == 1 else 'Iihh'
    rows = _rows(data, elst, fmt, versions=(0, 0x01000000))
    (length, start, rate, fraction), = rows
    assert length > 0 and start >= 0 and (rate, fraction) == (1, 0)
    return rows, Fraction(start), Fraction(start) + Fraction(length*media_scale, movie_scale)


def _nal_parts(sample):
    pos = 0
    while pos < len(sample):
        n, = struct.unpack_from('>I', sample, pos)
        pos += 4
        assert 0 < n <= len(sample)-pos, 'invalid NAL length'
        nal = sample[pos:pos+n]
        assert not nal[0] & 0x80
        yield nal
        pos += n


class Bits:
    def __init__(self, data):
        self.data = data
        self.pos = 0

    def get(self, n):
        value = 0
        for _ in range(n):
            pos = self.pos
            assert pos < 8*len(self.data), 'truncated RBSP'
            value = (value << 1) | ((self.data[pos//8] >> (7-pos%8)) & 1)
            self.pos += 1
        return value

    def ue(self):
        zeros = 0
        while not self.get(1):
            zeros += 1
            assert zeros < 32, 'invalid exp-Golomb value'
        return (1 << zeros)-1 + self.get(zeros)

    def align(self):
        assert self.get(-self.pos % 8) == 0, 'nonzero alignment padding'

    def trailing(self):
        assert self.get(1) == 1, 'missing RBSP terminator'
        self.align()
        assert self.pos == 8*len(self.data), 'extra slice data'


def _slice(nal, width, height):
    idr = (nal[0] & 31) == 5
    assert nal[0] == (0x65 if idr else 0x01)
    bits = Bits(nal[1:].replace(b'\0\0\3', b'\0\0'))
    assert (bits.ue(), bits.ue(), bits.ue(), bits.get(4)) == (0, 7 if idr else 5, 0, 0 if idr else 1)
    ident = bits.ue() if idr else None
    poc = bits.get(8)
    assert bits.get(2) == 0 and (bits.ue(), bits.ue()) == (0, 1)
    mb_w, mb_h = (width+15)//16, (height+15)//16
    if not idr:
        skips = bits.ue()
        assert skips == mb_w*mb_h and poc > 0
        bits.trailing()
        return dict(idr_pic_id=None, poc=poc, skipped_macroblocks=skips), None
    assert poc == 0 and width % 16 == 0 and height % 2 == 0
    planes = [bytearray(width*height), bytearray(width*height//4), bytearray(width*height//4)]
    for my in range(mb_h):
        for mx in range(mb_w):
            assert bits.ue() == 25, 'expected I_PCM macroblock'
            bits.align()
            pos = bits.pos//8
            assert pos+384 <= len(bits.data), 'truncated I_PCM'
            bits.pos += 384*8
            for plane, start, side, pitch, rows in zip(
                    planes, (0, 256, 320), (16, 8, 8),
                    (width, width//2, width//2), (height, height//2, height//2)):
                for row in range(min(side, rows-my*side)):
                    to = (my*side+row)*pitch + mx*side
                    at = pos + start + row*side
                    plane[to:to+side] = bits.data[at:at+side]
    bits.trailing()
    return dict(idr_pic_id=ident, poc=poc, skipped_macroblocks=0), [bytes(p) for p in planes]


def _color(planes):
    stats = {}
    for key, plane in zip(('y', 'cb', 'cr'), planes):
        hist = Counter(plane)
        stats[key] = dict(min=min(hist), max=max(hist), count=len(plane),
                          mean=sum(k*v for k, v in hist.items()) / len(plane),
                          sha256=sha256(plane).hexdigest())
    return stats


def _nv12_hash(planes):
    nv12 = bytearray(len(planes[1])*2)
    nv12[0::2], nv12[1::2] = planes[1], planes[2]
    return sha256(nv12).hexdigest()


def inspect_structure(data):
    """Native container parser + narrow renderer before any external decoder."""
    top = list(boxes(data))
    ftyp = one(top, 'ftyp')
    assert data[ftyp.body:ftyp.body+4] == b'qt  '
    mdat, moov = one(top, 'mdat'), one(top, 'moov')
    mvhd = _child(data, moov, 'mvhd')
    assert data[mvhd.body] == 0
    movie_scale, movie_duration = struct.unpack_from('>II', data, mvhd.body+12)
    assert movie_scale > 0
    all_intervals = []
    video = None
    audio = None
    for trak in (b for b in boxes(data, moov.body, moov.end) if b.kind == 'trak'):
        track, intervals = _track(data, trak)
        all_intervals.extend(intervals)
        if track['kind'] == 'vide':
            assert video is None
            video, video_trak, video_intervals = track, trak, intervals
        else:
            assert audio is None
            audio = track
    assert video is not None
    cursor = mdat.body
    for begin, end in sorted(all_intervals):
        assert begin == cursor and begin < end <= mdat.end, ('mdat gap/overlap', cursor, begin, end)
        cursor = end
    assert cursor == mdat.end, 'unaccounted mdat tail'
    tables = video.pop('tables')
    durations = video.pop('durations')
    edits, start, end = _edit(data, video_trak, movie_scale, video['timescale'], video['duration'])
    sync = [i for i, in _rows(data, one(tables, 'stss'), 'I')]
    samples = []
    dts = 0
    reference = None
    seen_sync = []
    last_poc = None
    for i, ((begin, stop), duration) in enumerate(zip(video_intervals, durations), 1):
        nal_list = list(_nal_parts(data[begin:stop]))
        assert len(nal_list) == 2 and nal_list[0] == b'\x09\xf0'
        props, planes = _slice(nal_list[1], video['width'], video['height'])
        if planes is not None:
            seen_sync.append(i)
            pixels = dict(sha256=sha256(b''.join(planes)).hexdigest(), planes=_color(planes),
                          nv12_chroma_sha256=_nv12_hash(planes))
            reference = i
        else:
            assert reference is not None and props['poc'] == ((last_poc+2) & 255)
        last_poc = props['poc']
        samples.append(dict(index=i, pos=begin, size=stop-begin, pts=dts, dts=dts,
                            duration=duration, presented=start <= dts < end, reference_idr=reference,
                            kind='I_PCM' if planes is not None else 'P_SKIP', **props, **pixels))
        dts += duration
    assert seen_sync == sync
    video.update(elst=edits, presented_count=sum(s['presented'] for s in samples),
                 edited_out_indices=[s['index'] for s in samples if not s['presented']],
                 edit_start_ticks=str(start), edit_end_ticks=str(end),
                 ctts_counted=sum(n for n, _ in video['ctts']),
                 edit_overhang_ticks=str(max(0, end-video['duration'])),
                 idr_count=len(sync), p_skip_count=len(samples)-len(sync),
                 distinct_idr_pixels=len({s['sha256'] for s in samples if s['kind'] == 'I_PCM'}),
                 sync=sync, samples=samples)
    return dict(bytes=len(data), sha256=sha256(data).hexdigest(),
                boxes=[(b.kind, b.start, b.end-b.start) for b in top],
                movie_timescale=movie_scale, movie_duration=movie_duration,
                mdat=dict(begin=mdat.body, end=mdat.end, bytes=mdat.end-mdat.body),
                video=video, audio=audio)


def _external(path, video, ignore_edits):
    option = ['-ignore_editlist', str(int(ignore_edits))]
    report = json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', *option, '-select_streams', 'v:0',
        '-show_entries', 'stream=codec_name,width,height,nb_frames,time_base'
        ':packet=pts,dts,duration,size,pos,flags:frame=pts,pkt_pts,best_effort_timestamp,pkt_pos,key_frame,pict_type',
        '-show_packets', '-show_frames', '-of', 'json', str(path)]))
    stream, = report['streams']
    assert (stream['codec_name'], stream['width'], stream['height']) == ('h264', video['width'], video['height'])
    assert Fraction(stream['time_base']) == Fraction(1, video['timescale'])
    assert int(stream['nb_frames']) == video['sample_count']
    uncropped = video['samples']
    shown = [s for s in uncropped if ignore_edits or s['presented']]
    start = Fraction(0) if ignore_edits else Fraction(video['edit_start_ticks'])
    assert start.denominator == 1
    items = report['packets_and_frames']
    packets = [p for p in items if p['type'] == 'packet']
    frames = [f for f in items if f['type'] == 'frame']
    by_pos = {s['pos']: s for s in uncropped}
    seen = set()
    prior = 0
    timing_deltas = []
    for packet in packets:
        pos = int(packet['pos'])
        s = by_pos[pos]
        assert s['index'] > prior and int(packet['size']) == s['size']
        prior = s['index']
        assert all(int(packet[k]) == s[k]-start for k in ('pts', 'dts'))
        actual = int(packet['duration'])
        if actual != s['duration']:
            # FFmpeg's edited timeline can extend the final sample to the
            # declared edit end, even when the edit runs beyond media data.
            edit_tail = Fraction(video['edit_end_ticks']) - s['pts']
            assert not ignore_edits and s is shown[-1] and actual == edit_tail
            timing_deltas.append(dict(index=s['index'], stts_ticks=s['duration'], probe_ticks=actual))
        assert ('D' in packet['flags']) == (not ignore_edits and not s['presented'])
        assert ('K' in packet['flags']) == (s['kind'] == 'I_PCM')
        seen.add(pos)
    assert seen.issuperset(s['pos'] for s in shown)
    assert len(frames) == len(shown)
    for frame, s in zip(frames, shown):
        pts = frame.get('pts', frame.get('pkt_pts', frame.get('best_effort_timestamp')))
        assert int(frame['pkt_pos']) == s['pos'] and int(pts) == s['pts']-start
        assert frame['pict_type'] == ('I' if s['kind'] == 'I_PCM' else 'P')
        assert bool(frame['key_frame']) == (s['kind'] == 'I_PCM')
    size = video['width']*video['height']*3//2
    command = ['ffmpeg', '-v', 'error', '-xerror', *option, '-i', str(path),
               '-map', '0:v:0', '-vsync', '0', '-threads', '1',
               '-pix_fmt', 'yuv420p', '-f', 'rawvideo', 'pipe:1']
    hashes = []
    with subprocess.Popen(command, stdout=subprocess.PIPE) as runner:
        for _ in shown:
            decoded = runner.stdout.read(size)
            if len(decoded) != size:
                break
            hashes.append(sha256(decoded).hexdigest())
        extra = runner.stdout.read(1)
        if extra:
            runner.kill()
        status = runner.wait()
    assert not extra and status == 0, 'decoder did not finish at expected picture count'
    assert hashes == [s['sha256'] for s in shown], 'decoded frames differ from native I_PCM/skip reconstruction'
    return dict(probe=report, packets=len(packets), decoded=len(hashes), frame_sha256=hashes,
                packet_duration_deltas=timing_deltas,
                last_frame_sha256=hashes[-1] if hashes else None)


def inspect_movie(path: Path) -> dict:
    """Compare native MOV/AVC inspection against both FFmpeg edit-list paths."""
    if not __debug__:
        raise RuntimeError('run with assertions enabled')
    path = Path(path).resolve(strict=True)
    assert path.is_file()
    result = inspect_structure(path.read_bytes())
    result['untrimmed'] = _external(path, result['video'], True)
    result['presentation'] = _external(path, result['video'], False)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('movie', type=Path)
    try:
        result = inspect_movie(parser.parse_args().movie)
    except (AssertionError, KeyError, OSError, ValueError, struct.error,
            subprocess.SubprocessError) as error:
        parser.exit(1, f'MOV verification failed: {error or type(error).__name__}\n')
    print(json.dumps(result, indent=2))
