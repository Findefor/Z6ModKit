"""Verify a stock mode-21 registration across decisions; do not identify an instance by mode."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

import check_nikon_job_route as route
import check_nikon_producer as prod
import check_nikon_stream_cfg as cfg35
from check_nikon_stream_order import timeline
from check_nikon_overlap import color, overlap, recorded_pair, store_pair
from check_nikon_producer import ddc, fidelity, one, order, pick, require
from relink_nikon_decision import EXPECTED
from relink_nikon_cadence import EXPECTED as CADENCE


def observation(root, binary):
    root = Path(root)
    hint = json.loads((root/'replay/fixture.json').read_text())
    build = hint['build']
    if build == 'C1.70':
        extra = {**prod.OWNER, **prod.TASK, **cfg35.SITES}
        schedules = ('same_pair',)
    else:
        extra = {}
        schedules = ('single_162', 'cross')
    with patch.object(prod, 'EXPECTED', binary):
        cfg, folder, lines, rows = prod.observed(root, build, extra)
    run = json.loads((folder/'run.json').read_text())
    held = cfg['arm'] == 'late'
    require(cfg['settings'] == list(map(list, ddc.request(1, 10, 'nlog')))
            and cfg['arm'] in ('drop', 'late') and cfg['schedule'] in schedules
            and run['keys'] == prod.KEYS[cfg['schedule']] and ddc.host_status(cfg) == 'PASS'
            and [l for l in lines if l.startswith('LAB-HPD ')] ==
            ['LAB-HPD 1 22000', 'LAB-HPD %d 36000' % held]
            and not any(l.startswith(('DC36 fault', 'LN fault', 'PR ', 'BR ')) for l in lines),
            'different experiment')
    if cfg['schedule'] == 'single_162':
        trace = list(map(json.loads, (folder/'ddc.jsonl').read_text().splitlines()))
        overlap(rows, prod.verify_flow(run['events'], build), prod.life.decisions(trace, False))
    else:
        prod.transition(rows, 'nlog', held, int(build == 'C1.62'))
    require(binary in (prod.EXPECTED, EXPECTED, CADENCE)
            and any(l.startswith('DC36 ') for l in lines) == (binary != prod.EXPECTED)
            and any(l.startswith('SC36 ') for l in lines) == (binary == CADENCE), 'observer mismatch')
    return cfg, folder, lines, rows


def same_boot_conditions(control, candidate):
    """Two cold boots, not two halves of one trace. Check output *and* control records."""
    cfg, _, baseline, _ = control
    test, _, live, _ = candidate
    require(cfg['binary'] == prod.EXPECTED and test['binary'] in (EXPECTED, CADENCE)
            and {**cfg, 'binary': test['binary']} == test, 'different conditions or final ledger')
    records = [s for s in live if not s.startswith(('DC36 ', 'DH36 ', 'CF36 ', 'SC36 '))]
    def common(seq):
        return [s for s in seq if ' s of wall time for ' not in s and not s.startswith('{"arm"')]
    shared = common(baseline)
    require(shared and shared == common(records), 'different underlying record')
    return len(shared)


def registration(rows, build, stop, *, after=31_500_000_000, mode=21):
    """Include the original init, the same builder, the publish and every later registration observation."""
    start = [r for r in rows if after < r['t'] < stop]
    begin = one(start, 'stream_init')
    pos = start.index(begin)
    route.activation([pick(start[:pos], 'refresh')[-1], pick(start[:pos], 'job_input')[-1],
                      *start[pos:pos+3]], build, mode)
    first = start[pos+2]
    active = start[pos+2:]
    live = pick(active, 'refill_gate')
    require(live and not pick(active, 'stream_end') and not pick(active, 'stream_builder')
            and all(s['regs'][0] == 9 and s['regs'][3] == begin['regs'][1]
                    for s in pick(active, 'stream_publish'))
            and all(s['registered9'] == 1 for s in live)
            and all(s.get('registered9', 1) == 1 for s in active), 'not one job 9 lifetime')
    return dict(init=begin['t'], publish=first['t'], slot=hex(begin['regs'][1]), gates=len(live))


def active_work(rows, keep, boundary, build):
    """The setup can predate KEEP. Require new FE independently, not just trailing callbacks."""
    selected = [s for s in rows if keep['t'] < s['t'] < boundary['t']]
    work = one(selected, 'refresh')
    before = pick([s for s in rows if s['t'] < keep['t']], 'job_input')[-1]
    calls = [s for s in selected if s['tag'] in ('refresh', 'rgb_init', 'job_input')]
    frame, obj = route.work_group([before]+calls[:4], build, 21, keep['phase'])
    gate = one(selected, 'refill_gate')
    order(keep, work, calls[3], gate, boundary)
    require(gate['registered9'] == 1 and gate['regs'][4] == obj and gate['regs'][6] == frame
            and work['frame34'][0] == frame and work['frame34'][2] == 21
            and work['frame34'][7:] == [5, 0x10000, 1], 'different refill or obsolete graph')
    return dict(refresh=work['t'], ordinal=work['frame34'][1], refill=gate['t'],
                frame=hex(frame), work=hex(obj), frame_cfg=hex(work['frame34'][6]))


def preview_rows(root, lines, jobs, w):
    dev, bus, lineage = w['develop'], w['bus'], color.lineage
    job = jobs[dev]
    store_pair(job)
    seals = [(int(r[2]), int(r[3]), r[4]) for r in map(str.split, lines)
             if r[:2] == ['JR', 'seal'] and int(r[2]) <= dev]
    data = lineage.sealed(root, seals)
    row = dict(develop=dev, iip_turn=bus['turn'], w8_base=bus['base'], w1_ns=w['time'],
               bytes=bus['bytes'], pitch=job['pitch'], stores=job['stores'], generation=job['raw'])
    proof = lineage.observe(data, row, lines, None, lineage.producer_calls(lines), jobs, {})
    require(proof['reader'] == 3 and not proof['mixed_rows'] and proof['read_count'] == 75090,
            'different or mixed preview reader')
    recorded_pair(data, dev, job, proof['read_events'][0])
    raw = (root/f'w1-{dev}.bin').read_bytes()
    require(len(raw) == color.W1_Y*3//2 and w['planes'] ==
            [color.digest(raw[:color.W1_Y]), color.digest(raw[color.W1_Y:])], 'different preview W1')
    return dict(w1=w['time'], reads=proof['read_count'], pair=w['pair'])


def selection(rows, build, release):
    i = int(build == 'C1.62')
    normal, recheck, changed = cfg35.LINK[build][2], (0x1032269f, 0x10321d2b)[i], cfg35.LINK[build][3]
    selectors = pick([s for s in rows if s['t'] < release['t']], 'mode_input')
    last = selectors[-1]
    recovery = release['phase'] == 3
    before, keep, request = selectors[-4-int(recovery):-1-int(recovery)]
    require([s['regs'][14] for s in selectors[-4-int(recovery):]] ==
            [normal, recheck, normal]+[recheck]*int(recovery)+[changed]
            and before['regs'][0] == keep['regs'][0] and request['regs'][0] == last['regs'][0]
            and before['regs'][13] == request['regs'][13]
            and all(s['phase'] == release['phase'] and s['cpu'] == 0
                    for s in (before, keep, request, last, release))
            and release['regs'][0] == 9 and release['regs'][4] == 21 and release['registered9'] == 1,
            'not comparable decision paths')
    return before, keep, request, last


def history(root, capture):
    cfg, folder, lines, rows = capture
    build = cfg['build']
    image = prod.master(folder, build)
    jobs, writes, reads, nals = fidelity.traffic(lines, False, long_session=True, unbound=[])
    wide, narrow, _ = prod.frames(root, lines, build, image, 'nlog', traffic=(jobs, writes))
    epochs = prod.cycles(lines, int(build == 'C1.62'), prod.windows(lines, build, image))
    first = epochs[0]
    production = prod.production(lines, epochs, wide, narrow, 'nlog', cfg['arm'] == 'late')
    require(first['name'] == 'nlog' and first['t'] == wide[0]['time'], 'unbound initial RAW')
    dropped = cfg['arm'] == 'drop'
    end = next(s for s in rows if s['t'] > prod.EDGE and s['tag'] == 'stream_end'
               and s['regs'][0] == 9) if dropped else None
    limit = end['t'] if dropped else 48_000_000_000
    reg = registration(rows, build, limit)
    require(reg['publish'] < first['t'] and first.get('end', limit) > wide[-1]['time']
            and first['start']['regs'][6] and first['start']['regs'][9], 'different producer epoch')
    trace = list(map(json.loads, (folder/'ddc.jsonl').read_text().splitlines()))
    out = dict(build=build, host=ddc.host_status(cfg), schedule=cfg['schedule'], job9=reg,
               production=production, upload=first['load'], qemu_exit=cfg['qemu_exit'],
               start=first['t'], request=hex(first['start']['regs'][6]), queue=hex(first['start']['regs'][9]),
               raw_count=len(wide), last_raw=wide[-1]['raw'], last_time=wide[-1]['time'],
               off_fhd=len(narrow), loads=len(reads), emitted=len(nals))
    if not dropped:
        require(len(epochs) == 1 and 'end' not in first
                and not narrow and wide[-1]['time'] > 47_900_000_000 and not reads and not nals,
                'lost held graph')
        checks = pick(rows, 'condition')
        require([r['regs'][0] for r in checks] == [0, 0] and
                [r['scalar'] for r in prod.life.decisions(trace, False)] == [0, 0]
                and not pick(rows, 'intent') and not pick(rows, 'accepted'), 'unexpected held REC')
        out['rejected'] = [r['t'] for r in checks]
        return out
    out['admission'] = timeline(rows, trace)
    api, applied = cfg35.disable(cfg35.events(lines), build)
    out.update(disable=[api.low, api.high], stored=[applied.low, applied.high])
    before, keep, request, last = selection(rows, build, end)
    work = active_work(rows, keep, request, build)
    job, = [j for j in wide if keep['t'] < j['time'] < request['t']]
    w, = [w for w in writes if job['time'] < w['time'] < request['t']]
    require(job['time'] > work['refresh'] and job['dev'] == w['develop']
            and job['raw'] == w['raw_candidate'] and job['stores'], 'not live new FHD')
    matched = preview_rows(root, lines, jobs, w) if w['status'] == 'matched_scope' else dict(gap=w['status'])
    require(('gap' not in matched) if cfg['schedule'] != 'cross' else
            matched == {'gap': 'no_same_develop_store'}, 'wrong W1 scope')
    if 'gap' in matched:
        # Report, never replace, the unmatched turn. Independently prove
        # the previous KEEP still serviced the same registration.
        prior = pick(rows[:rows.index(before)], 'mode_input')[-1]
        previous = active_work(rows, prior, before, build)
        old, = [j for j in wide if prior['t'] < j['time'] < before['t']]
        sealed, = [u for u in writes if old['time'] < u['time'] < before['t']]
        require(prior['regs'][14] == 0x10321d2b and prior['phase'] == 0
                and previous['refresh'] < old['time'] and old['dev'] == sealed['develop']
                and old['raw'] == sealed['raw_candidate'] and sealed['status'] == 'matched_scope',
                'different earlier turn')
        out['earlier'] = dict(keep=prior['t'], raw=old['raw'], dev=old['dev'], owner=previous,
                              write=preview_rows(root, lines, jobs, sealed))
    if build == 'C1.70':
        out['command'] = cfg35.manager_handoff(rows, end, build)
    if end['phase'] == 3:
        require(out['admission']['start'] < out['admission']['clear'] < keep['t']
                < applied.low <= applied.high < request['t'], 'not the recovery pair')
    else:
        require(end['phase'] == 0 and out['admission']['handler'] < request['t']
                and (keep['t'] < out['admission']['handler']) == (build == 'C1.70')
                and end['t'] < api.low < out['admission']['start'], 'not the preview pair')
    require(end['t'] < first['off']['t'] < first['end']
            and first['off']['regs'][9:12] == [first['start']['regs'][k] for k in (9, 4, 6)],
            'foreign stop')
    out.update(keep=keep['t'], owner=work, fe=job['raw'], dev=job['dev'], raw_time=job['time'],
               after_keep=matched, next_request=request['t'], changed=last['t'], phase=end['phase'],
               release=end['t'], halt=first['off']['t'], end=first['end'])
    return out


def witness(lines, offset):
    """Read the passive context at this instruction, not a later GDB sample."""
    column = lines[offset].split()
    require(len(column) == 43 and column[0] == 'DC36', 'incomplete witness')
    pc, cpu, *words = (int(x, 16) for x in column[1:])
    following = offset+1+int(lines[offset+1].startswith('CF36 '))
    h = lines[following].split()
    require(len(h) == 13 and h[:2] == ['DH36', column[1]], 'foreign context')
    d, next_word, flags, old, pending, entry, ctl, cmd, reg, slot, lane = (int(x, 16) for x in h[2:])
    return dict(index=offset, pc=pc, cpu=cpu, regs=words[:15], stack=words[16:],
                mode=d >> 24, phase=(flags >> 16) & 255, history=[old, pending, entry],
                task=[ctl >> 8 & 255, ctl >> 16 & 255, cmd & 255, cmd >> 8 & 255],
                registered=reg, slot=slot, lane=lane)


def anchor(lines, row):
    """An existing GDB stop has its own virtual time; no wall-time interpolation."""
    pc = row['regs'][15]
    stamp = "TP %d stop %d %d 0" % (row['t'], row['cpu'], pc)
    pos = lines.index(stamp)+1
    w = witness(lines, pos)
    require(w['pc'] == pc and w['cpu'] == row['cpu'] and w['regs'] == row['regs'][:15],
            'stop not followed by its own instruction')
    return w


def between(lines, a, b, sites):
    wanted = tuple('DC36 %x ' % pc for pc in sites)
    return [witness(lines, n) for n in range(a, b) if lines[n].startswith(wanted)]


def paired(lines, selectors, sites, phase):
    """Only these adjacent BLs, nested under the two selected calls."""
    import trace_nikon_decision as decision
    first, keep, request, last = [anchor(lines, s) for s in selectors]
    require(all(w['registered'] == 1 and w['phase'] == phase for w in (first, keep, request, last)),
            'different decision context')
    start = first['index']
    groups = list(decision.calls(lines[start:last['index']], sites))
    require(len(groups) == 2, 'missing or competing dispatch')
    a, b = groups
    decision.check_successor(a, b, sites, phase == 3)
    require(start+a[0].line-1 < keep['index'] <= start+a[-1].line-1 < request['index']
            < start+b[0].line-1 < start+b[-1].line-1 < last['index'], 'wrong nesting')
    prior = first['history'][0]
    for group, selector in zip(groups, (first, request)):
        samples, _ = decision.bind(group, sites)
        require(all(r.snap.old == prior and r.snap.new == selector['regs'][0]
                    and r.snap.d[0x12] == phase and r.snap.d[3] == 21 for r in samples)
                and selector['history'][0] == prior and selector['mode'] == 21,
                'different prior, candidate or phase')
        require(group[0].regs[13] == selector['regs'][13]+0xa8, 'different task frame')
    require(a[0].regs[13] == b[0].regs[13] and a[-1].pc == sites.exits[1]
            and b[-1].pc == sites.exits[0], 'not KEEP then REBUILD')
    return groups


def cancellation(lines, build, release, epoch, bound):
    """Match the original request, not the other cancellation from the same handler."""
    i = int(build == 'C1.62')
    queue, device, key = epoch['off']['regs'][9:12]
    tags = {v[i]: k for k, v in {**prod.OWNER, **prod.TASK}.items()}
    entries = between(lines, release['index'], bound, tags)
    def take(name, valid):
        a, = [e for e in entries if tags[e['pc']] == name and valid(e['regs'])]
        return a
    put = take('cancel_put', lambda r: r[3] == key)
    get = take('cancel_get', lambda r: r[9] == key)
    match = take('match34', lambda r: r[11] == key)
    drain = take('drain34', lambda r: r[11] == key)
    notice = take('notify34', lambda r: r[:2] == [queue, 0x80])
    r, g, h, st = put['regs'], get['regs'], match['regs'], put['stack']
    require(release['index'] < put['index'] < get['index'] < match['index']
            < notice['index'] < drain['index'] and [e['cpu'] for e in (put, get, match, notice, drain)]
            == [0, 1, 1, 1, 1] and r[:5] == [queue+0x4c, queue+0x8c, 1, key, 1]
            and st[:3] == [queue, 1, key] and st[9:11] == [(0x102c1929, 0x102c1575)[i], 21]
            and st[15] == (0x102661c1, 0x10266085)[i] and st[23] == (0x103ce329, 0x103cd4f9)[i]
            and g[:2] == [1, key] and g[4] == queue and g[10] == queue+0x28 and g[6] == h[13]+8
            and h[0] == 1 and h[13] == drain['regs'][13] == epoch['off']['regs'][13]
            and h[9:12] == drain['regs'][9:12] == [queue, device, key]
            and match['stack'][1:3] == [0x40, 1] and drain['stack'][1:3] == [0x80, 1],
            'cancelled a different request')
    return dict(queue=hex(queue), device=hex(device), key=hex(key), sp=hex(h[13]))


def continuous(lines, rows, build, reg, at):
    """A fixed slot can be reused. Consume init and end entries even outside GDB coverage."""
    i = int(build == 'C1.62')
    origin = anchor(lines, next(r for r in rows if r['t'] == reg['init']))
    pub = anchor(lines, next(r for r in rows if r['t'] == reg['publish']))
    changes = between(lines, origin['index'], at,
                      [prod.EXTRA[k][i] for k in ('stream_init', 'stream_end')])
    require(origin['registered'] == 0 and pub['registered'] == 1
            and [e for e in changes if e['regs'][0] == 9] == [origin], 'reused job slot')
    count = 0
    for n in range(pub['index'], at):
        if lines[n].startswith('DC36 '):
            h = lines[n+1+int(lines[n+1].startswith('CF36 '))].split()
            require(len(h) == 13 and h[:2] == ['DH36', lines[n].split()[1]]
                    and h[10] == '1', 'registration gap')
            count += 1
    require(count, 'no registration samples')
    return count


def matrix(build, image, snap):
    """Separate the mode number from the decision to rebuild. No writes in a boot."""
    from check_nikon_stream_cfg import WaitTrace, REGISTRATION, initialise, BUILDS, CFG, R0, registers
    from trace_nikon_decision import SITES
    require(sha256(image).hexdigest() == BUILDS[build][0], 'wrong selector image')
    t = WaitTrace(image, BUILDS[build][1])
    initialise(t, REGISTRATION[build])
    d = SITES[build].dispatcher
    output = []
    for phase in (0, 1, 3):
        for lane in (1, 5):
            for tone in (1, 0x10000):
                results = []
                for code in (4, 6):
                    t.cpu.mem_write(d, snap.d)
                    t.cpu.mem_write(CFG, snap.candidate)
                    t.put(d+0x12, 'B', phase)
                    t.put(CFG+0xac, 'I', lane)
                    t.put(CFG+0x46c, 'I', tone)
                    t.put(CFG+0xd4, 'B', code)
                    t.run((0x10315a2c, 0x103150b8)[int(build == 'C1.62')], CFG)
                    results.append(registers(t.cpu, R0)[0])
                expected = (21 if tone == 0x10000 else 10) if lane == 5 else (10 if phase else 29)
                require(results == [expected]*2, 'unexpected isolated selector')
                output.append([phase, lane, tone, *results])
    return output


def command(lines, build, last, release, target, *, outgoing=21):
    """Recover the command from one stack at post, independently of the current mode."""
    i = int(build == 'C1.62')
    posts = [prod.TASK[k][i] for k in ('post34', 'take34', 'mode34', 'teardown34')]
    witnesses = between(lines, anchor(lines, last)['index'], release['index'], posts)
    require([w['pc'] for w in witnesses] == posts, 'wrong post/consumer chain')
    post, take, mode, teardown = witnesses
    stack = post['stack']
    require(stack[9:11] == [(0x103d3045, 0x103d2215)[i], last['regs'][0]]
            and stack[19] == (0x10321f1b, 0x103215a7)[i] and stack[12] == stack[20] == target
            and post['regs'][13]+0x50 == last['regs'][13]
            and post['task'] == [2, outgoing, 2, outgoing]
            and post['regs'][:2] == [(0xc237a754, 0xc2377ad4)[i], 0x8000]
            and take['regs'][4] == 0x8000 and mode['regs'][:2] == [outgoing, 1]
            and all(w['cpu'] == 0 and w['registered'] == 1 and w['phase'] == last['phase']
                    for w in witnesses+[release])
            and all(w['task'] == [4, target, 2, outgoing] for w in (take, mode, teardown, release)),
            'different command, target or outgoing mode')
    return dict(cfg=hex(stack[10]), target=target, at_post=post['task'], at_take=take['task'])


def next_request(lines, rows, image, out, release):
    """Track the second request in the C1.70 preview arm, not an assumed mode at release."""
    import trace_nikon_decision as decision
    first = next(r for r in pick(rows, 'refresh') if r['t'] > out['release'] and r['frame34'][1] == 1)
    f = anchor(lines, first)
    steps = [r for r in rows if out['release'] < r['t'] < first['t']]
    require(not pick(steps, 'post34') and not pick(steps, 'stream_init')
            and f['registered'] == 0 and f['mode'] == first['frame34'][2] == 10
            and f['phase'] == 2, 'unexpected intermediate launch')
    sites = decision.SITES['C1.70']
    group, = (g for g in decision.calls(lines[release['index']:f['index']], sites)
              if g[-1].pc == sites.exits[0])
    snap = group[0].snap
    audit = decision.audit(group, sites, image)
    require(audit['phase'] == audit['service'] == audit['result'] == 1
            and audit['mode'] == 21 and snap.old == int(out['old'], 16)
            and snap.new != int(out['posted']['cfg'], 16)
            and [b[0xd4] for b in snap[3:]] == [6, 6]
            and [b[0xac] for b in snap[3:]] == [5, 1]
            and [decision.number(b[0x46c:0x470]) for b in snap[3:]] == [0x10000, 1],
            'not the subsequent lane and profile change')
    route_sites = (0x10321e46, 0x10321f16, 0x103d2f4a, 0x103d3050,
                   0x103d312e, 0x103d313c, 0x103d32ea)
    seq = between(lines, release['index'], f['index'], (*route_sites, 0x103d3040, 0x103d2ed4))
    require(tuple(w['pc'] for w in seq) == route_sites and
            all(w['cpu'] == 0 and not w['registered'] and w['phase'] == 1 for w in seq),
            'intervening or competing command')
    verdict, launch, table, idle, store, after, leave = seq
    require(verdict['regs'][0] == launch['regs'][6] == launch['stack'][0] == 10
            and verdict['regs'][4] == launch['regs'][4] == snap.new
            and launch['regs'][0] == table['regs'][4] == launch['regs'][13]
            and table['regs'][0] == 1 and store['regs'][:2] == [10, 21]
            and store['regs'][5] == 0xc1864cd0 and store['task'] == [1, 21, 0, 0]
            and after['task'] == [1, 10, 0, 0] and leave['task'] == [4, 10, 0, 0],
            'not a new request from idle')
    late = [r for r in pick(steps, 'mode_input') if r['phase'] == 1]
    require(len(late) == 2 and late[1]['regs'][14] == 0x10321e47
            and late[0]['regs'][0] == late[1]['regs'][0] == snap.new
            and out['stored'][1] < late[0]['t'] < late[1]['t'], 'new configuration not bound')
    tail = rows[rows.index(first):]
    j = tail.index(pick(tail, 'stream_init')[0])
    route.activation([first, pick(tail[:j], 'job_input')[-1], *tail[j:j+3]], 'C1.70', 10)
    require(first['t'] < out['admission']['start'] < tail[j]['t'] < tail[j+2]['t']
            < out['production']['restart'], 'different FHD activation')
    return dict(cfg=hex(snap.new), input=late[0]['t'], select=late[1]['t'], flags=audit['set_at'],
                store=store['task'], after=after['task'], refresh=first['t'], publish=tail[j+2]['t'],
                matrix=matrix('C1.70', image, snap))


def held(capture, out, baseline, sites):
    """Keep the sink connected with identical keys and the same instrumentation."""
    import trace_nikon_decision as decision
    cfg, folder, lines, rows = capture
    reference, _, drop, _ = baseline
    edge = lines.index('LAB-HPD 1 36000')
    require(cfg['binary'] == EXPECTED and reference['arm'] == 'drop'
            and {**reference, 'arm': 'late', 'final': cfg['final']} == cfg
            and drop.index('LAB-HPD 0 36000') == edge and lines[:edge] == drop[:edge],
            'not a one-input control')
    out['registered_samples'] = continuous(lines, rows, cfg['build'], out['job9'], len(lines))
    count = 0
    image = prod.master(folder, cfg['build'])
    match = None
    for g in decision.calls(lines[edge:], sites):
        info = decision.outline(g, sites)
        require(info['result'] == info['phase'] == 0 and info['mode'] == 21
                and g[-1].pc == sites.exits[1] and g[0].snap.candidate[0xd4] == 4
                and decision.caller(g, sites, decision.bind(g, sites)[0][-1]) ==
                dict(selector=21, changed=False), 'different held selector')
        count += 1
        if count == 3:
            match = g
    require(match is not None, 'no corresponding update')
    alternate = decision.calls(drop[edge:], sites)
    next(alternate)
    next(alternate)
    changed = next(alternate)
    before, after = match[0], changed[0]
    require(before.regs == after.regs and before.snap[:-1] == after.snap[:-1],
            'different call, history or dispatcher')
    difference = decision.diff(before.snap.candidate, after.snap.candidate)
    for group, rebuild in ((match, False), (changed, True)):
        audit = decision.audit(group, sites, image)
        decision.preview(group, sites, audit, rebuild)
        consumed = {j for _, name, offset, size, _ in audit['reads'] if name == 'new'
                    for j in range(offset, offset+size)}
        require(consumed.intersection(difference) == {0xd4}, 'multiple changed compare inputs')
    return dict(out, prefix=edge, decisions=count, differences=[hex(j) for j in difference])


# Producer PCs, independently located in each master. Two different callers
# materialize the three entries; both invoke the same mapper and setter.
RATE = {
    'C1.70': (0x10635670, 0x106bf140, 0x1035630e, 0xc23b8e94,
              ((0x10623088, 0x1062310c, 0x10623150, 0x10623148, 0x106230c0, 0x106230ec),
               (0x10632bca, 0x10632c4c, 0x10632c84, 0x10632c7c, 0x10632c0c, 0x10632c3e))),
    'C1.62': (0x10639bf4, 0x106c1e5c, 0x103553d2, 0xc23b6214,
              ((0x10623538, 0x106235bc, 0x10623600, 0x106235f8, 0x10623570, 0x1062359c),
               (0x1063482e, 0x106348b0, 0x106348e8, 0x106348e0, 0x10634870, 0x106348a2))),
}


def sample_rate(lines, event, template, dest):
    fields = lines[event['index']+2].split()
    require(len(fields) == 6 and fields[0] == 'SC36', 'no producer readback')
    pc, source, src, addr, dst = (int(s, 16) for s in fields[1:])
    require(pc == event['pc'] and source == template and addr == dest,
            'foreign template or destination')
    return src & 255, dst & 255


def bracket(lines, pos):
    a = next(lines[j] for j in range(pos-1, -1, -1) if lines[j].startswith('TP '))
    b = next(lines[j] for j in range(pos+1, len(lines)) if lines[j].startswith('TP '))
    return [int(a.split()[1]), int(b.split()[1])]


def rate_change(lines, build, selection, out):
    """Last template setter and candidate copies. TP labels are brackets, not store times."""
    from relink_nikon_cadence import COPY, POINTS
    i = int(build == 'C1.62')
    getter, mapper, setter, template, routes = RATE[build]
    pcs = [getter, getter+6, getter+10, mapper, mapper+0x3a, setter, setter+0x26,
           setter+0x36, setter+0x3a]
    for test, fallback, six, four, write, loop in routes:
        pcs += [test, test+4, test+12, fallback, six, four, write, loop]
    positions = between(lines, 0, len(lines), pcs)
    stores = [e for e in positions if e['pc'] == setter+0x36]
    observed = []
    for store in stores:
        sequence = [p for p in positions if p['cpu'] == store['cpu']]
        j = sequence.index(store)
        written = sequence[j+1]
        previous, current = [sample_rate(lines, p, template, template+0x28)[0]
                             for p in (store, written)]
        before = sequence[:j]
        first = next(p for p in reversed(before) if p['pc'] in (routes[0][0], routes[1][0]))
        test, fallback, six, four, write, loop = next(r for r in routes if first['pc'] == r[0])
        calls = sequence[sequence.index(first):j]
        recent = {p['pc']: p for p in calls}
        load, convert, translated, entry = (recent[k] for k in (loop, mapper, mapper+0x3a, setter))
        require(store['regs'][1] == template and store['regs'][6] == current
                and written['pc'] == setter+0x3a and entry['regs'][:2] == [2, current]
                and entry['regs'][14] == mapper+0x3f and converted(load, convert, translated, entry, loop)
                and recent[write]['regs'][0] == current and recent[getter+6]['regs'][0] == 0x3300
                and first['index'] < recent[getter]['index'] < recent[getter+6]['index']
                < recent[getter+10]['index'] < recent[test+4]['index'] < recent[write]['index']
                < load['index'] and first['regs'][13] == load['regs'][13],
                'different rate producer')
        value = recent[getter+10]['regs'][0]
        if current == 6:
            require(value == recent[test+4]['regs'][0] == 0 and fallback in recent
                    and six in recent and test+12 not in recent, 'not the disconnected fallback')
        else:
            require(current == 4 and value == recent[test+4]['regs'][0] == 1
                    and recent[test+12]['regs'][0] == 30 and four in recent
                    and fallback not in recent, 'not the connected 30 selection')
        observed.append(dict(index=store['index'], property=value, prior=previous,
                             code=current, caller=hex(loop), cpu=store['cpu'],
                             interval=bracket(lines, store['index'])))
    copies = between(lines, 0, len(lines), (*COPY[i], *POINTS[i]))
    results = []
    for row in (selection[0], selection[2]):
        candidate = row['regs'][0]
        pos = anchor(lines, row)['index']
        samples = [e for e in copies if e['index'] < pos][-4:]
        require([e['pc'] for e in samples] == [*COPY[i], *POINTS[i]]
                and samples[0]['regs'][:3] == [candidate+0xac, template, 0x428]
                and all(e['cpu'] == row['cpu'] for e in samples), 'unbound rate copy')
        writer = [e for e in observed if e['index'] < samples[0]['index']][-1]
        code = writer['code']
        values = [sample_rate(lines, e, template, candidate+0xd4) for e in samples]
        require(values[0][0] == code and all(pair == (code, code) for pair in values[1:]),
                'changed after template copy')
        results.append(dict(writer, candidate=hex(candidate), copy=bracket(lines, samples[0]['index'])))
    if not selection[-1]['phase']:
        require([r['code'] for r in results] == [4, 6] and results[1]['prior'] == 4
                and results[0]['interval'][1] <= results[0]['copy'][0]
                and out['admission']['fall'] <= results[1]['interval'][0]
                and results[1]['interval'][1] <= results[1]['copy'][0] < out['release'],
                'different preview withdrawal')
    return results


def converted(load, convert, translated, entry, loop):
    """Element one is mapped by a three-word table to lane selector two."""
    a, b, c, d = (r['regs'] for r in (load, convert, translated, entry))
    return (load['index'] < convert['index'] < translated['index'] < entry['index']
            and a[:3] == b[:3] and a[0] == 1 and a[2] and b[14] == loop+5
            and b[1:3] == c[1:3] and c[0] == translated['stack'][3] == 2 and c[:3] == d[:3])


def active_history(lines, rows, out, s, image):
    """Include the first code change, not only the two last already-matching codes."""
    import trace_nikon_decision as decision
    gate = out['admission']
    selected = [r for r in pick(rows, 'mode_input') if gate['clear'] < r['t'] < out['release']]
    require(len(selected) == 35 and [r['regs'][14] for r in selected] ==
            [0x10315731, 0x10321d2b]*17+[0x103214d3], 'incomplete active history')
    start = anchor(lines, selected[0])['index']
    stop = anchor(lines, selected[-1])['index']
    groups = list(decision.calls(lines[start:stop], s))
    require(len(groups) == 17, 'missing active comparison')
    prior = None
    for k, g in enumerate(groups):
        samples, _ = decision.bind(g, s)
        p, a, c, r = (w.snap for w in samples)
        code = 6 if k else 4
        flag = 1 if k == 16 else 5
        require((prior is None or prior == p.prior)
                and p.old == groups[0][0].snap.old and p.new == selected[2*k]['regs'][0]
                and p.d[0x12] == 3 and p.d[3] == 21 and p.prior[0xac] == 5
                and p.prior[0xd4] == code and p.candidate[0xd4] == a.prior[0xd4] == 6
                and p.candidate[0xac] == a.prior[0xac] == c.candidate[0xac] == flag
                and decision.number(p.candidate[0x46c:0x470]) == 1
                and all(decision.number(b[0x46c:0x470]) == 0x10000
                        for b in (p.prior, a.prior, c.prior, c.candidate))
                and c.candidate[0xd4] == c.prior[0xd4] == 6 and samples[1].regs[0] == 1
                and samples[-1].regs[0] == 0 and {0x10321918, 0x10321932, 0x10321ce4}
                <= {w.pc for w in g} and decision.caller(g, s, samples[-1])
                == dict(selector=10 if k == 16 else 21, changed=k == 16),
                'different active transfer or decision')
        prior = r.prior
    decision.recording(groups[0], s, image, decision.audit(groups[0], s, image), False, first=True)
    begin = rate_change(lines, 'C1.62', selected[:2]+selected[-3:], out)[0]
    require(begin['prior'] == 4 and begin['code'] == 6 and gate['start'] < begin['interval'][0]
            <= begin['interval'][1] < gate['clear'] < begin['copy'][0] < selected[0]['t'],
            'wrong first fallback')
    return dict(first=begin, first_select=selected[0]['t'], restored=len(groups),
                before_change=groups[-2][0].snap.candidate[0xac])


def prove(root, control=None):
    import trace_nikon_decision as decision
    binary = json.loads((root/'replay/fixture.json').read_text())['binary']
    require(binary in (EXPECTED, CADENCE), 'no decision trace')
    capture = observation(root, binary)
    cfg, folder, lines, rows = capture
    build = cfg['build']
    image = prod.master(folder, build)
    s = decision.static_check(image, build)
    out = history(root, capture)
    out['log'] = sha256(root.with_suffix('.log').read_bytes()).hexdigest()
    if cfg['arm'] == 'late':
        require(build == 'C1.70' and control is not None, 'expected matched HPD control')
        return held(capture, out, observation(control, EXPECTED), s)
    require(control is not None, 'missing cold baseline')
    out['matched'] = same_boot_conditions(observation(control, prod.EXPECTED), capture)
    release = one([r for r in rows if r['t'] == out['release']], 'stream_end')
    stop = anchor(lines, release)
    out['registered_samples'] = continuous(lines, rows, build, out['job9'], stop['index'])
    group = prod.cycles(lines, int(build == 'C1.62'), prod.windows(lines, build, image))[0]
    reset = next(i for i, l in enumerate(lines) if l.startswith(
        'IO34 expeed6.mipu 1 %d ' % group['reset']['t']))
    out['cancel'] = cancellation(lines, build, stop, group, reset)
    selectors = selection(rows, build, release)
    pair = paired(lines, selectors, s, release['phase'])
    if binary == CADENCE:
        rates = rate_change(lines, build, selectors, out)
        require([r['code'] for r in rates] == [g[0].snap.candidate[0xd4] for g in pair],
                'different code at the partial call')
        out['rate'] = rates
    out['old'] = hex(pair[0][0].snap.old)
    out['comparisons'] = []
    for k, g in enumerate(pair):
        data = decision.audit(g, s, image)
        if not release['phase']:
            decision.preview(g, s, data, bool(k))
        else:
            decision.recording(g, s, image, data, bool(k))
        out['comparisons'].append({n: data[n] for n in ('result', 'new', 'route', 'partial', 'set_at')})
    out['matrix'] = matrix(build, image, pair[1][0].snap)
    out['posted'] = command(lines, build, selectors[-1], stop, 10 if release['phase'] == 3 else 21)
    if build == 'C1.70':
        out['next'] = next_request(lines, rows, image, out, stop)
    elif release['phase'] == 3:
        out['active'] = active_history(lines, rows, out, s, image)
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('control', type=Path)
    args = parser.parse_args()
    print(json.dumps(prove(args.capture, args.control), sort_keys=True))
