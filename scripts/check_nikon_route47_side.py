"""Bounded Nikon job-9 SIDE routing and independent historical model controls."""
import argparse
from hashlib import sha256
import gzip
import json
from pathlib import Path

import numpy as np
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R6 as R6, UC_ARM_REG_R8 as R8

from analyze_frame_producer import ARG, BUILDS, CFG, CTX, JOB, OBJ, POOL, Trace
from avc_producer_config import STREAM
from check_nikon_cold import require
from check_nikon_job_route import BUILDER
from check_nikon_direct import no_link
from check_nikon_direct_color import fingerprint
from check_nikon_fidelity import envelope, traffic
from check_nikon_lifecycle import bind
from check_nikon_live_color import render
from check_nikon_iip_nibble import check as verify_ports
from check_nikon_lineage import EVENT, SEAL, STORE, sealed
from check_nikon_w1_route import BATCH, SITES as W1
from check_nikon_w8_transition import correlate_stops
from compare_hdmi_card import SITES, set_depth_state
from trace_card_format import assign_channels, write_terminal
from trace_mipu_wait import LR, PC, R0, R1, R2, R3, R4, R5, R7, ensure_page, registers, word


SIDE_COPY = {'C1.70': 0x102cd758, 'C1.62': 0x102cd3a4}


class StreamTrace(Trace):
    def memory_helper(self, cpu, address, size, unused):
        if address == self.s.clear and cpu.reg_read(R1) == 0x40:
            cpu.mem_write(cpu.reg_read(R0), bytes(0x40))
            cpu.reg_write(PC, cpu.reg_read(LR))
        elif address == self.s.copy and cpu.reg_read(R2) in (20, 24):
            dst, src, count = registers(cpu, R0, R1, R2)
            cpu.mem_write(dst, bytes(cpu.mem_read(src, count)))
            cpu.reg_write(PC, cpu.reg_read(LR))
        else:
            super().memory_helper(cpu, address, size, unused)


def post_side(t, build, nodes, count, entry, port):
    """Same scalar lock/resource stubs as trace_card_branches, here on job 9."""
    parser = SITES[build].port_parser
    writer = t.s.channel_writer+0x274
    for addr in t.unpack(writer+0x262, '2I'):
        ensure_page(t, addr)

    def service(cpu, address, size, unused):
        require(size == 4, 'wrong call site')
        cpu.reg_write(R0, 0)
        cpu.reg_write(PC, (address+4) | 1)

    for address in (parser+0x126, parser+0x134, parser+0x140, writer+0xe, writer+0x1c, writer+0x22):
        t.cpu.hook_add(UC_HOOK_CODE, service, begin=address, end=address)
    t.put(ARG, 'BBB', count, (entry-nodes)//16, 0)
    t.run(parser, nodes, ARG)
    bank, callback = t.unpack(word(t, writer+0x25a)+8*0x36, '2I')
    require(bank == 0x201009e0 and callback == writer | 1, 'wrong unit')
    t.put(bank+0x10, 'II', 0, 0xffffffff)
    t.put(ARG+0x40, 'IB', entry, 1)
    t.run(t.s.port_dispatch, 0, ARG+0x40)
    require(t.unpack(bank+0x10, 'II') == (port, 0), 'wrong command pointer')


def replay(image, build, flags, depth, log, *, inhibit=0, busy=(), startup=False):
    """Inputs at the selector seam, never a modification of a live guest."""
    t = StreamTrace(image, BUILDS[build][1])
    s = SITES[build]
    t.construct(1, False, 1)
    card = ARG+0x600
    t.cpu.mem_write(card, bytes(t.cpu.mem_read(OBJ, 0x68)))
    t.cpu.mem_write(CFG, bytes(0x500))
    t.put(CFG, 'BB', 1, 0)
    t.put(CFG+0xac, 'I', flags)
    t.put(CFG+0xd8, 'h', 1080)
    t.put(CFG+0xec, '4H', 0, 0, 1920, 1080)
    set_depth_state(t, s, depth, log, 0)
    t.put(CFG+0x4d4, '5B', 0, 1, 5, 4, 1)
    t.put(CFG+0x2795, 'B', inhibit)
    dispatcher, other = t.unpack(s.mode_selector-0x108, '2I')
    ensure_page(t, dispatcher)
    ensure_page(t, other-0x38)
    t.put(dispatcher+0x12, 'B', 1)
    t.run(s.mode_selector, CFG)
    mode = t.cpu.reg_read(R0)
    t.run(s.job_selector, mode)
    require(t.cpu.reg_read(R0) == 9, 'wrong job')
    t.put(CTX+0x144, 'I', CFG)
    t.put(CTX+0xd, 'B', mode)
    t.put(CTX+0x30, 'I', 1)
    t.run(s.job_selector+0x12c, stop=s.job_selector+0x234, regs=((R4, JOB), (R5, CTX), (R6, 0)))
    t.run(s.job_selector+0x282, stop=s.job_selector+0x35e, regs=(
        (R3, 1), (R4, JOB), (R5, CTX), (R6, 0), (R7, ARG+0x300), (R8, int(startup))))
    t.put(OBJ+4, 'I', POOL)
    t.put(POOL, 'I', 0x60000000)
    t.run(s.input_surface, OBJ, CFG, 0x1a)
    t.cpu.mem_write(JOB+0x18, bytes(t.cpu.mem_read(OBJ, 0x68)))
    t.put(JOB+4, 'I', 4)
    t.put(JOB+0x738, '4I', *([card]*4))

    # Use the stock loop's address calculation, then substitute synthetic
    # allocations and staging for the asynchronous pool service at its BL.
    batch, publish = BATCH[build]
    ys = []
    for i in range(4):
        t.run(batch+0xbc, stop=batch+0xd2, regs=((R5, JOB+4), (R6, CTX), (R7, i)))
        cfg, pool, record = registers(t.cpu, R0, R1, R2)
        require((cfg, pool, record) == (CFG, word(t, batch+0x414), JOB+0x3f8+0x68*i), 'wrong array')
        t.put(POOL, 'I', 0x58000001+0x700000*i)
        t.run(s.surface, OBJ, cfg)
        t.run(SIDE_COPY[build], OBJ, record)
        require(t.cpu.mem_read(record, 0x68) == t.cpu.mem_read(OBJ, 0x68), 'wrong descriptor copy')
        y, c = t.unpack(record+0x2c, '2I')
        require(c-y == 0x33b900 and y == 0x58000200+0x700000*i, 'wrong plane separation')
        ys.append(y)

    # Same tile/workspace fixtures as check_nikon_route_scope; no media.
    tile = ARG+0x1000
    t.put(JOB+0x788, 'I', tile)
    t.put(tile, 'I', tile+0x200)
    t.put(tile+0x144, 'II', 16, 9)
    t.put(tile+0x204, 'I', tile+0x280)
    t.put(tile+0x280, 'I', tile+0x300)
    t.put(tile+0x320, 'H', 0x0707)
    t.put(JOB+0x7e8, 'I', CTX)
    base = word(t, s.job_dispatch+0xe0)
    for i in range(3):
        ensure_page(t, base+i*4096)
    builder = BUILDER[build]
    init, stream = STREAM[build][-2:]
    ensure_page(t, word(t, init+0x3c6))
    t.run(init, 9, JOB, 0, stop=builder)
    args = registers(t.cpu, R0, R1, R2)
    require(args == (JOB, stream+0x88, stream+0x48), 'wrong job base')
    t.run(builder, *args)
    nodes, count = t.unpack(args[1], 'IB')
    require(count == 20 and nodes == word(t, publish+0x1f8), 'wrong table')
    channels = assign_channels(t, build, nodes, count, busy=busy)
    entries = {t.unpack(n+2, 'B')[0]: n for n in range(nodes, nodes+16*count, 16)}
    port = word(t, entries[14]+12)
    out = write_terminal(t, entries[17])
    channel = channels[17]
    shadow = base + 9*472 + 0x94
    t.run(publish, 9, 1, 0, JOB, stop=publish+0x25c)
    wide = flags == 5 and not depth
    enable = (startup or flags == 5) and not inhibit
    pitch = 2880 if wide else 1920
    limit = 4095 if wide else 255
    require(mode == (21 if wide and log else 11 if wide else 10)
            and word(t, JOB+0x7cc) == wide and word(t, JOB+0x7f4) == enable, 'unexpected selectors')
    require((channels[1], channels[7], channels[14], channel) == (8, 1, 0x36, 3 if busy else 2)
            and t.unpack(entries[14]+7, 'B') == (17,), 'wrong route')
    require(word(t, word(t, entries[5]+12)+0x34) == (2048 if wide else 128), 'wrong midpoint')
    post_side(t, build, nodes, count, entries[14], port)
    require(word(t, port+0xc) & 15 == channel, 'wrong parsed channel')
    require((word(t, port+0x1c) & 0x300) == (0 if enable else 0x200)
            and word(t, port+0x58) == word(t, port+0x60) == limit
            and not (word(t, port+0x68) & 0xf0), 'wrong side control')
    require(out[0] == (0x09010001 if wide else 0x09000201) and out[4:6] == (pitch, pitch)
            and out[8:11] == (0x4380780, 0, 0x33b900), 'wrong terminal')
    require(word(t, shadow+0x100+4*channel) == 1, 'no shadow')
    for bank in (0, 1):
        table = 0x20102200 + bank*0x100
        expected = [table+i*64+4*channel for i in range(4)]
        require(not any(word(t, a) for a in expected), 'table already populated')
        t.run(W1[build][0]-0x20, 0, bank, shadow)
        require([word(t, a) for a in expected] == ys, 'wrong side table')
    return dict(flags=flags, depth=depth, log=log, inhibit=inhibit, busy=busy, mode=mode,
                startup=startup, side=channel, port=hex(port), pitch=pitch, enable=enable, limit=limit)


def verify_rows(rows, window, pitch, dev, turn):
    """Match both actual half-open planes, not just a plausible envelope."""
    require(len(rows) == 1620 and np.all(rows['kind'] == STORE+window)
            and np.all(rows['ns'] == rows['ns'][0]) and np.all(rows['size'] == 1920)
            and np.all(rows['dev'] == dev) and np.all(rows['turn'] == turn), 'wrong store identity')
    y = int(rows[0]['addr'])
    c = int(rows[1080]['addr'])
    require(c-y == 0x33b900 and np.array_equal(rows['addr'][:1080], y+pitch*np.arange(1080))
            and np.array_equal(rows['addr'][1080:], c+pitch*np.arange(540)), 'wrong store runs')
    return y, c


def archive(root, build, observer, tags):
    cfg, folder, lines = envelope(root/'replay', root.with_suffix('.log'))
    require(cfg['build'] == build and cfg['observer'] == observer and cfg['arm'] == 'late'
            and cfg['settings'] == [[0xc01, 1], [0xc02, 4], [0xc1e, 1], [0xc1f, 0],
                                    [0x126d, 0], [0x126e, 0], [0x12a4, 0]], 'wrong control')
    ddc = [json.loads(row) for row in (folder/'ddc.jsonl').read_text().splitlines()]
    return lines, correlate_stops(lines, ddc, cfg['sites'], tags)


def live_control(root, build):
    lines, timeline = archive(root, build, 'rec', ('key', 'accepted'))
    key, start = timeline
    require(key['tag'] == 'key' and start['tag'] == 'accepted'
            and start['state']['sink'] == 1, 'wrong REC order')
    ns, = [int(r[1]) for r in map(str.split, lines) if r[:1] == ['VF']
           and r[2:] == ['eval', '55', '58', 'edb82c00', '1']]
    require(ns < key['time_ns'] < start['time_ns'], 'not before REC')
    ms = ns//1000000
    paths = [s.split()[4:] for s in lines if s.startswith(f'PX {ms} path 55 ')]
    require([r[0] for r in paths] == ['3', '1', '2', '4']
            and paths[1] == '1 8e359000 8e558e00 1920 1080 1920 1920'.split()
            and paths[2] == '2 ec3fc800 ec738100 1920 1080 2880 2880'.split(),
            'wrong co-scheduled windows')
    for line in ('JR run 58 55 3 ed0eac00 0 0 w3<31<2a<(10000000)14<3d<2d<(10000000)w8',
                 'JR run 58 55 2 ec3fc800 0 0 w2<36<29<(10000000)14*',
                 'JR run 58 55 4 cff54400 0 0 w4<37<2b<(10000000)14*'):
        require(lines.count(line) == 1, 'wrong evaluator')
    bus, = [s for s in lines if s.startswith('BY mem 55 58 edb82c00 ')]
    require(bus.endswith(' w1<35<48<2d*') and
            any(s.startswith(f'PX {ms} w1 55 8 edb82c00 8e359000 8e558e00 0 0 2073600 1036800 ')
                for s in lines), 'wrong W1')
    seals = [(int(r[2]), int(r[3]), r[4]) for r in map(str.split, lines)
             if r[:2] == ['JR', 'seal'] and int(r[2]) <= 73]
    require([r[0] for r in seals] == [50, 58, 73], 'missing cumulative seal after W2')
    data = sealed(root, seals)
    rows = data[seals[1][1]:]
    plane = rows[(rows['ns'] == ns) & (rows['kind'] == STORE+2)]
    require(verify_rows(plane, 2, 2880, 58, 55) == (0xec3fc800, 0xec738100), 'wrong W2')
    return dict(preview_ns=ns, accepted_ns=start['time_ns'], active_bytes=int(plane['size'].sum()))


def restart_control(root, build):
    lines, timeline = archive(root, build, 'layout', ('pool', 'w8_gate', 'accepted', 'finished'))
    start, stop = (r['time_ns'] for r in timeline if r['tag'] in ('accepted', 'finished'))
    epochs = [(r['state']['mode'], r['time_ns']) for r in timeline
              if r['tag'] == 'pool' and r['state']['mode'] in (10, 11)]
    require([m for m, ns in epochs] == [10, 11] and epochs[0][1] < start < stop < epochs[1][1],
            'missing FHD epochs')
    gates = [(r['time_ns'], r['state']['flags']) for r in timeline
             if r['tag'] == 'w8_gate' and r['state']['video'] == [4, 1, 4]
             and r['state']['path'] == r['state']['depth'] == 0]
    paths = [(int(r[1]), int(r[3]), int(r[9])) for r in map(str.split, lines)
             if r[:1] == ['PX'] and r[2] == 'path' and r[4] == '2'
             and r[7:9] == ['1920', '1080'] and r[9] == r[10]]
    wide = next(ms for ms, _, pitch in paths if pitch == 2880)
    require(any(start < ns < stop and flags == 1 for ns, flags in gates)
            and any(epochs[1][1] <= ns < wide*10**6 and flags == 5 for ns, flags in gates)
            and any(start < ms*10**6 < stop and pitch == 1920 for ms, _, pitch in paths)
            and all(pitch == (1920 if ms < wide else 2880) for ms, _, pitch in paths)
            and (wide, 1, 2880) in paths, 'wrong restart or width')
    return dict(start_ns=start, stop_ns=stop, wide_ms=wide)


def read_stores(root, seals=None):
    """Memory bound independent of all the non-store W8 read callbacks."""
    manifest = json.loads((root/'auxiliary.json').read_text())
    path, = [root/(name+'.gz') for name, (size, _) in manifest.items()
             if name.startswith('rows-') and size > 100_000_000]
    digest, total, hits = sha256(), 0, []
    matched = []
    with gzip.open(path, 'rb') as f:
        for buf in iter(lambda: f.read(1 << 20), b''):
            rows = np.frombuffer(buf, dtype=EVENT)
            offset = 0
            if seals is not None:
                for index in np.flatnonzero(rows['kind'] == SEAL):
                    end = (int(index)+1)*EVENT.itemsize
                    digest.update(buf[offset:end])
                    matched.append((int(rows[index]['dev']), (total+end)//EVENT.itemsize, digest.hexdigest()))
                    offset = end
            digest.update(buf[offset:])
            total += len(buf)
            hits.append(rows[rows['kind'] >= STORE])
    require([total, digest.hexdigest()] == manifest[path.stem], 'changed row journal')
    require(seals is None or matched == seals, 'foreign or incomplete cumulative row seals')
    data = np.concatenate(hits)
    require(np.all(data['ns'][1:] >= data['ns'][:-1]) and np.all(data['size'] > 0)
            and np.all(data['addr']+data['size'] <= 2**32), 'invalid row stream')
    return data


def first_hit(stores, at, lo, size):
    """Given the last own row index, test each later write, including partial overlaps."""
    following = stores[at+1:]
    addr = following['addr']
    hits = np.flatnonzero((addr < lo+size) & (addr+following['size'] > lo))
    if not len(hits):
        return None
    row = following[hits[0]]
    return dict(order=int(hits[0])+at+1, ns=int(row['ns']), owner=int(row['kind'])-STORE,
                turn=int(row['turn']), dev=int(row['dev']), addr=hex(int(row['addr'])))


def census(stores, start, stop, developers, *, all_rows=False):
    """Only writes in the journal aperture. Absence of other CPU/DMA writes is not tested."""
    selected = np.flatnonzero((stores['kind'] == STORE+2) & (stores['turn'] > 0))
    indices = np.flatnonzero(np.diff(stores['ns'][selected]) != 0)+1
    frames = {}
    counts = [0, 0, 0]
    for group in np.split(selected, indices):
        rows = stores[group]
        t, dev, turn = (int(rows[0][field]) for field in ('ns', 'dev', 'turn'))
        require(turn not in frames and group[-1]-group[0] == 1619
                and developers[dev][0] == turn and developers[dev][1] <= t, 'split or unrelated output')
        y, c = verify_rows(rows, 2, 1920, dev, turn)
        require(0xcf000000 <= y and c+1920*540 <= 0xf1000000, 'partially watched plane')
        phase = int(t >= start)+int(t >= stop)
        counts[phase] += 1
        frames[turn] = dict(time=t, end=int(group[-1]), phase=phase, y=hex(y), c=hex(c), dev=dev)
    pairs, same, lost = 0, [], [[], []]
    for turn, frame in frames.items():
        other = frames.get(turn+1)
        pair = frame['phase'] == 1 and other and other['phase'] == 1
        if not pair and not all_rows:
            continue
        pairs += int(bool(pair))
        if pair and frame['y'] == other['y']:
            same.append(turn)
        for i, (name, height) in enumerate((('y', 1080), ('c', 540))):
            hit = first_hit(stores, frame['end'], int(frame[name], 16), height*1920)
            frame[name+'_first'] = hit
            if pair and hit is not None and hit['order'] <= other['end']:
                lost[i].append(turn)
    for turn in (8, 9):
        require(frames[turn]['y'] == '0xeaa20000' and frames[turn]['c'] == '0xead5b900'
                and all(frames[turn][n+'_first'] for n in ('y', 'c')), 'missing selected pair')
    require(8 in same and 8 in lost[0] and 8 in lost[1] and 9 not in lost[0]+lost[1]
            and frames[10]['y'] == '0xeb097200', 'changed reuse controls')
    return dict(pre_rec_post=counts, consecutive=pairs, same=same, y_hit=lost[0], c_hit=lost[1],
                missing=sorted(set(v[0] for v in developers.values())-frames.keys()),
                detail=frames if all_rows else {k: frames[k] for k in (8, 9, 10)})


def historical(parent, build, name):
    """The stage-46 verified event index supplies time/FE labels, not the stores."""
    code = build.replace('C', '').replace('.', '')
    folder = parent/(code+name)
    case = json.loads((parent/(code+'.json')).read_text())[name.lower()]
    cfg = json.loads((folder/'fixture.json').read_text())
    require(case['build'] == cfg['build'] == build and cfg['master'] == BUILDS[build][0]
            and case['boot'] == (folder/'boot.sha').read_text().split()[0]
            and case['profile'] == ('nlog' if name == 'On' else 'off'), 'foreign run')
    trace = [json.loads(s) for s in (folder/'ddc.jsonl').read_text().splitlines()]
    edges = [r for r in trace if r[0] in ('accepted', 'finished')]
    require([r[0] for r in edges] == ['accepted', 'finished'] and all(
        r[2]['0x16a5'] == 1 and not r[2]['sink'] and r[2]['snapshot_tone'] == [1, 0, 0]
        for r in edges), 'unexpected external depth')
    times = case['times']
    developers = {dev: (fe, ns) for dev, fe, ns, _ in case['develops']}
    require(len(developers) == case['jobs'] == len(case['develops']), 'developer count')
    data = census(read_stores(folder/'aux'), times['start'], times['stop'], developers)
    for turn, row in data['detail'].items():
        matches = [(ns, code) for ns, dev, _, code in case['w1_log'] if dev == row['dev']]
        require(matches == [(row['time'], 'matched_scope')] and row['dev'] == turn+3,
                'no matching same-develop W1 on selected turn')
    return data


def gap_control(root, build):
    """Stream only the retained row journal; no full log or derived replay."""
    targets = {'C1.70': (46738076824, 47538878488), 'C1.62': (39020667976, 56328522360)}[build]
    data = read_stores(root)
    return [[ns, *verify_rows(data[(data['ns'] == ns) & (data['kind'] == STORE+3)], 3, 1920, 0, 0)] for ns in targets]


def slot_y(before, after, record, row):
    """Match the two register snapshots on either side of the indexed Y load."""
    require(before[:3] == [2, record-0x68*row, 4] and before[4:7] == [
        row+1, before[3]+64*row, record] and before[:6]+before[7:] == after[:6]+after[7:],
        'slot identity changed')
    return after[6]


def other_window(rows):
    for i, s in enumerate(rows):
        if not (s[1:3] == ['R47', 'take'] and s[4] == '1' and s[6] == '0'
                and s[8:10] == ['200087e0', '88000'] and s[14] == 'eaa20000'
                and rows[i+3][2:] == 'win 3 1 0 33b900 1920 1920 1920 1080'.split()):
            continue
        if rows[i+10][2:] != 'path 54 1 3 8 0 w3<36<29<(10000000)15<3e<2d<(10000000)w8'.split():
            continue
        for line in rows[i+12:i+16]:
            if line[1:3] == ['R47', 'take']:
                break
            if (line[1:4] == ['R47', 'run', s[3]] and line[4:16] ==
                    '54 3 0 eaa20000 ead5b900 1920 1080 1920 1920 1080 540 0'.split()
                    and line[16].startswith('w3<36<29<(10000000)15')):
                return int(s[3])
    raise ValueError('missing other-graph W3 control')


def failure_window(path, runs):
    require(not runs and path[5:10] in (['-1', '-1', '0', 'window', '2'],
                                        ['2', '-1', '0', 'window', '8']), 'false run')
    return int(path[9])


def pass_scope(folder, build, image, lines, manifest):
    """Use this launch's clock, FE mirrors and consumed registers, not the switch alone."""
    cfg = json.loads((folder/'fixture.json').read_text())
    require(cfg['build'] == build and cfg['case'] == 'record' and cfg['master'] ==
            BUILDS[build][0] == sha256(image).hexdigest() and json.loads(lines[-1]) == cfg,
            'foreign passive case')
    for name in ('fixture.json', 'events.jsonl', 'ddc.jsonl'):
        require(sha256((folder/name).read_bytes()).hexdigest() == manifest[name], 'foreign sidecar')
    events, ddc = ([json.loads(v) for v in (folder/name).read_text().splitlines()]
                   for name in ('events.jsonl', 'ddc.jsonl'))
    stops = bind(lines, ddc, cfg['sites'], cfg['cells'], [e for e in events if e[0] == 'key4'])
    no_link(lines, stops)
    start, stop = [s['t'] for s in stops if s['tag'] in ('accepted', 'finished')]
    require(start < stop and [s['tag'] for s in stops if s['tag'] in ('accepted', 'finished')] ==
            ['accepted', 'finished'] and all(s['snapshot_tone'] == [1, 0, 0] and s['0x16a5'] == 1
            for s in stops if s['tag'] in ('accepted', 'finished')), 'wrong REC phase')
    jobs, writes, _, _ = traffic(lines, False, long_session=True, unbound=[])
    profile = {'On': 'nlog', 'Off': 'off'}[folder.name[3:]]
    positions = [i for i, line in enumerate(lines) if line.startswith('LC fe ')]
    require(len(positions) == len(jobs), 'unbound FE parameters')
    for i, job in zip(positions, jobs.values()):
        g = job['raw']
        render(lines[i:i+3], job, g)
        regs = (folder/'aux'/f'regs-{g}.bin').read_bytes()
        require(sha256(regs).hexdigest() == job['registers'] and job['pitch'] == 2016, 'changed MIPU')
        status, values = fingerprint(regs, image, build, profile)
        require(status == profile and values['weights'] == (256, 0), 'profile not fully applied')
    # frame34 records mode, the CFG pointer, lane, depth/tone word and +4D8.
    refresh = [s['frame34'] for s in stops if s['tag'] == 'refresh' and s['frame34'][2] == 10]
    init, = [s for s in stops if s['tag'] == 'stream_init' and s['regs'][0] == 9]
    end, = [s for s in stops if s['tag'] == 'stream_end' and s['regs'][0] == 9 and s['t'] > init['t']]
    word = 0x10001 if profile == 'nlog' else 1
    require(refresh and refresh[0][1] == 1 and all(r[7:] == [1, word, 1] for r in refresh)
            and init['t'] < start < stop < end['t'], 'different mode, lane, depth or registration')
    registration = dict(init=init['t'], end=end['t'], job=init['regs'][1], first_cfg=refresh[0][6],
                        refresh=len(refresh), lane=1, depth_tone=hex(word))
    return start, stop, jobs, {w['develop']: w for w in writes}, profile, registration


def coverage(frame, following):
    """No observed hit is a lower bound only in this journal, never a global lease."""
    if not following:
        return ['BLOCKED', 'BLOCKED']
    return ['overwritten' if frame[key] and frame[key]['order'] <= following['end']
            else 'no_watched_hit' for key in ('y_first', 'c_first')]


def join_pair(row, w1, job, profile, observed):
    """W2 consumes the pass traced via W1; a matched address is not a matched FE."""
    t, turn, dev = row['ns'], row['turn'], row['dev']
    bus = w1['bus']
    require((w1['time'], bus['turn'], bus['develop'], bus['base'], job['raw']) ==
            (t, turn, dev, row['w8'], w1['raw_candidate']) and bus['cached'] == (row['cache'] == '14'),
            'different shared pass')
    current = w1['status'] == 'matched_scope'
    require(not current or (job['raw'] == w1['marker'] and sum(bus['bytes'][:7]) ==
                            bus['bytes'][0] == 5343106), 'inconsistent current FE')
    row.update(status=w1['status'], pass_fe=job['raw'], pass_profile=profile,
               pass_raw=job['address'], pass_sha256=job['hashes'][0], w8_bytes=bus['bytes'], marker=w1['marker'],
               source_fe=job['raw'] if current else None, source_profile=profile if current else None,
               rows='outside_aperture' if observed is None else 'complete')
    if observed is None:
        require(int(row['c'], 16)+1920*540 <= 0xcf000000, 'missing watched rows')
    else:
        require((t, dev, row['y'], row['c']) == tuple(observed[k] for k in ('time', 'dev', 'y', 'c')),
                'journal mismatch')
        row.update(last_y=observed['end']-540, last_c=observed['end'],
                   first_y=observed.get('y_first'), first_c=observed.get('c_first'))


def passive(folder, build, image):
    """Join FC, RU and modeled MMIO in one passive mode-10 launch only."""
    pool, callback, load, init, writer = {
        'C1.70': (0xc235e300, '102ce4a0', '102bf7a6', '102bcbd0', '103bf8d4'),
        'C1.62': (0xc235b6c0, '102ce0ec', '102bf3f2', '102bc81c', '103beb38'),
    }[build]
    manifest = {Path(p).name: h for h, p in (s.split(maxsplit=1) for s in
                (folder/'boot.sha').read_text().splitlines())}
    stream = (folder/'route.log').read_bytes()
    require(sha256(stream).hexdigest() == manifest['route.log'], 'changed route log')
    rows = [r.split() for r in stream.decode().splitlines()]
    banks = [i for i, s in enumerate(rows) if s[1] == 'FC' and s[3:5] == ['bank47', '9']]
    job = int(rows[banks[0]][7], 16)
    first = max(i for i, s in enumerate(rows[:banks[0]])
                if s[1] == 'FC' and s[3] == 'side47' and s[11] == '0')
    end = next(i for i in range(banks[-1]+1, len(rows)) if rows[i][1] == 'FC' and rows[i][3] == 'bank47')
    epoch = rows[first:end]
    lo, hi = int(epoch[0][0]), int(rows[end][0])
    digest, callbacks, loads, starts = sha256(), [], {}, []
    prefixes = (f'RU {callback} '.encode(), f'RU {load} '.encode(), f'DC36 {init} '.encode())
    lines, record, jr = [], False, {}
    with (folder/'points.log').open('rb') as f:
        for index, line in enumerate(f, 1):
            digest.update(line)
            if line.startswith(b'Case: ') and line.endswith(b' record\n'):
                require(not record and line.decode().strip() == f'Case: {build} record', 'wrong boot')
                record = True
            if record and line.startswith((b'LC fe ', b'PX ', b'VF ', b'TP ', b'BY ', b'JR ',
                                           b'LAB-HPD ', b'MC40 ', b'PR ', b'BR ', b'{"arm"')):
                lines.append(line.decode().strip())
                if line.startswith(b'JR run '):
                    jr[index] = lines[-1].split()
            if lo < index <= hi and line.startswith(prefixes):
                fields = line.decode().split()
                regs = [int(x, 16) for x in fields[2:]]
                if fields[1] == callback and regs[4] == pool:
                    callbacks.append((index, regs))
                if fields[1] == load and regs[0] == 2:
                    loads[index] = regs
                if fields[1] == init:
                    starts.append((index, regs[1:4]))
    require(digest.hexdigest() == manifest['points.log'], 'changed CPU log')
    start, stop, jobs, w1, profile, registration = pass_scope(folder, build, image, lines, manifest)
    seals = [(int(r[2]), int(r[3]), r[4]) for r in map(str.split, lines) if r[:2] == ['JR', 'seal']]
    require([d for d, _, _ in seals] == list(w1), 'unbound W1 seals')
    frames = census(read_stores(folder/'aux', seals), start, stop,
                    {dev: (job['raw'], job['time']) for dev, job in jobs.items()}, all_rows=True)['detail']
    pairs, phases = {}, {p: [0]*3 for p in ('takes', 'runs', 'rows', 'current', 'current_rows')}
    fc = [r for r in epoch if r[1] == 'FC']
    sides = [r for r in fc if r[3] == 'side47']
    desc = [r for r in fc if r[3] == 'desc47']
    slots = [r for r in fc if r[3:5] == ['slot47', '2']]
    depth = [r for r in fc if r[3] == 'depth47']
    ports = [r for r in fc if r[3] == 'port47']
    require(job == registration['job'] and int(sides[0][4], 16) == registration['first_cfg']
            and not any(r[3] in ('width47', 'range47', 'unit47') for r in fc)
            and len(sides) == len(slots) == len(callbacks) == len(loads) == 4*len(banks)
            and all(int(r[8], 16) == job and r[4] == '0' for r in depth+ports)
            and len(ports)+1 == len(depth) and [r[12] for r in depth] == ['1']+['0']*len(ports)
            and len(starts) == 1 and starts[0][1][0] == job
            and int(depth[0][0]) < starts[0][0] <= int(rows[banks[0]][0]), 'job registration')
    latest, publications, prior, ok, rejects, fresh, consumed = {}, [], [], [], {}, [], {}
    for i, s in enumerate(rows[:end]):
        if s[1:3] == ['R47', 'set'] and int(s[4], 16) in range(0x2208, 0x2400, 64):
            address, y = int(s[4], 16), int(s[6], 16)
            if i < first:
                latest[address] = (None, y, int(s[3]))
                continue
            j = len(publications)
            row, bank = j%4, rows[banks[j//4]]
            f, (n, cb), slot = sides[j], callbacks[j], slots[j]
            cfg, p, record = [int(x, 16) for x in f[4:7]]
            require((p, record, int(f[9], 16), int(f[11], 16)) ==
                    (pool, job+0x3f8+0x68*row, job+4, row)
                    and cb[2] == SIDE_COPY[build] | 1
                    and (cb[1], cb[4], cb[5], cb[6], cb[7]) == (record, p, record, cfg, p+0x70)
                    and int(f[0]) < n <= int(bank[0]) <= int(slot[0]) < int(s[0]), 'wrong callback')
            if any(int(f[0]) <= int(r[0]) < n and int(r[4], 16) == cb[0] and r[5] == f[4] for r in desc):
                fresh.append(j)
            cpu = rows[i+1]
            require(int(bank[7], 16) == job and int(bank[5]) == (j//4)%2
                    and address == 0x2208+(j%8)*64 and s[5] == '4'
                    and cpu[1:3] == ['R47', 'cpu'] and cpu[4:] == [writer, f'2010{address:x}', '4']
                    and y == slot_y([int(x, 16) for x in slot[4:]], loads[int(slot[0])+1], record, row),
                    'publication mismatch')
            publications.append(dict(ns=int(s[3]), obj=hex(cb[0]), y=hex(y), mmio=hex(0x20100000+address)))
            latest[address] = (j, y, int(s[3]))
        if i < first or s[1:3] != ['R47', 'take'] or s[4] != '0' or s[6] != '0':
            continue
        if s[8:10] != ['2001c7e0', '84000']:
            continue
        turn, address = int(s[5]), int(s[7], 16)+8
        j, y, published = latest[address]
        require(turn == len(consumed)+1 and address == 0x2208+((turn-1)%8)*64 and int(s[13], 16) == y
                and rows[i+2][2:] == 'win 2 1 0 33b900 1920 1920 1920 1080'.split(),
                'wrong table generation or width')
        consumed[turn] = j
        t, dev = int(s[3]), int(s[10])
        phase = int(t >= start)+int(t >= stop)
        phases['takes'][phase] += 1
        require(registration['init'] <= t < registration['end'] and published < t
                and (published < registration['init']) == (j is None), 'wrong publication epoch')
        if j is None:
            prior.append(turn)
        p = rows[i+11]
        require(p[1:4] == ['R47', 'path', '54'], 'wrong port')
        runs, upstream = [], []
        for v in rows[i+12:i+24]:
            if v[1:3] == ['R47', 'take']:
                break
            if v[1:4] == ['R47', 'run', s[3]]:
                if v[4] == '54':
                    witness = int(v[0])+1
                    runs.append(v[5:])
                elif v[4] in ('49', '53'):
                    upstream.append(v[-1])
        if p[4] == '0':
            rejects[turn] = failure_window(p, runs)
        else:
            require(p[4:] == '1 2 8 0 w2<36<29<(10000000)14<3d<2d<(10000000)w8'.split()
                    and len(runs) == 1 and runs[0][:-1] == ['2', '0', f'{y:x}', f'{y+0x33b900:x}',
                                                          *'1920 1080 1920 1920 1080 540 0'.split()],
                    'wrong window')
            cache = '14' if upstream == ['w3<31<2a<(10000000)14<3d<2d<(10000000)w8',
                                         'w1<35<48<2d*'] else '2d'
            require((cache == '14' or upstream == ['w1<35<48<2d<(10000000)w8'])
                    and runs[0][-1] == 'w2<36<29<(10000000)14'+('*' if cache == '14' else '<3d<2d*')
                    and jr[witness] == ['JR', 'run', str(dev), str(turn), '2', f'{y:x}', '0', '0', runs[0][-1]],
                    'unknown shared input or extra run')
            pair = dict(turn=turn, dev=dev, ns=t, phase=('before', 'rec', 'after')[phase], w8=s[19],
                        cache=cache, publication=j, published=published, table=hex(0x20100000+address),
                        y=hex(y), c=hex(y+0x33b900), next=['BLOCKED', 'BLOCKED'])
            join_pair(pair, w1[dev], jobs[dev], profile, frames.get(turn))
            if turn in frames:
                pair['next'] = coverage(frames[turn], frames.get(turn+1))
            for key, present in [('runs', True), ('rows', turn in frames),
                                 ('current', pair['source_fe']),
                                 ('current_rows', turn in frames and pair['source_fe'])]:
                phases[key][phase] += int(bool(present))
            pairs[turn] = pair
            ok.append(turn)
    require(len(publications) == len(sides) and
            [consumed[t] for t in (8, 9, 10)] == [7, 0, 1] and {8, 9, 10}.issubset(ok)
            and publications[7]['obj'] != publications[0]['obj']
            and publications[7]['y'] == publications[0]['y'] == '0xeaa20000', 'missing bank controls')
    require(prior == [5, 6, 7] and fresh == [0, 1, 2, 3] and set(frames) <= pairs.keys() and len(pairs) == sum(r[4] == '2' for r in jr.values())
            and all(pairs[k]['source_fe'] == k and pairs[k]['phase'] == 'rec' for k in (8, 9, 10)),
            'unbound rows or missing current REC controls')
    current = {t for t, pair in pairs.items() if pair['phase'] == 'rec' and pair['source_fe']
               and pair['rows'] == 'complete'}
    adjacent = sorted(t for t in current if t+1 in current)
    loss = [[t for t in adjacent if pairs[t]['next'][i] == 'overwritten'] for i in (0, 1)]
    require(loss == [[8, 18, 38, 58]]*2 and pairs[8]['pass_raw'] == pairs[9]['pass_raw']
            and [pairs[t]['w8'] for t in (8, 9)] == ['ef5a6a00', 'edb82c00']
            and pairs[9]['ns']-pairs[8]['ns'] == 33370000 and
            all(pairs[8]['first_'+k]['turn'] == 9 and pairs[9]['first_'+k]['turn'] == u
                for k, u in [('y', 13), ('c', 16)]), 'different reuse controls')
    return dict(phases=phases, pairs=pairs, publications=publications, start=start, stop=stop,
                registration=registration, port_hex='36', current_adjacent=adjacent, lost_y_c=loss,
                w3_pre_post=[other_window(rows[:first]), other_window(rows[end:])],
                job=hex(job), banks=len(banks), depth=len(depth), ports=len(ports), fresh=fresh,
                takes=len(consumed), runs=len(ok), previous_epoch=prior, rejects=rejects,
                examples={t: publications[consumed[t]] for t in [8, 9, 10, *rejects]
                          if consumed[t] is not None})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=BUILDS)
    parser.add_argument('master', type=Path)
    parser.add_argument('--live', type=Path, required=True)
    parser.add_argument('--layout', type=Path, required=True)
    parser.add_argument('--gap-aux', type=Path, required=True)
    parser.add_argument('--avc46', type=Path, required=True)
    parser.add_argument('--passive', type=Path, action='append', default=[])
    a = parser.parse_args()
    require(__debug__, 'run without -O')
    image = a.master.read_bytes()
    verify_ports(a.build, image)
    cases = [replay(image, a.build, *params)
             for params in ((1, 0, 0), (1, 0, 1), (5, 0, 0), (5, 1, 0), (5, 0, 1))]
    cases.append(replay(image, a.build, 1, 1, 0, startup=True))
    cases.append(replay(image, a.build, 5, 0, 1, inhibit=1))
    cases.append(replay(image, a.build, 5, 0, 1, busy=(2,)))
    print(json.dumps(dict(build=a.build, matrix=cases,
                          passive=[passive(path, a.build, image) for path in a.passive],
                          historical={n: historical(a.avc46, a.build, n) for n in ('On', 'Off')},
                          preview=live_control(a.live, a.build),
                          restart=restart_control(a.layout, a.build), gap=gap_control(a.gap_aux, a.build))))


if __name__ == '__main__':
    main()
