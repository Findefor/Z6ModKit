"""Mode-10 evidence: keep publication, W8 eligibility and actual W1 byte origin distinct.

Use check() with the private cold inputs. No address, order or queue repair.
Numbers of coded samples, queue entries and FE generations are one based.
"""
import argparse
from bisect import bisect_right
from collections import Counter
import json
from pathlib import Path

import check_nikon_packet_order as order
import check_nikon_quartet44 as quartet
import check_nikon_session as session
from check_nikon_cold import require
from check_nikon_w8_source import SITES
from check_w8_row_selection import program


def rows_for_job(lines, reg, build, jobs, writes):
    """Replay live ring writes. The group-entry snapshot is a prediction, not a producer."""
    regs, turns, prior, programmed = {}, [], {}, {}
    hits = {w['time']: w for w in writes}
    require(len(hits) == len(writes), 'ambiguous W1 timestamp')
    by_fe = {j['raw']: (dev, j) for dev, j in jobs.items()}
    job = int(reg['job'], 16)
    raw = 0
    for pos, line in enumerate(lines):
        if line.startswith('TP '):
            r = line.split()
            if r[2] == 'raw':
                raw = int(r[3])
        if line.startswith('RS set '):
            r = line.split()
            program(regs, r)
            ns, off = int(r[2]), int(r[3], 16)
            if not reg['publish'] < ns < reg['release'] or off % 64 not in (4, 32):
                continue
            p = lines[pos-1].split()
            require(len(p) == 20 and p[:3] == ['RP', r[2], r[3]] and int(p[3], 16) == int(r[5], 16)
                    and int(p[4], 16) == SITES[build][-1], 'unpaired MMIO')
            a = [int(x, 16) for x in p[5:]]
            require((a[0], a[1], a[3], a[4], a[5]) ==
                    ((off % 64)//4, (off//64) % 4, 0x20100000+off, a[2]+a[1]*64, int(r[5], 16))
                    and (a[6:9] == [1000, 1, 9] or a[6:8] == [9, job]), 'foreign publisher')
            programmed[ns] = pos
        if not line.startswith('RS take '):
            continue
        r = line.split()
        ns, ch, turn, row = map(int, r[2:6])
        if ch or not reg['publish'] < ns < reg['release']:
            continue
        require(turn == len(turns)+1 and row == (turn-1) % 8 and
                (not turns or ns > turns[-1]['ns']), 'interrupted IIP turns')
        if not row % 4:
            prior = regs.copy()
        live = [regs.get((row, win), (0, '0')) for win in (1, 3, 4, 6, 8)]
        require([v for _, v in live] == r[6:] and all(t < ns for t, _ in live), 'not the live ring')
        y, w8 = live[0], live[-1]
        entry_y = prior.get((row, 1))
        entry_w8 = prior.get((row, 8))
        hit = hits.get(ns)
        dev, data = by_fe[raw]
        valid = int(w8[1], 16) >= 0x80000000 and not int(w8[1], 16) % 128
        # The pinned IIP window test is a necessary condition, not a DMA receipt.
        require(valid == bool(hit), 'window eligibility differs from W1 observation')
        if hit:
            require((hit['develop'], hit['pair'][0], hit['bus']['base'], hit['bus']['turn']) ==
                    (dev, y[1], w8[1], turn) and int(hit['pair'][1], 16) == int(y[1], 16)+0x1ffe00,
                    'other W1 writer or W8 reader')
        turns.append(dict(ns=ns, turn=turn, row=row, w1=y, w8=w8, entry_w1=entry_y,
                          entry_w8=entry_w8, fe=raw, dev=dev, stores=data['stores'],
                          job9=y[0] in programmed and w8[0] in programmed,
                          completed=bool(hit), status=hit['status'] if hit else 'ineligible'))
    return turns


def link(record, sample, source, times, read):
    """All four witnesses must name this load, even for empty and post-key inputs."""
    k = record['n']
    require(k == sample['sample'] == sample['source_read'] == source['index']+1
            and record['slice'] == sample['slice'] and record['di'] == source['digest']
            and record['load'] == sample['ns'] == source['load'] == read['time']
            and record['pair'] == read['pair'] and read['writer'] == source['writer']
            and record['program'] == [v[0] for v in read['programmed']]
            and record['q'] == source.get('packet', record['q']), 'detached sample')
    require(times['start'] < record['load'] and
            (not source['verified'] or record['load'] < times['key']), 'wrong side of REC')
    return record['load'] < times['key']


def analyze(lines, events, rows, folder, report):
    build = report['build']
    clip, = report['clips']
    reg, times = clip['registration'], clip['times']
    jobs, writes, _, _ = session.fidelity.traffic(session.sensor_only(lines), False,
                                                long_session=True, unbound=[])
    reads, _ = session.media.native_reads(folder/'aux', lines, writes)
    observations = order.bind(lines, events, rows, build, 75 if folder.name[3:] == 'VL' else 60)
    order.check_formula(observations)
    require(len(observations) == len(clip['timeline']) == len(reads) == len(clip['sources']),
            'not all inputs published')
    turns = rows_for_job(lines, reg, build, jobs, writes)
    clocks = [t['ns'] for t in turns]
    completed = {t['ns']: t for t in turns if t['completed']}
    # Test the earlier queue-clock hypothesis. Never derive consumed bytes or owner from it.
    start = bisect_right(clocks, observations[0]['load'])-3
    require(start >= 0, 'not enough IIP history')
    # F1's CFG is not a permanent object. Re-bind every frame to its own factory.
    factories = [tuple(int(v, 16) for v in s.split()[2:6]) for s in lines
                 if s.startswith('MC40 factory ') and int(s.split()[4], 16) == 10]
    for p, sample, src in zip(observations, clip['timeline'], clip['sources']):
        read = reads[p['n']-1]
        active = link(p, sample, src, times, read)
        require(factories[p['factory']-1] == (p['frame'], p['factory'], 10, p['cfg'])
                and reg['publish'] < p['refresh'] < p['load']
                and (not active or p['load'] < reg['release']), 'foreign registration')
        w = completed[src['w1']] if src['writer'] is not None else None
        target = turns[start+p['q']-1]
        require(target['ns'] < p['load'] and target['job9'], 'missing target turn')
        if w:
            require(w['w1'][1] == p['pair'][0] and w['ns'] < p['load'] and w['dev'] == src['dev'],
                    'different W1 episode')
        same = w is target
        if src['verified']:
            require(w and w['fe'] == src['raw'] and w['status'] == 'matched_scope',
                    'credit without consumed W1')
        p.update(active=active, presented=sample['presented'], target_turn=target['turn'],
                 consumed_turn=w['turn'] if w else None, shown_read=sample['source_read'],
                 same_write=same, raw=src['raw'], latest_raw=read['latest_raw'],
                 age_ns=src.get('age'), latest_w1=read['latest_w1'],
                 matched_latest_w1=read['writer'] == read['write_index'],
                 verified=src['verified'], status=src.get('status', 'verified'),
                 owner=None)
    return dict(boot=report['boot'], build=build, name=report['name'], job=reg, times=times,
                packets=observations, turns=turns, intervals=intervals(observations))


def intervals(packets):
    """Report the common pre-key prefix and the entire active interval separately."""
    prefix = []
    for p in packets:
        if p['active']:
            require(p['n'] == len(prefix)+1, 'non-prefix active sample')
            prefix.append(p)

    def measure(rows):
        items = [dict(index=r['n']-1, raw=r['raw'], verified=r['verified']) for r in rows]
        timeline = [dict(sample=r['n'], source_read=r['n'], kind='I_PCM') for r in rows]
        visible = [t for t, r in zip(timeline, rows) if r['presented']]
        return dict(coded=session.media.continuity(timeline, items),
                    shown=session.media.continuity(visible, items))
    return dict(common=measure(prefix[:51]), active=measure(prefix))


def summary(result):
    packets = result['packets']
    before = [p for p in packets if p['active']]
    bad = [p for p in before if not p['verified']]
    return dict(name=result['name'], before=len(before), drain=len(packets)-len(before),
                risk=sum(p['q'] % 4 == 2 for p in before),
                failures=dict(Counter(p['status'] for p in bad)),
                outside=[p['n'] for p in bad if p['q'] % 4 != 2],
                exceptions=[(p['n'], p['raw'], p['same_write']) for p in before
                            if p['q'] % 4 == 2 and p['verified']],
                latest=sum(p['verified'] and p['raw'] == p['latest_raw'] for p in before),
                latest_w1=sum(p['matched_latest_w1'] for p in before))


def stock_overlap(stock, log):
    """Descriptive intersections only. Never transfer an owner between runs."""
    build = stock['build']
    arms = {'C1.70': ('170VA', '170V1R'), 'C1.62': ('162VA', '162V1')}
    require(build == log['build'] and (stock['name'], log['name']) == arms[build]
            and stock['boot'] != log['boot'], 'wrong control pair')
    def sets(run):
        before = [p for p in run['packets'] if p['active']]
        turns = {p['target_turn'] for p in before}
        require(len(run['packets']) == 60 and len(before) == len(turns) == 51 and
                before == run['packets'][:51] and [p['n'] for p in before] == list(range(1, 52))
                and max(turns)-min(turns) == 50, 'incomplete matched interval')
        bad = [p for p in before if not p['verified']]
        require(all(p['status'] in ('no_writer', 'no_same_develop_store') for p in bad),
                'unclassified failure')
        return dict(turns=turns, coded={p['n'] for p in bad},
                    turn={p['target_turn'] for p in bad},
                    turn_kind={(p['target_turn'], p['status']) for p in bad})
    a, b = sets(stock), sets(log)
    return {key: sorted(a[key] & b[key]) for key in a}


def second_clip(lines, events, rows, split, report, image, passive=None):
    """Second native High clip; only its second IDR reads q18. Keep prior producers."""
    build = report['build']
    _, clip = report['clips']
    switch = clip['switch_ns']
    first_join = next(n for n, r in enumerate(events) if r[0] == 'joined')
    cut = next(n for n, r in enumerate(events) if n > first_join and r == ['close', 0])+1
    section = lines[split:]
    records = [r for r in rows if r['t'] > switch]
    jobs, writes, reads, nals = session.fidelity.traffic(
        session.sensor_only(lines[:split])+section, False, long_session=True, unbound=[])
    banks, _ = session.media.avc.inputs.batches(section, build, events[cut:], nals, True)
    b = banks[5][0]
    source, = [s for s in clip['sources'] if s['index'] == 15]
    read = reads[15]
    require(source['packet'] == b['enqueue'] == 18 and read['writer'] is not None
            and tuple(read['pair']) == b['pair'] and read['time'] == source['load']
            and clip['times']['start'] < read['time'] < clip['times']['key'],
            'not the second active IDR')
    send, = [r for r in records if r['tag'] == 'submit34' and r['packet34'][4] == 18]
    entries = order.inlet(section, events[cut:], records, build, int(build == 'C1.62'))
    entry, = [p for p in entries.values() if p['q'] == 18]
    require(entry['frame'] == send['regs'][4] and entry['pair'] == [int(x, 16) for x in b['pair']],
            'wrong second packet')
    reg = clip['registration']
    turns = rows_for_job(lines, reg, build, jobs, writes)
    t, = [v for v in turns if v['ns'] == source['w1']]
    require(t['completed'] and t['w1'][1] == b['pair'][0], 'no fresh second destination')
    entry.update(pair=list(b['pair']), load=read['time'], ack=b['bank_ack_ns'])
    owner = None  # The stage-43 archive has no passive lifetime ledger.
    if passive:
        owner = quartet.observe(passive, build, image)(entry, t, int(reg['job'], 16))
    return dict(boot=report['boot'], name=report['name'], job=reg, times=clip['times'],
                turn=t, owner=owner, packet=18, status=clip['switch'])


def check(folder, image, model, scene, expected):
    report = session.check(folder, image, model, scene, expected)
    tag = folder.name[3:]
    passive = []
    if tag == 'M2E':
        _, lines, rows, events, _, split = session.boot(folder, folder.name, image, tag, False, expected, observer=passive)
        result = second_clip(lines, events, rows, split, report, image, passive)
        return dict(session=report, evidence=result, summary=dict(name=report['name'], status=result['status']))
    require(tag in ('VA', 'V0', 'V1R', 'V1', 'VL'), 'not a per-input run')
    arm = 'A' if tag == 'VA' else 'M1' if tag == 'VL' else 'M'+tag[1]
    _, lines, rows, events, _, _ = session.boot(folder, folder.name, image, arm, True, expected, observer=passive)
    result = analyze(lines, events, rows, folder, report)
    if tag == 'VL':
        measure = quartet.observe(passive, result['build'], image)
        for p in result['packets']:
            if p['active']:
                t = result['turns'][p['target_turn']-1]
                p['owner'] = measure(p, t, int(result['job']['job'], 16))
    return dict(session=report, evidence=result, summary=summary(result))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('folder', 'master', 'model', 'scene'):
        parser.add_argument(key, type=Path)
    parser.add_argument('--boot', required=True)
    args = parser.parse_args()
    print(json.dumps(check(args.folder, args.master.read_bytes(), args.model, args.scene, args.boot),
                     sort_keys=True))
