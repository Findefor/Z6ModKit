"""Audit default-clock IDRs in the predicate guests and a source-only inverse control."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

import check_w8_input_bytes as bus
import check_w8_input_predicate as predicate
import check_w8_pixel_audit as pixels
import check_w8_selector_media as media

TRACE = predicate.TRACE.with_name('avc-w8-unshifted.json')
TURNS = (11, 23, 35, 47, 59)


def traffic(rows):
    """Use observations of actual reads and successful writes, not the setup address alone."""
    raw, dev, writes, spans = {}, {}, {}, {}
    for i, row in enumerate(rows):
        if row[:2] == ['BY', 'fe']:
            assert 0 < i < len(rows)-1
            a, b = rows[i-1], rows[i+1]
            assert a[0] == b[0] == 'PX' and a[2] == 'raw' and b[2] == 'dev' and b[4] == '875a9400'
            assert row[2:] == [a[3], b[3], '15', '8', '3435200', '0']
            n = int(a[3])
            assert n == len(raw)+1 and int(b[3]) == n+2
            raw[n], dev[n] = a, b
        elif row[:2] == ['BY', 'mem']:
            assert i+1 < len(rows)
            m = bus.memory(row)
            n, w = m['turn'], rows[i+1]
            assert n in raw and n not in spans and m['develop'] == n+2
            assert w[0] == 'PX' and w[2:6] == ['w1', str(n), '8', m['base']]
            spans[n], writes[n] = m, w
        else:
            assert row[0] == 'PX' and row[2] in ('path', 'raw', 'dev', 'w1', 'read')
    for tag, seq in (('raw', raw), ('dev', dev), ('w1', writes)):
        assert list(seq.values()) == [x for x in rows if x[2] == tag]
    return [dict(bus=spans[t], raw=raw[t][5], developed=dev[t][5],
                 render_ms=int(raw[t][1]), write_ms=int(writes[t][1]),
                 slot=writes[t][6:8], planes=writes[t][12:]) for t in (3, *TURNS)]


def capture(root, case):
    """Read each session separately. The direct and inverse use the same timed keys."""
    guest = predicate.previous.capture(root, case)
    predicate.validate(case, guest)
    assert guest == json.loads(predicate.TRACE.read_text())[case]
    name = 'record' if case == 'confirm' else 'nlog_requested'
    folder = root/case/name
    log = (root/(case+'.log')).read_text()
    assert not re.search(r'^PX \d+ phase ', log, re.M), 'diagnostic clock is not this fixture'
    assert (folder/'run.json').is_file()
    movie = folder/'DSC_0001.MOV'
    assert json.loads((folder/'run.json').read_text())['files'] == [[movie.name, movie.stat().st_size]]
    pixels.full.check_card(folder/'card.img', movie)
    report = media.inspect_movie(movie)
    rows = [s.split() for s in log.split('Case: ')[-1].splitlines() if s.startswith(('PX ', 'BY '))]
    targets = traffic(rows)
    px = [r for r in rows if r[0] == 'PX']
    observed = pixels.compare(px, report, movie.read_bytes())
    # This second view includes partially overlapping W1 paths, not just exact plane pairs.
    paths, count, matches = media.witnesses(log, report['video']['samples'])
    assert count == observed['w1']
    for read, match in zip(observed['reads'], matches):
        assert read['ordinal'] == match['sample']
        read['prior_paths'] = match['prior_paths']
    return dict(build=guest['build'], movie=pixels.full.summarize_report(report), paths=paths,
                scene=sha256((folder.parent/'scene.bin').read_bytes()).hexdigest(),
                flash=sha256((folder/'flash.img').read_bytes()).hexdigest(),
                turns=[int(r[3]) for r in px if r[2] == 'w1'],
                log_sha256=sha256(json.dumps(rows, separators=(',', ':')).encode()).hexdigest(),
                targets=targets, **observed)


def validate(result):
    assert set(result) == {'direct', 'inverse', 'confirm'}
    for case, r in result.items():
        control = case == 'confirm'
        assert r['build'] == ('C1.62' if control else 'C1.70')
        pixels.full.check_clip(r['movie'])
        assert len({h for _, h in r['movie']['idrs']}) == (2 if control else 5)
        assert (r['raw'], r['w1'], r['paths']) == ((64, 59, 215) if control else (65, 63, 231))
        assert len(r['turns']) == r['w1'] and r['turns'] == sorted(set(r['turns']))
        assert {3, *TURNS} <= set(r['turns']) <= set(range(1, r['raw']+1))
        assert len(r['targets']) == 6 and len(r['reads']) == 5
        old, *targets = r['targets']
        assert old['slot'] == targets[0]['slot'] and old['planes'] != targets[0]['planes']
        assert old['write_ms'] == 26071
        for field in ('raw', 'developed'):
            assert len({t[field] for t in r['targets']}) == 6
        assert len({t['planes'][0] for t in r['targets']}) == 6
        for n, t in zip((3, *TURNS), r['targets']):
            m = t['bus']
            assert (m['turn'], m['develop'], m['base'], m['cached']) == (n, n+2, 'edb82c00', True)
            assert m['bytes'] == [bus.STEADY, 0, 0, 0, 0, 0, 0, 432, 0]
            assert m['consumers'] == [0, 64, 0, 5343474, 0]
            assert t['write_ms'] - t['render_ms'] in (34, 35)
            assert len(t['planes']) == 2 and len(t['slot']) == 2
            assert all(re.fullmatch('[0-9a-f]{64}', h) for h in (t['raw'], t['developed'], *t['planes']))
        for i, (n, t, read) in enumerate(zip(TURNS, targets, r['reads'])):
            assert read['ordinal'] == 1+12*i and read['slot'] == t['slot']
            assert read['ms']-t['write_ms'] == (-37 if control else 4)
            assert read['ms'] == (26354 if control else 26395)+480*i
            prior, planes = read['prior'], read['planes']
            earlier = [[1, 3, True]] if i == 0 else []
            if control:
                assert read['prior_paths'] == earlier
                assert read['following'][:4] == [n, 37, *t['planes']]
                assert pixels.marker(read['taps']) is None
                if i == 0:
                    assert prior[:4] == [3, -283, *old['planes']] and planes == old['planes']
                    assert read['taps'] == [57, 57]+[2]*6
                else:
                    assert prior is None and planes == pixels.ZERO and read['taps'] == [0]*8
            else:
                assert read['prior_paths'] == earlier+[[1, n, True]]
                assert prior[:5] == [n, -4, *t['planes'], t['bus']['base']]
                assert planes == t['planes'] and planes != pixels.ZERO
                assert len(read['taps']) == 8 and set(read['taps']) <= {9, 246}
                assert pixels.marker(read['taps']) == (n ^ (255 if case == 'inverse' else 0))
    a, b = result['direct'], result['inverse']
    assert a['scene'] == b['scene'] and a['flash'] == b['flash']
    assert set(a['turns'])-set(b['turns']) == {34}
    assert set(b['turns'])-set(a['turns']) == {29}
    for field in ('raw_sequence', 'develop_sequence', 'w1_sequence', 'log_sha256'):
        assert a[field] != b[field]
    assert a['movie']['sha256'] != b['movie']['sha256']
    assert not ({h for _, h in a['movie']['idrs']} & {h for _, h in b['movie']['idrs']})
    assert not ({t['planes'][0] for t in a['targets']} & {t['planes'][0] for t in b['targets']})
    for x, y in zip(a['targets'], b['targets']):
        for field in ('bus', 'render_ms', 'write_ms', 'slot'):
            assert x[field] == y[field]
        for field in ('raw', 'developed', 'planes'):
            assert x[field] != y[field]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('pair', 'inverse', 'repeat', 'inverse-repeat'):
        parser.add_argument('--'+name, type=Path)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    roots = (args.pair, args.inverse, args.repeat, args.inverse_repeat)
    if not __debug__ or (any(roots) and not all(roots)):
        parser.error('enable assertions; supply all four roots or none')
    if args.pair:
        assert len({(root/'record').resolve() for root in roots}) == 4
        result = dict(direct=capture(args.pair, 'record'), inverse=capture(args.inverse, 'record'),
                      confirm=capture(args.pair, 'confirm'))
        assert capture(args.repeat, 'record') == result['direct'], 'changed independent repeat'
        assert capture(args.inverse_repeat, 'record') == result['inverse'], 'changed inverse repeat'
    else:
        result = json.loads(TRACE.read_text())
    validate(result)
    if args.json:
        print(json.dumps(result, separators=(',', ':')))
    else:
        if args.pair:
            assert result == json.loads(TRACE.read_text()), 'changed witness; inspect --json'
        for case, run in result.items():
            print(case, [pixels.marker(r['taps']) for r in run['reads']], run['movie']['sha256'])


if __name__ == '__main__':
    main()
