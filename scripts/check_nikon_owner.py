"""One marked boot: follow queue copies, AVC bank leases and the actual W1 writes."""
import argparse
import json
from pathlib import Path

import check_nikon_fidelity as fidelity
from check_nikon_cold import require
from check_w8_row_selection import program, select
from run_w8_full_movie import PC


def queues(events, stamps):
    """At the existing enqueue stop SP still points at the 32-byte packet."""
    items = []
    for i, event in enumerate(events):
        if event[0] == 'enqueue':
            require(event == ['enqueue', 1] and i+1 < len(events) and events[i+1][0] == 'owner',
                    'missing accepted packet witness')
        if event[0] != 'owner':
            continue
        _, caller, source, n, repeat, j, k, words, packet, ring, groups = event
        require(i and events[i-1] == ['enqueue', 1] and [n, repeat, j, k] == [1, 0, 0, 0]
                and len(words) == 7 and packet == words+[0] and len(ring) == 152
                and len(groups) == 2 and all(len(g) == 11 for g in groups), 'inconsistent inlet')
        # 28-byte input: active w,h and zero crop at +10/+12/+14.
        require(words[2] >> 16 == 1920 and words[3] == 1080 and words[6]-words[5] == 0x1ffe00,
                'different active rectangle or planes')
        require(len(items) < len(stamps) and (not items or items[-1]['ns'] < stamps[len(items)]),
                'ambiguous enqueue order')
        items.append(dict(ordinal=len(items)+1, ns=stamps[len(items)], caller=caller, descriptor=source,
                          pair=words[5:], ring=ring, groups=groups))
    require(items and len(items) == len(stamps), 'enqueue clock mismatch')
    return items


def receipt(group, start, end, rows):
    """The bank W1C is observable, unlike a physical last-use guarantee."""
    bank_bit = 0x10000 << (group % 2)
    require([r[2] for r in rows] == ['status', 'ack'], 'missing or repeated bank receipt')
    read, clear = rows
    t, u = int(read[1]), int(clear[1])
    require(len(read) == 5 and len(clear) == 6 and start < t < u < end and
            read[3:5] == clear[3:5] and int(read[3]) == (group+1)*3 and
            int(read[4]) & 0x30000 == int(clear[5]) & 0x30000 == bank_bit,
            'late or unrelated bank receipt')
    return u


def lease(group, entries, slots, syncs, acknowledgements):
    """Verify every active triple, not just the head selected by an IDR."""
    start = 3*group
    indices = [start+2, start, start+1]
    bank = group % 2
    first = slots[0][0]
    require(len(slots) == 6 and [s[1] for s in slots] == [32*bank+i for i in (0, 1, 4, 5, 8, 9)]
            and all(a[0] < b[0] for a, b in zip(slots, slots[1:]))
            and [s[2] for s in slots] == [v for j in indices for v in entries[j]['pair']],
            'bank disagrees with queued triple')
    require(entries[start+2]['ns'] < first and slots[-1][0] < syncs[start]
            and (group < 2 or acknowledgements[group-2] < first), 'refill outside lease')
    expected = [3]
    for j in indices:
        expected.extend([0x2f7600, *entries[j]['pair']])
    # The descriptor can exist before the first MMIO program. Sample it
    # independently at an enqueue after programming, before bank recycling.
    snapshots = [e for e in entries if slots[-1][0] < e['ns'] < acknowledgements[group]]
    require(snapshots and all(e['groups'][bank][:10] == expected for e in snapshots),
            'missing grouped descriptor')
    return indices


def ring_witness(entry, entries, issued, retired):
    """Require the exact FHD record and both cursor observations for an IDR owner."""
    n = entry['ordinal']
    pair = entry['pair']
    idx = n % 30
    expected = [0x04380780, pair[0], 1920, pair[1], 1920]
    seen = [e for e in entries[n:] if e['ns'] < issued and
            0 < (idx-e['ring'][-1]) % 30 <= (e['ring'][-2]-e['ring'][-1]) % 30]
    require(all(e['ring'][5*idx:5*idx+5] == expected and e['ring'][-2] == (e['ordinal']-1) % 30
                for e in seen), 'inconsistent resident record')
    drained = [e for e in entries[n:] if issued < e['ns'] < retired and e['ring'][-1] == idx]
    require(all(e['ring'][5*idx:5*idx+5] == [0]*5 for e in drained), 'cursor without cleared record')
    # The initial two groups may already have drained at first programming.
    return dict(index=idx, resident_at=[e['ordinal'] for e in seen],
                read_cursor_at=drained[0]['ordinal'] if drained else None)


def turns(rows, first, last, writes):
    regs, taken, logged = {}, [], {w['time']: w for w in writes if first <= w['time'] <= last}
    for r in rows:
        if r[:2] == ['RS', 'set'] and int(r[2]) <= last:
            program(regs, r)
        if r[:2] != ['RS', 'take'] or r[3] != '0' or not first <= int(r[2]) <= last:
            continue
        n = len(taken)+1
        row = select(regs, r, n)
        y, w8 = int(row['W1'], 16), int(row['W8'], 16)
        out = logged.pop(row['ns'], None)
        valid = w8 >= 0x80000000 and not (w8 & 127)
        require(valid == bool(out), 'different W8 eligibility vs measured W1')
        if out:
            require(out['bus']['turn'] == n and out['bus']['base'] == row['W8'] and
                    int(out['pair'][0], 16) == y, 'different row output')
        taken.append(dict(turn=n, ns=row['ns'], row=row['row'], y=y, w8=w8,
                          programmed=regs[row['row'], 1][0], w8_set=row['set_ns'], wrote=bool(out)))
    require(taken and not logged, 'unbound W1 write')
    return taken


def refusals(lines, selection):
    """Match the optional dry-trace failure to this exact selected row."""
    messages = [s.split() for s in lines if s.startswith('RR ') and
                selection[0]['ns'] <= int(s.split()[1]) <= selection[-1]['ns']]
    missed = [t for t in selection if not t['wrote']]
    require(missed and len(messages) == len(missed), 'incomplete dry-trace refusals')
    for msg, turn in zip(messages, missed):
        y, w8 = turn['y'], turn['w8']
        reason = (f"RR {turn['ns']} {turn['turn']} 35 {y:x} {w8:x} w1<35<48<2d<(10000000)w8 "
                  f"window 8 outside DRAM or implausible: plane 0 {hex(w8) if w8 else '0'} "
                  f"pitch 2016, plane 1 {w8+0x22c2c0:#x} pitch 2016, 2014x1130")
        require(msg == reason.split(), 'different dry-trace refusal')
    return [t['turn'] for t in missed]


def reconcile(arm, lines, events, *, require_reason=False):
    require(arm["observer"] in ("state", "fields"), "wrong ownership observer")
    if arm["observer"] == "state":
        fidelity.published(arm, strict=True)
    rows = [s.split() for s in lines if s.startswith(('TP ', 'RS ', 'OW '))]
    pc = PC['enqueue'][int(arm['build'] == 'C1.62')]
    stamps = [int(r[1]) for r in rows if r[2] == 'stop' and r[4:] == [str(pc), '0']]
    entries = queues(events, stamps)
    syncs = [n[0] for n in arm['nals']]
    programmed = [(int(r[1]), int(r[4]), int(r[5])) for r in rows if r[2:4] == ['slot', '1084']]
    obs = [r for r in rows if r[0] == 'OW']
    groups, rem = divmod(len(syncs), 3)
    require(not rem and groups and len(obs) == groups*2 and len(programmed) == (groups+2)*6
            and len(entries) >= (groups+2)*3, 'incomplete groups')
    ack = []
    for g in range(groups):
        # No missing response can be repaired by the next same-bank pulse.
        deadline = syncs[g*3+3] if g+1 < groups else next(int(r[1]) for r in rows
                                                         if r[2] == 'sync' and r[4] == '1')
        ack.append(receipt(g, syncs[g*3+2], deadline, obs[2*g:2*g+2]))
    selection = turns(rows, min(j['time'] for j in arm['jobs'].values()), syncs[-1], arm['writes'])
    rejected = refusals(lines, selection) if require_reason else None
    results, issued = [], {}
    for g in range(groups):
        slots = programmed[6*g:6*g+6]
        chosen = lease(g, entries, slots, syncs, ack)
        for pos, index in enumerate(chosen):
            issued[index] = dict(input=index+1, descriptor=entries[index]['descriptor'],
                                 enqueue=entries[index]['ns'], programmed=slots[2*pos][0],
                                 slot=slots[2*pos][1], ack=ack[g])
            i = g*3+pos
            if i not in arm['reads'] or i >= len(arm['timeline']):
                continue
            e, read = entries[index], arm['reads'][i]
            require(read['slot'] == slots[2*pos][1] and read['programmed'] == [[t, v] for t, _, v in slots[2*pos:2*pos+2]]
                    and [int(v, 16) for v in read['pair']] == e['pair'], 'different encoder read')
            prev = [a['ordinal'] for a in entries[:index] if a['pair'] == e['pair']]
            ring = ring_witness(e, entries, slots[0][0], ack[g])
            matching = [t for t in selection if t['y'] == e['pair'][0] and t['ns'] < read['time']]
            writer = arm['writes'][read['writer']]
            require(matching and [t['ns'] for t in matching if t['wrote']][-1:] == [writer['time']],
                    'inconsistent scheduled writer')
            if g >= 2:
                require(ring['resident_at'] and ring['read_cursor_at'], 'missing ring evidence')
            earlier = [issued[j-1] for j in prev]
            require(all(t['ack'] < e['ns'] for t in earlier), 'pair reused before prior bank ACK')
            replacement = programmed[6*(g+2)+2*pos:6*(g+2)+2*pos+2]
            require(replacement[0][0] > ack[g] and replacement[0][1] == read['slot']
                    and replacement[1][1] == read['slot']+1
                    and [x[2] for x in replacement] == entries[index+6]['pair'], 'wrong next slot lease')
            results.append(dict(sample=i+1, inputs=[j+1 for j in chosen], prior=earlier,
                                next_programmed=replacement[0][0], next_pair=entries[index+6]['pair'],
                                descriptor=e['descriptor'], pair=e['pair'], enqueue=e['ns'], ring=ring,
                                prior_ack=ack[g-2] if g>=2 else None, programmed=slots[2*pos][0],
                                read=read['time'], ack=ack[g], slot=read['slot'], generation=read['generation'],
                                writer=writer['time'], latest=read['latest_w1'], matches=matching,
                                last_turn=next(t for t in reversed(selection) if t['ns'] < read['time'])))
    require([r['sample'] for r in results] == list(fidelity.STATE_IDRS), 'not four published reads')
    return dict(enqueues=len(entries), active_groups=groups, extra_slot_words=len(programmed)-6*groups,
                max_ack_ns=max(u-syncs[3*i+2] for i,u in enumerate(ack)), turns=len(selection),
                no_w1=[r['turn'] for r in selection if not r['wrote']], w8_refused=rejected, published=results)


def check(path, developer=None, *, require_reason=False):
    config, folder, lines = fidelity.envelope(path/'replay', path.with_suffix('.log'))
    arm = fidelity.capture(path, developer=developer)
    events = [json.loads(s) for s in (folder/'events.jsonl').read_text().splitlines()]
    result = reconcile(arm, lines, events, require_reason=require_reason)
    return arm, dict(result, build=config['build'], host=arm['host'], binary=arm['binary'],
                     log_sha256=arm['log_sha256'], observer=arm['observer'])


def polarity_pair(arm, other, *, developer=False):
    """Ownership pairs vary FE polarity, never the observer (even without replay)."""
    require(arm['observer'] == other['observer'], 'ownership pair needs the same observer')
    require(type(arm['inverse']) is type(other['inverse']) is bool
            and arm['inverse'] != other['inverse'], 'ownership pair needs opposite polarities')
    return fidelity.compare(arm, other, strict_state=developer)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('capture', type=Path)
    cli.add_argument('--baseline', type=Path, help='independent earlier state control, not a source of missing data')
    cli.add_argument('--pair', type=Path, help='opposite polarity, same observer and ELF')
    cli.add_argument('--developer', type=Path)
    cli.add_argument('--require-reason', action='store_true', help='require actual W8 diagnostic on every missed W1')
    args = cli.parse_args()
    arm, report = check(args.capture, args.developer, require_reason=args.require_reason)
    if args.baseline:
        old = fidelity.capture(args.baseline)
        require(arm['binary'] != old['binary'] and all(arm[k] == old[k] for k in
                ('build', 'observer', 'inverse', 'initial', 'movie', 'jobs', 'writes', 'reads', 'nals', 'timeline')),
                'same binary or observer changed trajectory')
        report['baseline_equal'] = True
    if args.pair:
        other, report['other'] = check(args.pair, args.developer, require_reason=args.require_reason)
        report['contrast'] = polarity_pair(arm, other, developer=args.developer is not None)
    print(json.dumps(report, indent=2))
