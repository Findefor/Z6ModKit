"""Recheck compact, sealed withdrawal experiments. Not a movie verifier."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import check_nikon_decision_graph as graph
import check_nikon_lifecycle as life
import check_nikon_producer as producer
from check_nikon_panel import MASTER, digest, require
from check_nikon_stream_order import timeline
from relink_nikon_routes import EXTRA, HASH
from run_nikon_ddc import host_status
import trace_nikon_decision as decision

# Seal the filtered instruction stream, including its final fixture. Hashes
# scope these rechecks; they are not evidence of an unobserved operation.
SEALED = {
    '170F34': ('34', 6, 0, '7b8329a0ea9a05c8352a41bcadde397eadecb51f2f728244425beca88ff179f6'),
    '170F32': ('32', 6, 0, '2a338582b8bd32af053f7f33ad4f947d825355268fa4172dfe6aae32feb97212'),
    '170A0': ('source', 4, 0, '7d1acb7bc4ebc28c821a037d4eff4989e837bb1f3e6289e995f8d5d0b02073ea'),
    '170A1': ('source', 4, 1, '77086b21886531467d14226cd4eb8c0d5f65ea5e6adacdbbc7ba3aedc25c27c1'),
    '162R0': ('source', 4, 0, '39cfaaa6d998b70f8715dcb9d42853a560ddf8ed682d3af078d6d64386a455a1'),
    '170A0r': ('source', 4, 0, 'f6d1f8177a8103e79d71fc8ee69c71656c35c5983af06872b4d22b8f7f0d20e4'),
    '170V32': ('source32', 4, 0, 'd9b52a6919e4f29dbb43e886dad06f0637bad10fcb8ff21ecb25ebf3a4b53b17'),
    '162R1': ('source', 4, 1, 'e631d19a751126c211e270928a6f7df966b35bc4e041d682d2141582bc8e6901'),
    '162V32': ('source32', 4, 0, '6745e22af9fceb2d47a5a59fa5478c216977b11f8c857f24a041c501ee74442b'),
}


def observations(root, name):
    folder = root/name
    lane, mode, request, saved = name[:3], *SEALED[name][:3]
    build = 'C1.'+lane[1:]
    log = folder/'points.log'
    require(digest(log) == SEALED[name][-1], 'different guest or observation')
    lines = log.read_text().splitlines()
    cfg = json.loads((folder/'fixture.json').read_text())
    require(json.loads(lines[-1]) == cfg and cfg['build'] == build
            and cfg['binary'] == HASH[mode] and cfg['master'] == MASTER[lane]
            and cfg['arm'] == 'drop' and not cfg['dump_w1'] and cfg['end_at'] == 48
            and cfg['schedule'] == ('single_162' if lane == '162' else 'same_pair')
            and host_status(cfg) == 'PASS', 'changed fixture or host failure')
    require([l for l in lines if l.startswith('Case: ')] ==
            ['Case: '+build+' defaults', 'Case: '+build+' record'], 'not one boot')
    lines = lines[lines.index('Case: '+build+' record'):]
    require([l for l in lines if l.startswith('LAB-HPD ')] ==
            ['LAB-HPD 1 22000', 'LAB-HPD 0 36000'], 'different sink schedule')
    require(dict(cfg['settings']) == {0xc01: 1, 0xc02: request, 0xc1e: 1, 0xc1f: 0,
                                    0x126d: 0, 0x126e: 1, 0x12a4: 0, 0x100: saved},
            'different stored input')
    for f, h in cfg['final'].items():
        if not f.endswith('.MOV'):
            require(f in ('ddc.jsonl', 'events.jsonl', 'run.json')
                    and digest(folder/f) == h, 'foreign guest ledger')
    events, trace = ([json.loads(v) for v in (folder/f).read_text().splitlines()]
                     for f in ('events.jsonl', 'ddc.jsonl'))
    rows = life.bind(lines, trace, cfg['sites'], cfg['cells'], [e for e in events if e[0] == 'key4'])
    return cfg, lines, rows, timeline(rows, trace)


def core(lines, first, last, pcs):
    return [h for h in graph.between(lines, first, last, pcs) if not h['cpu']]


def check_match(vic, index, match, result, published):
    slot = {34: 4, 32: 8}[vic]
    r = match['regs']
    require(match['stack'][slot:slot+2] == [vic, 1] and r[1] == index
            and r[7] == r[12] == result['regs'][0] == result['regs'][9]
            == published['regs'][9] == vic and result['regs'][13] == r[13]+0xfc,
            'advertised but not selected')


def sink(lines, build, vic, request):
    i = int(build == 'C1.62')
    _, _, setter, template, routes = graph.RATE[build]
    test, fallback, six, _, write, _ = routes[1]
    convert = (0x1063a38e, 0x1063e8b6)[i]
    match, result, published = EXTRA[i][2:5]
    connected = [test, test+4, test+8, convert, test+12]+([six] if vic == 32 else [])+[write]
    low = [test, test+4, fallback, six, write]
    stores = [setter+0x36, setter+0x3a]
    group = core(lines, 0, len(lines), connected+low+stores)
    starts = [j for j, r in enumerate(group) if r['pc'] == test]
    j = max(k for k, off in enumerate(starts) if group[off+1]['regs'][0] == 1)
    starts.append(len(group))
    high, drop = [group[starts[k]:starts[k+1]] for k in (j, j+1)]
    # A changed monitor can cause a second connected setter via another caller.
    # Require the same output value there; don't splice it into the first getter.
    code, nominal = (6, 24) if vic == 32 else (4, 30)
    for seq, expected, value in ((high, connected, code), (drop, low, 6)):
        # The same epilogue is also reached without a template store.
        seq[:] = [h for j, h in enumerate(seq) if h['pc'] != stores[1] or seq[j-1]['pc'] == stores[0]]
        if len(seq) > len(expected)+2:
            tail = seq[len(expected)+2:]
            require([h['pc'] for h in tail] == [convert]+stores
                    and tail[0]['regs'][0] == vic and tail[1]['regs'][6] == code
                    and graph.sample_rate(lines, tail[2], template, template+40)[0] == code,
                    'other VIC or intervening template change')
            del seq[len(expected)+2:]
        require([h['pc'] for h in seq] == expected+stores
                and len({h['regs'][13] for h in seq[:-2]}) == 1
                and seq[-3]['regs'][0] == seq[-2]['regs'][6] == value
                and seq[-2]['regs'][1] == template
                and graph.sample_rate(lines, seq[-1], template, template+40)[0] == value,
                'different getter, writer or template')
    require([h['regs'][0] for h in high[1:5]] == [1, vic, vic, nominal]
            and high[3]['regs'][14] == test+13 and drop[1]['regs'][0] == 0
            and graph.sample_rate(lines, drop[-2], template, template+40)[0] == code,
            'different connected VIC or fallback')
    hit = core(lines, 0, high[0]['index'], [match, result, published])[-3:]
    require([h['pc'] for h in hit] == [match, result, published], 'missing original chooser')
    check_match(vic, {(6, 34): 8, (6, 32): 0, (4, 34): 0, (4, 32): 9}[request, vic], *hit)
    if not i:
        require(hit[0]['regs'][4] == (0x1093b594 if request == 6 else 0x1093b214),
                'different priority table')
    timing = [l.split() for l in lines if l.startswith('TP ') and 32e9 < int(l.split()[1]) < 36e9]
    periods = sorted({int(l[-1]) for l in timing if l[2] == 'sif'})
    raw = [int(l[1]) for l in timing if l[2] == 'raw']
    fps = {6: 24, 4: 30}[request]
    require(periods and all(abs(t*fps-1001000000) < 1000000 for t in periods)
            and raw and raw == sorted(set(raw)),
            'different sensor timing')
    return dict(vic=vic, nominal=nominal, period=periods, raw=len(raw), codes=[code, 6])


def extra(lines, row, tag):
    fields = lines[row['index']+2].split()
    require(fields[:2] == [tag, '%x' % row['pc']], 'unbound memory observation')
    return [int(v, 16) for v in fields[2:]]


def comparisons(lines, build):
    times = [n for n, l in enumerate(lines) if l.startswith('TP ')
             and 35900 <= int(l.split()[1])//1000000 < 37800]
    s = decision.SITES[build]
    groups = list(decision.calls(lines[times[0]:times[-1]], s))
    return [(times[0]+g[0].line-1, g) for g in groups]

def priority(image, build, fhd24=False):
    """Run the original priority matcher over local descriptor lists, not a guest."""
    from analyze_frame_producer import BUILDS, STACK
    from trace_mipu_wait import WaitTrace, R4
    from unicorn.arm_const import (UC_ARM_REG_R1 as R1, UC_ARM_REG_R6 as R6,
                                   UC_ARM_REG_R8 as R8, UC_ARM_REG_R9 as R9)
    t = WaitTrace(image, BUILDS[build][1])
    entry = 0x10657d00 if build == 'C1.70' else 0x1065aa50
    table = 0x1093b214 if build == 'C1.70' else 0x10938684
    if fhd24:
        require(build == 'C1.70', 'no 24p verification on this build')
        table = 0x1093b594
    both = (32, 0, 1) if fhd24 else (34, 0, 1)
    for enabled, expected in (((), (3, 16, 0)), ((34,), (34, 8 if fhd24 else 0, 1)),
                              ((32, 34), both), ((32,), (32, 0 if fhd24 else 9, 1))):
        for j, v in enumerate([16, 31, 34, 33, 32, 5, 20, 4, 19, 3, 18]+[0]*9):
            t.put(STACK+8*j, 'II', v, int(v in enabled))
            t.put(STACK+0xa0+4*j, 'I', STACK+8*j)
        t.run(entry, 1, regs=((R4, table), (R9, 3),
                              (R6, STACK+0x200), (R8, 0)), stop=entry+0x64)
        require((t.cpu.reg_read(R9), t.cpu.reg_read(R1), t.unpack(STACK+0x200, 'I')[0])
                == expected, 'different HDMI priority search')


def components(lines, build, end, snap, image, source):
    """Trace the last movie load, not the adjacent still-profile load."""
    i = int(build == 'C1.62')
    site = EXTRA[i]
    cache = (0xc2990c56, 0xc298df96)[i]
    new = snap.new+0x50a
    values = graph.between(lines, 0, end, site[5:18])
    j = max(j for j, r in enumerate(values) if r['pc'] == site[7] and r['regs'][0] == cache)
    fetch, slot, before, after = values[j-2:j+2]
    frame = values[-5:]
    require([r['pc'] for r in (fetch, slot, before, after)] == list(site[5:9])
            and all(r['cpu'] == 1 for r in (fetch, slot, before, after))
            and fetch['regs'][:3] == [0xe01, slot['regs'][13], 0x54]
            and slot['regs'][2] == 1 and slot['stack'][:2] == [0x4e415453, 0x44524144]
            and before['regs'][1:3] == [slot['regs'][13]+0x1a, 18],
            'not movie STANDARD')
    control, prior = 0x84888c80, 0x80808080
    load = extra(lines, slot, 'RC39')
    pair = [slot['regs'][13]+0x1a, control]
    require(load == pair*2 and extra(lines, before, 'RC39') == pair+[cache, prior]
            and extra(lines, after, 'RC39') == pair+[cache, control]
            and [r['pc'] for r in frame] == [site[k] for k in (9, 12, 13, 14, 15)]
            and frame[0]['index'] > after['index'] and not any(r['cpu'] for r in frame),
            'foreign cache, branch or overwrite')
    field, copy, done, joined, guard = [extra(lines, r, 'RC39') for r in frame]
    require(field[1] & 255 == 1 and copy[:3] == [cache, control, new]
            and frame[1]['regs'][:3] == [new-26, cache-26, 0x2a4]
            and done == joined == [new, control]*2 and guard[1:] == [0, new, control]
            and snap.candidate[0x50a:0x50e] == control.to_bytes(4, 'little')
            and snap.prior[0x50a:0x50e] == prior.to_bytes(4, 'little'),
            'different component transfer')
    tone = (0x10355838, 0x103548fc)[i]
    depth, log = core(lines, 0, end, [tone, tone+18])[-2:]
    require([depth['pc'], log['pc']] == [tone, tone+18]
            and depth['regs'][4] == log['regs'][4] == snap.new+0xac
            and depth['regs'][0] == snap.candidate[0x46c] == 1
            and log['regs'][0] == snap.candidate[0x46e] == 0, 'foreign depth or log writer')
    if source:
        a, b = graph.between(lines, 0, fetch['index'], (0x103d85f4, 0x103d85f8) if i else
                             (0x103d9424, 0x103d9428))[-2:]
        dest, src, count = a['regs'][:3]
        pos = src-0x10020000
        require(a['cpu'] == b['cpu'] == 1 and dest == cache and src == a['regs'][4]+2
                and count == 18 and pos >= 0 and image[pos:pos+4] == b'\x80'*4
                and extra(lines, b, 'RC39') == [cache, prior]*2, 'missing initial movie load')
        return hex(src)


def factor(image, s, g):
    (pre, post, cmp, ret), body = decision.bind(g, s)
    observed = decision.audit(g, s, image)
    snap = cmp.snap
    def trial(base, donor, indexes):
        new = bytearray(base)
        for k in indexes:
            new[k] = donor[k]
        _, _, result, _ = decision.replay(image, s, snap._replace(candidate=bytes(new)), body[0])
        return result

    # A short-circuit component comparison can hide later bytes from
    # the original trace. Test all three even when only +50B was read.
    offsets = (0x50b, 0x50c, 0x50d, 0x46e, 0xd4)
    independent = [trial(snap.prior, snap.candidate, [offset]) for offset in offsets]
    matched = trial(snap.candidate, snap.prior, offsets)
    return dict(result=observed['result'], partial=observed['partial'], phase=observed['phase'],
                route=observed['route'], independent=independent, matched=matched,
                sets=observed['set_at'], d4=observed['factors']['d4'])

def decision_path(lines, build, image, mode, codes):
    s = decision.SITES[build]
    groups = comparisons(lines, build)
    records = []
    for pos, group in groups:
        (pre, post, cmp, ret), body = decision.bind(group, s)
        p = pre.snap
        if p.d[3] != 21:
            continue
        def fields(snap):
            return [[b[0xac], b[0xd4], b[0x46e], b[0x50b:0x50e].hex()]
                    for b in (snap.prior, snap.candidate)]
        if fields(p)[0] == fields(p)[1]:
            continue
        data = factor(image, s, group)
        if p.prior[0x50b] != p.candidate[0x50b]:
            fmt = s.entry+0x2ac
            calls = {h.pc: h.regs[0] for h in group}
            require(calls[fmt] == 1 and p.d[0x14] == 0 and calls[fmt+26] == 0
                    and calls[fmt+34] == p.d[0x12] and post.regs[0] == int(p.d[0x12] >= 2),
                    'different partial gate')
        if post.regs[0]:
            # Same original comparator, on the *earlier* blocks in isolation.
            # Not a new execution path of the guest.
            data['unmerged'] = decision.replay(image, s, p, body[0])[2]
        data.update(pre=fields(p), compared=fields(cmp.snap))
        if p.prior[0x50b] != p.candidate[0x50b]:
            data['source'] = components(lines, build, pos, p, image, mode.startswith('source'))
        records.append(data)
    require(records and [v[1] for v in records[0]['pre']] == codes, 'unbound rate change')
    return records

def withdrawal(lines, build, saved, pilot):
    from run_nikon_panel import POINTS
    from check_nikon_output import SITES
    i = int(build == 'C1.62')
    sites = {k: v[i] for k, v in POINTS.items()}
    cmp = sites['compare']
    early = sites['early']
    connected, pos = [h for h in core(lines, 0, len(lines), [cmp]) if h['regs'][6] in (3, 4)]
    live = extra(lines, connected, 'DS39')
    require(connected['regs'][5:9] == [2, 3, 1, 2-saved] and live[0] == saved
            and live[2] & 255 == 0 and live[-3:] == [0, 2, 1], 'different connected override')
    begin = pos['index']
    vals = extra(lines, pos, 'DS39')
    out = 1 if saved else 2
    require(vals[0] == saved == vals[2] & 255 and vals[-3:] == [0, 2, 0]
            and pos['regs'][5:9] == [out, 4, 0, 2], 'not a saved low-link decision')
    first, second = core(lines, 0, begin, [sites['first'], sites['second']])[-2:]
    flag, result = core(lines, begin, len(lines), [cmp+32, early-230])[:2]
    require([first['pc'], second['pc'], flag['pc'], result['pc']] ==
            [sites['first'], sites['second'], cmp+32, early-230]
            and first['regs'][0] == 0 and second['regs'][0] == 1-saved
            and flag['regs'][9] == result['regs'][0] == saved
            and len({h['regs'][13] for h in (first, second, pos, flag)}) == 1,
            'different predicates or flag')
    after = core(lines, begin, len(lines), [early, sites['late'], sites['clear'], sites['clear']+2])
    sender, write, read = after[:3]
    mask = 3 if saved else 2
    require([r['pc'] for r in (sender, write, read)] ==
            [early if saved else sites['late'], sites['clear'], sites['clear']+2]
            and write['regs'][4] == SITES[build].template and write['regs'][6:8] == [0, mask]
            and write['lane'] == (4 if saved else 5) and read['lane'] == write['regs'][0] == 1-saved,
            'not a consumed disable')
    end = read['index']
    if not pilot:
        chain = [l.split() for l in lines[sender['index']:end+3]
                 if l.startswith(('LN callback ', 'LN packet ', 'LN update ', 'LN template ', 'LN stored '))]
        require([h[1] for h in chain] ==
                ['callback', 'packet', 'update']+['template']*(1+saved)+['stored']
                and chain[0][2:4] == ['1', '0'] and chain[1][2:4] == ['0', '0']
                and int(chain[1][-2], 16) == SITES[build].disable+1
                and all(int(v, 16) == mask for v in (chain[0][-1], chain[1][-1], chain[2][-2]))
                and [r[-4:] for r in chain[3:-1]] == (
                    [['3', '0', '5', '4'], ['3', '0', '4', '0']] if saved else [['2', '0', '5', '1']])
                and int(chain[-1][-1], 16) == read['lane'], 'foreign callback or packet')
    if saved:
        guard = early-44
        getter, status = EXTRA[i][-2:]
        take, captured, gate, second_read, allowed, low = (
            next(h for h in core(lines, begin, sender['index'], [pc])
                 if not lr or h['regs'][14] == lr) for pc, lr in
            ((getter, guard-0x47), (guard-0x48, 0), (guard, 0),
             (status, guard+7), (guard+6, 0), (guard+24, 0)))
        dispatch, returned, low_again, work = core(lines, sender['index'], len(lines),
                                                   [sites['mask'], early+4, early+10, early+28])[:4]
        require([dispatch['pc'], returned['pc'], low_again['pc'], work['pc']] ==
                [sites['mask'], early+4, early+10, early+28] and dispatch['stack'][2] == 3
                and returned['regs'][0] == 1 and low_again['regs'][0] == 0 and work['regs'][0] == 2
                and not core(lines, work['index'], len(lines), [early+32, early+40, early+44]),
                'different synchronous completion or postwork')
        require(extra(lines, take, 'DS39')[1] >> 8 & 255 == captured['regs'][0] == gate['regs'][6] == 0
                and extra(lines, gate, 'DS39')[1] >> 8 & 255 == 1
                and extra(lines, second_read, 'DS39')[6] == 2 and allowed['regs'][0] == 1
                and low['regs'][0] == 0 and sender['regs'][:3] == [1, 1, 0]
                and all(h['pc'] != sites['late'] for h in after), 'different early gate')
    else:
        call, ret = core(lines, sender['index'], end, [sites['late_result'], sites['disable']])[-2:]
        require(call['regs'][0] == 0 and ret['regs'][:3] == [0, 1, 0], 'late send without low link')
    return dict(selected=out, phase=pos['phase'], registered=pos['registered'],
                mask=mask, cleared=graph.bracket(lines, end))


def boot(root, name, image):
    mode, rate, saved, _ = SEALED[name]
    cfg, lines, rows, time = observations(root, name)
    build = cfg['build']
    require(sha256(image).hexdigest() == cfg['master'], 'wrong master')
    display = withdrawal(lines, build, saved, name == '170F34')
    rate_data = sink(lines, build, 32 if mode.endswith('32') else 34, rate)
    paths = decision_path(lines, build, image, mode, rate_data['codes'])
    reads = [l.split() for l in lines if l.startswith('PX ') and ' read ' in l]
    require([int(r[3]) for r in reads[:2]] == [0, 12 if rate == 6 else 15]
            and all(len(r[-1]) == len(r[-2]) == 64 for r in reads[:2]), 'missing encoder reads')
    loads = [] if name == '170F34' else producer.windows(lines, build, image)[-2:]
    if loads:
        require([r[2] for r in loads] == ['nlog', 'off'], 'wrong uploads')
    stop = [r['t'] for r in rows if r['tag'] == 'finished' and r['t'] > time['start']]
    movies = [v for k, v in cfg['final'].items() if k.endswith('.MOV')]
    if name != '162R0':
        first = paths[0]
        restarted = [r for r in rows if r['tag'] == 'refresh' and r['t'] > time['start']]
        require(not stop and not movies and time['release'] < time['start']
                and time['start_log'] == 0 and not time['upper_log']
                and first['phase'] == 0 and first['route']['accepted'] == first['result'] == 1
                and all(v['matched'] == v['partial'] == 0 for v in paths)
                and (not loads or loads[-1][1] < int(reads[0][1])*1000000)
                and restarted and all(r['frame34'][2] == 10 for r in restarted), 'different restart')
        if rate == 4 and mode == 'source':
            require(time['release'] < time['keys'][0] and first['independent'] == [0, 0, 0, 0, 1]
                    and first['d4'] == {'4': 0, '6': 1}
                    and paths[1]['pre'][1][0] == 1-saved, 'not isolated rate-first release')
        else:
            require(first['independent'] == [1, 1, 1, 1, int(mode == '34')]
                    and first['d4'] == {'4': 1, '6': 1}, 'different component predicates')
        if name == '162V32':
            require(display['cleared'][1] < time['intent'] < time['release']
                    and [h[0] for h in first['pre']] == [5, 1], 'different early clearance')
        if name == '170V32':
            require(time['intent'] < time['release'] < display['cleared'][0]
                    and first['pre'][0][0] == first['pre'][1][0] == 5,
                    'did not survive intent with unchanged mask')
    else:
        verify_recording(paths, loads, reads, time, stop, movies, display)
    return dict(name=name, host='PASS', times=time, output=display, sensor=rate_data,
                comparisons=len(paths), first=paths[0], last=paths[-1], rgb=loads,
                read_ms=[int(v[1]) for v in reads[:2]], stop=stop, movies=movies)


def contrast(a, b, delta):
    """Same schedule and setup. Never use one boot to supply another's observations."""
    expected = dict(a, final=b['final'])
    if delta == 'sink':
        require(a['binary'] != b['binary'], 'no sink contrast')
        expected.update(binary=b['binary'])
    elif delta == 'choice':
        require(a['initial']['flash.img'] != b['initial']['flash.img']
                and a['settings'][-1] == [256, 0], 'no journal contrast')
        expected.update(settings=a['settings'][:-1]+[[256, 1]],
                        initial=dict(a['initial'], **{'flash.img': b['initial']['flash.img']}))
    else:
        require(delta == 'repeat', 'unknown contrast')
    require(expected == b, 'other boot inputs changed')


def pairs(root, build):
    cases = ([('170F34', '170F32', 'sink'), ('170A0', '170A1', 'choice'),
              ('170A0', '170A0r', 'repeat'), ('170A0', '170V32', 'sink')]
             if build == 'C1.70' else [('162R0', '162R1', 'choice'), ('162R0', '162V32', 'sink')])
    for n, m, delta in cases:
        contrast(*(json.loads((root/k/'fixture.json').read_text()) for k in (n, m)), delta)
        require((root/n/'stream.json').read_bytes() == (root/m/'stream.json').read_bytes(),
                'different stream inputs')


def verify_recording(paths, loads, reads, time, stop, movies, display):
    require(len(paths) == 17 and display['phase'] == 3 and display['registered'] == 1
            and paths[-1]['compared'] == [[1, 6, 1, '808080']]*2, 'different active sequence')
    require(time['keys'][1] < time['start'] < time['clear'] < time['release']
            and time['upper_log'] == time['start_log'] == 1
            and all(v['phase'] == 3 and v['partial'] == v['unmerged'] == 1
                    and v['result'] == 0 for v in paths)
            and [v['route']['selector'] for v in paths] == [21]*(len(paths)-1)+[10],
            'not the active merge')
    require(time['start'] < int(reads[0][1])*1000000 < display['cleared'][0]
            and time['release'] < int(reads[1][1])*1000000 < loads[1][0]
            and reads[1][-2:] == [sha256(bytes(1920*h)).hexdigest() for h in (1080, 540)],
            'different second input')
    require(len(stop) == 1 and movies == ['dc6b3cdc4b3e7e9babde8ee631dfd5b64c2d74644b5dc6a51af9100423b505d0'],
            'different shutdown or MOV')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=decision.SITES)
    parser.add_argument('master', type=Path)
    parser.add_argument('root', type=Path)
    args = parser.parse_args()
    image = args.master.read_bytes()
    decision.static_check(image, args.build)
    priority(image, args.build)
    if args.build == 'C1.70':
        priority(image, args.build, fhd24=True)
    pairs(args.root, args.build)
    for name in SEALED:
        if 'C1.'+name[1:3] == args.build:
            print(json.dumps(boot(args.root, name, image), sort_keys=True))


if __name__ == '__main__':
    main()
