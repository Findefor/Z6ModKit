"""Join the two native descriptor branches to an unredirected active MOV."""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass
import json
from pathlib import Path

import check_nikon_active as active
from check_nikon_live import avc, digest, host_status, require
from check_nikon_owner import queues
from check_nikon_w8_lifetime import SITES as POOL_PC
from check_nikon_w8_source import ALLOCATOR_STORE, SITES
from check_nikon_w8_shadow import COPY_STORE
from run_w8_full_movie import PC

LAUNCHER = '588df1d7c5e459359c3c0e6f0160308417ae293158a41d3abb86adef0729a7f4'
BOOT_PLUGIN = 'e3ac9fb1999cc9c1517cb802f518a38f1fa13d9de15059f10dd17c7d3c683538'
PLUGIN = 'aea346490892cfa92fcd267cc78305707ffe3e561809577fcbe2df277498f724'
# pool base, release, initial pool fetch, pointer table store, Y/C constructor
PARAM = {'C1.70': (0xc235ea40, 0x10266edc, 0x102ce3f2, 0x10264e98, 0x103098b6),
         'C1.62': (0xc235be00, 0x10266da0, 0x102ce03e, 0x10264d5c, 0x1030907e)}


@dataclass
class Event:
    pos: int
    seq: int
    cpu: int
    kind: int
    pc: int
    r: list


def sites(build):
    _, release, fetch, _, planes = PARAM[build]
    _, pack, copy, _, _, mmio = SITES[build]
    return (*POOL_PC[build][2:], release, release+4, release+0x62, copy, pack+0x28,
            pack, mmio, fetch, fetch+0x18, ALLOCATOR_STORE[build], planes)


def observations(lines, build):
    points = sites(build)
    previous = 0
    events = []
    for pos, s in enumerate(lines):
        require(not s.startswith(('LS error', 'RU error')), 'unavailable registers')
        if not s.startswith('LE '):
            continue
        row = s.split()
        seq, cpu, kind = map(int, row[1:4])
        pc, *r = [int(x, 16) for x in row[4:]]
        require(len(r) == 11 and 0 <= kind < len(points) and points[kind] == pc and
                cpu in (0, 1) and seq >= previous, 'ledger site or order')
        previous = seq
        events.append(Event(pos, seq, cpu, kind, pc, r))
    require(events, 'missing CPU evidence')
    return events


def stamp(lines, e, address, back=1, expected=None):
    s = lines[e.pos-back].split()
    require(len(s) == 8 and s[0] == 'LS', 'missing CPU stamp')
    _, seq, field, write, cpu, pc, start, size = s
    word, first, width, writer = int(field, 16), int(start, 16), int(size), int(pc, 16)
    require(int(seq) == e.seq and word == address and 0 < int(write) <= e.seq and
            int(cpu) in (0, 1) and first < word+4 and word < first+width, 'wrong CPU stamp')
    if expected is not None:
        require((first, width, writer, int(cpu)) == (word, 4, expected, e.cpu), 'wrong CPU writer')
    return dict(seq=int(write), cpu=int(cpu), pc=writer, address=first, width=width)


def packet(lines, pos, pc):
    row = lines[pos].split()
    require(len(row) == 17 and row[0] == 'RU' and int(row[1], 16) == pc, 'missing pack registers')
    return [int(x, 16) for x in row[2:]]


def lists(events, base):
    """Match nodes, not just pointer values. A pool cycle can create multiple list memberships."""
    inserted, dropped, pops = {}, {}, {}
    pool = (base, base+0x1d0)
    for e in events:
        r = e.r
        if e.kind in (0, 1):
            inserted[r[4]] = (r[5], r[6], e)
            dropped.pop(r[4], None)
        elif e.kind == 2:
            dropped[r[5]] = e
        elif e.kind == 3:
            node, obj, header = r[4:7]
            prior = inserted.pop(node, None)
            drop = dropped.pop(node, None)
            if header not in {p+k for p in pool for k in (0x10, 0x50, 0x70, 0x90)}:
                continue
            require(prior and prior[:2] == (header, obj) and drop and drop.cpu == e.cpu
                    and drop.r[4] == header and prior[2].pos < drop.pos < e.pos
                    and drop.r[9]+16 == r[9], 'broken pool membership')
            pops[e.pos] = prior[2]
    return pops


def acquisition(c, obj):
    begin = c['begin']
    fetch = c.get('fetch')
    rotate = c.get('rotate')
    require(fetch and rotate and begin.pos < fetch.pos < rotate.pos < c['popped'][0x50][0].pos and
            begin.cpu == fetch.cpu == rotate.cpu and begin.r[5] == fetch.r[0] == rotate.r[4] == obj and
            fetch.r[5] == rotate.r[5] == c['pool'] and begin.r[9]+16 == fetch.r[9] == rotate.r[9],
            'missing acquisition or wrong pool episode')


def release_context(c, build):
    """Prove the two calls and return within this observed +94 activation.

    There is no migration token in the historical grammar. A CPU change
    inside this span needs more evidence; different tasks before or after
    the call do not have to run on the releasing CPU.
    """
    rel, entry, clear = (c[key] for key in ('release', 'free', 'clear'))
    child = c.get('child')
    inner_lr = {'C1.70': 0x102ce6c5, 'C1.62': 0x102ce311}[build]
    require(child and rel.pos < child.pos < entry.pos < clear.pos and
            rel.cpu == child.cpu == entry.cpu == clear.cpu and
            rel.r[4:10] == entry.r[4:10] == clear.r[4:10] and
            child.r[5:9] == rel.r[5:9] and child.r[9]+8 == rel.r[9] and
            child.r[10] == inner_lr and entry.r[10] == clear.r[10] == (clear.pc | 1) and
            child.r[0] != rel.r[0] == child.r[4] == entry.r[0] and
            clear.r[4] == c['frame'] and clear.r[5] == 0,
            'unproven W8 release context')


def histories(events, pops, base):
    """A rotation starts at pool+10 pop; +50 and +70/+90 can drain in either order."""
    cycles = defaultdict(list)
    by_frame = {}
    pending = {}
    releases = {}
    clearing = {}
    for e in events:
        r = e.r
        if e.kind == 3 and e.pos in pops:
            obj, h = r[5:7]
            ins = pops[e.pos]
            if h in (base+0x10, base+0x1e0):
                cycles[obj].append(dict(pool=h-16, ordinal=len(cycles[obj])+1,
                                        begin=e, prior=ins, popped={}))
            elif cycles[obj]:
                start = next((c for c in reversed(cycles[obj]) if c['begin'].pos < ins.pos), None)
                if start and h-start['pool'] in (0x50, 0x70, 0x90):
                    start['popped'][h-start['pool']] = (ins, e)
                    if h-start['pool'] == 0x50:
                        pending[obj] = start
        if e.kind in (16, 17):
            obj = r[0] if e.kind == 16 else r[4]
            if cycles.get(obj):
                cycles[obj][-1]['fetch' if e.kind == 16 else 'rotate'] = e
        if e.kind in (7, 8) and r[0] in pending:
            c = pending.pop(r[0])
            c.update(assigned=e, frame=r[4])
            by_frame[e.kind, r[4], r[0]] = c
        if e.kind in (9, 11):
            c = by_frame.pop((7 if e.kind == 9 else 8, r[4], r[0]), None)
            if c:
                c['release'] = e
                if e.kind == 9:
                    releases[r[0]] = c
        if e.kind == 4 and r[4] in releases:
            c = releases[r[4]]
            require('child' not in c, 'ambiguous nested free')
            c['child'] = e
        if e.kind == 4 and r[0] in releases:
            c = releases.pop(r[0])
            c['free'] = e
            clearing[c['frame']] = c
        if e.kind == 10 and r[4] in clearing:
            clearing.pop(r[4])['clear'] = e
    return cycles


def publications(lines, events, build):
    base, _, _, ptr_pc, planes_pc = PARAM[build]
    _, pack, _, callback, _, mmio = SITES[build]
    staged, mirror, programmed, constructors = {}, {}, {}, {}
    tables = {}
    cursor = 0
    for e in events:
        for index in range(cursor, e.pos):
            if lines[index].startswith(f'RU {ptr_pc:x} '):
                store = packet(lines, index, ptr_pc)
                tables[store[1]+0x734] = (index, store[0])
        cursor = e.pos+1
        r = e.r
        if e.kind == 19:
            constructors[r[4]] = e
        if e.kind == 12 and r[2] == callback and r[4] == base:
            staged[r[1]+0x2c] = (e, stamp(lines, e, r[0]+0x2c))
        if e.kind == 14 and r[0] == 8:
            field = r[1]+(r[4]-1)*0x68+0x2c
            copy = staged.pop(field, None)
            if not copy:
                continue
            src, origin = copy
            written = stamp(lines, e, field, expected=COPY_STORE[build])
            require(src.seq < written['seq'] <= e.seq and r[5] == r[3]+(r[4]-1)*64 and
                    1 <= r[4] <= 4, 'stage not written after dispatch')
            mirror[r[5]+32] = dict(src=src, stamp=origin, stage=field, copied=written, pack=e, value=r[6],
                                   obj=src.r[0], job=r[1]-24, rel=r[4]-1)
        if e.kind == 13:
            table = r[1]+r[4]*4
            load = stamp(lines, e, table, 2, ptr_pc)
            src = stamp(lines, e, r[5]+0x2c)
            op = tables.get(table)
            require(op and op[1] == r[5], 'pointer not loaded from this table')
            before = packet(lines, e.pos-3, e.pc)
            after = packet(lines, e.pos+1, e.pc+2)
            constructor = constructors.get(r[5])
            require(before[:9] == r[:9] and before[:5]+before[6:] == after[:5]+after[6:] and
                    r[0] == 1 and r[4] < 4 and r[3]+r[4]*64 == r[6] and constructor and
                    (src['seq'], src['pc'], src['cpu'], src['address'], src['width']) ==
                    (constructor.seq+1, planes_pc, constructor.cpu, r[5]+44, 4) and
                    constructor.r[2] == after[5] == constructor.r[0]-0x1ffe00, 'W1 constructor or pack')
            mirror[r[6]+4] = dict(src=constructor, stamp=src, stage=table, pack=e, value=after[5],
                                 obj=r[5], job=r[1]-0x738, rel=r[4], table=load, table_pos=op[0])
        if e.kind == 15:
            word = r[4]+4*r[0]
            m = mirror.pop(word, None)
            if not m:
                continue
            tag = stamp(lines, e, word, expected=pack if r[0] == 8 else pack+0x2a)
            row = lines[e.pos+1].split()
            initial = r[6:9] == [1000, 1, 9]
            require(row[0] == 'RP' and [int(x, 16) for x in row[2:14]] ==
                    [r[3]-0x20100000, r[5], mmio, *r[:9]] and
                    m['pack'].seq+1 == tag['seq'] and m['value'] == r[5] and
                    (initial or (r[6] == 9 and m['job'] == r[7]))
                    and r[1] == m['rel'] and r[4] == r[2]+64*r[1], 'shadow or MMIO mismatch')
            m.update(mmio=e, shadow=word, initial=initial)
            key = int(row[1])
            require(key not in programmed, 'duplicate publication')
            programmed[key] = m
    return programmed


def source_writer(index, src, tag, obj, value, build, *, original=None):
    """Match the exact final overlapping store, including the live register operand."""
    if original is not None and tag['seq'] == original.seq+1:
        require((tag['pc'], tag['cpu']) == (original.pc, original.cpu),
                'original W8 writer differs from shape event')
    # ARM str r1,[r0,#4] inside list unlink. The TCG stamp observes
    # address/width, NOT this site's register data. Value comes from the pack.
    if tag['pc'] == {'C1.70': 0x101170c4, 'C1.62': 0x10117090}[build]:
        require((tag['address'], tag['width']) == (obj+44, 4), 'partial list word')
        return 'unlink_pc_only'
    if tag['pc'] == {'C1.70': 0x103086a2, 'C1.62': 0x10307e6a}[build]:
        require((tag['address'], tag['width']) == (obj+44, 4), 'partial structure word')
        return 'structure_pc_only'
    # Thumb str r2,[r1,#4] and one observed word of strd r0,r1,[r6].
    if tag['pc'] in {'C1.70': (0x10308bb4,), 'C1.62': (0x10370446, 0x10308ac2)}[build]:
        require((tag['address'], tag['width']) == (obj+44, 4), 'partial overlap word')
        return 'overlap_pc_only'
    # Structure initialization: str r4,[r0,#20].
    if build == 'C1.70' and tag['pc'] == 0x10309136:
        require((tag['address'], tag['width']) == (obj+44, 4), 'partial structure initializer')
        return 'init_pc_only'
    e = index.get(tag['seq']-1)
    require(e and e.pos < src.pos and (e.pc, e.cpu) == (tag['pc'], tag['cpu']) and
            (tag['address'], tag['width']) == (obj+44, 4), 'no exact descriptor writer')
    if e.kind == 5:
        dest, data, name = e.r[4]+44, e.r[0], 'stream'
    elif e.kind == 6:
        dest, data, name = e.r[0]+44, e.r[1], 'alternate'
    else:
        require(e.kind == 18, 'unclassified descriptor store')
        dest, data, name = e.r[4]+4, e.r[0], 'allocator'
    require(dest == obj+44 and data == value, 'different last CPU operand')
    return name


def join(lines, build, events, jobs, frames, banks, takes, *, submission_order=False):
    """Default: the last scheduled take. Optional: test a chronological submission prediction."""
    observed = observations(lines, build)
    base = PARAM[build][0]
    pops = lists(observed, base)
    history = histories(observed, pops, base)
    published = publications(lines, observed, build)
    index = {e.seq: e for e in observed if e.kind in (5, 6, 18)}
    shapes = defaultdict(list)
    for e in observed:
        if e.kind == 5:
            shapes[e.r[4]].append(e)
    by_time = {int(r[2]): r for s in lines if s.startswith('AC row ') and (r := s.split())}
    dma = {int(r[2]): r for s in lines if s.startswith('AC written ') and (r := s.split())}
    marks = {int(r[1]): i for i, line in enumerate(lines) if line.startswith(('TP ', 'OW '))
             and (r := line.split())[2] in ('stop', 'sync', 'ack')}
    pc = PC['enqueue'][int(build == 'C1.62')]
    stamps = [int(r[1]) for line in lines if line.startswith('TP ') and
              (r := line.split())[2:6] == ['stop', '1', str(pc), '0']]
    entries = queues(events, stamps)
    assignments = {}
    for entry in entries:
        obj = entry['descriptor']-24
        pos = marks[entry['ns']]
        cycle = [c for c in history[obj] if 'assigned' in c and 'release' in c and
                 c['assigned'].pos < pos < c['release'].pos and c['pool'] == base+0x1d0]
        require(len(cycle) == 1, 'no unique W1 frame at enqueue')
        c = cycle[0]
        require('enqueue' not in c and c['assigned'].kind == 8 and
                c['popped'][0x50][1].r[5] == c['release'].r[0] == obj and
                c['assigned'].r[4] == c['release'].r[4], 'W1 release or repeated assignment')
        acquisition(c, obj)
        c['enqueue'] = entry
        assignments[entry['ordinal']] = c
    boundaries = {k: [i for i, s in enumerate(lines) if s.startswith('TP ') and s.split()[2] == k]
                  for k in ('iip', 'raw')}
    ticks = sorted(takes)
    if submission_order:
        # The first programmed triple is 3,1,2. Look backward only,
        # including the first two turns before the first sync.
        first = ticks.index(max(t for t in ticks if t < frames[0]['sync_ns']))-2
        require(first >= 0, 'missing initial pair of queue turns')
    rows = []
    for i, f in enumerate(frames):
        bank = banks[i//3][i%3]
        entry = entries[bank['enqueue']-1]
        target = assignments[bank['enqueue']]
        time = max(t for t in ticks if t < f['sync_ns'])
        if submission_order:
            prior = ticks[first+bank['enqueue']-1]
            require(prior <= time and takes[prior]['turn'] == takes[ticks[first]]['turn']+bank['enqueue']-1,
                    'not a preceding linear submission')
            time = prior
        take = takes[time]
        require(all(take[k] and take[k]['ns'] in published for k in ('W1', 'W8')),
                'missing selected shadow chain')
        y, w8 = [published[take[k]['ns']] for k in ('W1', 'W8')]
        require(y['job'] == w8['job'] and y['rel'] == w8['rel'] == take['row'] % 4 and
                y['value'] == take['W1']['value'] and w8['value'] == take['W8']['value'],
                'not the selected publication')
        candidates = [c for c in history[y['obj']] if 0x70 in c['popped'] and
                      c['popped'][0x70][1].seq < y['table']['seq'] and c['pool'] == base+0x1d0]
        initial = y['initial']
        require(initial == w8['initial'], 'mixed initial and normal publication')
        if initial:
            # Initial command setup goes directly from acquisition to
            # table, before +50 is consumed. Never guess from pair values.
            candidates = [c for c in history[y['obj']] if 0x50 in c['popped'] and
                          c['popped'][0x50][0].pos < y['table_pos'] < y['mmio'].pos <
                          c['popped'][0x50][1].pos and c['pool'] == base+0x1d0]
            require(len(candidates) == 1, 'ambiguous initial acquisition')
        require(candidates, 'no W1 pointer cycle')
        yc = candidates[-1]
        queue = yc.get('enqueue')
        require(queue and queue['pair'][0] == y['value'] and yc['assigned'].r[0] == y['obj'],
                'Y is not this submitted frame')
        source = w8['src']
        matching = [c for c in history[w8['obj']] if 0x90 in c['popped'] and
                    c['popped'][0x90][1].pos == source.pos-3 and c['pool'] == base]
        require(len(matching) == 1 and {'assigned', 'release', 'free', 'clear'} <= matching[0].keys(),
                'incomplete W8 pool or frame lifetime')
        wc = matching[0]
        release_context(wc, build)
        acquisition(wc, w8['obj'])
        installed, popped = wc['popped'][0x90]
        require(popped.cpu == source.cpu and popped.r[9]+16 == source.r[9] and
                popped.r[10] == source.r[10] and
                source.r[8] == (0 if initial else w8['job']), 'W8 dispatch detached from pool')
        if initial:
            require(source.pos < w8['pack'].pos < w8['mmio'].pos < wc['popped'][0x50][1].pos and
                    source.r[7] == w8['rel'] and wc['popped'][0x50][1].pos < wc['assigned'].pos,
                    'unbound initial W8 publication')
        require(wc['assigned'].kind == 7 and wc['assigned'].r[4] == yc['frame'] and
                wc['assigned'].pos < yc['assigned'].pos < wc['release'].pos < yc['release'].pos and
                wc['release'].r[0] == wc['free'].r[0] == w8['obj'] and
                wc['free'].pos < wc['clear'].pos < yc['release'].pos and
                wc['clear'].r[4] == yc['frame'] and wc['clear'].r[5] == 0,
                'different frame lifetime')
        prior = yc['popped'][0x50][0] if initial else yc['popped'][0x70][1]
        require(prior.pos < y['table_pos'] < y['pack'].pos and
                y['src'].pos < yc['begin'].pos and y['table']['seq'] > prior.seq,
                'W1 cycle or publication order')
        row = by_time[time]
        gen = int(row[3])
        stores = [int(s['y'], 16) for s in jobs[gen]['stores']]
        stamp8 = w8['stamp']
        # FREE is an entry. CLR94 is the first instruction back in the
        # caller, not an allocator success code or proof of reallocation.
        early = wc['clear'].pos < popped.pos
        require(early or (source.pos < wc['release'].pos and
                          w8['copied']['seq'] <= wc['release'].seq), 'copy overlaps W8 release')
        init = [e for e in shapes[w8['obj']] if wc['begin'].pos < e.pos < installed.pos]
        require(len(init) == 1 and init[0].r[0] in stores and len(stores) == len(set(stores)) == 2,
                'missing initial W8 shape or stream stores')
        original = init[0].r[0]
        kind = source_writer(index, source, stamp8, w8['obj'], w8['value'], build, original=init[0])
        if not early:
            require(original == w8['value'] and stamp8['seq'] == init[0].seq+1,
                    'unexplained change before frame release')
        if stamp8['seq'] != init[0].seq+1:
            require(early and stamp8['seq'] > wc['clear'].seq, 'overlap before release return')
        if time in dma:
            require(dma[time][3:6] == [str(gen), *(f'{x:x}' for x in queue['pair'])], 'DMA pair')
        if early:
            require(installed.pos < wc['release'].pos, 'release before enrollment')
        used = marks[f['sync_ns']]
        ack = marks[bank['bank_ack_ns']]
        require(used < ack and entry['pair'] == [int(a, 16) for a in f['programmed']],
                'target pair or acknowledgement')
        target_history = history[target['assigned'].r[0]]
        nxt = next((v['begin'].pos for v in target_history if v['begin'].pos > target['begin'].pos), None)
        gaps = {k: [bisect_right(positions, event.pos)-bisect_right(positions, yc['assigned'].pos)
                    for event in (wc['release'], popped)] for k, positions in boundaries.items()}
        rows.append(dict(sample=i+1, turn=take['turn'], row=take['row'], gen=gen, gaps=gaps,
                         initial_command=initial, clear_r0=wc['clear'].r[0],
                         target=bank['enqueue'], selected=queue['ordinal'], slot=bank['slot'],
                         original_y=y['value'], programmed=entry['pair'][0],
                         descriptor=y['obj'], frame=yc['frame'], cycle=yc['ordinal'],
                         source_descriptor=w8['obj'], source_frame=wc.get('frame'),
                         w8=w8['value'], source_stamp=stamp8, source_freed=early,
                         initial_w8=original, initial_index=stores.index(original),
                         same_word=original == w8['value'], original_store=init[0].pos,
                         source_release=wc['release'].pos, source_free=wc['free'].pos,
                         target_return=nxt, target_clear=target['release'].pos, ack_pos=ack, sync_pos=used,
                         selected_assign=yc['assigned'].pos, selected_clear=yc['release'].pos,
                         selected_table=y['table_pos'], target_assign=target['assigned'].pos,
                         target_packet=marks[entry['ns']], target_cycle=target['ordinal'],
                         overwritten_after_free=early and stamp8['seq'] > wc['clear'].seq,
                         both_in_frame=wc.get('frame') == yc['frame'], stored=w8['value'] in stores,
                         w1_written=time in dma, writer=kind, source_node=popped.r[4],
                         source_copy=source.pos, source_clear=wc['clear'].pos, source_pop=popped.pos,
                         original_ns=take['W1']['ns'], w8_ns=take['W8']['ns'], take_ns=time,
                         target_enqueue=entry['ns'], selected_enqueue=queue['ns'], sync=f['sync_ns'],
                         program=bank['program_ns'], target_descriptor=target['assigned'].r[0],
                         target_frame=target['frame'], queue_node=yc['popped'][0x50][1].r[4],
                         stage_y=y['stage'], shadow_y=y['shadow'], stage_w8=w8['stage'], shadow_w8=w8['shadow'],
                         same=yc is target, ack=bank['bank_ack_ns'], target_clear_before_read=target['release'].pos < used,
                         next_rotation='none' if nxt is None else 'before' if nxt < used else
                         'in_group' if nxt < ack else 'after', status=f['status']))
    return rows


def verify(directory, elf, plugin, model, iip, tape, baseline=None):
    require(digest(elf.read_bytes()) == active.EXPECTED and digest(plugin.read_bytes()) == PLUGIN,
            'different observer or emulation binary')
    cfg, lines, jobs, writes, banks, nals, times, epochs, movie = active.evidence(directory, LAUNCHER)
    require(not any(s.startswith(('AC bind ', 'WB ')) for s in lines), 'address or word variant')
    projection = None
    if baseline:
        old, control, *rest = active.evidence(baseline)
        projection = [s for s in lines if s.startswith(('TP ', 'RS ', 'RP ', 'OW ', 'BY ', 'VF ', 'AC ', 'PX '))]
        require(cfg['initial'] == old['initial'] and cfg['build'] == old['build'] and
                movie.read_bytes() == rest[-1].read_bytes() and
                projection == [s for s in control if s.startswith(
                    ('TP ', 'RS ', 'RP ', 'OW ', 'BY ', 'VF ', 'AC ', 'PX '))], 'probe perturbed trajectory')
        projection = len(projection)
    events = [json.loads(s) for s in (movie.parent/'events.jsonl').read_text().splitlines()]
    frames = active.chain(lines, jobs, writes, banks, nals, 'color', times)
    rows = join(lines, cfg['build'], events, jobs, frames, banks, active.programmed_rows(lines))
    return dict(build=cfg['build'], host=host_status(cfg), log=digest(directory.with_suffix('.log').read_bytes()),
                projection=projection, rows=rows, frames=frames, movie=avc.movie(movie, nals, frames),
                counts=Counter(f['status'] for f in frames),
                proof=active.replay(directory, cfg, lines, jobs, writes, frames, 'color', model, iip, tape))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path)
    p.add_argument('--baseline', type=Path)
    for name in ('elf', 'plugin', 'model', 'iip', 'tape'):
        p.add_argument('--'+name, type=Path, required=True)
    report = verify(**vars(p.parse_args()))
    print(json.dumps(report, indent=2, sort_keys=True))
    if report['host'] != 'PASS' or report['movie']['clock'] != 'PASS':
        raise SystemExit(1)
