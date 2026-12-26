"""One stock boot: distinguish queued addresses, scheduled W1 snapshots and actual IDR loads."""
import argparse
import json
from pathlib import Path

import numpy as np
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

import check_nikon_lineage as lineage
import check_nikon_owner as owner
import check_nikon_stream_boundary as boundary
from check_nikon_stream import INNER, OUTER, WIRE, ddc, fidelity, hits_rows, prod, require, stable_inputs
from check_nikon_stream_cfg import no_restart
from check_nikon_stream_order import stopped
from trace_nikon_stream_worker import BASE, slices


def stock(build, image):
    """Check each dispatcher separately, including BLX and the two descriptor-copy callees."""
    i = int(build == 'C1.62')
    signatures = slices(build, image)
    pcs = ((0x10488cdc, 0x10487e0c), (0x104d9cc4, 0x104d63d4))
    calls = (((4, 0x1035d2dc, 0x1035c384), (20, 0x1035d1ec, 0x1035c294),
              (42, 0x105538c2, 0x1054fcfe)),
             ((16, 0x104d9ade, 0x104d61ee), (20, 0x1054e720, 0x1054ab5c)))
    thumb = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    for pair, size, targets in zip(pcs, (48, 70), calls):
        pc = pair[i]
        code = bytearray(image[pc-BASE:pc-BASE+size])
        ops = list(thumb.disasm(code, pc))
        require(sum(op.size for op in ops) == size and
                [(op.address-pc, int(op.op_str[1:], 0)) for op in ops if op.mnemonic in ('bl', 'blx')]
                == [(t[0], t[i+1]) for t in targets], 'unexpected copy or enqueue')
        for offset, _, _ in targets:
            code[offset:offset+4] = bytes(4)
        signatures['normalized'].append(fidelity.digest(code))
    require(pcs[0][i]+46 == owner.PC['enqueue'][i], 'wrong queue return')
    digest = fidelity.digest(json.dumps(signatures, sort_keys=True).encode())
    require(digest == 'b6408982077a842a80effdc385faf5935ccdfeea350f52b5df62b8c5b5a82923',
            'changed normalized worker or queue')
    return digest


def banks(entries, slots):
    """A missing tail can repeat the last pair. Repetition alone does not prove a failed pop."""
    require(entries and len(slots) >= 42 and not len(slots) % 6 and
            all(a[0] < b[0] for a, b in zip(slots, slots[1:])), 'partial or unordered bank')
    groups = []
    for g, j in enumerate(range(0, len(slots), 6)):
        words = slots[j:j+6]
        group = [entries[min(3*g+k, len(entries))-1] for k in (3, 1, 2)]
        require([s for _, s, _ in words] == [32*(g % 2)+k for k in (0, 1, 4, 5, 8, 9)]
                and [v for _, _, v in words] == [v for e in group for v in e['pair']]
                and all(e['ns'] < words[0][0] for e in group), 'wrong owner, slot or order')
        groups.append(group)
    return groups


def selected(groups, slots, index, read):
    """Use actual slot-write times: after the worker stops, a bank can outlive its turn."""
    match, = [j for j in range(0, len(slots), 6) if slots[j][0] == read['programmed'][0][0]]
    group = match//6
    packet = groups[group][0]
    require((index >= 30 or group == index//3) and group <= index//3
            and slots[match][1] == read['slot']
            and [[t, v] for t, _, v in slots[match:match+2]] == read['programmed']
            and packet['pair'] == [int(a, 16) for a in read['pair']]
            and slots[match+1][0] < read['time']
            and (match+12 >= len(slots) or read['time'] < slots[match+12][0]),
            'different or recycled slot at read')
    return group, packet


def snapshot(writes, pair, at):
    """Previous complete W1 only, not a byte claim at enqueue or an inference from a pointer."""
    slabs = list(fidelity.plane_ranges(*pair, 1920, 1080, 1920, 1920))
    for w in reversed(writes):
        if w['time'] > at:
            continue
        spans = fidelity.plane_ranges(*w['pair'], 1920, 1080, 1920, 1920)
        if any(a < d and c < b for a, b in spans for c, d in slabs):
            require(w['time'] < at and pair == w['pair'], 'partial or simultaneous W1')
            return dict(dev=w['develop'], ns=w['time'], status=w['status'],
                        fe=w['raw_candidate'] if w['status'] == 'matched_scope' else None)
    return None


def load(index, read, packet, jobs, writes, start, stop):
    """For provenance beyond the marker domain require a separate row replay, never unwrap."""
    at = read['time']
    value = snapshot(writes, read['pair'], at)
    writer = read['writer']
    require((value is None) == (writer is None), 'missing or fabricated W1')
    report = dict(index=index, load=at, packet=packet['ordinal'], descriptor=hex(packet['descriptor']),
                  pair=read['pair'], enqueue=packet['ns'], program=[t for t, _ in read['programmed']],
                  queued=snapshot(writes, read['pair'], packet['ns']),
                  slotted=snapshot(writes, read['pair'], read['programmed'][1][0]),
                  consumed=value, latest_raw=read['latest_raw'], latest_w1_candidate=read['latest_w1'],
                  before_stop=None, planes=read['planes'])
    if value is not None:
        w = writes[writer]
        job = jobs[value['dev']]
        require(w['develop'] == value['dev'] and w['pair'] == read['pair'] and
                w['planes'] == read['planes'] and w['time'] == value['ns'] and
                job['time'] <= w['time'] < at and job['raw'] == w['raw_candidate']
                and value['fe'] == read['generation'], 'inconsistent raw, W1 or AVC planes')
        report.update(w1_age=at-w['time'])
        if value['fe'] is not None:
            require(value['fe'] == w['marker'] == job['raw'], 'ambiguous generation')
            report.update(raw_time=job['time'], raw_age=at-job['time'],
                          before_stop=None if stop is None else start < job['time'] and at < stop)
    else:
        require(read['generation'] is None and
                read['planes'] == [fidelity.digest(bytes(1920*h)) for h in (1080, 540)],
                'unobserved nonblank read')
    return report


def smaller_transition(epochs, preview, narrow, dev):
    """Distinguish O's reduced restart from L's separate later Off FHD restart."""
    require(len(epochs) == (3 if narrow else 2) and epochs[1]['name'] == 'off'
            and epochs[0]['end'] < epochs[1]['t'] < preview, 'unexpected smaller restart')
    if narrow:
        require(preview < epochs[1]['end'] < epochs[2]['t'] == narrow[0]['time']
                and epochs[2]['name'] == 'off' and len(narrow) >= 2
                and narrow[0]['dev'] == dev+1 and not narrow[0]['stores']
                and narrow[1]['stores'], 'wrong Off return after preview')


def channels(root, cfg, image, lines, jobs, writes, reads):
    build = cfg['build']
    loads = prod.windows(lines, build, image)
    if build == 'C1.62' and sum(t >= 31_500_000_000 for t, _, _ in loads) == 1:
        epoch, _ = no_restart(lines, loads)
        require(stopped(lines, loads) == (epoch['off']['t'], epoch['end']), 'unpaired terminal')
        epochs = [epoch]
    else:
        epochs = prod.cycles(lines, int(build == 'C1.62'), loads)
    first = epochs[0]
    wide, narrow, _ = prod.frames(root, lines, build, image, first['name'], traffic=(jobs, writes))
    fe = [tuple(map(int, s.split()[1:])) for s in lines if s.startswith('FE34 ')
          and int(s.split()[1]) >= first['t']]
    require([r for r in fe if r[1]] == [(j['time'], j['raw'], 2022, 1138, 15) for j in jobs.values()]
            and not any(s.startswith('FA34 ') for s in lines), 'different FE path')
    small = [s.split() for s in lines if s.startswith('VF ') and s.split()[2] == 'store'
             and s.split()[8] == '1508' and int(s.split()[1]) >= first['t']]
    preview = None
    if small:
        preview = prod.preview(small, wide[-1]['dev']+1)
        smaller_transition(epochs, preview, narrow, wide[-1]['dev']+1)
    require([r for r in fe if not r[1]] == ([(epochs[1]['t'], 0, 1516, 854, 0)] if small else []),
            'orphan smaller render')
    rows = [s.split() for s in lines if s.startswith('RS ')]
    summaries, turns = [], []
    for e in epochs:
        end = e.get('end', cfg['end_at']*10**9)
        active = [j for j in jobs.values() if e['t'] <= j['time'] < end]
        w1 = [w for w in writes if e['t'] <= w['time'] < end]
        matched = [w for w in w1 if w['status'] == 'matched_scope']
        summary = dict(tone=e['name'], start=e['t'], halt=e.get('off', {}).get('t'),
                       end=e.get('end'), fhd=len(active), w1=len(w1))
        if active:
            require(active[0]['time'] == e['t'] and
                    all((first['name'] if j['pitch'] == 3024 else 'off') == e['name'] for j in active),
                    'profile or first RAW outside epoch')
            last = active[-1]
            summary.update(first_raw=active[0]['raw'], last_raw=last['raw'], last_ns=last['time'])
            if matched:
                summary.update(last_matched=matched[-1]['raw_candidate'], last_matched_ns=matched[-1]['time'])
            if e['t'] <= reads[15]['time']:
                taken = owner.turns(rows, e['t'], end-1, writes)
                turns.extend(taken)
                summary.update(last_turn=taken[-1])
        summaries.append(summary)
    require(sum(s['fhd'] for s in summaries) == len(jobs) and sum(s['w1'] for s in summaries) == len(writes),
            'production outside channel')
    return summaries, preview, turns


def brackets(lines, events, nals):
    """The inner observer is untimed. Bound its order by adjacent clocked observations."""
    result = boundary.inner(lines, events, nals)
    result.update(boundary.delivery(lines, nals))
    ticks = [(j, int(s.split()[1])) for j, s in enumerate(lines) if s.startswith(('TP ', 'OW '))]
    for key, prefix, k in [('refill19', 'SC35 104a386a ', 18), ('refill21', 'SC35 104a386a ', 20),
                           ('state7', 'SC35 104a41f8 ', 0), ('ring16', 'SC35 104a3de0 ', 15)]:
        pos = [j for j, s in enumerate(lines) if s.startswith(prefix)][k]
        result[key] = [next(t for j, t in reversed(ticks) if j < pos), next(t for j, t in ticks if j > pos)]
    require(result['refill19'] == result['refill21'] and result['refill21'][1] < result['state7'][0]
            < result['state7'][1] < nals[15][0] == result['ring16'][0], 'changed worker timing')
    return result


def earlier_planes(lines, pair, state, deadline):
    """Cover MIPU and non-W1 windows for queued snapshots, even if replaced before the read."""
    if state is None:
        return
    slabs = list(fidelity.plane_ranges(*pair, 1920, 1080, 1920, 1920))
    for line in lines:
        if not line.startswith(('VF ', 'PX ')):
            continue
        r = line.split()
        if r[2] == 'store' and state['ns'] <= int(r[1]) <= deadline:
            pitch, width, y, c = map(int, r[7:])
            require(not any(hits_rows(a, b, int(ptr, 16), pitch, width, rows)
                            for ptr, rows in zip(r[5:7], (y, c)) for a, b in slabs),
                    'MIPU overlap before snapshot')
        elif r[2] == 'path' and r[4] != '1':
            other = fidelity.plane_ranges(*r[5:7], *map(int, r[7:]))
            require(all(hi <= a or b <= lo for lo, hi in other for a, b in slabs),
                    'another window can reach queued pair')


def verified_rows(root, lines, jobs, writes, reads, sixth, results, epochs):
    """Check selected W1 and the sixth triplet's alternate, without treating it as an AVC read."""
    targets = {t['at_px15']['dev'] for t in sixth if t['at_px15']}
    last_log = {e['last_matched_ns'] for e in epochs if e['tone'] == 'nlog' and 'last_matched_ns' in e}
    targets.update(w['develop'] for w in writes if w['time'] in last_log)
    for record in results[:3]:
        for key, t in (('queued', record['enqueue']), ('slotted', record['program'][1])):
            if record[key]:
                targets.add(record[key]['dev'])
                earlier_planes(lines, record['pair'], record[key], t)
    for t in sixth:
        earlier_planes(lines, t['pair'], t['at_px15'], reads[15]['time'])
    for index, read in reads.items():
        if index > 30 or read['writer'] is None:
            continue
        w = writes[read['writer']]
        targets.add(w['develop'])
        frame = (root/f'input-{index}.bin').read_bytes()
        require(len(frame) == 3110400 and frame == (root/f"w1-{w['develop']}.bin").read_bytes()
                and [fidelity.digest(frame[:2073600]), fidelity.digest(frame[2073600:])] == read['planes']
                and [s for s in lines if s.startswith('DI ') and int(s.split()[2]) == index] ==
                ['DI %d %d %d %s %s %s' % (read['time'], index, read['slot'], *read['pair'],
                                             fidelity.digest(frame))], 'different IDR tap or W1 bytes')
    selected_devs = {writes[r['writer']]['develop'] for k, r in reads.items()
                     if k <= 30 and r['writer'] is not None}
    bound = {w['develop']: w for w in writes if w['develop'] in targets
             and (w['status'] == 'matched_scope' or w['develop'] in selected_devs)}
    if not bound:
        return {}
    seals = [(int(r[2]), int(r[3]), r[4]) for r in map(str.split, lines)
             if r[:2] == ['JR', 'seal'] and int(r[2]) <= max(bound)]
    data = lineage.sealed(root, seals)
    calls = lineage.producer_calls(lines)
    results = {}
    for dev, w in bound.items():
        job, bus = jobs[dev], w['bus']
        row = dict(develop=dev, iip_turn=bus['turn'], w8_base=bus['base'], w1_ns=w['time'],
                   bytes=bus['bytes'], pitch=job['pitch'], stores=job['stores'], generation=job['raw'])
        if w['status'] != 'matched_scope':
            row['generation'] = None
            proof = lineage.observe(data, row, lines, None, calls, jobs,
                                    {v['develop']: v for v in writes})
            results[dev] = dict(raw=None, reads=proof['read_count'], base=bus['base'],
                                mixed_rows=proof['mixed_rows'], buckets=proof['buckets'])
            continue
        proof = lineage.observe(data, row, lines, None, calls, jobs, {})
        prior = data[:proof['read_events'][0]]
        stores = prior[prior['kind'] == lineage.STORE+128+dev]
        expected = np.sort(np.concatenate([int(s['y'], 16)+np.arange(1695)*job['pitch']
                                           for s in job['stores']]))
        require(proof['reader'] == 3 and not proof['mixed_rows'] and proof['read_count'] == 75090
                and [s['ring'] for s in job['stores']] == [0, 1]
                and all(int(s['c'], 16)-int(s['y'], 16) == 1130*job['pitch'] for s in job['stores'])
                and len(stores) == 3390 and np.all(stores['dev'] == dev) and np.all(stores['size'] == 2014)
                and np.all(stores['ns'] == job['time']) and np.all(np.diff(expected) >= 2014)
                and np.array_equal(np.sort(stores['addr']), expected), 'missing active rows or mixed IIP')
        results[dev] = dict(raw=job['raw'], reads=proof['read_count'], pitch=job['pitch'])
    return results


# Independently pinned passive decision observer; no CLI override.
DECISION = 'aafa5d67a95b3efb44acf554972fadcb7909985d1e9de4d670710ad116437ebe'
CADENCE = 'a49440c55774c1266dc4b127319f50666c2fefb6db111f1abf89282f43ef4449'


def observer_matches(cfg):
    if cfg['binary'] in (prod.EXPECTED, DECISION, CADENCE):
        return True
    # Stage 35 passive witnesses are applicable only to the archived C1.62 withdrawal.
    return (cfg['build'], cfg['arm'], cfg['schedule']) == ('C1.62', 'drop', 'single_162') and \
        cfg['binary'] in (INNER, OUTER, WIRE)


def check(root):
    log = root.with_suffix('.log')
    cfg, folder, lines = fidelity.envelope(root/'replay', log)
    build = cfg['build']
    i = int(build == 'C1.62')
    image = prod.master(folder, build)
    run = json.loads((folder/'run.json').read_text())
    events = [json.loads(s) for s in (folder/'events.jsonl').read_text().splitlines()]
    keys = dict(prod.KEYS, two_gops='v@20,r@39,r@40.30')
    require(cfg['schedule'] in keys and run['keys'] == keys[cfg['schedule']]
            and cfg['arm'] in ('drop', 'late')
            and [s for s in lines if s.startswith('LAB-HPD ')] ==
            ['LAB-HPD 1 22000', 'LAB-HPD %d 36000' % (cfg['arm'] == 'late')],
            'not the recorded key or HPD schedule')
    require(observer_matches(cfg)
            and events == run['events'] and cfg['medium'] == cfg['case'] == 'record' and cfg['observer'] == 'rec'
            and cfg['dump_w1'] and cfg['bars'] == '1' and cfg['end_at'] == 48
            and ddc.host_status(cfg) == 'PASS' and not any(e[0] == 'probe_error' for e in events),
            'unbound recording observer')
    tp = [s.split() for s in lines if s.startswith('TP ')]
    def stamps(tag):
        return [int(r[1]) for r in tp if r[2] == 'stop' and r[4:] == [str(owner.PC[tag][i]), '0']]
    start, = stamps('start')
    stops = stamps('stop')
    stop = stops[0] if stops else None
    require(len(stops) <= 1 and [e for e in events if e[0] == 'stop'] == [['stop', 0]]*len(stops)
            and (stop is None or start < stop), 'different REC')
    if ['fs_close'] in events:
        prod.verify_flow(events, build)
    else:
        prod.open_flow(events[:events.index(['stop', 0])] if stops else events, build)
    entries = owner.queues(events, stamps('enqueue'))
    slots = [tuple(map(int, (r[1], r[4], r[5]))) for r in tp if r[2:4] == ['slot', '1084']]
    groups = banks(entries, slots)
    jobs, writes, reads, nals = fidelity.traffic(lines, False, long_session=True, unbound=[])
    require(start < entries[0]['ns'] and 0 in reads and 15 in reads, 'not a two-read observation')
    stable_inputs(lines, writes, reads)
    epochs, preview, taken = channels(root, cfg, image, lines, jobs, writes, reads)
    require(cfg['settings'] == list(map(list, ddc.request(1, 10, epochs[0]['tone']))),
            'different initial HDMI profile')
    results = []
    for k, r in reads.items():
        group, e = selected(groups, slots, k, r)
        record = load(k, r, e, jobs, writes, start, stop)
        if 'raw_time' in record:
            record['tone'], = [e['tone'] for e in epochs if e['start'] <= record['raw_time']
                               and (e['end'] is None or record['raw_time'] < e['end'])]
        previous = [p['ordinal'] for p in entries[:e['ordinal']-1] if p['pair'] == e['pair']]
        takes = [t for t in taken if t['y'] == e['pair'][0] and t['ns'] < r['time']]
        record.update(bank_issue=group+1, previous=previous, last_take=takes[-1] if takes else None,
                      vcl=nals[k][1])
        results.append(record)
    sixth = []
    for e in groups[5]:
        pair = [f'{a:x}' for a in e['pair']]
        sixth.append(dict(packet=e['ordinal'], pair=pair, at_px15=snapshot(writes, pair, reads[15]['time'])))
    result = dict(build=build, master=cfg['master'], observer=cfg['binary'], host='PASS',
                  keys=run['keys'], qemu_exit=cfg['qemu_exit'], fs_close=['fs_close'] in events,
                  log=fidelity.digest(log.read_bytes()), stock=stock(build, image), start=start, stop=stop,
                  enqueues=len(entries), banks=len(groups), sixth=sixth,
                  seventh=[e['ordinal'] for e in groups[6]], epochs=epochs, preview=preview, reads=results)
    result['rows'] = verified_rows(root, lines, jobs, writes, reads, sixth, results, epochs)
    if cfg['binary'] == INNER and i:
        result['worker'] = brackets(lines, events, nals)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    print(json.dumps(check(parser.parse_args().capture), sort_keys=True))
