"""Reconcile both AVC input FIFOs, their users and the clocked gap, one boot at a time."""
import argparse
from bisect import bisect_left
from collections import Counter
import json
from pathlib import Path

import check_nikon_display_frames as display
import check_nikon_launch as launch
import check_nikon_phase_entry as phase
import check_nikon_reroute as audit
import check_nikon_stream as stream
from check_nikon_display_frames import (fidelity, frames, graph, one, prod, require, session,
                                        sites, stock, stop_input)

# First F, mode, marked, called, copied, refill attempts (individual slots).
CASES = {'162R': (151, 21, 20, 19, 19, 27), '170T': (6, 10, 48, 47, 42, 39),
         '162U': (9, 10, 74, 74, 69, 66)}


def bind(name, cfg, digest):
    build = 'C1.'+name[1:3]
    seal = audit.BOOTS[name][0] if name == '162R' else phase.LOG[name]
    require(digest == seal and cfg['build'] == build and cfg['master'] == phase.MASTER[name[:3]],
            'different session or master')
    return build


def ordinals(marked, sends, skip):
    require([s['packet34'][4] for s in sends] ==
            [r['frame34'][4] for r in marked[skip:skip+len(sends)]],
            'eligibility is not a successful call')


def source(rows, lines, name, build, sends):
    """Do not infer acceptance from the frame ordinal, or job lifetime from the address."""
    first, mode, count, called, _, _ = CASES[name]
    pick = prod.pick
    marked = [r for r in pick(rows, 'refresh') if r['frame34'][3]]
    skip = int(name == '170T')
    require([r['frame34'][1:5] for r in marked] == [[first+n, mode, 1, n+1] for n in range(count)]
            and len(sends) == called, 'wrong marked/call count')
    ordinals(marked, sends, skip)
    begin, release = [[r for r in pick(rows, k) if r['regs'][0] == 9][-1]
                      for k in ('stream_init', 'stream_end')]
    j = rows.index(begin)
    audit.route.activation([pick(rows[:j], 'refresh')[-1], pick(rows[:j], 'job_input')[-1],
                            *rows[j:j+3]], build, mode)
    if name == '162R':
        require(all(r['phase'] == 3 for r in marked), 'not during REC')
    reg = dict(init=begin['t'], publish=rows[j+2]['t'])
    require(release['regs'][4] == mode and reg['publish'] < marked[0]['t'] < release['t'],
            'different release')
    graph.continuous(lines, rows, build, reg, graph.anchor(lines, release)['index'])
    i = int(build == 'C1.62')
    lower, opener = (one(rows, k) for k in ('lower', 'opener'))
    x, y = lower['regs'], opener['regs']
    require(lower['t'] < opener['t'] < sends[0]['t'] and x[0] == x[13]+8
            and x[15] == (0x1045a880, 0x104599ac)[i] and x[10] == (0xc188ab68, 0xc188a6c8)[i]
            and x[4] == (0xc296e658, 0xc296b998)[i] and y[0] == (0xc1f59078, 0xc1f565f8)[i]
            and y[15] == (0x10488bca, 0x10487cfa)[i] and opener['preset'] == [1, 2, 0],
            'different session start or preset')
    setup, wait, refill = audit.route.LINKS[build][:3]
    work = [r for r in rows if r['tag'] in ('refresh', 'rgb_init', 'submit34')
            or r['tag'] == 'job_input' and r['regs'][14] in (setup, wait, refill)]
    jobs = []
    for n, r in enumerate(marked):
        frame, number, _, _, ordinal, _, cfg, lane, tone, option = r['frame34']
        obj = r['regs'][0]
        p = work.index(r)
        a = work[p-1]
        require(a['tag'] == 'job_input' and a['cpu'] == r['cpu'] == 0
                and a['regs'][4:6] == [frame, obj] and a['regs'][14] == setup
                and a['regs'][0] == mode and frame and obj and cfg and a['t'] < r['t']
                and (lane, tone, option) == ((5, 65536, 1) if mode == 21 else (1, 1, 1)),
                'detached setup or configuration')
        jobs.append([number, frame, obj, cfg, ordinal, a['t'], r['t']])
        if n < skip or n >= skip+called:
            continue
        s = sends[n-skip]
        k = work.index(s)
        before, after = work[k-1], work[k+1]
        x, y = before['regs'], after['regs']
        descriptor, yes, zero, slot, submitted = s['packet34']
        z = s['regs']
        require(k-p in (2, 3) and (k-p == 2) == (name == '170T' and n == 1)
                and (k-p == 2 or (work[p+1]['tag'] == 'rgb_init'
                                 and work[p+1]['regs'][3] == obj+0x3c28))
                and before['cpu'] == after['cpu'] == s['cpu'] == 1
                and x[14] == wait and y[14] == refill and x[5:7] == [frame, obj]
                and x[0] == y[0] == mode and y[6] == frame and y[4] == obj
                and r['t'] < before['t'] < s['t'] < after['t']
                and (n == count-1 or s['t'] < marked[n+1]['t'])
                and z[4] == frame and submitted == ordinal and z[0] == z[13] != 0
                and z[14] == audit.route.GRAPH_SITES[build].dispatch+3
                and z[2] == audit.route.OPS[build][1][1] and descriptor == slot+0x18 and slot
                and (yes, zero) == (1, 0), 'foreign wait, submit or refill')
        jobs[-1].extend([s['t'], descriptor])
    if name == '162R':
        require(jobs[18][5] < release['t'] < jobs[18][6] < jobs[18][7] < jobs[19][5]
                and not any(r['tag'] == 'job_input' and r['regs'][0] == 21
                            and r['regs'][14] == wait and r['t'] > jobs[19][6] for r in work),
                'different terminal callback')
    return dict(reg, release=release['t'], jobs=jobs, skipped=skip)


def packet(entry):
    y, c = entry['pair']
    return [0x04380780, y, 1920, c, 1920]


class Ledger:
    """Outer balance by conservation; inner balance checked against *all* enqueue snapshots."""
    def __init__(self):
        self.items = []
        self.offered = self.taken = self.missed = 0
        self.ring = [0]*150
        self.used = []
        self.peaks = [0, 0]

    def balance(self):
        return [len(self.items)-self.offered, self.offered-self.taken]

    def accept(self, entry):
        require(entry['ordinal'] == len(self.items)+1
                and entry['ring'] == self.ring+[self.offered % 30, self.taken % 30],
                'foreign inlet or ring snapshot')
        self.items.append(entry)
        self.peaks[0] = max(self.peaks[0], self.balance()[0])
        require(self.peaks[0] <= 60, 'outer overflow')

    def transfer(self, read, candidate):
        require(self.offered < len(self.items) and read == self.taken % 30
                and candidate == (self.offered+1) % 30 and candidate != read, 'unfunded/full offer')
        self.ring[5*candidate:5*candidate+5] = packet(self.items[self.offered])
        self.offered += 1
        self.peaks[1] = max(self.peaks[1], self.balance()[1])

    def pop(self, ok, data):
        require(ok == int(self.taken < self.offered), 'missing failure or unobserved replenishment')
        if ok:
            self.taken += 1
            j = 5*(self.taken % 30)
            require(data == self.ring[j:j+5], 'duplicate or out-of-order input')
            self.ring[j:j+5] = [0]*5
        else:
            require(self.taken, 'no previous owner for fallback')
            self.missed += 1
        self.used.append(self.taken)


def controller(lines, hit, i):
    row = lines[hit['pos']-1].split()
    require(len(row) == 11 and row[0] == 'IN35' and int(row[1], 16) == sites(i)[hit['tag']]
            and hit['cpu'] == 1 and int(row[3], 16) == (0xc1d41b08, 0xc1d3f088)[i],
            'detached controller')
    return [int(x, 16) for x in row[2:3]+row[4:]]


def trace(lines, events, sends, i, name, checkpoints):
    ticks = [(p, int(l.split()[1])) for p, l in enumerate(lines) if l.startswith(('TP ', 'OW '))]
    stamps = [(p, t, lines[p].split()) for p, t in ticks]

    def stops(k):
        return [(p, t) for p, t, w in stamps if w[2] == 'stop' and w[4:] == [str(audit.PC[k][i]), '0']]

    def bounds(h):
        j = bisect_left(ticks, (h['pos'],))
        require(0 < j < len(ticks) and ticks[j-1][1] <= ticks[j][1], 'unclocked boundary')
        return [ticks[j-1][1], ticks[j][1]]

    copies, attempts = CASES[name][-2:]
    guards = [e for e in events if e[0] == 'guard']
    require([e[1] for e in guards] == [1]*copies+[3]*(len(sends)-copies)
            and all(e[2] == 0xc181177c for e in guards), 'different guard')
    enq = stops('enqueue')
    entries = frames.owner.queues(events, [t for _, t in enq])
    audit.accept(sends, [e[1] for e in guards], [t for _, t in stops('guard')], entries)
    hits = list(frames.boundary.witnesses(lines, {v: k for k, v in sites(i).items()}))
    pops, enc, reuse = [prod.pick(hits, k) for k in ('pop', 'encode', 'reuse')]
    require(len(pops) == attempts == len(enc)*3, 'missing request')
    signals = [(p, [int(v, 16) for v in l.split()[1:]]) for p, l in enumerate(lines)
               if l.startswith('IF35 ') and int(l.split()[3], 16) & 0x200
               and p < enc[-1]['pos']]
    slots = [(p, (t, int(w[4]), int(w[5]))) for p, t, w in stamps if w[2:4] == ['slot', '1084']]
    groups = frames.banks(entries, [s for _, s in slots])
    require(len(groups) == len(enc), 'missing bank')
    receipts = [(p, w) for p, t, w in stamps if w[0] == 'OW' and w[2] in ('status', 'ack')]
    acks = []
    for g in range(len(groups)-2):
        receipt = receipts[g*2:g*2+2]
        require(receipt[-1][0] < pops[6+3*g]['pos'], 'reuse before receipt')
        acks.append(frames.owner.receipt(g, slots[6*g+5][1][0], slots[6*g+12][1][0],
                                         [w for p, w in receipt]))
    steps = [(p, 'copy', e) for (p, _), e in zip(enq, entries)]
    steps += [(h['pos'], h['tag'], h) for h in hits if h['tag'] in ('offer', 'pop', 'encode')]
    steps += [(frames.boundary.locate(lines, f'TP {t} stop '), 'mark', k)
              for k, t in checkpoints.items()]
    q = Ledger()
    requests, remaining = [], {}
    banks = [[0]*11 for _ in range(2)]
    active = {}
    for g in range(len(acks), min(len(groups), len(receipts)//2)):
        acks.append(frames.owner.receipt(g, slots[6*g+5][1][0], 48_000_000_000,
                                         [w for p, w in receipts[g*2:g*2+2]]))
    steps.extend((receipts[2*g+1][0], 'ack', g) for g in range(len(acks)))
    consumers = []
    peak_pending = 0
    for p, tag, h in sorted(steps):
        if tag == 'ack':
            require(h in active, 'retirement without assignment')
            del active[h]
            continue
        if tag == 'mark':
            remaining[h] = q.balance()+[q.taken, q.missed]
            continue
        if tag == 'copy':
            require(h['groups'] == banks, 'bank snapshot diverged')
            q.accept(h)
            continue
        state = controller(lines, h, i)
        r = h['regs']
        if tag == 'offer':
            require(r[2] == (0xc1d41ca8, 0xc1d3f228)[i] and r[14] == (0x104a43e7, 0x104a3517)[i],
                    'different adapter')
            q.transfer(r[1], r[3])
            continue
        if tag == 'pop':
            n = len(q.used)
            require(r[7] == n % 3 and h['ptr'] == r[13]+0x30 and r[13] == enc[n//3]['regs'][13]
                    and r[14] == (0x103deb65, 0x103ddc8d)[i]
                    and p < enc[n//3]['pos'] and (n < 3 or enc[n//3-1]['pos'] < p),
                    'foreign refill')
            if not n % 3:
                requests.append(dict(first=n+1, before=q.balance(), state=state[0], bounds=bounds(h)))
            q.pop(r[4], h['data'])
            if not r[4]:
                require(q.missed <= min(len(reuse), len(signals)), 'missing fallback')
                x = reuse[q.missed-1]
                j, signal = signals[q.missed-1]
                limit = pops[n+1] if n % 3 != 2 else enc[n//3]
                require(p < x['pos'] < j < limit['pos'] and x['regs'][13] == r[13]
                        and x['regs'][:2] == [0xc1d3f088, 0x200] and x['cpu'] == 1
                        and signal == [1, *x['regs'][:2], r[13], 0x104a3899], 'wrong failure signal')
            continue
        g = len(q.used)//3-1
        order = q.used[-1:]+q.used[-3:-1]
        require([e['ordinal'] for e in groups[g]] == order and r[:3] == [3110400, 1920, 3]
                and h['ptr'] == r[3] == r[13]+4 and p < slots[6*g][0]
                and h['data'] == [v for e in groups[g] for v in (3110400, *e['pair'])]
                and state[-3:] == [int(g % 2 == 1), int(g > 0 and not g % 2), 3*g],
                'bank lease, occupancy or actual pair mismatch')
        banks[g % 2] = [3]+h['data']+[0]
        require(set(active) == ({g-1} if g else set()), 'unexpected pending bank')
        active[g] = [tuple(e['pair']) for e in groups[g]]
        pending = Counter(pair for pairs in active.values() for pair in pairs)
        consumers.append([pending[pair] for pair in active[g]])
        peak_pending = max(peak_pending, max(pending.values()))
        requests[g].update(order=order, after=q.balance(), missing=q.missed)
    require(q.offered == copies and len(reuse) == len(signals) == q.missed, 'unpaired fallback')
    require(q.peaks == [1, 5] and (q.balance(), peak_pending) ==
            (([0, 0], 6) if name == '162R' else ([0, 3], 1)), 'changed reserve or pending uses')
    result = dict(accepted=copies, peak=q.peaks, final=q.balance(), marks=remaining, requests=requests,
                  uses=consumers, peak_pending=peak_pending, unretired=sorted(active),
                  ack_gaps=[b-a for a, b in zip(acks, acks[1:])], pairs=[e['pair'] for e in entries],
                  accepted_ns=[e['ns'] for e in entries])
    if name == '162R':
        result['transition'] = transition(lines, hits, bounds, entries, acks, i)
        require(remaining == {'release': [0, 3, 15, 0], 'terminal': [0, 4, 15, 0],
                              'pool': [0, 0, 19, 5], 'stop': [0, 0, 19, 5]},
                'different crossing balances')
    return result


def transition(lines, hits, bounds, entries, acks, i):
    pops = prod.pick(hits, 'pop')
    masks = prod.pick(hits, 'mask')
    joint = next(h for h in masks if h['regs'][0] & 0x200)
    fail = one(hits, 'failed')
    copied, tests, stages = [prod.pick(hits, k) for k in ('copied', 'test', 'stage')]
    error, = [h for h in prod.pick(hits, 'notice') if h['regs'][0] == 0x420c0082]
    sync, = [j for j, l in enumerate(lines) if l.startswith('VF ') and l.split()[2:4] == ['nal', '15']]
    read, = [l.split() for l in lines if l.startswith('PX ') and l.split()[2:4] == ['read', '15']]
    require([int(v, 16) for v in read[5:7]] == entries[17]['pair']
            and read[-2:] == [fidelity.digest(bytes(n)) for n in (2073600, 1036800)],
            'different or nonzero input 15')
    require([controller(lines, p, i)[0] for p in pops[18:]] == [4]*3+[7]*6
            and [p['regs'][4] for p in pops] == [1]*19+[0]*8
            and joint['regs'][0] == tests[14]['regs'][5] == 0x240
            and controller(lines, joint, i)[:4] == [4, 15, 14, 14]
            and controller(lines, fail, i)[:4] == [7, 15, 15, 0]
            and len(copied) == len(tests) == 202 and len(stages) == 15
            and controller(lines, tests[15], i)[:4] == [7, 16, 15, 0]
            and pops[20]['pos'] < joint['pos'] < tests[14]['pos'] < stages[-1]['pos']
            < fail['pos'] < error['pos'] < sync < copied[15]['pos'] < tests[15]['pos'],
            'different failure or staging boundary')
    return dict(pops=[bounds(p) for p in pops[18:]], failed=bounds(fail), ack15=acks[4],
                ack18=acks[5], px15=int(lines[sync].split()[1]), ring16=bounds(copied[15]),
                staged=len(stages), copied=len(copied))


def check(work, name, image):
    if name == '162R':
        folder = work/'display37'/name
        cfg, _, lines, rows, events, start, stop = session(folder, 'R')
        digest = phase.digest(folder.with_suffix('.log'))
    else:
        folder = work/'mode10_40'/name
        cfg, lines, rows, events, _ = phase.boot(folder, name)
        digest = phase.digest(folder/'points.log')
    build = bind(name, cfg, digest)
    require(fidelity.digest(image) == cfg['master'], 'wrong master')
    stock(build, image)
    sends = prod.pick(rows, 'submit34')
    src = source(rows, lines, name, build, sends)
    marks = {'release': src['release']}
    if name == '162R':
        stop_input(rows, 'R', 1)
        times = launch.no_launch(rows)
        marks.update(pool=times['pool'], stop=stop, terminal=src['jobs'][-1][6])
    require(audit.rom(image, build)['a8'][CASES[name][1]] == 77, 'different node route')
    result = trace(lines, events, sends, int(build == 'C1.62'), name, marks)
    if name == '162R':
        end, = [int(l.split()[1]) for l in lines if l.startswith('MP34 ') and ' end ' in l
                and src['release'] < int(l.split()[1]) < times['pool']]
        t = result['transition']
        first = t['pops'][1]
        pool = times['pool']
        require(start < src['release'] < result['accepted_ns'][-1] < end < marks['terminal']
                < t['ack15'] <= first[0] <= first[1] < t['failed'][0] <= t['failed'][1]
                < t['px15'] < t['ack18'] <= t['pops'][3][0] <= t['pops'][5][1]
                < pool < stop < t['pops'][6][0], 'changed request horizon')
        t.update(times, end=end, start=start, deficit_ns=[pool-x for x in reversed(first)],
                 failed_lead_min_ns=pool-t['failed'][1], gap_ns=pool-end, tail_ns=stop-pool)
    return dict(name=name, log=digest, source=src, **result)


ARCHIVES = {**launch.CONTROLS,
            '162D': '178b74d9e80144ea18f65957b0d9f863b094c30dc056bf3ff0e78c4d6c0d826f',
            '162G': '22b2a0cb8366fafaaed7a86f5bd403d83c3f5686f5d1c7b6e55eca7146bb379c',
            '162T': '9d1173f2d29494750b68010a67127b6024052ecb61e6041cf62de9f9e254337e'}


def archive(root, name):
    """No pop inference from the tail bank on an observer without IN35."""
    seal = phase.digest(root.with_suffix('.log'))
    require(seal == ARCHIVES[name], 'foreign control')
    cfg, _, lines, rows, events, start, closed = stream.envelope(root)
    require(cfg['build'] == 'C1.62' and cfg['master'] == phase.MASTER['162']
            and stream.ddc.host_status(cfg) == 'PASS', 'foreign ROM or no host exit')
    tp = [s.split() for s in lines if s.startswith('TP ')]
    clock = [int(s[1]) for s in tp if s[2] == 'stop' and s[4:] == [str(audit.PC['enqueue'][1]), '0']]
    entries = frames.owner.queues(events, clock)
    slots = [tuple(map(int, (s[1], s[4], s[5]))) for s in tp if s[2:4] == ['slot', '1084']]
    groups = frames.banks(entries, slots)
    end, = [int(l.split()[1]) for l in lines if l.startswith('MP34 ') and ' end ' in l
            and start['t'] < int(l.split()[1]) < one(rows, 'finished')['t']]
    hardware_acks = [l.split() for l in lines if l.startswith('OW ') and l.split()[2] == 'ack']
    count = 16 if name in ('162G', '162T') else 19
    repeated = count//3
    require(hardware_acks[4][3] == '15' and len(entries) == count and clock[-1] < end < slots[6*repeated][0]
            and [e['ordinal'] for e in groups[repeated]] == [count]*3
            and closed == (name in launch.CONTROLS), 'different terminal supply or closure')
    result = dict(log=seal, start=start['t'], stop=one(rows, 'finished')['t'], end=end,
                  copies=clock, pairs=[e['pair'] for e in entries], first_repeat=slots[6*repeated][0],
                  ack15=int(hardware_acks[4][1]), banks=len(groups), guest='closed' if closed else 'BLOCKED',
                  pool10=[r['t'] for r in prod.pick(rows, 'pool') if r['mode'] == 10 and r['t'] > start['t']])
    if name == '162W':
        sends = prod.pick(rows, 'submit34')
        result['refill'] = trace(lines, events, sends, 1, '162R', {
            'release': prod.pick(rows, 'stream_end')[-1]['t'], 'stop': result['stop'],
            'terminal': [r for r in prod.pick(rows, 'refresh') if r['frame34'][3]][-1]['t'],
            'pool': result['pool10'][0]})
    return result


def compare(work, full):
    controls = {k: archive(work/'stream35'/k, k) for k in ARCHIVES}
    w, x, d = [controls['162'+k] for k in 'WXD']
    t = full['transition']
    require(w['refill']['transition']['pops'][:3] == t['pops'][:3]
            and all(a['copies'] == full['accepted_ns'] and a['pairs'] == full['pairs']
                    and a['ack15'] == t['ack15'] and a['end'] == t['end'] and a['start'] == t['start'] for a in (w, x, d))
            and w['pool10'] == x['pool10'] == [t['pool']] and not d['pool10']
            and x['stop'] == w['stop'] == t['stop'] == d['stop']-408411440,
            'changed observer or wire contrast')
    return controls


def attributed(job_mode, producer, source, lease):
    """Only for a presented source in the already independently decoded display check."""
    actual = lease['consumed']
    require(job_mode == producer['mode'] and source['shown'] > 0 and source['verified']
            and lease['before_stop'] and actual and actual['status'] == 'matched_scope'
            and source['raw'] == actual['fe'] and source['develop'] == actual['dev']
            and source['pair'] == lease['pair'] and source['load'] == lease['load']
            and producer['publish'] < source['raw_ns'] < actual['ns'] < source['load']
            < producer['release'], 'unbound, incomplete W1 or wrong producer')
    return job_mode, source['raw']


def publication(result, report):
    """Join only a freshly recomputed full R, never a saved verdict from another checker."""
    t, epoch, producer = result['transition'], result['source'], report['producer']
    require(report['log'] == result['log'] and report['guest'] == report['host'] == 'PASS'
            and report['profile'] == 'nlog' and report['start'] == t['start']
            and report['stop'] == t['stop'] < report['close']
            and all(epoch[k] == producer[k] for k in ('init', 'publish', 'release')),
            'not one closed recording')
    a, b = report['sources']
    first, second = report['leases']
    require(first['packet'] == 3 and second['packet'] == 18 and not second['consumed']
            and b['index'] == 15 and b['load'] == t['px15'] and b['blank'] and not b['verified']
            and a['index'] == 0 and a['shown'] == report['media']['presented'] == 14
            and not a['idr_presented'] and report['media']['coded'] == t['staged'] == 15
            and first['enqueue'] == result['accepted_ns'][2]
            and first['pair'] == [f'{v:x}' for v in result['pairs'][2]], 'wrong published boundary')
    mode, raw = attributed(CASES[result['name']][1], producer, a, first)
    require((mode, raw) == (21, 155), 'changed source')
    return dict(mode=mode, raw=raw, media=report['media'], host=report['host'], close=report['close'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name', choices=CASES)
    parser.add_argument('image', type=Path)
    parser.add_argument('work', type=Path)
    parser.add_argument('--compare', action='store_true', help='also read the five stage-35 controls')
    parser.add_argument('--model', type=Path, help='also recheck full R publication (requires original rows)')
    args = parser.parse_args()
    if (args.compare or args.model) and args.name != '162R':
        parser.error('archive comparisons and the publication check are scoped to 162R')
    result = check(args.work, args.name, args.image.read_bytes())
    if args.compare:
        result['controls'] = compare(args.work, result)
    if args.model:
        result['movie'] = publication(result, display.check(args.work/'display37'/args.name, args.model, 'R'))
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
