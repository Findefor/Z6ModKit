"""F12 IPCU signalling, expiry and cross-request controls. No camera, no Core B execution."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from analyze_frame_producer import BASE, BUILDS, load_master
from avc_pixel_model import library
from avc_w8_irq import BOOT, IRQS
from avc_w8_payload import SITES, TABLE
from avc_w8_port import ARG, FRAME, GRAPH, FOLLOW, NEXT_WAIT, PLANE_SPAN, REPLY_WORD, Port
from avc_w8_prepared import ROUTES, _numbers
from check_avc_output import encode
from check_w8_raw import COMPANION, PreparedProbe, PreparedSession, run_case
from movie_iip_model import MODEL, PIN
from trace_mipu_wait import CLEAR, SET, TIMEOUT, WAIT
import w8_ipcu_model as ipcu

TRACE = COMPANION.with_name('avc-w8-port.json')
SCENARIOS = ('silent', 'inside', 'outside', 'normal', 'early', 'bind', 'ack', 'held', 'late', 'prior')
ACK, RX, TASK = 0x1000036, 0x1000037, 0x31100300


def peer_control(lib):
    """Isolated model only. Zero echo from the guest alone is not discriminating."""
    p = ipcu.Peer(lib)
    for i in range(10):
        p.write(0x4c0+i*4, 0xa000+i)
    p.write(0x140, 0x5a17)
    p.write(0x108, 0)
    assert p.deadline is None
    p.write(0x100, 1)
    p.write(0x108, 1)
    p.advance(49999)
    assert p.deadline == 50000 and p.irq == (0, 0)
    p.fire()
    words = [p.read(0x4c0+i*4) for i in range(10)]
    assert words == [0x5a17]+[0]*8+[0xa009]
    p.write(0x134, 1)
    p.write(0x494, 1)
    assert p.irq == (1, 1)
    p.write(0x494, 2)
    assert p.irq == (1, 0)
    p.write(0x134, 2)
    assert p.irq == (0, 0)
    return words


def replay(data, build):
    class Probe(PreparedProbe):
        producer_type = Port

    class Session(PreparedSession):
        probe_type = Probe

        def connect(self, *args):
            probe = super().connect(*args)
            probe.r.peer_device = ipcu.Peer(device)
            return probe

    with TemporaryDirectory() as root, library(MODEL/'expeed6_h264.c') as h264, \
            ipcu.library(MODEL/'expeed6_dsp.c') as device:
        echo = peer_control(device)
        runs = {case: run_case(data, build, case, h264, Path(root), session=Session, events=55)
                for case in SCENARIOS}
    return evidence(build, sha256(data).hexdigest(), echo, encode(runs))


def evidence(build, digest, echo, runs):
    """Share only equal observations. Compare even the unmodified #30 prefix."""
    old = json.loads(COMPANION.read_text())[build]
    assert old['sha256'] == digest
    main = runs['normal']
    prefix = main['prefix']
    for key, value in prefix.items():
        assert value == old['normal'][key], key
    assert dict(runs['bind'], other=main['other']) == main
    controls = {}
    for name in ('inside', 'outside'):
        altered = runs[name]
        req = altered['request']
        assert dict(altered, request=main['request']) == runs['silent']
        assert dict(req, table=main['request']['table']) == main['request']
        controls[name] = req['table']
    traces = {}
    for name in ('normal', 'silent', 'early', 'ack', 'held', 'late', 'prior'):
        run = runs[name]
        keys = ('operations', 'services', 'edges', 'effects', 'steps')
        traces[name] = {key: run[key] for key in keys}
        for key in set(run)-set(keys):
            assert run[key] == main[key], (name, key)
    assignments = prefix['assignments'][4:]
    initial = main['initial']
    initial['objects'] = [dict(n=r['n'], ac=r['descriptor'], w8=r['w8'],
                               record=r['w8_record'], planes=r['planes'], span=PLANE_SPAN)
                          for r in assignments]
    graph = prefix['graph']
    result = encode(dict(
        build=build, sha256=digest, load_base=BASE, run='PASS',
        request='PASS', transport_ack='PASS', reply='PASS', wait='PASS',
        command_completion='BLOCKED', pixels='BLOCKED', last_use='OPEN',
        avc_submit='BLOCKED', second_clip='BLOCKED', bit10='OPEN',
        hypothesis=dict(ack_is_reply='refuted', stale_can_satisfy_next='supported',
                        response_proves_execution='refuted', safe_reuse='open'),
        model=dict(old['model'], dsp=ipcu.DSP_SHA256, ns=50000, isolated_echo=echo,
                   peer='ipcu_answer: signalling only'),
        bench=dict(mode=6, profile=4, prefix=COMPANION.name, generation=None,
                   table='mapped zeros except inside/outside', core_b=False,
                   delivery='virtual timer, host-routed GIC IAR, native handlers through EOI'),
        first={k: v for k, v in graph.items() if k != 'turns'},
        **{k: main[k] for k in ('boot', 'initial', 'fields', 'graph', 'other', 'data', 'device_io')},
        binding=runs['bind']['other'], payload=main['request'], table_controls=controls, cases=traces))
    validate(result)
    return result


def entries(run, name):
    return [s for s in run['steps'] if s['stage'] == name]


def one(run, name):
    step, = entries(run, name)
    return step


def check_irqs(run, build):
    b, route = BOOT[build], ROUTES[build]
    for e in run['edges']:
        line = e['line']
        irq = IRQS[line]
        assert e['intid'] == e['eoi'] == irq and e['before'][line] and not e['after'][line]
        trace = e['trace']
        assert [x[0] for x in trace] == ['irq', 'wrapper', 'isr', 'dispatch', 'callback'] + (
            ['notify', 'reply_set'] if line else ['ack_set'])
        assert trace[0][1] == b.irq_entry
        assert trace[2][2] == irq and trace[3][1:] == [route.port-0xd6, 1, line]
        assert trace[4][1:] == [route.device+0x22, line, 7*line]
        assert e['calls'] == [[SET, [RX if line else ACK, 1]]]
        ops = [op[1:] for op in run['operations'][e['first']:e['last']]]
        if line:
            assert trace[5][2] == e['packet'] == b.callbacks-0x64
            assert e['words'] == [0]*9
            assert ops == [['R', 0x84, 0x480]] + [
                ['R', 0x4c0+i*4, x] for i, x in enumerate(e['words'])] + [['W', 0x494, 2]]
        else:
            assert ops == [['R', 0x80, 0x100], ['R', 0x138, 2], ['W', 0x134, 2]]


def check_requests(c):
    build = c['build']
    s = SITES[build]
    q, first = c['payload'], c['first']
    p, table, program = q['payload'], q['table'], q['program']
    assert q['frame'] == FRAME and q['raw_descriptor'] == c['initial']['refs'][0]['raw68']
    assert q['call'] == s.graph_call and q['sender'] == s.sender and q['post'] == ROUTES[build].post
    assert q['envelope'] == s.envelope and p['size'] == 0x5dc and p['write_end'] == 0x582
    assert p['address'] == s.envelope+12 and p['status_slot'] == p['address']+8
    assert first['command'] == [2, 0, p['address']]
    assert first['packet'] == GRAPH+0x118 and first['key'] == [1, 0]
    assert table['widths'] == [[1, 144], [2, 108]] and table['reads'] == 252
    assert table['sha256'] == sha256(bytes(0x168)).hexdigest() and not table['changed']
    inside, outside = (c['table_controls'][k] for k in ('inside', 'outside'))
    assert outside == dict(table, markers=[TABLE+0x168])
    assert inside['rows_sha256'] != table['rows_sha256']
    assert [r[:2] for r in inside['changed']] == [[TABLE, s.rows], [TABLE+0x90, s.rows+0x1e0]]
    assert program['size'] == 0x27800 and not program['transfer_seen']
    assert program['offset']+BASE == program['start'] and program['destination'] == 0x80300000
    assert c['boot']['cloned'][3] == ROUTES[build].device+0x23
    assert c['model']['dsp'] == ipcu.DSP_SHA256 and c['model']['pin'] == PIN
    assert c['model']['isolated_echo'] == [0x5a17]+[0]*8+[0xa009]
    for run in c['cases'].values():
        assert [[pc, ipcu.BASE+off, 4, val] for pc, op, off, val in run['operations'][:8]
                if op == 'W'] == first['writes']
        check_irqs(run, build)


def check_transport(c):
    first, cases = c['first'], c['cases']
    full, silent, early = (cases[k] for k in ('normal', 'silent', 'early'))
    w = first['wait']
    assert [w[k] for k in ('task', 'handle', 'group', 'mask', 'mode', 'timeout')] == [
        TASK, ACK, 0x200026a0, 1, 1, 0xffffffff]
    assert silent['steps'] == full['steps'][:2] and not silent['edges']
    assert one(silent, 'held')['ns'] == 49999 and first['state'] == one(full, 'held')['state']
    assert first['state'] == dict(bits=0, state=2, result=TIMEOUT, head=TASK)
    timer = one(full, 'timer')
    assert timer['ns'] == 50000 and timer['mbadr'] == [0x100, 0x480]
    assert [timer[k] for k in ('ack', 'dest7', 'mbstat')] == [2, 2, 0x81]
    assert one(full, 'ack12')['bits'] == [1, 0]
    wait = one(full, 'reply_wait')
    assert wait['state'] == first['state'] and wait['irq'] == [0, 1]
    assert [wait['wait'][k] for k in ('task', 'handle', 'group', 'mask', 'timeout')] == [
        TASK, RX, 0x200026c0, 1, 10000]
    assert [(r['handle'], r['result']) for r in entries(full, 'return')] == [
        (ACK, 1), (RX, 1), (0x1000001, 0)]
    assert one(full, 'rx12')['bits'] == [1, 1] and one(full, 'sender')['bits'] == [1, 0]
    assert one(full, 'builder')['result'] == 1 and one(full, 'lane')['completion'] == [1 << 28, GRAPH]
    services = [[CLEAR, [ACK, 0xfffffffe], None], [WAIT, [ACK, 1, 1], 0xffffffff],
                [SET, [ACK, 1], None], [WAIT, [RX, 1, 1], 10000],
                [SET, [RX, 1], None], [CLEAR, [RX, 0xfffffffe], None]]
    assert full['services'] == services and silent['services'] == services[:2]
    assert early['services'] == [services[i] for i in (0, 4, 2, 1, 3, 5)]
    assert one(early, 'inner')['result'] == one(early, 'upper')['result'] == 1
    assert early['effects'] == full['effects']
    b = c['build']
    s, reply = SITES[b], REPLY_WORD[b]
    assert [e[2:] for e in full['effects']] == [
        ['W', s.envelope, 4, 1], ['W', reply, 4, 0], ['R', reply, 4, 0],
        ['W', s.envelope+20, 4, 0], ['R', s.envelope+20, 4, 0], ['W', s.envelope, 4, 0]]


def check_late(cases):
    ack, held, late, prior = (cases[k] for k in ('ack', 'held', 'late', 'prior'))
    assert entries(ack, 'timer')[0]['irq'] == [1, 0]
    assert one(ack, 'reply_wait')['state']['state'] == 2 and one(ack, 'reply_wait')['irq'] == [0, 0]
    for run in (ack, held, late, prior):
        assert entries(run, 'upper')[0]['result'] == entries(run, 'builder')[0]['result'] == 0
        assert entries(run, 'expired')[0]['ticks'] == [104, 10105]
        nxt = one(run, 'next_send')
        pivot = run['steps'].index(nxt)
        assert all(x['frame'] == FRAME for x in run['steps'][:pivot])
        assert all(x['frame'] == nxt['identity'][0] for x in run['steps'][pivot:])
        assert all(nxt[key] == nxt['refs'][key] for key in ('owner', 'member', 'skip'))
        assert nxt['task'] == TASK and nxt['packet'] == 0x3003c918 and nxt['busy'] == 1
        assert nxt['identity'] == nxt['refs']['identity'] and nxt['raw'] == nxt['refs']['raw68']
        assert run['steps'][-1]['irq'] == [0, 1]
        assert [e['line'] for e in run['edges']] == ([0, 1, 0] if run is late or run is prior else [0, 0])
    stop = held['steps'].index(one(held, 'next_send'))+1
    assert late['steps'][:stop] == held['steps'][:stop]
    assert late['operations'][:20] == held['operations'][:20] and late['steps'][stop]['stage'] == 'rx12'
    assert one(late, 'rx12')['bits'] == [0, 1] and one(prior, 'next_send')['bits'] == [0, 1]
    for run in (held, ack):
        assert one(run, 'next_blocked')['state'] == dict(bits=0, state=2, result=TIMEOUT, head=TASK)
    for run in (late, prior):
        assert one(run, 'rx12')['ns'] == 50000
        assert entries(run, 'timer')[1]['ns'] == 100000
        assert entries(run, 'upper')[1]['result'] == entries(run, 'builder')[1]['result'] == 1
        assert entries(run, 'lane')[1]['completion'] == [1 << 28, 0x3003c800]


def check_lifetime(c):
    b = c['build']
    start, graph = c['initial'], c['graph']
    refs, objects = start['refs'], start['objects']
    ids = [r['ac'] for r in refs]
    assert len(set(ids)) == 4 and ids[4:] == ids[:3]
    assert len({r['w8'] for r in refs}) == len({o['record'] for o in objects}) == 7
    assert start['ac']['history'] == start['ac']['pending'] == ids[:3]
    assert start['ac']['rotation'] == ids[3:7]
    assert start['w8'][2] == start['w8'][3] == [r['w8'] for r in refs[4:]]
    for i, (r, o) in enumerate(zip(refs, objects)):
        assert r['n'] == o['n'] == i+12 and r['w8'] == o['w8'] and r['ac'] == o['ac']['address']
        assert r['ac'] != r['mirror130'] and o['span'] == PLANE_SPAN
        assert o['ac'] == objects[i % 4]['ac'] and o['ac']['span'] == [0x8af14400+i % 4*0xd800, 0xd800]
        y = 0xedb82c00+i % 2*PLANE_SPAN
        assert o['planes'] == [y, y+0x22c2c0]
    full = c['cases']['normal']
    other = one(full, 'other_wait')
    assert other['pc'] == NEXT_WAIT[b] and other['wait']['task'] == 0x31100500
    assert other['state']['state'] == 2 and other['state']['bits'] == 0x20000000
    assert other['wait']['timeout'] == 1000 and other['wait']['mask'] == 0x81000000
    assert other['pattern'] == one(full, 'check_sign')['pattern'] == 0x81000000
    assert one(full, 'expired')['ticks'] == [104, 1105]
    assert [op['op'] for op in graph['operations']] == ['dispose', 'clear']
    assert graph['changes'] == [[12, dict(refs[0], owner=1, member=0, skip=1, ac=0, w8=0, card_a8=0)]]
    assert graph['markers'][0][:3] == [graph['terminal'], 0x43080001, GRAPH] and len(graph['markers']) == 1
    assert graph['active'] == start['active'][1:] and graph['pending'] == start['pending']
    assert [[pc, a] for a in (objects[0]['record'], refs[0]['w8'])
            for pc in (graph['heap'], graph['heap']+0x3a)] == graph['heap_calls']
    assert [(pc, v) for _, pc, op, addr, _, v in c['fields'] if op == 'W' and addr == ARG+4][-1] == (
        NEXT_WAIT[b]+0x28, 1)
    assert [v for _, _, op, addr, _, v in c['fields'] if op == 'R' and addr == FRAME+0xac] == [ids[0]]
    callback, setter, cell, group = FOLLOW[b]
    assert c['other'] == dict(c['binding'], value=0, hits=[])
    assert c['binding']['hits'] == [[setter, callback | 1]] and c['binding']['value'] == callback | 1
    assert c['binding']['cell'] == cell and c['binding']['event_cell'] == group
    assert c['other']['counter'] == 1 and not c['data'] and not c['device_io']


def validate(record):
    c = _numbers(record)
    assert c['sha256'] == BUILDS[c['build']][0] and c['load_base'] == BASE
    assert all(c[k] == 'PASS' for k in ('run', 'request', 'transport_ack', 'reply', 'wait'))
    assert all(c[k] == 'BLOCKED' for k in ('command_completion', 'pixels', 'avc_submit', 'second_clip'))
    assert c['last_use'] == c['bit10'] == 'OPEN' and c['bench']['generation'] is None
    assert not c['bench']['core_b'] and c['bench']['profile'] == 4
    check_requests(c)
    check_transport(c)
    check_late(c['cases'])
    check_lifetime(c)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=BUILDS)
    parser.add_argument('master', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check-trace', action='store_true')
    mode.add_argument('--trace', action='store_true')
    args = parser.parse_args()
    result = replay(load_master(args.master, args.build), args.build)
    if args.check_trace and result != json.loads(TRACE.read_text())[args.build]:
        raise SystemExit('changed IPCU evidence: inspect --trace before updating')
    if args.trace:
        print(json.dumps(result, indent=2))
    else:
        print(f'{args.build} PASS: two IPCU waits, old reply accepted by F13, lane 3 expires; '
              'BLOCKED: Core B execution, pixels, AVC; OPEN: final use')


if __name__ == '__main__':
    main()
