"""Audit one display decision, or the two matched Off inputs. No cross-boot event joins."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

import check_nikon_decision_graph as graph
import check_nikon_lane as lane
import check_nikon_producer as prod
import check_nikon_stream_cfg as cfg35
from check_nikon_producer import ddc, fidelity, one, pick, require
from relink_nikon_display import EXPECTED, cadence
import run_nikon_display24 as fhd
import trace_nikon_decision as decision
import trace_nikon_display as rom

WIRE = '3a494c13968cf2c12e791d3637df2ebd3f0923decae8ef827164f28b48d5e00b'
CFG_DIGEST = "3c435c5e308826ed816bc987b899506a60dc207f659c03463b9f7a6914aa8fba"
PASSIVE = ('EV37 ', 'SC35 ', 'IN35 ', 'VC35 ', 'IF35 ')
DECISION = ('DC36 ', 'DH36 ', 'CF36 ', 'SC36 ')


def observe(root, build, case, binary=EXPECTED):
    extra = {**prod.OWNER, **prod.TASK, **cfg35.SITES} if case in ('F', 'C') else {}
    with patch.object(prod, 'EXPECTED', binary):
        cfg, folder, lines, rows = prod.observed(root, build, extra)
    run = json.loads((folder/'run.json').read_text())
    schedule = dict(A='after_wide', B='after_wide', R='single_162',
                    F='same_pair', C='same_pair')[case]
    settings = fhd.request if case == 'F' else ddc.request
    require((case in ('A', 'B') or build == ('C1.62' if case == 'R' else 'C1.70'))
            and cfg['settings'] == list(map(list, settings(1, 10, 'off' if case in ('A', 'B') else 'nlog')))
            and cfg['arm'] == ('late' if case == 'A' else 'drop')
            and cfg['schedule'] == schedule and run['keys'] == {**ddc.SCHEDULES, **prod.KEYS}[schedule]
            and ddc.host_status(cfg) == 'PASS' and cfg['qemu_exit'] == [['defaults', 0], ['record', 0]]
            and [l for l in lines if l.startswith('LAB-HPD ')] ==
            ['LAB-HPD 1 22000', 'LAB-HPD %d 36000' % (case == 'A')]
            and not any(l.startswith(('DC36 fault', 'LN fault', 'PR ', 'BR ', 'EV37 fault')) for l in lines),
            'foreign schedule, inputs or observer')
    require(binary in (prod.EXPECTED, graph.CADENCE, EXPECTED)
            and any(l.startswith('EV37 ') for l in lines) == (binary == EXPECTED)
            and any(l.startswith('SC36 ') for l in lines) == (binary != prod.EXPECTED),
            'wrong passive markers')
    manifest = (root/'replay/stream.json').read_bytes()
    require(sha256(manifest).hexdigest() == (CFG_DIGEST if extra else WIRE), 'foreign event schedule')
    trace = list(map(json.loads, (folder/'ddc.jsonl').read_text().splitlines()))
    prod.verify_transport(trace[:next(j for j, r in enumerate(trace) if r[0] == 'handler')+1])
    if not extra:
        prod.verify_flow(run['events'], build)
    if case == 'R':
        graph.overlap(rows, prod.verify_flow(run['events'], build), prod.life.decisions(trace, False))
    return cfg, folder, lines, rows


def common(lines, sites):
    for line in lines:
        if line.startswith(PASSIVE) or ' s of wall time for ' in line or line.startswith('{"arm"'):
            continue
        if line.startswith(DECISION) and line.split(' ', 2)[1] not in sites:
            continue
        yield line


def shared_sites(cfg):
    """Use the original probe's full address set, not just PCs it happened to log."""
    if cfg['binary'] == prod.EXPECTED:
        return set()
    probe = cadence.probe
    i = int(cfg['build'] == 'C1.62')
    pcs = set(probe.POINTS[i] + cadence.POINTS[i])
    for table in (probe.OWNER, probe.TASK, probe.ROUTE, probe.WIDE):
        pcs.update(pair[i] for pair in table.values())
    for start, end in probe.WINDOWS[i] + cadence.WINDOWS[i]:
        pcs.update(range(start, end, 2))
    return {f'{pc:x}' for pc in pcs}


def parity(control, observed):
    cfg, original, baseline, _ = control
    test, current, live, _ = observed
    require(cfg['binary'] in (prod.EXPECTED, graph.CADENCE)
            and test['binary'] == EXPECTED and {**cfg, 'binary': EXPECTED} == test,
            'different fixture, guest ledgers or final MOV')
    sites = shared_sites(cfg)
    require(not any(l.startswith(PASSIVE) or
                    (l.startswith(DECISION) and l.split(' ', 2)[1] not in sites) for l in baseline),
            'foreign probe in baseline')
    require(all((original/name).read_bytes() == (current/name).read_bytes()
                for name in ('run.json', 'ddc.jsonl', 'events.jsonl')), 'different guest ledger')
    base = list(common(baseline, sites))
    require(base and base == list(common(live, sites)), 'different underlying record')
    return len(base)



def instance(lines, rows, build, begin, end, after=31_500_000_000):
    """The first and second Off streams may reuse both job and MIPU pointers."""
    reg = graph.registration(rows, build, end['t'], after=after, mode=11)
    require(end['regs'][0] == 9 and end['registered9'] == 1
            and reg['init'] == begin['t'], 'missing or competing job 9')
    reg['release'] = end['t']
    reg['samples'] = graph.continuous(lines, rows, build, reg, graph.anchor(lines, end)['index'])
    return reg


def admitted(rows):
    a, b = [s for s in pick(rows, 'key') if s['args'] == [0, 1]]
    cond, start, stop = [one(rows, k) for k in ('condition', 'accepted', 'finished')]
    phases = pick(rows, 'phase')
    require([p['phase'] for p in phases] == list(range(8))
            and 35*prod.NS <= a['t'] < cond['t'] < start['t'] < phases[2]['t'] < prod.EDGE
            and cond['regs'][0] == 1 and start['phase'] == 2 and b['phase'] == 3
            and 38*prod.NS <= b['t'] < phases[3]['t'] < stop['t'] < phases[4]['t']
            and stop['phase'] == 4 and all(s['0x3300'] and s['0x1688'] == 0
                                          for s in rows if a['t'] <= s['t'] <= stop['t']),
            'not one admitted wide Off recording at the edge')
    return dict(start=start['t'], active=phases[2]['t'], button=b['t'], stop=stop['t'],
                idle=phases[-1]['t'])


def paired_inputs(a, b):
    """Compare the full common trace before the input, without equating later clocks."""
    c, _, before, _ = a
    d, _, after, _ = b
    require(c['arm'] == 'late' and d['arm'] == 'drop'
            and {**c, 'arm': 'drop', 'final': d['final']} == d, 'not a one-input pair')
    end = before.index('LAB-HPD 1 36000')
    require(end > 0 and end == after.index('LAB-HPD 0 36000')
            and before[:end] == after[:end], 'diverged before the edge')
    return end


def off(capture, arm):
    config, folder, lines, rows = capture
    build = config['build']
    image = prod.master(folder, build)
    n = [s for s in rows if s['t'] > 31_500_000_000]
    report = admitted(n)
    first, restart = pick(n, 'stream_init')[:2]
    release = pick(n, 'stream_end')[0]
    reg = instance(lines, rows, build, first, release)
    epochs = prod.cycles(lines, int(build == 'C1.62'), prod.windows(lines, build, image))
    refresh = [r for r in pick(n, 'refresh') if r['phase'] == 3]
    require(refresh and all(r['frame34'][2] == 11 and r['frame34'][7:9] == [5, 0] for r in refresh)
            and release['phase'] == 6 and restart['registered9'] == 0
            and restart['regs'][:2] == first['regs'][:2]
            and reg['publish'] < epochs[0]['t'] < report['start'] < report['stop']
            < release['t'] < epochs[0]['end'] < report['idle'] < restart['t'] < epochs[1]['t']
            and epochs[0]['name'] == epochs[1]['name'] == 'off', 'lost or reused active Off source')
    report.update(job=reg, restart=restart['t'], refresh=len(refresh), request_end=epochs[0]['end'])
    active = [g for g in span(lines, build, first, release) if g[0].snap.d[0x12] == 3]
    report['active_keep'] = off_keep(active, decision.SITES[build])
    require(len(active) == len(refresh), 'different phase-three coverage')
    report['matrix'] = isolated(image, build, active[0][0].snap)
    require(report['matrix'] == [[0, 5, 11], [0, 1, 10], [1, 5, 10], [1, 1, 10],
                                 [65536, 5, 21], [65536, 1, 10]], 'unexpected Off selector')
    report['lane'] = worker(lines, rows, build, arm)
    if arm == 'B':
        handler, fall = one(n, 'handler'), one(n, '0x3300')
        again = pick(n, 'stream_end')[1]
        require(handler['phase'] == 3 and handler['0x3300'] == 1 and fall['phase'] == fall['0x3300'] == 0
                and prod.EDGE < handler['t'] < report['button'] and report['idle'] < fall['t']
                < restart['t'] < report['lane']['disable'][0] < again['t'] < epochs[1]['end'],
                'not the deferred withdrawal')
        report.update(handler=handler['t'], fall=fall['t'],
                      replacement=instance(lines, rows, build, restart, again, release['t']))
        report.update(replaced(lines, rows, build, image, restart, again, report))
    else:
        require(not pick(n, 'handler') and not pick(n, '0x3300') and len(pick(n, 'stream_end')) == 1
                and all(s['0x3300'] for s in n), 'unexpected withdrawal')
    return report



def check_getter(call, wrapper, typed, result, branch, test, gate, live):
    """The same getter also runs in the rate builder and at earlier display sites."""
    sp = call['regs'][13]
    group = call, wrapper, typed, result, branch
    require([w['pc'] for w in group] == [test, gate, gate+6, gate+10, test+4]
            and all(a['index'] < b['index'] for a, b in zip(group, group[1:]))
            and all(w['cpu'] == 0 and w['phase'] == call['phase'] for w in group)
            and wrapper['regs'][13:] == [sp, test+5] and typed['regs'][0] == 0x3300
            and typed['regs'][13:] == [sp-8, test+5] and result['regs'][13] == sp-8
            and typed['stack'][1] == result['stack'][1] == test+5
            and branch['regs'][13] == sp and branch['regs'][0] == result['regs'][0] == live,
            'foreign 3300 caller or result')


def direction(lines, build, enabled, link):
    """Pair LN with the instruction at the same entry, not by (0,1,0) alone."""
    s = lane.SITES[build]
    api, cb, packet, store = ((s.enable_api, s.enable_callback, s.enable, s.set_bit) if enabled
                              else (s.disable_api, s.disable_callback, s.disable, s.clear_bit))
    prefix = 'LN api 0 %x %x ' % (enabled, link)
    positions = [i for i, l in enumerate(lines) if l.startswith(prefix)]
    require(len(positions) == 1, 'not a unique lane caller')
    j = positions[0]
    tags = ('api', 'callback', 'packet', 'update', 'template', 'stored')
    # Startup and the next request may be separated by several seconds.
    entries = []
    for k in range(j, len(lines)):
        if lines[k].startswith(tuple('LN '+tag+' ' for tag in tags)):
            entries.append(k)
            if len(entries) == 6:
                break
    require([lines[k].split()[1] for k in entries] == list(tags), 'overlapping lane transactions')
    def at(n, pc, cpu=0):
        pos = entries[n]
        words = [int(x, 16) for x in lines[pos].split()[3:]]
        w = graph.witness(lines, pos-2)
        require(w['pc'] == pc and w['cpu'] == cpu, 'unbound API, callback or packet')
        return w, words
    entry, a = at(0, api)
    callback, b = at(1, cb, 1)
    write, d = at(4, store)
    dispatch = api+(0x52 if enabled else 0x38)
    target = api-(0xab if enabled else 0xbd)
    sender = graph.between(lines, j, entries[1], [dispatch])
    readback = graph.between(lines, entries[4], entries[5]+1, [store+2])
    require(len(sender) == len(readback) == 1 and sender[0]['cpu'] == readback[0]['cpu'] == 0
            and sender[0]['regs'][0:2] == [sender[0]['regs'][13]+8, target]
            and sender[0]['stack'][2] == 2 and sender[0]['regs'][13] < entry['regs'][13]
            and write['lane'] == d[-2] and readback[0]['lane'] == write['regs'][0] == d[-1],
            'no mask-2 send or template readback')
    msg = [int(x, 16) for x in lines[entries[2]].split()[3:]]
    require(entry['regs'][:3] == [0, 1, 0] and entry['regs'][14] == link
            and a == [int(enabled), link, 0, 1, 0] and callback['regs'][:2] == [b[1], cb | 1]
            and b == [int(enabled), b[1], 2] and b[1] != msg[1]
            and msg == [int(enabled), msg[1], packet | 1, 2]
            and write['regs'][4] == s.template and d[1:] == [s.template, 2, int(enabled),
                                                               1 if enabled else 5, 5 if enabled else 1],
            'wrong lane direction, message or template')
    if not enabled:
        receive, _ = at(2, packet)
        require(receive['regs'][:2] == msg[1:3], 'unrelated disable packet')
    return entry, dict(api=hex(api), lr=hex(link), endpoint=hex(target),
                       callback=hex(b[1]), packet=hex(msg[1]),
                       template=hex(s.template), transition=d[-2:])


def output_switch(lines, build, before):
    """3/4 is an output request, not the current output code or the video mode."""
    i = int(build == 'C1.62')
    cmp_pc = (0x10634902, 0x10638e92)[i]
    changed = (0x10542aa8, 0x1053ef30)[i]
    call = (0x10542a7c, 0x1053ef04)[i]
    request = before[2]['regs'][0]
    # First predicate sets R7; the second can independently force output 2.
    # No-op switch must take the actual short return, not just miss the BL.
    pcs = [cmp_pc-64, cmp_pc-12, cmp_pc-2, cmp_pc, cmp_pc+32, call-122, call-16, changed]
    group = graph.between(lines, before[3]['index'], before[4]['index'], pcs+[call])
    require([w['pc'] for w in group] == pcs and all(w['cpu'] == 0 for w in group)
            and group[0]['regs'][0] == group[3]['regs'][7] == int(request == 3)
            and group[1]['regs'][0] == 1 and group[2]['regs'][5] == 0
            and group[3]['regs'][5] == group[3]['regs'][8] == 2
            and group[3]['regs'][6] == request and group[4]['regs'][9] == 0
            and all(w['regs'][13] == before[2]['regs'][13]-56 for w in group[:5])
            and all(w['regs'][13] == before[2]['regs'][13]-24 and w['regs'][4:7] == [0, 1, request]
                    for w in group[5:]),
            'different route change or earlier synchronous command')
    return dict(predicates=[group[0]['regs'][0], group[1]['regs'][0]],
                candidate=group[2]['regs'][5], output=[group[3]['regs'][8], group[3]['regs'][5]])


def worker(lines, rows, build, arm):
    builder, test, gate, _, off_api, on_api, lookup, switch = rom.SITES[build]
    e = lane.events(lines)
    pre = [item for item in e if item.low < prod.EDGE]
    activation = lane.producer(pre, build)
    enabled, enable = direction(lines, build, True, lane.CALLERS[build][1])
    require(pre[activation['stored']].high < prod.EDGE and enabled['pc'] == on_api,
            'unconfirmed enable')
    drop = arm != 'A'
    phase = 3 if arm == 'R' else 0
    target = [builder, test-0x30, test-14, switch, test-10, test, gate, gate+6, gate+10,
              test+4, test+6, test+0x18, test+0x78, test+0xc0, test+0x42, off_api, on_api]
    seen = graph.between(lines, 0, len(lines), target)
    calls = [w for w in seen if w['pc'] == test]
    require(len(calls) == 1+int(drop) and len([w for w in seen if w['pc'] == builder]) == len(calls),
            'missing or repeated display decision')
    checks = []
    for k, call in enumerate(calls):
        live = 1-k
        j = seen.index(call)
        before = [w for w in seen[:j] if w['pc'] in (builder, test-0x30, test-14, switch, test-10)][-5:]
        require([w['pc'] for w in before] == [builder, test-0x30, test-14, switch, test-10]
                and before[1]['regs'][0] != 5 and before[2]['regs'][:2] == [4-live, 1]
                and before[3]['regs'][14] == test-9 and before[-1]['regs'][0] == 0
                and all(v['cpu'] == 0 and v['regs'][13] == call['regs'][13] for v in before)
                and call['phase'] == (phase if k else 0), 'early switch, other task or phase')
        check_getter(*seen[j:j+5], test, gate, live)
        low, high = graph.bracket(lines, call['index'])
        snapshot = [r for r in rows if r['t'] <= low][-1]
        require(snapshot['0x3300'] == live and (low > prod.EDGE if k else high < prod.EDGE),
                'unbound live state')
        checks.append(dict(interval=[low, high], live=live, phase=call['phase'], mode=call['mode'],
                           outputs=output_switch(lines, build, before),
                           registered=call['registered'], route=before[2]['regs'][0], opt=before[1]['regs'][0]))
        if not k:
            connected = [v for v in seen[j+5:] if v['index'] < enabled['index']
                         and v['pc'] not in (gate, gate+6, gate+10)]
            require([v['pc'] for v in connected] == [test+6, test+0x18]
                    and connected[-1]['regs'][0] == 1 and connected[-1]['regs'][13] == call['regs'][13],
                    'missed connected route')
        else:
            api, stored = cfg35.disable(e, build)
            disabled, clear = direction(lines, build, False, cfg35.LINK[build][0])
            require([v['pc'] for v in seen[j+5:j+8]] == [test+0x78, test+0xc0, off_api]
                    and seen[j+7] == disabled and disabled['phase'] == phase
                    and disabled['regs'][13] == call['regs'][13]
                    and seen[j+6]['regs'][:3] == [0, 1, 0]
                    and low <= api.low and api.high <= stored.high, 'no same-stack disconnect')
            checks[-1].update(clear)
    result = dict(checks=checks, enable=enable)
    if drop:
        result.update(disable=[api.low, api.high], stored=[stored.low, stored.high])
    else:
        require(not any(x.low >= prod.EDGE and x.tag in ('api', 'callback', 'packet', 'update',
                                                         'template', 'stored') for x in e),
                'late or competing lane event')
    return result



def recovery(root, capture):
    """Re-establish all comparisons and their input provenance in this R itself."""
    config, folder, lines, rows = capture
    build = config['build']
    image = prod.master(folder, build)
    s = decision.static_check(image, build)
    report = graph.history(root, capture)
    report['lane'] = worker(lines, rows, build, 'R')
    release = one([r for r in rows if r['t'] == report['release']], 'stream_end')
    stop = graph.anchor(lines, release)
    report['samples'] = graph.continuous(lines, rows, build, report['job9'], stop['index'])
    group = prod.cycles(lines, 1, prod.windows(lines, build, image))[0]
    reset = next(i for i, l in enumerate(lines) if l.startswith(
        'IO34 expeed6.mipu 1 %d ' % group['reset']['t']))
    report['cancel'] = graph.cancellation(lines, build, stop, group, reset)
    selectors = graph.selection(rows, build, release)
    pair = graph.paired(lines, selectors, s, 3)
    for k, g in enumerate(pair):
        decision.recording(g, s, image, decision.audit(g, s, image), bool(k))
    rates = graph.rate_change(lines, build, selectors, report)
    require([v['code'] for v in rates] == [6, 6] and report['stored'] == report['lane']['stored']
            and report['admission']['start'] < rates[1]['interval'][0]
            < report['lane']['checks'][-1]['interval'][1] <= report['stored'][1]
            and report['lane']['checks'][-1]['registered'] == 1, 'wrong recovery clock')
    report['rates'] = rates
    report['posted'] = graph.command(lines, build, selectors[-1], stop, 10)
    report['active'] = graph.active_history(lines, rows, report, s, image)
    e = lane.events(lines)
    report['transfer'] = cfg35.pairs(rows, e, report['admission']['clear'], report['release'],
                                      cfg35.disable(e, build)[1], False)
    return report


def isolated(image, build, snap):
    """Evaluate the stock selector on copies of one Off input, outside the cold guest."""
    from check_nikon_stream_cfg import WaitTrace, REGISTRATION, initialise, BUILDS, CFG, R0, registers
    require(sha256(image).hexdigest() == BUILDS[build][0] and snap.d[0x12] == 3
            and snap.candidate[0xac] == 5 and not any(snap.candidate[0x46c:0x470]), 'not active wide Off')
    t = WaitTrace(image, BUILDS[build][1])
    initialise(t, REGISTRATION[build])
    d = decision.SITES[build].dispatcher
    output = []
    for tone in (0, 1, 0x10000):
        for flags in (5, 1):
            t.cpu.mem_write(d, snap.d)
            t.cpu.mem_write(CFG, snap.candidate)
            t.put(CFG+0xac, 'I', flags)
            t.put(CFG+0x46c, 'I', tone)
            t.run((0x10315a2c, 0x103150b8)[int(build == 'C1.62')], CFG)
            output.append([tone, flags, registers(t.cpu, R0)[0]])
    return output



def span(lines, build, begin, end):
    s = decision.SITES[build]
    a = graph.anchor(lines, begin)['index']
    z = graph.anchor(lines, end)['index']
    return list(decision.calls(lines[a:z], s))


def off_keep(groups, s):
    require(groups, 'no Off comparison')
    for g in groups:
        samples, _ = decision.bind(g, s)
        for w in samples:
            require(w.snap.d[3] == 11 and all(blob[0xac] == 5 and blob[0xd4] == 4
                    and not any(blob[0x46c:0x470]) for blob in (w.snap.prior, w.snap.candidate)),
                    'not wide Off on both inputs')
        require(samples[-1].regs[0] == 0 and g[-1].pc == s.exits[1]
                and decision.caller(g, s, samples[-1]) == dict(selector=11, changed=False),
                'another Off decision')
    return len(groups)


def replaced(lines, rows, build, image, restart, again, report):
    s = decision.static_check(image, build)
    groups = span(lines, build, restart, again)
    kept = off_keep(groups[:-1], s)
    g = groups[-1]
    result = decision.audit(g, s, image)
    p = g[0].snap
    selectors = pick([s for s in rows if s['t'] < again['t']], 'mode_input')[-4:]
    require(result['phase'] == again['phase'] == 0 and result['mode'] == 11
            and result['route'] == dict(kind=4, accepted=1, changed=True)
            and not result['partial'] and not result['prior_changes'] and not result['new_changes']
            and result['factors']['trials'] == {'0xd4': dict(old=4, new=6, matched=0, introduced=1)}
            and result['factors']['unused'] == 1 and result['factors']['equal'] == 0
            and p.prior[0xac] == 5 and p.candidate[0xac] == 1
            and [r['regs'][0] for r in selectors] == [groups[-2][0].snap.new]*2+[p.new]*2
            and selectors[-1]['regs'][14] == cfg35.LINK[build][3],
            'not the matched Off service path')
    events = lane.events(lines)
    _, after = cfg35.disable(events, build)
    seq = [r for r in events[events.index(after)+1:] if r.tag in ('copy', 'copied', 'snapshot')][:4]
    cfg35.block(seq, p.new, lane.SITES[build].template, 1, 1)
    rates = graph.rate_change(lines, build, selectors, dict(admission=dict(fall=report['fall']),
                                                           release=again['t']))
    require(rates[-1]['interval'][1] <= report['lane']['disable'][0]
            and after.low <= seq[0].low and seq[-1].high <= selectors[-2]['t'],
            'different order of frequency, lane and copy')
    post = graph.command(lines, build, selectors[-1], graph.anchor(lines, again), 29, outgoing=11)
    return dict(preview_kept=kept, first_test=result['set_at'], factors=result['factors'],
                service=result['route'], rates=rates, posted=post)



def identify(root, capture):
    cfg = capture[0]
    with root.with_suffix('.log').open('rb') as src:
        h = sha256()
        for block in iter(lambda: src.read(1048576), b''):
            h.update(block)
    return dict(build=cfg['build'], binary=cfg['binary'], master=cfg['master'], log=h.hexdigest(),
                mov=cfg['final'].get('DSC_0001.MOV'), host=ddc.host_status(cfg), exits=cfg['qemu_exit'])


def contrast(build, a, b, archive, controls):
    require(len(controls) == 2, 'need both observer controls')
    initial, old = prod.life.capture(archive, build, 'W')
    require(old['host'] == 'PASS' and old['pitch'] == 3024 and old['job_rgb'] == 'off',
            'wrong prior W setup')
    first = observe(a, build, 'A')
    second = observe(b, build, 'B')
    require(first[0]['initial'] == initial, 'changed scene, medium or initial settings')
    result = dict(common_before_edge=paired_inputs(first, second),
                  prior_W=dict(start=old['accepted'], stop=old['stop'], jobs=old['jobs']))
    for i, (arm, root, capture) in enumerate((('A', a, first), ('B', b, second))):
        item = identify(root, capture)
        item['common_with_control'] = parity(observe(controls[i], build, arm, prod.EXPECTED), capture)
        item.update(off(capture, arm))
        result[arm] = item
    return result


def repeat(root, baseline):
    old = observe(baseline, 'C1.62', 'R', graph.CADENCE)
    new = observe(root, 'C1.62', 'R')
    result = identify(root, new)
    result['common_with_control'] = parity(old, new)
    del old
    result.update(recovery(root, new))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode', required=True)
    pair = modes.add_parser('off')
    pair.add_argument('build', choices=sorted(rom.SITES))
    for k in ('A', 'B', 'archive'):
        pair.add_argument(k, type=Path)
    pair.add_argument('--controls', nargs=2, type=Path, required=True)
    for name in ('recovery', 'rate'):
        p = modes.add_parser(name)
        p.add_argument('capture', type=Path)
        p.add_argument('baseline', type=Path)
        if name == 'rate':
            p.add_argument('--control', type=Path, required=True)
    args = parser.parse_args()
    if args.mode == 'off':
        report = contrast(args.build, args.A, args.B, args.archive, args.controls)
    elif args.mode == 'recovery':
        report = repeat(args.capture, args.baseline)
    else:
        report = rate_test(args.capture, args.baseline, args.control)
    print(json.dumps(report, sort_keys=True))



def rate_capture(capture):
    """Report sensor timing separately from the active HDMI lookup and +D4 copies."""
    import check_nikon_hold_drain as hold
    cfg, folder, lines, rows = capture
    report = {}
    recent = [r for r in rows if 32*prod.NS < r['t'] < prod.EDGE]
    requested = dict(cfg['settings'])[0xc02]
    require(recent and all(r['0x3300'] and r['0x1688'] and r['0x1620'] == requested
                           for r in recent), 'wrong effective FHD request')
    clocks = hold.traffic(lines)
    report['sif'] = sorted({r[-1] for r in clocks['sif'] if 32*prod.NS < r[0] < prod.EDGE})
    frames = [int(l.split()[1]) for l in lines if l.startswith('TP ') and l.split()[2] == 'raw'
              and 32*prod.NS < int(l.split()[1]) < prod.EDGE]
    require(len(frames) > 2 and frames == sorted(set(frames)), 'no RAW sequence')
    report['raw'] = [len(frames), frames[0], frames[-1]]
    report['request'] = requested
    report['edid'] = hold.cold.edid(True)[133]
    seq = [r for r in rows if r['t'] >= prod.EDGE]
    fall = one(seq, '0x3300')
    end = pick(seq, 'stream_end')[0]
    selectors = graph.selection(rows, 'C1.70', end)
    rates = graph.rate_change(lines, 'C1.70', selectors, dict(admission=dict(fall=fall['t']), release=end['t']))
    expected = 30 if requested == 4 else 24
    require(report['sif'] and len(frames) in range(4*expected-1, 4*expected+2)
            and all(abs(x*expected-1001000000) < 1000000 for x in report['sif'])
            and abs((frames[-1]-frames[0])*expected - (len(frames)-1)*1001000000)
            < (len(frames)-1)*1000000 and report['edid'] == 34,
            'requested rate is not the measured input rate')
    if cfg['binary'] == EXPECTED:
        # Restrict to the source of the last connected write, not just any
        # matching lookup elsewhere in the log.
        pcs = [0x10632bca, 0x10632bce, 0x10632bd2, 0x1063a38e, 0x10632bd6, 0x10632c0c]
        hits = graph.between(lines, 0, rates[0]['index'], pcs)[-6:]
        require([v['pc'] for v in hits] == pcs and all(v['cpu'] == 0 for v in hits)
                and len({v['regs'][13] for v in hits}) == 1
                and hits[3]['regs'][14] == 0x10632bd7
                and [v['regs'][0] for v in hits[1:]] == [1, 34, 34, 30, 4]
                and not graph.between(lines, graph.anchor(lines, selectors[0])['index'],
                                      rates[-1]['index'], [0x1063a38e]), 'foreign or late HDMI lookup')
        report['vic_nominal_code'] = [34, 30, 4]
        start = one(seq, 'accepted')
        report['lane'] = worker(lines, rows, 'C1.70', 'F')
        require(fall['t'] < rates[1]['interval'][0]
                <= rates[1]['interval'][1] < report['lane']['disable'][0]
                <= report['lane']['stored'][1] < end['t'] < start['t']
                and end['phase'] == start['0x1688'] == 0 and not pick(seq, 'finished')
                and not any(k.endswith('.MOV') for k in cfg['final']), 'different rate experiment')
        report.update(start=start['t'], closure='BLOCKED')
    report['copy'] = rates
    report['end'] = end['t']
    return report


def rate_test(root, control, baseline):
    c = observe(control, 'C1.70', 'C', graph.CADENCE)
    f = observe(root, 'C1.70', 'F')
    require(c[0]['initial'].keys() == f[0]['initial'].keys()
            and [k for k in c[0]['initial'] if c[0]['initial'][k] != f[0]['initial'][k]] == ['flash.img'],
            'different fixture outside saved settings')
    result = dict(control=rate_capture(c), experiment=rate_capture(f), capture=identify(root, f))
    del c
    result['common_with_control'] = parity(observe(baseline, 'C1.70', 'F', prod.EXPECTED), f)
    return result


if __name__ == '__main__':
    main()
