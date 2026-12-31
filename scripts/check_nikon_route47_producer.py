"""Replay the Q18 producer and slot 20 in sealed stage 46 and 47 observations."""
import argparse
from bisect import bisect_left
from collections import defaultdict, deque
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

import check_nikon_avc46 as avc
import check_nikon_avc46_layout as layout
import check_nikon_ledger as ledger
import check_nikon_supply as supply
from check_nikon_cold import require

SESSION = avc.session
INPUTS = avc.inputs
CARD = layout.CARD
SMALL = layout.SMALL
STRIDE = layout.SLOT
GAP = layout.GAP
PASSIVE = ('LE ', 'LS ', 'RU ', 'FC ', 'AV46 ', 'memory_region_ops_')
KEEP = PASSIVE + ('TP ', 'PX ', 'BY ', 'VF ', 'DI ', 'OW ', 'DC36 ', 'DH36 ',
                  'CF36 ', 'SC35 ', 'IN35 ', 'IF35 ', 'VC35 ', 'MC40 ', 'FW43 ', 'PANEL45 ', 'INIT45 ',
                  'expeed6.keys:', '  VTIME-', 'Case: ', 'DR42 ', 'SW45 ', 'IN43 ',
                  'SW43 ', 'LC ', 'FE34 ', 'LN ', 'RS ', 'RP ', 'LAB-HPD ', 'PR ',
                  'BR ', 'EV37 ', 'VTIME-', '{')


def read_side(folder, seal):
    if seal is None:
        require(not (folder/'route.log').exists(), 'missing route seal')
        return {}
    log = (folder/'route.log').read_bytes()
    require(sha256(log).hexdigest() == seal, 'foreign route observer')
    side = defaultdict(list)
    previous = 0
    for line in log.decode().splitlines():
        count, record = line.split(' ', 1)
        pos = int(count)
        require(pos >= previous, 'reordered route observations')
        previous = pos
        if record.startswith(('R47 cpu ', 'R47 set ', 'FC ')):
            side[pos].append(record)
    require(side, 'empty route observer')
    return side


def read_trace(folder, seal, build, route_seal=None):
    """Keep ordered witnesses only, hashing every byte, including defaults."""
    digest = sha256()
    raw = []
    side = read_side(folder, route_seal)
    with (folder/'points.log').open('rb') as stream:
        for index, record in enumerate(stream):
            raw.extend(side.pop(index, ()))
            digest.update(record)
            line = record.decode().rstrip('\r\n')
            if line.startswith(KEEP):
                raw.append(line)
    require(not side and digest.hexdigest() == seal, 'foreign boot or unmatched observer')
    require(not any(s.startswith(('LS error', 'RU error', 'FC error', 'VTIME-ERROR')) for s in raw),
            'probe failure')
    cases = [f'Case: {build} {k}' for k in ('defaults', 'record')]
    require([s for s in raw if s.startswith('Case: ')] == cases and
            raw.count('  VTIME-END') == 2, 'missing cold boot')
    start = raw.index(cases[1])
    SESSION.defaults(raw[:start])
    return raw[start:]


def session_inputs(folder, image, seal, choice, build, route_seal=None):
    """Validate stage-46 control inputs, menu and live job before joining the lists."""
    supply.verify_master(image, build)
    i = int(build == 'C1.62')
    sites = ((ledger.sites(build)[8]-2, '2178c4f8a800'),
             ((0x10309136, 0x103088fe)[i], '4461'),
             ((0x10308bb4, 0x10308ac2)[i], 'c6e90001'),
             ((0x10308ce4, 0x103084ac)[i], 'c162'))
    if build == 'C1.62':
        sites += ((0x103086a2, '2de9f04f0026bc4f85b04661'),)
    for pc, code in sites:
        offset = pc - supply.LOAD
        expected = bytes.fromhex(code)
        require(image[offset:offset+len(expected)] == expected, 'wrong producer instruction')
    raw = read_trace(folder, seal, build, route_seal)
    lines = [s for s in raw if not s.startswith(PASSIVE+('R47 ',))]
    cfg = json.loads((folder/'fixture.json').read_text())
    require(json.loads(lines[-1]) == cfg and cfg['build'] == build and
            cfg['master'] == supply.MASTER[build] and cfg['pin'] == SESSION.fidelity.cold.PIN and
            cfg['case'] == cfg['medium'] == 'record' and cfg['observer'] == 'rec' and
            cfg['bars'] == '1' and cfg['arm'] == 'sham' and cfg['end_at'] == 42 and
            cfg['schedule'] == 'after_wide' and cfg['dump_w1'] is False and
            SESSION.phase.host_status(cfg) == 'PASS', 'foreign recording')
    require(SESSION.audit.rom(image, build)['a8'][10] == 77, 'wrong route')
    for f in ('ddc.jsonl', 'events.jsonl', 'run.json'):
        require(SESSION.phase.digest(folder/f) == cfg['final'][f], 'cross-run events')
    events, trace = ([json.loads(v) for v in (folder/f).read_text().splitlines()]
                     for f in ('events.jsonl', 'ddc.jsonl'))
    run = json.loads((folder/'run.json').read_text())
    keys, _, _ = avc.runner.schedule(choice)
    require(run['events'] == events and run['keys'] == keys and
            all(run[k] == cfg[k] for k in ('build', 'master', 'pin', 'case')) and
            not any(r[0] == 'probe_error' for r in events+trace), 'wrong event stream')
    avc.menu.keys(lines, keys)
    movie = folder/'DSC_0001.MOV'
    require(SESSION.phase.digest(movie) == cfg['final'][movie.name], 'foreign guest movie')
    marks = {int(s.split()[1]): j for j, s in enumerate(lines) if s.startswith('PANEL45 ')}
    require(not any(s.startswith(('FW43 0 ', 'FW43 1 ', 'MC40 factory '))
                    for s in lines[marks[30300]:marks[30900]]), 'ambiguous OK')
    with patch.object(SESSION.mod, 'CHOICE', avc.menu.menu.CHOICE):
        SESSION.settings(lines, 'M0', SESSION.installed(image, i, 'M0', False))
        factories, _ = SESSION.execution(lines, i, 'M0', choice == 'On',
                                         transition=marks[30900] if choice == 'On' else None)
    life = SESSION.prod.life
    rows = life.bind(lines, trace, cfg['sites'], cfg['cells'], [e for e in events if e[0] == 'key4'])
    SESSION.prior.no_link(lines, rows)
    times = SESSION.single(lines, rows, events, trace, cfg, i, menu=True)
    reg = SESSION.registration(lines, rows, build, times, factories)
    entries = avc.inlet(lines, events, rows, build, i, end_ns=avc.menu.media.guard_limit(rows))
    prelude = [r['frame34'][1:5] for r in rows if r['tag'] == 'refresh' and
               r['frame34'][2] == 10][:9]
    require(prelude == [[n, 10, int(n == 9), int(n == 9)] for n in range(1, 10)],
            'changed first eligible frame')
    builders, _, initial = avc.menu.owner.bind_builders(lines, entries, i)
    require(not any(any(group) for group in initial), 'dirty initial banks')
    jobs, writes, reads, nals = SESSION.fidelity.traffic(lines, False, long_session=True, unbound=[])
    banks, end = INPUTS.batches(lines, build, events, nals, True)
    require(len(builders) == len(banks), 'missing triple')
    for g, ((_, bank, ordered), slots) in enumerate(zip(builders, banks)):
        require(bank == g % 2 and [v['q'] for v in ordered] == [s['enqueue'] for s in slots],
                'descriptor and live bank differ')
    owners = avc.residents(banks, entries, writes, reads, nals, end)
    frames = INPUTS.reconstruct(banks, writes, reads, nals)
    avc.diagnostic(folder/'aux', lines, frames, nals, reads, writes)
    avc.effects(raw, len(nals))
    setup = avc.prove_protocol(avc.bus(raw, (0x1051f25c, 0x1051b900)[i]), banks,
                               len(nals), sum(r['size'] for r in
                               avc.menu.media.mov.inspect_structure((folder/'DSC_0001.MOV').read_bytes())
                               ['video']['samples'])+len(reads)*24)
    layout.observe(raw, events, image, build, setup)
    return raw, reg, entries, owners, writes, reads


def fifo(events, header, pops, *, arbitrary=False):
    """Check committed order, count and membership, including node recycling."""
    pending = deque()
    dropped = None
    for event in events:
        r = event.r
        if event.kind in (0, 1) and r[5] == header:
            require(r[1] == len(pending)+1 and not any(v.r[4] == r[4] for v in pending),
                    'duplicate live node or wrong insertion count')
            (pending.append if event.kind == 0 else pending.appendleft)(event)
        elif event.kind == 2 and r[4] == header:
            # The source list has an unlink-only path, without a POP return.
            require((arbitrary or dropped is None) and pending and r[0] == len(pending)-1,
                    'wrong removal depth')
            if arbitrary:
                matches = [node for node in pending if node.r[4] == r[5]]
                require(len(matches) == 1, 'missing source node')
                dropped = matches[0]
                pending.remove(dropped)
            else:
                require(r[5] == pending[0].r[4], 'wrong queue head')
                dropped = pending.popleft()
        elif event.kind == 3 and r[6] == header:
            require(dropped is not None and pops.get(event.pos) is dropped, 'wrong removal episode')
            dropped = None
    require(arbitrary or dropped is None, 'incomplete removal')


def live_cycle(cycles, obj, frame, at, pool):
    """Pointer reuse is not identity. Require a live +A8 lifetime at copy."""
    candidates = [c for c in cycles[obj] if c['pool'] == pool and 'assigned' in c and
                  'release' in c and c['assigned'].pos < at < c['release'].pos]
    require(len(candidates) == 1, 'ambiguous or expired descriptor')
    cycle = candidates[0]
    ledger.acquisition(cycle, obj)
    assigned, release = cycle['assigned'], cycle['release']
    require(assigned.kind == 8 and release.kind == 11 and
            assigned.r[0] == release.r[0] == obj and
            assigned.r[4] == release.r[4] == cycle['frame'] == frame, 'wrong frame episode')
    return cycle


def slot(pair):
    y, c = pair
    require(y >= CARD and (y-CARD) % STRIDE == 0 and c == y+GAP, 'not a card pair')
    return (y-CARD)//STRIDE


def packet_proof(cycles, entries, owners, constructions, pool, positions, raws):
    packets = {}
    for q, entry in enumerate(entries.values(), 1):
        obj = entry['descriptor']-24
        at = positions[entry['enqueue']]
        cycle = live_cycle(cycles, obj, entry['frame'], at, pool)
        pair = tuple(entry['pair'])
        require(entry['q'] == q and constructions[obj] == pair, 'different constructor or queue ordinal')
        require(entry['factory'] == cycle['assigned'].r[1], 'different factory counter')
        require(cycle['begin'].pos < cycle['assigned'].pos < positions[entry['submit']] < at,
                'queue copy outside assignment')
        ready = cycle['popped'].get(0x70)
        companion = cycle['popped'][0x50]
        if ready:
            require(ready[0].pos < cycle['assigned'].pos and ready[0].r[4] != companion[0].r[4],
                    'not a distinct ready enrollment')
        packets[q] = dict(q=q, frame=entry['frame'], descriptor=obj, generation=cycle['ordinal'],
                          slot=slot(pair), pair=pair, factory=entry['factory'], assignment=cycle['assigned'].seq,
                          raw_before=bisect_left(raws, cycle['assigned'].pos),
                          submit=entry['submit'], enqueue=entry['enqueue'],
                          node70=ready[0].r[4] if ready else None)
    for index, owner in enumerate(owners):
        entry = packets[owner['q']]
        require(entry['pair'] == owner['pair'] and entry['frame'] == owner['frame'] and
                entry['descriptor']+24 == owner['descriptor'], 'different programmed owner')
        entry.update(sample=index+1, bank_slot=owner['slot'], ack=owner['ack'])
        if owner['ack']:
            cycle = cycles[entry['descriptor']][entry['generation']-1]
            later = [c['begin'].pos for c in cycles[entry['descriptor']]
                     if c['begin'].pos > cycle['begin'].pos]
            require(not later or min(later) > positions[owner['ack']], 'reuse before ACK')
    return packets


def source_operand(raw, member, source, value, build):
    """Require the actual operand at the last watched write, not a later equal value."""
    i = int(build == 'C1.62')
    if source['pc'] == (0x10308ce4, 0x103084ac)[i]:
        hits = [line.split() for line in raw[member.clear.pos+1:member.copy.pos]
                if line.startswith(f"LE {source['seq']-1} {source['cpu']} 6 {source['pc']:x} ")]
        require(len(hits) == 1 and len(hits[0]) == 16 and
                int(hits[0][5], 16)+44 == source['address'] and int(hits[0][6], 16) == value,
                'wrong alternate owner or operand')
        return dict(data=value, witness='alternate_store')
    sites = {(0x10309136, 0x103088fe)[i]: 'clear47',
             (0x10308bb4, 0x10308ac2)[i]: 'initB47'}
    if build == 'C1.62':
        sites[0x103086ac] = 'desc47'
    tag = sites.get(source['pc'])
    require(tag, 'unknown source writer')
    matches = []
    for pos in range(member.clear.pos+1, member.copy.pos):
        line = raw[pos]
        if not line.startswith('FC '):
            continue
        row = line.split()
        if row[2] != tag:
            continue
        require(len(row) == 18, 'short source probe')
        r = [int(x, 16) for x in row[3:]]
        if tag == 'desc47':
            # At entry, before the verified straight-line movs r6,#0; str r6,[r0,#20].
            address, data = r[0]+20, 0
        elif tag == 'clear47':
            address, data = r[0]+20, r[4]
        else:
            address = r[6]
            if address+4 == source['address']:
                address, data = address+4, r[1]
            else:
                data = r[0]
        if address == source['address']:
            matches.append((pos, int(row[1]), data, r[14]))
    require(len(matches) == 1, 'missing or competing source store')
    pos, cpu, data, lr = matches[0]
    require(cpu == source['cpu'] and data == value, 'different source operand')
    # The tracked counter advances on heap/stage writes, not at the FC instruction.
    before = next((raw[k] for k in range(pos-1, -1, -1) if raw[k].startswith('LE ')), None)
    after = next((raw[k] for k in range(pos+1, len(raw)) if raw[k].startswith('LE ')), None)
    require(before and after, 'unbounded source probe')
    require(int(before.split()[1]) < source['seq'] <= int(after.split()[1]),
            'outside stamped write interval')
    return dict(data=data, lr=lr, witness=tag)


def cpu_store(raw, event):
    """One dispatcher operation followed by its one CPU memory callback."""
    line, cpu = raw[event.pos+1:event.pos+3]
    words = line.split()
    require(len(words) == 6 and words[:2] == ['R47', 'set'] and
            [int(x, 16) for x in words[3:]] == [event.r[3]-0x20100000, 4, event.r[5]] and
            cpu == f'R47 cpu {event.cpu} {event.pc:x} {event.r[3]:x} 4', 'different MMIO write')
    return int(words[2])


def row_pair(raw, events, y, w8, build, job, cycle, copies, windows, history, by_pos):
    """Bind the two producer operands to the same quartet, not just the same row."""
    base, _, _, ptr_pc, planes = ledger.PARAM[build]
    yr, wr = y.r, w8.r
    row = yr[1]
    require(yr[:5] == [1, row, yr[2], 0x20102304, yr[2]+64*row] and
            wr[:5] == [8, row, yr[2], 0x20102320, yr[4]] and
            yr[6:9] == wr[6:9] == [9, job, 1] and row == 0 and y.cpu == w8.cpu and
            y.pos < w8.pos, 'mixed publisher')
    pop = cycle['popped'][0x70][1]
    obj = cycle['assigned'].r[0]
    loads = [e for e in events if e.kind == 13 and pop.pos < e.pos < y.pos and
             e.r[1] == job+0x738 and e.r[4] == row and e.r[5] == obj]
    require(len(loads) == 1, 'missing or competing W1 load')
    load = loads[0]
    stores = [p for p in range(pop.pos+1, load.pos) if raw[p].startswith(f'RU {ptr_pc:x} ')]
    require(stores and ledger.packet(raw, stores[0], ptr_pc)[:2] == [obj, job+4],
            'missing pointer-table store')
    table = ledger.stamp(raw, load, job+0x738, 2, ptr_pc)
    src = ledger.stamp(raw, load, obj+44, expected=None)
    shape, = [e for e in events if e.kind == 19 and e.r[4] == obj]
    require(src['pc'] == planes and src['seq'] == shape.seq+1 and src['address'] == obj+44 and
            src['width'] == 4 and src['cpu'] == shape.cpu and shape.r[2] == yr[5] and
            shape.r[0] == yr[5]+GAP and table['seq'] > pop.seq and
            ledger.packet(raw, load.pos+1, load.pc+2)[5] == yr[5], 'foreign W1 source')
    shadow = ledger.stamp(raw, y, yr[4]+4, expected=load.pc+2)
    require(shadow['seq'] == load.seq+1, 'intervening W1 shadow writer')
    pack, = [e for e in events if e.kind == 14 and e.r[0] == 8 and
             e.r[1] == job+24 and e.r[4] == 1 and pop.pos < e.pos < y.pos]
    stamp = ledger.stamp(raw, w8, wr[4]+32, expected=pack.pc)
    require(pack.r[6] == wr[5] and stamp['seq'] == pack.seq+1, 'foreign W8 shadow')
    batch = max((b for b in copies.values() if b.entry < pop.pos), key=lambda b: b.entry)
    require(batch.copies[-1].pos < pop.pos < pack.pos, 'copy after W1 pop')
    copy = batch.copies[row]
    require(copy.r[4] == base and copy.r[1] == job+24 and copy.r[7] == row, 'wrong W8 copy')
    members, supplied, _ = supply.quartet(copies[copy.pos], history, by_pos, windows, build)
    member = members[row]
    require(member.copy is copy and member.assigned.r[4] == cycle['frame'] and
            member.assigned.pos < cycle['assigned'].pos < member.release.pos < cycle['release'].pos,
            'different W8 frame')
    ledger.release_context(history[member.pop.pos], build)
    copied = ledger.stamp(raw, pack, job+24+44, expected=ledger.COPY_STORE[build])
    require(copy.seq < copied['seq'] <= pack.seq, 'wrong W8 copy')
    stage = supply.position_class(member, supplied, copied)
    source = ledger.stamp(raw, copy, copy.r[0]+44)
    shape, = [e for e in events if e.kind == 5 and e.r[4] == copy.r[0] and
              member.begin.pos < e.pos < member.install.pos]
    if source['seq'] == shape.seq+1:
        require(source['pc'] == shape.pc and wr[5] == shape.r[0], 'unexpected original operand')
        origin = 'original'
    else:
        require(stage != 'intact' and member.clear.seq < source['seq'] <= copy.seq and
                source['width'] == 4 and source['address'] == copy.r[0]+44, 'unproven replacement')
        origin = 'pc_only'
        if source['pc'] == (0x10308ce4 if build == 'C1.70' else 0x103084ac):
            origin = 'alternate'
        if source['pc'] == (0x10309136 if build == 'C1.70' else 0x103088fe) or (
                build == 'C1.62' and source['pc'] == 0x103086ac):
            require(wr[5] == 0, 'nonzero initializer')
            origin = 'init_zero'
    operand = None
    mmio = None
    if any(s.startswith('R47 ') for s in raw):
        require(member.clear.pos < member.copy.pos, 'missing release before copy')
        operand = source_operand(raw, member, source, wr[5], build)
        mmio = [cpu_store(raw, e) for e in (y, w8)]
        require(mmio[0] < mmio[1], 'misordered MMIO pair')
    return dict(y=yr[5], w8=wr[5], object=copy.r[0], w8_initial=shape.r[0],
                operand=operand, mmio=mmio,
                node90=member.install.r[4], install=member.install.seq, clear=member.clear.seq,
                pop=member.pop.seq, copy=copy.seq, source=source, stage=stage, origin=origin,
                pub=y.seq, table=table['seq'], frame=cycle['frame'], generation=cycle['ordinal'])


def selected_rows(raw, events, build, job, cycles, pops, packets, raws):
    base = ledger.PARAM[build][0]
    copies, _ = supply.builders(raw, events, build)
    windows, _, _ = supply.queue_prefixes(events, base, pops)
    history = {c['popped'][0x90][1].pos: c for cs in cycles.values() for c in cs
               if c['pool'] == base and 0x90 in c['popped']}
    by_pos = {e.pos: e for e in events}
    at = [e for e in events if e.kind == 15 and e.r[3] in (0x20102304, 0x20102320)
          and e.r[6:8] == [9, job]]
    require(len(at) % 2 == 0, 'missing pair of row 4 stores')
    outputs = []
    for y, w8 in zip(at[::2], at[1::2]):
        if not CARD+16*STRIDE <= y.r[5] <= CARD+24*STRIDE:
            continue
        candidates = [p for p in packets.values() if p['pair'][0] == y.r[5]]
        require(len(candidates) == 1, 'ambiguous row candidate')
        packet = candidates[0]
        cycle = cycles[packet['descriptor']][packet['generation']-1]
        filled = row_pair(raw, events, y, w8, build, job, cycle, copies, windows, history, by_pos)
        filled.update(q=packet['q'], slot=packet['slot'], raw_before=bisect_left(raws, y.pos))
        outputs.append(filled)
    require(len([r for r in outputs if r['slot'] == 20]) == 1, 'missing slot 20')
    return outputs


def small_slots(writes, packets):
    """Same-run geometry only. The absence of an AVC path doesn't exclude other readers."""
    found = []
    for w in writes:
        y, c = map(lambda v: int(v, 16), w['pair'])
        if y not in range(SMALL, SMALL+0x144000, 0x36000):
            continue
        require(c == y+GAP and all(not INPUTS.overlaps(INPUTS.spans(w['pair']),
                                                       INPUTS.spans(tuple(f'{v:x}' for v in p['pair'])))
                                    for p in packets.values()), 'small W1 reaches AVC pair')
        found.append(dict(time=w['time'], turn=w['bus']['turn'], y=y, c=c,
                          slots=list(range((y-SMALL)//0x36000, 6)),
                          c_overlap=False, consumer='BLOCKED'))
    require(len(found) == 3, 'changed small-slot census')
    return found


def read_proof(packets, owners, writes, reads):
    q = packets[18]
    owner = owners[15]
    read = reads[15]
    require(owner['q'] == 18 and owner['actual'] == [16] and q['bank_slot'] == read['slot'] == 32
            and q['pair'] == tuple(int(v, 16) for v in read['pair']) and
            q['enqueue'] < read['programmed'][0][0] < read['programmed'][1][0] <
            read['time'] < q['ack'], 'not the Q18 load and ACK')
    history = INPUTS.histories(writes, {tuple(read['pair'])})
    stamps, hits = history[tuple(read['pair'])]
    require(read['time'] not in stamps and q['ack'] not in stamps, 'ambiguous write order')
    prior = bisect_left(stamps, read['time'])
    require(read['writer'] == (hits[prior-1] if prior else None), 'wrong or late W1 generation')
    if not prior:
        zero_planes = [sha256(bytes(n)).hexdigest() for n in (INPUTS.SIZE, INPUTS.SIZE//2)]
        require(read['planes'] == zero_planes, 'missing W1 but nonzero bytes')
    if prior:
        writer = writes[hits[prior-1]]
        require(writer['pair'] == read['pair'] and read['planes'] == writer['planes'],
                'partial alias or changed bytes')
    return dict(sample=16, slot=32, program=read['programmed'], load=read['time'], ack=q['ack'],
                zero=not prior, overlaps=[dict(time=writes[k]['time'], turn=writes[k]['bus']['turn'],
                                              develop=writes[k]['develop'], pair=writes[k]['pair'])
                                         for k in hits])


def slot_phase(packets, initial):
    # A local observation, not a phase formula for later frames or another recording.
    for q in range(1, 21):
        packet = packets[q]
        require(packet['factory'] == 8+q and packet['slot'] == packet['factory']-initial,
                'changed pre-encoder slot phase')


def verify(folder, image, seal, choice, build, route_seal=None):
    raw, reg, entries, owners, writes, reads = session_inputs(
        folder, image, seal, choice, build, route_seal)
    # Remove independent display and context observers only after the registration check.
    raw = [s for s in raw if not s.startswith(('EV37 ', 'DC36 ', 'DH36 ', 'CF36 ', 'FC ')) or
           s.startswith(('FC 0 clear47 ', 'FC 0 initB47 ', 'FC 1 clear47 ', 'FC 1 initB47 ',
                         'FC 0 desc47 ', 'FC 1 desc47 '))]
    base = ledger.PARAM[build][0]
    job = int(reg['job'], 16)
    events = ledger.observations(raw, build)
    pops = ledger.lists(events, base)
    cycles = ledger.histories(events, pops, base)
    pool = base+0x1d0
    for header in (pool+0x10, pool+0x50, pool+0x70):
        fifo(events, header, pops, arbitrary=header == pool+0x10)
    constructions = {e.r[4]: (e.r[2], e.r[0]) for e in events if e.kind == 19}
    require(len(constructions) == 130, 'ambiguous pool')
    positions, raws = {}, []
    for pos, line in enumerate(raw):
        if line.startswith(('TP ', 'OW ')):
            words = line.split()
            if words[2] == 'raw':
                raws.append(pos)
            if words[2] in ('stop', 'ack'):
                positions[int(words[1])] = pos
    first = [e for e in events if e.kind == 8 and e.r[0] in constructions and e.pos < raws[0]]
    require(len(first) == 1 and slot(constructions[first[0].r[0]]) == 0 and
            positions[reg['publish']] < first[0].pos, 'missing initial frame')
    packets = packet_proof(cycles, entries, owners, constructions, pool, positions, raws)
    slot_phase(packets, first[0].r[1])
    rows = selected_rows(raw, events, build, job, cycles, pops, packets, raws)
    if route_seal:
        require(all(r['operand'] is not None and r['mmio'] for r in rows), 'missing route witness')
    read = read_proof(packets, owners, writes, reads)
    control = [dict(turn=w['bus']['turn'], dev=w['develop'], time=w['time'],
                    slot=slot(tuple(int(v, 16) for v in w['pair']))) for w in writes
               if 18 <= w['bus']['turn'] <= 30 or int(w['pair'][0], 16) == CARD+20*STRIDE]
    return dict(build=build, choice=choice, boot=seal, route=route_seal, reg=reg,
                raw1=int(raw[raws[0]].split()[1]), first_a8=first[0].r[1],
                first_w1=writes[0]['time'], packets=[packets[q] for q in (1, 2, 3, 16, 17, 18, 19, 20)],
                rows=rows, read=read, control=control, small=small_slots(writes, packets))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('master', type=Path)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--boot', required=True)
    parser.add_argument('--route')
    args = parser.parse_args()
    require(args.folder.name in ('170On', '170Off', '162On', '162Off'), 'wrong lane')
    print(json.dumps(verify(args.folder, args.master.read_bytes(), args.boot,
                            args.folder.name[3:], 'C1.'+args.folder.name[1:3], args.route), sort_keys=True))
