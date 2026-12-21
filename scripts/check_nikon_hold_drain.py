"""Audit the native early-hold trajectory without borrowing witnesses from another boot."""

import argparse
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re
from unittest.mock import patch

import check_nikon_cold as cold
from check_nikon_rec import classification
import check_nikon_lane as lane
from check_nikon_lane_delay import CALLBACK, completion, continued_call, one, subcalls
from check_nikon_w8_transition import STOP, correlate_stops
from run_nikon_hold_drain import BINARY, CTA_BINARIES, END, GATES_BINARY, KEYS, RATE
from run_nikon_lane_delay import checksum
from run_w8_full_movie import MASTERS, PC, PIN
from w8_recorded_mov import inspect_structure


def json_file(path):
    return json.loads(path.read_text())


def json_lines(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def sink_payload(vic):
    """Keep #54's base and CTA layout. Only the VIC and checksum may change."""
    cold.require(vic in CTA_BINARIES, 'unexpected sink control')
    payload = bytearray(cold.edid(True))
    cold.require(payload[132:134] == bytes((0x41, 34)), 'different sink template')
    payload[133] = vic
    payload[-1] = -sum(payload[128:-1]) % 256
    return bytes(payload)


def rec_key_ns(keys):
    match = re.fullmatch(r'v@20,r@(\d+(?:\.\d{1,3})?),r@38', keys)
    cold.require(match, 'not a supported held REC schedule')
    return int(Decimal(match[1]) * 10**9), 38 * 10**9


def read_capture(directory, master, *, expected_keys=KEYS, expected_hpd=None,
                 observer_elf=None, verify_recording_live=True):
    root, log = directory / 'replay', directory.with_suffix('.log')
    folder = root / 'record'
    config, manifest, run = (json_file(path) for path in
                             (root / 'fixture.json', root / 'hold-drain-inputs.json', folder / 'run.json'))
    build = config['build']
    binaries = (observer_elf,) if observer_elf else (BINARY, GATES_BINARY, *CTA_BINARIES.values())
    cold.require(config['binary'] == manifest['binary'] in binaries
                 and config['pin'] == run['pin'] == manifest['pin'] == PIN
                 and config['master'] == run['master'] == manifest['master'] == MASTERS[build] == checksum(master)
                 and config['build'] == run['build'] == manifest['build'],
                 'wrong build, master or board pin')
    cold.require(config['quit_resets'] in ([], ['record']), 'unexpected host quit ledger')
    cold.require(config['observer'] == 'state' and config['arm'] == 'late'
                 and config['case'] == run['case'] == 'record' and config['settings'] == manifest['settings']
                 and config['lane'] == build.removeprefix('C').replace('.', '')
                 and run['keys'] == manifest['keys'] == expected_keys and manifest['end_at'] == END,
                 'wrong observers, settings or input schedule')
    expected_inputs = {'flash.img', 'card.img', '../scene.bin', '../defaults/factory.bin',
                       *(f'exmcu/{name}.bin' for name in ('0101', '0106', '0202', '0205', '0207', '0208'))}
    initial = manifest['files']
    cold.require(initial.keys() == expected_inputs
                 and all(re.fullmatch(r'[0-9a-f]{64}', value) for value in initial.values()),
                 'wrong input fingerprint coverage')
    for file in sorted(expected_inputs - {'flash.img', 'card.img'}):
        cold.require(checksum(folder / file) == initial[file], f'changed immutable input: {file}')
    with (folder / 'flash.img').open('rb') as flash:
        flash.seek(0x20000)
        cold.require(flash.read(master.stat().st_size) == master.read_bytes(), 'wrong embedded master')

    events = json_lines(folder / 'events.jsonl')
    cold.require(run['events'] == events and not any(row[0] == 'probe_error' for row in events),
                 'wrong guest event ledger')
    movies = sorted(folder.glob('*.MOV'))
    cold.require(run['files'] == [[file.name, file.stat().st_size] for file in movies], 'wrong MOV list')
    outputs = [root / 'fixture.json', *(p for p in folder.iterdir() if p.suffix in ('.MOV', '.json', '.jsonl'))]
    cold.require(json_file(root / 'hold-drain-outputs.json') ==
                 {str(file.relative_to(root)): checksum(file) for file in outputs}, 'changed capture outputs')

    lines = log.read_text().splitlines()
    markers = [line for line in lines if line.startswith('Case: ')]
    cold.require(markers == [f'Case: {build} defaults', f'Case: {build} record']
                 and lines.count('  VTIME-END') == 1 and lines.count(f'  VTIME-AT {END}') == 1
                 and not any('VTIME-ERROR' in line for line in lines)
                 and [json.loads(line) for line in lines if line.startswith('{"arm"')] == [config],
                 'mixed or incomplete guest')
    lines = lines[lines.index(markers[1])+1:]
    edge = manifest['hpd_ms']
    cold.require((edge == expected_hpd if expected_hpd is not None else 21980 <= edge <= 22020)
                 and [l for l in lines if l.startswith('LAB-HPD ')] ==
                 [f'LAB-HPD 1 {edge}'], 'unexpected model HPD input')
    keys = [line for line in lines if line.startswith('expeed6.keys: movie-record ')]
    key_clocks = rec_key_ns(expected_keys)
    cold.require(keys == [f'expeed6.keys: movie-record {state} at {Decimal(t+delay)/10**9:.3f} s'
                          for t in key_clocks for state, delay in (('down', 0), ('up', 100_000_000))],
                 'unmatched delivered REC key')
    ddc = json_lines(folder / 'ddc.jsonl')
    saved = dict(manifest['settings'])
    if config['binary'] in CTA_BINARIES.values():
        cold.require((build, saved[0xc02], saved[0x126d], edge) == ('C1.70', 5, 0, 22000),
                     'not the 25p sink control')
        vic, = [v for v, binary in CTA_BINARIES.items() if binary == config['binary']]
        with patch.object(cold, 'edid', return_value=sink_payload(vic)):
            cold.verify_transport(ddc)
    else:
        cold.verify_transport(ddc)
    cold.require(saved.keys() == {0xc01, 0xc02, 0xc1e, 0xc1f, 0x126d, 0x126e, 0x12a4}
                 and [saved[k] for k in (0xc01, 0xc1e, 0xc1f, 0x126e, 0x12a4)] == [1, 1, 0, 0, 0]
                 and saved[0xc02] in RATE.values() and saved[0x126d] in (0, 1),
                 'not the matched Off/FHD/rate/depth fixture')
    if saved[0xc02] == RATE[30] and verify_recording_live:
        request = cold.exactly(events, 'request')
        cold.verify_live(ddc, build, 'late', 'state', manifest['settings'], request[1])
    return config, manifest, lines, events, ddc, movies, checksum(log)


def traffic(lines):
    observed = {}
    for line in lines:
        if not line.startswith('TP '):
            continue
        _, ns, name, *args = line.split()
        observed.setdefault(name, []).append((int(ns), *map(int, args)))
    for tag in ('iip', 'sif', 'sync', 'tg'):
        rows = observed.get(tag, [])
        cold.require(all(a[0] < b[0] for a, b in zip(rows, rows[1:])), 'bad clock for ' + tag)
    sync = observed.get('sync', [])
    cold.require([index for _, index, *rest in sync] == list(range(len(sync)))
                 and [end for _, _, end, *rest in sync if end] in ([], [1])
                 and not any(end for _, _, end, *rest in sync[:-1]), 'bad sync/end ordering')
    return observed


def file_progress(lines, events, movies, build, start, *, include_audio=False):
    close_tags = ('fs_close', 'switch', 'moov', 'join', 'joined', 'close')
    index = int(build == 'C1.62')
    by_pc = {PC[tag][index]: tag for tag in close_tags}
    stamps = []
    for line in lines:
        stop = STOP.fullmatch(line)
        if stop and int(stop[3]) in by_pc:
            stamps.append((by_pc[int(stop[3])], int(stop[1])))
    ledger = [tuple(row) for row in events if row[0] in close_tags]
    cold.require([tag for tag, _ in stamps] == [row[0] for row in ledger], 'unbound native closure PCs')
    relevant = [(stamp, row) for stamp, row in zip(stamps, ledger) if stamp[1] > start]
    stamps = [stamp for stamp, _ in relevant]
    ledger = [row for _, row in relevant]
    cold.require(len(movies) <= 1, 'extra MOV')
    if not movies:
        return dict(stages=stamps, mov=None)
    movie = inspect_structure(movies[0].read_bytes())
    expected = [(tag, 0) if tag in ('joined', 'close') else (tag,) for tag in close_tags]
    cold.require(ledger[:len(expected)] == expected
                 and all(row == ('close', 0) for row in ledger[len(expected):]), 'incomplete native closure')
    video = movie['video']
    tracks = dict(sha256=movie['sha256'], samples=video['sample_count'],
                  presented=video['presented_count'], timescale=video['timescale'], stts=video['stts'])
    if include_audio:
        audio = movie['audio']
        tracks['pcm'] = {field: audio[field] for field in ('channels', 'depth', 'sample_rate',
                                                          'sample_count', 'duration')} if audio else None
    return dict(stages=stamps, mov=tracks)


def bounded(lines):
    marker = f'z6ii: EMU_PAUSE_AT: pausing at virtual {END * 1000} ms'
    cold.require(lines.count(marker) == 1, 'missing exact model pause')
    return [f'TP {END * 10**9}' if line == marker else line for line in lines]


def route_path(lines, build):
    rows = subcalls(bounded(lines))
    route = continued_call(rows, build)
    first, following = (
        next(row for row in rows if row.tag == tag and row.args[4] == index and row[2:] == route[bound])
        for tag, index, bound in (('post-ret', 0, 'post0'), ('try', 1, 'route1'))
    )
    selected = rows[rows.index(first)+1:rows.index(following)]
    callback = [row for row in selected if row.tag == 'route-signal' and row.args[1] & 0x40]
    cold.require(len(callback) == 1, 'missing or competing route signal')
    signal = callback[0]
    wait_caller, _, _, _ = CALLBACK[build]
    frame = first.args[6] - 0xa8 - 16
    wait = one([row for row in selected if row.args[6] == frame and row.args[7] == wait_caller],
               'wait-api')
    done = one([row for row in selected if row.args[6] == frame], 'wait-done')
    cold.require(selected.index(wait) < selected.index(signal) < selected.index(done)
                 and signal.high <= done.high, 'route callback not ordered before return')
    # The preview checker additionally requires equal clock brackets.
    # A clock witness can split callback and resumed wait without changing
    # their identity. Use the enclosing interval for that reused check,
    # then report both original brackets (never their union as timing).
    bracket = (signal.low, done.high)
    joined = [row._replace(low=bracket[0], high=bracket[1]) if row in (signal, done) else row
              for row in selected]
    route['completion'] = completion(joined, build, first.args[6])
    route['completion'].update(signal_ns=signal[2:], resumed_ns=done[2:],
                               elapsed_ns=(done.low - wait.high, done.high - wait.low))
    return route


def rate_preview(config, lines, events, ddc, movies):
    """The saved 25p substitution has a different cold admission trajectory."""
    cold.require(config['build'] == 'C1.70' and not movies and
                 not set(row[0] for row in ddc) &
                 {'probe_error', 'trigger', 'intent', 'transition', 'before_request',
                  'admit', 'accepted', 'finished'} and
                 not set(row[0] for row in events) & {'request', 'start', 'stop', 'moov', 'join'},
                 'not the observed 25p no-REC arm')
    selectors = [state['value'] for tag, _, state in ddc if tag == 'selector']
    _, _, state = cold.exactly(ddc, 'handler')
    cold.require(selectors and set(selectors) == {1} and state['0xc02'] == state['0x1620'] == 5
                 and state['0x126d'] == 0 and state['0x16a5'] == 1, 'wrong 25p live input')
    tp = traffic(lines)
    cold.require('sync' not in tp and any(row[-1] == 40_002_222 for row in tp['sif']),
                 'wrong 25p model clock or unexpected AVC')
    # Separate stock outer caller at BL 0x10541560; the same index-0
    # matching/wait validation still applies. Never relabel it as 29.97p.
    with patch.dict(lane.CALLERS, {'C1.70': (0x10541565, lane.CALLERS['C1.70'][1])}):
        route = route_path(lines, 'C1.70')
    lanes = lane.events(bounded(lines))
    fhd = [(r.low, r.args[4]) for r in lanes if r.tag == 'bus' and r.args[8] == 0x046a07de]
    peak = next(r for r in lanes if r.tag == 'stored' and r.args[1] == 5)
    cold.require(route and fhd and all(pitch == 2016 and t > peak.high for t, pitch in fhd),
                 'wrong 25p preview transition')
    return dict(start_ns=None, stop_ns=None, ending_command=None, ending_sync=None,
                route=route['completion'], stored_ns=peak[2:], fhd_commits=fhd,
                selector=selectors[-1], no_record_reason='no upper request observed')


def check_recording(events, ddc, movies):
    expected = 'closed' if movies else 'completion_unobserved'
    cold.require(classification(events, ddc) == expected, 'wrong upper recording path')


def reporter(config, manifest, lines, events, ddc, movies, *, observer_elf=None):
    if dict(manifest['settings'])[0xc02] == RATE[25]:
        return rate_preview(config, lines, events, ddc, movies)
    check_recording(events, ddc, movies)
    build = config['build']
    depth = dict(manifest['settings'])[0x126d]
    span = correlate_stops(lines, ddc, config['sites'])
    stops = {row['tag']: row for row in span if row['tag'] in ('accepted', 'finished')}
    cold.require(set(stops) == {'accepted', 'finished'} and
                 all(row['state']['0x16a5'] == depth for row in stops.values()), 'wrong START/STOP')
    start, stop = (stops[tag]['time_ns'] for tag in ('accepted', 'finished'))
    first_key, second_key = rec_key_ns(manifest['keys'])
    cold.require(start > first_key and stop > start and ('stop', 0) in map(tuple, events),
                 'missing successful START or zero-argument upper STOP notification')
    tp = traffic(lines)
    closure = file_progress(lines, events, movies, build, start)
    sync = tp['sync']
    ending = sync[-1] if sync[-1][2] else None
    commands = [(t, deadline) for t, off, value, deadline in tp['arm'] if (off, value) == (0xc00, 0x2000)]
    cold.require(bool(closure['mov']) == bool(ending), 'AVC end/MOV disagreement')
    if ending:
        cold.require(len(commands) == 1 and stop < commands[0][0] < ending[0]
                     and commands[0][1] == commands[0][0] + 1_000_000 == ending[0],
                     'ending pulse not tied to H264_CMD 0x2000')
    else:
        cold.require(not commands, 'codec was commanded to end but produced no terminal pulse')
    lane_rows = lane.events(bounded(lines))
    lanes = lane.producer(lane_rows, build)
    stored = lane_rows[lanes['stored']]
    ld = route_path(lines, build)
    cold.require(ld and ld['outer-1c'][1] <= stored.high and ld['completion']['signal_ns'][0] < stored.high,
                 'unbound route wake or publication')
    commits = [r for r in lane_rows if r.tag == 'bus' and r.args[8] == 0x046a07de]
    cold.require(commits and all(r.args[4:6] in ((2016, 2016), (3024, 3024)) for r in commits),
                 'missing FHD channel 8 bus')
    active_turn = [r for r in tp['iip'] if r[1] and start < r[0] < stop][-1]
    result = dict(start_ns=start, stop_ns=stop, last_nonzero_iip=active_turn,
                  later_nonzero_iip=sum(t > stop and turn > 0 for t, turn, *_ in tp['iip']),
                  post_stop_syncs=sum(t > stop and not end for t, _, end, *_ in sync),
                  ending_sync=ending, ending_command=commands[0] if commands else None, close=closure,
                  route=ld['completion'], stored_ns=stored[2:],
                  fhd_commits=[(r.low, r.args[4]) for r in commits])
    if not closure['mov']:
        signature = (5, 0, depth, 0x4040104, 1080)
        first_copy = lane_rows[lanes['stored'] + 1:lanes['stored'] + 7]
        cold.require(len(first_copy) == 6 and
                     [row.tag for row in first_copy] ==
                     ['copy', 'copied', 'snapshot', 'snapshot', 'bridge', 'bridge'],
                     'missing reconfiguration handoff after flag store')
        copied_cfg = first_copy[3].args[1]
        incoming = first_copy[-1].args[2]
        cold.require(first_copy[0].args == (copied_cfg + 0xac, stored.args[0], 0x428, 5)
                     and first_copy[1].args == (copied_cfg + 0xac, 5)
                     and [row.args for row in first_copy[2:4]] ==
                     [(13, copied_cfg, *signature), (14, copied_cfg, *signature)]
                     and first_copy[4].args == (29, copied_cfg, incoming, 0x2f90, *signature)
                     and first_copy[5].args == (30, copied_cfg, incoming, first_copy[5].args[3], *signature),
                     'unbound full configuration propagation')
        result['first_reconfig'] = dict(working=hex(copied_cfg), incoming=hex(incoming), ns=first_copy[-1][2:])
        cold.require(stored.high <= active_turn[0] < stop
                     and all(r.args[4] == 2016 and r.low < active_turn[0] for r in commits)
                     and not closure['stages'] and stop < second_key,
                     'not the recognized unclosed-reconfiguration trajectory')
        iip = [r for r in tp['iip'] if r[0] >= active_turn[0]]
        cold.require(iip[0][1] > 0 and not any(r[1] for r in iip[1:])
                     and iip[0][0] < iip[1][0] < stop, 'no IIP producer cutoff')
        clocks = [r for r in tp['sif'] if r[0] >= active_turn[0]]
        cold.require(len(clocks) == len(iip) and [r[0] for r in clocks] == [r[0] for r in iip]
                     and all(r[1] for r in clocks) and clocks[-1][0] > 47_000_000_000,
                     'sensor schedule not preserved after cutoff')
        result.update(first_zero_iip=iip[1], preceding_sif=clocks[0],
                      changed_sif=clocks[1], last_sif=clocks[-1],
                      preceding_tg=[r for r in tp['tg'] if iip[0][0] < r[0] < iip[1][0]])
    if config['binary'] in (GATES_BINARY, observer_elf):
        result['gate'] = gates(lines, tp['iip'], stored, stop)
        cutoffs = result['gate']['cutoffs']
        if not ending:
            cold.require(len(cutoffs) == 1 and cutoffs[0]['gate'][0] == result['last_nonzero_iip'][0]
                         and cutoffs[0]['next_counter'] == result['first_zero_iip'][:2],
                         'unbound first gate cutoff')
    else:
        cold.require(not any(line.startswith('HD ') for line in lines), 'unexpected gate observer')
    return result


def gates(lines, iip, stored, stop):
    observed, mismatches = [], []
    last = {}
    previous_ns = -1
    expected = None
    # Consume MMIO in file order. A later write at the same clock tick
    # must not supply (or replace) the register state seen by this gate.
    for line in lines:
        if not line.startswith('HD '):
            continue
        _, name, ns, *args = line.split()
        time = int(ns)
        cold.require(time >= previous_ns, 'out-of-order gate observer')
        previous_ns = time
        if name == 'write':
            off, value = (int(word, 16) for word in args)
            cold.require(off in (0x2000, 0x2608), 'invalid tracked MMIO register')
            last[off] = (time, off, value)
            continue
        if name != 'gate':
            raise ValueError('unknown gate observer event')
        count, start, mode = map(int, args)
        gate = (time, count, start, mode)
        observed.append(gate)
        cold.require(start == last.get(0x2000, (0, 0, 0))[2] & 1
                     and mode == last.get(0x2608, (0, 0, 0))[2] & 0xff
                     and (expected is None or count == expected),
                     'IIP gate/last MMIO write or next counter mismatch')
        expected = count + 1 if start and mode else 0
        if mismatches and mismatches[-1]['next_counter'] is None:
            mismatches[-1]['next_counter'] = gate[:2]
        if count and not (start and mode) and stored.high <= time < stop:
            mismatches.append(dict(gate=gate, next_counter=None,
                                   last_ch_start=last.get(0x2000), last_in_mode=last.get(0x2608)))
    cold.require([row[:2] for row in observed] == [row[:2] for row in iip],
                 'misjoined IIP clock or pre-increment counter')
    overlap = [row for row in observed if stored.high <= row[0] < stop]
    cold.require(overlap, 'no IIP gate probe after mask publication')
    return dict(cutoffs=mismatches, interval_ns=(overlap[0][0], overlap[-1][0]),
                selected=len(overlap), enabled=sum(bool(row[2] and row[3]) for row in overlap))


def compare_inputs(left, right, perturbation):
    for field in ('build', 'master', 'pin', 'keys', 'end_at'):
        cold.require(left[field] == right[field], f'changed {field}')
    changes_elf = perturbation in ('observer', 'cta', 'relink')
    cold.require((left['binary'] != right['binary']) == changes_elf, 'wrong observer contrast')
    if changes_elf:
        pair = {'observer': {BINARY, GATES_BINARY}, 'cta': set(CTA_BINARIES.values()),
                'relink': {BINARY, CTA_BINARIES[34]}}[perturbation]
        cold.require({left['binary'], right['binary']} == pair, 'different matched ELF pair')
    expected = {'depth': 0x126d, 'rate': 0xc02, 'hpd': None, 'observer': None,
                'cta': None, 'relink': None}[perturbation]
    a, b = map(lambda arm: dict(arm['settings']), (left, right))
    cold.require(a.keys() == b.keys() and {key for key, value in a.items() if b[key] != value} ==
                 ({expected} if expected else set()), 'unexpected substituted saved setting')
    cold.require((left['hpd_ms'] != right['hpd_ms']) == (perturbation == 'hpd'), 'wrong HPD contrast')
    changed = {key for key, value in left['files'].items() if right['files'][key] != value}
    cold.require(left['files'].keys() == right['files'].keys() and
                 changed == ({'flash.img'} if expected else set()), 'different capture input bytes')


def capture(directory, master):
    config, manifest, lines, events, ddc, movies, digest = read_capture(directory, master)
    result = reporter(config, manifest, lines, events, ddc, movies)
    if dict(manifest['settings'])[0xc02] == RATE[25]:
        # Both CTA payload hashes have already been checked against the exact
        # observer above. Compare the remaining parser and event ledgers intact.
        neutral = [[tag, value, {k: v for k, v in state.items() if not (tag == 'cta' and k == 'block')}]
                   for tag, value, state in ddc]
        result['events_and_non_cta_fields'] = sha256(json.dumps([events, neutral], sort_keys=True).encode()).hexdigest()
    return dict(log=digest, inputs=manifest, host='FAIL' if config['quit_resets'] else 'PASS', result=result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--master', required=True, type=Path)
    parser.add_argument('--control', type=Path)
    parser.add_argument('--perturbation', choices=('depth', 'rate', 'hpd', 'observer', 'cta', 'relink'))
    args = parser.parse_args()
    if bool(args.control) != bool(args.perturbation):
        parser.error('--control and --perturbation must be supplied together')
    result = capture(args.capture, args.master)
    if args.control:
        other = capture(args.control, args.master)
        compare_inputs(result['inputs'], other['inputs'], args.perturbation)
        if args.perturbation in ('observer', 'relink', 'cta'):
            a, b = (capture['result'] for capture in (result, other))
            omit = {'observer': 'gate', 'relink': None, 'cta': 'fhd_commits'}[args.perturbation]
            cold.require({k: v for k, v in a.items() if k != omit} ==
                         {k: v for k, v in b.items() if k != omit}, 'contrast changed measured path')
        result = dict(reference=result, control=other, perturbation=args.perturbation)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
