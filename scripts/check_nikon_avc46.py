"""One real REC, two independently observed AVC write streams. No guest writes."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
from unittest.mock import patch

import check_nikon_avc_inputs as inputs
import check_nikon_encoder_capability as cap
import check_nikon_menu as menu
from check_nikon_cold import require
import check_nikon_session as session
from check_nikon_packet_order import inlet
import run_nikon_avc46 as runner


START = 0x24070000
TRACE = re.compile(r"memory_region_ops_(write|read) cpu 1 mr (0x[0-9a-f]+) addr (0x[0-9a-f]+) "
                   r"value (0x[0-9a-f]+) size 4 name 'expeed6[.]h264'")


def bus(lines, store):
    """Match the model dispatcher to the retiring EG store and (ordinary path) R0/R1/R2."""
    region = pending = entry = None
    transactions = []
    for line in lines:
        if line.startswith('FC ') and line.split(' ', 3)[2] == 'store46':
            fields = line.split()
            require(entry is None and pending is None and len(fields) == 18 and fields[1] == '1',
                    'repeated or foreign writer')
            entry = tuple(int(v, 16) for v in fields[3:6])
        elif line.startswith('memory_region_ops_') and 'expeed6.h264' in line:
            match = TRACE.fullmatch(line)
            require(match and pending is None, 'incomplete AVC bus trace')
            kind, pointer, address, word = match.groups()
            offset, value = int(address, 16)-START, int(word, 16)
            require(region in (None, pointer) and 0 <= offset < 4096 and not offset % 4 and
                    value < 1 << 32, 'foreign region or width')
            region = pointer
            if kind == 'read':
                require(entry is None, 'interrupted writer')
                transactions.append(('R', offset, value, 4, None))
            else:
                pending = offset, value
        elif line.startswith('AV46 '):
            _, cpu, pc, address, width = line.split()
            require(cpu == '1' and width == '4' and pending and int(address, 16) == pending[0],
                    'missing or misplaced dispatcher store')
            pc = int(pc, 16)
            if pc == store:
                require(entry == (*pending, START), 'CPU register and bus mismatch')
            else:
                require(pc == store+20 and entry is None and pending[0] == 0xc30 and
                        transactions[-1][:3] == ('R', 0xc28, pending[1]), 'wrong direct W1C')
            transactions.append(('W', *pending, 4, pc))
            pending = entry = None
    require(transactions and pending is None and entry is None, 'incomplete AVC stream')
    return transactions


def effects(raw, samples):
    """Tie time-bearing slot and bank events to the very same MMIO operations."""
    seen = defaultdict(int)
    index = None
    data = [s for s in raw if s.startswith(('AV46 ', 'OW ')) or
            (s.startswith('memory_region_ops_') and 'expeed6.h264' in s) or
            (s.startswith('TP ') and s.split(' ', 3)[2] in ('slot', 'arm', 'sync'))]
    for j, s in enumerate(data):
        if not s.startswith('memory_region_ops_'):
            continue
        r = s.split()
        a, v = int(r[6], 16)-START, int(r[8], 16)
        if r[0] == 'memory_region_ops_read':
            if a == 0xc28:
                bank = bool(v & 0x30000)
                sync = data[j-1-int(bank)].split()
                require(sync[0] == 'TP' and sync[2:5] ==
                        ['sync', str(seen['sync']), str(int(v == 0x8080))], 'status out of order')
                seen['sync'] += 1
                if bank:
                    status, ack = data[j-1].split(), data[j+2].split()
                    require(status[0] == ack[0] == 'OW' and
                            status[2:] == ['status', str(seen['sync']), str(v)] and
                            ack[2:] == ['ack', str(seen['sync']), str(v), str(v)]
                            and data[j+1].startswith('memory_region_ops_write ')
                            and data[j+3].startswith('AV46 '), 'misplaced bank ACK')
            continue
        if a == 0x438:
            index = v
        if a in (0x43c, 0xe10, 0x440, 0xc00):
            effect = data[j+1].split()
            kind = 'slot' if a in (0x43c, 0xe10) else 'arm'
            expect = [index if a == 0x43c else 0, v] if kind == 'slot' else [v]
            require(effect[0] == 'TP' and effect[2:4] == [kind, str(a)] and
                    list(map(int, effect[4:4+len(expect)])) == expect and
                    data[j+2].startswith('AV46 '), 'detached slot or arm')
            seen[kind] += 1
    require(seen == dict(sync=samples+1, arm=7, slot=2*(samples+6)+1), 'missing effects')


def protocol(banks, samples, last):
    """Expected device traffic after setup. Includes both unused drain refills."""
    require(samples > 0 and not samples % 3 and len(banks) == samples//3+2, 'partial triple')

    def fill(g):
        for slot in banks[g]:
            for delta, word in enumerate(slot['pair']):
                yield 'W', 0x438, slot['slot']+delta
                yield 'W', 0x43c, int(word, 16)

    yield from fill(0)
    yield from fill(1)
    for i, value in enumerate((70, 69, 76, 83, 84)):
        yield 'W', 0xbd0+i*4, value
    yield 'W', 0xc00, 0x8000
    for i in range(samples):
        status = 0x1080 | ((0x10000 << (i//3 % 2)) if i % 3 == 2 else 0)
        yield 'R', 0xc28, status
        yield 'W', 0xc30, status
        yield 'R', 0xea4, 2 if i % 15 else 4
        yield 'W', 0xc30, status
        if i % 3 == 2:
            yield 'W', 0x464, 16
            yield from fill(i//3+2)
    yield 'W', 0xc00, 0x2000
    yield 'R', 0xc28, 0x8080
    yield 'W', 0xc30, 0x8080
    yield 'R', 0x4ac, last
    yield 'R', 0x4a4, 0
    yield 'W', 0xc30, 0x8080
    for a, b in ((15, 7), (7, 5), (5, 4), (4, 0)):
        yield 'R', 0x4f0, a
        yield 'W', 0x4f0, b


def prove_protocol(tx, banks, samples, last):
    require([r[:3] for r in tx[175:]] == list(protocol(banks, samples, last)),
            'different AVC order, value, count or completion')
    header = [(a, v) for kind, a, v, *_ in tx[:175] if kind == 'W']
    require(len(header) == 158, 'incomplete startup')
    cap.check_writes(header, {**cap.FORMAT, 0xe00: 0x8780, 0xe04: 1080, 0xe0c: 29,
                              0xe10: 0x200f, 0xe14: 15, 0xe34: 41, 0xe38: 0x8000,
                              0xe44: 4, 0x480: 0x40000780, 0xa80: 24000000 >> 10,
                              0xa84: 0, 0xa88: 28000000 >> 10, 0xa8c: 0})
    return tuple(dict(header)[a] for a in (0x404, 0x408))


def hooks(raw, build, image, groups):
    _, table, _, _ = cap.SITES[build]
    row = struct.unpack_from('<HHIIIHHIII', image, table+14*32-0x10020000)
    require(row == (1920, 1080, 30000, 1001, 0, 3, 15, 28000000, 24000000, 0), 'changed row')
    calls = defaultdict(list)
    for j, s in enumerate(raw):
        if s.startswith('FC '):
            fields = s.split()
            tag = fields[2]
            if tag in ('preset46', 'setup46', 'ctor46', 'builder46', 'config46', 'store46'):
                require(fields[1] == '1' and len(fields) == 18, 'foreign constructor')
                calls[tag].append((j, [int(x, 16) for x in fields[3:]]))
    (setup, _), = calls['setup46']
    (ctor, args), = calls['ctor46']
    (config, _), = calls['config46']
    builders = calls['builder46']
    stores = calls['store46']
    require(len(builders) == groups and len(stores) > 158 and
            setup < ctor < builders[0][0] < builders[1][0] < config < builders[2][0]
            and args[:4] == [15, 2, 1920, 1080] and args[7] == row[7] >> 10 and args[12] == row[8] >> 10
            and all(r[:3] == [3110400, 1920, 3] for _, r in builders),
            'foreign setup, constructor or refill')
    presets = calls['preset46']
    require(any(j < setup for j, _ in presets) and
            all(r[1:3] == [table+14*32, 32] for _, r in presets), 'foreign ROM preset')
    r, = [v for j, v in stores if v[0] == 0x4b8]
    require(r[1] == r[4]+0x190 and r[14] == (0x104d9d3b if build == 'C1.70' else 0x104d644b),
            'foreign working pointer')
    return len(presets)


def residents(banks, entries, writes, reads, nals, end):
    """A slot number or address alone is not a generation."""
    order = [p for bank in banks for p in bank]
    owners = {p['q']: p for p in entries.values()}
    require(len(owners) == len(entries), 'duplicate owner')
    leases = inputs.lifetime(banks, end, writes, reads)
    result = []
    for pos, cmd in enumerate(order):
        q = cmd['enqueue']
        e = owners[q]
        pair = tuple(int(v, 16) for v in cmd['pair'])
        require(e['enqueue'] < cmd['program_ns'][0] and tuple(e['pair']) == pair
                and e['ordinal'] >= q and e['frame'] and e['descriptor'], 'different enqueue')
        ack = cmd['bank_ack_ns']
        turn = [v for v in leases if (v['group'], v['slot']) == (cmd['group'], cmd['slot'])]
        use = [v for v in turn if v['actual_samples']]
        expected = [pos+1] if pos in reads else []
        require([s for v in use for s in v['actual_samples']] == expected and
                bool(ack) == (pos < len(nals)) and (not ack or
                cmd['program_ns'][1] < nals[pos][0] < ack <= turn[-1]['until_ns']),
                'unknown, overwritten or late resident')
        result.append(dict(group=cmd['group'], slot=cmd['slot'], q=q, frame=e['frame'],
                           ordinal=e['ordinal'], descriptor=e['descriptor'], pair=pair, ack=ack,
                           generations=[(v['start_ns'], v['until_ns'], v['dev']) for v in turn],
                           actual=expected))
    return result


def diagnostic(aux, lines, frames, nals, reads, writes):
    """Taps are not reads. Retain all negatives, including an actually read blank."""
    taps, loads = session.media.trace(lines, nals, False)
    require(set(loads) == set(reads) and set(aux.glob('input-*.bin')) ==
            {aux/f'input-{i}.bin' for i in range(len(nals))}, 'incomplete probes')
    result = []
    for i, frame in enumerate(frames):
        tap = taps[i]
        picked = frame['positions'][i % 6]
        data = (aux/f'input-{i}.bin').read_bytes()
        require(len(data) == inputs.SIZE*3//2 and sha256(data).hexdigest() == tap[-1]
                and tap[3:6] == [str(picked['slot']), *picked['pair']], 'wrong DI')
        if i not in reads:
            continue
        r = reads[i]
        planes = [sha256(chunk).hexdigest() for chunk in (data[:inputs.SIZE], data[inputs.SIZE:])]
        require(planes == r['planes'] and r['writer'] == picked['writer']
                and loads[i] == ['PX', str(nals[i][0]//10**6), 'read', str(i), *tap[3:6],
                                 '0', '0', *planes], 'different IDR')
        if r['writer'] is None:
            require(not any(data) and picked['state'] == 'no_observed_w1'
                    and r['generation'] is None, 'unknown nonblank or aliased IDR')
            status = 'FAIL:no_w1'
        else:
            w = writes[r['writer']]
            require(w['planes'] == planes and w['pair'] == r['pair'] and w['time'] < r['time'],
                    'different W1 at IDR')
            status = w['status']
        result.append(dict(sample=i+1, marker=r['generation'], status=status,
                           next_overlap=picked['next_overlap_ns']))
    return result


def normalized(arm):
    """Normalize role, never pixel provenance. The corresponding raw object stays in owners."""
    out, word = [], 0
    for kind, a, v, width, pc in arm['transactions']:
        if kind != 'W':
            continue
        if a == 0x43c:
            owner = arm['owners'][word//2]
            g, j = divmod(word//2, 3)
            slot = (g % 2)*32+4*j
            rank = 3*g+(3, 1, 2)[j]
            require((owner['group'], owner['slot'], owner['q']) == (g, slot, rank)
                    and owner['pair'][word % 2] == v and out[-1][:2] == (0x438, slot+word % 2),
                    'not this owner or plane')
            v = (g, slot, rank, owner['ordinal'], word % 2)
            word += 1
        out.append((a, v, width, pc))
    require(word == 2*len(arm['owners']), 'unexplained input')
    return out


def compare(left, right):
    """One finding per stream. Do not mask output pointers or unknown fields."""
    def delta(a, b):
        diffs = [(i+1, x, y) for i, (x, y) in enumerate(zip(a, b)) if x != y]
        return dict(lengths=[len(a), len(b)], common_differences=len(diffs),
                    first=diffs[0] if diffs else None, tail=abs(len(a)-len(b)))

    require(left['build'] == right['build'] and left['boot'] != right['boot'] and
            [left['choice'], right['choice']] == ['On', 'Off'], 'foreign or identical run')
    results = {}
    for kind in ('W', 'R'):
        a, b = ([v for v in arm['transactions'] if v[0] == kind] for arm in (left, right))
        results[kind] = delta(a, b)
    results['contract'] = delta(normalized(left), normalized(right))
    results['bus'] = delta(left['transactions'], right['transactions'])
    for key in ('queue', 'bindings', 'syncs', 'vcl'):
        results[key] = delta(left[key], right[key])
    return results


def archive(path, boot, every):
    """Project a verified earlier single REC; no CPU MMIO stream is imputed."""
    digest = sha256()
    rows = []
    with (path/'points.log').open('rb') as f:
        for line in f:
            digest.update(line)
            if line.startswith((b'Case: ', b'OW ', b'TP ', b'VF ', b'PX ', b'DI ', b'{"arm"')):
                rows.append(line.decode().rstrip())
    cfg = json.loads((path/'fixture.json').read_text())
    build = cfg['build']
    require(digest.hexdigest() == boot and json.loads(rows[-1]) == cfg and
            session.phase.host_status(cfg) == 'PASS', 'foreign boot')
    event = path/'events.jsonl'
    require(session.phase.digest(event) == cfg['final'][event.name], 'foreign queue')
    lines = rows[rows.index('Case: '+build+' record'):]
    log = [json.loads(v) for v in event.read_text().splitlines()]
    nals = [(int(r[1]), r[-1]) for r in map(str.split, lines) if r[0] == 'VF' and r[2] == 'nal']
    taps, loads = session.media.trace(lines, nals, every)
    banks, end = inputs.batches(lines, build, log, nals, True)
    commands = [(r[2], *map(int, r[3:5] if r[2] == 'arm' else r[3:])) for r in map(str.split, lines)
                if (r[0] == 'TP' and r[2] in ('slot', 'arm')) or r[0] == 'OW']
    return dict(binary=cfg['binary'], inputs=cfg['initial'], build=build, arms=commands,
                groups=len(banks), end=end, taps=len(taps), px=len(loads), every=every)


def contrast(stock, modified):
    require(all(stock[k] == modified[k] for k in ('binary', 'inputs', 'every', 'build')),
            'not the same preset fixture or encoder')
    left, right = stock['arms'], modified['arms']
    diff = [(k+1, a, b) for k, (a, b) in enumerate(zip(left, right)) if a != b]
    return dict(lengths=[len(left), len(right)], differences=len(diff), first=diff[:1],
                groups=[stock['groups'], modified['groups']], every=stock['every'],
                px=[stock['px'], modified['px']], taps=[stock['taps'], modified['taps']])


def prefix(path):
    """Reduced observation vs the earlier more heavily instrumented first take."""
    digest = sha256()
    count = 0
    with (path/'points.log').open('rb') as stream:
        for line in stream:
            if line.startswith(b'PANEL45 41500 '):
                return count, digest.hexdigest(), session.phase.digest(path/'DSC_0001.MOV')
            if line.startswith((b'TP ', b'OW ', b'VF ', b'DI ', b'PX ', b'PANEL45 ', b'expeed6.keys:',
                                b'MC40 ', b'FW43 ', b'SC35 ')):
                count += 1
                digest.update(line)
    raise ValueError('missing end of first clip')


def paired(folder, master_path, seal):
    """Report a single cold first take, never borrowing tags from another clip."""
    from check_nikon_avc46_layout import observe
    from check_nikon_avc46_tags import first_take
    image = master_path.read_bytes()
    name = folder.name
    require(name[:3] in ('170', '162'), 'unknown lane')
    choice = name[3:]
    enabled = choice == 'On'
    i = int(name.startswith('162'))
    raw = []
    with patch.object(session.mod, 'CHOICE', menu.menu.CHOICE):
        cfg, lines, rows, events, trace, _ = session.boot(
            folder, name, image, 'M0', False, seal, observer=raw, menu=True, paired=choice)
    build = cfg['build']
    recipe, times, end = runner.schedule(choice)
    menu.keys(lines, recipe)
    module, size = menu.MODULE[build]
    require([s for s in lines if s.startswith('INIT45 ')] ==
            [f"INIT45 {name[:3]} {module} {size}"] and not any(
                s.startswith(('PANEL45 error', 'DR42 ', 'SW45 ')) for s in lines), 'wrong guest')
    require([s for s in lines if s.startswith('  VTIME-AT ')] ==
            [f'  VTIME-AT {t:g}' for t in (10, 21, 22, *times, end)], 'different barriers')
    marks = {int(s.split()[1]): j for j, s in enumerate(lines) if s.startswith('PANEL45 ')}
    require(not any(s.startswith(('FW43 0 ', 'FW43 1 ', 'MC40 factory '))
                    for s in lines[marks[30300]:marks[30900]]), 'ambiguous OK')
    factories, execution = session.execution(lines, i, 'M0', enabled,
                                             transition=marks[30900] if enabled else None)
    times = session.single(lines, rows, events, trace, cfg, i, menu=True)
    reg = session.registration(lines, rows, build, times, factories)
    jobs, writes, reads, nals = session.fidelity.traffic(lines, False, long_session=True, unbound=[])
    session.audit.stable_inputs(lines, writes, reads)
    # No extra CPU matrix watch in the reduced pair. Check complete
    # consumed register snapshots, not the identity of their writer.
    profile = 'nlog' if enabled else 'off'
    positions = [j for j, s in enumerate(lines) if s.startswith('LC fe ')]
    aux = folder/'aux'
    require(len(positions) == len(jobs) and {p.name for p in aux.glob('regs-*.bin')} ==
            {f"regs-{j['raw']}.bin" for j in jobs.values()}, 'unpaired registers')
    sensors = []
    for pos, job in zip(positions, jobs.values()):
        g = job['raw']
        regs = (aux/f'regs-{g}.bin').read_bytes()
        require(job['pitch'] == 2016 and sha256(regs).hexdigest() == job['registers'],
                'foreign W8 or register snapshot')
        sample = session.color.render(lines[pos:pos+3], job, g)
        status, values = session.cc.fingerprint(regs, image, build, profile)
        session.full(status, profile, values)
        session.cc.sensor_change(sensors, g, job['time'], times['start'], sample, values)
    banks, terminal = inputs.batches(lines, build, events, nals, True)
    entries = inlet(lines, events, rows, build, i, end_ns=menu.media.guard_limit(rows))
    builders, races, initial = menu.owner.bind_builders(lines, entries, i)
    require(not any(any(group) for group in initial) and len(builders) == len(banks), 'foreign banks')
    for g, ((_, bank, ordered), slots) in enumerate(zip(builders, banks)):
        require(bank == g % 2 and [v['q'] for v in ordered] == [s['enqueue'] for s in slots],
                'descriptor and live bank differ')
    turns = residents(banks, entries, writes, reads, nals, terminal)
    frames = inputs.reconstruct(banks, writes, reads, nals)
    observations = diagnostic(folder/'aux', lines, frames, nals, reads, writes)
    presets = hooks(raw, build, image, len(banks))
    tx = bus(raw, (0x1051f25c, 0x1051b900)[i])
    closing = session.prod.life.close_times(lines, build, times['stop'])
    path = folder/'DSC_0001.MOV'
    data = path.read_bytes()
    video = menu.media.mov.inspect_structure(data)['video']
    count = video['sample_count']
    require(count == len(nals) and nals[-1][0] < terminal < closing['fs_close']
            and times['key'] <= times['stop'] < terminal, 'incomplete publication')
    timeline = session.media.publication(data, video, reads, nals, False)
    for r in observations:
        r['shown'] = sum(t['presented'] and t['source_read'] == r['sample'] for t in timeline)
        r['directly_shown'] = timeline[r['sample']-1]['presented']
    offset = sum(row['size'] for row in video['samples'])+len(reads)*24
    effects(raw, count)
    setup = prove_protocol(tx, banks, count, offset)
    # Pin all 175 transactions, including unknown words, after parsing.
    # This is a regression guard, not a substitute for observing the bus.
    signature = sha256(json.dumps([r[:4] for r in tx[:175]]).encode()).hexdigest()
    require(signature == ('6a3fdc2af75f404be1ed06e17b5b2b8711f2e72a60544cc2f2b0ea319b0ab62d',
                          '8ac1d45fa1dad120ff8b5bb7181d1c3b308f01a8b0855a69bd80b4759a6a9e48')[i],
            'changed startup stream')
    geometry = observe(raw, events, image, build, setup)
    materials = first_take(folder, master_path, seal, choice)
    return dict(build=build, choice=choice, boot=seal, times=times, reg=reg, closing=closing,
                execution=execution, presets=presets, profile=profile, jobs=len(jobs),
                sensors=sensors, transactions=tx, offset=offset, geometry=geometry,
                owners=turns, bindings=[[e[k] for k in ('group', 'slot', 'q', 'frame', 'ordinal',
                                'descriptor', 'pair')] for e in turns],
                queue=[[e['q'], e['ordinal'], e['frame'], e['descriptor'], e['pair']]
                       for e in entries.values()], interleavings=races, w1=len(writes),
                develops=[(n, j['raw'], j['time'], j['hashes'][0]) for n, j in jobs.items()],
                w1_log=[(w['time'], w['develop'], w['pair'], w['status']) for w in writes],
                reads=reads, observed=observations, terminal=terminal, syncs=[t for t, _ in nals], vcl=[h for _, h in nals],
                movie=cfg['final'][path.name], metadata=materials['clip']['metadata'],
                file={k: v for k, v in materials['clip'].items() if k != 'metadata'})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('master', type=Path)
    parser.add_argument('on', type=Path)
    parser.add_argument('off', type=Path)
    parser.add_argument('--boots', required=True, nargs=2)
    args = parser.parse_args()
    on, off = (paired(root, args.master, seal) for root, seal in zip((args.on, args.off), args.boots))
    print(json.dumps(dict(on=on, off=off, comparison=compare(on, off)), sort_keys=True))
