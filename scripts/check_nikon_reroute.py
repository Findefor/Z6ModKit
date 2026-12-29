"""Audit stock graph choices and the frame-to-accepted-packet boundary in five original boots."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from

import numpy as np
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

import check_nikon_decision_frames as frames
import check_nikon_job_route as route
import check_nikon_stream_stop as manual
from check_nikon_stream import fidelity, prod, require, stable_inputs
from run_w8_full_movie import MASTERS, PC

BASE = 0x10020000
# Original log, eligible mode, first marked frame, marked, attempted, accepted, PX0 and PX15.
BOOTS = {
    '170H': ('6ee894b5df79a471a497bf117aeec159565bf8d5c1d1f4c891ecb6c326321adf', 11, 231, 44, 44, 40, 228, 251),
    '162H': ('067cdfcd9083ab0273a7419942927cb65696507d9493e0b1af9b691e1dc409c0', 11, 231, 43, 43, 39, 228, 251),
    '170C': ('2c929739ea7e0417eade97d2a0157f9a6704ef0c7bd08d914b6687bdc1af0c19', 10, 6, 242, 241, 241, 139, 154),
    '162C': ('fd4e7ae7420070b021e92ccdcd2d6759e26d994d2590126c7a3219fecec0503f', 10, 9, 74, 74, 69, 137, 152),
    '162R': ('7c74a70e7a0af9eb3efe1df0a3360f7ebc26227a5f798157e77a682baa744a09', 21, 151, 20, 19, 19, 155, None),
}


def thumb_links(image, target, link):
    """Halfword-aligned Thumb BL or B.W candidates; not a claim about indirect calls."""
    h = np.frombuffer(image, '<u2', count=len(image)//2)
    x = np.flatnonzero(((h[:-1] & 0xf800) == 0xf000)
                       & ((h[1:] & 0xd000) == (0xd000 if link else 0x9000)))
    a, b = h[x].astype(np.int64), h[x+1].astype(np.int64)
    sign = (a >> 10) & 1
    disp = (((a & 1023) << 12) + ((b & 2047) << 1) - (sign << 24)
            + ((1 ^ sign ^ ((b >> 13) & 1)) << 23) + ((1 ^ sign ^ ((b >> 11) & 1)) << 22))
    pcs = BASE+2*x
    return list(map(int, pcs[pcs+4+disp == target]))


def rom(image, build):
    """Follow both original table branches, then resolve startup-copy op pointers."""
    require(fidelity.digest(image) == MASTERS[build], 'unknown EG master')
    i = int(build == 'C1.62')
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    src, dest, length, copy = unpack_from('<4I', image, 0x14020)
    require(copy == 0x1002006c and BASE <= src < src+length <= BASE+len(image), 'startup copy')

    def op(pc, mnemonic, args=None):
        ins = next(md.disasm(image[pc-BASE:pc-BASE+4], pc))
        require(ins.mnemonic == mnemonic and (args is None or ins.op_str == args), hex(pc))
        return ins.op_str

    def branch(pc, mnemonic='bl'):
        return int(op(pc, mnemonic)[1:], 0)

    def table(pc, n, reg):
        op(pc, 'tbb', '[pc, '+reg+']')
        return pc+4+2*image[pc+4-BASE+n]

    def word(addr):
        return unpack_from('<I', image, addr-BASE)[0]

    def ram(addr):
        require(dest <= addr <= dest+length-4, 'pointer outside original template copy')
        return word(src+addr-dest)

    def root(pc):
        literal = branch(pc, 'b.w')
        op(literal, 'ldr', 'r0, [pc, #0]')
        op(literal+2, 'bx', 'lr')
        return word(literal+4)

    def callback(tab, node, offset):
        return ram(ram(ram(tab+4*node)+0x14)+offset)

    selector = (0x103d4d20, 0x103d3ef0)[i]
    job = route.SITES[build].job_selector
    op(selector, 'ldrb', 'r1, [r0, #0xd]')
    op(selector+4, 'cmp', 'r1, #0x2d')
    op(job, 'subs', 'r1, r0, #4')
    op(job+4, 'cmp', 'r1, #0x29')
    basic, extended = route.TABLES[build]
    short, other = (0xc2ba8e98, 0xc2ba8cec)[i], (0xc2bb0558, 0xc2bb03ac)[i]
    a8, direct = 0x1026b1e0-0x13c*i, 0x1026a490-0x13c*i
    # Invert the complete callback occurrences, not only the two wide examples.
    block = image[src-BASE:src-BASE+length]
    queue = (0x10487514, 0x10486644)[i]
    require(branch(queue, 'b.w') == PC['guard'][i]-14, 'wrong enqueue routine')
    guard = PC['guard'][i]
    op(guard, 'cmp', 'r0, #0')
    op(guard+4, 'cmp', 'r0, #3')
    require(branch(guard+2, 'beq') == branch(guard+6, 'beq') == guard+0x7c
            and thumb_links(image, queue, True) == [a8+0x52, 0x102c940c-0x3b4*i, 0x102c944a-0x3b4*i]
            and not thumb_links(image, queue, False)
            and not thumb_links(image, guard-14, True)
            and thumb_links(image, guard-14, False) == [queue], 'other direct submit')
    phase = 0x103199d2-0x974*i
    op(phase, 'str', 'r3, [r4, #0x14]')
    op(phase+0x36, 'str', 'r5, [r4, #0x14]')
    helper = 0x1032139c-0x974*i
    op(helper+12, 'ldr', 'r3, [r2, #0x14]')
    op(helper+28, 'str', 'r1, [r0, #0x30]')
    op(helper+46, 'str', 'r1, [r0, #0x34]')
    op(0x10274b4a-0x13c*i, 'ldrb', 'r7, [r0, #0x1e]')
    op(0x10362896-0xad8*i, 'ldrb', 'r1, [r1, #8]')
    require(branch(0x103628a8-0xad8*i) == (0x1035d2dc, 0x1035c384)[i], 'override clear')
    require(branch(a8+0x52) == queue and block.count((a8+1).to_bytes(4, 'little')) == 4,
            'unexpected A8 producer')
    op(a8+0x44, 'ldr.w', 'r0, [r4, #0xa8]')
    routes = {basic: 77, extended: 77, short: 5, other: 62}
    for graph, node in routes.items():
        require(callback(graph, node, 0x20) == a8+1, 'wrong submit op')
    modes, jobs = {}, {}
    for mode in range(45):
        arm = table(selector+8, mode, 'r1')
        if arm == selector+0x62:
            op(arm, 'bx', 'lr')
            continue
        modes[mode] = root(arm)
        if mode >= 4:
            p = table(job+8, mode-4, 'r1')
            jobs[mode] = int(op(p, 'movs').split('#')[1], 0)
    require(set(modes) == set(range(45))-{0, 30, 43} and len(set(modes.values())) == 10,
            'unexpected mode set')
    first = {3: (2, 8), 4: (2, 8), 18: (3, 8), 39: (3, 20), 44: (2, 8)}
    require(block.count((direct+1).to_bytes(4, 'little')) == len(first)
            and all(callback(modes[m], *loc) == direct+1 for m, loc in first.items())
            and not {modes[k] for k, v in jobs.items() if v == 9} & {modes[k] for k in first},
            'direct job selector shared by job 9')
    require(modes[18] == short and jobs[18] == 10 and modes[29] == basic and jobs[29] == 6
            and all(modes[m] == extended and jobs[m] == 9 for m in (10, 11, 21, 25)),
            'different route')
    require(branch(direct+0x9e) == job and branch(direct+0xa6) == route.SITES[build].job_dispatch,
            'different nonstream dispatcher')
    for dispatcher, offset, index, builder in (
            (route.SITES[build].job_dispatch, 0x22, 9, 0x102ba3de-0x3b4*i),
            (route.STREAM[build][3], 0x1c, 5, route.BUILDER[build])):
        arm = table(dispatcher+offset, index, 'r0')
        require(branch(arm+16) == builder, 'different job 9 constructor')
    alternates = []
    for j, field in enumerate((0x408, 0x440)):
        arm = 0x103d05a8-0xe30*i+16*j
        predicate = 0x102c284a-0x3b4*i-18*j
        tab = root(arm+10)
        entry = (0x102c93e8, 0x102c9420)[j]-0x3b4*i
        require(tab not in modes.values() and branch(arm) == predicate
                and callback(tab, 6, 8) == entry+1 and branch(entry+(36, 42)[j]) == queue,
                'wrong alternate callback')
        op(entry+(22, 24)[j], 'ldr.w', f'r0, [r4, #{hex(field)}]')
        op(predicate, 'ldr.w', ('r1', 'r0')[j]+', [r0, #0x4f4]')
        if j == 0:
            op(predicate+6, 'ldrb.w', 'r2, [r1, #0x98]')
            op(predicate+14, 'ldr.w', 'r1, [r1, #0xfc]')
            require(branch(entry+14) == predicate, 'missing callback recheck')
        else:
            op(predicate+4, 'ldr.w', 'r1, [r0, #0xfc]')
            op(entry+16, 'ldr.w', 'r0, [r0, #0xfc]')
        alternates.append(hex(tab))
    return dict(job9=[m for m, j in jobs.items() if j == 9], alternate_tables=alternates,
                a8={m: routes[t] for m, t in modes.items() if t in routes})


def capture(root, build, expected):
    """Hash the unfiltered log; only retain the lines needed for this audit."""
    h, lines = sha256(), []
    keep = (b'Case: ', b'TP ', b'VF ', b'PX ', b'BY ', b'LC ', b'RGB33 ', b'DI ',
            b'LT profile 0 ', b'{"arm"')
    with root.with_suffix('.log').open('rb') as stream:
        for line in stream:
            h.update(line)
            if line.startswith(keep):
                lines.append(line.decode().rstrip('\n'))
    require(h.hexdigest() == expected, 'wrong boot')
    cfg = json.loads((root/'replay/fixture.json').read_text())
    folder = root/'replay/record'
    require(json.loads(lines[-1]) == cfg and cfg['build'] == build and cfg['case'] == 'record'
            and cfg['master'] == MASTERS[build], 'cross-boot fixture')
    events, trace = [], []
    for name, sink in (('events.jsonl', events), ('ddc.jsonl', trace)):
        data = (folder/name).read_bytes()
        require(fidelity.digest(data) == cfg['final'][name], 'cross-boot ledger')
        sink.extend(map(json.loads, data.splitlines()))
    lines = lines[lines.index('Case: '+build+' record'):]
    bind = manual.bind if cfg['schedule'] == 'two_gops' else prod.life.bind
    rows = bind(lines, trace, cfg['sites'], cfg['cells'], [e for e in events if e[0] == 'key4'])
    return lines, events, [r for r in rows if r['t'] >= 31_500_000_000]


def profiles(lines, rows, build):
    """Consume each matching CPU0 conversion at most once, even if CFG recurs."""
    i = int(build == 'C1.62')
    refresh = {r['t']: r for r in prod.pick(rows, 'refresh') if r['frame34'][2] in (10, 11, 21)}
    pending, firsts = {}, []
    for s in lines:
        if s.startswith('LT profile 0 '):
            record, choice, pointer, value = (int(x, 16) for x in s.split()[3:])
            pending[record] = (choice, pointer, value)
        elif s.startswith('TP '):
            v = s.split()
            if v[2:] != ['stop', '0', str(route.CALLBACKS[build][1]-1), '0']:
                continue
            row = refresh.pop(int(v[1]), None)
            if row is None:
                continue
            _, n, mode, _, _, _, cfg, lane, tone, option = row['frame34']
            p = pending.pop(cfg+0x4f0, None)
            expected = ((1, (0x119ee338, 0x119d59e8)[i], 0x808080) if mode == 21 else
                        (1, fidelity.cold.PRESETS[build]['STANDARD'], 0x84888c))
            require(p == expected and (lane, tone, option) ==
                    {21: (5, 0x10000, 1), 10: (1, 1, 1), 11: (5, 0, 1)}[mode],
                    'missing conversion or different profile')
            if n == 1:
                firsts.append(row)
    require(not refresh and firsts, 'unpaired frame')
    return firsts


def accept(sends, guards, stamps, entries, *, end_ns=48_000_000_000):
    """Match order, time boundaries, stack AND descriptor. A repeated address is legal."""
    require(len(sends) == len(guards) == len(stamps), 'offer without guard')
    accepted = []
    for k, (call, state, time) in enumerate(zip(sends, guards, stamps)):
        limit = sends[k+1]['t'] if k+1 < len(sends) else end_ns
        require(call['t'] < time < limit and state in (1, 3), 'crossed guard')
        if state == 3:
            continue
        require(len(accepted) < len(entries), 'no successful copy')
        packet = entries[len(accepted)]
        require(time < packet['ns'] < limit and packet['caller'] == call['regs'][0]
                and packet['descriptor'] == call['packet34'][0], 'wrong queue owner')
        accepted.append(call)
    require(len(accepted) == len(entries), 'foreign enqueue')
    return accepted


def submit(rows, build, events, tp, name):
    _, mode, first, count, attempts, success, _, _ = BOOTS[name]
    i = int(build == 'C1.62')
    marked = [r for r in prod.pick(rows, 'refresh') if r['frame34'][3]]
    sends = prod.pick(rows, 'submit34')
    require([r['frame34'][1:5] for r in marked] == [[first+n, mode, 1, n+1] for n in range(count)]
            and len(sends) == attempts and marked[0]['phase'] == 3, 'wrong marked set')
    skip = int(name == '170C')
    for n, (r, s) in enumerate(zip(marked[skip:], sends), skip):
        frame, _, _, _, ordinal = r['frame34'][:5]
        p, one, zero, slot, submitted = s['packet34']
        x = s['regs']
        require(r['cpu'] == 0 and s['cpu'] == 1 and r['t'] < s['t']
                and (n+1 == count or s['t'] < marked[n+1]['t'])
                and x[4] == frame != 0 and ordinal == submitted
                and x[14] == route.GRAPH_SITES[build].dispatch+3 and x[0] == x[13] != 0
                and x[2] == route.OPS[build][1][1] and slot and p == slot+0x18
                and (one, zero) == (1, 0), 'foreign card call')

    def clock(tag):
        return [int(s[1]) for s in tp if s[2] == 'stop' and s[4:] == [str(PC[tag][i]), '0']]

    require(all(e[2] == 0xc181177c for e in events if e[0] == 'guard'), 'wrong guard state')
    guards = [e[1] for e in events if e[0] == 'guard']
    entries = frames.owner.queues(events, clock('enqueue'))
    accepted = accept(sends, guards, clock('guard'), entries)
    require(guards == [1]*success+[3]*(attempts-success), 'different guard distribution')
    work = [r for r in rows if r['tag'] in ('job_input', 'refresh', 'rgb_init', 'submit34')]
    for index in (2, 17):
        s = accepted[index]
        pos = work.index(s)
        f, _ = route.work_group(work[pos-4:pos]+[work[pos+1]], build, mode, 3)
        require(f == s['regs'][4] and work[pos-3] == marked[index+skip], 'unrelated work')
    return entries


def consumption(root, lines, record, read):
    index = record['index']
    data = (root/f'input-{index}.bin').read_bytes()
    require(len(data) == 3110400 and [fidelity.digest(data[:2073600]), fidelity.digest(data[2073600:])]
            == read['planes'] and [s for s in lines if s.startswith('DI ') and int(s.split()[2]) == index]
            == ['DI %d %d %d %s %s %s' % (read['time'], index, read['slot'], *read['pair'],
                                          fidelity.digest(data))], 'different actual input')
    owner = record['consumed']
    if owner is None:
        require(not any(data), 'nonblank missing owner')
        return None
    require(owner['fe'] and data == (root/f'w1-{owner["dev"]}.bin').read_bytes(), 'wrong W1')
    return owner['fe']


def audit(root, name, image):
    expected, mode, *_, px0, px15 = BOOTS[name]
    build = 'C1.'+name[1:3]
    lines, events, rows = capture(root, build, expected)
    firsts = profiles(lines, rows, build)
    instances = [r for r in prod.pick(rows, 'stream_init') if r['regs'][0] == 9]
    require([r['frame34'][2] for r in firsts] == {10: [21, 10], 11: [11, 11], 21: [21]}[mode]
            and len(instances) == len(firsts) == len(prod.pick(rows, 'stream_builder')), 'wrong registrations')
    for first, begin in zip(firsts, instances):
        pos = rows.index(begin)
        route.activation([first, prod.pick(rows[:pos], 'job_input')[-1], *rows[pos:pos+3]],
                         build, first['frame34'][2])
    releases = [r for r in prod.pick(rows, 'stream_end') if r['regs'][0] == 9]
    require(releases and instances[0]['t'] < releases[0]['t']
            and (len(firsts) == 1 or releases[0]['t'] < firsts[1]['t']), 'ambiguous reuse')
    start = prod.one(rows, 'accepted')['t']
    stops = prod.pick(rows, 'finished')
    stop = stops[0]['t'] if stops else None
    phases = prod.pick(rows, 'phase')
    require([r['phase'] for r in phases] == list(range(8 if stop else 3))
            and phases[1]['t'] < start < phases[2]['t'], 'wrong session phase')
    tp = [s.split() for s in lines if s.startswith('TP ')]
    entries = submit(rows, build, events, tp, name)
    slots = [tuple(map(int, (s[1], s[4], s[5]))) for s in tp if s[2:4] == ['slot', '1084']]
    groups = frames.banks(entries, slots)
    jobs, writes, reads, _ = fidelity.traffic(lines, False, long_session=True, unbound=[])
    stable_inputs(lines, writes, reads)
    loads = [e for e in prod.windows(lines, build, image) if e[0] >= 31_500_000_000]
    wide, narrow, _ = prod.frames(root, lines, build, image, 'off' if mode == 11 else 'nlog',
                                  traffic=(jobs, writes))
    require(wide and bool(narrow) == (mode == 10) and loads[0][2] == ('off' if mode == 11 else 'nlog')
            and all(l[2] == 'off' for l in loads[1:]), 'unexpected applied profile')
    if mode == 10:
        release, = [r for r in prod.pick(rows, 'stream_end')
                    if r['regs'][0] == 9 and r['t'] < start]
        f1, new = firsts[1], instances[1]
        lower, upper, _ = loads[1 if name == '170C' else 2]
        require(instances[0]['t'] < release['t'] < f1['t'] < lower < upper < new['t'] < narrow[0]['time']
                and not narrow[0]['stores'] and narrow[1]['stores'], 'not a new Off stream')
        if name == '170C':
            tables, = [s for s in prod.pick(rows, 'tables34') if s.get('sources34')]
            rgb = prod.one([s for s in rows if f1['t'] < s['t'] < tables['t']], 'rgb_init')
            prod.source_link(f1, rgb, tables, 0, mode)
            base = prod.color.SITES[build][2]-BASE
            require(rgb['t'] < start < tables['t'] < lower and tables['regs'][14] == 0x102e77c5
                    and tables['planes34'] == [fidelity.digest(image[a:a+410])
                                               for a in (base, base+410)]*3, 'wrong pre-upload windows')
    else:
        require(instances[0]['t'] < start < releases[0]['t'] and
                (reads[0]['time'] < releases[0]['t'] < reads[15]['time'] if mode == 21 else
                 reads[15]['time'] < releases[0]['t']), 'unexpected original stream lifetime')
    result = []
    for k, want in ((0, px0), (15, px15)):
        group, packet = frames.selected(groups, slots, k, reads[k])
        record = frames.load(k, reads[k], packet, jobs, writes, start, stop)
        frames.earlier_planes(lines, reads[k]['pair'], record['queued'], packet['ns'])
        require(group == k//3 and packet['ordinal'] == k+3
                and consumption(root, lines, record, reads[k]) == want, 'wrong source')
        if want:
            require(start < record['raw_time'] < record['load'] and (not stop or record['load'] < stop)
                    and (narrow if mode == 10 else wide)[0]['time'] <= record['raw_time'], 'outside recording')
        result.append(dict(packet=k+3, queued=record['queued'], consumed=record['consumed'],
                           descriptor=record['descriptor'], pair=reads[k]['pair']))
    if mode == 10:
        require(result[1]['queued']['fe'] == 68 and wide[67]['time'] < start, 'missing old W1 counterexample')
    return dict(name=name, accepted=len(entries), windows=loads, wide=len(wide), narrow=len(narrow), reads=result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=('C1.70', 'C1.62'))
    parser.add_argument('master', type=Path)
    parser.add_argument('captures', nargs='*', type=Path, help='original named capture directories')
    args = parser.parse_args()
    image = args.master.read_bytes()
    print(json.dumps(rom(image, args.build), sort_keys=True))
    for root in args.captures:
        require(root.name in BOOTS and 'C1.'+root.name[1:3] == args.build, 'unknown run or build')
        print(json.dumps(audit(root, root.name, image), sort_keys=True))


if __name__ == '__main__':
    main()
