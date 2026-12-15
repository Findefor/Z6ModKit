"""Replay a real capture source and follow F1 through RAW admission, without a movie splice."""

import argparse
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from analyze_frame_producer import BASE, BUILDS, load_master
from avc_pixel_model import MODEL_SHA256, library
from avc_w8_holder import holder
from avc_w8_prepared import Prepared, validate_companion
from avc_w8_raw import Capture
from check_avc_output import encode
from check_avc_pixels import execute
from check_w8_admission import Boundary, Probe, Session
from movie_iip_model import MODEL, PIN, PHASE_PATCH, CHROMA_PATCH, LIVE_PATCH, W8_PATCH

TRACE = Path(__file__).resolve().parents[1] / 'docs/experiments/avc-w8-raw.json'
COMPANION = TRACE.with_name('avc-w8-companion.json')


class RawProbe(Probe):
    producer_type = Capture


class RawSession(Session):
    probe_type = RawProbe

    def connect(self, service, model, build, variant):
        p = self.probe_type(service, model, build, variant, 'column0')
        p.r.clock = service.alarm
        p.variant = self.scenario
        return p


def run_case(data, build, case, lib, folder, *, session=RawSession, events=52):
    try:
        execute(data, build, lib, 'AB', folder/(case+'.MOV'), producer=session(case),
                event_capacity=events, mutex_capacity=32)
    except Boundary as end:
        return end.args[0]
    raise AssertionError('unexpected movie completion')


def evidence(runs):
    """Factor only identical, independently executed prefixes."""
    main = runs['7']
    controls = {}
    for key in ('empty', 'off', 'detour', '3', '4', '6'):
        row = runs[key]
        n = len(row['issues'])
        assert row['issues'] == main['issues'][:n]
        assert row['gate'] == main['gate'][:n] and row['stores'][:n] == main['stores'][:n]
        assert not row['extra'] and not row['end']['model_io']
        if key == '3':
            # Verify every iteration before folding identical polls. No F4.
            assert row['command'] == main['command'] and row['source'] == main['source']
            lane, events = row['lane'], row['events']
            assert dict(lane, polls=main['lane']['polls']) == main['lane']
            polls = lane['polls']
            cursor = next(i for i, e in enumerate(events) if e[0] == 'compare')
            pair = events[cursor:cursor+2]
            assert events[:cursor+2] == main['events'][:cursor+2]
            assert len(polls) == 1000 and events[cursor:cursor+2000] == pair*1000
            assert polls[0] == main['lane']['polls'][0]
            start, deadline = polls[0]['clock']
            step = deadline-start
            for i, poll in enumerate(polls):
                assert poll == dict(polls[0], clock=(start+i*step, deadline+i*step),
                                    resumed=None if i == 999 else 3)
            controls[key] = dict(through=n, shared_events=cursor, repeated=pair, iterations=len(polls),
                                 first=polls[0], last=polls[-1], events=events[cursor+2000:],
                                 controller=row['controller'], end=row['end'])
        elif key in ('4', '6'):
            assert all(row[field] == main[field] for field in ('command', 'source', 'lane'))
            cursor = next(i for i, event in enumerate(row['events']) if event[0] == 'controller')
            assert row['events'][:cursor] == main['events'][:cursor]
            controls[key] = dict(through=n, shared_events=cursor, events=row['events'][cursor:],
                                 controller=row['controller'], end=row['end'])
        else:
            controls[key] = row
    return dict(main=main, controls=controls)


def validate(case):
    """Same invariants on private replay and the encoded public record."""
    r, controls = case['main'], case['controls']
    setup, source, lane, ctrl = (r[key] for key in ('setup', 'source', 'lane', 'controller'))
    frame, graph, arg = setup['identity']
    off, other = controls['off'], controls['detour']['source']
    assert [r['command']['request'][-1], off['command']['request'][-1]] == [1, 0]
    for key in ('held', 'before', 'paused', 'awake', 'selected', 'threshold', 'timing', 'cfg2794'):
        assert source[key] == off['source'][key]
    assert source['before']['lists'][1] == source['paused']['lists'][2] == [frame]
    assert [x['state'] for x in source['held']] == [2, 2]
    assert [x['state'] for x in source['awake']] == [1, 1]
    assert source['posts'] == [[h, m] for h, m in zip(source['groups'], [2, 2, 1, 1, 2])]
    assert off['source']['posts'] == source['posts'][:3]
    assert source['pending']['lists'][3] == [frame] and source['pending']['events'] == [0, 1, 0]
    assert source['pending']['slot'] == frame and source['pending']['uses'] == 0x60000
    assert off['source']['pending']['slot'] == 0 and off['source']['skip'] == 1
    assert source['inside']['events'] == [0, 0, 0]
    assert source['after_blx'] == dict(source['inside'], events=[0, 0, 2])
    assert source['inside']['records'] == [0, 0] and source['done']['records'] == [1, 1]
    assert source['done']['slot'] == source['skip'] == 0
    assert [other['state'], other['next_state']] == [3, 4]
    assert other['other'] != frame and other['raw'] == setup['raw']
    assert other['replaced'] == [other['new_descriptor']] and other['first'] not in other['replaced']
    assert other['snapshot']['lists'][2] == [frame] and not other['snapshot']['work']

    def values(run, name):
        return [event[2] for event in run['events'] if event[0] == name]

    empty = controls['empty']
    assert empty['command'] == r['command']
    assert empty['source']['held'] == empty['source']['awake'] == source['held']
    assert empty['source']['after']['events'] == [1, 0, 0]
    assert empty['source']['after']['lists'] == [[frame], [], [], []]
    assert values(empty, 'dispatch') == [0x041a0001]
    notices = values(r, 'dispatch')
    assert notices.index(0x041a0009) < notices.index(0x041a0001) < notices.index(0x041a0006)
    assert values(r, 'capture')[:2] == [0x04200001, 0x041a000a]
    assert [e[0] for e in r['events'] if e[0] in ('capture', 'member', 'send6')] == [
        'capture', 'capture', 'member', 'send6']
    member, = [e for e in r['events'] if e[0] == 'member']
    assert member[2] and member[3] == frame and values(r, 'send6') == [0x041a0006]
    assert values(off, 'capture') == [0x04200001] and not values(off, 'member')
    assert values(r, 'compare') == [3, 3, 4] and values(r, 'poll') == [0, 0]
    assert [poll['resumed'] for poll in lane['polls']] == [3, 4]
    assert lane['notify'][1:3] == [0x041b0080, arg] and ctrl['argument'] == arg
    assert [row['owner1'] for row in r['issues']] == [7]*3 + [3]*4
    desc = [row['descriptor'] for row in r['issues']]
    assert len(set(desc)) == 4 and len(set(row['base'] for row in r['issues'])) == 4
    assert desc[4:] == desc[:3]
    assert len(r['gate']) == len(r['stores']) == len(desc) == 7
    for i, (row, gate, store) in enumerate(zip(r['issues'], r['gate'], r['stores'])):
        f, _, a = row['identity']
        assert gate[1:] == [a, f, 1] and store[1:] == [f, desc[i]]
        assert row['raw'] == row['refs70'] == desc[:i+1]
        assert row['rotation'] == (desc[:4]*2)[i % 4+1:i % 4+5]
        for field in ('record', 'base', 'descriptor', 'index', 'length'):
            assert row[field] == r['issues'][i % 4][field]
    retry = controls['3']
    assert retry['iterations'] == 1000 and retry['end']['owner'] == 7
    assert [e[2] for e in retry['repeated']] == [3, 0]
    assert retry['first'] == lane['polls'][0] and retry['last']['resumed'] is None
    assert retry['last']['clock'] == [2098, 2100]
    assert retry['events'][0][0] == 'send80' and retry['events'][0][1:] == lane['notify'][:3]
    for n in (3, 4, 6):
        short = controls[str(n)]
        assert values(short, 'look') == desc[:n][::-1]
        assert short['controller']['shift'] == '0xffffffff'
        assert short['controller']['remaining'] == desc[:n]
        assert short['controller']['state']['state'] == 2 and 'aux' not in short['controller']
    assert values(controls['6'], 'scan') == [desc[1], desc[0], 0]
    assert values(r, 'look') == desc[::-1] and values(r, 'target') == desc[3:][::-1]
    assert ctrl['shift'] == 3 and ctrl['remaining'] == ctrl['mirror'] == desc[3:]
    delivery, builder = ctrl['aux'], ctrl['builder']
    assert ctrl['mail'][1:3] == [delivery['queue'], delivery['header'][0]] and ctrl['mail'][-1] == 0
    assert delivery['held']['state'] == 2 and delivery['resumed']['state'] == 1
    assert delivery['lane']['state'] == ctrl['lane_after']['state'] == 2
    assert values(r, 'callback') == ['0x42193081']
    assert builder['guard']['raw'] == desc[3:] and builder['refs70'] == desc
    assert len(builder['guard']['available']) == 4 and not builder['guard']['pending']
    assert builder['result'] == builder['raw0'] == 0
    assert builder['copy'][1:] == [36, 20]
    end = r['end']
    assert len(r['issues']) == 7 and values(r, 'threshold') == [0]*6 and ctrl['threshold'] == 12
    assert graph in end['active'] and (end['owner'], end['member'], end['uses']) == (3, 4, 0x40080)
    assert len(end['pool'][0]) == 2 and end['pool'][1:] == [[], []]
    assert end['iip_writes'] == 84 and not builder['list_ac']
    assert not (end['model_io'] or any(end['fields']) or r['extra'] or end['work'] or end['participants'])


def replay(data, build):
    display = holder(data, build)
    with TemporaryDirectory() as folder, library(MODEL/'expeed6_h264.c') as lib:
        runs = {case: run_case(data, build, case, lib, Path(folder))
                for case in ('empty', 'off', 'detour', '3', '4', '6', '7')}
    patches = {x.name: sha256(x.read_bytes()).hexdigest()
               for x in (PHASE_PATCH, CHROMA_PATCH, LIVE_PATCH, W8_PATCH)}
    record = dict(build=build, sha256=sha256(data).hexdigest(), load_base=BASE,
                  run='PASS', productive_graph='BLOCKED', second_clip='BLOCKED', bit10='OPEN',
                  hypothesis=dict(factory_refills='supported', supplier_required='refuted',
                                  retry_fallthrough='supported',
                                  four_sufficient='refuted', supplier_origin='open'),
                  first_gap='arg+74 bypasses companion allocation: pending +90 empty, builder returns 0',
                  boundary='before metadata copy from request[+8]+0x24; no pixel transfer or submit',
                  model=dict(pin=PIN, h264=MODEL_SHA256, patches=patches),
                  bench=dict(profile=2, mode=6, event_capacity=52, mutex_capacity=32,
                             mailboxes=11, image_generation=None, provider='factory(CFG,0) per turn',
                             source='one capture tick; zero backing, command prefix, scheduled receivers',
                             holder='separate display guest, supplied surfaces, locks and device omitted'),
                  display=display, **evidence(runs))
    result = json.loads(json.dumps(encode(record)))
    validate(result)
    return result


class PreparedProbe(RawProbe):
    producer_type = Prepared


class PreparedSession(RawSession):
    probe_type = PreparedProbe


def replay_companion(data, build):
    with TemporaryDirectory() as folder, library(MODEL/'expeed6_h264.c') as lib:
        runs = {case: run_case(data, build, case, lib, Path(folder), session=PreparedSession, events=55)
                for case in ('normal', 'delay', 'omit', 'profile2', 'early', 'defer')}
    # One uninterrupted schedule and a fresh guest stopped before publication.
    # Fold only *after* comparing the entire resumed path, not just queue depth.
    delayed = runs.pop('delay')
    isolated = delayed.pop('diagnostic')
    hold = delayed['hold']
    assert dict(delayed, hold=None) == runs['normal']
    issued = runs['defer'].pop('issued')
    assert issued[:-1] == runs['normal']['assignments'][:5]
    runs['defer']['f13'] = issued[-1]
    patches = {x.name: sha256(x.read_bytes()).hexdigest()
               for x in (PHASE_PATCH, CHROMA_PATCH, LIVE_PATCH, W8_PATCH)}
    record = dict(build=build, sha256=sha256(data).hexdigest(), load_base=BASE,
                  run='PASS', assignment='PASS', image_completion='BLOCKED',
                  avc_submit='BLOCKED', second_clip='BLOCKED', bit10='OPEN',
                  model=dict(pin=PIN, h264=MODEL_SHA256, patches=patches),
                  bench=dict(mode=6, event_capacity=55, mutex_capacity=32, mailboxes=13,
                             generation=None, device_response=None, pixels=None),
                  delay=hold, isolated=isolated, **runs)
    result = json.loads(json.dumps(encode(record)))
    validate_companion(result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=BUILDS)
    parser.add_argument('master', type=Path)
    parser.add_argument('--companion', action='store_true',
                        help='continue through the four-row companion publication and profile selection')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check-trace', action='store_true')
    mode.add_argument('--trace', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with assertions enabled')
    run, trace = (replay_companion, COMPANION) if args.companion else (replay, TRACE)
    result = run(load_master(args.master, args.build), args.build)
    if args.check_trace and result != json.loads(trace.read_text())[args.build]:
        raise SystemExit('changed RAW evidence: inspect --trace before updating')
    if args.trace:
        print(json.dumps(result, indent=2))
    elif args.companion:
        print(f'{args.build} PASS: +90 3->4, F12-F18 assigned; '
              'BLOCKED: F12 lane 1 waiting after 24061108, no AVC submit')
    else:
        print(f'{args.build} PASS: F1 wakes without supplier; RAW 3/3/4 or 1000 retries at 3; '
              'shift at 3/4/6/7 = -1/-1/-1/3; '
              'BLOCKED: companion list empty, no W8 or AVC submit')


if __name__ == '__main__':
    main()
