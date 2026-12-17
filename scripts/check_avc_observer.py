"""Reconcile virtual clocks, programmed slots, actual reads and closed media, per boot."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

import check_w8_full_movie as full
from check_w8_input_bytes import memory
from check_w8_pixel_audit import marker
from check_w8_selector_input import check_shutdown_log
from check_w8_selector_media import witnesses
from run_avc_observer import observers
from w8_recorded_mov import _nal_parts, _slice, inspect_movie

TRACE = full.TRACE.with_name('avc-observer-phase.json')
NS = 40_002_224
SAMPLES = [1, 13, 25, 37, 49]
MAIN = ('A', 'B', 'C', 'D', 'B0', 'slot', 'Bpc', 'status')
ARMS = (*MAIN, 'A62', 'C62', 'status62')
ENABLED = ('A', 'status', 'Bpc', 'B0')
FIELDS = dict(stop=3, tg=2, sif=3, iip=2, raw=1, dev=2, w1=3, arm=3, sync=4, slot=3)


def fingerprint(lines):
    return sha256(('\n'.join(lines)+'\n').encode()).hexdigest()


def clocks(lines):
    q = {tag: [] for tag in FIELDS}
    for line in lines:
        _, ns, key, *args = line.split()
        assert len(args) == FIELDS[key]
        q[key].append([int(ns), *map(int, args)])
    for events in q.values():
        assert events and [r[0] for r in events] == sorted(r[0] for r in events)
    return q


def period(h, v):
    return ((h & 0xffff)+1)*(v+1)*1000//72


def timeline(q):
    """Derive the deadline before looking for picture matches. All values in virtual ns."""
    arm, = [r for r in q['arm'] if r[1] == 0x440]
    start, _, command, due = arm
    assert command & 1 and not any(r[1] == 0x454 for r in q['arm'])
    h, v = [[v for t, reg, v in q['tg'] if reg == off and t < start][-1]
            for off in (0x3000, 0x3004)]
    assert due-start == period(h, v) == 40_002_222
    ticks, end = q['sync'][:-1], q['sync'][-1]
    assert [r[:3] for r in ticks] == [[due+2+i*NS, i, 0] for i in range(51)]
    assert all(r[4] == 0x200c for r in ticks)
    assert [r[0] for r in q['iip']] == [r[0] for r in q['sif']]
    assert all((h0, v0, p) == (h, v, due-start)
               for t, h0, v0, p in q['sif'] if start < t <= ticks[-1][0])
    assert [r[3] for r in q['slot'] if r[1] == 0xe10] == [0x200c]
    assert start < q['slot'][0][0] < ticks[0][0] and q['slot'][0][1] == 0xe10
    last, = [r for r in q['arm'] if r[1:3] == [0xc00, 0x2000]]
    assert ticks[-1][0] < last[0] < ticks[-1][0]+NS
    assert end[:4] == [last[0]+1_000_000, 51, 1, 0] and end[0] == last[-1]
    return dict(tg=[h, v], arm=start, due=due, tick=ticks[0][0], next=ticks[1][0],
                last=ticks[-1][0], finish=last[0], ending=end[0])


def join_bus(q, rows):
    """FE generation and developed sequence are numbered separately, including missed writes."""
    fe, transfers = [], {}
    for i, row in enumerate(rows):
        if row[:2] == ['BY', 'fe']:
            n, dev, mask, used, size, errors = map(int, row[2:])
            assert (n, dev, mask, size, errors) == (len(fe)+1, n+2, 15, 3435200, 0)
            assert rows[i-1][2:4] == ['raw', str(n)] and rows[i+1][2:4] == ['dev', str(dev)]
            fe.append(used)
        elif row[:2] == ['BY', 'mem']:
            w = memory(row)
            turn = w['turn']
            assert turn not in transfers and w['develop'] == turn+2
            assert rows[i+1][2:6] == ['w1', str(turn), '8', w['base']]
            transfers[turn] = w
        else:
            assert row[0] == 'PX'

    def px(key):
        return [r for r in rows if r[:1] == ['PX'] and r[2] == key]

    for key in ('raw', 'dev', 'w1'):
        assert [(int(r[1]), int(r[3])) for r in px(key)] == [(t//10**6, n) for t, n, *_ in q[key]]
    assert q['raw'] == [[t, i+1] for i, (t, _, _) in enumerate(q['dev'])]
    assert [r[1] for r in q['dev']] == list(range(3, len(fe)+3))
    assert len(set(fe)) == 1 and fe[0] in (1, 2, 4, 8)
    base, = {r[2] for r in q['dev']}
    assert all(int(r[4], 16) == base for r in px('dev'))
    assert list(transfers) == [r[1] for r in q['w1']]
    iip = {(t, a+1) for t, a, _ in q['iip']}
    for (t, n, y, c), row in zip(q['w1'], px('w1')):
        assert (t, n) in iip and q['raw'][n-1][0] < t
        assert [y, c] == [int(a, 16) for a in row[6:8]]
    return dict(fe=fe[0], base=hex(base), raw=q['raw'][0][0], dev=q['dev'][0][1],
                w1=q['w1'][0][0], writes=len(q['w1']), sources=len(fe),
                missing=sorted(set(range(1, q['w1'][-1][1]+1))-set(transfers)))


def reads(q, log, report, data):
    samples = report['video']['samples']
    _, _, matches = witnesses(log, samples)
    result = []
    for m in matches:
        i = m['sample']-1
        ns, _, _, y, _ = q['sync'][i]
        slot = [[r for r in q['slot'] if r[1:3] == [0x43c, index] and r[0] < ns][-1]
                for index in (0, 1)]
        assert ns//10**6 == m['ms'] and y == slot[0][3]
        assert [r[3] for r in slot] == [int(x, 16) for x in m['slot']]
        assert slot[0][0] < slot[1][0] < ns
        latest = [r for r in q['iip'] if r[0] < ns][-1]
        entry = dict(sample=i+1, t=ns, slot=m['slot'], program=[r[0] for r in slot],
                     iip=latest[1]+1, since=ns-latest[0])
        for key in ('previous', 'following'):
            value = m[key]
            if value:
                turn, diff, equal = value
                (t, _, a, b), = [r for r in q['w1'] if r[1] == turn]
                assert [a, b] == [r[3] for r in slot] and diff == t//10**6-m['ms']
                entry[key] = [turn, ns-t, equal]
        sample = samples[i]
        start = sample['pos']
        nal = list(_nal_parts(data[start:start+sample['size']]))[1]
        _, (luma, _, _) = _slice(nal, 1920, 1080)
        code = marker([luma[1920*525+260+200*j] for j in range(8)])
        if m['zero']:
            assert not m['prior_paths'] and code is None
        else:
            assert m['previous'] and entry['previous'][2]
            assert m['prior_paths'][-1] == [1, entry['previous'][0], True]
        result.append(dict(entry, code=code, zero=m['zero']))
    return result


def check_events(key, events):
    build = 'C1.62' if key.endswith('62') else 'C1.70'
    arm = key.removesuffix('62')
    proxy = {'B': 'B0', 'C': 'D'}.get(arm, arm)
    tags = set(observers(proxy, build)[0])
    if proxy in ('Bpc', 'B0'):
        tags -= {'zero', 'second', 'direct'}
    if proxy == 'D':
        tags.remove('setter')
    names = [e[0] for e in events]
    assert set(names) == tags
    if arm not in ('B', 'C'):
        assert all(len(e) == 1 for e in events)
    return [names.count(t) for t in ('status_write', 'changed', 'slot')]


def capture(root, name):
    traced = name.startswith(('T', 'E'))
    key = name[1:] if traced else name
    build, case = ('C1.62', 'record') if key.endswith('62') else ('C1.70', 'nlog_requested')
    folder = root/name/case
    initial = json.loads((folder/'initial.json').read_text())
    assert initial.pop('arm') == key.removesuffix('62') and initial['build'] == build
    model = initial.pop('model')
    assert initial['master'] == full.MASTERS[build] and initial['pin'] == full.PIN
    assert initial['keys'] == 'v@20,r@25,r@28' and len(initial['sha256']) == 10
    rc = int((root/(name+'.rc')).read_text())
    assert rc in (0, 1)
    log = (root/(name+'.log')).read_text()
    check_shutdown_log(log, build, case, True, complete=not rc)
    lines = log.split('Case: ')[-1].splitlines()
    events = [json.loads(x) for x in (folder/'events.jsonl').read_text().splitlines()]
    watches = check_events(key, events)
    movie = root/(name+'.MOV') if rc else folder/'DSC_0001.MOV'
    full.check_card(folder/'card.img', movie)
    report = inspect_movie(movie)
    full.check_clip(full.summarize_report(report))
    traffic = [x for x in lines if x.startswith(('PX ', 'BY '))]
    clocks_log = [x for x in lines if x.startswith('TP ')]
    assert bool(clocks_log) == traced and not any(' phase ' in r for r in traffic)
    row = dict(host=rc, events=len(events), watches=watches,
               event_hash=sha256((folder/'events.jsonl').read_bytes()).hexdigest(),
               media=report['sha256'], traffic=fingerprint(traffic))
    if traced:
        q = clocks(clocks_log)
        if name.startswith('E'):
            row['activation'] = activation(q, lines)
        row.update(clocks=fingerprint(clocks_log), debug=len(q['stop']), first=q['stop'][0],
                   timing=timeline(q), bus=join_bus(q, [x.split() for x in traffic]),
                   reads=reads(q, log, report, movie.read_bytes()))
    else:
        witnesses(log, report['video']['samples'])
        q = {}
    return initial, model, row, q


def activation(q, lines):
    """Replay the two input tests at IIP entry; never infer a transfer from an enable."""
    regs, previous, runs = {}, [0, 0], []
    writes = [[int(v) for v in x.split()[1:]] for x in lines if x.startswith('EN ')]
    assert writes and writes == sorted(writes, key=lambda x: x[0])
    ptr = 0
    for t, *counts in q['iip']:
        assert counts == previous
        while ptr < len(writes) and writes[ptr][0] <= t:
            stamp, off, value = writes[ptr]
            assert stamp != t
            regs[off] = (stamp, value)
            ptr += 1
        for ch in range(2):
            start, bit = regs.get(0x2000+ch*0x100, (0, 0))
            setup, mode = regs.get(0x2608+ch*0x40, (0, 0))
            live = bit & 1 and mode & 255
            if ch == 0 and live and not counts[ch]:
                runs.append([start, setup, t])
            previous[ch] = counts[ch]+1 if live else 0
    assert len(runs) == 4 and runs[2][2] == q['w1'][0][0]
    return runs


def delta(a, b):
    """First unequal event within each named common trace, zero-based; not a global PC trace."""
    def mismatch(k):
        x, y = a[k], b[k]
        for i in range(max(len(x), len(y))):
            u, v = x[i:i+1], y[i:i+1]
            if u != v:
                return [i, *u, *v]
        return None

    return {k: mismatch(k) for k in ('stop', 'tg', 'sif', 'iip')}


PAIRS = (('B', 'C'), ('A', 'status'), ('Bpc', 'B0'), ('A62', 'C62'), ('A62', 'status62'))


def collect(reader):
    models, starts, runs, queues, controls, enables = {}, {}, {}, {}, {}, {}
    for prefix, cases in [('T', ARMS), ('', MAIN[:4]), ('E', ENABLED)]:
        for key in cases:
            initial, model, obs, q = reader(prefix+key)
            assert models.setdefault(prefix or 'base', model) == model
            assert starts.setdefault(initial['build'], initial) == initial
            if prefix == 'T':
                runs[key], queues[key] = obs, q
            else:
                if prefix == 'E':
                    enables[key] = obs.pop('activation')
                assert all(value == runs[key][k] for k, value in obs.items() if k != 'host')
                controls[prefix+key] = obs['host']
    return dict(models=models, initial=starts, runs=runs, control_exits=controls, activation=enables,
                first={a+' vs '+b: delta(queues[a], queues[b]) for a, b in PAIRS})


def validate(data):
    def is_digest(x):
        return bool(re.fullmatch('[a-f0-9]{64}', x))

    models = data['models']
    assert set(models) == {'base', 'T', 'E'} and len(set(models.values())) == 3
    assert all(map(is_digest, models.values()))
    assert set(data['initial']) == set(full.MASTERS)
    for build, a in data['initial'].items():
        assert a['master'] == full.MASTERS[build] and a['build'] == build
        assert a['pin'] == full.PIN and a['keys'] == 'v@20,r@25,r@28'
        assert len(a['sha256']) == 10 and all(map(is_digest, a['sha256'].values()))
        assert {'card.img', 'flash.img', '../scene.bin', '../defaults/factory.bin'} <= set(a['sha256'])
    for k in ('card.img', '../scene.bin'):
        assert len({a['sha256'][k] for a in data['initial'].values()}) == 1
    assert set(data['control_exits']) == set(MAIN[:4]) | {'E'+s for s in ENABLED}
    assert set(data['control_exits'].values()) <= {0, 1}
    runs = data['runs']
    assert set(runs) == set(ARMS)
    counts = dict(A=(0, 2), B=(77, 5274), C=(56, 240), D=(130, 240), B0=(2641, 5274),
                  slot=(3, 8), Bpc=(2637, 5256), status=(2, 16), A62=(0, 2),
                  C62=(56, 249), status62=(2, 16))
    for name, row in runs.items():
        assert row['host'] in (0, 1) and (row['events'], row['debug']) == counts[name]
        arm = name.removesuffix('62')
        assert row['watches'] == [2*int(arm in ('B', 'B0', 'status')),
                                  int(arm in ('C', 'D')), 3*int(arm in ('C', 'D', 'slot'))]
        assert all(is_digest(row[k]) for k in ('traffic', 'media', 'clocks', 'event_hash'))
        time, bus = row['timing'], row['bus']
        assert bus['raw'] < bus['w1'] < time['arm'] and bus['dev'] == 3
        assert bus['base'] == {1: '0x82c00000', 2: '0x8448dc00',
                               4: '0x85d1b800', 8: '0x875a9400'}[bus['fe']]
        assert bus['writes']+len(bus['missing']) <= bus['sources']
        assert time['due']-time['arm'] == period(*time['tg']) == NS-2
        assert time['tick'] == time['due']+2 == time['next']-NS == time['last']-50*NS
        assert time['last'] < time['finish'] < time['last']+NS
        assert time['ending'] == time['finish']+1_000_000
        assert [r['sample'] for r in row['reads']] == SAMPLES
        for r in row['reads']:
            i = r['sample']-1
            assert r['t'] == time['tick']+i*NS
            assert time['arm'] < r['program'][0] < r['program'][1] < r['t']
            assert len(r['slot']) == 2 and int(r['slot'][1], 16)-int(r['slot'][0], 16) == 0x1ffe00
            assert 0 < r['since'] < NS
            assert r['t']-r['since'] == bus['w1']+(r['iip']-1)*NS
            for key, sign in [('previous', 1), ('following', -1)]:
                if key in r:
                    n, dt, match = r[key]
                    assert n not in bus['missing'] and sign*dt > 0 and match == (sign == 1)
            assert r['zero'] == ('previous' not in r)
            if name in ('A', 'C', 'D', 'slot', 'Bpc'):
                assert r['code'] == r['iip'] == 11+i
                assert r['previous'] == [r['code'], r['since'], True]
            elif name in ('B', 'B0', 'status', 'C62'):
                n = (11 if name == 'C62' else 13)+i
                assert r['code'] is None and r['iip'] == n-1
                assert r['following'] == [n, r['since']-NS, False]
                assert r['zero'] == (name != 'C62' or i != 0)
                if not r['zero']:
                    assert r['previous'] == [3, r['since']+7*NS, True]
            else:
                assert name in ('A62', 'status62')
                assert r['code'] is None and r['iip'] == 11+i
                assert r['previous'] == [4+i, r['since']+7*NS, True]

    for left, right in [('B', 'B0'), ('C', 'D')]:
        assert runs[left]['events'] < runs[right]['events']
        exclude = ('host', 'events', 'event_hash')
        assert {k: v for k, v in runs[left].items() if k not in exclude} == {
            k: v for k, v in runs[right].items() if k not in exclude}
    assert runs['A']['events'] == runs['A62']['events'] == 0
    assert runs['A62']['media'] == runs['status62']['media'] != runs['C62']['media']
    assert runs['B']['media'] == runs['status']['media'] != runs['A']['media']
    assert runs['A']['media'] == runs['Bpc']['media'] == runs['C']['media']
    assert set(data['activation']) == set(ENABLED)
    for key, sequences in data['activation'].items():
        assert len(sequences) == 4 and sequences[2][2] == runs[key]['bus']['w1']
        for start, mode, tick in sequences:
            assert max(start, mode) < tick <= max(start, mode)+NS
    assert data['activation']['Bpc'][2][2]-data['activation']['B0'][2][2] == 2*NS
    first = data['first']
    assert set(first) == {a+' vs '+b for a, b in PAIRS}
    for a, b in PAIRS:
        assert first[a+' vs '+b]['stop'] == [0, runs[a]['first'], runs[b]['first']]
    fixed = first['Bpc vs B0']
    assert fixed['tg'] == [0, [11600262984, 12288, 30736853], [11600262992, 12288, 30736853]]
    assert fixed['sif'] is None
    assert fixed['iip'] == [719, [22111064720, 0, 0], [22111064720, 1, 1]]
    assert first['B vs C']['sif'] == [
        353, [11656733336, 30736853, 2555, 16685000], [11656733336, 30736853, 2553, 16671944]]
    assert first['B vs C']['iip'] == [354, [11673418336, 0, 0], [11673405280, 0, 0]]
    b, c = [runs[k]['reads'][0] for k in 'BC']
    assert c['previous'][1]-b['following'][1] == NS+(c['since']-b['since']) == 40_770_080


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, help='independent boot directories with adjacent .log and .rc')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('enable assertions')
    observed = collect(lambda name: capture(args.root, name)) if args.root else json.loads(TRACE.read_text())
    validate(observed)
    if args.json:
        print(json.dumps(observed, separators=(',', ':')))
    else:
        if args.root:
            assert observed == json.loads(TRACE.read_text()), 'replay changed: inspect --json'
        print('PASS:', 'private clock, media and control replay' if args.root else 'public clock witnesses only')


if __name__ == '__main__':
    main()
