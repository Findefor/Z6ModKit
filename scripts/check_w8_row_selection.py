"""Audit scheduled row selection, actual W1 writes and coded VCLs; no device access."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

import check_w8_input_bytes as bus
from run_w8_full_movie import MASTERS, PIN, RECORD

px = bus.pixels
TRACE = px.TRACE.with_name('avc-w8-row-selection.json')
CASES = ('good', 'complement', 'mixed', 'unshifted', 'check162', 'base162')
DEST = [['edb82c00', 'eddaeec0'], ['ef5a6a00', 'ef7d2cc0']]
SIZE = 3110400
CHROMA = 0x1ffe00  # 1092 rows from Y, not adjacent to the 1080-row payload


def program(regs, r):
    offset = int(r[3], 16)-0x2200
    assert 0 <= offset < 512 and offset % 4 == 0 and r[4] == '4'
    key = offset//64, offset % 64//4
    regs[key] = (int(r[2]), r[5])
    if key[1] == 8:
        regs['latest'] = (key[0], *regs[key])


def select(regs, r, turn):
    ns = int(r[2])
    row = (turn-1) % 8
    assert r[3:6] == ['0', str(turn), str(row)]
    words = [regs.get((row, win), (0, '0')) for win in (1, 3, 4, 6, 8)]
    assert r[6:] == [v for _, v in words] and r[9] == '0'
    assert all(t <= ns for t, _ in words) and words[0][0] and words[-1][0]
    assert words[-1][0] <= regs['latest'][1] <= ns
    return dict(ns=ns, row=row, W1=r[6], W8=r[10], set_ns=words[-1][0],
                latest=list(regs['latest']), outputs=[])


def disjoint(outputs, start, end, pair):
    """Exclude any other observed output touching either read plane, even partially."""
    y, c = (int(v, 16) for v in pair)
    assert c == y+CHROMA
    for ns, win, lo, hi in outputs:
        if start < ns <= end or (ns == start and win != 1):
            assert hi <= y or lo >= c+1036800, 'intervening IIP output'


def audit(lines):
    raws = [i for i, r in enumerate(lines) if r[2] == 'raw']
    regs, slots, turns, reads, nals, outputs = {}, {}, {}, {}, [], []
    for i, r in enumerate(lines):
        tag = r[1] if r[0] != 'PX' else r[2]
        if tag == 'set':
            program(regs, r)
        if not raws[0] <= i < raws[-1]:
            assert tag not in ('read', 'nal', 'w1', 'mem')
            continue
        if tag == 'raw':
            n = len(turns)+1
            fe, dev = lines[i+1:i+3]
            assert fe[:2] == ['BY', 'fe'] and dev[2] == 'dev'
            assert [int(r[3]), int(dev[3])] == list(map(int, fe[2:4])) == [n, n+2]
            assert fe[4] == '15' and fe[5] in ('2', '8') and fe[6:] == ['3435200', '0']
            current = dict(raw_sha256=r[5], develop_sha256=dev[5], raw_ms=int(r[1]), planes=[])
        elif tag == 'develop':
            k = len(current['planes'])
            assert r[3:8] == ['0', str(n+2), str(k), *DEST[k]]
            assert list(map(int, r[8:])) == [2014, 1130, 2016, 2275820, 1137910]
            assert int(r[2])//1000000 == current['raw_ms']
            current['planes'].append(r[6:8])
        elif tag == 'take':
            assert n == len(turns)+1 and current['planes'] == (DEST if n > 1 else [])
            current.update(select(regs, r, n))
            assert current['ns']//1000000-current['raw_ms'] in (34, 35)
            turns[n] = current
        elif tag == 'out':
            t, ch, turn, sweep, win, rc = map(int, r[2:8])
            lo, hi = (int(v, 16) for v in r[8:10])
            assert (t, ch, turn, sweep, rc, r[11]) == (current['ns'], 0, n, 0, 0, '0')
            assert win in (1, 2, 3, 4) and 0 < int(r[10]) <= hi-lo
            if win == 1:
                assert r[8] == current['W1'] and int(r[10]) == SIZE and hi-lo == CHROMA+1036800
            current['outputs'].append(win)
            outputs.append((t, win, lo, hi))
        elif tag == 'mem':
            m, w = bus.memory(r), lines[i+1]
            assert w[2:7] == ['w1', str(n), '8', current['W8'], current['W1']]
            assert int(w[1]) == current['ns']//1000000 and int(w[7], 16)-int(w[6], 16) == CHROMA
            assert (m['turn'], m['develop'], m['base']) == (n, n+2, current['W8'])
            assert 'memory' not in current and current['outputs'][-1] == 1
            assert m['cached'] == (3 in current['outputs'])
            current.update(memory=m, pair=w[6:8], hashes=w[12:])
        elif tag == 'slot':
            slots[int(r[3])] = [int(r[2]), r[4]]
        elif tag == 'read':
            j = int(r[3])+1
            assert j == len(nals)+1 and j not in reads
            pair = [slots[k] for k in (0, 1)]
            assert [v for _, v in pair] == r[5:7]
            assert lines[i+1][:2] == ['RS', 'nal']
            reads[j] = dict(tick=len(turns), slot=pair)
        elif tag == 'nal':
            t, j, idr = map(int, r[2:5])
            assert j == len(nals)+1 and idr == int(j in reads) == int(j % 12 == 1)
            assert not nals or 39900000 <= t-nals[-1][0] <= 40100000
            assert re.fullmatch('[a-f0-9]{64}', r[5])
            nals.append([t, r[5]])
    assert len(turns) == len(raws)-1
    for x in turns.values():
        addr = int(x['W8'], 16)
        assert x['outputs'].count(1) == int('memory' in x) == int(addr >= 0x80000000 and not addr % 128)
        if x['row'] % 4 >= 2:
            assert x['W8'] == DEST[x['row'] % 2][0]
    assert not turns[1]['memory']['bytes'][0]
    assert len({x['raw_ms'] for x in turns.values()}) == len(turns)
    return turns, reads, nals, outputs


def adjacent(turns, tick, pair):
    candidates = [i for i in (tick, tick+1) if turns[i]['W1'] == pair[0][1]]
    assert len(candidates) == 1
    target, = candidates
    assert max(t for t, _ in pair) < turns[target]['ns']
    return target


def frames(name, data, report, movie, turns, reads, nals, outputs):
    samples = report['video']['samples']
    assert len(samples) <= len(nals) and report['video']['edited_out_indices'] == [1]
    result, summary = [], []
    for j, (ns, digest) in enumerate(nals, 1):
        row = dict(encoded_sample=j, encoded_ns=ns, vcl_sha256=digest, MOV_sample=None,
                   decoded_frame=None, presented_frame=None, source_id=None, FE_generation=None,
                   MIPU_generation=None, W8_row=None, surface_generation=None, W1_write=None,
                   AVC_read=None, reference_idr=None, marker=None)
        if j <= len(samples):
            s = samples[j-1]
            assert s['index'] == j and (s['kind'] == 'I_PCM') == (j in reads)
            offset = s['pos']
            aud, vcl = px._nal_parts(data[offset:offset+s['size']])
            assert aud == b'\x09\xf0' and sha256(vcl).hexdigest() == digest
            row.update(MOV_sample=j, decoded_frame=j, presented_frame=j-1 if s['presented'] else None,
                       decoded_sha256=s['sha256'])
        result.append(row)
        if j not in reads:
            row.update(kind='P_SKIP', reference_idr=j-(j-1) % 12)
            if j <= len(samples):
                assert s['reference_idr'] == row['reference_idr']
            else:
                assert j > 12 and digest == nals[j-13][1]  # same VCL as a parsed skip
            continue
        rd = movie['reads'][len(summary)]
        obs = reads[j]
        tick = obs['tick']
        assert rd['ordinal'] == j and ns//1000000 == rd['ms']
        assert turns[tick]['ns'] < ns < turns[tick+1]['ns'] and max(t for t, _ in obs['slot']) < ns
        mark = px.marker(rd['taps']) if rd['taps'] else None
        row.update(AVC_read=dict(ordinal=j, planes=rd['planes'], **obs), marker=mark, kind='I_PCM')
        prior = rd['prior']
        k = prior[0] if prior else None
        x = turns[k] if k else None
        disjoint(outputs, x['ns'] if x else 0, ns, rd['slot'])
        if x:
            assert x['pair'] == rd['slot'] and x['hashes'] == prior[2:4] == rd['planes']
            assert x['ns'] < ns and prior[4] == x['W8']
            if name == 'mixed':
                assert x['memory']['bytes'][0] == 0 and x['memory']['bytes'][2] > 0
                assert x['memory']['bytes'][3 if k == 13 else 5] > 0
            if name == 'check162':
                traffic = x['memory']['bytes']
                assert traffic[7] == sum(traffic) > 0
            row.update(W8_row=x['row'], surface_generation=k, W1_write=x['ns'])
            traffic = x['memory']['bytes']
            if traffic == [bus.STEADY, 0, 0, 0, 0, 0, 0, 432, 0] and x['planes'] == DEST:
                assert x['W8'] in [v[0] for v in DEST]
                row.update(source_id=k ^ (255 if name == 'complement' else 0),
                           FE_generation=k, MIPU_generation=k+2)
        else:
            assert rd['planes'] == px.ZERO
        if j <= len(samples):
            assert mark == row['source_id']
        boundary = adjacent(turns, tick, obs['slot'])
        b = turns[boundary]
        assert b['W1'] == rd['slot'][0] and b['set_ns'] < b['latest'][1]
        summary.append(dict(read=j, tick=tick, target=boundary, row=b['row'], W8=b['W8'],
                            latest=b['latest'][2], delta_us=(ns-b['ns'])//1000, written=k,
                            programmed_us=(b['ns']-b['set_ns'])//1000, W1=b['W1'],
                            source=row['source_id'], mark=mark, vcl=digest,
                            cached=x['memory']['cached'] if x else None))
    return result, summary


def capture(root, name):
    build = 'C1.62' if name.endswith('162') else 'C1.70'
    case = 'ordinary' if name == 'mixed' else 'plain'
    dest = root/'runs'/name/case
    run = json.loads((dest/'run.json').read_text())
    assert (run['build'], run['master'], run['pin'], run['case'], run['keys']) == (
        build, MASTERS[build], PIN, case, RECORD)
    mov = dest/'DSC_0001.MOV'
    data = mov.read_bytes()
    assert run['files'] == [[mov.name, len(data)]]
    px.full.check_card(dest/'card.img', mov)
    report = px.inspect_movie(mov)
    _, block = (root/(name+'.log')).read_text().split(f'Case: {build} {case}\n')
    assert 'VTIME-END' in block
    lines = [r.split() for r in block.splitlines() if r.startswith(('RS ', 'PX ', 'BY '))]
    rows = [r for r in lines if r[0] == 'PX']
    late = name not in ('unshifted', 'base162')
    assert [r[3] for r in rows if r[2] == 'phase'] == (['38'] if late else [])
    movie = px.compare(rows, report, data)
    movie['movie'] = report['sha256']
    if build == 'C1.70':
        prior = json.loads(px.TRACE.read_text())[bus.SUITES.get(name, 'plain')]
        for key in ('movie', 'reads', 'raw_sequence', 'develop_sequence', 'w1_sequence'):
            assert movie[key] == prior[key], (name, key)
    turns, reads, nals, outputs = audit(lines)
    chain, summary = frames(name, data, report, movie, turns, reads, nals, outputs)
    holes = [k for k, x in turns.items() if 'memory' not in x]
    assert len(turns)-len(holes) == movie['w1']
    if name in ('good', 'complement', 'unshifted'):
        for field in ('W1', 'W8', 'set_ns', 'row'):
            assert turns[3][field] == turns[11][field]
        assert turns[3]['hashes'] != turns[11]['hashes']
    differing = sum(x['W8'] != x['latest'][2] for x in turns.values())
    record = dict(build=build, movie=movie['movie'], phase_ms=38 if late else 0, takes=len(turns),
                  differs_from_latest=differing,
                  holes=holes, encoded=len(nals), coded=len(report['video']['samples']),
                  shown=report['video']['presented_count'], reads=summary)
    return record, dict(master=run['master'], **record, turns=turns, frames=chain)


def validate(report):
    assert set(report) == set(CASES)
    earlier = json.loads(px.TRACE.read_text())
    for name, run in report.items():
        late = name not in ('unshifted', 'base162')
        second = name.endswith('162')
        marked = name in ('good', 'complement', 'unshifted')
        assert run['build'] == ('C1.62' if second else 'C1.70')
        assert run['phase_ms'] == (38 if late else 0)
        assert re.fullmatch('[a-f0-9]{64}', run['movie'])
        if not second:
            assert run['movie'] == earlier[bus.SUITES.get(name, 'plain')]['movie']
        assert [run[k] for k in ('encoded', 'coded', 'shown')] == ([50, 48, 47] if late else [51, 51, 50])
        assert run['takes'] == (63 if marked else 65)
        assert run['differs_from_latest'] == (45 if marked else 47)
        holes = {'mixed': [14, 17, 33], 'unshifted': [37, 45, 50, 58, 62]}
        assert run['holes'] == holes.get(name, [13, 33] if second else [18, 50, 58])
        assert len(run['reads']) == 5
        for i, r in enumerate(run['reads']):
            j = 1+12*i
            target = j+(10 if marked else 12)
            assert [r['read'], r['tick'], r['target']] == [j, target-int(not late), target]
            assert r['row'] == (target-1) % 8
            base = 'edb82c00' if marked else ('0' if not i else 'ed0eac00')
            if name == 'mixed':
                base = 'ed2aec00' if i else 'cff54400'
            assert r['W8'] == base and r['latest'] == 'ef5a6a00'
            assert 200000 < r['programmed_us'] < 500000 and re.fullmatch('[a-f0-9]{64}', r['vcl'])
            if not second:
                old = earlier[bus.SUITES.get(name, 'plain')]['reads'][i]
                assert r['W1'] == old['slot'][0]
            else:
                assert r['W1'] == report['mixed']['reads'][i]['W1']
            assert 1000 <= r['delta_us'] < 3000 if late else -37000 < r['delta_us'] < -35000
            written = target if late and target not in run['holes'] else None
            if name == 'unshifted' and not i:
                written = 3
            assert r['written'] == written
            source = written if marked else None
            if name == 'complement':
                source ^= 255
            assert r['source'] == source and r['mark'] == (source if j <= run['coded'] else None)
            cached = None if written is None else marked or (i < (2 if second else 3))
            assert r['cached'] is cached
    for late, base in (('good', 'unshifted'), ('check162', 'base162')):
        for a, b in zip(report[late]['reads'], report[base]['reads']):
            assert a['delta_us']-b['delta_us'] == 38000
    for a, b in zip(report['good']['reads'], report['complement']['reads']):
        assert a['vcl'] != b['vcl']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, help='private parent of runs/ and case logs')
    parser.add_argument('--provenance', type=Path, help='new local per-sample JSON (requires --root)')
    parser.add_argument('--json', action='store_true', help='print observations instead of exact reference comparison')
    args = parser.parse_args()
    if not __debug__ or (args.provenance and not args.root):
        parser.error('enable assertions; --provenance requires private inputs')
    if args.root:
        report, records = {}, {}
        for name in CASES:
            report[name], records[name] = capture(args.root, name)
    else:
        report = json.loads(TRACE.read_text())
    validate(report)
    if args.root and not args.json:
        assert report == json.loads(TRACE.read_text()), 'replay changed: inspect --json'
    if args.provenance:
        with args.provenance.open('x') as out:
            json.dump(records, out, indent=2)
            out.write('\n')
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for name, r in report.items():
            print(r['build'], name, 'PASS', r['takes'], 'turns, coded/shown', r['coded'], r['shown'])


if __name__ == '__main__':
    main()
