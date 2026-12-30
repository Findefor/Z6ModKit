"""Join the passive CPU ledger to an observed mode-10 queue, never across boots."""
from bisect import bisect_left, bisect_right
from collections import defaultdict

import check_nikon_fence as fence
import check_nikon_ledger as ledger
import check_nikon_supply as supply
from check_nikon_cold import require


def source_kind(stores, shape, w8, build):
    """The same base can survive a free, including as a different object's store."""
    stamp, copy = w8['stamp'], w8['src']
    value = w8['value']
    # Thumb str r2,[r1,#4], counterpart of the known C1.62 10370446.
    # The observer supplies no register value here. Never award ownership.
    if build == 'C1.70' and stamp['pc'] == 0x10370c42:
        require(stamp['seq'] > shape.seq+1 and
                (stamp['address'], stamp['width']) == (w8['obj']+44, 4), 'partial list store')
        return 'overlap_pc_only', False
    kind = ledger.source_writer(stores, copy, stamp, w8['obj'], value, build, original=shape)
    same = stamp['seq'] == shape.seq+1
    require(not same or (kind == 'stream' and value == shape.r[0]), 'not the original W8 operand')
    return kind, same


def consecutive(events, lines):
    """Quarantine W1 publications whose shadow store isn't the very next stamp.

    LE records the heap counter *before* the load. Another heap store can
    intervene before the shadow write. Don't renumber the stamps or claim
    the missing owner. Still require the exact writer and RP operand.
    """
    pending = {}
    for e in events:
        r = e.r
        if e.kind == 13:
            pending[r[6]+4] = e
        if e.kind == 15 and r[0] == 1:
            address = r[4]+4
            load = pending.pop(address, None)
            if load:
                tag = ledger.stamp(lines, e, address, expected=load.pc+2)
                if tag['seq'] != load.seq+1:
                    after = ledger.packet(lines, load.pos+1, load.pc+2)
                    row = lines[e.pos+1].split()
                    require(load.cpu == e.cpu and load.seq+1 < tag['seq'] <= e.seq and
                            after[5] == r[5] and r[1] == load.r[4] and
                            r[4] == r[2]+64*r[1] and row[0] == 'RP' and
                            [int(x, 16) for x in row[2:14]] ==
                            [r[3]-0x20100000, r[5], e.pc, *r[:9]], 'ambiguous W1 publication')
                    continue
        yield e


def observe(lines, build, image):
    supply.verify_master(image, build)
    # EV37 display callbacks can interleave the load and its RU successor
    # on the other CPU. Keep every LE/LS store stamp, RP and clock event.
    lines, hits = fence.project(s for s in lines if not s.startswith('EV37 '))
    require(hits, 'absent completion probe')
    events = ledger.observations(lines, build)
    base = ledger.PARAM[build][0]
    pops = ledger.lists(events, base)
    cycles = ledger.histories(events, pops, base)
    history = {c['popped'][0x90][1].pos: c for cs in cycles.values() for c in cs
               if c['pool'] == base and 0x90 in c['popped']}
    by_pos = {e.pos: e for e in events}
    pubs = ledger.publications(lines, consecutive(events, lines), build)
    batches, _ = supply.builders(lines, events, build)
    windows, queue_pos, depths = supply.queue_prefixes(events, base, pops)
    stores = {e.seq: e for e in events if e.kind in (5, 6, 18)}
    shapes = defaultdict(list)
    for e in events:
        if e.kind == 5:
            shapes[e.r[4]].append(e)
    stops, ticks, marks, takes = {}, [], {}, {}
    for pos, s in enumerate(lines):
        if s.startswith('TP '):
            row = s.split()
            if row[2] == 'stop':
                stops[int(row[1])] = pos
            if row[2] == 'iip':
                ticks.append(pos)
            if row[2] == 'sync':
                marks[int(row[1])] = pos
        elif s.startswith('RS take '):
            row = s.split()
            if row[3] == '0':
                require(int(row[2]) not in takes, 'duplicate channel zero take')
                takes[int(row[2])] = pos
        elif s.startswith('OW ') and s.split()[2] == 'ack':
            marks[int(s.split()[1])] = pos
    positions = [e.pos for e in hits]
    pc = {k: a if build == 'C1.70' else b for k, a, b in fence.SITES}

    def between(start, end):
        return hits[bisect_right(positions, start):bisect_right(positions, end)]

    def evidence(p, turn, job):
        frame = p['frame']
        obj = p['descriptor']-24
        at = stops[p['enqueue']]
        yc, = [c for c in cycles[obj] if 'assigned' in c and 'release' in c and
               c['assigned'].pos < at < c['release'].pos and c['pool'] == base+0x1d0]
        ledger.acquisition(yc, obj)
        require(yc['assigned'].kind == 8 and yc['release'].kind == 11 and
                yc['assigned'].r[0] == obj == yc['release'].r[0] and
                yc['frame'] == frame == yc['release'].r[4], 'wrong queue episode')
        successor = next((v['begin'].pos for v in cycles[obj] if v['begin'].pos > yc['begin'].pos), None)
        use, ack = marks[p['load']], marks[p['ack']]
        require(at < use < ack, 'wrong sync or retirement')
        pair = list(map(lambda x: int(x, 16), p['pair']))
        require(pair == list(p['packet'][5:7]), 'different queued planes')
        take = takes[turn['ns']]
        require(take < use, 'future target turn')
        common = dict(take=take, frame=frame, w1_object=obj, w1_cycle=yc['ordinal'], enqueue=at,
                      assigned=yc['assigned'].pos, w1_clear=yc['release'].pos,
                      use=use, ack=ack, next_rotation=successor)
        # Match the W1 pointer-table store to the last +70 pop at that store,
        # not to the last object with the same Y at AVC read time.
        if 0x70 not in yc['popped']:
            return dict(**common, w8=None)
        pop = yc['popped'][0x70][1]
        following = min((c['popped'][0x70][1].pos for c in cycles[obj]
                         if 0x70 in c['popped'] and c['popped'][0x70][1].pos > pop.pos),
                        default=len(lines))
        matches = [(ns, y) for ns, y in pubs.items() if y['mmio'].r[0] == 1 and
                   y['obj'] == obj and pop.pos < y['table_pos'] < following]
        if not matches:
            return dict(**common, w8=None)
        (yns, y), = matches
        require(y['value'] == pair[0] and y['src'].r[0] == pair[1] and
                y['src'].pos < yc['begin'].pos and y['job'] == job and
                pop.seq < y['table']['seq'] and pop.pos < y['table_pos'] < y['pack'].pos,
                'wrong W1 publication')
        (ns, w8), = [(ns, w) for ns, w in pubs.items() if w['mmio'].r[0] == 8 and
                    w['job'] == job and w['shadow'] == y['shadow']+28 and
                    y['mmio'].pos < w['mmio'].pos and w['pack'].pos < y['mmio'].pos]
        rel = w8['rel']
        source = w8['src']
        batch = batches[source.pos]
        members, supplied, ready = supply.quartet(batch, history, by_pos, windows, build)
        item = members[rel]
        require(w8['job'] == batch.args[2]-4 and item.copy is source and item.assigned.r[4] == frame
                and item.assigned.pos < yc['assigned'].pos < item.release.pos < item.clear.pos
                < yc['release'].pos and rel == y['rel'], 'unrelated W8 episode')
        ledger.release_context(history[item.pop.pos], build)
        status = supply.position_class(item, supplied, w8['copied'])
        shape, = [e for e in shapes[w8['obj']] if item.begin.pos < e.pos < item.install.pos]
        kind, original = source_kind(stores, shape, w8, build)
        require(original or (status != 'intact' and w8['stamp']['seq'] > item.clear.seq),
                'overwrite without release')
        irq = bisect_left(ticks, item.release.pos)-1
        window = between(ticks[irq], ticks[irq+1])
        span = between(shape.pos, item.release.pos)
        _, last, bit, overlap = fence.joined_release(span, pc, build, frame, item.release, window)
        copy = fence.one(between(item.pop.pos, source.pos), 'copy')
        require(copy.r[:9]+copy.r[13:] == source.r and copy.cpu == source.cpu, 'wrong copy invocation')
        last_change = bisect_right(queue_pos, item.clear.pos)-1
        require(last_change >= 0, 'no W8 queue evidence')
        word, base_y = w8['value'], shape.r[0]
        at_entry = (yns, ns) == (turn['entry_w1'][0], turn['entry_w8'][0])
        selected = (yns, ns) == (turn['w1'][0], turn['w8'][0])
        if selected:
            require(y['value'] == int(turn['w1'][1], 16) and word == int(turn['w8'][1], 16)
                    and w8['mmio'].pos < take, 'wrong consumption of live row')
        return dict(**common, w8=dict(row=rel, disposition=status, install=item.install.pos,
                    release=item.release.pos, free_entry=item.free.pos, clear=item.clear.pos,
                    ready=ready, supplied=supplied, gate=batch.zero, pop=item.pop.pos, copy=source.pos,
                    copied=w8['copied'], source_stamp=w8['stamp'], node=item.pop.r[4],
                    w8_object=w8['obj'], w8_episode=item.begin.pos, original_y=base_y, copied_y=word,
                    publisher=[yns, ns], same_word=word == base_y, same_store=original, writer=kind,
                    tick_gap=bisect_left(ticks, source.pos)-irq-1,
                    depth_at_clear=depths[last_change], last_mask=last, task_bit=bit,
                    return_after_release_call=overlap, selected=selected,
                    at_group_entry=at_entry))
    return evidence
