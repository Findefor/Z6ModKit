"""Reconcile one HDMI withdrawal with its own guest, stock controller and model events."""
import argparse
import json
from pathlib import Path

import check_nikon_lifecycle as life
import check_nikon_preroll as prior
from check_nikon_exposure_profile import profile_fingerprint
from check_nikon_lifecycle import color, ddc, fidelity, one, order, pick, require, verify_flow, verify_transport
from relink_nikon_producer import EXPECTED
from run_nikon_producer import EXTRA, KEYS, OWNER, TASK

NS = 10**9


def observed(root, build, extra=None):
    cfg, folder, lines = fidelity.envelope(root/'replay', root.with_suffix('.log'))
    i = int(build == 'C1.62')
    sites = life.markers(i, 'W')
    sites.update({k: p[i] for k, p in EXTRA.items()})
    sites.update({k: p[i] for k, p in (extra or {}).items()})
    cells = ((0xc253db24, 0xc253daa8, 0xc253db84, 0xc256142c),
             (0xc253ae7c, 0xc253ae00, 0xc253aedc, 0xc255e780))
    require(tuple(cfg['cells'][k] for k in life.WATCH) == cells[i] and
            cfg['snapshot'] == ddc.full.CELLS[i][2], 'wrong live or snapshot address')
    fixed = {'../scene.bin', '../defaults/factory.bin'} | {
        f'exmcu/{k}.bin' for k in ('0101', '0106', '0202', '0205', '0207', '0208')}
    require(cfg['initial'].keys() == fixed | {'card.img', 'flash.img'}, 'incomplete input list')
    for k in fixed:
        require(fidelity.digest((folder/k).read_bytes()) == cfg['initial'][k], 'changed input')
    require(cfg['build'] == build and cfg['binary'] == EXPECTED and cfg['sites'] == sites
            and cfg['observer'] == 'rec' and cfg['medium'] == cfg['case'] == 'record'
            and cfg['lane'] == ('170', '162')[i] and cfg['end_at'] == 48
            and cfg['bars'] == '1' and cfg['dump_w1'], 'wrong cold observer')
    events, trace = [list(map(json.loads, (folder/(name+'.jsonl')).read_text().splitlines()))
                     for name in ('events', 'ddc')]
    run = json.loads((folder/'run.json').read_text())
    require(run['events'] == events and not any(s[0] == 'probe_error' for s in events+trace),
            'incomplete probes or changed ledger')
    require(all(s.get(hex(k)) == v for _, _, s in trace for k, v in cfg['settings']),
            'different stored request')
    rows = life.bind(lines, trace, cfg['sites'], cfg['cells'], [r for r in events if r[0] == 'key4'])
    return cfg, folder, lines, rows


# Same serialization as the archived exposure-profile comparison, all fields.
FINGERPRINT = dict(nlog='0ecc52bbef9a0633d0597225ae1f51f0c7967e50a856d665656be90a0dd93dee',
                   hlg='68dd193cae02138fd961a7fb55a8de45f0e7ea7e1a5c19dd02f37ade559c0531',
                   off='f7ea89cd595a979b41672eb27e761fdaa58f5e37f8e398d2e7aeb9e69da279f5')
MODE = dict(nlog=21, off=11, hlg=25)
OFF = [0, 1, 0, 0]
EDGE = 36*NS


def profile(regs, image, build, tone, sample):
    color.rom_match(image, build, tone, regs)
    require(color.digest(json.dumps(profile_fingerprint(regs), sort_keys=True).encode()) ==
            FINGERPRINT[tone], 'different matrix, gain or tone')
    exposure = 1 if build == 'C1.62' else 16.765 if tone == 'off' else 2.095
    require(abs(sample['exposure']-exposure) < 1e-6 and
            sample['green'] == [4102 if tone == 'off' else 4103]*2, 'changed exposure or FE gain')


def preview(stores, expected):
    require(len(stores) == 2 and stores[0][1] == stores[1][1] and
            [s[4] for s in stores] == ['0', '1'] and
            all(int(s[3]) == expected and s[7:] == ['1520', '1508', '846', '423'] for s in stores),
            'missing preview ring or partial Y/C write')
    spans = sorted((int(s[j], 16), int(s[j], 16)+1520*h)
                   for s in stores for j, h in ((5, 846), (6, 423)))
    require(spans[0][0] and all(a[1] <= b[0] for a, b in zip(spans, spans[1:])), 'aliased preview')
    return int(stores[0][1])


def frames(root, lines, build, image, tone, *, traffic=None):
    jobs, writes = traffic if traffic is not None else fidelity.traffic(lines, False, long_session=True)[:2]
    samples = [j for j, l in enumerate(lines) if l.startswith('LC fe ')]
    require(jobs and len(samples) == len(jobs) and {p.name for p in root.glob('regs-*.bin')} ==
            {f'regs-{j["raw"]}.bin' for j in jobs.values()}, 'unpaired registers')
    wide, narrow = [], []
    for (dev, job), pos in zip(jobs.items(), samples):
        g = job['raw']
        regs = (root/f'regs-{g}.bin').read_bytes()
        require(len(regs) == color.color.COLD_REGS and color.digest(regs) == job['registers'],
                'wrong register witness')
        sample = color.render(lines[pos:pos+3], job, g)
        is_wide = job['pitch'] == 3024
        profile(regs, image, build, tone if is_wide else 'off', sample)
        require(not (is_wide and narrow) and all(s['rows'] == [1130, 565] for s in job['stores']),
                'unexpected FHD order or short store')
        (wide if is_wide else narrow).append(dict(job, dev=dev))
    require(wide and all(b['dev'] == a['dev']+1 for group in (wide, narrow)
                         for a, b in zip(group, group[1:])), 'internal develop gap')
    return wide, narrow, writes


def master(folder, build):
    with (folder/'flash.img').open('rb') as flash:
        flash.seek(0x20000)
        return flash.read(fidelity.cold.graph.Graph(fidelity.cold.graph.ROOT).nodes[
            'claim.nikon-ddc']['runs'][build]['size'])


def archived(root, build):
    cfg, folder, lines = fidelity.envelope(root/'replay', root.with_suffix('.log'))
    run = json.loads((folder/'run.json').read_text())
    require(cfg['build'] == build and cfg['binary'] == prior.EXPECTED and
            cfg['settings'] == list(map(list, ddc.request(1, 10, 'nlog'))) and
            cfg['schedule'] == 'preroll_early' and run['keys'] == prior.KEYS[cfg['schedule']],
            'not the early #99 guest')
    events, trace = [list(map(json.loads, (folder/(name+'.jsonl')).read_text().splitlines()))
                     for name in ('events', 'ddc')]
    require(events == run['events'], 'different event ledger')
    times = prior.transition(cfg, trace, lines, verify_flow(events, build))
    epochs = prior.profiles(root, folder, cfg, lines, times)
    path = [s for s in lines if not (s.startswith('TP ') and ' sync ' in s or
                                     s.startswith('VF ') and ' nal ' in s)]
    wide, narrow, _ = frames(root, path, build, master(folder, build), 'nlog')
    a, b = epochs[0]['end'], epochs[1]['start']
    dev = wide[-1]['dev']+1
    require(dev+1 == narrow[0]['dev'] and [wide[-1]['time'], narrow[0]['time']] == [a, b],
            'missing flanking FHD jobs')
    stores = [s for s in map(str.split, lines) if s[:1] == ['VF'] and s[2] == 'store' and a < int(s[1]) < b]
    t = preview(stores, dev)
    bus = [s for s in map(str.split, lines) if s[:2] == ['LN', 'bus'] and a < int(s[2]) < b]
    require(len(bus) == 2 and int(bus[0][2]) < t < times['intent'] < int(bus[1][2])
            and [s[7:9]+s[11:12] for s in bus] == [['5f0', '5f0', '34e05e4'], ['7e0', '7e0', '46a07de']]
            and [int(s[4], 16) for s in map(str.split, lines) if s[:2] == ['LN', 'pool']][-4:] ==
            [21, 29, 10, 29], 'not a preview before REC')
    sif = sum(s[:1] == ['TP'] and s[2] == 'sif' and a < int(s[1]) < b for s in map(str.split, lines))
    return dict(cache=times['cache'], last=a, preview_dev=dev, store=t, next=b, sif=sif,
                guest='PASS', host=ddc.host_status(cfg))


def snapshot(state):
    return [state[k] for k in ('0x3300', '0x16a5', '0x1688', '0x16bf')]


def transition(rows, tone, held, i):
    """Two independent orders: the first cache can precede the selector."""
    log, hlg = int(tone == 'nlog'), int(tone == 'hlg')
    old = [1, 0, log, hlg]
    live = [r for r in rows if r['t'] >= EDGE]
    require([r['report'] for r in pick(rows, 'handler')] == [[1, 18]]+[[0, 18]]*(not held)
            and [r['0x3300'] for r in pick(rows, '0x3300')] == [1]+[0]*(not held)
            and [r['0x16a5'] for r in pick(rows, '0x16a5')] == [1, 0]+[1]*(not held)
            and [r['0x1688'] for r in pick(rows, '0x1688')] == ([1]+[0]*(not held))*log
            and [r['0x16bf'] for r in pick(rows, '0x16bf')] == ([1]+[0]*(not held))*hlg,
            'unexpected report or live transitions')
    before = pick([s for s in rows if s['t'] < EDGE], 'commit')[-1]
    require(before['snap'] == snapshot(before) == old and before['mode'] == 0
            and before['pair'] == ([0, 512*log+1024*hlg] if log or hlg else [1, 0])
            and before['words'][11:14] == [1, log, hlg], 'wrong pre-edge reason')
    if held:
        require(all(r['snap'] == snapshot(r) == old for r in live), 'lost held display')
        return {}
    handler, fall, depth = (one(live, k) for k in ('handler', '0x3300', '0x16a5'))
    early, late = pick(live, 'commit')[:2]
    dispatch = pick(live, 'dispatch_in')[0]
    selector = pick(live, 'selector')[0]
    order(before, handler, fall, early, depth, late)
    order(fall, dispatch, selector, pick(live, 'resolved')[0], depth)
    require(dispatch['stack'][9] == (0x10543d15, 0x1054019d)[i] and dispatch['stack'][10] & 0x2000
            and selector['value'] == 1 and selector['display'] == handler['display'][:2]+[0] and handler['display'][2] == 1 and
            handler['snap'] == snapshot(handler) == old and fall['snap'] == old and
            early['snap'] == snapshot(early) == [0, 0, log, hlg] and
            late['snap'] == snapshot(late) == OFF, 'wrong output request or snapshot')
    require(all(c['dest'] == before['dest'] and c['source'] == before['source'] and not c['mode']
                and c['pair'] == [1, 0] and not c['words'][42] and c['words'][11:14] == gate
                for c, gate in ((early, [1, log, hlg]), (late, [0, 0, 0]))), 'wrong cache lineage')
    loss = depth
    if log or hlg:
        loss = one(live, '0x1688' if log else '0x16bf')
        order(depth, loss, one(live, 'profile'), late)
    require(all(snapshot(s) == OFF for s in live if s['t'] >= loss['t']), 'profile returned')
    return dict(report=handler['t'], display=fall['t'], cache=early['t'], depth=depth['t'],
                effective=loss['t'], settled=late['t'])


def open_flow(events, build):
    """Some pairs reject the first key and start with the second. Never certify a file."""
    cold = fidelity.cold
    req = cold.exactly(events, 'request')
    require(req[1] and req[2] == (0x10459ca1 if build == 'C1.62' else 0x1045ab75)
            and ['slot', 0, 5, cold.FREE] in events[:events.index(req)],
            'no ready request')
    start = ['start', req[1], 1]
    relevant = ('request', 'admit', 'start', 'stop', 'fs_close', 'switch', 'moov', 'join', 'joined',
                'dispatch2', 'probe_error')
    require([e for e in events if e[0] in relevant] ==
            [req, ['admit', 1, 0, 1, 1, 1, 1, 5, cold.FREE], start]
            and ['enqueue', 1] in events[events.index(start):]
            and not any(e[0] == 'close' for e in events[events.index(req):]), 'not an open START')
    return req[1]


def recording(rows, folder, lines, cfg, schedule, held):
    run = json.loads((folder/'run.json').read_text())
    events = run['events']
    trace = list(map(json.loads, (folder/'ddc.jsonl').read_text().splitlines()))
    verify_transport([r for r in trace if r[0] != 'handler' or r[2]['report'][0]])
    rec = schedule != 'preview'
    early_denial = (cfg['build'] == 'C1.62' and schedule in ('edge', 'cross')
                    or cfg['build'] == 'C1.70' and schedule == 'near_170')
    unfinished = early_denial or schedule == 'same_pair'
    denied = early_denial or schedule in ('history', 'retry_edge', 'double_170', 'boundary_170')
    keys = KEYS.get(schedule, ddc.SCHEDULES.get(schedule))
    times = [round(float(k[2:])*1000) for k in keys.split(',')[1:]]
    edges = [f'expeed6.keys: movie-record {edge} at {ms/1000:.3f} s'
             for t in times for edge, ms in (('down', t), ('up', t+100))]
    presses = pick(rows, 'key')
    require(run['keys'] == keys and bool(run['files']) == (rec and not unfinished) and
            [s for s in lines if s.startswith('expeed6.keys: movie-record ')] == edges
            and len(presses) == len(times) and all(t*10**6 <= r['t'] < (t+100)*10**6
                                                  for r, t in zip(presses, times)), 'wrong key history')
    decisions = life.decisions(trace, False)
    require([d['cache'][1:] for d in decisions] == [[0, 512]]*denied+[[1, 0]]*rec,
            'upper decisions')
    if denied:
        first = presses[0], pick(rows, 'condition')[0], pick(rows, 'result')[0]
        if schedule == 'boundary_170':
            order(pick(rows, '0x3300')[-1], *first, next(s for s in pick(rows, 'commit') if s['t'] >= EDGE))
        else:
            order(*first, pick(rows, 'handler')[-1])
    phases = pick(rows, 'phase')
    require([s['phase'] for s in phases] == list(range(3 if unfinished else 8))*rec, 'phase progression')
    if not rec:
        require(not any(pick(rows, k) for k in ('accepted', 'intent', 'admit', 'opener', 'finished'))
                and not any(e[0] in ('request', 'start', 'enqueue') for e in events), 'unexpected REC')
        return {}
    pointer = open_flow(events, cfg['build']) if unfinished else verify_flow(events, cfg['build'])
    judge, commit = (one([s for s in rows if s['phase'] == 2], k) for k in ('judge', 'commit'))
    a, request, admit, opener = (one(rows, k) for k in ('accepted', 'before_request', 'admit', 'opener'))
    condition, result = (pick(rows, k)[-1] for k in ('condition', 'result'))
    order(presses[int(denied)], condition, result, one(rows, 'intent'), phases[0], phases[1],
          request, judge, commit, admit, opener, a, phases[2])
    info = dict(condition=condition['t'], gate=decisions[-1]['gate'], intent=one(rows, 'intent')['t'],
                admit=admit['t'], accepted=a['t'])
    if unfinished:
        require(not pick(rows, 'finished'), 'unexpected STOP')
        if schedule == 'same_pair':
            order(one(rows, 'intent'), presses[1], phases[0])
            require(condition['snap'] == [0, 0, 1, 0] and snapshot(condition) == OFF,
                    'different early condition')
    else:
        f = one(rows, 'finished')
        order(phases[2], presses[-1], phases[3], f, phases[4])
        closes = life.close_times(lines, cfg['build'], f['t'])
        require(f['t'] < closes['fs_close'] < closes['close'] < phases[7]['t'], 'writer close')
        info.update(stop=f['t'], close=closes['close'])
    expected = [1, 0, 0, 0] if held else OFF
    i = int(cfg['build'] == 'C1.62')
    require(request['regs'][0] == pointer and judge['regs'][:2] == [0, 1] and
            judge['regs'][14] == (0x1045a68f, 0x104597bb)[i] and not admit['inhibit'] and
            commit['dest'] == admit['regs'][0] == decisions[-1]['cache'][0] and commit['pair'] == [1, 0]
            and commit['words'][11:14] == [int(held), 0, 0] and opener['preset'] == [1, 2, 0] and
            all(r['snap'] == snapshot(r) == expected for r in rows
                if request['t'] <= r['t'] <= info.get('stop', 48*NS)),
            'wrong second check, opener or active state')
    return info


def windows(lines, build, image):
    """Match complete padded uploads independently of the typed properties."""
    refs = {}
    for tone, start in zip(('off', 'nlog', 'hlg'), (*color.SITES[build][2:4], color.HLG[build])):
        offsets = [start-color.BASE+410*(j % 2 if tone == 'off' else j) for j in range(6)]
        refs[tone] = [color.digest(image[o:o+410]+bytes(2)) for o in offsets]
    blocks = [s.split() for s in lines if s.startswith('RGB33 ')]
    require(blocks and len(blocks) % 6 == 0, 'partial upload')
    loads = []
    for j in range(0, len(blocks), 6):
        group = blocks[j:j+6]
        require([b[2:5] for b in group] == [['0', str(n), '4'] for n in range(6)] and
                all(int(a[1]) < int(b[1]) for a, b in zip(group, group[1:])), 'window identity')
        matches = [k for k, v in refs.items() if v == [b[5] for b in group]]
        loads.append((int(group[0][1]), int(group[-1][1]), color.once(matches, 'unknown ROM window')))
    return loads


def cycles(lines, i, loads):
    """One stock channel-0 stream start for each FE re-entry; every +84 fall must drain."""
    io = [s.split() for s in lines if s.startswith('IO34 expeed6.mipu ')]
    trace = [s.split() for s in lines if s.startswith('MP34 ')]
    # Only the FHD display epoch and later streams, not startup still-mode commands.
    io = [s for s in io if int(s[3]) >= 31_500_000_000 and s[4] in ('0', '8', '84', '3900', '24')
          and not (s[4] == '24' and s[5] == '00001000')]
    trace = [s for s in trace if int(s[1]) >= 31_500_000_000 and s[2:5] != ['tick', '0', '0']]
    table = [l for l in loads if l[0] >= 31_500_000_000]
    # Observed PC and LR at each write, not just a register offset.
    def take(offset, value, pc, lr):
        require(io, 'missing channel write')
        row = io.pop(0)
        require(len(row) == 22 and row[2] == '1' and int(row[4], 16) == offset and
                (value is None or int(row[5], 16) == value) and
                int(row[6], 16) == pc and int(row[-1], 16) == lr, 'wrong channel writer')
        return dict(t=int(row[3]), regs=[int(k, 16) for k in row[7:]])

    def model(tag, flags):
        require(trace, 'missing model transition')
        row = trace.pop(0)
        require(row[2:] == [tag, '0', *flags], 'wrong stream transition')
        return int(row[1])

    d, m = 0x7fc*i, 0x30c*i
    epochs = []
    for first, last, name in table:
        reset = take(0, 3, 0x1036bf3c-d, 0x1036bf37-d)
        on = take(0x84, 1, 0x1036c44e-d, 0x102e8343-m)
        rgb = take(0x3900, None, 0x1036ebd2-d, 0x102e824f-m)
        start = take(8, 1, 0x1036c108-d, 0x102e7295-m)
        t = model('run', ['1', '0'])
        require((not epochs or 'reset' in epochs[-1] and epochs[-1]['reset']['t'] < reset['t'])
                and reset['t'] < on['t'] < rgb['t'] < first < last < start['t'] < t and
                t == (start['t']//1000+1000)*1000, 'unbound setup or job trigger')
        epoch = dict(rgb=rgb, load=last, name=name, start=start, t=t)
        if io:
            off = take(0x84, 0, 0x1036c124-d, 0x102e707b-m)
            tick = model('tick', ['1', '1'])
            end = model('end', ['1', '1'])
            ack = take(0x24, 0x14a0002, 0x1036bafc-d, 0x1036bafb-d)
            reset = take(0, 3, 0x1036c04e-d, 0x1036bfc9-d)
            require(t < off['t'] < tick == end < ack['t'] < reset['t'] and
                    off['regs'][9:12] == [start['regs'][9], start['regs'][4], start['regs'][6]],
                    'unmatched stream halt')
            epoch.update(off=off, end=end, ack=ack, reset=reset)
        epochs.append(epoch)
    require(epochs and not io and not trace and 'off' not in epochs[-1]
            and all(a['reset']['t'] < b['rgb']['t'] for a, b in zip(epochs, epochs[1:])),
            'incomplete stream cycle')
    return epochs


def production(lines, epochs, wide, narrow, tone, held, stop=None):
    observed_fe = [tuple(map(int, s.split()[1:])) for s in lines if s.startswith('FE34 ')]
    fe = [q for q in observed_fe if q[0] >= epochs[0]['t']]
    require([q for q in fe if q[1]] == [(r['time'], r['raw'], 2022, 1138, 15) for r in wide+narrow]
            and not any(l.startswith('FA34 ') for l in lines), 'different FE route')
    require(epochs[0]['name'] == tone and epochs[0]['t'] == wide[0]['time'] and
            wide[0]['time'] < EDGE and all(e['name'] == 'off' for e in epochs[1:]),
            'wrong live RGB epoch')
    result = dict(wide=len(wide), last=wide[-1]['time'], last_raw=wide[-1]['raw'])
    if held:
        require(not narrow and wide[-1]['time'] > 47*NS and all(q[1] for q in fe)
                and len(epochs) == 1+int(stop is not None), 'unexpected held-link gap')
        if stop is not None:
            require(stop < epochs[0]['off']['t'] and epochs[1]['t'] in {j['time'] for j in wide},
                    'teardown before STOP or no re-entry')
            result.update(post_stop_end=epochs[0]['end'], post_stop_restart=epochs[1]['t'])
        return result
    require(len(epochs) > 1 and (not narrow or len(narrow) >= 2), 'missing restart')
    sf = [tuple(map(int, s.split()[1:])) for s in lines if s.startswith('SF34 ')]
    require([q[0] for q in sf] == [int(q[1]) for q in map(str.split, lines)
                                   if q[:1] == ['TP'] and q[2] == 'sif'], 'missing SIF partner')
    first = epochs[0]
    a, b = first['end'], epochs[1]['t']
    slots = [q for q in sf if a < q[0] < b]
    require(slots and EDGE < first['off']['t'] < a < b and wide[-1]['time'] < first['off']['t']
            and not any(a <= q[0] < b for q in fe)
            and not any(l.startswith('VF ') and l.split()[2] == 'store' and a <= int(l.split()[1]) < b
                        for l in lines), 'unexpected FE or store inside halt')
    result.update(halt=first['off']['t'], end=a, reset=first['reset']['t'], clocks=len(slots),
                  held=sum(q[1] for q in slots), reload=epochs[1]['load'], restart=b)
    small = [q for q in fe if not q[1]]
    require([q[0] for q in small] == [e['t'] for e in epochs[1:]
                                     if not narrow or e['t'] != narrow[0]['time']] and
            all(q[2:] == (1516, 854, 0) for q in small), 'unexpected preview renders')
    before = [q for q in small if not narrow or q[0] < narrow[0]['time']]
    stores = [s for s in map(str.split, lines) if s[:1] == ['VF'] and s[2] == 'store'
              and a < int(s[1]) < (narrow[0]['time'] if narrow else 48*NS)]
    require(len(before) <= 1 and len(stores) == 2*len(before), 'preview cadence')
    if before:
        result['preview'] = preview(stores, wide[-1]['dev']+1)
        require(b < result['preview'] < epochs[1].get('end', 48*NS), 'late preview')
    if narrow:
        j = narrow[0]
        require(j['dev'] == wide[-1]['dev']+1+len(before) and not j['stores'] and
                j['time'] == epochs[1+len(before)]['t'] and j['time'] < narrow[1]['time']
                and narrow[1]['stores'], 'wrong first returning FHD job')
        result.update(narrow=len(narrow), first_raw=j['raw'], first=j['time'], stored=narrow[1]['time'])
    return result


def source_link(refresh, init, tables, i, mode):
    """Same work area; do not identify two incarnations just by the RAM address."""
    from check_nikon_bank_index import OUTPUT_OFFSETS
    work = refresh['regs'][0]
    r = init['regs']
    order(refresh, init, tables)
    require(refresh['cpu'] == init['cpu'] == 0 and tables['cpu'] == 1
            and refresh['frame34'][1:3] == [1, mode] and work and r[3] == work+0x3c28
            and r[12] == work+0x21c and r[14] == (0x102d4921, 0x102d456d)[i]
            and tables['sources34'] == [r[12]+n for n in OUTPUT_OFFSETS],
            'different first frame or RGB backing')


def tasks(rows, epochs, i):
    """J only. Both mode changes use the same caller. STOP has its own request."""
    plan = [(0, 21, 29, 2, 4), (1, 29, 10, 2, 4), (6, 10, 10, 1, 3)]
    live = [r for r in rows if r['t'] >= EDGE and (r['tag'] != 'take34' or r['regs'][4] & 0x8000)]
    tags = ('post34', 'take34', 'mode34', 'teardown34', 'cancel34')
    require(len(epochs) == 4 and [s['tag'] for s in live if s['tag'] in tags] == list(tags)*3,
            'wrong mode sequence')
    for j, (phase, old, new, command, state) in enumerate(plan):
        post, take, mode, teardown, cancel = (pick(live, k)[j] for k in tags)
        order(epochs[j], post, take, mode, teardown, cancel, epochs[j]['off'])
        require(all(r['cpu'] == 0 for r in (post, take, mode, teardown, cancel))
                and post['phase'] == phase and post['task34'] == [2, old, command, old]
                and post['regs'][:2] == [(0xc237a754, 0xc2377ad4)[i], 0x8000]
                and all(r['task34'] == [state, new, command, old] for r in (take, mode, teardown, cancel))
                and mode['regs'][:2] == [old, command-1]
                and teardown['flags34'][0] == (0x1c if old == 29 else 0x16)
                and cancel['flags34'][-1] == (0x12000 if old == 29 else 0x110000),
                'different saved mode or cancel flags')
        stack = post['task_stack']
        if command == 1:
            require(stack[9] == (0x103d3975, 0x103d2b45)[i], 'different STOP caller')
            continue
        select = pick([s for s in live if epochs[j]['t'] < s['t'] < post['t']], 'mode_input')[-1]
        require(select['cpu'] == 0 and select['phase'] == phase and select['config'] == [1, 0, 0, 1, 1, 0, 0, 1]
                and select['regs'][14] == (0x10321e47, 0x103214d3)[i]
                and select['regs'][13] == post['regs'][13]+0x50
                and stack[9:11] == [(0x103d3045, 0x103d2215)[i], select['regs'][0]]
                and stack[12] == stack[20] == new and stack[19] == (0x10321f1b, 0x103215a7)[i],
                'different mode request stack or input')


def table_calls(scope, request, i, count):
    """Regular refresh calls have the same K+28 but pass no RGB source list."""
    pairs = [s for s in scope if s['tag'] in ('config34', 'tables34')]
    require(len(pairs) % 2 == 0, 'unpaired configuration')
    setups = 0
    for config, tables in zip(pairs[::2], pairs[1::2]):
        c, t = config['regs'], tables['regs']
        setup = c[2]
        order(config, tables)
        require(config['tag'] == 'config34' and tables['tag'] == 'tables34'
                and config['cpu'] == tables['cpu'] == 1 and c[0] == t[0] and c[1] == request+28
                and setup in (0, 1) and t[1] == tables['r1'] == (request+0x634)*setup
                and c[14] == ((0x102e7d4f, 0x102e7a43) if setup else (0x102e811b, 0x102e7e0f))[i]
                and t[14] == (0x102e77c5, 0x102e74b9)[i]
                and bool(setup) == ('sources34' in tables), 'different config/table call')
        setups += setup
    require(setups == count, 'unexpected setup count')
    return len(pairs)//2-setups


def owner(rows, epochs, image, build, task, fhd):
    """Match commands by channel, request AND epoch; both addresses are reused."""
    i = int(build == 'C1.62')
    queue = (0xc1d52938, 0xc1d4feb8)[i]
    request = (0xc2379568, 0xc23768e8)[i]
    callback = (0x102646cd, 0x10264591)[i]
    prefix = [0, 2, request, callback]
    scope = [s for s in rows if s['t'] >= 31_500_000_000]
    updates = table_calls(scope, request, i, len(epochs))
    commands = pick(scope, 'dispatch34')
    require(len(commands) == len(epochs)*2, 'extra or missing dispatch')
    for j, epoch in enumerate(epochs):
        setup, run = commands[2*j:2*j+2]
        config, tables, start = [one([s for s in scope if setup['t'] < s['t'] < epoch['t']
                                      and (k != 'tables34' or s['r1'])], k)
                                 for k in ('config34', 'tables34', 'start34')]
        order(setup, config, tables, epoch['rgb'], run, start, epoch['start'])
        lower = epochs[j-1]['off']['t'] if j else 31_500_000_000
        setup_rows = [s for s in scope if lower < s['t'] < tables['t']]
        refresh = pick(setup_rows, 'refresh')[-1]
        init = one([s for s in setup_rows if s['t'] > refresh['t']], 'rgb_init')
        mode = 21 if not j else 10 if epoch['t'] == fhd else 29
        source_link(refresh, init, tables, i, mode)
        dev = epoch['start']['regs'][4]
        require(all(s['cpu'] == 1 for s in (setup, config, tables, run, start))
                and setup['regs'][0] == run['regs'][0] == request
                and setup['command34'][:6] == prefix+[0x42190802, request+28]
                and config['regs'][:4] == [dev, request+28, 1, 0]
                and config['regs'][14] == (0x102e7d4f, 0x102e7a43)[i]
                and tables['regs'][0:2] == [dev, request+0x634] and tables['regs'][5] == request+28
                and tables['regs'][14] == (0x102e77c5, 0x102e74b9)[i]
                and epoch['rgb']['regs'][2] == tables['sources34'][0]
                and run['command34'] == start['command34'] == prefix+[0x42190803, 0, 0]
                and start['regs'][:3] == [dev, request, 0], 'wrong config/start owner')
        if 'planes34' in tables or task:
            log = epoch['name'] == 'nlog'
            o = color.SITES[build][2+log]-color.BASE
            refs = [o+410*(n if log else n % 2) for n in range(6)]
            require(tables['planes34'] == [color.digest(image[p:p+410]) for p in refs],
                    'source windows do not match ROM')
    first = epochs[0]
    group = [s for s in scope if EDGE <= s['t'] < first['reset']['t']]
    release, match, drain = (one(group, tag) for tag in ('stream_end', 'match34', 'drain34'))
    put = one([s for s in group if s['regs'][3] == request], 'cancel_put')
    get = one([s for s in group if s['regs'][9] == request], 'cancel_get')
    irq = one([s for s in group if s['regs'][0] == 1], 'irq34')
    order(release, put, get, match, first['off'], first['ack'], irq, drain, first['reset'])
    stack = put['owner_stack']
    require(release['regs'][0] == 9 and release['regs'][4] == 21 and
            [r['cpu'] for r in (release, put, get, match, irq, drain)] == [0, 0, 1, 1, 1, 1] and
            put['regs'][:5] == [queue+0x4c, queue+0x8c, 1, request, 1] and
            stack[:3] == [queue, 1, request] and stack[9:11] == [(0x102c1929, 0x102c1575)[i], 21] and
            stack[15] == (0x102661c1, 0x10266085)[i] and stack[23:25] == [(0x103ce329, 0x103cd4f9)[i], 0x8000]
            and get['regs'][:2] == [1, request] and get['regs'][4] == queue and get['regs'][10] == queue+0x28
            and get['regs'][6] == match['regs'][13]+8 and match['regs'][0] == 1
            and match['regs'][13] == drain['regs'][13] == first['off']['regs'][13]
            and match['regs'][9:12] == drain['regs'][9:12] == first['off']['regs'][9:12]
            and match['owner_stack'][1:3] == [0x40, 1] and drain['owner_stack'][1:3] == [0x80, 1]
            and irq['regs'][1:3] == [0x14a0002, OWNER['irq34'][i]+1], 'wrong cancellation identity')
    result = dict(release=release['t'], put=put['t'], match=match['t'], drain=drain['t'],
                  updates_without_tables=updates)
    if task:
        tasks(scope, epochs, i)
        notice = one(group, 'notify34')
        order(irq, notice, drain)
        require(notice['cpu'] == 1 and notice['regs'][:2] == [queue, 0x80], 'wrong drain signal')
        post, take, mode, teardown, cancel = (one([s for s in group if k != 'take34' or s['regs'][4] & 0x8000], k)
                                               for k in ('post34', 'take34', 'mode34', 'teardown34', 'cancel34'))
        order(post, take, mode, teardown, release, cancel, put)
        require(cancel['regs'][:3] == [0, callback, 0],
                'not the saved outgoing mode')
        result.update(post=post['t'], take=take['t'], notify=notice['t'])
    return result


SCHEDULES = dict(A='preview', B='preview', C='resume', D='preview', E='resume', F='resume',
                 H='brief', I='resume', J='history', K='edge', L='cross', M='double_170', N='retry_edge',
                 P='near_170', R='boundary_170', S='same_pair')


def check(root, build, arm):
    held = arm in 'AH'
    tone = 'off' if arm in 'DEH' else 'hlg' if arm == 'F' else 'nlog'
    extra = {**OWNER, **TASK} if arm == 'J' else OWNER if arm in 'IKN' else {}
    cfg, folder, lines, rows = observed(root, build, extra)
    require(cfg['arm'] == ('late' if held else 'drop') and cfg['schedule'] == SCHEDULES[arm]
            and cfg['settings'] == list(map(list, ddc.request(1, 10, tone)))
            and [l for l in lines if l.startswith('LAB-HPD ')] ==
            ['LAB-HPD 1 22000', 'LAB-HPD %d 36000' % held] and
            not any(l.startswith(('PR ', 'BR ')) for l in lines), 'wrong cold arm')
    i = int(build == 'C1.62')
    image = master(folder, build)
    result = transition(rows, tone, held, i)
    result.update(recording(rows, folder, lines, cfg, cfg['schedule'], held))
    if 'condition' in result:
        current = pick(rows, 'condition')[-1]
        result.update(condition_live=snapshot(current), condition_snapshot=current['snap'])
    epochs = cycles(lines, i, windows(lines, build, image))
    wide, narrow, writes = frames(root, lines, build, image, tone)
    result.update(production(lines, epochs, wide, narrow, tone, held, result.get('stop')))
    if extra:
        result.update(owner(rows, epochs, image, build, arm == 'J', narrow[0]['time']))
    if not held:
        releases = [s for s in pick(rows, 'stream_end') if s['t'] >= EDGE]
        first = releases[0]
        require(first['regs'][0] == 9 and first['regs'][4] == MODE[tone] and
                result['display'] < first['t'] < result['halt'] and
                result['effective'] < result['reload'], 'wrong release or upload')
        result.update(release=first['t'])
    require(bool(narrow) == ('accepted' in result and not held), 'unexpected narrow FHD route')
    if 'accepted' in result:
        a, b = result['accepted'], result.get('stop', 48*NS)
        active = [j for j in wide+narrow if a < j['time'] < b]
        require(active and (held or result['effective'] < result['admit'] <
                            result['first'] < b and wide[-1]['time'] < result['admit']),
                'first active job or recheck changed')
        result.update(active=len(active), after_raw=active[0]['raw'], after_time=active[0]['time'],
                      active_stored=sum(bool(j['stores']) for j in active),
                      active_w1=sum(a < w['time'] < b for w in writes))
    result.update(guest='BLOCKED' if 'accepted' in result and 'stop' not in result else 'PASS',
                  host=ddc.host_status(cfg))
    return cfg['initial'], result


def compare(build, roots):
    require(set('ABCDEF') <= roots.keys(), 'missing control')
    inputs, report = {}, {}
    for arm, root in roots.items():
        inputs[arm], report[arm] = check(root, build, arm)
    for k in inputs:
        baseline = inputs['D' if k in 'DEH' else 'F' if k == 'F' else 'B']
        require(inputs[k] == baseline, 'different initial state within profile')
        require(all(v == inputs['B'][key] for key, v in inputs[k].items() if key != 'flash.img'),
                'non-profile inputs differ')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=('C1.70', 'C1.62'))
    parser.add_argument('archive', type=Path)
    parser.add_argument('matrix', type=Path, nargs=6, metavar='A_to_F')
    for key in 'HIJKLMNPRS':
        parser.add_argument('--'+key, type=Path)
    args = parser.parse_args()
    roots = dict(zip('ABCDEF', args.matrix))
    roots.update({k: getattr(args, k) for k in 'HIJKLMNPRS' if getattr(args, k)})
    data = dict(archive=archived(args.archive, args.build), **compare(args.build, roots))
    print(json.dumps(data, sort_keys=True))
    if any(data[k]['host'] != 'PASS' for k in roots):
        raise SystemExit('guest and host results differ')
