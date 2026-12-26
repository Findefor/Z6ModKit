"""One clock per guest: HDMI report, physical key, cached verdict and upper request."""
import argparse
import json
from pathlib import Path

from check_nikon_producer import (SCHEDULES, OWNER, TASK, KEYS, cycles, ddc, fidelity, life,
                                  master, observed, pick, require, windows)

BASE = 0x10020000
# Runtime Thumb starts, C1.62 then C1.70. BL offsets are relocations only
# in the sense of instruction encoding; check each target separately.
SLICES = {
    'key': (0x10247232, 0x1024736e, 72, {}),
    'condition': (0x10247106, 0x10247242, 68, {
        16: (0x1035bf1e, 0x1035ce76), 34: (0x1035c034, 0x1035cf8c),
        40: (0x1035bec6, 0x1035ce1e), 54: (0x1035c094, 0x1035cfec)}),
    'handler': (0x104dc25a, 0x104dfb4a, 36, {}),
    'getter': (0x1045a9fe, 0x1045b8d2, 16, {}),
    'upper': (0x104597aa, 0x1045a67e, 36, {
        0: (0x1045921c, 0x1045a0f0), 12: (0x10458bc2, 0x10459a96),
        28: (0x1045b16c, 0x1045c040)}),
}


def compare(images):
    import capstone
    thumb = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)
    for name, (pc62, pc70, size, calls) in SLICES.items():
        normalized = []
        for i, pc in enumerate((pc62, pc70)):
            code = bytearray(images[i][pc-BASE:pc-BASE+size])
            ops = list(thumb.disasm(code, pc))
            require(sum(op.size for op in ops) == size, 'incomplete '+name)
            targets = {op.address-pc: int(op.op_str[1:], 0) for op in ops if op.mnemonic == 'bl'}
            require(targets == {offset: pair[i] for offset, pair in calls.items()}, 'BL '+name)
            for offset in calls:
                code[offset:offset+4] = bytes(4)
            normalized.append(code)
        require(normalized[0] == normalized[1], 'different '+name)


def timeline(rows, trace):
    checks = pick(rows, 'condition')
    decisions = life.decisions(trace, False)
    require(len(checks) == len(decisions), 'unbound verdict')
    for row, verdict in zip(checks, decisions):
        require(row['regs'][0] == verdict['scalar'], 'wrong condition')
    keys = [r for r in pick(rows, 'key') if r['args'] == [0, 1]]
    require(len(keys) >= len(checks), 'missing key')
    for index, key in enumerate(keys):
        limit = keys[index+1]['t'] if index+1 < len(keys) else None
        span = [r for r in rows if r['t'] >= key['t'] and (limit is None or r['t'] < limit)]
        if index < len(checks):
            require(life.one(span, 'condition') is checks[index], 'wrong key association')
            life.order(key, checks[index], life.one(span, 'result'))
        else:
            require(not pick(span, 'condition'), 'unexpected extra condition')
    require([c['regs'][0] for c in checks] == [0]*(len(checks)-1)+[1], 'wrong acceptance')
    live = [r for r in rows if r['t'] >= 36_000_000_000]
    upper = [r for r in live if r['phase'] == 2]
    handler = life.one(live, 'handler')
    fall = life.one(live, '0x3300')
    depth = life.one(live, '0x16a5')
    clear = life.one(live, '0x1688')
    request = life.one(live, 'before_request')
    judge = life.one(upper, 'judge')
    commit = life.one(upper, 'commit')
    start = life.one(live, 'accepted')
    life.order(handler, fall, depth, clear)
    intent = life.one(live, 'intent')
    admit = life.one(upper, 'admit')
    opener = life.one(upper, 'opener')
    life.order(checks[-1], intent, request, judge, commit, admit, opener, start)
    require(commit['dest'] == admit['regs'][0] and not commit['words'][42] and
            start['0x1688'] == start['snap'][2] and
            commit['0x1688'] == commit['snap'][2], 'unbound upper decision')
    require(handler['report'] == [0, 18] and
            [fall['0x3300'], depth['0x16a5'], clear['0x1688']] == [0, 1, 0] and
            judge['regs'][:2] == [0, 1] and commit['pair'] == [1, 0], 'wrong withdrawal')
    release = next(r for r in pick(live, 'stream_end') if r['regs'][0] == 9)
    require(release['registered9'] == 1 and release['regs'][4] == 21, 'wrong release')
    return dict(intent=intent['t'], admit=admit['t'], upper_log=commit['0x1688'],
                release=release['t'], keys=[r['t'] for r in keys],
                checks=[[r['t'], r['regs'][0], r['0x1688'], r['snap'][2]] for r in checks],
                handler=handler['t'], fall=fall['t'], depth=depth['t'], clear=clear['t'],
                commits=[[r['t'], *r['pair']] for r in pick(live, 'commit')],
                request=request['t'], judge=judge['t'], upper=commit['t'],
                start=start['t'], start_log=start['0x1688'])


def stopped(lines, loads):
    """C1.62 G: validate the terminated channel without fabricating a restart."""
    active = [row for row in loads if row[0] >= 31_500_000_000]
    require(len(active) == 1 and active[0][2] == 'nlog', 'unexpected RGB upload')
    writes = [s.split() for s in lines if s.startswith('IO34 expeed6.mipu ')]
    writes = [r for r in writes if int(r[3]) > active[0][1] and r[4] in ('0', '8', '84', '3900', '24')
              and not (r[4] == '24' and r[5] == '00001000')]
    expected = [('8', '00000001', '1036b90c'), ('84', '00000000', '1036b928'),
                ('24', '014a0002', '1036b300'), ('0', '00000003', '1036b852')]
    require([tuple(r[4:7]) for r in writes] == expected and
            all(r[2] == '1' for r in writes), 'unexpected channel path')
    start, halt, ack, reset = [int(r[3]) for r in writes]
    ends = [s.split() for s in lines if s.startswith('MP34 ') and int(s.split()[1]) > halt]
    require(len(ends) == 2 and [r[2:] for r in ends] == [['tick', '0', '1', '1'], ['end', '0', '1', '1']]
            and ends[0][1] == ends[1][1], 'missing terminal tick')
    end = int(ends[1][1])
    require(start < halt < end < ack < reset, 'wrong terminal order')
    return halt, end


def check(root):
    build = 'C1.'+root.name[1:3]
    extra = {**OWNER, **TASK} if root.name == '162J' else None
    if root.name in ('162G', '170G2'):
        from nikon_stream_cfg_probe import SITES
        extra = {**OWNER, **TASK, **SITES}
    cfg, folder, lines, rows = observed(root, build, extra)
    run = json.loads((folder/'run.json').read_text())
    arm = {'162G': 'O', '170G2': 'S'}.get(root.name, root.name[3:])
    schedule = 'single_162' if arm == 'O' else SCHEDULES[arm]
    require(cfg['schedule'] == schedule, 'wrong arm')
    keys = KEYS.get(schedule, ddc.SCHEDULES.get(schedule))
    presses = [round(float(s[2:])*1000) for s in keys.split(',')[1:]]
    edges = [f'expeed6.keys: movie-record {edge} at {ms/1000:.3f} s'
             for t in presses for edge, ms in (('down', t), ('up', t+100))]
    require(cfg['arm'] == 'drop' and run['keys'] == keys and
            cfg['settings'] == list(map(list, ddc.request(1, 10, 'nlog'))) and
            ddc.host_status(cfg) == 'PASS' and
            [s for s in lines if s.startswith('LAB-HPD ')] == ['LAB-HPD 1 22000', 'LAB-HPD 0 36000']
            and [s for s in lines if s.startswith('expeed6.keys: movie-record ')] == edges,
            'different inputs')
    trace = list(map(json.loads, (folder/'ddc.jsonl').read_text().splitlines()))
    result = timeline(rows, trace)
    require(len(result['keys']) == len(presses) and
            all(t*10**6 <= k < (t+100)*10**6 for t, k in zip(presses, result['keys'])),
            'different key handling')
    image = master(folder, build)
    loads = windows(lines, build, image)
    if root.name == '162G':
        halt, end = stopped(lines, loads)
        off = None
    else:
        epochs = cycles(lines, int(build == 'C1.62'), loads)
        require([e['name'] for e in epochs[:2]] == ['nlog', 'off'], 'different graph')
        halt, end, off = epochs[0]['off']['t'], epochs[0]['end'], epochs[1]['load']
    require(result['release'] < halt, 'late release')
    result.update(scene=cfg['initial']['../scene.bin'], binary=cfg['binary'],
                  inputs=presses, halt=halt, end=end, off=off, closed=bool(run['files']))
    return image, result


def contrast(archive, repeat):
    """Report changes without treating unchanged chronology as equal clocks."""
    require(all(archive[k] == repeat[k] for k in ('inputs', 'scene', 'binary')),
            'different observer baseline')
    fields = ('handler', 'fall', 'depth', 'clear', 'intent', 'request', 'judge',
              'upper', 'admit', 'start', 'release', 'halt', 'end')
    shifts = {k: repeat[k]-archive[k] for k in fields}
    for key in ('keys', 'checks'):
        values = lambda rows: [r[0] for r in rows] if key == 'checks' else rows
        old, new = values(archive[key]), values(repeat[key])
        shifts[key] = [b-a for a, b in zip(old, new)]
    return dict(delta_ns=shifts, verdicts=[[r[1:] for r in guest['checks']]
                                           for guest in (archive, repeat)],
                upper_log=[guest['upper_log'] for guest in (archive, repeat)],
                start_log=[guest['start_log'] for guest in (archive, repeat)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('captures', nargs='+', type=Path)
    images = {}
    results = {}
    for root in parser.parse_args().captures:
        image, result = check(root)
        images[root.name[:3]] = image
        results[root.name] = result
        print(root.name, json.dumps(result))
    for archive, repeat in [('162O', '162G'), ('170S', '170G2')]:
        if archive in results and repeat in results:
            print(archive+'→'+repeat, json.dumps(contrast(results[archive], results[repeat])))
    if images.keys() == {'162', '170'}:
        compare([images['162'], images['170']])


if __name__ == '__main__':
    main()
