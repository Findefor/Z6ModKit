"""Audit the 25p guest's final type-4 results separately from MOV presentation."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import subprocess

import check_w8_full_movie as full
from check_w8_pixel_audit import marker
from run_w8_full_movie import MASTERS, PIN, RECORD
from w8_recorded_mov import PPS, SPS, _nv12_hash, _slice, inspect_movie

TRACE = full.TRACE.with_name('avc-w8-finalization.json')
SCHEDULE = {'short': RECORD, 'one': 'v@20,r@25,r@28.04', 'extend': 'v@20,r@25,r@28.12'}
SUITES = {'C1.70': ('short', 'one', 'extend'), 'C1.62': ('short', 'extend')}
# Verified in the master images, not guessed from packet counts.
LAYOUT = {'C1.70': (0xc1d4a928, 0x104a50a5), 'C1.62': (0xc1d47ea8, 0x104a41d5)}


def digest(data):
    return sha256(data).hexdigest()


def codec(rows, raw, log):
    """Bound and decode every result including the ones missing from the MOV."""
    reads = [r.split() for r in log.splitlines() if re.match(r'^PX \d+ read ', r)]
    assert [int(r[3]) for r in reads] == [0, 12, 24, 36, 48]
    assert [int(r[1])-int(reads[0][1]) for r in reads] == [0, 480, 960, 1440, 1920]
    assert len(re.findall(r'^PX \d+ phase 38$', log, re.M)) == 1
    pos = 0
    units, packed, marks, pixels = [], [], [], []
    for i, records in enumerate(rows):
        frame = i % 12
        kinds = [9, 1] if frame else [9, 7, 8, 5]
        assert [x[0] & 255 for x in records] == kinds
        start = pos
        parts = []
        for kind, size, ptr in records:
            assert ptr == rows[0][0][2]+pos and size > 4
            nal = raw[pos:pos+size]
            assert len(nal) == size and nal[:4] == b'\x00\x00\x00\x01' and nal[4] & 31 == kind & 255
            parts.append(nal[4:])
            pos += size
        assert parts[0] == b'\x09\xf0'
        props, planes = _slice(parts[-1], 1920, 1080)
        assert props['poc'] == 2*frame
        if not frame:
            assert parts[1:3] == [SPS, PPS] and props['idr_pic_id'] == i//12
            read = reads[i//12]
            assert read[4] == '0' and read[7:9] == ['0', '0']
            assert read[9:] == [digest(planes[0]), _nv12_hash(planes)]
            picture = digest(b''.join(planes))
            marks.append(marker([planes[0][525*1920+260+200*j] for j in range(8)]))
        else:
            assert planes is None
        pixels.append(picture)
        units.append(raw[start:pos])
        # Only the AUD and VCL survive as length-prefixed NALs.
        packed.append(b''.join(struct.pack('>I', len(s))+s for s in (parts[0], parts[-1])))
    assert pos == len(raw) and len(marks) == len(reads)
    output = subprocess.check_output([
        'ffmpeg', '-v', 'error', '-xerror', '-f', 'h264', '-i', 'pipe:0', '-vsync', '0',
        '-threads', '1', '-pix_fmt', 'yuv420p', '-f', 'framehash', '-hash', 'sha256', 'pipe:1'
    ], input=raw)
    assert [r.split(',')[-1].strip() for r in output.decode().splitlines() if not r.startswith('#')] == pixels
    return units, packed, marks, reads[-1]


def pipeline(events, build, rows, packed):
    """Require the same descriptors in publication, enqueue and submission order."""
    def seen(tag):
        return [r[1:] for r in events if r[0] == tag]

    def pos(tag):
        i, = [i for i, r in enumerate(events) if r[0] == tag]
        return i

    assert not seen('probe_error')
    assert seen('admit') == [[1, 0]] and seen('start') == [[1]]
    assert pos('admit') < pos('start') < pos('stop') < pos('tail') < pos('return')
    stage, lr = LAYOUT[build]
    assert seen('stage') == [[stage + i%12*196, 196, r] for i, r in enumerate(rows)]
    assert seen('threshold') == [[i%12+1, 12, i%12+1] for i in range(len(rows))]
    ordered = [r[0] for r in events if r[0] in ('result', 'stage', 'threshold')]
    assert ordered == ['result', 'stage', 'threshold']*len(rows)
    before = sum(r[0] == 'threshold' for r in events[:pos('stop')])
    assert seen('stop') == [[0, before % 12]]
    assert 36 <= before < 48 and 49 <= len(rows) < 60
    n = len(rows)-48
    assert seen('tail') == [[n, n, lr]]
    assert all(r[0] != 'result' for r in events[pos('tail'):])
    assert not any(r[0] in ('result', 'stage', 'threshold') for r in events[:pos('start')])
    assert [r for r in seen('signal') if r[0] in (7, 8)] == [[7, n], [8, n]]
    final_signal = events.index(['signal', 7, n])
    assert not any(r[0] == 'threshold' for r in events[final_signal:])
    rounded = seen('rounded')
    assert rounded == ([[3*(n//3)]] if n >= 3 else [])
    groups = [len(members) for header, members in seen('notice')]
    tail = events[pos('stop'):pos('fs_close')]
    order = [r[0] if r[0] != 'signal' else r[1] for r in tail
             if r[0] in ('notice', 'tail', 'rounded', 'return') or r[0] == 'signal' and r[1] in (7, 8)]
    assert order == ['notice', 7, 8, 'tail'] + (['rounded', 'notice'] if rounded else []) + ['return']
    ack, = [i for i, r in enumerate(events) if r[:2] == ['other', 0x420c0001]]
    assert pos('return') < ack < pos('fs_close')
    assert all(r[0] != 'notice' for r in events[ack:])
    residual, = seen('return')[0]
    assert events[ack][2] == residual
    spans = [[r[0][2], sum(nal[1] for nal in r), 0, 0] for r in rows]
    writers, requests = seen('writer'), seen('request')
    assert seen('accepted') == seen('queued') == [[1]]*len(groups)
    assert seen('file') == [[0]]*len(groups)
    assert len(writers) == len(requests) == len(groups)
    assert [r[0] for r in events if r[0] in ('notice', 'accepted', 'writer', 'queued')] == [
        'notice', 'accepted', 'writer', 'queued']*len(groups)
    # Producer and consumer tasks can interleave; check causality by group.
    steps = ('notice', 'accepted', 'writer', 'queued', 'request', 'file', 'container', 'stored')
    index = {name: [i for i, r in enumerate(events) if r[0] == name] for name in steps}
    assert [r[0] for r in events if r[0] in ('container', 'stored')] == ['container', 'stored']*sum(groups)
    if rounded:
        assert index['accepted'][-1] < pos('return') < ack < index['writer'][-1]
    start = 0
    for i, ((status, charge), members) in enumerate(seen('notice')):
        stop = start+len(members)
        ready = sum(e[0] == 'threshold' for e in events[:index['notice'][i]])
        assert ready == (stop if i < 4 else len(rows))
        chain = [index[k][i] for k in steps[:6]] + [index['container'][start], index['stored'][stop-1]]
        assert chain == sorted(chain)
        assert status == 1 and members == spans[start:stop] and charge > sum(r[1] for r in members)
        assert writers[i] == [[0, charge], members]
        table, = requests[i]
        assert len(table) == len(members)
        for j, entry in enumerate(table, start):
            addr, size = spans[j][:2]
            assert entry[:3] == [addr+size-len(packed[j]), len(packed[j]), int(not j%12)]
            assert entry[4:] == [0, 0]
        start = stop
    assert seen('container') == [[r] for (table,) in requests for r in table]
    assert seen('stored') == [[0]]*start
    closing = ('fs_close', 'switch', 'moov', 'join', 'joined', 'close')
    assert [r[0] for r in events[pos('fs_close'):][:6]] == list(closing)
    assert all(r[-1] == residual for r in events[pos('fs_close'):][:6])
    assert events[pos('joined')][1] == events[pos('joined')+1][1] == 0
    assert all(r[0] not in ('container', 'stored', 'request') for r in events[pos('fs_close'):])
    return dict(stop_after=before, staged=len(rows), at_tail=n, formatted=rounded[0][0] if rounded else None,
                remaining=residual, groups=groups, fs=[len(t) for (t,) in requests], container=start)


def check_keys(log, arm):
    stop = {'short': 28000, 'one': 28040, 'extend': 28120}[arm]
    actual = re.findall(r'^expeed6\.keys: movie-record (.*)$', log, re.M)
    expected = [f'{direction} at {t//1000}.{t%1000:03d} s'
                for start in (25000, stop)
                for direction, t in [('down', start), ('up', start+100)]]
    assert actual == expected


def capture(path, build, arm):
    case = path/'record'
    run = json.loads((case/'run.json').read_text())
    assert (run['build'], run['master'], run['pin'], run['case']) == (build, MASTERS[build], PIN, 'record')
    assert run['keys'] == SCHEDULE[arm]
    events = run['events']
    assert [json.loads(row) for row in (case/'events.jsonl').read_text().splitlines()] == events
    log = path.with_suffix('.log').read_text()
    _, block = log.split('Case: '+build+' record\n')
    check_keys(block, arm)
    assert 'VTIME-END' in block
    rows = [e[1] for e in events if e[0] == 'result']
    units, packed, marks, last = codec(rows, (case/'codec.264').read_bytes(), block)
    flow = pipeline(events, build, rows, packed)
    movie, = case.glob('*.MOV')
    assert run['files'] == [[movie.name, movie.stat().st_size]]
    full.check_card(case/'card.img', movie)
    report = inspect_movie(movie)
    clip = full.summarize_report(report)
    data = movie.read_bytes()
    actual = [data[s['pos']:s['pos']+s['size']] for s in report['video']['samples']]
    assert actual == packed[:flow['container']]
    assert clip['edited_out'] == [1] and clip['overhang'] == '1000'
    assert clip['last'] == clip['idrs'][-1][1]
    return dict(keys=run['keys'], **flow, marks=marks, read49=[int(last[1]), *last[9:]],
                prefix49=digest(b''.join(units[:49])), stream=digest(b''.join(units)),
                sample49=digest(packed[48]),
                mov49=digest(actual[48]) if len(actual) > 48 else None, movie=clip['sha256'],
                samples=clip['samples'], presented=clip['played'], decoded=clip['decoded'],
                ctts=clip['ctts'], skips=clip['skips'], audio=clip['audio'])


def validate(result):
    earlier = json.loads(TRACE.with_name('avc-w8-pixel-audit.json').read_text())['late_plain']
    assert set(result) == set(LAYOUT)
    for build, pair in result.items():
        assert set(pair) == set(SUITES[build])
        a, b = pair['short'], pair['extend']
        assert all(r['keys'] == SCHEDULE[name] for name, r in pair.items())
        for field in ('marks', 'prefix49', 'read49', 'sample49'):
            assert a[field] == b[field], (build, field)
        assert a['stream'] != b['stream']
        assert a['movie'] != b['movie'] and b['mov49'] == a['sample49'] and a['mov49'] is None
        assert a['at_tail'] < 3 <= b['at_tail'] and a['staged'] < b['staged']
        assert (a['staged'], b['staged']) == (50, 53)
        if build == 'C1.70':
            assert a['movie'] == earlier['movie'] and a['read49'][1:] == earlier['reads'][-1]['planes']
            assert a['marks'] == [11, 23, 35, 47, 59]
            assert (a['stop_after'], b['stop_after']) == (40, 43)
            assert pair['one'] == dict(a, keys=SCHEDULE['one'], stop_after=41)
        else:
            assert a['marks'] == [None]*5
            assert (a['stop_after'], b['stop_after']) == (41, 44)
        for r in pair.values():
            assert all(re.fullmatch('[0-9a-f]{64}', v) for v in (
                r['movie'], r['stream'], r['prefix49'], r['sample49'], *r['read49'][1:]))
            assert len(r['read49']) == 3 and r['read49'][0] == {'C1.70': 28352, 'C1.62': 28313}[build]
            assert len(r['marks']) == 5 and 36 <= r['stop_after'] < 48
            n = r['at_tail']
            assert 0 < n < 12 and r['staged'] == 48+n
            kept = 3*(n//3)
            assert r['formatted'] == (kept or None)
            assert r['remaining'] == (0 if kept else n)
            assert r['groups'] == r['fs'] == [12]*4 + ([kept] if kept else [])
            count = 48+kept
            assert r['container'] == r['samples'] == r['decoded'] == count
            assert r['presented'] == count-1 and r['audio'] == count*1920
            assert r['ctts'] == count//3 and r['skips'] == count-4-int(bool(kept))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, help='parent of short170, one170, extend170, short162, extend162 and logs')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with assertions enabled')
    if args.root:
        result = {build: {name: capture(args.root/(name+suffix), build, name)
                          for name in SUITES[build]}
                  for build, suffix in (('C1.70', '170'), ('C1.62', '162'))}
    else:
        result = json.loads(TRACE.read_text())
    validate(result)
    if args.root and not args.json:
        assert result == json.loads(TRACE.read_text()), 'replay changed: inspect --json'
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        for build, pair in result.items():
            print(build, 'PASS:', ', '.join(f"{r['staged']} staged → {r['samples']} coded"
                                           for r in pair.values()))
