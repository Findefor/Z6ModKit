"""Bind native AVC loads to node 77 by observed queue and descriptor lifetimes.

Inputs: one verified check_nikon_session.boot record, not a saved report.
Timestamps are in virtual ns. SC35 witnesses impose order, not a clock.
The caller must independently verify DI bytes and the VCL in the guest MOV.
"""
from collections import deque
import re

import check_nikon_reroute as audit
from check_nikon_input_gap import Ledger, controller
from check_nikon_owner import queues
from check_nikon_stream_boundary import witnesses
from check_nikon_cold import require
from nikon_display_packets import sites


def span(group, transitions):
    """Check all six events in real order, including a phase-3 exit inside a callback."""
    require(len(group) == 6 and all(a['t'] < b['t'] for a, b in zip(group, group[1:])),
            'interrupted callback')
    phase = group[4]['phase']
    require(len(transitions) == 1 and all(r['t'] != transitions[0] and
            r['phase'] == (3 if r['t'] < transitions[0] else 4) for r in group),
            'unwitnessed phase crossing')
    # Only for the older structural checker, after proving every original phase.
    return [dict(r, phase=phase) if r['phase'] != phase else r for r in group[:4]+group[5:]]


def inlet(lines, events, rows, build, i, *, end_ns=48_000_000_000):
    """Distinguish attempted submission, gate and successful copy."""
    clocks = {audit.PC[k][i]: [] for k in ('guard', 'enqueue')}
    for pos, line in enumerate(lines):
        if line.startswith('TP ') and (r := line.split())[2] == 'stop' and int(r[4]) in clocks:
            require(r[3] == '1' and r[5:] == ['0'], 'foreign queue CPU')
            clocks[int(r[4])].append((pos, int(r[1])))
    guard = clocks[audit.PC['guard'][i]]
    copied = clocks[audit.PC['enqueue'][i]]
    entries = queues(events, [t for _, t in copied])
    route = audit.route
    frames = [r for r in rows if r['tag'] == 'refresh' and r['frame34'][3]]
    sends = [r for r in rows if r['tag'] == 'submit34']
    require(len(frames) == len(sends) and all(a['t'] < b['t'] for a, b in zip(sends, sends[1:])),
            'different number or order of eligible frames')
    for k, (refresh, send) in enumerate(zip(frames, sends)):
        frame, factory, mode, flag, ordinal, _, cfg, lane, tone, option = refresh['frame34']
        descriptor, one, zero, slot, submitted = send['packet34']
        r = send['regs']
        require(refresh['cpu'] == 0 and send['cpu'] == 1 and refresh['t'] < send['t']
                and (k+1 == len(frames) or send['t'] < frames[k+1]['t'])
                and factory and cfg and (mode, flag, lane, option) == (10, 1, 1, 1)
                and tone in (1, 0x10001) and ordinal == submitted == k+1
                and frame == r[4] != 0 and r[0] == r[13] != 0
                and r[2] == route.OPS[build][1][1] and r[14] == route.GRAPH_SITES[build].dispatch+3
                and slot and descriptor == slot+0x18 and (one, zero) == (1, 0),
                'different frame or node 77 submission')
    states = [e[1] for e in events if e[0] == 'guard']
    require(all(e[2] == 0xc181177c for e in events if e[0] == 'guard')
            and [e[0] for e in events if e[0] in ('guard', 'enqueue', 'owner')] ==
            [tag for state in states for tag in (('guard', 'enqueue', 'owner') if state == 1 else ('guard',))],
            'missing or competing guard')
    accepted = audit.accept(sends, states, [t for _, t in guard], entries, end_ns=end_ns)
    work = [r for r in rows if r['tag'] in ('job_input', 'refresh', 'rgb_init', 'submit34')]
    packets = [e[-3] for e in events if e[0] == 'owner']
    transitions = [r['t'] for r in rows if r['tag'] == 'phase' and r['phase'] == 3]
    require(len(transitions) == 1, 'non-unique phase exit')
    by_pos = {}
    for entry, send, packet, (pos, ns) in zip(entries, accepted, packets, copied):
        k = work.index(send)
        group = span(work[k-4:k+2], transitions)
        frame, _ = route.work_group(group, build, 10, send['phase'])
        refresh = work[k-3]
        require(refresh['frame34'][0] == frame == send['regs'][4]
                and refresh['frame34'][4] == send['packet34'][4]
                and send['phase'] in (3, 4), 'foreign job 9 or drain')
        by_pos[pos] = dict(entry, q=entry['ordinal'], ordinal=send['packet34'][4], frame=frame,
                           factory=refresh['frame34'][1], work=refresh['regs'][0],
                           refresh=refresh['t'], cfg=refresh['frame34'][6],
                           packet=tuple(packet), submit=send['t'], guard=guard[sends.index(send)][1],
                           enqueue=ns)
    return by_pos


def match_descriptors(popped, data):
    """Require a bijection, not a guessed rank or a match on just the luma base."""
    candidates = {tuple(p['pair']): p for p in popped}
    require(len(candidates) == 3 and len(data) == 9, 'ambiguous or incomplete descriptor')
    ordered = []
    for j in (0, 3, 6):
        size, y, c = data[j:j+3]
        require(size == 3110400 and (y, c) in candidates, 'ambiguous or foreign builder pair')
        ordered.append(candidates.pop((y, c)))
    return ordered


def programmed(lines, inlet_records, i):
    """Follow successful FIFO pops to builder data. Match complete triples by value.

    No positional inference: a duplicate pair within a batch is ambiguous.
    Repeated addresses in disjoint lifetimes are resolved by the FIFO ledger.
    """
    tags = {sites(i)[name]: name for name in ('offer', 'pop', 'encode', 'reuse')}
    steps = dict(inlet_records)
    for hit in witnesses(lines, tags):
        if hit['tag'] in tags.values():
            steps[hit['pos']] = hit
    fifo = Ledger()
    popped = []
    batches = deque()
    banks = [[0]*11 for _ in range(2)]
    for pos, item in sorted(steps.items()):
        if pos in inlet_records:
            require(item['groups'] == banks, 'descriptor snapshot disagreement')
            fifo.accept(dict(item, ordinal=item['q']))
            continue
        r = item['regs']
        tag = item['tag']
        require(item['cpu'] == 1 and tag != 'reuse', 'foreign CPU or fallback')
        state = controller(lines, item, i)
        if tag == 'offer':
            require(r[2] == (0xc1d41ca8, 0xc1d3f228)[i] and r[14] == (0x104a43e7, 0x104a3517)[i],
                    'foreign adapter')
            fifo.transfer(r[1], r[3])
        elif tag == 'pop':
            require(r[4] == 1 and r[7] == len(popped) and item['ptr'] == r[13]+0x30
                    and r[14] == (0x103deb65, 0x103ddc8d)[i], 'failed or misplaced pop')
            fifo.pop(r[4], item['data'])
            popped.append((r[13], fifo.items[fifo.taken-1]))
        else:
            data = item['data']
            require(r[:3] == [3110400, 1920, 3] and item['ptr'] == r[3] == r[13]+4
                    and len(data) == 9 and len(popped) == 3 and all(sp == r[13] for sp, _ in popped),
                    'incomplete descriptor')
            ordered = match_descriptors([entry for _, entry in popped], data)
            # Controller snapshot at builder entry: first bank = 0, then alternate.
            bank, other, count = state[-3:]
            require(bank in (0, 1) and other == int(bool(batches) and not bank)
                    and count == fifo.taken-3, 'wrong controller bank or count')
            banks[bank] = [3]+data+[0]
            batches.append((pos, bank, ordered))
            popped.clear()
    require(not popped and fifo.offered == len(fifo.items), 'missing transfers or tail batches')
    return batches


def loads(lines, batches, expected=60):
    """Replay programmed slots and W1C retirements, then dereference each DI tap."""
    require(expected in (60, 75) and len(batches) == expected//3+2, 'missing or unexpected builder calls')
    total = len(batches)
    active = {}
    records = []
    tick = None
    status = None
    retired = 0
    last = -1
    end = None
    pending = deque()
    for pos, line in enumerate(lines):
        if not line.startswith(('TP ', 'OW ', 'DI ', 'VF ', 'PX ')):
            continue
        r = line.split()
        if r[0] == 'TP' and r[2:4] == ['slot', '1084']:
            require(not tick and not status and not end, 'interrupted bank or terminal')
            ns, slot, value = int(r[1]), int(r[4]), int(r[5])
            require(last < ns, 'program clock order')
            last = ns
            if not pending:
                require(batches, 'unexpected program')
                trace, bank, batch = batches.popleft()
                group = total-len(batches)
                require(trace < pos and bank == slot//32 and bank not in active
                        and len(active) < 2, 'missing descriptor or live bank overwrite')
                active[bank] = {}
                for j, entry in enumerate(batch):
                    dest = 32*bank+4*j
                    record = dict(q=entry['q'], frame=entry['frame'], factory=entry['factory'],
                                  work=entry['work'], refresh=entry['refresh'], cfg=entry['cfg'],
                                  ordinal=entry['ordinal'], descriptor=entry['descriptor'], packet=entry['packet'],
                                  submit=entry['submit'], guard=entry['guard'], enqueue=entry['enqueue'],
                                  slot=dest, bank=bank, group=group, pair=[f'{v:x}' for v in entry['pair']],
                                  program=[])
                    active[bank][dest] = record
                    pending.extend((dest+k, v, record) for k, v in enumerate(entry['pair']))
            address, programmed_value, record = pending.popleft()
            require((slot, value) == (address, programmed_value) and record['enqueue'] < ns, 'wrong program')
            record['program'].append(ns)
        elif r[0] == 'TP' and r[2] == 'sync':
            ns = int(r[1])
            require(not pending and not tick and not status and not end and last < ns
                    and len(r) == 7 and int(r[3]) == len(records), 'misordered sync')
            last = ns
            if r[4:6] == ['1', '0']:
                end = ns
            else:
                require(r[4] == '0' and int(r[6]) & 4095 == 15 and 0 in active
                        and int(r[5]) == int(active[0][0]['pair'][0], 16), 'unrelated sync')
                tick = ns
        elif r[0] == 'DI':
            slot = int(r[3])
            record = active.get(slot//32, {}).get(slot)
            require(tick is not None and record and 'load' not in record and len(r) == 7
                    and r[1:3] == [str(tick), str(len(records))] and record['group'] == retired+1
                    and r[4:6] == record['pair'] and re.fullmatch('[0-9a-f]{64}', r[6]),
                    'ambiguous DI')
            record.update(n=len(records)+1, load=tick, di=r[6])
            records.append(record)
        elif r[0] == 'VF' and r[2] == 'nal':
            require(tick is not None and records and records[-1]['load'] == tick
                    and r[1:6] == [str(tick), 'nal', str(len(records)-1), '1', '1']
                    and len(r) == 7 and re.fullmatch('[0-9a-f]{64}', r[6]), 'foreign VCL')
            records[-1]['slice'] = r[6]
            tick = None
        elif r[0] == 'OW':
            ns = int(r[1])
            require(not pending and not tick and not end and ns > last and int(r[3]) == len(records),
                    'out-of-order bank receipt')
            last = ns
            if r[2] == 'status':
                require(not status and len(r) == 5, 'duplicate status')
                status = r[3:5]
            else:
                require(r[2] == 'ack' and len(r) == 6 and status == r[3:5], 'missing W1C')
                mask = int(r[4]) & 0x30000
                require(mask in (0x10000, 0x20000) and mask == int(r[5]) & 0x30000,
                        'wrong W1C bank')
                bank = int(mask == 0x20000)
                require(bank in active and all(x['group'] == retired+1 and 'slice' in x
                                               for x in active[bank].values()), 'early or foreign W1C')
                for item in active.pop(bank).values():
                    item['ack'] = ns
                status = None
                retired += 1
        elif r[0] == 'PX' and r[2] == 'read':
            raise ValueError('not per-input encoding')
    require(end and not batches and not pending and not tick and not status and retired == expected//3
            and len(records) == expected and len(active) == 2, 'incomplete AVC coverage')
    return records


def bind(lines, events, rows, build, expected=60):
    """Return one-based coded sample and queue IDs, without assuming rotation."""
    require(build in ('C1.70', 'C1.62'), 'unknown build')
    i = int(build == 'C1.62')
    entries = inlet(lines, events, rows, build, i)
    records = loads(lines, programmed(lines, entries, i), expected)
    for record in records:
        pair = [int(x, 16) for x in record['pair']]
        require(not any(p['q'] > record['q'] and p['enqueue'] <= record['load']
                        and p['pair'] == pair
                        for p in entries.values()), 'intervening enqueue of the same pair')
    return records


def check_formula(records):
    """Post hoc comparison only; never used to bind a packet."""
    for record in records:
        group, index = divmod(record['n']-1, 3)
        require(record['q'] == 3*group+(3, 1, 2)[index], 'rotation counterexample')
