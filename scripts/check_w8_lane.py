"""Two scheduled IIP rows in the original F12 guest; no camera or movie fixture."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from analyze_frame_producer import BASE, BUILDS, load_master
from avc_pixel_model import library
from avc_w8_lane import AckCut, BIT, Lane, MASK, SITES
from avc_w8_mipu import FILL, H, PITCH, RH, STRIDE, W
from avc_w8_port import ARG, FOLLOW, FRAME, GRAPH, NEXT_WAIT
from avc_w8_prepared import _numbers
from check_avc_output import encode
from check_w8_port import TRACE as PORT, entries, one
from check_w8_raw import PreparedProbe, PreparedSession, run_case
from movie_iip_model import CHROMA_PATCH, HASHES, LIVE_PATCH, MODEL, PHASE_PATCH, PIN, W8_PATCH
from trace_frame_identity import IIP, MIPU
from trace_mipu_image_wait import AUX
from trace_mipu_wait import CLEAR, SET, TIMEOUT, WAIT
import w8_ipcu_model as ipcu

TRACE = PORT.with_name('avc-w8-lane3.json')
GROUP = 0x1000001
TC = 0x31100500
LIVE_STATUS = [0, 0, 0x73c]
ACTIVE = ('live', 'held', 'late', 'no_stream', 'filter', 'no_develop')
CUT = ('held', 'late', 'prior')


def replay(data, build):
    def guest(cls, case):
        class Probe(PreparedProbe):
            producer_type = cls

        class Session(PreparedSession):
            probe_type = Probe

            def connect(self, *args):
                probe = super().connect(*args)
                probe.r.peer_device = ipcu.Peer(device)
                return probe

        # Names overlap between lane and ACK-only controls. The disk backend
        # uses exclusive creation, so no guest may inherit a prior guest's file.
        with TemporaryDirectory() as folder:
            return encode(run_case(data, build, case, h264, Path(folder), session=Session, events=55))

    with library(MODEL/'expeed6_h264.c') as h264, \
            ipcu.library(MODEL/'expeed6_dsp.c') as device:
        runs = {name: guest(Lane, name) for name in ACTIVE}
        cuts = {name: guest(AckCut, name) for name in CUT}
    return evidence(build, sha256(data).hexdigest(), runs, cuts)


def compact_cut(run, previous, name):
    """Check all of the original scenario, except the expected second IRQ level."""
    old = previous['cases'][name]
    for key in ('boot', 'graph', 'fields', 'other', 'device_io', 'data'):
        assert run[key] == previous[key]
    assert run['request'] == previous['payload']
    for key in ('effects', 'services', 'operations'):
        assert old[key] == run[key]
    assert run['edges'][:-1] == old['edges'][:-1]
    edge = run['edges'][-1]
    assert edge == dict(old['edges'][-1], before=[1, int(name == 'held')], after=[0, int(name == 'held')])
    timer = entries(run, 'timer')[1]
    idx = run['steps'].index(timer)
    expected = [dict(x) for x in old['steps']]
    expected[idx]['ack_only'] = True
    if name != 'held':
        expected[idx].update(dest7=0, mbstat=1)
        for step in expected[idx:]:
            step['irq'] = [step['irq'][0], 0]
    assert run['steps'] == expected
    return dict(order=[s['stage'] for s in run['steps'][idx-2:]], send=one(run, 'next_send'),
                rx=entries(run, 'rx12'), timer=timer, ack=one(run, 'ack13'), last=run['steps'][-1])


def evidence(build, digest, runs, cuts):
    old = json.loads(PORT.read_text())[build]
    assert old['sha256'] == digest
    main, held, late, missing, test, absent = (runs[name] for name in ACTIVE)
    common = ('setup', 'packets', 'replies', 'binding', 'cleared', 'listeners', 'resets', 'workers')
    normal = old['cases']['normal']
    for run in runs.values():
        assert run['boot'] == old['boot'] and run['request'] == old['payload']
        assert dict(run['initial'], objects=old['initial']['objects']) == old['initial']
        assert all(run[k] == main[k] for k in common)
        assert not run['data'] and run['device_io'] == sum(x['transfers'] for x in run['live'])
        assert run['steps'][:13] == normal['steps'][:13]
        for k in ('services', 'operations', 'edges', 'effects'):
            assert run[k][:len(normal[k])] == normal[k] and main[k][:len(run[k])] == run[k]
        assert run['payloads'] == main['payloads'][:len(run['payloads'])]
    assert all(c['payloads'] == main['payloads'] for c in cuts.values())
    assert dict(held, irqs=late['irqs'], follow=late['follow']) == late
    assert held['irqs'] == main['irqs'][:2] == late['irqs'][:2]
    assert held['flow'][:-1] == main['flow'][:-1]
    assert held['steps'][16:] == main['steps'][16:]
    assert all(main[k] == held[k] for k in ('live', 'producer', 'counter'))
    assert all(missing[k] == main[k] for k in ('irqs', 'flow', 'counter', 'graph', 'fields', 'gates'))
    assert missing['steps'] == main['steps'][:16] and missing['frame_flags'] == main['frame_flags']
    assert dict(absent, producer=missing['producer'], live=missing['live']) == missing
    assert absent['producer'] == dict(main['producer'], events=[])
    for a, b in zip(absent['live'], main['live']):
        assert dict(a, **{k: b[k] for k in ('crop', 'sha256', 'destinations', 'generation', 'peer_hits')}) == b
    assert missing['live'][0] == main['live'][0]
    assert missing['producer'] == dict(main['producer'], events=main['producer']['events'][:1])
    assert not test['follow'] and not test['graph'] and not test['producer'] and not test['live']
    assert test['irqs'][0] == main['irqs'][0] and test['flow'][:3] == main['flow'][:3]
    assert test['counter'] == main['counter'][:1]

    def graph(r):
        return dict(r['graph'], resume=r['steps'][13:16], gates=r['gates'], frame_flags=r['frame_flags'],
                    fields=[v for v in r['fields'] if v[0] != 'prefix'])

    result = encode(dict(
        build=build, sha256=digest, load_base=BASE, run='PASS', lane3='PASS', card_pixels='PASS',
        companion_output='BLOCKED', avc_submit='BLOCKED', last_use='OPEN', core_b='BLOCKED',
        hypothesis=dict(irq_delivery='supported', wake_proves_freshness='refuted', late_can_cross='supported'),
        model=dict(pin=PIN, patches={p.name: sha256(p.read_bytes()).hexdigest() for p in
                                     (PHASE_PATCH, CHROMA_PATCH, LIVE_PATCH, W8_PATCH)},
                   dsp=ipcu.DSP_SHA256, iip=HASHES['expeed6_iip.c'], iip_model=HASHES['iip_model.c']),
        bench=dict(prefix=PORT.name, mode=6, profile=4, scene='A', exposure_factor=1,
                   mipu_irq='held', iip_irq='scheduled native ISR, not GIC delivery',
                   conditional='filter only: isolated status bit 6, not a model timer'),
        **{k: main[k] for k in common}, wait=one(main, 'other_wait'), payloads=main['payloads'],
        refs=main['initial']['refs'], producer=main['producer'], live=main['live'],
        transfers=main['device_io'], cpu_pixels=main['data'], counter=main['counter'],
        timeline=main['flow'], irqs=main['irqs'], success=graph(main),
        timeout=dict(expiry=held['flow'][-1], graph=graph(held)),
        filter=dict(irq=test['irqs'][-1], state=test['flow'][-1]),
        no_stream=dict(second=missing['live'][1], second_irq=missing['irqs'][-1],
                       terminal=missing['steps'][-1]),
        no_develop=dict(events=absent['producer']['events'], terminal=absent['steps'][-1],
                        outputs=[{k: x[k] for k in ('row', 'src', 'sha256', 'crop', 'generation', 'peer_hits',
                                                    'reads', 'writes', 'bus', 'status', 'destinations')}
                                 for x in absent['live']]),
        f13=dict(packet=main['steps'][16:], late_delivery=late['irqs'][-1],
                 **{k: runs[k]['follow'] for k in ('live', 'held', 'late')}),
        ack_only={name: compact_cut(cuts[name], old, name) for name in CUT}))
    validate(result)
    return result


def check_workers(c):
    b = c['build']
    callback, setter, cell, group = FOLLOW[b]
    type8, reset, _, bank = SITES[b]
    jobs = c['setup']['jobs']
    assert c['binding'] == [[setter, callback | 1]]
    assert c['cleared'] == [type8+14, jobs[0]['descriptor'], 64, type8+18]
    assert [r[:2] for r in c['listeners']] == [
        [type8+0x20, cell-4], [type8+0x22, callback | 1], [type8+0x2c, callback | 1]]
    assert c['listeners'][-1][2:] == [jobs[0]['descriptor'], jobs[0]['fields']]
    assert len(c['resets']) == 1
    r = c['resets'][0]
    assert (r['entry'], r['frame'], r['target'], r['value']) == (reset, 0x30000000, group+0xac, 1)
    assert c['counter'] == [[reset+0x7e, 1], [callback+28, 0]]
    assert c['setup']['masks'] == [0x4045, 0x4045]
    assert [v['command'] for v in c['packets']] == [4, 4, 1, 1]
    replies = c['replies']
    for n, cb in enumerate((callback, AUX[b].image_handler)):
        job = jobs[n]
        conf, start = c['packets'][n], c['packets'][3-n]
        assert job['index'] == n+8 and job['cell'] == bank+(n+8)*48+40
        assert job['task'] == conf['job'] == start['job']
        assert job['packet'] == conf['message'] == start['message']
        assert job['fields'] == [1000, cb | 1, cb | 1] and job['message'] == start['words']
        assert job['descriptor'] == conf['words'][3] == start['words'][3]
        assert job['list'] == job['descriptor']+64
        assert conf['words'][2] == 0x42193081 and start['words'][2] == 0x42193083
        for pkt, reply in ((conf, replies[n]), (start, replies[4-n])):
            assert reply[0] == pkt['words'][1]-1 and reply[0] not in (callback, AUX[b].image_handler)
            assert reply[1:3] == [pkt['words'][2], pkt['words'][4]]
    assert replies[5][1] == 0x42190804 and replies[5][0] == MIPU[b].image_event
    assert [x['task'] for x in c['workers']] == [jobs[1]['task'], jobs[0]['task'], MIPU[b].event_object[0]]
    for x, idx, mask, h in zip(c['workers'], (9, 8, 10), (10, 10, 0x150), (0x1000032, 0x1000019, 0x1000034)):
        w, state = x['wait'], x['state_at_wait']
        assert x['tc'] == w['task'] == 0x31200000+idx*256 and x['state'] == 1
        assert w['mask'] == mask and w['handle'] == h and w['timeout'] == 0xffffffff
        assert x['final'] == state == dict(bits=0, state=2, result=TIMEOUT, head=x['tc'])
        assert x['pc'] == replies[{9: 3, 8: 4, 10: 5}[idx]][-1]
    assert len({x['sp'] for x in c['workers']}) == 3


def check_irq(c, irq, filtered=False):
    b, raw = c['build'], irq['status'][2]
    assert irq['entry'] == IIP[b].irq
    assert irq['status'] == ([0, 0, 0x40] if filtered else LIVE_STATUS)
    assert irq['w1c'] == [[irq['entry']+12+2*i, 24+4*i, v] for i, v in enumerate(irq['status'])]
    table = c['setup']['table']
    mask = 0
    for bit, flag in zip(table[::2], table[1::2]):
        if bit & raw:
            mask |= flag
    assert mask == (4 if filtered else 0x5ab)
    path = irq['path']
    assert path[0][:3] == [AUX[b].irq_dispatch, 0x41051003, mask]
    assert path[1][:3] == [path[0][3]-1, 0x41051003, mask]
    reports = (4,) if filtered else (0xb, 0x2b)
    assert len(path) == 2+7*len(reports)
    for i, flags in enumerate(reports):
        job = c['setup']['jobs'][i]
        entry, enabled, bank, jump, adapter, branch, listener = path[2+7*i:9+7*i]
        assert entry[:4] == [SITES[b][2], flags, i, 0]
        assert enabled[1] == 0x4045 and flags & enabled[1] and bank[1]+40 == job['cell']
        assert jump[:4] == [c['setup']['adapter']-1, flags, job['packet'], c['setup']['adapter']]
        assert adapter[:4] == [AUX[b].dispatch_request, flags, job['packet'], 0]
        assert branch[0] == adapter[0]+24 and branch[1:4] == [0x42193081, flags, job['fields'][1]]
        assert listener == [branch[3]-1, *branch[1:]]
    callback, _, _, cell = FOLLOW[b]
    if filtered:
        assert irq['decisions'] == [] and irq['mark'] == irq['count'] == 1
    else:
        compare, *signal = irq['decisions']
        count = int(irq['name'] == 'first')
        assert compare[:2] == [callback+0x16, count] and compare[-2:] == [11, count]
        assert irq['count'] == irq['mark'] == 0 and irq['pending'] == len(signal) == 1-count
        if signal:
            assert signal[0][:3] == [callback+0x2c, cell, BIT] and signal[0][-2:] == [11, 0]
    return [v[1][1] for v in irq['services'] if v[0] == SET and v[1][0] == GROUP]



def check_timing(c):
    w = c['wait']
    assert [w[k] for k in ('pc', 'frame', 'owner', 'member', 'pattern')] == [
        NEXT_WAIT[c['build']], FRAME, 3, 4, MASK]
    request = w['wait']
    assert [request[k] for k in ('task', 'handle', 'mask', 'mode', 'timeout')] == [
        TC, GROUP, MASK, 1, 1000]
    line = c['timeline']
    assert [e['step'] for e in line] == [
        'parked', 'workers', 'start_flag', 'before_lv', 'first', 'second_held', 'last_tick', 'second']
    end = line[0]['ticks']+request['timeout']+1
    assert end == 1105 and line[0]['state'] == w['state']
    for i, t in enumerate(line):
        assert t['ticks'] == (104 if i < 6 else end-1) and t['ns'] == 50000
        assert t['status'] == ([1, 0, 0] if i < 2 else LIVE_STATUS if i in (5, 6) else [0]*3)
        assert t['irq'] == int(any(t['status'])) and t['group'] == GROUP and not t['skip']
        assert t['worker_states'] == ([1]*3 if not i else [2]*3)
        assert t['count'] == int(i < 4) and t['pending'] == int(i == 7)
        bits = 0x20000000 if i < 4 else 0x62800000
        state = dict(bits=bits, state=2, result=TIMEOUT, head=TC)
        if i == 7:
            state.update(bits=bits | BIT, state=1, result=0, head=request['group'])
        assert t['state'] == state and t['pattern'] == (MASK if i < 7 else state['bits'])
    expiry = c['timeout']['expiry']
    assert expiry == dict(line[6], step='expired', ticks=end,
                          state=dict(line[6]['state'], state=1, head=request['group']))
    start, first, second = c['irqs']
    for irq, event in zip(c['irqs'], (line[2], line[4], line[7])):
        assert irq['name'] == event['step'] and irq['group_bits'] == event['state']['bits']
        assert all(irq[k] == event[k] for k in ('ticks', 'ns', 'count', 'pending'))
    assert start['status'] == [1, 0, 0] and not start['path'] and not start['decisions']
    assert start['services'] == [[SET, [0x1000004, 2], None]]
    unrelated = [0x2000000, 0x40000000, 0x800000]
    assert check_irq(c, first) == unrelated and check_irq(c, second) == [BIT, *unrelated]
    # The unconsumed R3 at bank 9 differs after bank 8 takes the SET arm.
    assert first['path'][:9] == second['path'][:9] and first['w1c'] == second['w1c']
    assert all(a[:4]+a[5:] == b[:4]+b[5:] for a, b in zip(first['path'][9:], second['path'][9:]))
    assert check_irq(c, c['filter']['irq'], filtered=True) == []
    assert c['filter']['state'] == dict(line[2], step='conditional_bit6')


def check_data(c, old):
    p, setup = c['producer'], c['setup']
    windows = {w['channel']: w for w in setup['windows']}
    channels = dict(setup['channels'])
    assert [channels[x] for x in (0x10, 0x14, 0x2000, 0x2100, 0x2608, 0x2648)] == [0, 0, 0x131, 0x121, 3, 3]
    assert windows[8]['pitches'] == [STRIDE]*2 and windows[8]['extent'] == [W, H]
    assert windows[8]['planes'] == [0, STRIDE*H] and windows[8]['offsets'] == [0, 0]
    regs = {a: v for _, a, v in p['setup']}
    assert p['setup'][-1][1:] == [8, 1] and regs[0x30c] == PITCH and regs[0x4c8] == STRIDE
    for i, (_, _, _, raw) in enumerate(p['raw']):
        assert raw == regs[0x310+4*i] and p['raw'][i][0] == c['refs'][i]['raw68']
        obj, row = old['initial']['objects'][i], setup['rows'][i]
        assert obj['ac']['span'][0] == row[2] and obj['planes'][0] == row[8]
        assert p['pairs'][i] == obj['planes'] == [regs[0x488+4*i], regs[0x498+4*i]]

    def poison(w, h):
        return [sha256(FILL*(w*n)).hexdigest() for n in (h, h//2)]

    job, stream = p['events']
    fill = poison(W, H)
    assert p['before'] == [fill, fill] and job['planes'][1] == fill
    assert job['generation'] == stream['generation'] == 1
    assert job['first'] == ['W', p['raw'][0][-1], PITCH*RH]
    assert job['first_w8'] == stream['first'] == ['W', p['pairs'][0][0], W]
    assert job['io']['reads'] == 2*H and job['io']['writes'] == 4+H+H//2
    assert stream['io']['reads'] == 0 and stream['io']['writes'] == H*3
    assert job['at_first_write'] == 0 and stream['at_first_write'] == 0x1000
    assert stream['planes'] == [job['planes'][0]]*2 and all(a != b for a, b in zip(fill, job['planes'][0]))
    assert not c['cpu_pixels'] and c['transfers'] == sum(x['transfers'] for x in c['live'])
    assert [x['row'] for x in c['live']] == [0, 1]
    for i, x in enumerate(c['live']):
        row = setup['rows'][i]
        assert x['selected'] == [row, row] and x['generation'] == 1
        assert x['status'] == LIVE_STATUS and x['level'] == 1 and x['src'] == p['pairs'][i]
        assert x['sha256'] == stream['planes'][i]
        assert x['reads'] == 3*(H+1080) and x['writes'] == 3*(1080+680)
        assert x['first_w8'][1:] == [row[8], W] and x['last_w8'][1:] == [x['src'][1]+(H//2-1)*STRIDE, W]
        assert x['first_w8'][0] < x['first_card'][0] < x['last_card'][0] < x['transfers']
        assert x['first_card'][1:] == [row[3], 1920]
        assert x['outputs'][4][1:3] == ['w2<35<28<28?', -2] and x['outputs'][5][2] == 0
        card = setup['cards'][i]
        assert card['pitch'] == [1920]*2 and card['active'] == [1920, 1080]
        assert windows[3]['planes'] == [0, 0x1ffe00] and card['tag'] == 2
        assert card['planes'] == [row[3]+off for off in windows[3]['planes']]
        assert x['last_card'][1:] == [card['planes'][1]+539*1920, 1920]
        assert x['destinations'][0] == dict(pair=card['planes'], width=1920, height=1080, sha256=x['crop'])
    missing = c['no_stream']
    last, other = c['live'][1], missing['second']
    assert missing['second_irq'] == c['irqs'][2] and missing['terminal'] == c['success']['resume'][-1]
    assert other['sha256'] == fill and other['crop'] == poison(1920, 1080)
    assert other['destinations'][0] == dict(last['destinations'][0], sha256=other['crop'])
    assert all(a != b for a, b in zip(last['crop'], other['crop']))
    assert all(last[k] == other[k] for k in ('row', 'src', 'selected', 'status', 'reads', 'writes', 'bus'))
    absent = c['no_develop']
    assert absent['events'] == [] and absent['terminal'] == missing['terminal']
    assert len(absent['outputs']) == 2
    for x, y in zip(absent['outputs'], c['live']):
        assert x['generation'] == x['peer_hits'] == 0 and y['peer_hits'] > 0
        assert x['sha256'] == fill and x['crop'] == x['destinations'][0]['sha256'] == other['crop']
        assert all(x[k] == y[k] for k in ('row', 'src', 'status', 'reads', 'writes', 'bus'))


def validate(record):
    c = _numbers(record)
    old = _numbers(json.loads(PORT.read_text())[c['build']])
    assert c['sha256'] == BUILDS[c['build']][0] == old['sha256'] and c['load_base'] == BASE
    assert all(c['model'][k] == old['model'][k] for k in ('pin', 'patches', 'dsp'))
    assert c['run'] == c['lane3'] == c['card_pixels'] == 'PASS'
    assert c['avc_submit'] == c['core_b'] == c['companion_output'] == 'BLOCKED' and c['last_use'] == 'OPEN'
    assert c['refs'] == old['initial']['refs']
    check_workers(c)
    check_timing(c)
    check_data(c, old)
    check_graph(c, old)
    check_next(c, old)


def check_graph(c, old):
    b = c['build']
    cb, _, _, cell = FOLLOW[b]
    gate = {'C1.62': 0x1026b0a4, 'C1.70': 0x1026b1e0}[b]
    lane, pending = NEXT_WAIT[b], cell+0x90
    ref = c['refs'][0]
    assert ref['identity'] == [FRAME, GRAPH, ARG] and ref['owner'] == 3 and ref['member'] == 4
    for skip, g in enumerate((c['success'], c['timeout']['graph'])):
        wake, sign, terminal = g['resume']
        event = c['timeout']['expiry'] if skip else c['timeline'][-1]
        assert [x['stage'] for x in g['resume']] == ['return', 'check_sign', 'terminal']
        assert wake['pc'] == lane+4 and wake['result'] == 1-skip and wake['state'] == event['state']
        assert sign['pattern'] == event['pattern'] and terminal['skip'] == skip
        assert [t[2] for t in g['turns']] == [
            0x20000000, 0x30000000, 0x1000000, 0x42000000, 0x2000000, 0x52000000, 0x53000000, 0x3000000]
        assert g['turns'][1][:2] == [TC, GRAPH+0x170] and [t[-1] for t in g['turns']] == [0]+[skip]*7
        assert g['final_bits'] == 0x62800000 and [CLEAR, [GROUP, ~BIT & 0xffffffff], None] in g['flags']
        assert g['flags'].count([SET, [GROUP, BIT], None]) == 1-skip
        writes = [] if skip else [[cb+40, pending, 4, 0, 1]]
        assert g['writes'] == writes+[[lane+30, pending, 4, 1-skip, 0]]
        assert g['gates'] == [['factory', 0, 0, 0, 0, 1, 0], ['lane1_done', 0, 0, 0, 0, 4, 0],
                              ['terminal', 0, 0, 0, skip, 0, 0]]
        clear = {'C1.62': 0x1035c398, 'C1.70': 0x1035d2f0}[b]
        assert [x for x in g['frame_flags'] if x[2] == 'W'] == [
            ['boot', clear, 'W', FRAME+off, 4, 0] for off in (0x30, 0x34)]
        assert all(not x[-1] for x in g['frame_flags'])
        assert c['success']['frame_flags'] == c['timeout']['graph']['frame_flags']+[
            ['node5.2', gate+16, 'R', FRAME+0x30, 4, 0]]
        assert g['visits'] == [[g['terminal'], 0x43080001, GRAPH, cell+0x1dc]]
        assert [x['op'] for x in g['operations']] == (['dispose', 'clear'] if skip else [])
        assert not {x[0] for x in g['route']} & {g['submit'], g['single']}
        assert g['active'] == old['initial']['active'][1:]
        assert g['later_alias'] == c['refs'][4] and g['later_alias']['ac'] == ref['ac']
        assert g['later_alias']['w8'] != ref['w8']
        end = dict(ref, owner=1, member=0, skip=skip)
        if skip:
            end.update(w8=0, ac=0, card_a8=0)
            assert g['heap_calls'] == old['graph']['heap_calls'] and len(g['route']) == 2
            assert ['check_sign', lane+40, 'W', ARG+4, 4, 1] in g['fields']
        else:
            assert not g['heap_calls']
            assert [v[0] for v in g['route'][-4:]] == [gate, gate+16, gate+18, gate+44]
            assert g['route'][-2][1:] == [ARG, 0, FRAME, 0, 0, 0]
            assert all(a != ARG+4 or v == 0 for _, _, op, a, _, v in g['fields'] if op == 'W')
        assert g['changes'] == [end]


def check_next(c, old):
    f = c['f13']
    first, second = c['payloads']
    ref = c['refs'][1]
    assert [first['raw'], second['raw']] == [c['refs'][0]['raw68'], ref['raw68']]
    assert first['frame'] == FRAME and second['frame'] == ref['identity'][0]
    assert first['start'] == second['start'] and first['size'] == second['size'] == 1500
    assert first['raw'] != second['raw'] and first['sha256'] != second['sha256']
    assert first['rows'] == second['rows'] and first['status'] == second['status'] == 0
    send, timer, ack, ret, rx = f['packet'][:5]
    assert send['refs'] == ref and send['command'] == [2, 0, second['start']]
    assert not timer['ack_only'] and ack['intid'] == 0xe3 and rx['intid'] == 0xe4 and ret['result'] == 1
    assert f['packet'][-1]['completion'] == [0x10000000, ref['identity'][1]]
    live, held, late = (f[k] for k in ('live', 'held', 'late'))
    assert held == dict(live, pending=LIVE_STATUS) and live['pending'] == [0, 0, 0]
    assert live['before'] == live['carry'] == live['bits'] == 0x62800000
    assert live['tc'] == TC and live['identity'] == ref['identity'] and live['packet'] == ref['identity'][1]+0x170
    assert live['wait'][1:] == [WAIT, [GROUP, MASK, 1, c['wait']['wait']['pattern_output']], 1000]
    assert live['state'] == 2 and live['initial'] == live['pattern'] == MASK and live['count'] == 0
    delivered = f['late_delivery']
    assert delivered['ticks'] == c['timeout']['expiry']['ticks'] and delivered['name'] == 'after_terminal'
    assert check_irq(c, delivered) == check_irq(c, c['irqs'][2])
    assert late == dict(live, returned=1, carry=0x63800000, state=1, pattern=0x63800000,
                        output=0x63800000, completion=[0x30000000, ref['identity'][1]], skip=0)
    for name in CUT:
        x = c['ack_only'][name]
        previous = old['cases'][name]
        assert x['send'] == one(previous, 'next_send') and x['rx'] == entries(previous, 'rx12')
        assert x['ack']['intid'] == 0xe3 and x['timer']['ack_only'] and x['timer']['ns'] == 100000
        assert x['timer']['irq'] == [1, int(name == 'held')] and x['ack']['irq'] == [0, int(name == 'held')]
        if name == 'held':
            assert not x['rx'] and x['last']['stage'] == 'next_blocked' and x['last']['state']['state'] == 2
        else:
            assert x['last']['completion'] == f['packet'][-1]['completion'] and x['last']['irq'] == [0, 0]
            assert x['timer']['dest7'] == 0 and x['rx'][0]['ns'] == 50000
            assert x['order'][:2] == (['next_send', 'rx12'] if name == 'late' else ['rx12', 'next_send'])


def main():
    if not __debug__:
        raise SystemExit('validation requires assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=BUILDS)
    parser.add_argument('master', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check-trace', action='store_true')
    mode.add_argument('--trace', action='store_true')
    args = parser.parse_args()
    result = replay(load_master(args.master, args.build), args.build)
    if args.check_trace and result != json.loads(TRACE.read_text())[args.build]:
        raise SystemExit('changed lane 3 evidence: inspect --trace before updating')
    if args.trace:
        print(json.dumps(result, indent=2))
    else:
        print(f'{args.build} PASS: two IIP rows, second report wakes F12; poison also wakes; '
              'old IRQ can wake F13; BLOCKED: W2, frame+30=0; OPEN: last use')


if __name__ == '__main__':
    main()
