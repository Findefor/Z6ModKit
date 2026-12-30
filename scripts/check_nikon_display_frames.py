"""One display boot: distinguish producer, enqueue, bank, consumption, staging and presentation."""
import argparse
from collections import Counter
import json
from pathlib import Path
from unittest.mock import patch

import numpy as np

import check_nikon_decision_file as movie
import check_nikon_decision_frames as frames
import check_nikon_decision_graph as graph
import check_nikon_rec as rec
from check_nikon_stream import color, ddc, fidelity, one, prod, require
from nikon_display_packets import sites

# Pin the passive observer separately from the other replay tools.
OBSERVER = '644328271cda0595b41c49b17335784e75b1dc4f4323935fcec38393d781dd54'
PC_HASHES = ('73854fcee553a622d5bf00939343541b50affb73cc5714acf30ab3bd86e32e27',
             '75093360900db9d89a261015ee23dfed5ecef82325150d259c36e5847554c264')
INPUTS = {
    ('C1.70', 'off'): '81144f919820e3ed316d93118ff724df50305d681879cbe525923eba573e0ab1',
    ('C1.62', 'off'): '2be3efe31447fac547b705fcf9c36565c2793d0cc7a416208bf0df537100715c',
    ('C1.62', 'nlog'): 'fecd0da65511a11a62d599a655f389e7ec4be4007f42635f50fc6578a06e5edd',
}
CASES = {'A': ('late', 'after_wide', 'off', (35000, 38000)),
         'B': ('drop', 'after_wide', 'off', (35000, 38000)),
         'H': ('late', 'two_gops', 'off', (39000, 40300)),
         'R': ('drop', 'single_162', 'nlog', (36086, 36350))}


def stock(build, image):
    worker = frames.stock(build, image)
    i = int(build == 'C1.62')
    pcs = [*sites(i).values(), (0x1035c98c, 0x1035ba38)[i]]
    signature = fidelity.digest(b''.join(p.to_bytes(4, 'little')+image[p-frames.BASE-4:p-frames.BASE+8]
                                       for p in sorted(pcs)))
    require(signature == PC_HASHES[i], 'different observer addresses or stock instructions')
    return dict(worker=worker, pc_signature=signature)


def condition(case, cfg, run, spec, lines):
    arm, schedule, tone, buttons = CASES[case]
    expected = dict(after_wide='v@20,r@35,r@38', two_gops='v@20,r@39,r@40.30',
                    single_162='v@20,r@36.086,r@36.35')
    require(cfg['binary'] == OBSERVER and (case != 'R' or cfg['build'] == 'C1.62')
            and fidelity.digest(json.dumps(cfg['initial'], sort_keys=True).encode()) == INPUTS[cfg['build'], tone]
            and cfg['arm'] == arm and cfg['schedule'] == schedule and run['keys'] == expected[schedule]
            and cfg['settings'] == list(map(list, ddc.request(1, 10, tone)))
            and spec['observer'] == ('stop' if case == 'H' else 'wire') and spec['deadline'] == 37600
            and fidelity.digest(json.dumps(spec['timed']).encode()) ==
            '5c9038ae1ac4e0cce1cc73060844706bfaa34bf800a66d9d8b04b0f3901bbe20'
            and [l for l in lines if l.startswith('LAB-HPD ')] ==
            ['LAB-HPD 1 22000', 'LAB-HPD %d 36000' % (arm == 'late')]
            and [l for l in lines if l.startswith('expeed6.keys: movie-record ')] ==
            [f'expeed6.keys: movie-record {edge} at {(ms+delay)/1000:.3f} s'
             for ms in buttons for edge, delay in [('down', 0), ('up', 100)]],
            'wrong experiment or mixed inputs')


def session(root, case):
    build = json.loads((root/'replay/fixture.json').read_text())['build']
    with patch.object(prod, 'EXPECTED', OBSERVER):
        if case == 'H':
            cfg, folder, lines, rows = movie.manual_session(root, build)[:4]
        elif case == 'R':
            cfg, folder, lines, rows = movie.stream.envelope(root)[:4]
        else:
            cfg, folder, lines, rows = prod.observed(root, build)
    run = json.loads((folder/'run.json').read_text())
    spec = json.loads((root/'replay/stream.json').read_text())
    condition(case, cfg, run, spec, lines)
    require(ddc.host_status(cfg) == 'PASS' and not any(l.startswith(
        ('DC36 fault', 'LN fault', 'PR ', 'BR ')) for l in lines), 'host or probe error')
    trace = list(map(json.loads, (folder/'ddc.jsonl').read_text().splitlines()))
    prod.verify_transport([r for r in trace if r[0] != 'handler' or r[2]['report'][0]])
    require([s['report'] for s in prod.pick(rows, 'handler')] ==
            [[1, 18]]+[[0, 18]]*(cfg['arm'] == 'drop'), 'wrong HPD receiver')
    events = run['events']
    start, stop = (one(rows, k)['t'] for k in ('accepted', 'finished'))
    if case in ('A', 'B'):
        require(start < 36_000_000_000 < stop and [s['args'] for s in prod.pick(rows, 'key')] ==
                [[0, 1], [0, 1]] and [s['phase'] for s in prod.pick(rows, 'phase')] == list(range(8)),
                'wrong REC interval')
    if ['fs_close'] in events:
        prod.verify_flow(events, build)
    else:
        prod.open_flow(events[:events.index(['stop', 0])], build)
        require(not list(folder.glob('*.MOV')), 'MOV without closure')
    return cfg, folder, lines, rows, events, start, stop


def stop_input(rows, case, i):
    """Report the actual key, not an inferred causal bridge through unobserved UI code."""
    start, stop = (one(rows, k) for k in ('accepted', 'finished'))
    keys = prod.pick(rows, 'key')
    key = keys[-1]
    phase = prod.pick(rows, 'phase')[3]
    during = [s for s in rows if start['t'] < s['t'] < stop['t']]
    can = one([s for s in during if s['t'] > key['t']], 'can')
    internal = case == 'R'
    require([s['args'] for s in keys] == [[0, 1], [0, 1]]+[[2, 5]]*internal
            and prod.pick(during, 'key') == [key] and key['phase'] == phase['phase'] == 3
            and key['cpu'] == can['cpu'] == 0 and not can['regs'][0]
            and key['regs'][14] == (0x1020d26d, 0x1020d23f)[i]
            and key['regs'][0] == can['regs'][5] == (0xc1819614, 0xc18193b4)[i]
            and stop['phase'] == 4 and stop['regs'][0] == 0, 'foreign stop input or phase')
    prod.order(start, key, can, phase, stop)
    result = dict(key=key['t'], args=key['args'], transition=phase['t'])
    if internal:
        decision = one([x for x in during if x['regs'][0] == 4], 'decision')
        dispatch = rows[rows.index(decision)-1]
        require(dispatch['tag'] == 'dispatch' and decision['phase'] == 3
                and decision['cpu'] == dispatch['cpu'] == 1
                and dispatch['regs'][0] in range(0xc23e06a4, 0xc23e06a4+36*80, 36)
                and dispatch['regs'][1] == decision['regs'][1] == 0x103eed7f
                and dispatch['regs'][14] == 0x10228aad and decision['regs'][14] == 0x103eed85,
                'different movie owner read')
        prod.order(keys[1], start, dispatch, decision, key)
        result['owner4'] = decision['t']
    else:
        ns = CASES[case][3][1]*1_000_000
        require(ns <= key['t'] < ns+100_000_000, 'not the manual stop window')
    return result


def continuity(timeline, sources):
    """A fresh FE generation at *each* presentation; not IDR cadence or distinct addresses."""
    by_sample = {s['index']+1: s for s in sources}
    shown = [t for t in timeline if t['presented']]
    generations = []
    missing = False
    last = None
    failure = None
    for t in shown:
        s = by_sample[t['source_read']]
        if not s['verified']:
            missing = True
            continue
        generation = s['raw']
        if last is not None and generation <= last and failure is None:
            failure = t['sample']
        generations.append(generation)
        last = generation
    status = 'FAIL' if failure is not None else 'BLOCKED' if missing or len(shown) < 2 else 'PASS'
    return dict(status=status, first_nonadvancing_sample=failure, presentations=len(shown),
                verified_presentations=len(generations), generations=len(set(generations)))


def visible(timeline, sources):
    counts = Counter(t['source_read'] for t in timeline if t['presented'])
    require([s['index'] for s in sources] == [i for i, t in enumerate(timeline) if t['kind'] == 'I_PCM'],
            'missing sync or extra input')
    for s in sources:
        k = s['index']
        require(s['load'] == timeline[k]['ns'], 'different load')
        s.update(shown=counts[k+1], idr_presented=timeline[k]['presented'])
    pair, why = movie.stream.pair_verdict(sources)
    shown = pair == 'PASS' and all(s['shown'] for s in sources[:2])
    if not shown and pair == 'PASS':
        why = 'no presentation of one source'
    return dict(coded_pair=pair, visible_pair='PASS' if shown else 'FAIL', reason=why,
                visible_verified=len({s['digest'] for s in sources if s['shown'] and s['verified']}),
                continuity=continuity(timeline, sources))


def publication(folder, lines, build, reads, nals, start, stop, sources):
    closing = prod.life.close_times(lines, build, stop)
    path, = folder.glob('*.MOV')
    fidelity.cold.check_card(folder/'card.img', path)
    report = movie.stream.inspect_movie(path)
    media = rec.media_result(report)
    timeline = fidelity.publication(report['video']['samples'], path.read_bytes(), reads, nals)
    require(start < timeline[0]['ns'] <= timeline[-1]['ns'] < closing['fs_close'],
            'publication outside guest interval')
    published = [s for s in sources if s['index'] < len(timeline)]
    color.lineage.decoded(path, timeline, {s['index']+1: s['digest'] for s in published})
    return dict(close=closing['close'], media=media, skips=sum(t['kind'] == 'P_SKIP' for t in timeline),
                **visible(timeline, published))


def unresolved(root, lines, jobs, w, frame, *, writer_limit=4):
    """Even if a marker cannot identify a unique source, check what the sealed reads observed."""
    dev, bus = w['develop'], w['bus']
    job = jobs[dev]
    require(frame == (root/f'w1-{dev}.bin').read_bytes() and
            [frame[1920*525+260+200*j] for j in range(8)] == w['taps'], 'unbound W1 bytes')
    seals = [(int(r[2]), int(r[3]), r[4]) for r in map(str.split, lines)
             if r[:2] == ['JR', 'seal'] and int(r[2]) <= dev]
    lineage = color.lineage
    # Negative census only: a prior W2/W4 output can have no preceding W3
    # in the same turn. Do not assign those bytes to a RAW via its W1.
    data = lineage.sealed(root, seals)
    base = int(bus['base'], 16)
    pos = np.flatnonzero((data['dev'] == dev) & (data['kind'] < lineage.SEAL))
    require(len(pos) == 75090 and pos[-1]-pos[0]+1 == len(pos) and data[-1]['dev'] == dev
            and data[-1]['addr'] == base and np.all(data[pos[0]:]['ns'] == w['time'])
            and np.all(data[pos[0]:]['turn'] == bus['turn']), 'unbound reader or journal tail')
    prior, reads = data[:pos[0]], data[pos]
    proof = lineage.census(prior, reads, base, dev, job['pitch'])
    require(proof['buckets'] == bus['bytes'][:7] and not bus['bytes'][8], 'different read census')
    completed = lineage.producer_calls(lines)
    for writer in proof['writers']:
        if writer['window'].startswith('W') and writer['develop']:
            g, t = writer['develop'], writer['turn']
            call = completed[g, t, int(writer['window'][1:])]
            lineage.bind_output(prior, writer, call, jobs[g], w['time'])
    return dict(mixed_rows=proof['mixed_rows'], buckets=proof['buckets'], reads=len(pos),
                writers=proof['writers'][:writer_limit])


def pictures(root, cfg, model, lines, jobs, writes, reads, nals, start, stop, image, tone, selected):
    results = []
    prior = None
    for k in (n for n in reads if n in selected):
        read = reads[k]
        source, frame = movie.stream.source(root, cfg, model, lines, jobs, writes, read, start, stop,
                                           k, image, tone=tone)
        source['vcl'] = nals[k][1]
        if read['writer'] is not None:
            w = writes[read['writer']]
            job = jobs[w['develop']]
            source.update(status=w['status'], candidate=job['raw'], w1_ns=w['time'], marker=w['marker'],
                          w8=job['stores'], pitch=job['pitch'], raw_sha256=job['hashes'][0])
            if not source['verified']:
                source['journal'] = unresolved(root, lines, jobs, w, frame)
        if prior is not None:
            source.update(changes=movie.stream.contrast(prior, frame),
                          regions=movie.marker_regions(prior, frame))
        prior = frame
        results.append(source)
    return results


def registration(rows, lines, build, first, start, stop, reads, jobs):
    """Match the setup and release, not the numerical mode or job address alone."""
    seq = [r for r in rows if r['t'] > 31_500_000_000]
    begin = prod.pick(seq, 'stream_init')[0]
    pos = seq.index(begin)
    mode = {'nlog': 21, 'off': 11}[first['name']]
    graph.route.activation([prod.pick(seq[:pos], 'refresh')[-1], prod.pick(seq[:pos], 'job_input')[-1],
                            *seq[pos:pos+3]], build, mode)
    publish = seq[pos+2]
    halt = first.get('off', {}).get('t', 48_000_000_000)
    release = [s for s in prod.pick(seq, 'stream_end') if s['regs'][0] == 9 and s['t'] < halt]
    require(len(release) == int('off' in first) and publish['t'] < first['t'] < start < halt,
            'no unique stream epoch')
    before = release[0]['t'] if release else halt
    active = [s for s in seq if publish['t'] <= s['t'] < before]
    require(not any(s['tag'] in ('stream_init', 'stream_builder', 'stream_end')
                    or s.get('registered9', 1) != 1 for s in active)
            and all(s['regs'][0] == 9 and s['regs'][3] == begin['regs'][1]
                    for s in prod.pick(active, 'stream_publish')), 'different job instance')
    reg = dict(init=begin['t'], publish=publish['t'])
    end = graph.anchor(lines, release[0])['index'] if release else len(lines)
    reg['witnesses'] = graph.continuous(lines, rows, build, reg, end)
    if release:
        require(release[0]['registered9'] == 1 and release[0]['regs'][4] == mode, 'wrong release')
        reg['release'] = before
    owner = first['start']['regs']
    active_jobs = [j for j in jobs.values() if first['t'] <= j['time'] < halt]
    new = [j for j in active_jobs if reads[0]['time'] < j['time'] < min(stop, before)]
    return dict(reg, mode=mode, slot=hex(begin['regs'][1]), request=hex(owner[6]),
                queue=hex(owner[9]), new_before_release=len(new),
                new_after_px0=sum(reads[0]['time'] < j['time'] < stop for j in active_jobs),
                latest_before_px15=max(j['raw'] for j in active_jobs if j['time'] < reads[15]['time']),
                live_at_px15=reads[15]['time'] < min(before, halt), halt=first.get('off', {}).get('t'))


def packets(lines, events, build, start, stop, reads, jobs, writes, taken, *, first_pair_only=False):
    i = int(build == 'C1.62')
    tp = [s.split() for s in lines if s.startswith('TP ')]
    stamps = [int(r[1]) for r in tp if r[2] == 'stop' and r[4:] == [str(frames.owner.PC['enqueue'][i]), '0']]
    entries = frames.owner.queues(events, stamps)
    slots = [tuple(map(int, (r[1], r[4], r[5]))) for r in tp if r[2:4] == ['slot', '1084']]
    groups = frames.banks(entries, slots)
    receipts = [s.split() for s in lines if s.startswith('OW ')]
    syncs = [int(r[1]) for r in tp if r[2] == 'sync']
    selected = {}
    for k, read in reads.items():
        group, owner = frames.selected(groups, slots, k, read)
        if k >= 30 and first_pair_only:
            continue
        require(group == k//3 and owner['ordinal'] == k+3 and k+3 < len(syncs),
                'stale bank or no receipt deadline')
        ack = frames.owner.receipt(group, syncs[k+2], syncs[k+3], receipts[2*group:2*group+2])
        record = frames.load(k, read, owner, jobs, writes, start, stop)
        prior = [p for p in entries[:owner['ordinal']-1] if p['pair'] == owner['pair']]
        takes = [t for t in taken if t['y'] == owner['pair'][0] and t['ns'] < read['time']]
        require(not any(p['pair'] == owner['pair'] and p['ns'] < read['time']
                        for p in entries[owner['ordinal']:]), 'competing owner at consumption')
        record.update(bank=group+1, previous=[p['ordinal'] for p in prior], ack=ack,
                      last_take=takes[-1] if takes else None)
        selected[k] = record
    require(start < stamps[0] and selected[0]['packet'] == 3 and selected[15]['packet'] == 18,
            'unexpected selected packet')
    return entries, groups, selected


def refill(hits, entries, groups, i):
    """SC35 covers executed FIFO attempts; the MMIO and descriptor observers independently see pointers."""
    offers, pops, sends = (prod.pick(hits, tag) for tag in ('offer', 'pop', 'encode'))
    require(len(entries) >= 21 and len(offers) >= 21 and len(pops) >= 21 and len(sends) >= 7,
            'missing direct input observations')
    for n, (offer, pop) in enumerate(zip(offers[:21], pops[:21])):
        send = sends[n//3]
        y, c = entries[n]['pair']
        r = pop['regs']
        require(offer['cpu'] == pop['cpu'] == send['cpu'] == 1
                and offer['regs'][3] == n+1 and offer['regs'][1] != n+1
                and offer['regs'][2] == (0xc1d41ca8, 0xc1d3f228)[i]
                and offer['pos'] < pop['pos'] < send['pos']
                and (n < 3 or sends[n//3-1]['pos'] < pop['pos'])
                and r[7] == n % 3 and r[4] == 1 and r[14] == (0x103deb65, 0x103ddc8d)[i]
                and pop['ptr'] == r[13]+0x30 and r[13] == send['regs'][13]
                and pop['data'] == [0x04380780, y, 1920, c, 1920], 'failed, foreign or mismatched pop')
    for n, send in enumerate(sends[:7]):
        require(send['regs'][:3] == [3110400, 1920, 3] and send['ptr'] == send['regs'][3] == send['regs'][13]+4
                and send['data'] == [v for e in groups[n] for v in (3110400, *e['pair'])],
                'descriptor disagrees with MMIO')
    return [p['regs'][4] for p in pops[18:21]]


def callback(words, digest, expected):
    units = frames.boundary.chunks(words[1:], 3)
    require(len(units) == words[0] and [k & 255 for k, _, _ in units] in ([9, 1], [9, 7, 8, 5])
            and all(a[1]+a[2] == b[2] for a, b in zip(units, units[1:]))
            and digest == ['VC35', '%x' % units[-1][2], '%x' % units[-1][1], expected],
            'changed callback descriptor or VCL')
    return units


def delivery(lines, nals, hits, i, published):
    """Join callback, ring slot, branch, 196-byte staging copy and guest writer by occurrence."""
    def take(tag):
        return prod.pick(hits, tag)

    def state(row):
        s = lines[row['pos']-1].split()
        require(s[:2] == ['IN35', '%x' % sites(i)[row['tag']]] and len(s) == 11
                and int(s[3], 16) == (0xc1d41b08, 0xc1d3f088)[i]
                and row['cpu'] == 1, 'missing or unrelated worker state')
        return [int(v, 16) for v in [s[2], *s[4:7]]]

    shift = (0x2a80, 0)[i]
    emitted = [j for j, s in enumerate(lines) if s.startswith('VF ') and s.split()[2] == 'nal']
    results = [s for s in take('result') if len(s['data']) > 2]
    ring, tests, copies, thresholds = map(take, ('copied', 'test', 'stage', 'threshold'))
    require(len(emitted) == len(nals) and len(results) == sum(s.startswith('VC35 ') for s in lines)
            and len(results) >= len(copies) == len(thresholds) >= published >= 30
            and min(len(tests), len(ring)) >= len(copies), 'incomplete staging path')
    spans, packed = [], []
    for k, x in enumerate(results):
        units = callback(x['data'], lines[x['pos']+1].split(), nals[k][1])
        require(x['cpu'] == 1 and emitted[k] < x['pos'] < (emitted[k+1] if k+1 < len(emitted) else len(lines))
                and len(units) == (4 if k % 15 == 0 else 2), 'callback not bound to emission')
        if k >= len(copies):
            continue
        r, test, c, q = ring[k], tests[k], copies[k], thresholds[k]
        require(x['pos'] < r['pos'] < test['pos'] < c['pos'] < q['pos']
                < (results[k+1]['pos'] if k+1 < len(results) else len(lines))
                and r['cpu'] == c['cpu'] == 1 and r['ptr'] == 0xc1d3f4d8+shift+196*(k+1)
                and r['regs'][4] == k+1 and r['regs'][7] == 0xc1d3f4d0+shift
                and r['data'] == x['data'] == c['data'] and test['regs'][5] & 0x40
                and state(test) == [test['regs'][0], k+1, k, k % 15] and test['regs'][0] < 6
                and c['regs'][:3] == [0xc1d47ea8+shift+196*(k % 15), r['ptr'], 196]
                and q['regs'][1:3] == [k % 15+1, 15] and state(q)[1:] == [k+1, k+1, k % 15+1],
                'ring, staging or threshold mismatch')
        spans.append([units[0][2], sum(u[1] for u in units), 0, 0])
        packed.append([units[-1][2]-units[0][1], units[0][1]+units[-1][1], int(k % 15 == 0)])
    notices = [x for x in take('notice') if x['regs'][0] == 0x420c0003]
    accepted, writers, queued, requests, files, containers, stored = map(
        take, ('accepted', 'writer', 'queued', 'request', 'file', 'container', 'stored'))
    require(len(requests) == len(files) <= len(notices) == len(accepted) == len(writers) == len(queued)
            and len(containers) == len(stored) == published
            and [s['tag'] for s in hits if s['tag'] in ('container', 'stored')] ==
            ['container', 'stored']*published, 'missing guest writer events')
    offset = 0
    for j, req in enumerate(requests):
        group, ack, writer, sent, file = notices[j], accepted[j], writers[j], queued[j], files[j]
        table = frames.boundary.chunks(req['data'], 6)
        end = offset+len(table)
        chain = [thresholds[end-1], group, ack, writer, sent, req, file, containers[offset]]
        require(0 < req['regs'][2] == len(table) <= 15 and (end == published or len(table) == 15)
                and all(a['pos'] < b['pos'] for a, b in zip(chain, chain[1:]))
                and group['data'][0] == 1 and writer['data'][0] == 0
                and group['data'][1:] == writer['data'][1:]
                and writer['data'][2:] == [v for row in spans[offset:end] for v in row]
                and [ack['regs'][0], sent['regs'][0], file['regs'][0]] == [1, 1, 0],
                'notification, writer group or filesystem submission mismatch')
        for k, row in enumerate(table, offset):
            actual = containers[k]['data']
            require(row[:3] == packed[k] == actual[:3] and (row[3] & 255) == (actual[3] & 255)
                    and row[4:] == actual[4:] and stored[k]['regs'][0] == 0,
                    'wrong packed sample or container return')
        offset = end
    require(offset == published, 'partial output')
    tail_counts = None
    if published % 15:
        tail, rounded, done = (one(hits, k) for k in ('tail', 'rounded', 'return'))
        queued_count, final_count = len(copies) % 15, published % 15
        require(tail['regs'][0] == queued_count and tail['regs'][14] == (0x104a50a5, 0x104a41d5)[i]
                and thresholds[-1]['pos'] < tail['pos'] < rounded['pos'] < notices[-1]['pos'] < done['pos']
                and [state(x) for x in (tail, rounded, done)] ==
                [[5, len(copies), len(copies), n] for n in (queued_count, final_count, 0)]
                and final_count == queued_count//3*3 and len(copies)-queued_count == published-final_count,
                'wrong final drain or missing tail member')
        tail_counts = [queued_count, final_count]
    return dict(callback_vcl=len(results), staged=len(copies), file_entries=published, tail=tail_counts,
                groups=[s['regs'][2] for s in requests], px15_state=state(tests[15]),
                state7=len(take('failed')))


def channels(root, cfg, image, lines, jobs, writes, reads, tone):
    build = cfg['build']
    epochs = prod.cycles(lines, int(build == 'C1.62'), prod.windows(lines, build, image))
    require(epochs[0]['name'] == tone and all(e['name'] == 'off' for e in epochs[1:]), 'unexpected upload')
    wide, narrow, _ = prod.frames(root, lines, build, image, tone, traffic=(jobs, writes))
    fe = [tuple(map(int, s.split()[1:])) for s in lines if s.startswith('FE34 ')
          and int(s.split()[1]) >= epochs[0]['t']]
    require([r for r in fe if r[1]] == [(j['time'], j['raw'], 2022, 1138, 15) for j in jobs.values()]
            and not narrow and not any(s.startswith('FA34 ') for s in lines), 'different FE path')
    small = [s.split() for s in lines if s.startswith('VF ') and s.split()[2] == 'store'
             and s.split()[8] == '1508' and int(s.split()[1]) >= epochs[0]['t']]
    preview = prod.preview(small, wide[-1]['dev']+1) if small else None
    require([r for r in fe if not r[1]] == ([(epochs[-1]['t'], 0, 1516, 854, 0)] if small else [])
            and (not small or epochs[-1]['t'] < preview), 'orphan reduced render')
    result = []
    for e in epochs:
        end = e.get('end', cfg['end_at']*10**9)
        active = [j for j in jobs.values() if e['t'] <= j['time'] < end]
        n = sum(e['t'] <= w['time'] < end for w in writes)
        if not active:
            require(not n and e == epochs[-1] and preview, 'missing full or reduced producer')
            continue
        require(active[0]['time'] == e['t'], 'wrong first RAW')
        result.append(dict(start=e['t'], end=e.get('end'), profile=e['name'], fhd=len(active), w1=n,
                           last=active[-1]['raw'], last_ns=active[-1]['time']))
    require(sum(s['fhd'] for s in result) == len(jobs) and sum(s['w1'] for s in result) == len(writes),
            'production outside channel')
    turns = frames.owner.turns([s.split() for s in lines if s.startswith('RS ')],
                               epochs[0]['t'], epochs[0].get('end', 48_000_000_000)-1, writes)
    return epochs[0], result, preview, turns


def untaken(lines, lease, turns, producer):
    """The negative must be an assigned, unfilled row, not a rejected queue entry."""
    y = lease['pair'][0]
    row = [s.split() for s in lines if s.startswith('RS set ') and s.split()[3:5] == ['2244', '4']]
    index, = [j for j, r in enumerate(row) if r[5] == y]
    assigned, replaced = (int(r[2]) for r in row[index:index+2])
    require(lease['packet'] == 18 and lease['consumed'] is None and lease['last_take'] is None
            and lease['enqueue'] < assigned < turns[-1]['ns'] < producer['release'] < producer['halt']
            < lease['load'] < replaced and turns[-1]['wrote']
            and not any(t['row'] == 1 and t['ns'] > assigned for t in turns), 'row not idle at release')
    return dict(assigned=assigned, replaced=replaced, last_turn=turns[-1])


def refill_order(lines, hits, nals):
    ticks = [(j, int(s.split()[1])) for j, s in enumerate(lines) if s.startswith(('TP ', 'OW '))]
    def bounds(hit):
        pos = hit['pos']
        return [next(t for j, t in reversed(ticks) if j < pos), next(t for j, t in ticks if j > pos)]
    first, _, third = prod.pick(hits, 'pop')[18:21]
    ack, = [j for j, s in enumerate(lines) if s.startswith('OW ') and s.split()[2:4] == ['ack', '15']]
    sync = frames.boundary.locate(lines, f'VF {nals[15][0]} nal 15 ')
    ring = prod.pick(hits, 'copied')[15]
    stage = prod.pick(hits, 'stage')[15]
    require(ack < first['pos'] < third['pos'] < prod.pick(hits, 'encode')[6]['pos'] < sync
            < ring['pos'] < stage['pos'], 'refill outside the PX15 boundary')
    return dict(pop19=bounds(first), pop21=bounds(third), ring16=bounds(ring), stage16=bounds(stage))


def common(baseline, extended):
    """Do not rescale clocks or compare only the file. Omit only the additional probes."""
    extra = ('DC36 ', 'DH36 ', 'CF36 ', 'SC36 ', 'EV37 ', 'SC35 ', 'IN35 ', 'IF35 ', 'VC35 ')
    def retain(lines):
        return [s for s in lines if not s.startswith('{"arm"') and ' s of wall time for ' not in s]
    old = retain(baseline)
    require(old and not any(s.startswith(extra) for s in old)
            and old == retain(s for s in extended if not s.startswith(extra)),
            'changed common records, order or timing')
    return len(old)


def compare_h(baseline, root, cfg, lines, rows):
    """A separate equality control, never a source for the live chain."""
    other, folder, original, old_rows, *_ = movie.manual_session(baseline, cfg['build'])
    require(other['binary'] == prod.EXPECTED and {**other, 'binary': OBSERVER} == cfg
            and ddc.host_status(other) == 'PASS' and rows == old_rows
            and (root/'replay/stream.json').read_bytes() == (baseline/'replay/stream.json').read_bytes(),
            'changed H master, input, GDB, output or host')
    prior, = folder.glob('*.MOV')
    fidelity.cold.check_card(folder/'card.img', prior)
    current = root/'replay/record'
    require(all((folder/name).read_bytes() == (current/name).read_bytes()
                for name in ('ddc.jsonl', 'events.jsonl', prior.name)),
            'different H transport, event ledger or movie bytes')
    return dict(common=common(original, lines), baseline=fidelity.digest(baseline.with_suffix('.log').read_bytes()),
                mov=fidelity.digest(prior.read_bytes()), probes=len(rows))


def check(root, model, case, baseline=None):
    cfg, folder, lines, rows, events, start, stop = session(root, case)
    build, tone = cfg['build'], CASES[case][2]
    i = int(build == 'C1.62')
    image = prod.master(folder, build)
    result = dict(build=build, case=case, profile=tone, start=start, stop=stop, host='PASS',
                  master=cfg['master'], observer=cfg['binary'], static=stock(build, image),
                  stop_input=stop_input(rows, case, i),
                  log=fidelity.digest(root.with_suffix('.log').read_bytes()))
    if baseline is not None:
        require(case == 'H', 'H comparison only')
        result['control'] = compare_h(baseline, root, cfg, lines, rows)
    jobs, writes, reads, nals = fidelity.traffic(lines, False, long_session=True, unbound=[])
    movie.stream.stable_inputs(lines, writes, reads)
    first, epochs, preview, turns = channels(root, cfg, image, lines, jobs, writes, reads, tone)
    result.update(producer=registration(rows, lines, build, first, start, stop, reads, jobs),
                  epochs=epochs, preview=preview, emitted=len(nals))
    entries, groups, leases = packets(lines, events, build, start, stop, reads, jobs, writes, turns,
                                      first_pair_only=case == 'R')
    selected = list(leases)
    sources = pictures(root, cfg, model, lines, jobs, writes, reads, nals, start, stop, image, tone, selected)
    result.update(sources=sources, leases=[leases[k] for k in selected],
                  triplets=[[e['ordinal'] for e in group] for group in groups[5:7]])
    if ['fs_close'] not in events:
        return dict(result, guest='BLOCKED', reason='no close by 48 seconds')
    result.update(guest='PASS', **publication(folder, lines, build, reads, nals, start, stop, sources))
    if case == 'R':
        result['loss'] = untaken(lines, leases[15], turns, result['producer'])
        result['worker'] = frames.brackets(lines, events, nals)
        require(result['worker']['ring16'][1] < result['stop_input']['owner4']
                and result['media']['coded'] == result['worker']['file_entries']
                and reads[15]['writer'] is None and sources[1]['blank'], 'different negative control')
    else:
        hits = list(frames.boundary.witnesses(lines, {v: k for k, v in sites(i).items()}))
        result['pops'] = refill(hits, entries, groups, i)
        result['worker'] = delivery(lines, nals, hits, i, result['media']['coded'])
        result['worker'].update(refill_order(lines, hits, nals))
    return result


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('capture', type=Path)
    cli.add_argument('--case', choices=CASES, required=True)
    cli.add_argument('--model', type=Path, required=True)
    cli.add_argument('--baseline', type=Path, help='independent earlier H with the same build')
    args = cli.parse_args()
    print(json.dumps(check(args.capture, args.model, args.case, args.baseline), sort_keys=True))
