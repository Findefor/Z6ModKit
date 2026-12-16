"""Measure container, packet timing and tail identity after modeled movie cuts."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

import check_movie_short_write as short
from verify_movie_file import boxes, idr_pic_id, offsets, one

movie = short.movie
TRACE = movie.TRACE.with_name('safety-movie-integrity.json')
START = b'\0\0\0\1'
TIMESCALE = 30_000
TICK = 1001
DIMENSIONS = (3840, 2160)
GRAY = sha256(b'\x80' * (3840 * 2160 * 3 // 2)).hexdigest()


def digest(data):
    return sha256(data).hexdigest()


def pack_sample(unit):
    """Make the expected length-prefixed sample from the supplied Annex B."""
    parts = unit.split(START)[1:]
    return b''.join(struct.pack('>I', len(nal)) + nal for nal in parts if nal[0] & 31 not in (7, 8))


def sample_identity(data):
    if data is None:
        return dict(status='UNAVAILABLE', bytes=None, sha256=None, idr_id=None)
    try:
        start = 0
        parts = []
        for kind in (9, 5):
            n, = struct.unpack_from('>I', data, start)
            start += 4
            assert 0 < n <= len(data) - start
            nal = data[start:start + n]
            assert nal[0] & 31 == kind
            parts.append(nal)
            start += n
        assert start == len(data)
        return dict(status='PASS', bytes=len(data), sha256=digest(data), idr_id=idr_pic_id(parts[-1]))
    except (AssertionError, struct.error, StopIteration):
        return dict(status='FAIL', bytes=len(data), sha256=digest(data), idr_id=None)


def table_boxes(blob, moov):
    parent = moov
    for name in ('trak', 'mdia', 'minf', 'stbl'):
        parent = one(boxes(blob, parent.body, parent.end), name)
    return list(boxes(blob, parent.body, parent.end))


def u32(blob, at):
    return struct.unpack_from('>I', blob, at)[0]


def declared_ranges(blob, children, count):
    """Do not trust the demuxer to enforce the boundaries of mdat."""
    def rows(box, fmt):
        body = blob[box.body:box.end]
        assert len(body) >= 8 and u32(body, 0) == 0
        length = u32(body, 4)
        width = struct.calcsize(fmt)
        assert length <= count and len(body) == 8 + length * width
        return list(struct.iter_unpack(fmt, body[8:]))

    size = one(children, 'stsz')
    body = blob[size.body:size.end]
    assert len(body) >= 12 and u32(body, 0) == 0 and u32(body, 8) == count
    fixed = u32(body, 4)
    if fixed:
        assert len(body) == 12
        sizes = [fixed] * count
    else:
        assert len(body) == 12 + count * 4
        sizes = [s for s, in struct.iter_unpack('>I', body[12:])]
    chunk_box = one(children, 'stco', 'co64')
    chunks = [p for p, in rows(chunk_box, '>I' if chunk_box.kind == 'stco' else '>Q')]
    mapping = rows(one(children, 'stsc'), '>III')
    return list(zip(offsets(sizes, chunks, mapping), sizes))


def container(blob, expected_count):
    top = []
    top_error = None
    try:
        for box in boxes(blob):
            top.append(box)
    except (AssertionError, struct.error):
        top_error = 'top-box-outside-file'
    kinds = [box.kind for box in top]
    moov = next((box for box in top if box.kind == 'moov'), None)
    if 'mdat' in kinds:
        media_start = one(top, 'mdat').start
    elif top and blob[top[-1].end + 4:top[-1].end + 8] == b'mdat':
        media_start = top[-1].end  # Header present, declared extent out of file.
    else:
        media_start = None
    media_data = media_start + 8 if media_start is not None else None
    size_word = u32(blob, media_start) if media_start is not None else None
    # This fixture uses only 32-bit mdat and expects a finalized, explicit size.
    actual_end = media_start + size_word if size_word else (len(blob) if media_data is not None else None)
    reasons = []
    if top_error:
        reasons.append(top_error)
    if kinds != ['ftyp', 'moov', 'free', 'mdat']:
        reasons.append('unexpected-top-layout')
    if size_word == 0:
        reasons.append('unpatched-mdat-length')

    ranges = None
    if moov is not None:
        try:
            ranges = declared_ranges(blob, table_boxes(blob, moov), expected_count)
        except (AssertionError, struct.error):
            reasons.append('invalid-sample-table')

    extent_ok = None
    if ranges is not None and media_data is not None:
        cursor = media_data
        extent_ok = True
        for position, length in ranges:
            if position != cursor or length <= 0 or position + length > min(actual_end, len(blob)):
                extent_ok = False
                break
            cursor += length
        extent_ok &= cursor == actual_end
        if not extent_ok:
            reasons.append('sample-ranges-do-not-fill-mdat')
    return dict(status='FAIL' if reasons else 'PASS', reasons=reasons, top_boxes=kinds,
                mdat_start=media_start, mdat_payload_start=media_data, declared_mdat_size=size_word,
                mdat_end=actual_end, file_end=len(blob),
                sample_extents=('UNAVAILABLE' if extent_ok is None else 'PASS' if extent_ok else 'FAIL'),
                table_last_sample=list(ranges[-1]) if ranges else None)


def required_media_tools():
    return [tool for tool in ('ffmpeg', 'ffprobe') if shutil.which(tool) is None]


def invoke(command, **kwargs):
    return subprocess.run(command, capture_output=True, check=False, timeout=60, **kwargs)


def probe(path):
    process = invoke([
        'ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
        'stream=nb_frames,duration_ts,time_base:packet=pts,dts,duration,pos,size', '-of', 'json',
        str(path),
    ])
    if process.returncode:
        reason = 'no-moov' if b'moov atom not found' in process.stderr else 'probe-error'
        return dict(status='FAIL', reason=reason), None
    result = json.loads(process.stdout)
    stream, = result['streams']
    rows = [{field: int(packet[field]) if packet.get(field) not in (None, 'N/A') else None
             for field in ('pts', 'dts', 'duration', 'pos', 'size')} for packet in result.get('packets', [])]
    return dict(status='PASS', declared_frames=int(stream['nb_frames']),
                declared_duration=int(stream['duration_ts']), time_base=stream['time_base']), rows


def frame_hashes(path):
    process = invoke([
        'ffmpeg', '-v', 'error', '-nostdin', '-xerror', '-i', str(path), '-map', '0:v:0',
        '-vsync', '0', '-pix_fmt', 'yuv420p', '-f', 'framehash', '-hash', 'sha256', 'pipe:1',
    ])
    if process.returncode:
        diagnostic = process.stderr.lower()
        reason = ('no-moov' if b'moov atom not found' in diagnostic else
                  'invalid-nal' if b'invalid nal unit size' in diagnostic else 'decode-error')
        return dict(status='FAIL', reason=reason), None
    rows = [line.split(',')[-1].strip() for line in process.stdout.decode().splitlines()
            if line and not line.startswith('#')]
    assert all(len(value) == 64 for value in rows)
    return dict(status='PASS'), rows


def packet_evidence(packets, blob, wanted):
    if packets is None:
        return (dict(count=None, timing='UNAVAILABLE', prefix_timing='UNAVAILABLE', last=None,
                     first_timing_mismatch=None), dict(status='UNAVAILABLE', ids=None, last_seen=None))
    scores, ids = [], []
    last = None
    for i, row in enumerate(packets):
        start, length = row['pos'], row['size']
        block = blob[start:start + length] if start is not None and length is not None else None
        last = sample_identity(block)
        scores.append((row['pts'], row['dts'], row['duration']) == (i * TICK, i * TICK, TICK))
        ids.append(wanted.get(last['sha256']) if last['status'] == 'PASS' else None)
    count_ok = len(packets) == len(wanted)
    mismatch = next((i + 1 for i, match in enumerate(scores) if not match), None)
    return (
        dict(count=len(packets), timing='PASS' if count_ok and all(scores) else 'FAIL',
             prefix_timing='PASS' if all(scores) else 'FAIL', first_timing_mismatch=mismatch,
             last=packets[-1] if packets else None),
        dict(status='PASS' if count_ok and ids == list(range(len(wanted))) else 'FAIL',
             ids=ids, last_seen=last),
    )


def measure(path, expected, *, media_offset, samples):
    blob = path.read_bytes()
    geometry = container(blob, len(expected))
    demux, packets = probe(path)
    packet_details, identity = packet_evidence(packets, blob, expected)
    if packets is not None:
        duration_ok = (demux['time_base'] == f'1/{TIMESCALE}' and
                       demux['declared_frames'] == len(expected) and
                       demux['declared_duration'] == len(expected) * TICK)
        demux['expected_metadata'] = 'PASS' if duration_ok else 'FAIL'
    else:
        demux['expected_metadata'] = 'UNAVAILABLE'

    decoder, hashes = frame_hashes(path)
    decode_matches = (len(hashes) == len(expected) and all(f == GRAY for f in hashes)
                      if hashes is not None else None)
    decoder.update(count=len(hashes) if hashes is not None else None,
                   last_sha256=hashes[-1] if hashes else None,
                   expected_pictures=('UNAVAILABLE' if hashes is None else
                                      'PASS' if decode_matches else 'FAIL'))

    aligned = short.prefix_evidence(blob[media_offset:], samples)
    # This oracle uses a known fixture offset; it is not a demux or recovery.
    tail_start = media_offset + 8 + sum(s['size'] for s in samples[:-1])
    media_tail = blob[tail_start:tail_start + samples[-1]['size']]
    aligned['expected_tail'] = sample_identity(media_tail if media_tail else None)

    accepted = all(metric == 'PASS' for metric in (
        geometry['status'], demux['expected_metadata'], packet_details['timing'],
        identity['status'], decoder['expected_pictures'],
    ))
    return dict(complete_file='PASS' if accepted else 'FAIL', sha256=digest(blob),
                container=geometry, demux=demux, timing=packet_details, compressed=identity,
                decoded=decoder, known_media_extent=aligned)


def tail_replaced(blob, info):
    previous, tail = info['samples'][-2:]
    assert previous['size'] == tail['size']
    return (blob[:tail['pos']] + blob[previous['pos']:previous['pos'] + previous['size']] +
            blob[tail['pos'] + tail['size']:])


def wrong_stts(blob, _info):
    moov = one(boxes(blob), 'moov')
    stts = one(table_boxes(blob, moov), 'stts')
    assert struct.unpack_from('>4I', blob, stts.body) == (0, 1, 15, TICK)
    at = stts.body + 12
    return blob[:at] + struct.pack('>I', TICK + 1) + blob[at + 4:]


def mdat_beyond_eof(blob, _info):
    at = one(boxes(blob), 'mdat').start
    return blob[:at] + struct.pack('>I', u32(blob, at) + 8) + blob[at + 4:]


def controls(data, units, build, directory):
    baseline = json.loads(movie.TRACE.read_text())[build]
    assert digest(data) == baseline['master_sha256']
    assert digest(b''.join(units)) == baseline['annex_b_sha256']
    info = baseline['runs']['main']['verified_file']
    samples = info['samples']
    wanted = {digest(pack_sample(unit)): i for i, unit in enumerate(units)}
    assert list(wanted) == [s['sha256'] for s in samples]

    cases = {}
    accepted = json.loads(short.TRACE.read_text())[build]['cases']
    for case, cut in short.CUTS.items():
        path = directory / (case + '.MOV')
        adapter = short.ShortWrite(cut)
        with patch.object(short.backend, 'os', adapter):
            run = movie.execute(data, build, units, 'main', path)
        assert adapter.hit == bool(cut)
        state = short.observe(run, cut)
        prefix_written = cut is None or cut[0] == 1
        record = measure(path, wanted, media_offset=movie.ALIGNMENT if prefix_written else 0,
                         samples=samples)
        record['guest'] = {k: state[k] for k in ('admitted', 'writer_error', 'phase10', 'close')}
        assert record['sha256'] == accepted[case]['sha256'], (build, case)
        cases[case] = record
        if cut is None:
            reference = path.read_bytes()
            assert digest(reference) == info['sha256']

    for mutate in (tail_replaced, wrong_stts, mdat_beyond_eof):
        path = directory / (mutate.__name__ + '.MOV')
        path.write_bytes(mutate(reference, info))
        cases[mutate.__name__] = measure(path, wanted, media_offset=movie.ALIGNMENT, samples=samples)
    return cases, pixel_control(reference, units, directory)


def ue(number):
    value = f'{number + 1:b}'
    return '0' * (len(value) - 1) + value


def marker_unit(unit, luma=160):
    """Replace the final 16x16 macroblock with I_PCM luma (default 160), chroma 128."""
    height_in_mbs, width_in_mbs = 135, 240
    # Same last IDR header as vectors(), including idr_pic_id 14 and deblocking off.
    header = ue(0) + ue(2) + ue(0) + '0000' + ue(14) + '00' + ue(0) + ue(1)
    neutral = ue(3) + ue(0) + ue(0) + '1'
    bits = header + neutral * (height_in_mbs * width_in_mbs - 1) + ue(25)
    bits += '0' * (-len(bits) % 8)
    bits += f'{luma:08b}' * 256 + '10000000' * 128 + '10000000'
    rbsp = int(bits, 2).to_bytes(len(bits) // 8, 'big')
    aud, idr = unit.split(START)[1:]
    out = bytearray([idr[0]])
    for byte in rbsp:
        if byte <= 3 and out[-2:] == b'\0\0':
            out.append(3)
        out.append(byte)
    return START + aud + START + bytes(out)


def marker_reference():
    width, height = DIMENSIONS
    pixels = bytearray(b'\x80' * (width * height * 3 // 2))
    for row in range(height - 16, height):
        pixels[(row + 1) * width - 16:(row + 1) * width] = b'\xa0' * 16
    return digest(pixels)


def marked_movie(reference, tail):
    """Host-only derivative. Expand fixed stsz into a list, consuming only free padding."""
    data = bytearray(reference)
    top = list(boxes(data))
    free, mdat = one(top, 'free'), one(top, 'mdat')
    parents = [one(top, 'moov')]
    for name in ('trak', 'mdia', 'minf', 'stbl', 'stsz'):
        parent = parents[-1]
        parents.append(one(boxes(data, parent.body, parent.end), name))
    sizes = parents[-1]
    version, fixed, count = struct.unpack_from('>3I', data, sizes.body)
    assert (version, fixed, count) == (0, 32414, 15)
    assert parents[0].end == free.start and free.end == mdat.start == movie.ALIGNMENT
    growth = 4 * count
    for box in parents:
        struct.pack_into('>I', data, box.start, box.end - box.start + growth)
    struct.pack_into('>I', data, sizes.body + 4, 0)
    extra = struct.pack('>15I', *([fixed] * (count - 1)), len(tail))
    data[sizes.end:free.start + growth] = extra + data[sizes.end:free.start]
    struct.pack_into('>I4s', data, free.start + growth, free.end - free.start - growth, b'free')
    assert len(data) == mdat.end == mdat.body + count * fixed
    data[-fixed:] = tail
    struct.pack_into('>I', data, mdat.start, len(data) - mdat.start)
    return bytes(data)


def pixel_control(reference, units, directory):
    """Two complete, equal-size host MOVs; same last ID, different final 16x16 patch."""
    expected = [GRAY] * (len(units) - 1) + [marker_reference()]
    results = {}
    for name, luma in (('marked_last', 160), ('stale_gray_last', 128)):
        tail = pack_sample(marker_unit(units[-1], luma))
        blob = marked_movie(reference, tail)
        path = directory / (name + '.MOV')
        path.write_bytes(blob)
        geometry = container(blob, len(units))
        demux, packets = probe(path)
        assert geometry['status'] == demux['status'] == 'PASS'
        assert (demux['declared_frames'], demux['declared_duration'], demux['time_base']) == (
            len(units), len(units) * TICK, f'1/{TIMESCALE}')
        assert geometry['table_last_sample'] == [len(blob) - len(tail), len(tail)]
        labels = {digest(pack_sample(unit)): i for i, unit in enumerate(units[:-1])}
        labels[digest(tail)] = len(units) - 1
        timing, identity = packet_evidence(packets, blob, labels)
        assert timing['timing'] == identity['status'] == 'PASS'
        assert identity['last_seen']['idr_id'] == 14
        decoder, frames = frame_hashes(path)
        assert decoder['status'] == 'PASS' and len(frames) == len(expected)
        assert frames[:-1] == expected[:-1]
        results[name] = dict(sha256=digest(blob), bytes=len(blob), container=geometry['status'],
                             timing=timing['timing'], last_packet=timing['last'], ids=identity['ids'],
                             decoded_count=len(frames), last_sample=identity['last_seen'],
                             last_frame_sha256=frames[-1], matches='PASS' if frames == expected else 'FAIL')
    marked, stale = results.values()
    assert marked['matches'] == 'PASS' and stale['matches'] == 'FAIL'
    assert marked['bytes'] == stale['bytes'] and marked['last_packet'] == stale['last_packet']
    assert stale['last_frame_sha256'] == GRAY
    return dict(expected_last_frame_sha256=expected[-1], results=results)


def check_cases(cases):
    control, byte, sample, size, no_prefix = (cases[name] for name in short.CUTS)
    assert control['complete_file'] == 'PASS'
    previous, expected_tail = control['compressed']['ids'][-2:]
    assert [previous, expected_tail] == [13, 14]
    assert control['timing']['last']['pts'] == control['timing']['last']['dts'] == 14 * TICK
    assert control['timing']['last']['duration'] == TICK
    assert byte['timing']['count'] == 15 and byte['compressed']['ids'] == [*range(14), None]
    assert byte['timing']['last']['size'] == control['timing']['last']['size'] - 1
    assert byte['decoded']['status'] == 'FAIL' and byte['decoded']['reason'] == 'invalid-nal'
    assert sample['timing']['count'] == sample['decoded']['count'] == 14
    assert sample['timing']['prefix_timing'] == 'PASS' and sample['compressed']['ids'] == list(range(14))
    for rec in (byte, sample):
        assert rec['container']['declared_mdat_size'] == 0 and rec['container']['sample_extents'] == 'FAIL'
        assert rec['demux']['declared_frames'] == 15 and rec['demux']['declared_duration'] == 15015
        assert rec['known_media_extent']['exact_prefix'] == 14
    for rec in (size, no_prefix):
        assert rec['demux']['reason'] == rec['decoded']['reason'] == 'no-moov'
        assert rec['timing']['count'] is rec['decoded']['count'] is None
        assert rec['known_media_extent']['exact_prefix'] == 15
        assert rec['known_media_extent']['expected_tail'] == control['compressed']['last_seen']

    stale, timing, bounds = (cases[name] for name in ('tail_replaced', 'wrong_stts', 'mdat_beyond_eof'))
    assert stale['compressed']['ids'] == [*range(14), 13]
    assert stale['compressed']['last_seen']['idr_id'] == 13
    assert stale['compressed']['last_seen']['sha256'] != control['compressed']['last_seen']['sha256']
    assert stale['container']['status'] == stale['timing']['timing'] == 'PASS'
    assert timing['container']['status'] == timing['compressed']['status'] == 'PASS'
    assert timing['timing']['timing'] == 'FAIL' and timing['timing']['first_timing_mismatch'] is not None
    assert timing['timing']['last']['pts'] == timing['timing']['last']['dts'] == 14 * (TICK + 1)
    assert timing['timing']['last']['duration'] == TICK - 14
    assert bounds['container']['mdat_end'] == bounds['container']['file_end'] + 8
    assert bounds['container']['reasons'] == [
        'top-box-outside-file', 'unexpected-top-layout', 'sample-ranges-do-not-fill-mdat',
    ]
    assert bounds['compressed']['status'] == bounds['timing']['timing'] == 'PASS'
    for rec in (stale, timing, bounds):
        assert rec['timing']['count'] == rec['decoded']['count'] == 15
        assert rec['decoded']['expected_pictures'] == 'PASS'
    assert all(case['complete_file'] == 'FAIL' for name, case in cases.items() if name != 'control')


def replay(data, build):
    units = movie.vectors()
    with TemporaryDirectory() as temporary:
        cases, pixels = controls(data, units, build, Path(temporary))
    check_cases(cases)
    return dict(build=build, status='PASS', master_sha256=digest(data), load_base=movie.BASE,
                annex_b_sha256=digest(b''.join(units)),
                expected=dict(count=len(units), time_base=f'1/{TIMESCALE}', sample_delta=TICK,
                              last_sample=sample_identity(pack_sample(units[-1])), gray_sha256=GRAY),
                cases=cases, host_pixel_control=pixels)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=movie.SITES)
    parser.add_argument('master', type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--check-trace', action='store_true')
    modes.add_argument('--trace', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with assertions enabled')
    missing = required_media_tools()
    if missing:
        raise SystemExit(f"{args.build} BLOCKED: missing {', '.join(missing)}")
    if not args.master.is_file():
        raise SystemExit(f'{args.build} BLOCKED: missing EG master')
    try:
        data = movie.load_master(args.master, args.build)
    except (OSError, ValueError, ImportError) as error:
        raise SystemExit(f'{args.build} BLOCKED: {error}') from None
    result = replay(data, args.build)
    if args.check_trace and result != json.loads(TRACE.read_text())[args.build]:
        raise SystemExit(f'{args.build} FAIL: inspect --trace before changing the reference')
    if args.trace:
        print(json.dumps(result, indent=2))
    else:
        print(f'{args.build} PASS: five original cut/control runs, three full-count negative MOVs, '
              'separate host MOV pixel marker pair')


if __name__ == '__main__':
    main()
