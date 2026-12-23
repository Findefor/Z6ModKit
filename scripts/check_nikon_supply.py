"""Audit the four native W8 +90 enrollments behind each archived #102 take."""

import argparse
from bisect import bisect_left
from dataclasses import dataclass, field
import json
from pathlib import Path

import check_nikon_active as active
import check_nikon_ledger as ledger
from check_nikon_live import digest, host_status, require

LOAD = 0x10020000
# Runtime builder entry, zeroing call, count compare, W8 pool literal, release child return.
SITES = {
    'C1.70': (0x10264cfc, 0x10264d30, 0x10264d22, 0x10265104, 0x102ce6c5),
    'C1.62': (0x10264bc0, 0x10264bf4, 0x10264be6, 0x10264fc8, 0x102ce311),
}
MASTER = {
    'C1.70': 'bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4',
    'C1.62': 'cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b',
}
# Exact archived log and report pairs, not regenerated JSON or another cold boot.
ARCHIVE = {
    'ledger170': ('2b299b4bd91eecd331e1aee31441e7fe0b993654da4fe0c8f2b9a9ecd4f2c8f0',
                  '51426f20037ae8f142aa8a43536768755d267dc39e26465350c59ec2b253a8b8'),
    'long170': ('5fd3e7893155c9343943a5103cf69ca8fff721589f8a4a681030491ee53ff215',
                'e8a95d69e7dfc373f3a87ad384a24a367ad567b0af7db418830a88a31520d052'),
    'boot170': ('d1e3d1eb3e58a74acdc534a1a81446aad9111a33877a01fd1e51ec591558689c',
                '4edbb9cffd9eea6e336baaece6013186f6575ea392787b530cc5e3bd4f8e36bc'),
    'group170': ('5aa7fe053017ba846ae341a7dcf82baf0ceb1479b22b98558311923869b8c9bc',
                 '51672b14ee8f084134ac816c505afa331cb50c95d224132cd20b827fda631f61'),
    'ledger162': ('1eeb9894ee2dcb1db26317367d723a765228a5631dd9df23a7dbc2f3ed673abb',
                  '7b05fd214bd2c6c4c78d25158af0de98040b2451036f761b2bc860c2b90581fa'),
    'long162': ('75b7605a2ca55e76774eb64c31dd459a053f63f1dda962562a9fd72a67d840f0',
                '5795a638a743d06b9ba270d3179262472f9f8d9fa4b02294866333516065d767'),
    'boot162': ('b96d0751292d098982fe2ec957bf0ba9b24e5c794fe9cfec56565926c76dbfd6',
                '11785729fe2ea5a46fc936e293f5f90e15c2c70cf2afc02f76f2d748055445d4'),
    'group162': ('6f12925d89b6aa59d59d8994b440e35a3fb43da16af308b188c1eb08e97d826f',
                 '50f6d7d6402eccee216403951bcd98a82a7f068fc3db1363b0696893722dfc63'),
}
LATCH = {'ledger': False, 'long': False, 'boot': 'prepare', 'group': 'group'}
EXPLAIN = ('before_quartet', 'ready_but_late', 'intact')


def verify_master(data, build):
    require(digest(data) == MASTER[build], 'unexpected master SHA-256')
    entry, gate, cmp, literal, _ = SITES[build]
    base, *_ = ledger.PARAM[build]

    def at(pc, size):
        return data[pc-LOAD:pc-LOAD+size]

    # mov r4,r1; W8 pool literal; cmp r0,r4 / bge; prepare observed job.
    # The pinned master also resolves this call to load [pool+90h+8].
    require(at(entry+8, 2) == bytes.fromhex('0c46') and
            at(literal, 4) == base.to_bytes(4, 'little') and
            at(cmp, 6) == bytes.fromhex('a04201da0020') and
            at(gate-6, 6) == bytes.fromhex('40f284712846'), 'unexpected count gate')


def archive_inputs(root, arm, build):
    name = arm+build.replace('C1.', '1')
    label = ('report-' if not LATCH[arm] else '')+name
    raw = (root/'data'/f'{name}.log').read_bytes()
    document = (root/'notes'/f'{label}.json').read_bytes()
    log_hash, report_hash = map(digest, (raw, document))
    require((log_hash, report_hash) == ARCHIVE[name], 'unexpected log or report SHA-256')
    report = json.loads(document)
    logs = raw.decode().splitlines()
    cases = [f'Case: {build} {case}' for case in ('defaults', 'record')]
    require([line for line in logs if line.startswith('Case: ')] == cases and
            report['build'] == build and report['log'] == log_hash, 'mixed trace/report')
    lines = logs[logs.index(cases[1]):]
    cfg = json.loads(lines[-1])
    require(cfg['build'] == build and cfg['case'] == 'record' and cfg['master'] == MASTER[build] and
            cfg['binary'] == ledger.LAUNCHER and cfg['schedule'] == ('live300' if arm == 'long' else 'preroll_early') and
            lines.count('  VTIME-END') == 1 and not any('VTIME-ERROR' in s for s in lines) and
            report['host'] == host_status(cfg) == 'PASS', 'wrong historical recorder')
    raw_events = (root/'data'/name/'replay'/'record'/'events.jsonl').read_bytes()
    event_hash = digest(raw_events)
    require(event_hash == cfg['final']['events.jsonl'], 'queue events do not belong to this log')
    events = [json.loads(row) for row in raw_events.splitlines()]
    return lines, events, report, dict(log=log_hash, report=report_hash, queue_events=event_hash)


@dataclass
class Member:
    begin: ledger.Event
    install: ledger.Event
    pop: ledger.Event
    copy: ledger.Event
    assigned: ledger.Event
    release: ledger.Event
    free: ledger.Event
    clear: ledger.Event


def member(copy, history, by_pos, base, child_lr):
    pop = by_pos.get(copy.pos-3)
    obj = copy.r[0]
    cycle = history.get(pop.pos) if pop else None
    require(cycle and pop.kind == 3 and pop.r[5:7] == [obj, base+0x90] and
            pop.cpu == copy.cpu and pop.r[9]+16 == copy.r[9] and pop.r[10] == copy.r[10],
            'copy did not follow its own W8 pool pop')
    install = cycle['popped'][0x90][0]
    require({'assigned', 'release', 'free', 'clear'} <= cycle.keys(), 'incomplete W8 lifetime')
    ledger.acquisition(cycle, obj)
    assigned, release, free, clear = [cycle[k] for k in ('assigned', 'release', 'free', 'clear')]
    require(cycle['begin'].pos < install.pos < assigned.pos < release.pos < free.pos < clear.pos and
            assigned.kind == 7 and assigned.r[0] == release.r[0] == free.r[0] == obj and
            assigned.r[4] == release.r[4] == free.r[4] == clear.r[4] and clear.r[5] == 0 and
            release.cpu == free.cpu == clear.cpu and release.r[4:10] == free.r[4:10] == clear.r[4:10] and
            free.r[10] == clear.r[10] == clear.pc|1, 'release return did not clear the same W8 frame')
    children = [e for pos in range(release.pos+1, free.pos)
                if (e := by_pos.get(pos)) and e.kind == 4 and e.r[4] == obj]
    require(len(children) == 1, 'ambiguous nested W8 free')
    child = children[0]
    require(child.cpu == release.cpu and child.r[0] != obj and child.r[5:9] == release.r[5:9] and
            child.r[9]+8 == release.r[9] and child.r[10] == child_lr, 'wrong nested W8 free')
    return Member(cycle['begin'], install, pop, copy, assigned, release, free, clear)


@dataclass
class Builder:
    entry: int
    args: list
    zero: int = -1
    regs: list = None
    copies: list = field(default_factory=list)


def builders(lines, events, build):
    """Split reuse of the same job buffer at each observed builder entry."""
    entry, zero, _, _, _ = SITES[build]
    base = ledger.PARAM[build][0]
    callback = ledger.SITES[build][3]
    at_copy = {e.pos: e for e in events if e.kind == 12 and e.r[2] == callback and e.r[4] == base}
    by_copy = {}
    entries = []
    current = None
    for pos, line in enumerate(lines):
        if line.startswith(f'RU {entry:x} '):
            current = Builder(pos, ledger.packet(lines, pos, entry))
            entries.append(pos)
        elif line.startswith(f'RU {zero:x} '):
            require(current is not None and current.zero == -1, 'unpaired builder zeroing')
            current.zero = pos
            current.regs = ledger.packet(lines, pos, zero)
        elif pos in at_copy:
            require(current is not None and current.zero >= 0, 'copy without builder zeroing')
            current.copies.append(at_copy[pos])
            by_copy[pos] = current
    return by_copy, entries


def queue_prefixes(events, base, pops):
    """Record the first four FIFO enrollment episodes, not just live count."""
    queue = []
    prefix = ()
    first_seen = -1
    windows, dropped = {}, {}
    positions, depths = [], []
    for event in events:
        r = event.r
        if event.kind in (0, 1) and r[5] == base+0x90:
            require(r[1] == len(queue)+1 and not any(e.r[4] == r[4] for e in queue),
                    'incorrect W8 insertion count or already-live node')
            index = len(queue) if event.kind == 0 else 0
            queue.insert(index, event)
        elif event.kind == 2 and r[4] == base+0x90:
            require(queue and r[0] == len(queue)-1 and r[5] == queue[0].r[4], 'not the W8 FIFO head')
            windows[event.pos] = (prefix, first_seen)
            dropped[event.pos] = queue.pop(0)
        else:
            continue
        positions.append(event.pos)
        depths.append(len(queue))
        next_prefix = tuple(e.pos for e in queue[:4])
        if next_prefix != prefix:
            prefix, first_seen = next_prefix, event.pos
    for event in events:
        if event.kind == 3 and event.r[6] == base+0x90:
            require(dropped.get(event.pos-1) is pops[event.pos], 'W8 return not tied to FIFO unlink')
    return windows, positions, depths


def quartet(builder, history, by_pos, windows, build):
    base, _, _, _, _ = ledger.PARAM[build]
    _, _, cmp, _, child_lr = SITES[build]
    args, gate = builder.args, builder.regs
    stage = args[2]
    require(args[1] == gate[4] == 4 and gate[:2] == [stage, 0x784] and gate[5] == stage and
            gate[6] == args[0] and gate[13]+24 == args[13] and gate[14] == cmp|1 and
            len(builder.copies) == 4, 'not a successful four-copy count-gated builder')
    members = [member(copy, history, by_pos, base, child_lr) for copy in builder.copies]
    for row, item in enumerate(members):
        copy, pop = item.copy, item.pop
        require(builder.entry < builder.zero < pop.pos < copy.pos and copy.r[1] == stage+0x14+0x68*row and
                copy.r[7] == row and copy.r[8] == members[0].copy.r[8] and
                copy.r[9] == members[0].copy.r[9] and copy.cpu == members[0].copy.cpu and
                (not row or members[row-1].copy.pos < pop.pos), 'wrong W8 copy position, stage or builder context')
    require(len({m.begin.pos for m in members}) == len({m.pop.r[4] for m in members}) == 4,
            'reused W8 membership inside quartet')
    enrollments = tuple(m.install.pos for m in members)
    supplied = max(enrollments)
    prefix, ready = windows[members[0].pop.pos-1]
    require(prefix == enrollments and supplied <= ready < builder.zero, 'quartet not ready at its count gate')
    return members, supplied, ready


def position_class(item, supplied, copied):
    """CLR94 is the first caller instruction after return; FREE is only entry."""
    if item.clear.pos < supplied:
        require(supplied < item.pop.pos, 'W8 consumed before full quartet')
        return 'before_quartet'
    if item.clear.pos < item.pop.pos:
        return 'ready_but_late'
    require(item.copy.pos < item.release.pos and copied['seq'] <= item.release.seq,
            'W8 copy overlaps frame release')
    return 'intact'


def compare_report(row, expected):
    for name, value in expected.items():
        require(row.get(name) == value, 'different archived '+name)


def inspect_take(lines, build, row, take, time, w8, builder, quartet, clocks):
    require(w8 and w8['rel'] == take['row'] % 4 and w8['value'] == take['W8']['value'],
            'selected W8 is not a recorded publication')
    source = w8['src']
    members, supplied, ready = quartet
    item = members[w8['rel']]
    require(item.copy is source and w8['job'] == builder.args[2]-4, 'selected copy not in this job row')
    copy_store = ledger.stamp(lines, w8['pack'], w8['stage'], expected=ledger.COPY_STORE[build])
    result = position_class(item, supplied, copy_store)
    compare_report(row, dict(turn=take['turn'], row=take['row'], take_ns=time,
                             w8_ns=take['W8']['ns'], w8=w8['value'], source_copy=source.pos,
                             source_pop=item.pop.pos, source_clear=item.clear.pos, source_free=item.free.pos,
                             source_release=item.release.pos, source_node=item.pop.r[4],
                             source_descriptor=source.r[0], source_frame=item.assigned.r[4],
                             source_stamp=w8['stamp'], shadow_w8=w8['shadow'], stage_w8=w8['stage'],
                             source_freed=result != 'intact'))
    events_in_window = {k: bisect_left(positions, item.clear.pos)-bisect_left(positions, ready)
                        for k, positions in clocks.items()} if ready < item.clear.pos else None
    return dict(sample=row['sample'], turn=take['turn'], row=w8['rel'], result=result,
                take_ns=time, batch=builder.entry, gate=builder.zero, supplied=supplied, ready=ready,
                ready_to_clear=events_in_window,
                episode=item.begin.pos, install=item.install.pos, clear=item.clear.pos,
                pop=item.pop.pos, copy=source.pos)


def selected_takes(lines, queue_events, report, arm, build):
    """Recompute both selections; the report supplies neither a clock nor an ordinal."""
    active.transfer_order(lines)
    takes = active.programmed_rows(lines, latch=LATCH[arm])
    nals = [(int(r[1]), r[6]) for line in lines if line.startswith('VF ') and
            (r := line.split())[2] == 'nal']
    banks, _ = active.avc.inputs.batches(lines, build, queue_events, nals, True)
    ticks = sorted(takes)
    count = 300 if arm == 'long' else 60
    views = ('owners', 'ordered') if LATCH[arm] else ('rows',)
    require(len(nals) == len(report['frames']) == count and
            all(len(report[view]) == count for view in views), 'wrong archived sample coverage')
    first = bisect_left(ticks, nals[0][0])-3
    require(first >= 0, 'missing initial pair of chronological takes')
    observed = {}
    for line in lines:
        if line.startswith('AC row '):
            stamp, gen, turn, w8, original, w1 = line.split()[2:]
            time = int(stamp)
            require(time not in observed, 'duplicate scheduled row')
            observed[time] = (int(gen), int(turn), int(w8, 16), int(original, 16), int(w1, 16))
    result = {view: [] for view in views}
    for index, (sync, h) in enumerate(nals):
        bank = banks[index//3][index%3]
        current = bisect_left(ticks, sync)-1
        compare_report(report['frames'][index], dict(sample=index+1, sync_ns=sync, vcl_sha256=h,
                                                      programmed=list(bank['pair'])))
        for view in views:
            src = first+bank['enqueue']-1 if view == 'ordered' else current
            require(first <= src <= current, 'selected take is not available before sync')
            time = ticks[src]
            take = takes[time]
            require(take['turn'] == takes[ticks[first]]['turn']+src-first,
                    'selected chronological turn is not contiguous')
            require(take['W8'] and take['W1'] and time in observed, 'missing effective W8/W1 take')
            gen, turn, w8, original, w1 = observed[time]
            require((turn, w8, original, w1) == (take['turn'], take['W8']['value'], take['W8']['value'],
                                                 take['W1']['value']), 'substituted address or unrelated take')
            row = report[view][index]
            compare_report(row, dict(sample=index+1, sync=sync, target=bank['enqueue'],
                                     ack=bank['bank_ack_ns'], program=bank['program_ns'], slot=bank['slot'],
                                     original_ns=take['W1']['ns'], gen=gen))
            result[view].append((row, time, take))
    return result


def summarize(rows):
    counts = [dict.fromkeys(EXPLAIN, 0) for _ in range(4)]
    for row in rows:
        counts[row['row']][row['result']] += 1
    return counts


def audit(lines, queue_events, report, arm, build):
    require(not any(line.startswith(('AC bind ', 'WB ')) for line in lines), 'substituted address or word arm')
    selected = selected_takes(lines, queue_events, report, arm, build)
    events = ledger.observations(lines, build)
    base = ledger.PARAM[build][0]
    pops = ledger.lists(events, base)
    cycles = ledger.histories(events, pops, base)
    history = {c['popped'][0x90][1].pos: c for cs in cycles.values() for c in cs
               if c['pool'] == base and 0x90 in c['popped']}
    by_pos = {e.pos: e for e in events}
    publications = ledger.publications(lines, events, build)
    batch_by_copy, entries = builders(lines, events, build)
    windows, queue_pos, depths = queue_prefixes(events, base, pops)
    clocks = {k: [i for i, line in enumerate(lines) if line.startswith('TP ') and line.split()[2] == k]
              for k in ('iip', 'raw')}
    clocks['builder'] = entries
    by_copy = {p['src'].pos: p for p in publications.values() if p['mmio'].r[0] == 8}
    quartets, details = {}, {}
    views = {}
    for view, sources in selected.items():
        rows = []
        for row, time, take in sources:
            w8 = publications.get(take['W8']['ns'])
            require(w8 and w8['src'].pos in batch_by_copy, 'missing selected W8 builder')
            batch = batch_by_copy[w8['src'].pos]
            if batch.entry not in quartets:
                group = quartet(batch, history, by_pos, windows, build)
                quartets[batch.entry] = group
                items = []
                for relative, item in enumerate(group[0]):
                    path = by_copy.get(item.copy.pos)
                    require(path and path['job'] == batch.args[2]-4 and path['rel'] == relative,
                            'quartet copy not bound through W8 pack and MMIO')
                    copy_word = ledger.stamp(lines, path['pack'], path['stage'], expected=ledger.COPY_STORE[build])
                    items.append(dict(episode=item.begin.pos, install=item.install.pos, pop=item.pop.pos,
                                      copy=item.copy.pos, copy_seq=copy_word['seq'], clear=item.clear.pos,
                                      word=path['value'], w8_ns=int(lines[path['mmio'].pos+1].split()[1])))
                details[batch.entry] = dict(gate=batch.zero, supplied=group[1], ready=group[2], members=items)
            result = inspect_take(lines, build, row, take, time, w8, batch, quartets[batch.entry], clocks)
            result['queue_depth_at_clear'] = depths[bisect_left(queue_pos, result['clear'])-1]
            rows.append(result)
        unique = {r['pop']: r for r in rows}
        views[view] = dict(takes=summarize(rows), distinct=summarize(unique.values()), rows=rows)
    unique = {r['pop']: r for view in views.values() for r in view['rows']}
    return dict(views=views, union_distinct=summarize(unique.values()), quartets=details)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path, help='local #102 directory containing data/ and notes/')
    parser.add_argument('--build', choices=SITES, required=True)
    parser.add_argument('--master', type=Path, required=True, help='stock module at runtime base 0x10020000')
    args = parser.parse_args()
    verify_master(args.master.read_bytes(), args.build)
    result = {}
    for arm in LATCH:
        lines, events, report, hashes = archive_inputs(args.archive, arm, args.build)
        result[arm] = dict(hashes=hashes, **audit(lines, events, report, arm, args.build))
    print(json.dumps(dict(build=args.build, status='PASS', runs=result), indent=2))


if __name__ == '__main__':
    main()
