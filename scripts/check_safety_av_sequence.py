"""Small host MOVs with independently checked video, PCM and timing witnesses."""

import argparse
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
from itertools import accumulate, groupby, repeat
import json
from pathlib import Path
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory

from verify_movie_file import boxes, offsets, one

WIDTH, HEIGHT, FPS = 32, 24, 24
FRAME_BYTES = WIDTH * HEIGHT * 3
LABEL_BYTES = 8 * 3
VIDEO_CLOCK, AUDIO_CLOCK = 24_000, 48_000
TICK = VIDEO_CLOCK // FPS
BLOCK = AUDIO_CLOCK // FPS
PULSE_AT, HALF_PULSE = 256, 32
SHIFT_AUDIO, SHIFT_VIDEO = 400, 250
IDS = tuple(range(6))
AUDIO_COUNT = len(IDS) * BLOCK
TABLE_LIMIT = AUDIO_COUNT


def digest(data):
    return sha256(data).hexdigest()


def label(identity):
    return b''.join(bytes([240 if identity & (1 << bit) else 16]) * 3 for bit in range(8))


def label_id(frame):
    triplets = [frame[at:at + 3] for at in range(0, LABEL_BYTES, 3)]
    if not all(pixel in (b'\x10' * 3, b'\xf0' * 3) for pixel in triplets):
        return None
    return sum((pixel[0] == 240) << bit for bit, pixel in enumerate(triplets))


def picture(generation):
    """Fixed palette with distinct RGB at all non-label pixels."""
    color = bytes([32 + 29 * generation, 179 - 20 * generation, 41 + 24 * generation])
    return color * ((FRAME_BYTES - LABEL_BYTES) // 3)


BODY_IDS = {digest(picture(i)): i for i in IDS}


def picture_id(frame):
    return BODY_IDS.get(digest(frame[LABEL_BYTES:]))


def frame(identity, generation):
    return label(identity) + picture(generation)


def amplitude(identity):
    return 2400 + 600 * identity


def waveform(shift=0):
    """Delay actual marker samples instead of editing timestamps; keep length."""
    audio = bytearray(AUDIO_COUNT * 2)
    for i in IDS:
        pulse = [amplitude(i)] * HALF_PULSE + [-amplitude(i)] * HALF_PULSE
        start = i * BLOCK + PULSE_AT + shift
        assert 0 <= start <= AUDIO_COUNT - len(pulse)
        struct.pack_into(f'<{len(pulse)}h', audio, 2 * start, *pulse)
    return bytes(audio)


def marker_witness(pcm):
    """Recover physical PCM marker positions, shape and codes from decoded bytes."""
    assert len(pcm) % 2 == 0
    values = (value for value, in struct.iter_unpack('<h', pcm))
    gain_to_id = {amplitude(i): i for i in IDS}
    cursor, markers = 0, []
    for nonzero, group in groupby(values, key=bool):
        region = list(group)
        if nonzero:
            level = region[0]
            identity = gain_to_id.get(level)
            valid_shape = region == [level] * HALF_PULSE + [-level] * HALF_PULSE
            markers.append((identity if valid_shape else None, cursor))
        cursor += len(region)
    return markers


def phase_offsets(video_ids, video_pts, markers):
    """Residual PCM samples beyond the intended within-frame pulse offset."""
    positions = {}
    for identity, pts in zip(video_ids, video_pts):
        arrival = Fraction(pts * AUDIO_CLOCK, VIDEO_CLOCK)
        assert arrival.denominator == 1
        positions.setdefault(identity, []).append(int(arrival))
    residual = []
    for identity, sample in markers:
        matches = positions.get(identity, []) if identity is not None else []
        residual.append(sample - matches[0] - PULSE_AT if len(matches) == 1 else None)
    return residual


@dataclass(frozen=True)
class Case:
    name: str
    frames: tuple
    rejected: tuple = ()
    video_delay: bool = False
    audio_shift: int = 0


def fixture_cases():
    base = tuple((i, i) for i in IDS)
    return (
        Case('control', base),
        Case('duplicate_previous', base[:2] + (base[1],) + base[3:],
             ('label_order', 'picture_order', 'label_sync', 'picture_sync')),
        Case('skip_middle', base[:2] + base[3:],
             ('video_timing', 'label_order', 'picture_order', 'label_sync', 'picture_sync')),
        Case('stale_picture_fresh_label', base[:2] + ((2, 1),) + base[3:],
             ('picture_order', 'picture_sync')),
        Case('swapped_frames', base[:2] + (base[3], base[2]) + base[4:],
             ('label_order', 'picture_order', 'label_sync', 'picture_sync')),
        Case('video_timestamp_slip', base, ('video_timing', 'label_sync', 'picture_sync'),
             video_delay=True),
        Case('audio_payload_lag', base, ('pcm_waveform', 'label_sync', 'picture_sync'),
             audio_shift=SHIFT_AUDIO),
    )


def field(blob, at):
    return struct.unpack_from('>I', blob, at)[0]


def child(blob, parent, *kinds):
    return one(boxes(blob, parent.body, parent.end), *kinds)


def full_table(blob, box, shape):
    body = blob[box.body:box.end]
    assert len(body) >= 8 and field(body, 0) == 0
    count, width = field(body, 4), struct.calcsize(shape)
    assert 0 < count <= TABLE_LIMIT and len(body) == 8 + count * width
    return list(struct.iter_unpack(shape, body[8:]))


@dataclass
class Track:
    kind: str
    codec: str
    timescale: int
    duration: int
    slots: list
    ticks: list
    starts: list

    def payload(self, blob):
        return b''.join(blob[pos:pos + length] for pos, length in self.slots)


class NonIncreasingTime(ValueError):
    """This fixture requires a strictly increasing decode timeline."""


def expand_ticks(stts, count):
    assert sum(n for n, _ in stts) == count and all(n for n, _ in stts)
    if any(delta == 0 for _, delta in stts):
        raise NonIncreasingTime('zero-duration sample')
    return [delta for n, delta in stts for delta in repeat(delta, n)]


def read_track(blob, track):
    # This fixture has no edit list, composition offset or reordered frames.
    assert not any(b.kind == 'edts' for b in boxes(blob, track.body, track.end))
    mdia = child(blob, track, 'mdia')
    mdhd, hdlr = (child(blob, mdia, key) for key in ('mdhd', 'hdlr'))
    assert mdhd.end - mdhd.body >= 24 and blob[mdhd.body] == 0
    timescale, duration = struct.unpack_from('>II', blob, mdhd.body + 12)
    assert hdlr.end - hdlr.body >= 12
    kind = blob[hdlr.body + 8:hdlr.body + 12].decode('ascii')
    stbl = child(blob, child(blob, mdia, 'minf'), 'stbl')
    tables = list(boxes(blob, stbl.body, stbl.end))
    assert not any(b.kind == 'ctts' for b in tables)
    stsd = one(tables, 'stsd')
    assert stsd.end - stsd.body >= 16
    assert (field(blob, stsd.body), field(blob, stsd.body + 4)) == (0, 1)
    entry, = boxes(blob, stsd.body + 8, stsd.end)

    stsz = one(tables, 'stsz')
    assert stsz.end - stsz.body >= 12
    version, fixed, count = struct.unpack_from('>III', blob, stsz.body)
    assert version == 0 and 0 < count <= TABLE_LIMIT
    assert stsz.end - stsz.body == 12 + (0 if fixed else 4 * count)
    sizes = [fixed] * count if fixed else list(struct.unpack_from(f'>{count}I', blob, stsz.body + 12))
    assert all(size > 0 for size in sizes)
    chunks = one(tables, 'stco', 'co64')
    positions = [pos for pos, in full_table(blob, chunks, '>I' if chunks.kind == 'stco' else '>Q')]
    mapping = full_table(blob, one(tables, 'stsc'), '>III')

    stts = full_table(blob, one(tables, 'stts'), '>II')
    ticks = expand_ticks(stts, count)
    assert sum(ticks) == duration and timescale > 0
    ranges = list(zip(offsets(sizes, positions, mapping), sizes))
    return Track(kind, entry.kind, timescale, duration, ranges, ticks,
                 [0, *accumulate(ticks[:-1])])


def require_mdat_coverage(media, spans):
    """Neither track may point into headers, overlap or leave a hole."""
    cursor = media.body
    for pos, size in sorted(spans):
        assert cursor == pos and 0 < size <= media.end - pos
        cursor += size
    assert cursor == media.end


class DurationMismatch(ValueError):
    """Container header duration disagrees with the sample timeline."""


def movie_clock(blob, moov, track_boxes, tracks):
    # Version 0, no edits. FFmpeg rounds this fixture's tkhd *up* in movie
    # ticks. Never require audio and video to have identical running times.
    mvhd = child(blob, moov, 'mvhd')
    assert mvhd.end - mvhd.body >= 20 and blob[mvhd.body] == 0
    scale, length = struct.unpack_from('>II', blob, mvhd.body + 12)
    assert scale > 0
    durations = {}
    for box, track in zip(track_boxes, tracks):
        tkhd = child(blob, box, 'tkhd')
        assert tkhd.end - tkhd.body >= 24 and blob[tkhd.body] == 0
        actual = field(blob, tkhd.body + 20)
        expected = (track.duration * scale + track.timescale - 1) // track.timescale
        if actual != expected:
            raise DurationMismatch('tkhd.' + track.kind)
        durations[track.kind] = actual
    if length != max(durations.values()):
        raise DurationMismatch('mvhd')
    return dict(timescale=scale, duration=length, tracks=durations)


def parse_movie(blob):
    top = list(boxes(blob))
    assert top[0].kind == 'ftyp' and top[-1].kind == 'moov'
    assert all(b.kind in ('ftyp', 'wide', 'free', 'mdat', 'moov') for b in top)
    moov, media = (one(top, key) for key in ('moov', 'mdat'))
    # Only a single, finalized 32-bit mdat here.
    assert field(blob, media.start) == media.end - media.start and media.body == media.start + 8
    track_boxes = [b for b in boxes(blob, moov.body, moov.end) if b.kind == 'trak']
    tracks = [read_track(blob, b) for b in track_boxes]
    assert len(tracks) == 2 and {t.kind for t in tracks} == {'vide', 'soun'}
    require_mdat_coverage(media, [slot for track in tracks for slot in track.slots])
    return {t.kind: t for t in tracks}, media, movie_clock(blob, moov, track_boxes, tracks)


def packet_readback(track, packets):
    """Match demux packets to table samples; PCM packets may group many samples."""
    index, total = 0, 0
    for packet in packets:
        pts, dts, duration, pos, size = (int(packet[k]) for k in ('pts', 'dts', 'duration', 'pos', 'size'))
        size_left, tick_sum = size, 0
        assert size > 0 and index < len(track.slots) and pts == dts == track.starts[index]
        while size_left:
            assert index < len(track.slots)
            start, length = track.slots[index]
            assert start == pos + size - size_left and 0 < length <= size_left
            size_left -= length
            tick_sum += track.ticks[index]
            index += 1
        assert tick_sum == duration
        total += duration
    assert index == len(track.slots) and total == track.duration
    return dict(count=len(packets), first_pts=int(packets[0]['pts']),
                last_pts=int(packets[-1]['pts']), duration=total)


def execute(cmd):
    return subprocess.run(cmd, check=True, capture_output=True, timeout=30).stdout


def mux(case, directory):
    video, audio = directory / 'input.rgb', directory / 'input.pcm'
    video.write_bytes(b''.join(frame(identity, generation) for identity, generation in case.frames))
    audio.write_bytes(waveform(case.audio_shift))
    path = directory / (case.name + '.MOV')
    timing = (['-vf', rf'settb=expr=1/{VIDEO_CLOCK},setpts=PTS+{SHIFT_VIDEO}*eq(N\,2)',
               '-fps_mode', 'passthrough', '-enc_time_base', f'1:{VIDEO_CLOCK}']
              if case.video_delay else [])
    execute([
        'ffmpeg', '-v', 'error', '-nostdin', '-protocol_whitelist', 'file',
        '-f', 'rawvideo', '-pixel_format', 'rgb24', '-video_size', f'{WIDTH}x{HEIGHT}',
        '-framerate', str(FPS), '-i', str(video), '-protocol_whitelist', 'file',
        '-f', 's16le', '-ar', str(AUDIO_CLOCK), '-ac', '1', '-i', str(audio),
        '-map', '0:v:0', '-map', '1:a:0', *timing, '-c:v', 'rawvideo', '-pix_fmt', 'rgb24',
        '-c:a', 'pcm_s16le', '-video_track_timescale', str(VIDEO_CLOCK), '-use_editlist', '0',
        '-f', 'mov', str(path),
    ])
    return path


def demux(path, tracks):
    response = execute([
        'ffprobe', '-v', 'error', '-protocol_whitelist', 'file', '-show_entries',
        'stream=index,codec_type,codec_tag_string,time_base,nb_frames,duration_ts,'
        'width,height,pix_fmt,sample_rate,channels,bits_per_sample:'
        'packet=stream_index,pts,dts,duration,pos,size', '-of', 'json', str(path),
    ])
    listing, summaries = json.loads(response), {}
    assert len(listing['streams']) == 2
    for stream in listing['streams']:
        kind = {'video': 'vide', 'audio': 'soun'}[stream['codec_type']]
        track = tracks[kind]
        assert stream['codec_tag_string'] == track.codec
        if kind == 'vide':
            assert (stream['width'], stream['height'], stream['pix_fmt']) == (WIDTH, HEIGHT, 'rgb24')
        else:
            assert (int(stream['sample_rate']), stream['channels'], stream['bits_per_sample']) == (
                AUDIO_CLOCK, 1, 16)
        assert Fraction(stream['time_base']) == Fraction(1, track.timescale)
        assert int(stream['nb_frames']) == len(track.slots)
        assert int(stream['duration_ts']) == track.duration
        packets = [packet for packet in listing['packets'] if packet['stream_index'] == stream['index']]
        summaries[kind] = packet_readback(track, packets)
    assert sum(row['count'] for row in summaries.values()) == len(listing['packets'])
    return summaries


def decode(path):
    command = ['ffmpeg', '-v', 'error', '-xerror', '-nostdin', '-protocol_whitelist', 'file',
               '-i', str(path)]
    rgb = execute(command + ['-map', '0:v:0', '-vsync', '0', '-pix_fmt', 'rgb24',
                             '-c:v', 'rawvideo', '-f', 'rawvideo', 'pipe:1'])
    pcm = execute(command + ['-map', '0:a:0', '-c:a', 'pcm_s16le', '-f', 's16le', 'pipe:1'])
    return rgb, pcm


def observe(path):
    blob = path.read_bytes()
    tracks, mdat, clock = parse_movie(blob)
    packets = demux(path, tracks)
    video, audio = tracks['vide'], tracks['soun']
    assert (video.codec, audio.codec, video.timescale, audio.timescale) == (
        'raw ', 'sowt', VIDEO_CLOCK, AUDIO_CLOCK)
    assert all(length == FRAME_BYTES for _, length in video.slots)
    assert all(length == 2 for _, length in audio.slots)
    rgb, pcm = decode(path)
    assert rgb == video.payload(blob) and pcm == audio.payload(blob)
    frames = [rgb[pos:pos + FRAME_BYTES] for pos in range(0, len(rgb), FRAME_BYTES)]
    labels, generations = [label_id(item) for item in frames], [picture_id(item) for item in frames]
    markers = marker_witness(pcm)
    label_phase = phase_offsets(labels, video.starts, markers)
    picture_phase = phase_offsets(generations, video.starts, markers)
    marker_ids = [identity for identity, _ in markers]
    expected_ids = list(IDS)

    checks = dict(
        container='PASS', demux_samples='PASS', decoded_bytes_agree='PASS',
        video_timing='PASS' if video.ticks == [TICK] * len(IDS) else 'FAIL',
        audio_timing='PASS' if audio.ticks == [1] * AUDIO_COUNT else 'FAIL',
        label_order='PASS' if labels == expected_ids else 'FAIL',
        picture_order='PASS' if generations == expected_ids else 'FAIL',
        pcm_codes='PASS' if marker_ids == expected_ids else 'FAIL',
        pcm_waveform='PASS' if pcm == waveform() else 'FAIL',
        label_sync='PASS' if marker_ids == expected_ids and label_phase == [0] * len(IDS) else 'FAIL',
        picture_sync='PASS' if marker_ids == expected_ids and picture_phase == [0] * len(IDS) else 'FAIL',
    )
    return dict(
        complete='PASS' if all(check == 'PASS' for check in checks.values()) else 'FAIL',
        checks=checks, movie_clock=clock, file_sha256=digest(blob), mdat=[mdat.body, mdat.end],
        video=dict(packets=packets['vide'], timescale=video.timescale,
                   pts=video.starts, dts=video.starts, durations=video.ticks,
                   label_ids=labels, picture_ids=generations, decoded=len(frames),
                   picture_sha256=[digest(item[LABEL_BYTES:]) for item in frames]),
        audio=dict(packets=packets['soun'], timescale=audio.timescale, decoded_samples=len(pcm) // 2,
                   pcm_sha256=digest(pcm), markers=markers, offsets_by_label=label_phase,
                   offsets_by_picture=picture_phase),
    )


def header_controls(blob):
    """Single-field negatives: no sample, track table or decoded byte changes."""
    moov = one(boxes(blob), 'moov')
    fields = {'mvhd': child(blob, moov, 'mvhd').body + 16}
    for box in boxes(blob, moov.body, moov.end):
        if box.kind == 'trak':
            kind = read_track(blob, box).kind
            fields['tkhd.' + kind] = child(blob, box, 'tkhd').body + 20
    assert set(fields) == {'mvhd', 'tkhd.vide', 'tkhd.soun'}
    failures = {}
    for name, pos in fields.items():
        bad = blob[:pos] + struct.pack('>I', 1_000_000) + blob[pos + 4:]
        try:
            parse_movie(bad)
        except DurationMismatch as exc:
            assert str(exc) == name
            failures[name] = dict(before=field(blob, pos), after=field(bad, pos), accepted=False)
        else:
            raise AssertionError(f'accepted incorrect {name} duration')
    return failures


def collide_timestamps(source):
    """Keep every media byte and total duration; give pictures 1 and 2 the same time."""
    blob = source.read_bytes()
    moov = one(boxes(blob), 'moov')
    video, = (box for box in boxes(blob, moov.body, moov.end)
              if box.kind == 'trak' and read_track(blob, box).kind == 'vide')
    stbl = child(blob, child(blob, child(blob, video, 'mdia'), 'minf'), 'stbl')
    stts = child(blob, stbl, 'stts')
    assert full_table(blob, stts, '>II') == [(1, 1000), (1, 1250), (1, 750), (3, 1000)]
    pos = stts.body + 8 + 8
    changed = blob[:pos] + struct.pack('>IIII', 1, 0, 1, 2000) + blob[pos + 16:]
    path = source.with_name('timestamp_collision.MOV')
    path.write_bytes(changed)
    try:
        parse_movie(changed)
    except NonIncreasingTime:
        pass
    else:
        raise AssertionError('duplicate timestamp escaped the table check')
    packets = json.loads(execute([
        'ffprobe', '-v', 'error', '-protocol_whitelist', 'file', '-select_streams', 'v',
        '-show_entries', 'packet=pts,dts', '-of', 'json', str(path),
    ]))['packets']
    pts = [int(p['pts']) for p in packets]
    assert pts == [int(p['dts']) for p in packets] == [0, 1000, 1000, 3000, 4000, 5000]
    rgb, pcm = decode(path)
    assert rgb == b''.join(frame(i, i) for i in IDS) and pcm == waveform()
    return dict(complete='FAIL', reason='non-increasing stts', pts=pts, dts=pts,
                decoded=len(rgb) // FRAME_BYTES, decoded_samples=len(pcm) // 2,
                original_content=True, file_sha256=digest(changed))


def replay():
    results = {}
    with TemporaryDirectory() as temporary:
        for case in fixture_cases():
            path = mux(case, Path(temporary))
            result = observe(path)
            if case.name == 'control':
                headers = header_controls(path.read_bytes())
            if case.video_delay:
                collision = collide_timestamps(path)
            observed = tuple(name for name, state in result['checks'].items() if state == 'FAIL')
            if observed != case.rejected:
                raise AssertionError(f'{case.name}: rejected {observed}; expected {case.rejected}')
            result['expected_rejection'] = list(case.rejected)
            results[case.name] = result

    # Assert the magnitudes, not just classifications.
    slip = results['video_timestamp_slip']['video']
    assert slip['pts'] == [0, 1000, 2250, 3000, 4000, 5000]
    assert slip['durations'] == [1000, 1250, 750, 1000, 1000, 1000]
    audio = results['audio_payload_lag']['audio']
    assert audio['offsets_by_label'] == audio['offsets_by_picture'] == [SHIFT_AUDIO] * len(IDS)
    stale = results['stale_picture_fresh_label']
    assert stale['video']['label_ids'][2] == 2 and stale['video']['picture_ids'][2] == 1
    assert stale['audio']['offsets_by_label'] == [0] * len(IDS)
    for name in ('duplicate_previous', 'stale_picture_fresh_label', 'swapped_frames',
                 'video_timestamp_slip', 'audio_payload_lag'):
        assert results[name]['video']['packets']['duration'] == len(IDS) * TICK
        assert results[name]['video']['decoded'] == len(IDS)
    assert all(row['audio']['decoded_samples'] == AUDIO_COUNT for row in results.values())
    return dict(scope='host synthetic only: RGB24 MOV + signed LE PCM; no Nikon code', status='PASS',
                width=WIDTH, height=HEIGHT, fps=FPS, pulse_offset=PULSE_AT, cases=results,
                timestamp_collision=collision, header_controls=headers)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trace', action='store_true', help='print observations as JSON')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with assertions enabled')
    missing = [exe for exe in ('ffmpeg', 'ffprobe') if shutil.which(exe) is None]
    if missing:
        raise SystemExit('BLOCKED: missing ' + ', '.join(missing))
    try:
        result = replay()
    except subprocess.TimeoutExpired:
        raise SystemExit('BLOCKED: media tool timed out') from None
    except subprocess.CalledProcessError as error:
        raise SystemExit(f'FAIL: {error.cmd[0]} returned {error.returncode}') from None
    if args.trace:
        print(json.dumps(result, indent=2))
    else:
        print('PASS: 1 valid MOV, 6 structurally consistent negatives and 1 time collision; 3 header checks; host only')


if __name__ == '__main__':
    main()
