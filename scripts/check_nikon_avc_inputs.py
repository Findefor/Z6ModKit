"""One late guest: six resident pairs per sync, with optional measured queue receipts."""
import argparse
from bisect import bisect_left
from collections import Counter
import json
from pathlib import Path

import check_nikon_fidelity as fidelity
import check_nikon_late_rec as late
import check_nikon_lineage as lineage
from check_nikon_cold import require
from run_w8_full_movie import PC


SLOTS = (0, 4, 8, 32, 36, 40)
ORDER = (3, 1, 2)
SIZE = 1920*1080
RING_BASE, ROW_SIZE, ROW_COUNT = 0x2200, 0x40, 8
WINDOWS = (1, 3, 4, 6, 8)


def spans(pair):
    return tuple(fidelity.plane_ranges(*pair, 1920, 1080, 1920, 1920))


def overlaps(left, right):
    return any(a < d and c < b for a, b in left for c, d in right)


def histories(writes, pairs):
    """Last W1 transaction touching either plane. Partial alias invalidates the pair."""
    footprints = [spans(w['pair']) for w in writes]
    require(all(a['time'] < b['time'] for a, b in zip(writes, writes[1:])), 'W1 clock ambiguity')
    result = {}
    for pair in pairs:
        area = spans(pair)
        hits = [i for i, fp in enumerate(footprints) if overlaps(fp, area)]
        result[pair] = ([writes[i]['time'] for i in hits], hits)
    return result


def surface(pair, history, writes, ns):
    times, hits = history
    k = bisect_left(times, ns)
    require(k == len(times) or times[k] != ns, 'ambiguous sync/write order')
    result = dict(writer=None, next_overlap_ns=times[k] if k < len(times) else None)
    if not k:
        return dict(result, state='no_observed_w1')
    index = hits[k-1]
    w = writes[index]
    result.update(last_overlap_ns=w['time'], last_overlap_dev=w['develop'])
    if tuple(w['pair']) != pair:
        return dict(result, state='partial_alias')
    result.update(state='w1', writer=index, age_ns=ns-w['time'], dev=w['develop'],
                  candidate=w['raw_candidate'], source=w['status'],
                  scoped_fe=w['marker'] if w['status'] == 'matched_scope' else None)
    return result


def batches(lines, build, events, nals, monitored):
    rows = [s.split() for s in lines if s.startswith(('TP ', 'OW '))]
    syncs = [n[0] for n in nals]
    ticks = [r for r in rows if r[2] == 'sync']
    require(syncs and len(ticks) == len(syncs)+1
            and all(r[3:5] == [str(i), str(int(i == len(syncs)))] for i, r in enumerate(ticks))
            and syncs == [int(r[1]) for r in ticks[:-1]] and ticks[-1][5] == '0',
            'sync coverage or terminal reset')
    end = int(ticks[-1][1])
    require(end > syncs[-1], 'misordered ending')
    programmed = [(int(r[1]), int(r[4]), int(r[5])) for r in rows if r[2:4] == ['slot', '1084']]
    groups = len(syncs)//3
    require(len(programmed) == (groups+2)*6 and all(a[0] < b[0] for a, b in zip(programmed, programmed[1:])),
            'incomplete or reordered slot writes')
    ack = [None]*groups
    obs = [r for r in rows if r[0] == 'OW']
    entries = []
    if monitored:
        # Existing #62 queue decoder and bank W1C witness; no second protocol.
        from check_nikon_owner import queues, receipt, lease
        pc = PC['enqueue'][int(build == 'C1.62')]
        stamps = [int(r[1]) for r in rows if r[2] == 'stop' and r[4:] == [str(pc), '0']]
        entries = queues(events, stamps)
        require(len(entries) >= (groups+2)*3 and len(obs) == groups*2, 'missing queue or bank receipt')
        for g in range(groups):
            ack[g] = receipt(g, syncs[3*g+2], syncs[3*g+3] if 3*g+3 < len(syncs) else end, obs[2*g:2*g+2])
    else:
        require(not obs and not any(e[0] == 'owner' for e in events), 'unexpected owner observer')
    banks = []
    for g in range(groups+2):
        chunk = programmed[g*6:g*6+6]
        begin = 0 if g < 2 else syncs[3*(g-2)+2]
        deadline = syncs[max(0, 3*(g-1))] if 3*(g-1) < len(syncs) else end
        require(begin < chunk[0][0] and chunk[-1][0] < deadline and
                [x[1] for x in chunk] == [32*(g%2)+i for i in (0, 1, 4, 5, 8, 9)], 'misplaced bank refill')
        if monitored:
            require((not g or g < 2 or ack[g-2] < chunk[0][0])
                    and entries[3*g+2]['ns'] < chunk[0][0], 'late queue or early bank reuse')
            if g < groups:
                require(lease(g, entries, chunk, syncs, ack) == [3*g+j-1 for j in ORDER], 'queue order')
        bank = []
        for j, rank in enumerate(ORDER):
            y, c = chunk[2*j:2*j+2]
            require(c[2]-y[2] == 0x1ffe00, 'non-FHD pair')
            ordinal = 3*g+rank
            if monitored:
                require(entries[ordinal-1]['pair'] == [y[2], c[2]], 'wrong enqueued pair')
            bank.append(dict(slot=y[1], group=g, pair=(f'{y[2]:x}', f'{c[2]:x}'),
                             program_ns=[y[0], c[0]], bank_ack_ns=ack[g] if g < groups else None,
                             enqueue=ordinal if monitored else None))
        banks.append(bank)
    for i, tick in enumerate(ticks[:-1]):
        active = 2*((i//3+1)//2)
        require(int(tick[5]) == int(banks[active][0]['pair'][0], 16), 'sync slot zero mismatch')
    return banks, end


def diagnostic(directory, lines, nals, frames, writes, monitored):
    taps = [s.split() for s in lines if s.startswith('DI ')]
    files = set(directory.glob('input-*.bin'))
    expected = {directory/f'input-{i}.bin' for i in range(len(nals))} if monitored else set()
    require(files == expected and len(taps) == (len(nals) if monitored else 0), 'incomplete diagnostic inputs')
    for i, tap in enumerate(taps):
        f = frames[i]
        picked = f['positions'][i % 6]
        data = (directory/f'input-{i}.bin').read_bytes()
        digest = fidelity.digest(data)
        require(tap == ['DI', str(nals[i][0]), str(i), str(picked['slot']), *picked['pair'], digest]
                and len(data) == SIZE*3//2, 'diagnostic read identity')
        f['diagnostic_sha256'] = digest
        index = picked['writer']
        if index is None:
            f['diagnostic_binding'] = 'unbound_blank' if not any(data) else 'unbound_other'
        else:
            same = writes[index]['planes'] == [fidelity.digest(data[:SIZE]), fidelity.digest(data[SIZE:])]
            f['diagnostic_binding'] = 'equal_w1' if same else 'different_from_w1'
        require(f['kind'] != 'IDR' or f['diagnostic_binding'] == 'equal_w1', 'diagnostic/actual IDR conflict')


def lifetime(banks, end, writes, reads):
    """Split each programmed residence at every actual W1 overlap, even between syncs."""
    history = histories(writes, {p['pair'] for bank in banks for p in bank})
    versions = []
    for g, bank in enumerate(banks):
        for pos, entry in enumerate(bank):
            start = entry['program_ns'][1]
            until = banks[g+2][pos]['program_ns'][0] if g+2 < len(banks) else end
            pair = entry['pair']
            times, hits = history[pair]
            require(start < until and start not in times and until not in times, 'ambiguous residence boundary')
            boundaries = [start]+[t for t in times if start < t < until]
            for first, last in zip(boundaries, boundaries[1:]+[until]):
                k = bisect_left(times, first+1)
                w = writes[hits[k-1]] if k else None
                bound = w and tuple(w['pair']) == pair
                index = hits[k-1] if bound else None
                samples = [i+1 for i, r in reads.items() if first < r['time'] < last
                           and r['slot'] == entry['slot'] and r['writer'] == index and tuple(r['pair']) == pair]
                reason = 'overwritten' if last < until else ('reprogrammed' if until < end else 'end_bound')
                versions.append(dict(group=g, slot=entry['slot'], start_ns=first, until_ns=last,
                                     pair=pair, writer=index, dev=w['develop'] if bound else None,
                                     next_overlap_ns=times[k] if k < len(times) else None,
                                     bank_ack_ns=entry['bank_ack_ns'], actual_samples=samples, end=reason))
    require(sorted(n for v in versions for n in v['actual_samples']) == sorted(i+1 for i in reads),
            'actual read outside unique residence')
    return versions


def reconstruct(banks, writes, reads, nals):
    pairs = {p['pair'] for bank in banks for p in bank}
    history = histories(writes, pairs)
    seen = {r['writer']: i+1 for i, r in reads.items() if r['writer'] is not None}
    frames = []
    clocks = [w["time"] for w in writes]
    for i, (t, _) in enumerate(nals):
        g = i//3
        residents = [p for bank in banks[g:g+2] for p in bank]
        residents.sort(key=lambda p: p['slot'])
        require([p['slot'] for p in residents] == list(SLOTS), 'incomplete positions')
        positions = []
        for p in residents:
            pair = p['pair']
            require(p['program_ns'][1] < t, 'not resident at sync')
            state = surface(pair, history[pair], writes, t)
            if state['writer'] is not None:
                state['native_read_sample'] = seen.get(state['writer'])
            positions.append(dict(p, **state))
        picked = positions[i % 6]
        require((i in reads) == (i % 15 == 0), 'IDR read coverage')
        if i in reads:
            r = reads[i]
            require(r['slot'] == picked['slot'] and tuple(r['pair']) == picked['pair']
                    and r['time'] == t and r['writer'] == picked['writer']
                    and [a[0] for a in r['programmed']] == picked['program_ns'], 'IDR not bound to active input')
        ready = bisect_left(clocks, t)-1
        require(ready >= 0 and (ready+1 == len(clocks) or clocks[ready+1] != t), 'ambiguous latest W1')
        frames.append(dict(sample=i+1, ns=t, latest_w1_dev=writes[ready]['develop'],
                           kind='IDR' if i in reads else 'P_SKIP',
                           potential_slot=picked['slot'], actual_slot=reads[i]['slot'] if i in reads else None,
                           positions=positions))
    return frames


def row_sources(lines, *, latch=False):
    """Bind the selected word to the last preceding native MMIO write, in trace order."""
    regs, takes = {}, {}
    require(latch is False or latch is True or latch in ('w1', 'running', 'group', 'prepare'), 'unknown latch mode')
    coding = False
    bank = {}
    latest = None
    clock = -1
    for pos, line in enumerate(lines):
        if latch in ('running', 'group', 'prepare') and line.startswith('TP ') and line.split()[2] == 'arm':
            off, value = map(int, line.split()[3:5])
            if (off == 0xc00 and value == 0x800 if latch == 'prepare' else off == 0x440 and value & 1):
                coding = True
            elif off == 0xc00 and value == 0x2000:
                coding = False
        if line.startswith('RS set '):
            require(pos and lines[pos-1].startswith('RP '), 'missing RP before row-register set')
        if line.startswith('RP '):
            fields = line.split()
            require(len(fields) == 20, 'incomplete store PC/register capture')
            ns = int(fields[1])
            addr, value, pc, *cpu = map(lambda s: int(s, 16), fields[2:])
            require(RING_BASE <= addr < RING_BASE+ROW_COUNT*ROW_SIZE and addr % 4 == 0
                    and 0 < ns and ns >= clock and pos+1 < len(lines)
                    and lines[pos+1] == f'RS set {ns} {addr:x} 4 {value:x}',
                    'unpaired MMIO store')
            # The paired RS record is consumed by the next iteration.
            row, slot = divmod((addr-RING_BASE)//4, ROW_SIZE//4)
            regs[row, slot] = dict(ns=ns, value=value, offset=addr, pc=pc, cpu=cpu, row=row)
            if slot == 8:
                latest = regs[row, slot]
            clock = ns
        if line.startswith('RS take '):
            fields = line.split()
            require(len(fields) == 11, 'incomplete take')
            ns, ch, turn, row = map(int, fields[2:6])
            if ch != 0:
                continue
            require(0 < ns and ns >= clock and ns not in takes and turn > 0 and row == (turn-1) % ROW_COUNT,
                    'wrong row or repeated take')
            if latch and row % 4 == 0:
                bank = regs.copy()
            held_y = latch == 'w1' or (latch == 'running' and coding)
            held_group = latch is True or (latch in ('group', 'prepare') and coding)
            words = [(bank if held_group or (held_y and win == 1) else regs).get((row, win))
                     for win in WINDOWS]
            require([w['value'] if w else 0 for w in words] ==
                    list(map(lambda x: int(x, 16), fields[6:])), 'selected row differs from programmed words')
            peers = [regs[r, 8]['value'] if (r, 8) in regs else 0 for r in range(ROW_COUNT)]
            takes[ns] = dict(turn=turn, row=row, W1=words[0], W8=words[-1], latest_w8=latest, peers=peers)
            if latch:
                takes[ns].update(published_y=regs.get((row, 1)), published_w8=regs.get((row, 8)))
            clock = ns
    require(takes, 'no row takes')
    return takes


def verify_timers(lines):
    """The next TP count independently witnesses whether a take was omitted."""
    tick = None
    took = 0
    for line in lines:
        if line.startswith('TP ') and line.split()[2] == 'iip':
            row = line.split()
            ns, count = int(row[1]), int(row[3])
            require(tick is None or (ns > tick[0] and count == took), 'incomplete IIP take sequence')
            tick = (ns, count)
            took = 0
        elif line.startswith('RS take '):
            row = line.split()
            if int(row[3]) == 0:
                require(tick and not took and tick == (int(row[2]), int(row[4])-1),
                        'duplicate or misbound IIP take')
                took = int(row[4])
    require(tick is not None, 'missing IIP timer')


def target_rows(lines, frames, writes):
    """Distinguish no prior W1 from retained older bytes after an invalid W8 target."""
    # Verify *every* channel-0 take before using Y as an index. A forged
    # non-matching Y would otherwise silently fall back to a previous take.
    takes = row_sources(lines)
    active, result = {}, Counter()
    i = 0
    for line in lines:
        if line.startswith('RS take '):
            row = line.split()
            if int(row[3]) == 0:
                t = int(row[2])
                selected = takes[t]
                if selected['W1']:
                    active[selected['W1']['value']] = (t, selected)
        if not line.startswith('TP ') or line.split()[2] != 'sync' or line.split()[4] == '1':
            continue
        frame = frames[i]
        p = frame['positions'][i % 6]
        i += 1
        y = int(p['pair'][0], 16)
        require(y in active and active[y][0] < frame['ns'], 'missing or future target')
        t, selected = active[y]
        turn = selected['turn']
        require(selected['W8'] is not None, 'missing W8 target')
        b = selected['W8']['value']
        require(b & 0xfff00000 != 0x80000000, 'stream-page control is not a DRAM target')
        valid = b >= 0x80000000 and not b % 128
        if valid:
            require(p['writer'] is not None and p['last_overlap_ns'] == t
                    and int(writes[p['writer']]['bus']['base'], 16) == b
                    and writes[p['writer']]['bus']['turn'] == turn, 'unbound eligible target')
            reason = 'target_wrote'
        else:
            require(p.get('last_overlap_ns', 0) < t, 'write despite invalid target')
            reason = 'retained' if p['writer'] is not None else 'no_prior_pair'
        frame['target'] = dict(turn=turn, row=selected['row'], ns=t, w8=f'{b:x}',
                               programmed=selected['W8']['ns'], result=reason)
        result[reason] += 1
    require(i == len(frames), 'missing target observation')
    return dict(result)


def analyze(directory, report):
    cfg, folder, lines = fidelity.envelope(directory/'replay', directory.with_suffix('.log'))
    require(cfg['binary'] in (late.INPUT_ELF, late.ROW_ELF), 'unexpected observer')
    require(report['log_sha256'] == fidelity.digest(directory.with_suffix('.log').read_bytes())
            and report['binary'] == cfg['binary'] and report['build'] == cfg['build'], 'different guest')
    monitored = cfg['binary'] != late.ROW_ELF
    _, writes, reads, nals = fidelity.traffic(lines, False, unbound=[], long_session=True)
    extra = 2 if (cfg['build'], cfg['schedule']) == ('C1.62', 'simultaneous') else 0
    require(len(nals) == len(report['samples'])+extra, 'unexpected unpublished tail')
    events = [json.loads(s) for s in (folder/'events.jsonl').read_text().splitlines()]
    banks, end = batches(lines, cfg['build'], events, nals, monitored)
    frames = reconstruct(banks, writes, reads, nals)
    lives = lifetime(banks, end, writes, reads)
    for i, frame in enumerate(frames):
        frame['published'] = i < len(report['samples'])
    diagnostic(directory, lines, nals, frames, writes, monitored)
    potential = [f['positions'][i % 6] for i, f in enumerate(frames)]
    stats = dict(samples=len(report['samples']), syncs=len(frames), resident=len(frames)*6, actual=len(reads), skip=len(frames)-len(reads),
                 potential=dict(Counter(p['state'] for p in potential)),
                 scoped=sum(p.get('scoped_fe') is not None for p in potential),
                 receipts=sum(bank[0]['bank_ack_ns'] is not None for bank in banks),
                 diagnostic=dict(Counter(f.get('diagnostic_binding') for f in frames)) if monitored else {})
    if monitored:
        verify_timers(lines)
        stats['target'] = target_rows(lines, frames, writes)
    stats['unread_bound_residences'] = dict(Counter(v['end'] for v in lives
                                                   if v['writer'] is not None and not v['actual_samples']))
    return dict(build=report['build'], schedule=report['schedule'], guest=report['log_sha256'],
                stats=stats, frames=frames, ending_ns=end, last_programs=banks[-2:], residences=lives)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('capture', type=Path)
    for arg in ('baseline', 'master', 'developer'):
        cli.add_argument('--'+arg, type=Path, required=True)
    args = cli.parse_args()
    arm = late.capture(args.capture, args.master, args.baseline, args.developer)
    print(json.dumps(analyze(args.capture, lineage.join(args.capture, arm)), indent=2))
