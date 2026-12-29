"""One original-REC lifecycle per cold capture. No cross-guest causal joins."""
import argparse
from collections import Counter
import json
from pathlib import Path

import check_nikon_fidelity as fidelity
import check_nikon_live_color as color
from check_nikon_cold import require, verify_flow, verify_transport
from check_nikon_rec import decisions
from check_nikon_reverse import close_times, verify_keys
from relink_nikon_lifecycle import EXPECTED
import run_nikon_ddc as ddc
from run_nikon_lifecycle import SITES33, WIDE, CAUSE, MASK, WATCH, MOVIE, RING

ARMS = 'ABCDEHLWXRTQ'
GATE = 0x40000113
CELL = 0x10101a8e
NS = 10**9
# Match observe33: every nonempty LAB_CAUSE, not just the mask modes.
PENDING_TAGS = ('resolved', 'resolve', 'scheduler_in', 'scheduler_gate', 'phase',
                'schedule', 'transfer', 'transferred', 'worklist', 'dirty_notify')


def pick(rows, tag):
    return [s for s in rows if s['tag'] == tag]


def one(rows, tag):
    return color.once(pick(rows, tag), 'expected one '+tag)


def order(*states):
    require(all(a['t'] < b['t'] for a, b in zip(states, states[1:])), 'wrong event order')


def markers(i, arm):
    sites = dict(zip(('irq', 'after_wait', 'completion'), ddc.TRANSPORT[i]))
    sites.update(before_request=ddc.full.PC['request'][i], admit=ddc.full.PC['admit'][i],
                 intent=(0x103ec07c, 0x103ed7a0)[i], transition=(0x103ec0ac, 0x103ed7d0)[i])
    extra = {**CAUSE, **MASK} if arm in 'RTUQ' else WIDE if arm in 'WX' else {}
    if arm in 'UQ':
        extra.update(MOVIE)
    if arm == 'Q':
        extra.update(RING)
    sites.update({k: v[i] for k, v in {**ddc.PATH_SITES, **ddc.REC_SITES, **SITES33, **extra}.items()
                  if k != 'convert'})
    return sites


def bind(lines, trace, sites, cells, key4):
    """Match the whole stop stream; a BLX can land on another probe under single-step."""
    names = {v: k for k, v in sites.items()}
    stops = [tuple(map(int, (q[1], *q[3:]))) for q in map(str.split, lines)
             if q[:1] == ['TP'] and q[2] == 'stop']
    hits = []
    for j, (t, cpu, pc, step) in enumerate(stops):
        if not step and pc == CELL:
            require(stops[j+1][1:] == (cpu, CELL+2, 7), 'missing typed store step')
            hits.append((t, cpu, 'wp'))
        elif not step and pc in names:
            hits.append((t, cpu, names[pc]))
        elif step == 7 and j and stops[j-1][1:] == (cpu, sites.get('ring_get'), 0):
            require(pc == sites['ring_call'], 'missing BLX')
            hits.append((t, cpu, 'ring_call'))
        elif step == 7 and j and stops[j-1][1:] == (cpu, sites.get('ring_call'), 7) and pc in names:
            hits.append((t, cpu, names[pc]))
        elif step == 7 and pc == sites.get('gate_skip'):
            require(j and stops[j-1][1:] == (cpu, sites['scheduler_gate'], 0), 'unbound skip')
            hits.append((t, cpu, 'gate_skip'))
        elif step == 7 and pc == sites['retry']:
            require(j and stops[j-1][1:] == (cpu, sites['retry_call'], 0), 'unbound retry')
            hits.append((t, cpu, 'retry'))
    require(len(key4) == 1 and len(key4[0]) == 5 and key4[0][1:3] == [1, CELL+2] and key4[0][-1] == 1,
            'missing lever store')
    lever = color.once([h for h in hits if h[2] == 'wp' and 20*NS <= h[0] < 20.1*NS],
                       'ambiguous lever')
    hits.remove(lever)
    require(len(trace) == len(hits), 'unmatched CPU stops')
    rows = []
    live = dict.fromkeys(WATCH, 0)
    for (tag, x, s), (t, cpu, name) in zip(trace, hits):
        r = s['regs']
        require(x == r[0] and s['r1'] == r[1] and (not rows or t >= rows[-1]['t']),
                'bad register or clock')
        if name == 'wp':
            require(tag in WATCH and r[15] == CELL+2 and x == cells[tag] and
                    r[2] == 1-r[4] and r[4] == s[tag] and cpu == int(tag != '0x3300'),
                    'wrong typed writer')
            live[tag] = r[4]
        else:
            require(tag == name and r[15] == sites[name], 'unpaired guest PC')
        require(all(s[k] == v for k, v in live.items()), 'unexplained live cell change')
        rows.append(dict(s, tag=tag, cpu=cpu, t=t))
    return rows


def packets(rows, i):
    q = (0xc209fa58, 0xc209ce18)[i]
    traffic = [s for s in rows if s['tag'] in ('send', 'receive', 'controller')
               and s['packet'][4] in (0x2c, 0x45)]
    guards = pick(rows, 'can_connect')
    require(guards and len(traffic) == 2*len(guards)+1, 'wrong message count')
    cmd = traffic.pop(2)
    require(cmd['tag'] == 'controller' and cmd['packet'] == traffic[1]['packet']
            and cmd['regs'][0] == traffic[1]['regs'][0], 'wrong controller input')
    for j, (a, b) in enumerate(zip(traffic[::2], traffic[1::2])):
        packet = [0x45 if j else 0x2c, 0, 0]
        require(a['tag'] == 'send' and b['tag'] == 'receive' and
                a['regs'][0] == b['regs'][4] == q and a['regs'][1] == b['regs'][0] and
                a['packet'][4:] == b['packet'][4:] == packet, 'packet identity')
        if not j:
            order(one(rows, 'callback'), a, b, cmd, guards[j])
        else:
            order(guards[j-1], pick(rows, 'retry_arm')[j-1], a, b,
                  pick(rows, 'retry_call')[j-1], pick(rows, 'retry')[j-1], guards[j])


def connection(rows, i, delayed):
    h, w, cb = (one(rows, k) for k in ('handler', 'display_write', 'callback'))
    target = SITES33['callback'][i]+1
    obj = h['display'][0]
    require(h['display'] == w['display'] == [obj, target, 2] and w['regs'][0] == 1 and
            w['regs'][4] == obj and cb['display'] == [obj, target, 1] and
            cb['regs'][:3] == [0x42061200, 1, target], 'display change or callback')
    order(h, w, cb)
    guards = pick(rows, 'can_connect')
    require(guards and all(len(pick(rows, k)) == len(guards)-1
                           for k in ('retry_arm', 'retry_call', 'retry')), 'missing retry')
    packets(rows, i)
    rc = SITES33['retry'][i]+1
    ctx = (0xc20986a0, 0xc2095a60)[i]
    device = guards[0]['device'][0]
    counts = Counter()
    for g, arm, call, retry in zip(guards, pick(rows, 'retry_arm'), pick(rows, 'retry_call'),
                                   pick(rows, 'retry')):
        state = g['device'][3]
        require(g['device'][0] == device and g['device'][2] == (0x10246ed1, 0x10246d95)[i]
                and g['regs'][:2] == [0, state] and state in (6, 7) and g['0x3300'] == 0,
                'different device verdict')
        counts[state] += 1
        require(arm['regs'][4:7] == [ctx, rc, 5] and arm['regs'][1] == ctx+0x28c and
                call['regs'][:2] == [ctx, rc] and call['regs'][4] == 5 and
                call['regs'][:14] == retry['regs'][:14] and call['cpu'] == retry['cpu'] and
                retry['regs'][14] == SITES33['retry_call'][i]+3, 'wrong retry slot or call')
    service = one(rows, 'service')
    require(set(counts) == ({6, 7} if delayed else set()) and
            service['device'][0] == guards[-1]['device'][0] == device and
            service['device'][3] == guards[-1]['device'][3] == 0 and
            service['regs'][0] == 4 and guards[-1]['regs'][0] == 1, 'connection guard')
    order(pick(rows, 'retry')[-1] if delayed else cb, service, one(rows, 'read_device'),
          guards[-1], one(rows, 'notify'), one(rows, '0x3300'))
    return [counts[6], counts[7]]


def requests(rows, i, sources):
    """Bind the saved LR of each wrapper to the specific candidate and dirty vector."""
    lr = dict(boot=(0x10542e13, 0x1053f29b), lever=(0x105443f1, 0x10540879),
              start=(0x10541c65, 0x1053e155), stop=(0x10541d75, 0x1053e265),
              link=(0x10543d15, 0x1054019d))
    tags = ('dispatch_in', 'builder', 'selector', 'update', 'check_gate', 'resolve', 'resolved')
    require([s['tag'] for s in rows if s['tag'] in tags] == list(tags)*len(sources),
            'different or partial dispatch')
    before = 1
    out = {}
    for j, (name, value) in enumerate(sources):
        group = [pick(rows, k)[j] for k in tags]
        order(*group)
        d, b, s, u, test, res, end = group
        require(d['regs'][14] == (0x10620e67, 0x10621327)[i] and d['stack'][9] == lr[name][i]
                and d['regs'][:3] == [1, 1, 0] and {v['cpu'] for v in group} == {0} and
                {v['phase'] for v in group} == {dict(start=1, stop=6).get(name, 0)},
                'invalid dispatch')
        require(b['regs'][14] == (0x106bf50b, 0x106c2227)[i] and
                s['display'][:2] == [(0xc1d0d0bc, 0xc1d0a63c)[i], SITES33['callback'][i]+1],
                'wrong builder or display object')
        if not value:
            expected_lr = ((0x106bf3a3, 0x106c20bf) if name != 'link' and before == 0
                           else (0x104dfab7, 0x104dc1c7))
            require(s['regs'][14] == expected_lr[i], 'different selector branch')
        if name == 'link':
            require(d['stack'][10] & 0x2000 and d['stack'][13] == (0x1053ffdb, 0x1053c4cb)[i],
                    'not connection event')
            order(one(rows, '0x3300'), d)
        require(b['regs'][0] == s['regs'][4] == u['regs'][0] == test['regs'][5] and
                s['value'] == u['candidate'] == value and s['display'][2] == value+1 and
                test['regs'][:2] == [before, value] and test['regs'][6] == GATE and
                test['regs'][13] == res['regs'][1], 'candidate identity')
        dirty = before != value
        require(res['keys'] == [GATE]*dirty+[0x40010000] and res['regs'][0] == 1+dirty,
                'wrong resolver input')
        if dirty:
            setter = one(rows, 'setter')
            order(test, setter, res)
            require(setter['regs'][:2] == [GATE, value] and setter['regs'][13] == res['regs'][1],
                    'wrong setter')
        out[name] = (d, s, res, end)
        before = value
    require(len(pick(rows, 'setter')) == 1-before, 'unexpected setter')
    return out


def publication(rows, i, tone, delayed, origin):
    log = int(tone == 'nlog')
    hlg = int(tone == 'hlg')
    narrow = [0, 1, 0, 0]
    dest = [1, 0, log, hlg]
    target = (0x11906fa0, 0x118ee6e8)[i]
    changed = [('0x16a5', 1)]
    if origin:
        if not delayed:
            changed.append(('0x3300', 1))
        changed.append(('0x16a5', 0))
        changed += [('0x1688', 1)]*log + [('0x16bf', 1)]*hlg + [('0x3300', 1)]*delayed
    require([(r['tag'], r['regs'][4]) for r in rows if r['tag'] in WATCH] == changed,
            'unexpected typed history')
    require([s['r1'] for s in pick(rows, 'profile')] == [0]+[2*log+3*hlg]*int(bool(origin and (log or hlg))),
            'profile selection')
    if not origin:
        require(pick(rows, 'commit')[-1]['snap'] == narrow, 'unexpected sham snapshot')
        return
    _, sel, _, resolved = origin
    rule = pick(rows, 'rule')[-1]
    jobs = [s for s in pick(rows, 'worklist') if s['t'] > resolved['t'] and target in s['list']]
    applied = pick(rows, '0x16a5')[-1]
    require(sel['0x3300'] == int(not delayed) and sel['0x16a5'] == 1 and
            rule['regs'][0] == target and rule['args'] == [1, log, 0, 0, 0, 0] and
            rule['cpu'] == 1 and not rule['phase'], 'different descriptor or input')
    order(resolved, color.once(jobs, 'descriptor occurrences'), rule, applied)
    commits = pick(rows, 'commit')
    require(commits[-1]['snap'] == dest and commits[-1]['pair'] == ([0, 512*log+1024*hlg]
            if log or hlg else [1, 0]), 'missing final snapshot or cache')
    if not log and not hlg:
        return
    active = one(rows, '0x1688' if log else '0x16bf')
    choice = pick(rows, 'profile')[-1]
    order(applied, active, choice)
    if log:
        done = pick(rows, 'done')[-1]
        pairs = [(k, v) for k, v in zip(*done['collector']) if k in (0x16a5, 0x1688)]
        require(pairs == [(0x16a5, 0), (0x1688, 1)], 'wrong change set')
        order(rule, done, applied)
    if delayed:
        link = one(rows, '0x3300')
        require(sel['snap'] == active['snap'] == narrow and not active['0x3300']
                and any(choice['t'] < c['t'] < link['t'] and c['snap'] == [0, 0, log, hlg]
                        and c['pair'] == [1, 0] for c in commits), 'no isolated profile snapshot')
        order(choice, link, commits[-1])


def recording(rows, trace, events, lines, cfg, arm, sources, *, late_key=False):
    keyed = arm not in 'ABX'
    rec = keyed and arm != 'E'
    stop = (42 if arm == 'L' else 38)*NS
    if late_key:
        require(arm == 'C', 'unexpected later STOP')
        stop = 38_500_000_000
    if keyed:
        verify_keys(lines, [s['t'] for s in pick(rows, 'key')], stop)
    else:
        require(not pick(rows, 'key') and not any(l.startswith('expeed6.keys: movie-record ')
                                                for l in lines), 'unexpected key')
    require([d['cache'][1:] for d in decisions(trace, False)] ==
            ([[1, 0]] if rec else [[0, 512]]*2 if keyed else []), 'upper gate')
    phases = pick(rows, 'phase')
    require([s['phase'] for s in phases] == list(range(8))*rec, 'phase progression')
    if not rec:
        require(not any(pick(rows, k) for k in ('accepted', 'intent', 'admit', 'opener', 'finished'))
                and not any(e[0] in ('request', 'start', 'enqueue') for e in events), 'unexpected REC')
        return {}
    verify_flow(events, cfg['build'])
    judge = one([s for s in rows if s['phase'] == 2], 'judge')
    require(judge['regs'][:2] == [0, 1] and judge['regs'][14] ==
            (0x1045a68f, 0x104597bb)[int(cfg['build'] == 'C1.62')], 'different admission recheck')
    a, f = one(rows, 'accepted'), one(rows, 'finished')
    order(one(rows, 'intent'), phases[0], sources['start'][0], phases[1], judge, a, phases[2],
          phases[3], f, phases[4], phases[5], sources['stop'][0], phases[6], phases[7])
    expected = [1, 0, 0, 0] if arm == 'W' else [0, 1, 0, 0]
    require(not any(s['phase'] == 3 for s in pick(rows, 'judge')) and
            all(s['snap'] == expected == [s[k] for k in ('0x3300', '0x16a5', '0x1688', '0x16bf')]
                for s in rows if a['t'] <= s['t'] <= f['t']), 'active profile or evaluator changed')
    closes = close_times(lines, cfg['build'], f['t'])
    require(sources['stop'][-1]['t'] < closes['fs_close'] < closes['close'] < phases[7]['t'],
            'different order vs writer')
    if arm in 'DHLRUQ':
        order(a, one(rows, 'handler'), pick(rows, 'can_connect')[0], f)
        require(phases[7]['t'] < pick(rows, '0x16a5')[-1]['t'], 'early application')
    return dict(accepted=a['t'], stop=f['t'], close=closes['close'])


def check_loads(loads, tone, rows, arm, jobs):
    """Keep property selection, link qualification and complete uploads distinct."""
    require(loads[0][2] == 'off' and loads[-1][2] == tone
            and all(0 < lo < hi <= 48*NS for lo, hi, _ in loads)
            and all(a[1] < b[0] for a, b in zip(loads, loads[1:])), 'RGB commit order')
    if tone == 'off':
        require(all(k == tone for _, _, k in loads), 'unexpected RGB profile')
        return
    choice = pick(rows, 'profile')[-1]['t']
    link = one(rows, '0x3300')['t']
    selector = pick(rows, 'selector')[-1]['t']
    require(all((k == 'off' and hi < choice) or
                (k == tone and lo > max(choice, link, selector)) for lo, hi, k in loads),
            'RGB load crossed selection or preceded qualification')
    if arm in 'BE':
        complete = next(hi for _, hi, k in loads if k == tone)
        require(jobs and complete < int(jobs[0][1]), 'no complete upload before first job')
        if arm == 'E':
            require(complete < pick(rows, 'key')[0]['t'], 'no complete upload before first key')


def rgb(lines, root, folder, cfg, arm, rows):
    build = cfg['build']
    with (folder/'flash.img').open('rb') as flash:
        flash.seek(0x20000)
        image = flash.read(fidelity.cold.graph.Graph(fidelity.cold.graph.ROOT).nodes[
            'claim.nikon-ddc']['runs'][build]['size'])
    starts = dict(off=color.SITES[build][2], nlog=color.SITES[build][3], hlg=color.HLG[build])
    refs = {name: [color.digest(image[a:a+410]+bytes(2))
                   for a in [start-color.BASE+410*j for j in ([0, 1]*3 if name == 'off' else range(6))]]
            for name, start in starts.items()}
    blocks = [q.split() for q in lines if q.startswith('RGB33 ')]
    require(blocks and not len(blocks) % 6, 'partial RGB window set')
    loads = []
    for j in range(0, len(blocks), 6):
        group = blocks[j:j+6]
        require([b[2:5] for b in group] == [['0', str(n), '4'] for n in range(6)] and
                all(int(a[1]) < int(b[1]) for a, b in zip(group, group[1:])), 'window identity')
        matches = [k for k, v in refs.items() if v == [b[5] for b in group]]
        loads.append((int(group[0][1]), int(group[-1][1]), color.once(matches, 'unknown ROM window')))
    tone = 'hlg' if arm == 'H' else 'nlog' if arm in 'BDELRUQ' else 'off'
    choice = pick(rows, 'profile')[-1]['t']
    jobs = [l.split() for l in lines if l.startswith('VF ') and l.split()[2] == 'job']
    check_loads(loads, tone, rows, arm, jobs)
    stamps = [int(q[1]) for q in map(str.split, lines) if q[:1] == ['RGB33']
              or (len(q) >= 3 and (q[0], q[2]) in (('TP', 'stop'), ('VF', 'job')))]
    require(all(a <= b for a, b in zip(stamps, stamps[1:])), 'mixed RGB/CPU/job clock')
    expected = tone if arm in 'BE' else 'off'
    pitch = 3024 if arm in 'BEWX' else 2016
    names = {f'regs-{q[3]}.bin' for q in jobs}
    require(len(names) == len(jobs) and bool(jobs) == (arm != 'A')
            and {p.name for p in root.glob('regs-*.bin')} == names, 'unpaired MIPU jobs')
    require(all(int(a[1]) < int(b[1]) for a, b in zip(jobs, jobs[1:])), 'developer clock')
    for q in jobs:
        regs = (root/f'regs-{q[3]}.bin').read_bytes()
        require(len(regs) == color.color.COLD_REGS and color.digest(regs) == q[12]
                and int(q[11]) == pitch and (tone == 'off' or
                (int(q[1]) < choice) == (expected == 'off')), 'job identity or profile boundary')
        color.rom_match(image, build, expected, regs)
    active = 0
    if pick(rows, 'accepted'):
        start, stop = one(rows, 'accepted')['t'], one(rows, 'finished')['t']
        active = sum(start <= int(q[1]) < stop for q in jobs)
        require(active > 0, 'no active developer jobs')
    return dict(loads=loads, jobs=len(jobs), pitch=pitch if jobs else None, job_rgb=expected if jobs else None,
                during=active)


def latch(rows, i, dispatch, start):
    name, ix, code, sender, consumer = (
        ('start', 3, 0x410003c, (0x103ec0d7, 0x103ed7fb), (0x10541bcf, 0x1053e0bf)) if start else
        ('stop', 5, 0x410003f, (0x103e9d83, 0x103eb4b9), (0x10541d2b, 0x1053e21b)))
    emit, event, post, take = [color.once([s for s in pick(rows, tag) if s['regs'][0] == value], tag)
                               for tag, value in (('emit', code), ('event', code), ('post', ix), ('take', ix))]
    call = one(rows, name+'_call')
    order(emit, event, post, take, call, dispatch[name][0])
    # The independent phase-0 transition probe can fall on either side of
    # consuming latch 3. It must precede the actual worker call in both.
    boundary = pick(rows, 'phase')[0 if start else 5]
    order(post, boundary, call)
    require(emit['regs'][14] == sender[i] and event['regs'][14] == (0x106b07bd, 0x106b34d9)[i]
            and emit['regs'][1:3] == [0, 0x10204e3d] and event['regs'][2] == CAUSE['event'][i]+1
            and post['regs'][9] == code and post['regs'][4] == take['regs'][3] == (0xc201bea0, 0xc20192c4)[i]
            and post['latch'] == [0, 0] and take['latch'] == [1, 0] and not post['r1']
            and take['regs'][14] == consumer[i] and emit['cpu'] == event['cpu'] == post['cpu'] == 1
            and take['cpu'] == call['cpu'] == dispatch[name][0]['cpu'] == 0
            and emit['phase'] == post['phase'] == (0 if start else 5) and
            take['phase'] == (int(take['t'] > boundary['t']) if start else 6) and
            call['phase'] == (1 if start else 6), 'unbound movie request')


def copy_list(i, delayed, prefix, gate, schedule, transfer, copied, work):
    buf = (0xc23b761c, 0xc23b499c)[i]
    desc = (0x11906fa0, 0x118ee6e8)[i]
    full = gate['pending']
    n = 216 if delayed else 210
    require(len(full) == n and full[:len(prefix)] == prefix and
            full.count(desc) == int(delayed) and all(s['n'] == n and s['pending'] == full
            for s in (gate, schedule, transfer, copied)), 'pending identity')
    require(schedule['regs'][14] == (0x103e8efd, 0x103ea649)[i] and
            transfer['regs'][:3] == [buf+0x80c, buf, n*4] and copied['copylist'] == full and
            copied['regs'][0] == n and copied['regs'][6] == work['n'] == 0 and
            copied['regs'][5] == work['regs'][5] == (0xc1866cd4, 0xc186685c)[i] and
            not work['pending'] and work['list'] == full, 'work list not transferred')


def check_pending(rows, extended):
    for row in rows:
        tag = row['tag']
        expected = extended and tag in PENDING_TAGS
        require(('n' in row) == expected and ('pending' in row) == expected,
                'wrong pending fields at '+tag)
        if expected:
            count, pending = row['n'], row['pending']
            # Above capacity the observer emits [] as a sentinel, not an empty queue.
            require(type(count) is int and 0 <= count <= 0xffffffff and
                    isinstance(pending, list) and len(pending) == (count if count <= 515 else 0),
                    'invalid pending snapshot at '+tag)


def causal(rows, i, dispatch, delayed):
    check_pending(rows, extended=True)
    for start in (True, False):
        latch(rows, i, dispatch, start)
    dev = (0xc1819614, 0xc18193b4)[i]
    changes = [s for s in pick(rows, 'row_state') if s['regs'][0] == dev]
    require([(r['row'][0], r['r1']) for r in changes] == [(0, 5), (5, 6), (6, 7), (7, 0)],
            'different device lifetime')
    tests, verdicts = pick(rows, 'connect_guard'), pick(rows, 'can_connect')
    require(len(tests) == len(verdicts), 'guard coverage')
    for test, verdict in zip(tests, verdicts):
        require(test['regs'][4:6] == [4, dev] and test['r1'] == verdict['device'][3] and
                test['cpu'] == verdict['cpu'] and test['t'] < verdict['t'], 'wrong guard row')
    phases = pick(rows, 'phase')
    if delayed:
        post, bit, call = (one(rows, k) for k in ('connection_post', 'connection_bit', 'connect_call'))
        require(post['regs'][5] == 0x2000 and bit['regs'][4] & 0x2000 and bit['r1'] == 6, 'not bit 13')
        order(changes[1], tests[0], changes[2], pick(rows, 'profile')[-1], changes[3], tests[-1],
              one(rows, '0x3300'), post, bit, call, dispatch['link'][0])
    else:
        require(not any(pick(rows, k) for k in ('connection_post', 'connection_bit', 'connect_call')),
                'link request in sham')
    setbit, clear = [color.once([s for s in pick(rows, k) if s['regs'][0] == 128], k)
                     for k in ('mask_set', 'mask_clear')]
    ptr = (0xc1869838, 0xc18693b8)[i]
    require(setbit['regs'][1:3] == [ptr, 128] and clear['regs'][1:3] == [0, ptr]
            and setbit['regs'][14] == (0x103f17f1, 0x103f2f15)[i]
            and clear['regs'][14] == (0x103e9c6d, 0x103eb3b9)[i] and setbit['mask'] == 0 and
            all(r['mask'] == 128 for r in rows if setbit['t'] < r['t'] <= clear['t']), 'STOP mask')
    _, _, res, end = dispatch['stop']
    mid = [s for s in rows if res['t'] <= s['t'] < clear['t']]
    dirty, wake, gate, skip = (one(mid, k) for k in ('dirty_notify', 'scheduler_in', 'scheduler_gate', 'gate_skip'))
    order(changes[0], phases[0], changes[1], changes[2], setbit, phases[3], res, end, dirty, wake,
          gate, skip, phases[6], phases[7], clear)
    held = [r for r in mid if r['t'] >= end['t'] and r['tag'] in PENDING_TAGS]
    prefix = end['pending']
    n = 19 if delayed else 0
    require(not res['n'] and res['gate113'] == int(not delayed) and
            dirty['regs'][0] == 0x4380001 and dirty['regs'][2] == (0x103ee5cd, 0x103efcf1)[i]
            and dirty['dirty'] == [res['regs'][0], *res['keys']] and len(prefix) == n and
            prefix.count((0x11906fa0, 0x118ee6e8)[i]) == int(delayed) and
            all(r['n'] == n and r['pending'] == prefix for r in held)
            and not pick(mid, 'schedule') and not pick(mid, 'worklist'), 'not held through STOP')
    require(wake['regs'][14] == (0x10228b55, 0x10228aad)[i] and wake['parent'][0] == 0x8000
            and wake['regs'][:2] == [0, 0] and gate['regs'][0] == 0 and
            gate['regs'][14] == CAUSE['scheduler_gate'][i]+1, 'not inhibited')
    tail = [s for s in rows if clear['t'] < s['t'] < changes[-1]['t']]
    resume, passed, schedule, transfer, copied, work = (
        one(tail, k) for k in ('scheduler_in', 'scheduler_gate', 'schedule', 'transfer', 'transferred', 'worklist'))
    seq = [setbit, wake, gate, skip, clear, resume, passed, schedule, transfer, copied, work]
    order(*seq)
    require(all(s['cpu'] == 1 for s in seq) and not any(s['mask'] for s in tail) and
            resume['regs'][14] == (0x103e9cdb, 0x103eb411)[i] and resume['regs'][13] == clear['regs'][13]
            and resume['regs'][:2] == [(0x1034d0a5, 0x1034c181)[i], 16] and
            resume['n'] == n and resume['pending'] == prefix and passed['regs'][0] == 1, 'resume path')
    copy_list(i, delayed, prefix, passed, schedule, transfer, copied, work)
    return dict(pending=n, work=passed['n'], mask_ns=[setbit['t'], skip['t'], clear['t'], resume['t']])


def owner(rows, i):
    addr = (0xc23e2bbc, 0xc23dff1c)[i]
    edges, stores = pick(rows, 'movie_edge'), pick(rows, 'movie_store')
    require([e['regs'][:2] for e in edges] == [[0, 2], [2, 3], [3, 5], [5, 6], [6, 0]]
            and len(stores) == 5, 'different movie transition')
    callers = ((0x103ec0ad, 0x103e9e51, 0x103f17e9, 0x103e9d5b, 0x103e9cd1),
               (0x103ed7d1, 0x103eb573, 0x103f2f0d, 0x103eb491, 0x103eb407))
    require(tuple(s['regs'][14] for s in edges) == callers[i], 'different owner caller')
    for edge, store in zip(edges, stores):
        old, new = edge['regs'][:2]
        require(edge['movie'] == store['movie'] == old and edge['regs'][5] == store['regs'][5] == addr
                and new == edge['regs'][4] == store['regs'][4] and store['regs'][0] == 1
                and edge['cpu'] == store['cpu'] == 1 and edge['regs'][13] == store['regs'][13],
                'movie state write')
        order(edge, store)
    state = 0
    for s in rows:
        require(s['movie'] == state, 'unobserved owner change')
        if s['tag'] == 'movie_store':
            state = s['regs'][4]
    require([s['movie'] for s in pick(rows, 'phase')] == [2, 2, 2, 5, 5, 6, 6, 6]
            and one(rows, 'accepted')['movie'] == 2 and one(rows, 'finished')['movie'] == 5,
            'conflated movie and dispatcher states')


def ring(rows, i):
    mid = [s for s in rows if s['phase'] == 6]
    names = ('dirty_notify', 'dirty_test', 'dirty_push', 'ring_store', 'ring_count',
             'ring_get', 'ring_call', 'dirty_worker', 'scheduler_in')
    first = one(mid, 'dirty_notify')['t']
    last = one(mid, 'scheduler_in')['t']
    sequence = [s for s in mid if first <= s['t'] <= last and s['tag'] in names]
    require([s['tag'] for s in sequence] == list(names), 'other ring request')
    order(*sequence)
    dirty, test, push, store, count, get, call, work, enter = sequence
    base = (0xc23e3344, 0xc23e06a0)[i]
    worker = RING['dirty_worker'][i]+1
    head = push['ring'][2]
    slot = base+36*head
    require(all(s['cpu'] == 0 for s in sequence[:5]) and all(s['cpu'] == 1 for s in sequence[5:])
            and test['regs'][0] == 15 and push['regs'][:3] == [worker, 0, 0]
            and test['regs'][13] == push['regs'][13] == dirty['regs'][13]-0x58,
            'wrong dirty callback')
    require(0 <= head < 80 and push['ring'] == store['ring'] and store['ring'][:4] == [base, 0, head, 0]
            and store['regs'][0] == 9*head and store['regs'][4:6] == [base, worker]
            and store['regs'][8:11] == [1, 0, 0] and count['regs'][0] == 1
            and count['ring'] == [base, 0, head, worker, worker], 'not a fresh queue entry')
    require(get['ring'][:4] == [base, 0, (head+1) % 80, 0] and get['entry'] == worker
            and get['regs'][0] == slot and call['regs'][:2] == [slot+4, worker]
            and work['regs'][:14] == call['regs'][:14] and work['regs'][14] == enter['regs'][14]
            and work['regs'][13] == enter['regs'][13], 'different queue consumer')
    return head


def capture(root, build, arm):
    cfg, folder, lines = fidelity.envelope(root/'replay', root.with_suffix('.log'))
    i = int(build == 'C1.62')
    tone = 'hlg' if arm == 'H' else 'off' if arm in 'WX' else 'nlog'
    early, link, delayed = arm in 'EWX', arm not in 'ACT', arm in 'DHLRUQ'
    schedule = 'preview' if arm in 'ABX' else 'reverse_long' if arm == 'L' else 'after_wide'
    require(cfg['build'] == build and cfg['lane'] == ('170', '162')[i] and cfg['binary'] == EXPECTED
            and cfg['observer'] == 'rec' and cfg['case'] == cfg['medium'] == 'record'
            and cfg['sites'] == markers(i, arm) and cfg['bars'] == '1' and cfg['dump_w1']
            and cfg['end_at'] == 48 and cfg['schedule'] == schedule
            and cfg['settings'] == list(map(list, ddc.request(1, 10, tone)))
            and cfg['arm'] == ('late' if link else 'sham') and
            [s for s in lines if s.startswith('LAB-HPD ')] == [f'LAB-HPD {int(link)} {22000 if early else 36000}']
            and not any(l.startswith(('PR ', 'BR ')) for l in lines), 'incorrect fixture')
    cells = ((0xc253db24, 0xc253daa8, 0xc253db84, 0xc256142c),
             (0xc253ae7c, 0xc253ae00, 0xc253aedc, 0xc255e780))
    require(tuple(cfg['cells'][k] for k in WATCH) == cells[i] and cfg['snapshot'] == ddc.full.CELLS[i][2],
            'wrong live or snapshot address')
    for name in ('../scene.bin', '../defaults/factory.bin', *(k for k in cfg['initial'] if k.startswith('exmcu/'))):
        require(fidelity.digest((folder/name).read_bytes()) == cfg['initial'][name], 'changed input')
    events, trace = [list(map(json.loads, (folder/(name+'.jsonl')).read_text().splitlines()))
                     for name in ('events', 'ddc')]
    require(all(s.get(hex(k)) == v for _, _, s in trace for k, v in cfg['settings']),
            'saved settings changed during observation')
    run = json.loads((folder/'run.json').read_text())
    require(run['events'] == events and run['keys'] == ('v@20,r@35,r@42' if arm == 'L'
            else ddc.SCHEDULES[schedule]) and bool(run['files']) == (arm not in 'ABEX'),
            'different key or file history')
    rows = bind(lines, trace, cfg['sites'], cfg['cells'], [r for r in events if r[0] == 'key4'])
    if link:
        verify_transport(trace)
        require(one(rows, 'handler')['t'] >= (22 if early else 36)*NS, 'premature report')
        refusal = connection(rows, i, delayed)
    else:
        require(not any(pick(rows, k) for k in ('handler', 'display_write', 'callback', 'retry',
                                                'can_connect', 'notify')), 'not sham')
        refusal = [0, 0]
    plan = [('boot', 1), ('lever', 1)]
    if link and not delayed:
        plan.append(('link', 0))
    if arm not in 'ABEX':
        plan.extend([('start', int(not early)), ('stop', int(not link))])
    if delayed:
        plan.append(('link', 0))
    dispatch = requests(rows, i, plan)
    result = recording(rows, trace, events, lines, cfg, arm, dispatch)
    publication(rows, i, tone, delayed, dispatch.get('stop' if delayed else 'link'))
    result.update(rgb(lines, root, folder, cfg, arm, rows))
    if arm in 'RTUQ':
        result.update(causal(rows, i, dispatch, delayed))
    else:
        check_pending(rows, extended=False)
    if arm in 'UQ':
        owner(rows, i)
    if arm == 'Q':
        require(all(s['t'] > result['accepted'] for s in rows if s['tag'] in RING),
                'ring observer not deferred')
        result['slot'] = ring(rows, i)
    result.update(host=ddc.host_status(cfg), refusal=refusal,
                  selector={k: [s['t'], s['value']] for k, (_, s, _, _) in dispatch.items()},
                  times={k: [s['t'] for s in pick(rows, k)] for k in ('handler', 'resolved', 'profile', *WATCH)})
    return cfg['initial'], result


def compare(inputs):
    require(set(inputs) == set(ARMS), 'incomplete matrix')
    base = inputs['A']
    require('card.img' in base and len(base) == 10 and all(a.keys() == base.keys() for a in inputs.values()),
            'different fixture inputs')
    for arm, init in inputs.items():
        require({k for k in base if base[k] != init[k]} == ({'flash.img'} if arm in 'HWX' else set()),
                'non-matched cold inputs')
    require(inputs['W'] == inputs['X'] and inputs['W'] != inputs['H'], 'profile controls')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=['C1.70', 'C1.62'])
    parser.add_argument('directories', nargs=len(ARMS), type=Path, help='private captures in order '+ARMS)
    args = parser.parse_args()
    inputs, reports = {}, {}
    for arm, root in zip(ARMS, args.directories):
        inputs[arm], reports[arm] = capture(root, args.build, arm)
        print(arm, json.dumps(reports[arm]), flush=True)
    compare(inputs)
    require(all(r['host'] == 'PASS' for r in reports.values()), 'not all hosts clean')


if __name__ == '__main__':
    main()
