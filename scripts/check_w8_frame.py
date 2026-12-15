"""Replay the native recording fields and F12 through the AVC group gate."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory

from analyze_frame_producer import BASE, BUILDS, load_master
from analyze_frame_input import SOURCE
from avc_output_source import SITES as OUTPUT
from avc_pixel_model import library, MODEL_SHA256
from avc_pixel_planes import C_SIZE, Y_SIZE
from avc_producer_stream import frame_addresses
from avc_w8_frame import RecordingLane, SITES
from avc_w8_mipu import FILL, H, STRIDE
from avc_w8_prepared import _numbers
from check_avc_output import encode
from check_avc_pixels import execute
from check_w8_admission import Boundary
from check_w8_raw import PreparedProbe, PreparedSession
from movie_iip_model import CHROMA_PATCH, HASHES, LIVE_PATCH, MODEL, PHASE_PATCH, PIN, W8_PATCH
from movie_mode2_upper import SITES as UPPER
import w8_ipcu_model as ipcu

TRACE = Path(__file__).resolve().parents[1] / 'docs/experiments/avc-w8-frame30.json'


class Probe(PreparedProbe):
    producer_type = RecordingLane


class Session(PreparedSession):
    probe_type = Probe


def guest(data, build, h264, peer, name):
    def observe(planes, movie, requests, flow):
        r = planes.r
        r.bridge = flow
        r.peer_device = ipcu.Peer(peer)
        r.movie, r.requests, r.probe = movie, requests, planes

    with TemporaryDirectory() as folder:
        try:
            execute(data, build, h264, 'AB', Path(folder)/'probe.MOV', producer=Session(name),
                    event_capacity=55, mutex_capacity=32, capture_start=observe)
        except Boundary as end:
            return end.args[0]
    raise AssertionError('unexpected continuation into isolated movie fixture')


CASES = ('stream', 'hold_start', 'first_b', 'cached', 'late', 'no_develop', 'unbound')
FULL = ('stream', 'first_b', 'cached', 'unbound')


def replay(data, build):
    with library(MODEL/'expeed6_h264.c') as h264, ipcu.library(MODEL/'expeed6_dsp.c') as peer:
        runs = {name: encode(guest(data, build, h264, peer, name)) for name in CASES}
    return evidence(build, sha256(data).hexdigest(), runs)


def evidence(build, digest, runs):
    # The controls run from separate guests. Save only changed top-level
    # columns; a changed sequence replaces the entire sequence, never a prefix.
    main = runs['stream']
    controls = {}
    for name in CASES[1:]:
        assert main.keys() == runs[name].keys()
        controls[name] = {k: v for k, v in runs[name].items() if v != main[k]}
    record = encode(dict(
        build=build, sha256=digest, load_base=BASE, run='PASS', avc_submit='PASS',
        idr='PASS', writer_samples='PASS', movie_finalize='BLOCKED', last_use='OPEN',
        hypothesis=dict(session_gate='supported', acceptance_proves_freshness='refuted',
                        successful_recording='open'),
        model=dict(pin=PIN, patches={p.name: sha256(p.read_bytes()).hexdigest() for p in
                                     (PHASE_PATCH, CHROMA_PATCH, LIVE_PATCH, W8_PATCH)},
                   dsp=ipcu.DSP_SHA256, h264=MODEL_SHA256, iip=HASHES['expeed6_iip.c'],
                   iip_model=HASHES['iip_model.c']),
        bench=dict(prefix='avc-w8-lane3.json', mode=6, profile=4, lower='independent Full HD OPEN',
                   scheduler='selected tasks; modeled IRQ delivery, empty cyclic turns after F17',
                   raw='A, switch to B before LV1; test gain 1 to 0.5; cached holds gain 1',
                   controls='each control replaces whole stream columns with the same keys'),
        stream=main, controls=controls))
    validate(record)
    return record


def events(c, key):
    return [r[1:] for r in c['log'] if r[0] == key]


def check_fields(build, c, hold):
    s, u, factory = SITES[build], UPPER[build], SOURCE[build].factory
    assert c['dispatch_base'] == u.dispatch_state
    assert c['selection']['profile'] == 4 and c['selection']['inputs'] == [1, 0, 1, 0]
    assert events(c, 'caller') == [[s.caller, 0, 0]]
    assert events(c, 'request')[0][:3] == [s.api, s.caller+0x60, 0]
    assert events(c, 'phase') == [[s.phase, 0, k] for k in range(1, 3 if hold else 4)]
    assert events(c, 'capture')[0][:3] == [s.publisher, 0x041a0012, frame_addresses(1)[0]]
    writes = events(c, 'store')
    assert [r[3] for r in writes if r[1] == 0x120][:2] == [0, 1]
    enabled = [r for r in writes if r[1] == 0x114]
    assert enabled == ([] if hold else [[s.phase+0x5a, 0x114, 4, 1]])
    if hold:
        assert not events(c, 'higher') and not events(c, 'selector')
    else:
        assert events(c, 'open_result')[0][1:] == [0, 0x80000000]
        assert events(c, 'snapshot')[0][1:] == [0, 0]
        assert events(c, 'emit')[0] == [u.emit, 0x04180000, 0]
        assert events(c, 'higher')[:2] == [[u.handler, 16], [u.handler, 0x4000]]
        assert events(c, 'selector') == [[s.selector, 1]]
        assert [r[3] for r in writes if r[1] == 0x120] == [0, 1, 3, 0]
        assert events(c, 'outer_stop')[0][1:] == [2, [2], 0]
    counter, stores, updates = 0, [], []
    clear = 0x1035d2f0 if build == 'C1.70' else 0x1035c398
    assert len(c['fields']) == len(c['cadence']) == 19
    for n, row in enumerate(c['fields'], 1):
        f = frame_addresses(n)[0]
        mark = int((n-1) % 4 == 0)
        assert c['cadence'][n-1] == [factory+0x16c, f, n-1, 4, 0, factory+0x170, mark]
        phase = 1 if n < 3 else 2 if hold else 3
        armed = int(phase == 3)
        flag = int(armed and (counter != 0 or mark))
        assert row == [n, f, factory+0x222, phase, 0, armed, counter, mark, flag, counter+flag]
        counter += flag
        offset = 0x1c if flag else 0x24 if armed else 0x28
        stores.extend([[clear, f+off, 4, 0] for off in (0x30, 0x34)])
        stores.extend([[s.writer+offset, f+0x30, 4, flag], [s.writer+0x2e, f+0x34, 4, counter]])
        if flag or not armed:
            updates.append([s.writer+(0x20 if flag else 0x2a), 0x124, 4, counter])
    assert c['stores'] == stores and c['increments'] == updates
    assert [x[1:] for x in c['field_access'] if x[2] == 'W'] == [
        [pc, 'W', addr, width, value] for pc, addr, width, value in stores[44:48]]


def check_path(c, case, a, b):
    refs, live, packets = c['refs'], c['pictures'], c['submissions']
    full, late = case in FULL, case == 'late'
    total = 6 if full else 2 if late else 1
    assert len(live) == (7 if full else 2)
    assert len(refs) == len(c['final']) == 8
    assert len(c['packets']) == len(packets) == len(c['terminal']) == total
    src = c['exposure']
    if case == 'no_develop':
        assert not src['events']
    else:
        assert [e['io']['stage'] for e in src['events']] == ['job', 'first']
        assert src['events'][0]['io']['reads'] == 2260 and src['events'][1]['io']['writes'] == 3390
    poison = [sha256(FILL*n).hexdigest() for n in (Y_SIZE, C_SIZE)]
    for i, row in enumerate(live):
        ref = refs[i]
        assert row['index'] == i and row['target'] == ref['n'] == i+12
        assert row['previous_row'] == (None if i < 2 else i-2)
        assert row['w8'] == ref['w8'] and row['slot'] == ref['card_a8']
        # The bus also includes companion-size scaler reads. W3 always
        # transfers its full 1620 rows; other destinations can hit cache.
        activity = (row['reads'], row['writes'])
        assert activity in ((6630, 5280), (4935, 4260), (1620, 1620))
        assert row['first_read'][1:] == [c['bank'][i][8], 1920 if activity[0] == 1620 else 2012]
        assert row['src'] == src['pairs'][i % 4] and row['src'][0] == c['bank'][i][8]
        assert row['first'][1:] == [c['bank'][i][3], 1920]
        assert row['dst'][0] == c['bank'][i][3] and row['last'][1:] == [row['dst'][1]+539*1920, 1920]
        height, width = (H, 2012) if activity[0] == 6630 else (1080, 1920)
        assert row['last_read'][1:] == [row['src'][1]+(height//2-1)*STRIDE, width]
        wants_b = case == 'first_b' or (i > 0 and case not in ('late', 'hold_start'))
        assert row['expected'] == ('B' if wants_b else 'A')
        gen = 0 if case == 'no_develop' else 2 if wants_b and case != 'cached' else 1
        assert row['generation'] == gen and row['crop'] == [poison, a, b][gen]
        assert row['matches_scene'] == (row['crop'] == (b if wants_b else a))
    for i, q in enumerate(packets):
        f, _, arg = frame_addresses(i+12)
        ref, after, row = refs[i], c['terminal'][i], live[i]
        assert [q['frame'], q['arg']] == [f, arg] and q['n'] == i+12
        assert c['packets'][i]['frame'] == f and c['packets'][i]['raw'] == ref['raw68']
        assert src['raw'][i % 4][0] == ref['raw68']
        assert ref['owner'] == (7 if i == 5 else 3)
        assert after == c['final'][i] and after['owner'] == ref['owner']-2 and not after['member']
        if late and not i:
            assert q['gate'] is None and q['skip'] == after['skip'] == 1
            assert not any(after[k] for k in ('card_a8', 'w8', 'ac')) and 'accepted' not in q
            continue
        assert [after[k] for k in ('card_a8', 'w8', 'ac')] == [ref[k] for k in ('card_a8', 'w8', 'ac')]
        assert q['fields'] == c['fields'][i+11][-2:] and q['card'] == ref['card_a8']
        assert [q[k] for k in ('skip', 'route', 'cfg', 'other', 'mode')] == [0, 0, 0, 0, 6]
        if case == 'hold_start':
            assert q['fields'] == [0, 0] and 'submit' not in q and 'accepted' not in q
            continue
        assert q['fields'] == [1, 8+i] and q['call'] == q['gate']+0x52
        assert q['triple'] == [row['slot']+0x18, 1, 0] and q['accepted'] == 1 and q['lane'] == 0
        assert q['notice'][:3] == [q['gate']+0x62, 0x041b0080, f]
        assert q['row'] == i and q['bytes'] == row['crop']
        assert q['current_w8'] == (live[1]['crop'] if full else row['crop'])
        assert q['append'][2:] == row['dst'] and q['append'][0] == (28+i if late else 29+i) % 30
        assert bytes.fromhex(q['packet']) == struct.pack('<8H4I', 2, 1920, 1920, 1920, 1088, 1920,
                                                        1080, 0, 0, *row['dst'], 0)
    if not late:
        assert c['field_access'][-1] == ['node5.2', packets[0]['gate']+16, 'R',
                                        packets[0]['frame']+0x30, 4, int(case != 'hold_start')]
    if full:
        assert refs[0]['ac'] == refs[4]['ac'] and refs[0]['raw68'] == refs[4]['raw68']
        assert refs[0]['w8'] != refs[4]['w8'] and live[0]['src'] == live[4]['src']
        assert len({tuple(p['dst']) for p in live}) == 7
        assert [r for q in packets for r in q['take']] == [
            [q['append'][0], i+1, q['append'][1]] for i, q in enumerate(packets)]
        assert packets[5]['indexed'] == [[k+j, addr] for k, p in zip((0, 4, 8, 32, 36, 40), live)
                                         for j, addr in enumerate(p['dst'])]
        assert [r[0] for r in events(c, 'mipu_irq')] == list(range(13, 18))
        assert all(r[2] == 0x1000 and [0x1000001, 0x400000] in r[4] for r in events(c, 'mipu_irq'))
    else:
        assert c['codec'] is None


def check_codec(build, c, bound):
    out, s, codec = OUTPUT[build], SITES[build], c['codec']
    units, end = codec['results'], codec['end']
    assert len(units) == 6 and codec['callback_pc'] == out.callback and codec['release_pc'] == out.release
    first = units[0]['result']
    assert [r[0] for r in first['nals']] == [9, 7, 8, 5]
    assert first['decoded'] == c['submissions'][0]['bytes']
    assert [(d['address'], d['size'], d['sha256']) for d in first['dma'] if d['direction'] == 'read'] == [
        (address, n, digest) for address, n, digest in zip(c['pictures'][0]['dst'], (Y_SIZE, C_SIZE),
                                                         first['decoded'])]
    assert first['dma'][2]['sha256'] == first['sha256'] and first['dma'][2]['size'] == first['size']
    ptr = codec['setup']['bank']
    spans = []
    for i, unit in enumerate(units):
        r = unit['result']
        assert r['nals'][0][2] == ptr and unit['irq'] == r['status']
        assert unit['callback']['source'] == unit['released'] and unit['stage'][2] == 0xc4
        assert unit['cursors'] == [i+1, i+1]
        assert unit['compare'] == [out.stage_copy+0x16, i+1, 60, out.stage_copy+0x56]
        if i:
            assert r['reads'] == [] and [v[0] for v in r['nals']] == [9, 1]
            assert r['generation'] is None and r['poc'] == 2*i
        spans.append([ptr, r['size'], 0, 0])
        ptr += r['size']
    assert units[-1]['yc'] == [[0, 0], []]
    assert end['empty_turns'] == 189 and end['pulses'] == [0x80, 0x8080]
    assert end['notices'] == [0x420c0003, 0x420c0001]
    formatter, = codec['format']
    assert formatter[0] == out.format_group and formatter[2] == 6

    def rows(name):
        return [r for r in codec['transfer'] if r['event'] == name]

    notice = rows('notice')[0]
    assert notice['code'] == 0x420c0003 and notice['status'] == 1 and notice['spans'] == spans
    assert notice['charge'] == sum(r[1] for r in spans)+0x114
    for name in ('output enqueue', 'writer return', 'writer enqueue', 'writer pop', 'output pop'):
        assert [r['result'] for r in rows(name)] == [1]
    request, = rows('sample request')
    assert request['handle'] == 1 and request['count'] == 6
    assert request['records'] == [r['record'] for r in rows('container sample')]
    assert [r['result'] for r in rows('sample result')] == [0]*6
    assert rows('FS callback')[0]['fields'] == [1, 0, 0, 0, 6]
    assert rows('credit store')[0]['remaining'] == codec['staged'] == 0
    assert codec['writer'] == [[0, 0, 0], []] and codec['output'] == [[0, 0], []]
    k = end['continuation']
    assert k['posts'] == [2] and k['ack']['bits'] == 2 and k['stage'] == [3, 0]
    assert events(c, 'emit')[-1][1:] == [0x04180101, 3]
    ptr = s.owner_event | 1 if bound else 0
    route = k['route']
    assert route[0][1:4] == [s.relay, 0x04180101, 3] and route[0][-1] == ptr
    assert route[1:3] == [['branch', s.relay+off, 0x15, ptr, 3]
                          for off in (0xaf4, 0x912 if bound else 0x9e0)]
    assert route[3][1] == s.relay+0x186
    assert k['depth'] == 20
    assert (len(k['backlog']), len(set(k['configs']))) == ((0, 0) if bound else (20, 17))
    assert k['other_owner'][:3] == [s.owner_load, 0xc1811a80, 0]
    earlier = 0x103e9deb if build == 'C1.70' else 0x103eb521
    post = UPPER[build].owner_constructor+0x44
    owner = k['owner']
    assert owner[int(bound)] == ['post', post, earlier, 8, 0, s.phase+0x7e]
    at_ack, pending, dispatch, remaining = owner[-4:]
    tail = [[s.owner_done | 1, 3]] if bound else []
    assert at_ack == ['at_ack', [[earlier, 0]]+tail] and pending == ['pending', at_ack[1]]
    assert dispatch[1] == UPPER[build].owner_handler+0x42 and dispatch[-1] == earlier
    assert remaining == ['remaining', tail]
    if bound:
        assert owner[0] == ['bind', s.bind_store, s.bind_owner+2, c['dispatch_base']+0x48, ptr]
        assert owner[2] == ['recipient', s.owner_event, 0x04160015, 3, s.relay+0x912]
        assert owner[3][-1] == [[earlier, 0]] and owner[5][-1] == pending[1]
        assert owner[4] == ['post', post, s.owner_done | 1, 1, 3, s.owner_post+4]
    else:
        assert len(owner) == 5
    assert codec['file_size'] == 0 and [r['event'] for r in k['io']] == ['open']


def validate(record):
    r = _numbers(record)
    build, main = r['build'], r['stream']
    old = _numbers(json.loads(TRACE.with_name(r['bench']['prefix']).read_text())[build])
    assert r['sha256'] == BUILDS[build][0] == old['sha256'] and r['load_base'] == BASE
    assert r['model'] == dict(old['model'], h264=MODEL_SHA256)
    assert r['run'] == r['avc_submit'] == r['idr'] == r['writer_samples'] == 'PASS'
    assert r['movie_finalize'] == 'BLOCKED' and r['last_use'] == 'OPEN'
    assert set(r['controls']) == set(CASES[1:])
    runs = {'stream': main, **{key: dict(main, **override) for key, override in r['controls'].items()}}
    a, b = [v['crop'] for v in main['pictures'][:2]]
    assert a[0] != b[0] and a == old['live'][0]['crop']
    for name, c in runs.items():
        check_fields(build, c, name == 'hold_start')
        check_path(c, name, a, b)
        if name in FULL:
            check_codec(build, c, name != 'unbound')
    assert set(r['controls']['unbound']) == {'codec'}
    assert runs['unbound']['codec']['transfer'] == main['codec']['transfer']
    assert main['exposure']['scene'] == old['producer']['scene']
    change, early, stale = (events(runs[k], 'sensor')[0] for k in ('stream', 'first_b', 'cached'))
    assert change[1] == early[1] == stale[1] != main['exposure']['scene']
    for x, row in ((change, 1), (early, 0)):
        assert x[0] == row and x[2] == 0.5 and x[5] == 2
        assert (x[6]['reads'], x[6]['writes']) == (1130, 3394)
    assert stale[0] == 1 and stale[2:6] == [1, 0x1000, 0x1000, 1]
    assert stale[6]['reads'] == stale[6]['writes'] == 0
    idr, changed, cache = (runs[k]['codec']['results'][0]['result'] for k in ('stream', 'first_b', 'cached'))
    assert idr['sha256'] == cache['sha256'] != changed['sha256']
    assert idr['decoded'] == a and changed['decoded'] == b
    late = runs['late']
    assert late['image_irqs'][2][0] == 'after_terminal'
    assert late['f12_timing'][-1]['step'] == 'expired'
    assert events(late, 'lane3')[0][2:] == [False, 0x63800000, 2]
    assert events(main, 'lane3')[0][2:] == [True, 0x63800000, 3]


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
        raise SystemExit('changed frame evidence: inspect --trace before updating')
    if args.trace:
        print(json.dumps(result, indent=2))
    else:
        print(f'{args.build} PASS: native (1,8), F12 IDR byte match, 5 skips, 6 container calls; '
              'stale and unwritten inputs accepted; BLOCKED: MOV finalization; OPEN: last use')


if __name__ == '__main__':
    main()
