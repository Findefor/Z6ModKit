"""Separate a mode-10 factory frame from a running producer, using original offline records."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import check_nikon_decision_graph as graph
from check_nikon_display_frames import stop_input
import check_nikon_job_route as route
import check_nikon_reroute as audit
import check_nikon_routes as routes
import check_nikon_stream_cfg as cfg
import trace_nikon_decision as decision
from check_nikon_producer import one, pick, require, windows

CONTROLS = {
    '162X': '24e5bd717e0dfdf9f53055d6ebb7359b47bd63eb0bb97c569ddae16e8ff575a8',
    '162W': '37b2c9078cc1bfbaf5a83e9e9a4bad34215e5c552df7a750af80093d225d8bc4',
}
LOG = 0x10000
HISTORY = 0xc3c57040


def clipped(root, name):
    """Verify the complete log separately, keeping bounded instruction records in memory."""
    seal = CONTROLS[name] if name in CONTROLS else audit.BOOTS[name][0]
    lines, _, rows = audit.capture(root, 'C1.'+name[1:3], seal)
    retained, digest, clock = [], sha256(), 0
    with root.with_suffix('.log').open('rb') as source:
        for line in source:
            digest.update(line)
            if line.startswith(b'Case: '):
                clock = 0
                retained.clear()
            if line.startswith(b'TP '):
                clock = int(line.split()[1])
                if 40_000_000_000 <= clock and retained and not retained[-1].startswith('TP '):
                    retained.append(line.decode().rstrip())
            if 35_900_000_000 <= clock < 40_000_000_000 and line.startswith(
                    (b'TP ', b'DC36 ', b'CF36 ', b'DH36 ', b'CG35 ', b'MP34 ', b'LT profile 0 ')):
                retained.append(line.decode().rstrip())
    require(digest.hexdigest() == seal, 'changed observation')
    return lines, rows, retained


def rom(image, build):
    """Check original Thumb instructions; runtime PCs, not file offsets."""
    s = decision.static_check(image, build)
    md = decision.capstone.Cs(decision.capstone.CS_ARCH_ARM, decision.capstone.CS_MODE_THUMB)
    i = int(build == 'C1.62')
    factory = (0x103217f2, 0x10320e7e)[i]
    copy = (0x1030676e, 0x10305f36)[i]
    for pc, op, args in (
            (factory-0x10e, 'str', 'r0, [r4]'),
            (factory-0xf2, 'strb.w', 'r8, [r4, #0xd]'),
            (factory-4, 'str.w', 'r6, [r4, #0x144]'),
            (copy+12, 'movw', 'r2, #0x2f90'),
            (copy+32, 'strd', 'r8, sb, [r7, #0x64]'),
            ((0x1031ee62, 0x1031e4ee)[i], 'strb.w', 'r0, [fp, #3]'),
            (s.partial-0x74, 'bl', '#'+hex(copy)),
            (s.partial-0x594, 'bl', '#'+hex(copy)),
            (s.partial-0x562, 'str.w', 'r8, [sb, #0x60]')):
        inst = decision.instruction(md, image, pc)
        require((inst.mnemonic, inst.op_str) == (op, args), 'unexpected instruction '+hex(pc))
    return s


def selector(image, s, snap, row):
    """Original selector on local V32 copies. Vary only phase, lane and depth/tone."""
    entry = decision.Row(0, row['regs'][15], tuple(row['regs'][:15]))
    require(entry.regs[0] == snap.new and snap.d[0x12] == 0, 'foreign input')
    results = []
    for phase, lane, tone, expected in (
            (0, 5, 1, 10), (3, 5, 1, 10), (3, 5, 0, 11), (3, 5, LOG, 21),
            (3, 5, LOG+1, 21), (3, 1, 1, 10), (3, 1, LOG, 10), (0, 1, LOG, 29)):
        data = bytearray(snap.candidate)
        data[0xac] = lane
        data[0x46c:0x470] = tone.to_bytes(4, 'little')
        trial = snap._replace(d=decision.replace_byte(snap.d, 0x12, phase), candidate=bytes(data))
        _, reads, value, after = decision.replay(image, s, trial, entry, stop=entry.regs[14]-1)
        fields = [(owner, offset, length) for _, owner, offset, length, _ in reads
                  if owner == 'D' or owner == 'new' and 0x46c <= offset < 0x470]
        want = ([('D', 0x12, 1), ('D', 0x14, 1), ('D', 0x148, 4)] if lane == 1 else
                [('new', 0x46e, 1)] + ([] if tone & LOG else [('new', 0x46f, 1), ('new', 0x46c, 1)]))
        require(fields == want and value == expected and after == data, 'wrong route or reads')
        results.append(value)
    return results


def setup(rows, build, lane):
    """Check the same frame and work across preparation, refresh, setup and publication."""
    pool = one([r for r in rows if r.get('mode') == 10], 'pool')
    tail = rows[rows.index(pool):]
    refreshed = pick(tail, 'refresh')
    require(refreshed, 'missing refresh')
    first = refreshed[0]
    frame = first['frame34']
    require(frame[0] == pool['regs'][4] and frame[1:6] == [1, 10, 0, 0, 1]
            and frame[6] and frame[7:] == [lane, 1, 1], 'no matching mode-10 F1')
    work, callback, ops = first['regs'][:3]
    prep = one([r for r in tail[:tail.index(first)] if r['regs'][14] == route.LINKS[build][0]], 'job_input')
    begin = one([r for r in tail if r['regs'][0] == 9], 'stream_init')
    pos = tail.index(begin)
    select = pick(tail[:pos], 'job_input')[-1]
    builder, post = tail[pos+1:pos+3]
    _, bl, after, init, stream = route.STREAM[build]
    job = route.CALLER[build].input_job
    seq = [pool, prep, first, select, begin, builder, post]
    require(all(a['t'] < b['t'] for a, b in zip(seq, seq[1:])) and all(not r['cpu'] for r in seq)
            and [builder['tag'], post['tag']] == ['stream_builder', 'stream_publish']
            and not any(r['tag'].startswith('stream_') for r in tail[:pos])
            and pick(tail[:pos], 'refresh') == [first]
            and prep['regs'][0] == select['regs'][0] == 10
            and callback == route.CALLBACKS[build][1] and ops == route.OPS[build][1][0]
            and all(r['regs'][4] == frame[0] for r in (prep, select, begin, post))
            and work == prep['regs'][5] == select['regs'][9] == begin['regs'][9] != 0
            and select['regs'][14] == route.LINKS[build][3]
            and begin['regs'][:2] == [9, job] and begin['regs'][8] == 9 and begin['regs'][14] == after+1
            and builder['regs'][:3] == [job, stream+0x88, stream+0x48] and builder['regs'][9] == 9
            and builder['regs'][14:] == [init+0xb3, route.BUILDER[build]]
            and post['regs'][:4] == [9, 0, 0, job] and post['regs'][14] == bl+0x2d
            and [r.get('registered9') for r in (begin, builder, post)] == [0, 0, 1], 'not one launch')
    return dict(pool=pool['t'], prep=prep['t'], refresh=first['t'], publish=post['t'],
                builder=builder['t'], frame=hex(frame[0]), cfg=hex(frame[6]), lane=lane)


def requests(lines, rows, build, targets):
    """Manager hand-off and each subsequent history copy. Never identify a CFG by address alone."""
    i = int(build == 'C1.62')
    verdict, result = (0x10321e46, 0x103214d2)[i], (0x10321f1a, 0x103215a6)[i]
    copy, put, get = (0x1030676e, 0x10305f36)[i], (0x10322061, 0x103216ed)[i], (0x10322581, 0x10321c0d)[i]
    release = one([r for r in rows if r['t'] >= 36_000_000_000 and r['regs'][0] == 9], 'stream_end')
    old = [r for r in pick(rows, 'mode_input') if r['t'] < release['t']][-1]
    post = graph.command(lines, build, old, graph.anchor(lines, release), targets[0])
    events = routes.core(lines, graph.anchor(lines, old)['index'], len(lines), [verdict, result, copy])
    commands = [w for w in events if w['pc'] != copy or w['regs'][14] in (put, get)]
    # The compact 162V32 trace ends before the second command's copies.
    partial = targets == [29, 10]
    pcs = [verdict, result, copy, copy]*len(targets)
    require([w['pc'] for w in commands] == (pcs[:-2] if partial else pcs), 'command sequence')
    output = []
    for n, mode in enumerate(targets):
        v, accepted, *copies = commands[4*n:4*n+4]
        request = v['regs'][4]
        require(v['regs'][0] == accepted['regs'][6] == mode and accepted['regs'][0] == 1
                and request == accepted['regs'][4] and (n or request == int(post['cfg'], 16))
                and accepted['task'] == [4, mode, *([0, 0] if n else [2, 21])], 'command not accepted')
        if not copies:
            output.append(dict(mode=mode, request=hex(request), destination=None))
            continue
        save, restore = copies
        require(save['task'] == restore['task'] == [1, mode, 0, 0]
                and save['regs'][:2] == [request, HISTORY] and save['regs'][14] == put
                and restore['regs'][0] == HISTORY and restore['regs'][14] == get
                and restore['mode'] == mode and not restore['registered'], 'different request or copy')
        output.append(dict(mode=mode, request=hex(request), destination=hex(restore['regs'][1]),
                           copy=graph.bracket(lines, restore['index'])))
    return output


def v32(folder, image, build, s):
    name = '1'+build[-2:]+'V32'
    _, lines, rows, time = routes.observations(folder, name)
    lane = 5 if build == 'C1.70' else 1
    arm = requests(lines, rows, build, [10] if lane == 5 else [29, 10])
    start = setup(rows, build, lane)
    groups = routes.comparisons(lines, build)
    pairs = [decision.bind(group, s)[0] for _, group in groups]
    first = next(pair for pair in pairs if pair[-1].regs[0] == 1)
    snap = first[2].snap
    reselect = next(r for r in pick(rows, 'mode_input')
                    if r['t'] > time['intent'] and r['regs'][14] in (0x10321e47, 0x103214d3))
    require(hex(snap.new) == arm[0]['request'] and snap.candidate[0xac] == lane
            and snap.candidate[0x46c:0x470] == bytes([1, 0, 0, 0])
            and snap.candidate[0x50b:0x50e] == bytes.fromhex('8c8884')
            and snap.prior[0x50b:0x50e] == bytes.fromhex('808080'), 'different color candidate')
    start['controls'] = selector(image, s, snap, reselect)
    second = [w for w in pick(rows, 'refresh') if w['t'] >= start['refresh']][1]
    require(second['frame34'][1:3] == [2, 10] and second['frame34'][7:9] == [1, 1]
            and start['publish'] < second['t'] < time['start']
            and not any(r['tag'] in ('stream_init', 'stream_end') and start['publish'] < r['t'] < second['t']
                        for r in rows)
            and time['release'] < start['pool'] < start['publish'] < time['start']
            and [r['mode'] for r in pick(rows, 'pool') if r['t'] > time['release']] ==
            [r['mode'] for r in arm], 'different handoff')
    if lane == 5:
        factory = routes.core(lines, 0, len(lines), [0x103217f2])
        f = next(w for w in factory if w['mode'] == 10)
        require(arm[0]['destination'] == start['cfg'] == hex(f['regs'][6])
                and hex(f['regs'][4]) == start['frame'] and f['regs'][8] == 10
                and f['phase'] == 1 and graph.bracket(lines, f['index'])[1] <= start['pool'],
                'wrong lane-five factory')
    load = windows(lines, build, image)[-1]
    require(load[2] == 'off' and start['refresh'] < load[0] < load[1] < start['builder'], 'wrong load')
    return dict(commands=arm, launch=start, off_upload=load[:2])


def ordinary(root, image, build):
    lines, rows, observed = clipped(root, '1'+build[-2:]+'C')
    start = setup(rows, build, 1)
    if build == 'C1.70':
        arm = requests(observed, rows, build, [21, 10])
        factories = [r['factory35'] for r in pick(rows, 'factory35') if r['factory35'][1] == 1]
        require([f[2:] for f in factories] == [[21, 0xc3c5a040, 5, LOG], [10, 0xc3c63080, 1, 1]]
                and [hex(f[3]) for f in factories] == [r['destination'] for r in arm]
                and hex(factories[-1][0]) == start['frame'] and hex(factories[-1][3]) == start['cfg'],
                'wrong prepared F1')
    else:
        arm = None  # Older capture: no instruction-level observations.
        require([r['regs'][0] for r in pick(rows, 'stream_end') if r['t'] < start['pool']] == [9, 6, 8],
                'different mode-29 interval')
    firsts = audit.profiles(lines, rows, build)
    require([r['frame34'][2] for r in firsts] == [21, 10], 'extra refresh instance')
    jobs, writes, _, _ = audit.fidelity.traffic(lines, False, long_session=True, unbound=[])
    _, narrow, _ = audit.prod.frames(root, lines, build, image, 'nlog', traffic=(jobs, writes))
    first, second = narrow[:2]
    require(start['publish'] < first['time'] < second['time'] and not first['stores']
            and [r['ring'] for r in second['stores']] == [0, 1]
            and all(r['time'] == second['time'] for r in second['stores']), 'missing first W8 pair')
    record = int(start['cfg'], 16)+0x4f0
    standard = audit.fidelity.cold.PRESETS[build]['STANDARD']
    conversions = [graph.bracket(observed, j) for j, line in enumerate(observed)
                   if line == f'LT profile 0 {record:x} 1 {standard:x} 84888c']
    pair = [span for span in conversions if start['pool'] <= span[0] and span[1] <= start['refresh']]
    require(len(pair) == 2 and pair[0][1] == start['prep'] < pair[1][0], 'different F1 conversions')
    return dict(commands=arm, launch=start, conversions=pair, first_write=[second['raw'], second['time']])


def no_launch(rows):
    """A factory F1 in the pool is not a node-1 invocation, even at a familiar address."""
    pool = one([r for r in rows if r.get('mode') == 10], 'pool')
    stop = one(rows, 'finished')
    key = pick(rows, 'key')[-1]
    old = pick(rows[:rows.index(pool)], 'refresh')[-1]
    new = pick(rows[rows.index(pool):], 'refresh')[0]
    segment = rows[rows.index(pool):rows.index(new)]
    constructed = [s for s in pick(segment, 'w8') if s['t'] < key['t']]
    require([s['regs'][1:3] for s in constructed] == [[2016, 1130]]*2, 'missing W8 setup')
    require(old['frame34'][1:3] == [170, 21] and new['frame34'][1:3] == [1, 29]
            and old['frame34'][0] == pool['regs'][4] == new['frame34'][0]
            and old['frame34'][6] == new['frame34'][6] == 0xc3c5a040
            and one(rows, 'accepted')['t'] < old['t'] < pool['t'] < key['t'] < stop['t'] < new['t']
            and [r['phase'] for r in (pool, key, stop)] == [3, 3, 4]
            and not any(r['tag'] in ('stream_init', 'stream_builder', 'stream_publish', 'rgb_init')
                        or r['tag'] == 'job_input' and r['regs'][0] == 10 for r in segment)
            and not any(r['frame34'][2] == 10 for r in pick(rows, 'refresh')), 'unexpected launch')
    return dict(pool=pool['t'], key=key['t'], stop=stop['t'], next_refresh=new['t'])


def factory_control(root, name):
    _, rows, observed = clipped(root, name)
    times = no_launch(rows)
    records = [r for r in cfg.cg_rows(observed) if r.tag == 'frame' and r.low >= 37_300_000_000]
    issued = [r for r in records if r.args[3] == 10]
    require(len(issued) == 1 and records[1] == issued[0]
            and issued[0].high <= times['pool'] < times['stop'] < records[2].low
            and [r.args for r in records[:3]] ==
            [(0, 0xc2d22300, number, mode, 0xc3c5a040, 0xc3c5a040, lane, tone)
             for number, mode, lane, tone in ((170, 21, 5, LOG), (1, 10, 1, LOG), (1, 29, 1, 1))],
            'missing prepared log word or different generation')
    return dict(times, prepared=[issued[0].low, issued[0].high])


def overlap(root, image, s):
    lines, rows, obs = clipped(root, '162R')
    times = no_launch(rows)
    times.update(stop_input(rows, 'R', 1))
    stop = next(j for j, line in enumerate(obs) if line.startswith('TP %d stop ' % times['stop']))
    arm = requests(obs[:stop], rows, 'C1.62', [10])
    pairs = [g for g in decision.calls(obs[:stop], s)
             if g[0].snap.d[0x12] == 3 and g[0].snap.candidate[0x46c] == 1]
    require(len(pairs) == 17, 'not the recording sequence')
    data = decision.audit(pairs[-1], s, image)
    decision.recording(pairs[-1], s, image, data, True)
    factory, = [w for w in routes.core(obs, 0, stop, [0x10320e7e]) if w['regs'][8] == 10]
    require(arm[0]['request'] == hex(pairs[-1][0].snap.new)
            and hex(factory['regs'][6]) == arm[0]['destination'] == '0xc3c5a040'
            and factory['regs'][4] == 0xc2d22300 and factory['task'] == [1, 10, 0, 0]
            and factory['phase'] == 3 and factory['registered'] == 0
            and graph.bracket(obs, factory['index'])[1] <= times['pool'], 'wrong factory context')
    take = routes.core(obs, pairs[-1][0].line-1, len(obs), [0x103ce27c])
    states = [(w['regs'][4], w['task'], w['phase']) for w in take[:5]]
    end, = [j for j, line in enumerate(obs[:stop]) if line.startswith('MP34 ') and ' end ' in line]
    require(take[0]['index'] < end < take[1]['index']
            and not any(l.startswith('MP34 ') and ' run ' in l for l in obs[end:stop]),
            'different channel lifetime')
    require(states == [(0x8000, [4, 10, 2, 21], 3), (0x10000, [4, 10, 0, 0], 3),
                       (0x2000, [1, 10, 0, 0], 3), (0x1000, [1, 10, 0, 0], 3),
                       (0x2000, [5, 10, 0, 0], 6)]
            and take[2]['index'] < factory['index'] < take[3]['index'] < stop < take[4]['index']
            and not any(l.startswith('LT profile 0 ') for l in obs[factory['index']:stop]),
            'different manager or conversion before STOP')
    switched, = [w for w in routes.core(obs, stop, len(obs), [0x10318bc2])
                 if w['regs'][14] == 0x1031e535]
    require(switched['phase'] == 6 and switched['mode'] == 29 and switched['regs'][4] == 29
            and switched['task'] == [5, 10, 0, 0] and switched['regs'][0] == 0xc3c5a040,
            'mode not superseded after STOP')
    loads = [l for l in windows(lines, 'C1.62', image) if l[0] > 31_500_000_000]
    require([l[2] for l in loads] == ['nlog', 'off'] and loads[1][0] > times['next_refresh'],
            'different applied sequence')
    return dict(times, commands=arm, changed=graph.bracket(obs, switched['index']))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=decision.SITES)
    parser.add_argument('master', type=Path)
    parser.add_argument('work', type=Path, help='parent of the original stage directories')
    a = parser.parse_args()
    image = a.master.read_bytes()
    s = rom(image, a.build)
    case = 'decision36/170C' if a.build == 'C1.70' else 'producer34/162C'
    report = {'V32': v32(a.work/'routes39', image, a.build, s),
              'C': ordinary(a.work/case, image, a.build)}
    if a.build == 'C1.62':
        report['162R'] = overlap(a.work/'display37/162R', image, s)
        for name in CONTROLS:
            report[name] = factory_control(a.work/'stream35'/name, name)
    print(json.dumps(report, sort_keys=True))


if __name__ == '__main__':
    main()
