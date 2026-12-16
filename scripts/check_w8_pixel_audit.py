"""Join scheduled IIP plane writes to actual IDR reads and coded MOV pixels.

Public default: recheck the published witnesses. With --root: reread the
log, guest trace, FAT and MOV of each local run. Do not mix boot sessions.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

import check_w8_full_movie as full
from run_w8_full_movie import PROFILE_CASES
from w8_recorded_mov import _nal_parts, _slice, inspect_movie

TRACE = full.TRACE.with_name('avc-w8-pixel-audit.json')
CASES = {'ordinary': ('pixels', 'ordinary'), 'request': ('pixels', 'nlog_requested'),
         'inverse': ('invert', 'ordinary'), 'plain': ('bars1', 'plain'),
         'plain_inverse': ('barsinvert', 'plain'), 'late': ('offset', 'ordinary'),
         'late_plain': ('latebars1', 'plain'), 'late_inverse': ('latebarsinvert', 'plain'),
         'late_request': ('lateprofile', 'nlog_requested')}
ZERO = [sha256(bytes(1920*h)).hexdigest() for h in (1080, 540)]


def marker(values):
    """Eight left-to-right little-endian stripes; reject blank or ambiguous pixels."""
    if len(values) != 8 or not all(4 <= x <= 20 or 230 <= x <= 255 for x in values):
        return None
    return sum(int(v >= 230) << i for i, v in enumerate(values))


def observe_profile(events, case):
    expected = PROFILE_CASES[case]
    curve = [e for e in events if e[0] == 'curve']
    assert [e[1] for e in curve if e[1] != 'convert'] == ['profile', 'admit', 'start', 'stop']
    for i, row in enumerate(events):
        if row[0] == 'curve':
            assert row[2:5] == [expected, 0, 0]
            assert row[5] == (1223 if row[1] == 'convert' else 0)
            if row[1] in ('admit', 'start', 'stop'):
                assert events[i+1][0] == row[1]
    assert len(curve) > 4
    return dict(saved=expected, effective=0, hlg=0, selector=0, convert_count=len(curve)-4)


def log_rows(log, case):
    blocks = log.read_text().split('Case: C1.70 ')[1:]
    block, = [b for b in blocks if b.splitlines()[0] == case]
    assert 'VTIME-END' in block
    rows = [s.split() for s in block.splitlines() if s.startswith('PX ')]
    assert rows and all(r[2] in ('path', 'raw', 'dev', 'read', 'w1', 'phase') for r in rows)
    times = [int(r[1]) for r in rows]
    assert times == sorted(times)
    return rows


def plane_ranges(y, c, width, height, yp, cp):
    for base, rows, pitch in ((y, height, yp), (c, height//2, cp)):
        begin = int(base, 16)
        yield begin, begin + (rows-1)*pitch + width


def compare(rows, report, data):
    def group(tag):
        return [r for r in rows if r[2] == tag]

    raw, dev, path, writes, reads = map(group, ('raw', 'dev', 'path', 'w1', 'read'))
    assert [int(r[3]) for r in raw] == list(range(1, len(raw)+1))
    assert 60 <= len(raw) == len(dev) < 128 and all(r[4] == '3459520' for r in raw)
    assert [r[1] for r in raw] == [r[1] for r in dev]
    assert [int(r[3]) for r in dev] == list(range(3, len(raw)+3))
    for seq, col in ((raw, 5), (dev, 5), (writes, 12)):
        stamps = [r[col] for r in seq]
        assert len(set(stamps)) == len(seq) and all(re.fullmatch('[0-9a-f]{64}', h) for h in stamps)
    assert all(r[4] == '8' and r[8:12] == ['0', '0', '2073600', '1036800'] for r in writes)
    selected = [r for r in path if r[4] == '1']
    assert all(r[7:] == ['1920', '1080', '1920', '1920'] for r in selected)
    assert [(r[1], r[3], r[5:7]) for r in selected] == [(r[1], r[3], r[6:8]) for r in writes]
    assert [int(r[3]) for r in writes] == sorted(set(int(r[3]) for r in writes))
    assert all(1 <= int(r[3]) <= len(raw) and
               int(r[1])-int(raw[int(r[3])-1][1]) in (34, 35) for r in writes)
    preview = [r for r in path if r[4] == '3']
    assert preview and all(r[7:9] == ['1024', '576'] for r in preview)
    assert {r[4] for r in path} == {'1', '2', '3', '4'}
    # Check all other observed scheduled output spans, not just W3.
    for r in path:
        if r[4] == '1':
            continue
        for lo, hi in plane_ranges(*r[5:7], *map(int, r[7:])):
            for read in reads:
                for a, b in plane_ranges(*read[5:7], 1920, 1080, 1920, 1920):
                    assert hi <= a or b <= lo
    samples = [s for s in report['video']['samples'] if s['kind'] == 'I_PCM']
    assert [int(r[3]) for r in reads] == [0, 12, 24, 36, 48]
    assert [s['index']-1 for s in samples] == list(range(0, report['video']['sample_count'], 12))
    observed = []
    for index, read in enumerate(reads):
        assert read[4] == '0' and read[7:9] == ['0', '0']
        pair = read[9:]
        taps = None
        if index < len(samples):
            sample = samples[index]
            assert pair == [sample['planes']['y']['sha256'], sample['nv12_chroma_sha256']]
            at = sample['pos']
            nal = list(_nal_parts(data[at:at+sample['size']]))[1]
            _, (y, _, _) = _slice(nal, 1920, 1080)
            taps = [y[1920*525+260+200*i] for i in range(8)]
        t = int(read[1])
        candidates = [w for w in writes if w[6:8] == read[5:7]]
        before = [w for w in candidates if int(w[1]) < t]
        after = [w for w in candidates if int(w[1]) > t]
        assert len(before)+len(after) == len(candidates), 'timestamp tie'

        def witness(w):
            previous = [r for r in path if r[5] == w[5] and int(r[1]) < int(w[1])]
            alias = int(previous[-1][4]) if previous else None
            return [int(w[3]), int(w[1])-t, *w[12:], w[5], alias]

        observed.append(dict(ordinal=int(read[3])+1, ms=t, slot=read[5:7], planes=pair, taps=taps,
                             prior=witness(before[-1]) if before else None,
                             following=witness(after[0]) if after else None))

    def fingerprint(seq, index):
        return sha256(''.join(r[index] for r in seq).encode('ascii')).hexdigest()

    return dict(raw=len(raw), raw_sequence=fingerprint(raw, 5), develop_sequence=fingerprint(dev, 5),
                w1=len(writes), w1_sequence=fingerprint(writes, 12), w3=len(preview), reads=observed)


def capture(root, name, *, suite=None):
    baseline, case = CASES[name]
    suite = suite or baseline
    dest = root/'runs'/suite/case
    movie = dest/'DSC_0001.MOV'
    run = json.loads((dest/'run.json').read_text())
    assert run['case'] == case and run['build'] == 'C1.70'
    assert run['files'] == [[movie.name, movie.stat().st_size]]
    full.check_card(dest/'card.img', movie)
    report = inspect_movie(movie)
    rows = log_rows(root/(suite+'.log'), case)
    assert [r[3] for r in rows if r[2] == 'phase'] == (['38'] if name.startswith('late') else [])
    result = compare(rows, report, movie.read_bytes())
    summary = full.summarize_report(report)
    result.update(movie=report['sha256'], count=summary['samples'], skips=summary['skips'])
    if case != 'plain':
        assert run['events'] == [json.loads(s) for s in (dest/'events.jsonl').read_text().splitlines()]
        result['profile'] = observe_profile(run['events'], case)
        run['events'] = [r for r in run['events'] if r[0] != 'curve']
        run['case'] = 'record'  # same keys and control path, after checking the extra observations
    if name.startswith('late'):
        full.validate_control(dict(run, clip=summary))
        assert summary['decoded'] == summary['samples'] == 48
        assert summary['audio'] == 92160 and summary['played'] == 47 and summary['ctts'] == 16
        assert summary['skips'] == 44 and summary['edited_out'] == [1] and summary['overhang'] == '1000'
        assert summary['last'] == summary['idrs'][-1][1]
    else:
        full.validate(dict(run, clip=summary))
    return result


def validate(results):
    """Regression predicates on compact witnesses. Different schedules need review."""
    assert set(results) == set(CASES)
    for name, result in results.items():
        late = name.startswith('late')
        case = CASES[name][1]
        if case in PROFILE_CASES:
            p = result['profile']
            assert p['saved'] == PROFILE_CASES[case] and p['convert_count'] > 0
            assert (p['selector'], p['effective'], p['hlg']) == (0, 0, 0)
        else:
            assert 'profile' not in result
        assert (result['count'], result['skips']) == ((48, 44) if late else (51, 46))
        assert 60 <= result['raw'] < 128 and result['raw'] >= result['w1'] >= 50 and result['w3'] > 0
        assert all(re.fullmatch('[0-9a-f]{64}', result[k])
                   for k in ('raw_sequence', 'develop_sequence', 'w1_sequence', 'movie'))
        reads = result['reads']
        assert [r['ordinal'] for r in reads] == [1, 13, 25, 37, 49]
        assert all(b['ms'] - a['ms'] == 480 for a, b in zip(reads, reads[1:]))
        if late:
            assert len({tuple(r['planes']) for r in reads}) == 5
            first = 13 if name == 'late' else 11
            assert all(r['prior'] for r in reads)
            assert [r['prior'][0] for r in reads] == list(range(first, first+60, 12))
            if name == 'late':
                assert [r['prior'][5] for r in reads] == [4, 3, 3, 3, 3]
        for i, read in enumerate(reads):
            prior, after = read['prior'], read['following']
            assert len(read['planes']) == len(read['slot']) == 2
            assert all(re.fullmatch('[0-9a-f]{64}', h) for h in read['planes'])
            assert all(re.fullmatch('[0-9a-f]{8}', addr) for addr in read['slot'])
            assert (read['taps'] is None) == (read['ordinal'] > result['count'])
            if read['taps'] is not None:
                assert len(read['taps']) == 8 and all(type(v) is int and 0 <= v < 256 for v in read['taps'])
            if prior:
                assert prior[1] < 0 and prior[2:4] == read['planes']
            if after:
                assert after[1] > 0 and after[2:4] != read['planes']
            if late:
                assert prior and prior[1] in (-2, -1) and read['planes'] != ZERO
                if i < 4:
                    if name == 'late':
                        # Nonempty does not imply a recoverable mark.
                        assert read['taps'] == [0]*8
                    else:
                        assert marker(read['taps']) == (prior[0] ^ (255 if name == 'late_inverse' else 0))
            else:
                assert after and after[1] in (36, 37)
                if i == 0 and name in ('request', 'plain', 'plain_inverse'):
                    assert prior and prior[0] == 3 and prior[1] in (-284, -283)
                    assert marker(read['taps']) == (252 if name == 'plain_inverse' else 3)
                else:
                    assert prior is None and read['planes'] == ZERO and read['taps'] == [0]*8
    for normal, delayed in [('ordinary', 'late'), ('request', 'late_request'),
                            ('plain', 'late_plain'), ('plain_inverse', 'late_inverse')]:
        a, b = results[normal], results[delayed]
        for field in ('raw', 'raw_sequence', 'develop_sequence'):
            assert a[field] == b[field]
        for early, later in zip(a['reads'], b['reads']):
            assert early['slot'] == later['slot']
            assert early['following'][:1] == later['prior'][:1]
            assert early['following'][2:5] == later['prior'][2:5]
            assert early['following'][1] - later['prior'][1] == later['ms'] - early['ms'] == 38
    for straight, inverse in [('ordinary', 'inverse'), ('plain', 'plain_inverse'), ('late_plain', 'late_inverse')]:
        assert all(results[straight][k] != results[inverse][k]
                   for k in ('raw_sequence', 'develop_sequence', 'w1_sequence'))
    assert results['ordinary']['w1_sequence'] == results['late']['w1_sequence']
    assert [r['planes'] for r in results['late_plain']['reads']] == [
        r['planes'] for r in results['late_request']['reads']]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, help='private directory with <suite>.log and runs/<suite>/<case>')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('validation requires assertions')
    results = ({name: capture(args.root, name) for name in CASES} if args.root
               else json.loads(TRACE.read_text()))
    validate(results)
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        print('PASS:', 'private files + traces' if args.root else 'public witnesses only',
              '(not a fresh sequence or N-Log)')
