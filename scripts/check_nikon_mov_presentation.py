"""Audit video presentation in a hash-pinned Nikon guest MOV, offline.

Narrow scope: the reviewed model AVC format, a single video track and at
most one rate-1 media edit. Missing CTTS coverage is never a recorded zero.
"""

import argparse
from fractions import Fraction
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import subprocess
from tempfile import NamedTemporaryFile

from verify_movie_file import boxes, offsets, one
from w8_recorded_mov import AVCC, _child, _nal_parts, _rows, _slice


def optional(items, kind):
    matches = [item for item in items if item.kind == kind]
    assert len(matches) <= 1, f'duplicate {kind}'
    return matches[0] if matches else None


def clock(data, box):
    version, = struct.unpack_from('>I', data, box.body)
    layouts = {0: (12, '>II'), 0x01000000: (20, '>IQ')}
    assert version in layouts, f'unsupported {box.kind} version/flags'
    start, fmt = layouts[version]
    assert box.body + start + struct.calcsize(fmt) <= box.end, f'truncated {box.kind}'
    scale, length = struct.unpack_from(fmt, data, box.body + start)
    assert scale > 0, f'zero {box.kind} timescale'
    return scale, length


def composition(data, tables, count):
    ctts = optional(tables, 'ctts')
    if ctts is None:
        return dict(coverage='absent', version=None, rows=[], assigned=0,
                    explicit_zero=0, nonzero=0, unassigned=count, zero_count_rows=0), [None] * count
    version = data[ctts.body]
    rows = _rows(data, ctts, 'Ii' if version == 1 else 'II', versions=(0, 0x01000000))
    assigned = sum(n for n, _ in rows)
    assert assigned <= count, 'CTTS assigns more samples than stsz'
    explicit_zero = sum(n for n, offset in rows if offset == 0)
    assigned_offsets = [offset for n, offset in rows for _ in range(n)]
    summary = dict(coverage='complete' if assigned == count else 'partial', version=version,
                   rows=rows, assigned=assigned, explicit_zero=explicit_zero,
                   nonzero=assigned - explicit_zero, unassigned=count - assigned,
                   zero_count_rows=sum(n == 0 for n, _ in rows))
    return summary, assigned_offsets + [None] * (count - assigned)


def edit_interval(data, trak, movie_scale, media_scale, duration):
    edts = optional(list(boxes(data, trak.body, trak.end)), 'edts')
    if edts is None:
        return dict(version=None, rows=[], start=0, end=str(duration)), Fraction(duration)
    elst = _child(data, edts, 'elst')
    version = data[elst.body]
    rows = _rows(data, elst, 'Qqhh' if version == 1 else 'Iihh', versions=(0, 0x01000000))
    assert len(rows) == 1, 'only a single media edit is supported'
    (length, start, rate, fraction), = rows
    assert length > 0 and start >= 0 and (rate, fraction) == (1, 0), 'unsupported media edit'
    end = start + Fraction(length * media_scale, movie_scale)
    return dict(version=version, rows=rows, start=start, end=str(end)), end


def sample_extents(data, tables, mdat):
    stsz = one(tables, 'stsz')
    assert stsz.end - stsz.body >= 12, 'truncated stsz'
    version, fixed, count = struct.unpack_from('>III', data, stsz.body)
    assert version == 0 and 0 < count <= mdat.end - mdat.body
    payload = data[stsz.body + 12:stsz.end]
    assert len(payload) == (0 if fixed else 4 * count)
    sizes = [fixed] * count if fixed else struct.unpack(f'>{count}I', payload)
    stco = one(tables, 'stco', 'co64')
    chunks = [pos for pos, in _rows(data, stco, 'I' if stco.kind == 'stco' else 'Q')]
    stsc = _rows(data, one(tables, 'stsc'), 'III')
    starts = offsets(sizes, chunks, stsc)
    previous = mdat.body
    for pos, size in zip(starts, sizes):
        assert previous <= pos < pos + size <= mdat.end, 'invalid video sample extent'
        previous = pos + size
    return list(zip(starts, sizes))


def tick_fields(dts, raw_offset, ctts_absent, start, end):
    # Where storage is incomplete, separately test the zero-extension
    # interpretation against ffprobe and keep strict PTS unknown.
    compatible_pts = dts + (raw_offset if raw_offset is not None else 0)
    known = ctts_absent or raw_offset is not None
    return dict(dts=dts, pts=compatible_pts if known else None, offset=raw_offset,
                edited_dts=dts - start, edited_pts=compatible_pts - start if known else None,
                presented=start <= compatible_pts < end if known else None,
                zero_extended_pts=compatible_pts, zero_extended_edited_pts=compatible_pts - start,
                zero_extended_presented=start <= compatible_pts < end)


def orders(samples, *, pts, presented=None):
    rows = [s for s in samples if presented is None or s[presented]]
    poc_order = [s['index'] for s in sorted(rows, key=lambda s: (s['idr_index'], s['poc']))]
    if any(s[pts] is None for s in rows):
        return dict(poc=poc_order, container=None, same_order=None, equal_pts=None)
    # Stable decode-index tie break is reproducible bookkeeping, not a
    # conclusion about the order a player chooses for equal timestamps.
    container = sorted(rows, key=lambda s: s[pts])
    tied = [b['index'] for a, b in zip(container, container[1:]) if a[pts] == b[pts]]
    order = [s['index'] for s in container]
    return dict(poc=poc_order, container=order, same_order=order == poc_order if not tied else None,
                equal_pts=tied)


def inspect(data):
    top = list(boxes(data))
    assert not any(b.kind == 'moof' for b in top), 'fragmented MOV not supported'
    moov, mdat = one(top, 'moov'), one(top, 'mdat')
    movie_scale, movie_duration = clock(data, _child(data, moov, 'mvhd'))
    video_tracks = []
    for track in (b for b in boxes(data, moov.body, moov.end) if b.kind == 'trak'):
        mdia = _child(data, track, 'mdia')
        hdlr = _child(data, mdia, 'hdlr')
        assert hdlr.end >= hdlr.body + 12
        if data[hdlr.body + 8:hdlr.body + 12] == b'vide':
            video_tracks.append((track, mdia))
    assert len(video_tracks) == 1, 'expected one video track'
    track, mdia = video_tracks[0]
    scale, length = clock(data, _child(data, mdia, 'mdhd'))
    table = _child(data, _child(data, mdia, 'minf'), 'stbl')
    tables = list(boxes(data, table.body, table.end))
    stsd = one(tables, 'stsd')
    assert struct.unpack_from('>II', data, stsd.body) == (0, 1)
    entry = _child(data, stsd, 'avc1', skip=8)
    width, height = struct.unpack_from('>HH', data, entry.body + 24)
    avcc = _child(data, entry, 'avcC', skip=78)
    assert data[avcc.body:avcc.end] == AVCC and (width, height) == (1920, 1080), 'unsupported AVC config'

    extents = sample_extents(data, tables, mdat)
    stts = _rows(data, one(tables, 'stts'), 'II')
    assert sum(n for n, _ in stts) == len(extents) and all(n and ticks for n, ticks in stts)
    durations = [ticks for n, ticks in stts for _ in range(n)]
    assert sum(durations) == length, 'stts/mdhd mismatch'
    ctts, assigned = composition(data, tables, len(extents))
    elst, end = edit_interval(data, track, movie_scale, scale, length)
    stss = optional(tables, 'stss')
    sync = [i for i, in _rows(data, stss, 'I')] if stss else list(range(1, len(extents) + 1))

    samples, idrs = [], []
    dts = 0
    for i, ((pos, size), ticks, offset) in enumerate(zip(extents, durations, assigned), 1):
        packet = data[pos:pos + size]
        nals = list(_nal_parts(packet))
        assert len(nals) == 2 and nals[0] == b'\x09\xf0', 'unexpected access unit'
        props, pixels = _slice(nals[1], width, height)
        idr = pixels is not None
        if idr:
            idrs.append(i)
        assert idrs, 'non-IDR before first IDR'
        # AVCC pins frame-only POC type 0, 8-bit LSB and no bottom delta.
        # _slice verifies IDR (ref, POC 0) and all-skip P (non-reference).
        # Thus previous reference POC is 0 for each P, even after other P.
        # Reject half-range-or-larger values rather than extend this model.
        assert 0 <= props['poc'] <= 128, 'POC outside supported half range'
        samples.append(dict(index=i, pos=pos, size=size, duration=ticks,
                            sha256=sha256(packet).hexdigest(),
                            nal_types=[nal[0] & 31 for nal in nals], idr=idr, idr_index=idrs[-1],
                            **props, **tick_fields(dts, offset, ctts['coverage'] == 'absent', elst['start'], end)))
        dts += ticks
    assert sync == idrs, 'stss/IDR mismatch'
    assert len({(s['idr_index'], s['poc']) for s in samples}) == len(samples), 'ambiguous POC'
    complete = all(s['presented'] is not None for s in samples)
    return dict(sha256=sha256(data).hexdigest(), bytes=len(data), width=width, height=height,
                avcC=AVCC.hex(), movie_timescale=movie_scale, movie_duration=movie_duration,
                timescale=scale, media_duration=length, stts=stts, ctts=ctts, elst=elst,
                sync=sync, samples=samples,
                strict_order=orders(samples, pts='pts'),
                strict_edited_order=orders(samples, pts='edited_pts', presented='presented') if complete else None,
                zero_extended_order=orders(samples, pts='zero_extended_pts'),
                zero_extended_edited_order=orders(samples, pts='zero_extended_edited_pts',
                                                  presented='zero_extended_presented'))


def crosscheck(report, video, ignore_edits):
    stream, = report['streams']
    assert stream['codec_name'] == 'h264'
    assert Fraction(stream['time_base']) == Fraction(1, video['timescale'])
    samples = video['samples']
    by_pos = {s['pos']: s for s in samples}
    items = report['packets_and_frames']
    packets, frames = [], []
    expectation = video['zero_extended_order' if ignore_edits else 'zero_extended_edited_order']
    shown = set(expectation['container'])
    tail = expectation['container'][-1] if shown else None
    seen = set()
    for packet in (item for item in items if item['type'] == 'packet'):
        s = by_pos[int(packet['pos'])]
        assert not packets or packets[-1]['index'] < s['index'], 'ffprobe packet order'
        assert (int(packet['size']), packet['data_hash'].lower()) == (s['size'], 'sha256:' + s['sha256'])
        pts = s['zero_extended_pts' if ignore_edits else 'zero_extended_edited_pts']
        dts = s['dts' if ignore_edits else 'edited_dts']
        assert (int(packet['pts']), int(packet['dts'])) == (pts, dts), ('ffprobe packet timestamps', s['index'])
        discard = 'D' in packet['flags']
        assert discard == (s['index'] not in shown), ('ffprobe discard', s['index'])
        assert ('K' in packet['flags']) == s['idr']
        duration = int(packet['duration'])
        if duration != s['duration']:
            edit_tail = Fraction(video['elst']['end']) - s['zero_extended_pts']
            assert not ignore_edits and s['index'] == tail and duration == edit_tail, ('ffprobe duration', s['index'])
        seen.add(s['index'])
        packets.append(dict(index=s['index'], pos=int(packet['pos']), size=int(packet['size']),
                            data_hash=packet['data_hash'], flags=packet['flags'],
                            pts=int(packet['pts']), dts=int(packet['dts']), duration=duration,
                            stts_duration=s['duration'], discard=discard))
    assert seen == {s["index"] for s in samples}, "ffprobe packet coverage including edits"
    for frame in (item for item in items if item['type'] == 'frame'):
        s = by_pos[int(frame['pkt_pos'])]
        assert s['index'] in shown and frame['pict_type'] == ('I' if s['idr'] else 'P')
        assert bool(frame['key_frame']) == s['idr']
        frames.append(dict(index=s['index'], pos=int(frame['pkt_pos']),
                           pict_type=frame['pict_type'], **{k: int(frame[k]) for k in
                           ('pts', 'pkt_pts', 'best_effort_timestamp') if k in frame}))
    frame_order = [f['index'] for f in frames]
    assert len(frame_order) == len(shown) and set(frame_order) == shown, 'ffprobe decoded sample coverage'
    frame_pts_differences, best_effort_differences = [], []
    missing = [f['index'] for f in frames if 'pts' not in f and 'pkt_pts' not in f]
    for frame in frames:
        s = samples[frame['index'] - 1]
        expected = s['zero_extended_pts' if ignore_edits else 'zero_extended_edited_pts']
        for field in ('pts', 'pkt_pts', 'best_effort_timestamp'):
            if field in frame and frame[field] != expected:
                target = best_effort_differences if field == 'best_effort_timestamp' else frame_pts_differences
                target.append(dict(index=s['index'], field=field, container_pts=expected, observed=frame[field]))
    return dict(packets=packets, frames=frames, frame_order=frame_order,
                frame_pts_differences=frame_pts_differences, best_effort_differences=best_effort_differences,
                clock_counts={field: sum(field in f for f in frames)
                              for field in ('pts', 'pkt_pts', 'best_effort_timestamp')},
                both_pts=sum('pts' in f and 'pkt_pts' in f for f in frames),
                frame_pts_missing=missing, frame_pts_checked=len(frames)-len(missing),
                frame_order_matches_poc=frame_order == expectation['poc'],
                frame_order_matches_container=(frame_order == expectation['container']
                                               if not expectation['equal_pts'] else None))


def verdict(run):
    # A pass concerns agreement with the demuxer interpretation, never
    # completeness of the stored CTTS or the eventual display order.
    failures, blocked = [], []
    if not run['frame_order_matches_poc']:
        failures.append('decoded order differs from POC')
    if run['frame_order_matches_container'] is False:
        failures.append('decoded order differs from projected PTS')
    if run['frame_order_matches_container'] is None:
        blocked.append('ambiguous PTS order')
    if run['frame_pts_differences']:
        failures.append('decoded timestamps differ from projected PTS')
    if run['frame_pts_missing'] or not run['frame_pts_checked']:
        blocked.append('incomplete decoded PTS coverage')
    status = 'FAIL' if failures else ('BLOCKED' if blocked else 'PASS')
    return dict(status=status, failures=failures, blocked=blocked)


def probe(path, video, ignore_edits):
    report = subprocess.run([
        'ffprobe', '-v', 'error', '-protocol_whitelist', 'file', '-f', 'mov',
        '-ignore_editlist', str(int(ignore_edits)), '-select_streams', 'v:0',
        '-show_packets', '-show_frames', '-show_data_hash', 'sha256', '-show_entries',
        'stream=time_base,codec_name:packet=pts,dts,duration,size,pos,flags,data_hash'
        ':frame=pts,pkt_pts,best_effort_timestamp,pkt_pos,key_frame,pict_type',
        '-of', 'json', str(path),
    ], capture_output=True, check=True, text=True, timeout=120)
    assert not report.stderr.strip(), report.stderr.strip()
    return crosscheck(json.loads(report.stdout), video, ignore_edits)


def check_digest(data, expected):
    assert sha256(data).hexdigest() == expected, 'MOV SHA-256 mismatch'


def write_report(destination, result):
    temporary = None
    try:
        with NamedTemporaryFile(mode='w', encoding='utf-8', dir=destination.parent,
                                prefix=destination.name + '.', delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(result, handle, indent=2)
            handle.write('\n')
        # Publish only a complete new report. Never replace a previous run,
        # even if a concurrent invocation selected the same name.
        os.link(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mov', type=Path)
    parser.add_argument('--sha256', required=True, help='expected original MOV SHA-256')
    parser.add_argument('--output', type=Path, required=True, help='new local JSON report path')
    parser.add_argument('--save-disagreement', action='store_true',
                        help='also retain a complete comparison on FAIL or BLOCKED, still exit nonzero')
    args = parser.parse_args()
    if not __debug__:
        parser.exit(1, 'FAIL: Python assertions must be enabled\n')
    path = args.mov.resolve()
    try:
        assert path != args.output.resolve(), 'report would replace the MOV'
        data = path.read_bytes()
        check_digest(data, args.sha256)
        report = inspect(data)
        report['ffprobe_version'] = subprocess.check_output(['ffprobe', '-version'], text=True, timeout=10).splitlines()[0]
        report['ffprobe_ignore_editlist_1'] = probe(path, report, True)
        report['ffprobe_ignore_editlist_0'] = probe(path, report, False)
        check_digest(path.read_bytes(), args.sha256)
        names = ('ffprobe_ignore_editlist_1', 'ffprobe_ignore_editlist_0')
        results = report['demux_comparison'] = {name: verdict(report[name]) for name in names}
        statuses = {v['status'] for v in results.values()}
        overall = 'FAIL' if 'FAIL' in statuses else ('BLOCKED' if 'BLOCKED' in statuses else 'PASS')
        report['comparison_status'] = overall
        if overall != 'PASS':
            if args.save_disagreement:
                write_report(args.output, report)
            reasons = [name + ' ' + reason for name, v in results.items()
                       for reason in v['failures'] + v['blocked']]
            parser.exit(1 if overall == 'FAIL' else 2, overall + ' ' + ', '.join(reasons) + '\n')
        write_report(args.output, report)
    except (AssertionError, ValueError, IndexError, KeyError, struct.error,
            OSError, subprocess.SubprocessError) as error:
        parser.exit(1, f'FAIL: {error or "malformed or unsupported MOV"}\n')
    print(f'PASS {report["sha256"]}: {len(report["samples"])} coded, '
          f'{len(report["ffprobe_ignore_editlist_0"]["frames"])} presented; '
          f'CTTS {report["ctts"]["coverage"]}')


if __name__ == '__main__':
    main()
