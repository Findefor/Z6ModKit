"""Replay the card-detect boundary through a real upper refusal and cold capture."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from analyze_frame_producer import BASE, BUILDS, load_master
from avc_pixel_model import library
from avc_w8_media import BIND, CASES, CD, CFG, MediaLane, SITES, property_prefix
from avc_w8_prepared import _numbers
from check_avc_output import encode
from check_w8_raw import PreparedProbe, PreparedSession
import check_w8_upper as upper
from check_w8_upper import fingerprint, rows
from movie_iip_model import MODEL, PIN
import w8_ipcu_model as ipcu

TRACE = upper.TRACE.with_name('avc-w8-media-admission.json')


class Probe(PreparedProbe):
    producer_type = MediaLane


def run_guest(data, build, h264, peer, case):
    class Session(PreparedSession):
        probe_type = Probe

        def connect(self, *args):
            p = super().connect(*args)
            p.r.media_case = case
            return p

    return encode(upper.guest(data, build, h264, peer, 'cold', session_type=Session))


PREFIX = ('group0', 'defaults', 'next_only')
# These columns change as a consequence of running the additional tasks.
# All other upper state, including the complete owner history, must match.
DELTA = ('path', 'decisions', 'owner', 'pins', 'log', 'match', 'terminal')
COMMON = ('snapshot', 'guards', 'owners', 'empty', 'avc_state', 'posts', 'submissions', 'crops')


def snapshot(build):
    old = json.loads(upper.TRACE.read_text())[build]
    upper.validate(old)
    return old


def expected_capture(build, media):
    # Compare against the previous PRE-OPEN capture, not a MOV or a later
    # run. Predict the two relocations on a fresh copy; never edit a guest.
    old = upper.reference(upper.anchor(build), 'cold')
    expected = _numbers(upper.comparable(old, True))
    shift = sum((size+7) & ~7 for _, size in media['allocations'])
    for column in ('refs', 'terminal', 'final', 'pictures'):
        for item in expected[column]:
            if item.get('n', item.get('target')) >= 14:
                item['w8'] += shift
    for wait in expected['f12_timing']:
        wait['ticks'] += media['end']-media['begin']
    return encode(expected)


def compact(build, raw, original):
    observed = upper.comparable(raw, True)
    e = dict(raw['upper'])
    media = e.pop('media')
    expected = expected_capture(build, media)
    assert observed == expected, [k for k in observed if observed[k] != expected[k]]
    e.update(match=fingerprint(observed), groups=raw['selection']['events'], submissions=raw['submissions'],
             terminal=raw['terminal'], crops=[[x['generation'], x['crop']] for x in raw['pictures']],
             log=[x for x in raw['log'] if x[0] in ('higher', 'snapshot', 'start', 'emit', 'missing', 'open_result',
                                                   'self_post', 'higher_stop', 'node5.2', 'terminal')])
    assert e.keys() == original.keys()
    assert all(e[k] == v for k, v in original.items() if k not in DELTA)
    return dict(media=media, **{k: e[k] for k in DELTA})


def evidence(data, build, guests):
    old = snapshot(build)
    first = guests['no_endpoint']
    common = dict(first['upper'], submissions=first['submissions'],
                  crops=[[x['generation'], x['crop']] for x in first['pictures']])
    record = dict(build=build, sha256=sha256(data).hexdigest(), load_base=hex(BASE), pin=PIN,
                  run='PASS', upper_open='BLOCKED', connected_mov='BLOCKED', last_use='OPEN', tones='NOT RUN',
                  baseline=upper.TRACE.name, baseline_sha256=fingerprint(old),
                  prefix={name: encode(property_prefix(data, build, name)) for name in PREFIX},
                  capture={k: common[k] for k in COMMON},
                  cases={k: compact(build, guests[k], old['cold']) for k in CASES})
    validate(record)
    return record


def replay(data, build):
    with library(MODEL/'expeed6_h264.c') as h264, ipcu.library(MODEL/'expeed6_dsp.c') as peer:
        guests = {name: run_guest(data, build, h264, peer, name) for name in CASES}
    return evidence(data, build, guests)


def check_prefix(build, controls):
    assert set(controls) == set(PREFIX)
    root, pc, test, tab = {
        'C1.70': (0xc253d7f4, 0x1035d200, 0x1010261e, 0x1190b424),
        'C1.62': (0xc253ab4c, 0x1035c2a8, 0x101025ea, 0x118f2b00),
    }[build]
    assert controls['group0'] == dict(start=test, stop=0x2000f000, result=1, root=root, after=[0, 0],
                                      events=[['bank', test+16, tab, 0]])
    for name in ('defaults', 'next_only'):
        load = name == 'defaults'
        initial = 0xffffffff if load else 0
        events = [['write', pc, root, 4, initial], ['write', pc+8, root+16, 4, 0]] if load else []
        events.append(['next', 0x10200638, initial, 0])
        events.extend(['key', 0x1010077a, key+i] for key in (0x45d, 0xb1c) for i in range(6))
        assert controls[name] == dict(start=0x10200634 if load else 0x10200638, stop=0x1020063c,
                                      result=0, root=root, after=[initial, 0], events=events)


def check_media(build, case, e):
    m, s, bus = SITES[build], upper.SITES[build], e['bus']
    absent, failed = case == 'absent', case == 'no_endpoint'
    pending = case == 'reply_pending'
    held = pending or case == 'held'
    slot = 2 if absent else int(failed)
    assert e['queued'] == [s.probe, 0, 0, 0, 1]
    assert e['blocked'] == [2, 0, 2 if absent else 0, 0]
    assert e['before'] == ([0, 2] if pending else [2, 0])+[slot, 0, 0x10000]
    assert e['resume'] == [0x100000e, 0xf17ff7f1, 0x21]
    assert e['slots'] == ([] if held else [[m.receiver+(74 if absent else 112), s.slots, 1, 0, slot]])
    assert e['bind'] == [[m.ui, BIND, 4, 0, 0xc1818be0 if build == 'C1.70' else 0xc1818980]]
    assert e['allocations'] == [[0x31431ba0+16*i, 12] for i in range(3 if held else 4)]
    assert bus['first'] == ['r', s.status, CD+16, 4, 0 if absent else 0x400]
    counts = {'no_endpoint': (78, 804), 'reply_pending': (57, 783)}
    assert (bus['polls'], bus['count']) == counts.get(case, (1, 1))
    assert bus['cfg'] == [['r', m.config, CFG+off, 4, 0xffffffff]
                          for _ in range(4 if failed or pending else 0) for off in (0x3c, 4, 0x34)]
    assert len(bus['sha256']) == 64
    worker, driver = (0xc2a5fce0, 0xc1d53d60) if build == 'C1.70' else (0xc2a5d020, 0xc1d512e0)
    queue, cb = worker+0x224, s.probe-0x45
    assert e['tasks'] == [[worker, 0x1000037, m.pop-0x35, 1], [driver, 0x1000036, m.driver-0x4b, 31]]
    assert e['driver_control'] == [0xc181058c, 0x1000035, 0x1000004, 1]
    assert e['queue'] == queue and e['begin'] == 100
    wait = [0x1000035, 2, 1]
    turns = [[worker, 0x1000037, 1, [], wait, 100]]
    changes = []
    if failed or pending:
        changes.append([m.driver+0x4b0, driver+0x34, 4, 0, 2])
        sleeps = ([105, 5]+[1]*6+[100])*3 + [105, 5]+[1]*4+[100]
        turns.append([driver, 0x1000036, 2, sleeps, [0x1000036, 31, 33], 996])
    if failed:
        changes.append([m.driver+0x258, driver+0x34, 4, 2, 0])
        turns.append([worker, 0x1000037, 2, [10]*20, wait, 1216])
    assert e['reply_changes'] == changes
    assert e['turns'] == turns and e['end'] == turns[-1][-1]

    # Validate both the packet contents and their order. A slot-1 wait
    # after slot 0 returns is not a second completion for the first job.
    cmd = 0x043a0000
    first = [cmd+absent, cb, 0, int(not absent), int(not absent), 0]
    second = [cmd, cb, 1, 1, 1, 0]

    def notice(code):
        return [['post', m.send, cmd+code, 0], ['notify', m.receiver, cmd+code, 0]]

    events = notice(0x2d) + [['put', m.push, queue, first], ['put', m.push, queue, second],
                              ['take', m.pop, queue, first]]
    if not absent:
        events.append(['request', m.driver+0x23c, [2, 0, 0]])
    if failed or pending:
        bad = ['unaligned', m.config-24, 255]
        events += [bad, ['cap_read', m.detect-0xc0, 255, 6], ['cap_list', m.detect-0x5a6, 0xffffffff],
                   ['probe', m.detect-0x4b2, 0]]*3
        events += [bad, ['device', m.driver-0x152, 0xffffffff], ['failure', m.driver-0x68, 0xffffffff, 0],
                   ['reply_store', m.driver+0x4b0, driver+0x34, 2]]
    if failed:
        events += [['load', m.driver+0x27c, driver+0x34, 2], ['reply', m.driver+0x286, 2],
                   ['select', m.select, 2], ['present', m.select+20, 1],
                   ['entry', m.select+42, 0x1570d840, 4], ['kind', m.kind, 4],
                   ['reject', m.kind+80, cmd+0x89], ['attach', m.pop-0x112, cmd+0x89],
                   ['compare', m.pop-0x6c, cmd+0x89, cmd+0x80]]
    if not held:
        events += notice(0x23 if absent else 0x2e)
        events += [['callback', m.pop+0xe6, cmd+0x40+absent, cb, cmd+(0x80 if absent else 0x89), 0],
                   ['take', m.pop, queue, second], ['request', m.driver+0x23c, [2, 1, 0]]]
    if failed:
        events += [['query', m.query, cmd+0x80, cmd+0x80, 4], ['class', m.query+10, 4],
                   ['or2', m.bit2, 0], ['or2', m.bit2+4, 2]]*3
    assert e['events'] == events


def check_upper(build, case, u):
    m, s, q = u['media'], upper.SITES[build], upper.START[build]
    failed = case == 'no_endpoint'
    assert m['bind'][-1][-1] == u['ui_object'][0]
    expected = expected_capture(build, m)
    assert u['match'] == fingerprint(expected) and u['terminal'] == _numbers(expected['terminal'])
    assert u['snapshot'][1:] == [1, 0] and u['checkpoint'] == [0, 0]
    assert not u['posts'] and not u['avc_state'] and u['empty'] == [[0, 0], []]
    assert rows(u['path'], 'query') == [[s.query, 0, SITES[build].query-1]]*(3 if failed else 0)
    log, d = u['log'], u['decisions']
    higher = [0x20000, 0x10000] + ([] if case in ('held', 'reply_pending') else [0x90000]) + [0x10, 0x4000]
    assert [r[1] for r in rows(log, 'higher')] == higher
    assert not rows(log, 'missing') and rows(log, 'start')[0][0] == q.start
    assert [r[-1] for r in rows(log, 'self_post')] == [0x4000]
    assert len(rows(log, 'higher_stop')) == 1 and len(rows(log, 'node5.2')) == 6
    assert not any(row[1] == 0x04180001 for row in rows(log, 'emit'))
    result = 0x80000002 if failed else 0x80000001
    assert rows(log, 'open_result') == [[q.result, 0, result]]
    slot = m['before'][2]
    selected = 2 if failed else int(case == 'absent')
    record = rows(d, 'bits')[0][2]
    assert rows(d, 'condition') == [[s.check35, 0, 0]]*len(higher[:-1])
    assert rows(d, 'slot') == [[s.classify, state, 0, record+offset, kind if offset == 0x48 else 0]
                               for state, kind in [(0, 0)]+[(slot, selected)]*(len(higher)-2)
                               for offset in (0x48, 0x68)]
    assert rows(d, 'bits')[-2:] == [[s.bit1+off, flags, record, 0, selected, 0, 0]
                                    for off, flags in ((0x8c, result & 3), (0x90, result))]
    assert rows(log, 'snapshot') == [[q.compare, 1, 1]]*(len(higher)-1)
    upper.check_owner(build, 'cold', u)


def validate(record):
    build = record['build']
    old = snapshot(build)
    assert record['baseline'] == upper.TRACE.name and record['baseline_sha256'] == fingerprint(old)
    assert record['capture'] == {k: old['cold'][k] for k in COMMON}
    r = _numbers(record)
    assert r['sha256'] == BUILDS[build][0] and r['load_base'] == BASE and r['pin'] == PIN
    assert r['run'] == 'PASS' and r['upper_open'] == r['connected_mov'] == 'BLOCKED'
    assert r['last_use'] == 'OPEN' and r['tones'] == 'NOT RUN'
    check_prefix(build, r['prefix'])
    assert set(r['cases']) == set(CASES)
    active = r['cases']['no_endpoint']['media']
    delayed = r['cases']['reply_pending']['media']
    assert active['turns'][:2] == delayed['turns']
    assert active['bus']['cfg'] == delayed['bus']['cfg']
    assert active['events'][:len(delayed['events'])] == delayed['events']
    for name, changes in r['cases'].items():
        assert set(changes) == set(DELTA) | {'media'}
        check_media(build, name, changes['media'])
        assert [x for x in changes['path'] if x[0] != 'query'] == _numbers(old['cold']['path'])
        check_upper(build, name, dict(_numbers(old['cold']), **changes))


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
        raise SystemExit('changed card evidence: inspect --trace before updating')
    if args.trace:
        print(json.dumps(result, indent=2))
    else:
        print(f'{args.build} PASS: native slot 0 request, held driver, removal and endpoint failure; '
              'BLOCKED: upper OPEN and connected MOV; OPEN: key 4 update and last use')


if __name__ == '__main__':
    main()
