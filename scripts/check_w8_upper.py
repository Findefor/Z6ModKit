"""Cold upper START and a separate pre-opened STOP/owner counterexample."""

import argparse
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from analyze_frame_producer import BASE, BUILDS, load_master
from avc_pixel_model import library, Model
from avc_pixel_request import PixelRequests
from avc_producer_stream import frame_addresses
from avc_w8_frame import SITES as FRAME
from avc_w8_prepared import _numbers
from avc_w8_property import KEY, SITES as PROP, QUEUE_APPEND, QUEUE_UNPACK
from avc_w8_restart import SITES as START
from avc_w8_upper import GPIO, UpperLane, SITES
from check_avc_output import before_open, encode
from check_avc_pixels import execute
from check_movie_file import Recording
from check_w8_admission import Boundary
import check_w8_frame as previous
from check_w8_raw import PreparedProbe, PreparedSession
from movie_iip_model import MODEL
from trace_avc_service import SERVICE
from trace_card_avc import AVC_ACTIVE
import w8_ipcu_model as ipcu

TRACE = Path(__file__).resolve().parents[1] / 'docs/experiments/avc-w8-upper-start.json'


class ColdMovie(Recording):
    lower_checkpoint = False


class Probe(PreparedProbe):
    producer_type = UpperLane


class Session(PreparedSession):
    probe_type = Probe


DIAGNOSTIC = ('storage', 'no_storage', 'media')
COLD = ('cold', 'omit', 'no_cache', 'no_mode', 'latch', 'no_ui') + DIAGNOSTIC
WARM = ('stream', 'no_gpio', 'first_b', 'cached', 'late', 'no_develop')


def guest(data, build, h264, peer, name, *, session_type=Session):
    session = session_type(name)

    def observe(planes, movie, requests, flow):
        r = planes.r
        r.bridge, r.peer_device = flow, ipcu.Peer(peer)
        r.movie, r.requests, r.probe = movie, requests, planes

    with ExitStack() as stack:
        try:
            if name in COLD:
                model = Model(h264, frame_ns=8_341_667, boundary_sync=True, gate_command=True)
                service, alarm = stack.enter_context(before_open(data, build, 62, model, session.prepare))
                # The scheduler marks the third thread runnable; no config client ran on it.
                service.trace.put(service.tasks[2]+0x2b, 'B', 1)
                movie = ColdMovie(service, build, [], mutex_capacity=64, recording_checkpoint=False)
                service.alarm = alarm
                requests = PixelRequests(service, build)
                planes = session.connect(service, model, build, 'AB')
                observe(planes, movie, requests, None)
                planes.attach(stack, [])
            else:
                assert name in WARM
                folder = stack.enter_context(TemporaryDirectory())
                execute(data, build, h264, 'AB', Path(folder)/'probe.MOV', producer=session,
                        event_capacity=62, mutex_capacity=64, capture_start=observe)
        except Boundary as end:
            return end.args[0]
    raise AssertionError('unexpected continuation into isolated movie fixture')


def replay(data, build):
    with library(MODEL/'expeed6_h264.c') as h264, ipcu.library(MODEL/'expeed6_dsp.c') as peer:
        runs = {name: encode(guest(data, build, h264, peer, name)) for name in COLD+WARM}
    return evidence(build, sha256(data).hexdigest(), runs)


def anchor(build):
    old = json.loads(previous.TRACE.read_text())[build]
    previous.validate(old)
    return old


def reference(old, name):
    return dict(old['stream'], **old['controls'].get(name, {}))


def fingerprint(obj):
    return sha256(json.dumps(obj, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def comparable(run, cold):
    # Compare every original capture column except the new upper log
    # and event handles. The cold guest cannot have the warm codec tail.
    fields = {k: v for k, v in run.items() if k not in ('upper', 'log', 'codec', 'submissions')}
    fields['selection'] = dict(fields['selection'])
    del fields['selection']['events']
    if not cold:
        fields['submissions'] = run['submissions']
        if run['codec']:
            fields['codec'] = dict(run['codec'], end=dict(run['codec']['end']))
            del fields['codec']['end']['continuation']
    return fields


def compact(name, run, old):
    e = dict(run['upper'])
    e['log'] = [row for row in run['log'] if row[0] in (
        'request', 'higher', 'snapshot', 'phase', 'start', 'missing', 'refuse', 'open_result',
        'emit', 'self_post', 'higher_stop', 'node5.2', 'terminal', 'writer_reply', 'lane3')]
    if 'pictures' not in run:
        return e
    baseline = reference(old, name)
    actual = comparable(run, e['cold'])
    expected = comparable(baseline, e['cold'])
    assert actual == expected, [k for k in actual if actual[k] != expected[k]]
    e.update(match=fingerprint(actual), groups=run['selection']['events'], submissions=run['submissions'],
             terminal=run['terminal'], crops=[(x['generation'], x['crop']) for x in run['pictures']])
    if run['codec']:
        e['end'] = run['codec']['end']['continuation']
    return e


def evidence(build, sha, runs):
    old = anchor(build)
    # Delta against the matching execution family; delete missing columns
    # explicitly. Never infer a codec result for an early stop.
    cases = {k: encode(compact(k, runs[k], old)) for k in COLD+WARM}
    delta = {}
    for family in (COLD, WARM):
        base = cases[family[0]]
        for k in family[1:]:
            changes = {a: v for a, v in cases[k].items() if base.get(a) != v or a not in base}
            delta[k] = dict(remove=sorted(base.keys()-cases[k].keys()), replace=changes)
    record = dict(build=build, sha256=sha, load_base=hex(BASE), run='PASS',
                  upper_open='BLOCKED', connected_mov='BLOCKED', last_use='OPEN', tones='NOT RUN',
                  baseline=previous.TRACE.name, baseline_sha256=fingerprint(old),
                  cold=cases['cold'], stream=cases['stream'], controls=delta)
    validate(record)
    return record


def expand(record):
    cases = {}
    for family in (COLD, WARM):
        cases[family[0]] = base = record[family[0]]
        for name in family[1:]:
            diff = record['controls'][name]
            assert set(diff['remove']) <= base.keys() and not set(diff['remove']) & diff['replace'].keys()
            cases[name] = {**{k: v for k, v in base.items() if k not in diff['remove']}, **diff['replace']}
    assert set(record['controls']) == set(COLD[1:]+WARM[1:])
    return cases


def rows(log, key):
    return [r[1:] for r in log if r[0] == key]


def check_settings(b, name, u):
    p, q, s = PROP[b], START[b], SITES[b]
    matched, four = name != 'no_cache', name != 'omit'
    ready = int(four and matched)
    size = 3+four
    mask = 15 if four else 7
    path = u['path']
    assert [x[0] for x in u['defaults']] == [0, 4, 0x168c]
    for key, kind, rom, value, cell, writes, actual in u['defaults']:
        assert kind == 7 and value == actual == (0 if key else 0xffffffff) and rom != cell
        assert len(writes) == 1 and writes[0][1:] == [cell, 4, value]
    getter, keys, dest, changes, cache = u['batch']
    assert getter == p.selectors[0]-4
    assert keys == [0x209, 0x1186, 4, 0, 0x41d, 0x56b, 0xc29, 0x203a]
    assert cache == ([0, 0, 0, 0xffffffff, 0, 1, 4, 0] if matched else [0]*8)
    assert changes == [[0x1010181a, dest+4*i, 4, 0, x] for i, x in enumerate(cache) if x]
    assert u['reports'] == [[pc+(6 if not i else 2), key, bits] for i, (pc, key, bits)
                            in enumerate(zip(p.selectors[:size], (1, 8, 2, 4), (1, 3, 7, 15)))]
    assert rows(path, 'poll')[1:] == [[p.caller-0x2a, 0xffffffff, cache[3]]] + [[p.caller-0x1c, 0, 0]]*matched
    assert rows(path, 'publish') == [[p.publish, mask, mask]]*matched
    assert rows(path, 'send') == ([[p.reset+0x3c, KEY, 0, 1], [p.reset+0x4c, 0x1b28, 0, 1]]
                                 + [[p.publish+0x1e, 0x1b28, mask, 1]]*matched
                                 + [[p.publish+0x30, KEY, 1, 1]]*ready)
    packets = rows(path, 'queue')
    assert [x[0] for x in packets] == [QUEUE_APPEND, QUEUE_UNPACK]*ready
    if ready:
        assert packets[0][1:] == packets[1][1:] and packets[0][2:] == [KEY, 1, 1]
    notice, = rows(path, 'notify')
    assert notice[:2] == [q.parameter_receiver, 0x043f0000]
    assert [r for r in notice[3] if r[0] in (KEY, 0x168c)] == [[KEY, 1]]*ready
    assert u['property'] == [2 if name in ('no_ui', 'no_cache') else 0x32, 1, 0]
    assert u['settings_task'][0] == 0x20000
    base, valid, other = u['snapshot']
    assert (valid, other) == (ready, 0)
    assert [v[-1] for v in u['settings'][:size]] == [1, 3, 7, 15][:size]
    assert u['settings'][size:] == [[0x10101a8e, p.current, 4, 0, 1],
                                    [q.valid_store, base+0x18c, 1, 0, 1]]*ready
    snapshots = rows(u['log'], 'snapshot')
    assert snapshots == [[q.compare, ready, ready]]*(1 if name in DIAGNOSTIC else 2)
    if not matched:
        assert not u['flags'] and not u['changes'] and not u['inputs']
        return
    assert u['keys'][1] == [KEY, 4, 0x168c, 0x4000011b, 0x4000011c, 0x40000330, 0x40000112, 0x40000100]
    mode = name != 'no_mode'
    assert rows(path, 'or') == [[s.mask_or, 2]]*mode + [[s.mask_or, 16]]
    inputs = [0]*6 + [int(name == 'latch'), 18 if mode else 16]
    assert [x[2] for x in u['inputs']] == [inputs]*2
    assert u['changes'] == [[s.rule+0x2a, 0], [s.rule+0x3e, 0x168c, 0]]*2
    assert u['flags'] == [[0x1010060c, 0x168c, 0]]*2


def check_admission(b, name, u):
    s, q = SITES[b], START[b]
    cold, log = name in COLD, u['log']
    assert u['cold'] is cold and u['checkpoint'] == [int(not cold)]*2
    assert u['lower_enable'] == (None if cold else [SERVICE[b].outer_handler+0x24, AVC_ACTIVE, 1, 0, 1])
    if name != 'no_storage':
        assert u['objects'] == [[s.storage+0x3c, s.objects+i*4, 4, 0, a]
                                for i, a in enumerate((0x1570d840, 0x158eac80))]
    else:
        assert 'objects' not in u
    if name in DIAGNOSTIC:
        assert not rows(log, 'start') and not rows(log, 'open_result') and 'end' not in u and not u['phase']
        if name == 'media':
            assert u['blocked'] == [s.probe, s.status, 0x2b000010, 0x101, 2, 0, 0]
        else:
            assert u['query'] == [s.query, 0x043a0082 if name == 'no_storage' else 0x043a0085, 0, 0]
        return
    assert not rows(u['path'], 'query')
    enabled = int(not cold)
    assert u['phase'] == [[s.phase_load, s.slots-8, enabled], [s.phase_load+(32 if cold else 6), enabled]]
    assert rows(log, 'start')[0][0] == q.start
    assert rows(log, 'open_result') == [[q.result, 0, 0x80000000 if name in ('omit', 'no_cache') else 0x80000001]]
    assert [r[1] for r in rows(log, 'higher')[:3]] == [0x20000, 0x10, 0x4000]
    assert rows(log, 'self_post')[0][-1] == 0x4000 and len(rows(log, 'higher_stop')) == 1
    assert [r[1:] for r in rows(log, 'phase')] == [[0, i] for i in (1, 2, 3)]
    assert not any(r[1] == 0x04180001 for r in rows(log, 'emit'))
    d = u['decisions']
    if name in ('omit', 'no_cache'):
        assert len(rows(log, 'missing')) == 2 and not d
        return
    assert not rows(log, 'missing')
    assert rows(d, 'condition') == [[s.check35, 0, 0]]*2
    bits = rows(d, 'bits')
    record = bits[0][2]
    assert rows(d, 'slot') == [[s.classify, 0, 0, record+offset, 0] for offset in (0x48, 0x68)]*2
    assert bits == [[s.bit1+off, flags, record, 0, 0, 0, 0]
                    for off, flags in [(0, 0), (4, 1), (0x8c, 1), (0x90, 0x80000001)]*2
                    + [(0x11a, 0x80000001)]*(name == 'no_mode')]


def check_owner(b, name, u):
    s, f = SITES[b], FRAME[b]
    cold = name in COLD
    if name != 'no_gpio':
        store, = u['gpio']
        assert store == [f.owner_load-0x234, GPIO, 4, 0, 0xc1802c44]
        assert u['descriptor'] == [0xc1802c44, 0x23, 4, 0x04282008]
    if 'immediate' not in u and 'end' not in u:
        return
    flow = u['immediate' if cold else 'end']
    assert rows(u['log'], 'emit')[-1][1:] == [0x04180101, 3]
    assert flow['route'][0][1:4] == [f.relay, 0x04180101, 3]
    fifo = flow['fifo' if cold else 'before']
    last = [f.owner_done | 1, 3]
    assert len(fifo) == (2 if name == 'no_cache' else 6)
    assert fifo[-2 if cold else -1] == last and fifo[-1 if cold else -2][1] == 0
    if cold:
        assert flow['before'] == fifo[:-1] and not flow['posts']
    else:
        assert flow['posts'] == [2] and flow['ack']['bits'] == 2 and flow['stage'] == [3, 0]
        assert [x['event'] for x in flow['io']] == ['open'] and flow['depth'] == 20
        assert flow['load'][:4] == [f.owner_load, GPIO, 0 if name == 'no_gpio' else 0xc1802c44, s.gpio_read]
    calls = [r[-1] for r in rows(flow['callbacks'], 'dispatch')]
    assert calls == [p[0] for p in u.get('mode', []) + fifo[:len(fifo)-(name == 'no_gpio')]]
    if name == 'no_gpio':
        assert not u['gpio'] and not u['pins'] and not u['owner'] and flow['remaining'] == [last]
        assert 'backlog' not in flow
        return
    assert not flow['remaining'] and flow['pending'] == [0, 0, 0]
    if not cold:
        assert len(flow['backlog']) == flow['depth'] and not flow['remaining_depth']
    assert [r[-1] for r in u['state'] if r[1] == u['state'][0][1]] == [2, 3, 4]
    _, descriptor, caller = rows(u['owner'], 'read')[-1]
    assert descriptor == 0xc1802c44
    assert u['pins'][-1] == [s.gpio_read+32, 0x04282008, 4, 0x00100010, caller]
    lookup, = rows(u['owner'], 'lookup')
    if name == 'no_ui':
        assert not u['ui'] and not lookup[2]
    else:
        assert u['ui'][0] == ['install', s.phase_store, lookup[1], 0, 0x10204e3d]
        assert lookup[2] == u['ui_object'][1] == 0x10204e3d
        assert u['ui'][-2][:3] == ['event', 0x10204e3c, 0x0410003e]
        assert u['ui'][-1] == ['default', s.ui_guard, 0]


def check_graph(b, name, u, old):
    s, cold = SITES[b], name == 'cold'
    original = reference(old, name)
    assert u['match'] == fingerprint(comparable(original, cold))
    prior = _numbers(original)
    assert u['groups'] == [x+(-2 if cold else 4) for x in prior['selection']['events']]
    assert u['terminal'] == prior['terminal']
    assert u['crops'] == [[p['generation'], p['crop']] for p in prior['pictures']]
    packets = u['submissions']
    if cold:
        assert not u['avc_state'] and not u['posts'] and u['empty'] == [[0, 0], []]
        assert 'decode' not in u and 'end' not in u
        assert len(packets) == 6 and u['crops'][0][1][0] != u['crops'][1][1][0]
        for i, item in enumerate(packets):
            target = prior['submissions'][i]
            assert 'accepted' not in item and 'enqueue' not in item
            assert item['planes'] == prior['pictures'][i]['dst']
            assert item['bytes'] == u['crops'][i][1]
            assert {k: v for k, v in item.items() if k != 'planes'} == {k: target[k] for k in (
                'n', 'gate', 'frame', 'arg', 'skip', 'route', 'fields', 'cfg', 'other', 'card',
                'mode', 'submit', 'call', 'triple', 'notice', 'bytes')}
    else:
        assert packets == prior['submissions']
    guards, observed = [], []
    for item in packets:
        if 'submit' not in item:
            continue
        n = item['n']
        observed.append([n, item['card'], prior['pictures'][n-12]['dst'], item['bytes']])
        assert item['notice'][1:3] == [0x041b0080, frame_addresses(n)[0]]
        returned = 0 if cold else AVC_ACTIVE+12  # R0 at return, not a success code
        guards.extend([[n, s.active+2, AVC_ACTIVE, int(not cold)], [n, s.active+0x7e, returned],
                       [n, item['call']+4, returned]])
    assert u['guards'] == guards
    assert u['at_submit'] == observed
    if name in ('late', 'no_develop'):
        assert 'decode' not in u and 'end' not in u
        return
    for i, ref in enumerate(u['terminal']):
        addr = frame_addresses(i+12)[0]+12
        history = [r[3:] for r in u['owners'] if r[1] == addr]
        assert history[0][0] == 0 and history[-1] == [prior['refs'][i]['owner'], ref['owner']]
        assert all(left[1] == right[0] for left, right in zip(history, history[1:]))
        assert ref['owner'] and not ref['member'] and ref == prior['final'][i]
    if not cold:
        assert [r[-2:] for r in u['avc_state']] == [[1, 2], [2, 3]]
        decode = u['decode']
        assert decode['format'] == 'Annex B' and decode['matched'] == 6 and decode['unique'] == 1
        assert decode['planes'] == packets[0]['bytes']
        assert decode['frames'] == [dict(key_frame=int(i == 0), width=1920, height=1080,
                                        pict_type='P' if i else 'I') for i in range(6)]


def validate(record):
    r = _numbers(record)
    b = r['build']
    old = anchor(b)
    assert r['sha256'] == BUILDS[b][0] and r['load_base'] == BASE
    assert r['baseline'] == previous.TRACE.name and r['baseline_sha256'] == fingerprint(old)
    assert r['run'] == 'PASS' and r['upper_open'] == r['connected_mov'] == 'BLOCKED'
    assert r['last_use'] == 'OPEN' and r['tones'] == 'NOT RUN'
    runs = expand(r)
    for name, u in runs.items():
        check_settings(b, name, u)
        check_admission(b, name, u)
        check_owner(b, name, u)
        if name == 'cold' or name in WARM:
            check_graph(b, name, u, old)
    main, warm = runs['cold'], runs['stream']
    assert main['crops'] == warm['crops'] and main['owners'] == warm['owners']
    assert warm['decode'] == runs['cached']['decode'] != runs['first_b']['decode']
    assert runs['cached']['crops'][1] == warm['crops'][0] != warm['crops'][1]
    assert runs['late']['submissions'][0]['skip'] == 1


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
        raise SystemExit('changed upper evidence: inspect --trace before updating')
    if args.trace:
        print(json.dumps(result, indent=2))
    else:
        print(f'{args.build} PASS: readiness delivered, cold AVC bypass, paired lower OPEN and owner controls; '
              'BLOCKED: connected START/MOV; OPEN: last owner; tone comparison not run')


if __name__ == '__main__':
    main()
