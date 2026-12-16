"""Reconcile FE, MIPU and live input callback traffic with actual W1/AVC matches."""
import argparse
import json
from pathlib import Path

import check_w8_pixel_audit as pixels

TRACE = pixels.TRACE.with_name('avc-w8-input-bytes.json')
SUITES = {'good': 'late_plain', 'complement': 'late_inverse',
          'mixed': 'late', 'requested': 'late_request'}
STEADY = 5343106
DRY = 'w1<35<48<2d<(10000000)w8'
CACHED = 'w1<35<48<2d*'


def memory(row):
    assert len(row) == 21 and row[19] == DRY and row[20] in (DRY, CACHED)
    traffic = list(map(int, row[5:14]))
    consumers = list(map(int, row[14:19]))
    assert min(traffic + consumers) >= 0
    assert traffic[-1] == 0 and sum(traffic) == sum(consumers)
    return dict(turn=int(row[2]), develop=int(row[3]), base=row[4], bytes=traffic,
                consumers=consumers, cached=row[20] == CACHED)


def capture(root, suite):
    name = SUITES[suite]
    # The new movie, logs, FAT and plane observations must pass independently
    # before comparing against an earlier witness. Never fill gaps from it.
    movie = pixels.capture(root, name, suite=suite)
    reference = json.loads(pixels.TRACE.read_text())[name]
    for key in ('movie', 'reads', 'raw_sequence', 'develop_sequence', 'w1_sequence'):
        assert movie[key] == reference[key], (suite, key)
    case = pixels.CASES[name][1]
    chunks = (root/(suite+'.log')).read_text().split('Case: C1.70 ')[1:]
    block, = [b for b in chunks if b.splitlines()[0] == case]
    lines = [s.split() for s in block.splitlines() if s.startswith(('PX ', 'BY '))]
    fe, mem, writes, raw, dev = [], [], [], [], []
    for pos, row in enumerate(lines):
        if row[:2] == ['BY', 'fe']:
            assert lines[pos-1][2] == 'raw' and lines[pos+1][2] == 'dev'
            fe.append(list(map(int, row[2:])))
        elif row[:2] == ['BY', 'mem']:
            assert lines[pos+1][2] == 'w1'
            mem.append(memory(row))
        else:
            assert row[0] == 'PX'
            if row[2] == 'raw':
                raw.append(row)
            elif row[2] == 'dev':
                dev.append(row)
            elif row[2] == 'w1':
                writes.append(row)
    assert len(fe) == len(raw) == len(dev) == movie['raw']
    assert len(mem) == len(writes) == movie['w1']
    access, = {tuple(r[2:]) for r in fe}
    source, = {r[4] for r in dev}
    assert [r[:2] for r in fe] == [[int(a[3]), int(b[3])] for a, b in zip(raw, dev)]
    by_turn = {}
    for entry, write in zip(mem, writes):
        n = entry['turn']
        assert 1 <= n <= len(fe) and n not in by_turn and entry['develop'] == fe[n-1][1]
        assert [str(n), '8', entry['base']] == write[3:6]
        by_turn[n] = entry
    linked = [by_turn[r['prior'][0]] for r in movie['reads']]
    return dict(movie=movie['movie'], renders=len(raw), source=source, access=list(access),
                w1=len(mem), first=by_turn[1], linked=linked)


def validate(result):
    earlier = json.loads(pixels.TRACE.read_text())
    pixels.validate(earlier)
    assert set(result) == set(SUITES)
    for suite, name in SUITES.items():
        witness = earlier[name]
        r = result[suite]
        assert r['movie'] == witness['movie'] and r['w1'] == witness['w1']
        assert r['renders'] == witness['raw']
        mask = 2 if suite == 'mixed' else 8
        assert r['source'] == ('8448dc00' if mask == 2 else '875a9400')
        assert r['access'] == [15, mask, 3435200, 0]
        first = r['first']
        assert first['turn'] == 1 and first['base'] == 'edb82c00'
        assert first['bytes'][0] == 0 and first['bytes'][6] > 0 and first['bytes'][5] > 0
        assert len(r['linked']) == 5
        if suite == 'mixed':
            assert [e['cached'] for e in r['linked']] == [True, True, True, False, False]
        for e in [first, *r['linked']]:
            assert e['develop'] == e['turn'] + 2
            assert len(e['bytes']) == 9 and all(type(v) is int and v >= 0 for v in e['bytes'])
            assert sum(e['bytes'][:7]) == STEADY and e['bytes'][8] == 0
            assert type(e['cached']) is bool
            expected = [0, 64, 0, 5343474, 0] if e['cached'] else [0, 5343302, 0, 0, 0]
            assert e['consumers'] == expected and sum(expected) == sum(e['bytes'])
        for e, observed in zip(r['linked'], witness['reads']):
            assert (e['turn'], e['base']) == (observed['prior'][0], observed['prior'][4])
            if suite != 'mixed':
                assert e['cached']
                assert e['bytes'][:7] == [STEADY, 0, 0, 0, 0, 0, 0]
            elif e['turn'] == 13:
                assert e['bytes'][:7] == [0, 0, 2706637, 2636469, 0, 0, 0]
            else:
                assert e['bytes'][:7] == [0, 0, 2703639, 0, 0, 2639467, 0]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, help='local #41 logs and runs; omit for reduced reference')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('validation requires assertions')
    result = ({s: capture(args.root, s) for s in SUITES} if args.root else json.loads(TRACE.read_text()))
    validate(result)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print('PASS:', 'local disk and bus observations' if args.root else 'public witness checks only')
