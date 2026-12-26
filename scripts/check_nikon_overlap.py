"""One C1.62 cold withdrawal. Separate live properties, programmed pixels and publication."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from check_nikon_producer import (EDGE, KEYS, NS, OFF, color, cycles, ddc, fidelity, frames, life,
                                  master, observed, one, order, pick, require, snapshot,
                                  verify_flow, verify_transport, windows)
from w8_recorded_mov import inspect_movie

BUILD = 'C1.62'
QUALIFIED = [1, 0, 1, 0]
UNQUALIFIED = [0, 0, 1, 0]


def overlap(rows, pointer, decisions):
    """The first allowed cache and the second upper recheck both still see typed N-Log."""
    live = [s for s in rows if s['t'] >= EDGE]
    k1, k2, internal = pick(live, 'key')
    c1, c2 = pick(live, 'condition')
    r1, r2 = pick(live, 'result')
    handler, fall, intent, request, admit, opener, start, depth, clear, stop = (
        one(live, k) for k in ('handler', '0x3300', 'intent', 'before_request', 'admit', 'opener',
                               'accepted', '0x16a5', '0x1688', 'finished'))
    before = pick([s for s in rows if s['t'] < EDGE], 'commit')[-1]
    early, confirm, after = pick(live, 'commit')
    phases = pick(rows, 'phase')
    judge = one([s for s in live if s['phase'] == 2], 'judge')
    calls, selects, resolved = (pick(live, tag) for tag in ('dispatch_in', 'selector', 'resolved'))
    require([s['phase'] for s in phases] == list(range(8)) and
            [s['args'] for s in (k1, k2, internal)] == [[0, 1], [0, 1], [2, 5]] and
            all(t <= s['t'] < t+100_000_000 for s, t in zip((k1, k2), (36086000000, 36350000000)))
            and handler['report'] == [0, 18] and fall['0x3300'] == 0, 'not the two-key withdrawal')
    require([s['stack'][9] for s in calls] == [0x1053e155, 0x1054019d]
            and len(resolved) == 2 and [s['value'] for s in selects] == [1, 1], 'different resolver callers')
    order(before, k1, c1, r1, handler, fall, early, k2, c2, r2, intent, phases[0], phases[1],
          request, judge, confirm, admit, opener, start, phases[2], calls[0], selects[0], resolved[0], depth,
          clear, one(live, 'profile'), calls[1], selects[1], resolved[1], internal, phases[3], stop,
          *phases[4:7], after, phases[7])
    require([s['report'] for s in pick(rows, 'handler')] == [[1, 18], [0, 18]]
            and [s['0x1688'] for s in pick(rows, '0x1688')] == [1, 0]
            and all(snapshot(s) == s['snap'] == QUALIFIED for s in (before, k1, c1, handler))
            and all(snapshot(s) == s['snap'] == UNQUALIFIED for s in live if early['t'] <= s['t'] < depth['t'])
            and all(snapshot(s) == OFF for s in live if s['t'] >= clear['t'])
            and after['snap'] == OFF, 'live profile and snapshot differ')
    dest = before['dest']
    for commit, pair, words in ((before, [0, 512], [1, 1, 0]), (early, [1, 0], [1, 1, 0]),
                                (confirm, [1, 0], [1, 1, 0]), (after, [1, 0], [0, 0, 0])):
        require(not commit['mode'] and commit['dest'] == dest and commit['source'] == before['source']
                and commit['pair'] == pair and commit['words'][11:14] == words
                and not commit['words'][42], 'different cache or gate')
    require([d['cache'] for d in decisions] == [[dest, 0, 512], [dest, 1, 0]]
            and request['regs'][0] == pointer and judge['regs'][:2] == [0, 1]
            and judge['regs'][14] == 0x104597bb and admit['regs'][0] == dest
            and not admit['inhibit'] and opener['preset'] == [1, 2, 0], 'admission')
    return dict(cache=early['t'], condition=c2['t'], intent=intent['t'], admit=admit['t'],
                accepted=start['t'], clear=clear['t'], internal=internal['t'], stop=stop['t'])


def store_pair(job):
    require(job['pitch'] == 3024 and len(job['stores']) == 2 and
            [s['ring'] for s in job['stores']] == [0, 1] and
            len({int(s['y'], 16) for s in job['stores']}) == 2 and
            all(s['time'] == job['time'] and s['rows'] == [1130, 565] and
                int(s['c'], 16) == int(s['y'], 16)+1130*3024 for s in job['stores']),
            'wrong W8 plane pair')

    # Compare only bytes written by this job, not pitch padding or later reuse.
    starts = sorted(int(store[plane], 16) + row * job['pitch']
                    for store in job['stores']
                    for plane, height in zip(('y', 'c'), store['rows'])
                    for row in range(height))
    require(all(b - a >= 2014 for a, b in zip(starts, starts[1:])),
            'overlapping W8 active rows')


def population(active, writes, reads, nals):
    """O only. A W1 miss is not evidence that either W8 store may be absent."""
    require([(j['raw'], j['dev']) for j in active] == [(g, g+3) for g in range(145, 166)],
            'changed live interval')
    expected = []
    for j in active:
        store_pair(j)
        g = j['raw']
        if g in (153, 157, 161, 165):
            continue
        missed = g in (145, 149)
        expected.append((j['dev'], g, None if missed else g,
                         'no_same_develop_store' if missed else 'matched_scope'))
    require([(w['develop'], w['raw_candidate'], w['marker'], w['status'])
             for w in writes if w['develop'] >= active[0]['dev']] == expected,
            'different W1 population')
    require(len(nals) == 329 and list(reads) == list(range(0, 329, 15))
            and [k for k, v in reads.items() if v['writer'] is not None] == [0]
            and 47*NS < nals[-1][0] <= 48*NS, 'different IDR or emission population')


def picture(job, w, read, start, clear, stop):
    """An IDR from old data or a diagnostic-only DI tap is not a new picture."""
    g = job['raw']
    require(start < clear < job['time'] <= w['time'] < read['time'] < stop
            and read['generation'] == w['raw_candidate'] == w['marker'] == g
            and w['status'] == 'matched_scope' and read['pair'] == w['pair']
            and read['planes'] == w['planes'] and read['slot'] == 0
            and len(read['programmed']) == len(read['pair']) == 2
            and all(start < t < read['time'] and p == int(a, 16)
                    for (t, p), a in zip(read['programmed'], read['pair'])), 'not a fresh bound IDR')
    store_pair(job)


def recorded_pair(data, dev, job, before):
    """Require the sealed row transactions on both rings, not just two summaries."""
    store_pair(job)
    selected = data[:before]
    writes = selected[selected['kind'] == color.lineage.STORE+128+dev]
    expected = np.sort(np.concatenate([int(s['y'], 16)+np.arange(1695)*job['pitch']
                                       for s in job['stores']]))
    require(len(writes) == len(expected) and np.all(writes['dev'] == dev)
            and np.all(writes['size'] == 2014) and np.all(writes['ns'] == job['time'])
            and np.array_equal(np.sort(writes['addr']), expected), 'missing sealed ring rows')


def replay(root, cfg, model, lines, jobs, w, *, index=0):
    dev = w['develop']
    job = jobs[dev]
    g = job['raw']
    sample = color.render(lines, job, g)
    regs = (root/f'regs-{g}.bin').read_bytes()
    require(color.digest(regs) == job['registers'], 'register substitution')
    with TemporaryDirectory() as tmp:
        lib, exe = color.compile_replay(model, Path(tmp))
        scene = color.marked_scene((root/'replay/scene.bin').read_bytes(), cfg['initial']['../scene.bin'])
        raw = color.render_scene(lib, scene, sample, g)
        frame = subprocess.check_output([exe], input=regs+raw)
    y = color.color.COLD_Y
    require(len(frame) == y*3//2 and [color.digest(v) for v in (raw, frame[:y], frame[y:])] == job['hashes'],
            'different FE or MIPU replay')
    lineage = color.lineage
    seals = [(int(r[2]), int(r[3]), r[4]) for r in map(str.split, lines) if r[:2] == ['JR', 'seal']]
    data = lineage.sealed(root, seals)
    bus = w['bus']
    row = dict(develop=dev, iip_turn=bus['turn'], w8_base=bus['base'], w1_ns=w['time'],
               bytes=bus['bytes'], pitch=job['pitch'], stores=job['stores'], generation=g)
    proof = lineage.observe(data, row, lines, None, lineage.producer_calls(lines), jobs, {})
    require(proof['reader'] == 3 and not proof['mixed_rows'], 'not the shared IIP route')
    recorded_pair(data, dev, job, proof['read_events'][0])
    surface = (root/f'w1-{dev}.bin').read_bytes()
    require(len(surface) == color.W1_Y*3//2 and surface == (root/f'input-{index}.bin').read_bytes()
            and w['planes'] == [color.digest(surface[:color.W1_Y]), color.digest(surface[color.W1_Y:])]
            and w['taps'] == [surface[1920*525+260+200*i] for i in range(8)], 'different W1 planes')
    return color.digest(surface), proof['read_count']


def published(path, folder, reads, nals, digest):
    fidelity.cold.check_card(folder/'card.img', path)
    report = inspect_movie(path)
    media = fidelity.cold.verify_fhd(report)
    timeline = fidelity.publication(report['video']['samples'], path.read_bytes(), reads, nals)
    require(media['coded'] == len(timeline) == 15 and not timeline[0]['presented']
            and media['presented'] == 14 and media['distinct_idrs'] == 1
            and all(s['source_read'] == 1 and s['generation'] == 155 for s in timeline),
            'different publication or source')
    color.lineage.decoded(path, timeline, {1: digest})
    return media


def check(root, model):
    cfg, folder, lines, rows = observed(root, BUILD)
    run = json.loads((folder/'run.json').read_text())
    require(cfg['arm'] == 'drop' and cfg['schedule'] == 'single_162' and run['keys'] == KEYS['single_162']
            and cfg['settings'] == list(map(list, ddc.request(1, 10, 'nlog')))
            and [s for s in lines if s.startswith('LAB-HPD ')] == ['LAB-HPD 1 22000', 'LAB-HPD 0 36000']
            and not any(l.startswith(('PR ', 'BR ')) for l in lines)
            and [l for l in lines if l.startswith('expeed6.keys: movie-record ')] ==
            [f'expeed6.keys: movie-record {edge} at {t} s'
             for t, edge in zip(('36.086', '36.186', '36.350', '36.450'), ('down', 'up')*2)],
            'not the single overlap guest')
    trace = list(map(json.loads, (folder/'ddc.jsonl').read_text().splitlines()))
    verify_transport([r for r in trace if r[0] != 'handler' or r[2]['report'][0]])
    times = overlap(rows, verify_flow(run['events'], BUILD), life.decisions(trace, False))
    times.update(life.close_times(lines, BUILD, times['stop']))
    require(times['stop'] < times['fs_close'] < times['close'] < pick(rows, 'phase')[-1]['t'],
            'not a timely closure')
    image = master(folder, BUILD)
    epochs = cycles(lines, 1, windows(lines, BUILD, image))
    jobs, writes, reads, nals = fidelity.traffic(lines, False, long_session=True, unbound=[])
    wide, narrow, _ = frames(root, lines, BUILD, image, 'nlog', traffic=(jobs, writes))
    require(not narrow and [e['name'] for e in epochs] == ['nlog', 'off']
            and epochs[0]['t'] == wide[0]['time'] < EDGE and
            wide[-1]['time'] < epochs[0]['off']['t'] < epochs[0]['end'] < times['stop'] < epochs[1]['load'],
            'not one surviving log stream')
    active = [j for j in wide if times['accepted'] < j['time'] < times['stop']]
    population(active, writes, reads, nals)
    require([tuple(map(int, s.split()[1:])) for s in lines if s.startswith('FE34 ')
             and times['accepted'] < int(s.split()[1]) < epochs[0]['end']] ==
            [(j['time'], j['raw'], 2022, 1138, 15) for j in active]
            and [j for j in active if j['time'] < times['clear']] == active[:4],
            'changed live interval')
    require(run['events'].count(['enqueue', 1]) == 19 and
            sum(times['accepted'] < t < times['stop'] for t, _ in nals) == 20
            and sum(t < times['close'] for t, _ in nals) == 23,
            'enqueue, STOP or file close boundary')
    w = writes[reads[0]['writer']]
    dev = w['develop']
    require(dev == 158 and jobs[dev]['raw'] == 155 and reads[0]['latest_raw'] == 156,
            'wrong or newest-by-assumption source')
    picture(jobs[dev], w, reads[0], times['accepted'], times['clear'], times['stop'])
    digest, count = replay(root, cfg, model, lines, jobs, w)
    controls = (root/'input-4.bin').read_bytes()
    require([l for l in lines if l.startswith('DI ') and l.split()[2] in ('0', '4')] ==
            ['DI %d 0 0 %s %s %s' % (reads[0]['time'], *w['pair'], digest),
             'DI %d 4 36 a08c9800 a0ac9600 %s' % (nals[4][0], color.digest(controls))]
            and controls == (root/'w1-151.bin').read_bytes()
            and color.digest(controls) != digest and 4 not in reads, 'different DI witness')
    movie, = folder.glob('*.MOV')
    media = published(movie, folder, reads, nals, digest)
    host = ddc.host_status(cfg)
    require(host == 'PASS', 'host failure')
    return dict(host=host, guest='PASS', times=times, raw=155, develop=dev, jobs=len(active),
                typed_overlap=4, read_events=count, frame=digest, frame_time=jobs[dev]['time'],
                w1=w['time'], load=reads[0]['time'], media=media, emitted=len(nals),
                w1_scope=dict(Counter(w['status'] for w in writes if w['develop'] >= 148)))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('capture', type=Path)
    cli.add_argument('--model', type=Path, required=True)
    args = cli.parse_args()
    print(json.dumps(check(args.capture, args.model), sort_keys=True))
