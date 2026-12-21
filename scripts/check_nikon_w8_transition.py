"""Verify one private same-guest W8 transition; do not merge partial runs."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
from struct import unpack

import check_nikon_cold as cold
from check_nikon_fidelity import digest, envelope, mark
from check_w8_input_bytes import memory
from run_nikon_ddc import SCHEDULES, W8_GATE, W8_SITES, request


OBSERVED = ('handler', 'selector', 'accepted', 'finished', 'fields', 'pool', 'w8_gate', 'w8')
PITCHES = (2016, 3024)
LANE_ELF = '39beb5d40a4694132bcf0611b7cbed626b2dc9ea43f3d3c128fb681332187f5f'
BINARIES = {
    'bf7d0e2dd8a624f0c53dbf3acff18011e93f180e7bbe999e3fcdcf283a8de5ae',  # fidelity
    '0253a5b0ee4d5f69d61d7eec00344284656ae07f198a932c1ed0b27e41d61e29',  # site census
}
STOP = re.compile(r'^TP (\d+) stop (\d+) (\d+) 0$')
SHA = re.compile(r'[0-9a-f]{64}')


def correlate_stops(lines, ddc, sites, observed=OBSERVED):
    """Match the full ordered PC trace, including CPU 0; exclude single step."""
    tagged = {sites[tag]: tag for tag in observed if tag in sites}
    cold.require(len(tagged) == sum(tag in sites for tag in observed), 'overlapping observation sites')
    stops = []
    for line in lines:
        hit = STOP.fullmatch(line)
        if hit and int(hit[3]) in tagged:
            time, cpu, pc = map(int, hit.groups())
            stops.append((tagged[pc], time, cpu, pc))
    rows = [r for r in ddc if r[0] in observed]
    cold.require([r[0] for r in rows] == [s[0] for s in stops], 'probe timestamp coverage/order')
    cold.require(all(a[1] <= b[1] for a, b in zip(stops, stops[1:])), 'nonmonotonic probe clock')
    return [dict(tag=tag, time_ns=t, cpu=cpu, pc=hex(pc), state=state)
            for (tag, t, cpu, pc), (_, _, state) in zip(stops, rows)]


def pitch_witness(lines, inverse):
    """Join FE ordinal, developer, successful W8 rows and the model IIP callback."""
    jobs, stores, iip = {}, [], []
    selected = [s.split() for s in lines if s.startswith(('TP ', 'VF ', 'BY ')) and not s.startswith('VF bars ')]
    sync = []
    for i, row in enumerate(selected):
        if row[:2] == ['VF', 'taps'] or row[0] == 'BY':
            continue
        if row[0] == 'TP' and row[2] == 'sync':
            t, frame, end = int(row[1]), int(row[3]), int(row[4])
            cold.require(frame == len(sync) and end in (0, 1)
                         and (not sync or sync[-1]['time_ns'] < t and not sync[-1]['end']),
                         'invalid AVC sync clock')
            sync.append(dict(time_ns=t, frame=frame, end=bool(end)))
        if row[0] != 'VF':
            continue
        t = int(row[1])
        if row[2] == 'job':
            tag, raw, channel, input_pitch, bits, x, y, width, height, pitch, reg, plane = row[2:]
            cold.require((tag, channel, input_pitch, bits, x, y, width, height) ==
                         ('job', '0', '3040', '12', '4', '4', '2014', '1130')
                         and int(pitch) in PITCHES and SHA.fullmatch(reg) and SHA.fullmatch(plane),
                         'unexpected MIPU job')
            fe = selected[i-1]
            cold.require(len(fe) == 8 and fe[:3] == ['BY', 'fe', raw]
                         and fe[4] == '15' and fe[5] in ('1', '2', '4', '8') and fe[6:] == ['3435200', '0']
                         and selected[i-2] == ['TP', str(t), 'raw', raw]
                         and selected[i+1][:4] == ['TP', str(t), 'dev', fe[3]], 'wrong FE/developer join')
            dev = int(fe[3])
            cold.require(int(raw) == len(jobs)+1 and dev not in jobs
                         and (not jobs or t > jobs[next(reversed(jobs))]['time_ns']), 'job order')
            jobs[dev] = dict(time_ns=t, raw=int(raw), develop=dev, pitch=int(pitch), registers=reg)
        elif row[2] == 'store':
            dev, ring, y, c, pitch, width, ny, nc = row[3:]
            if width != '2014':  # Earlier still-view traffic is not a FHD W8 store.
                continue
            job = jobs.get(int(dev))
            cold.require(job and t >= job['time_ns'] and int(pitch) == job['pitch']
                         and int(c, 16)-int(y, 16) == int(pitch)*1130, 'unbound FHD W8 store')
            stores.append(dict(job, time_ns=t, ring=int(ring), y=y, c=c,
                               rows=[int(ny), int(nc)]))
        elif row[2] == 'eval':
            turn, dev, base, writer = row[3:]
            job = jobs.get(int(dev))
            taps = selected[i-1]
            bus = memory(selected[i+1])
            cold.require(job and job['time_ns'] <= t and taps[:3] == ['VF', 'taps', dev]
                         and (bus['turn'], bus['develop'], bus['base']) == (int(turn), int(dev), base),
                         'wrong IIP evaluation join')
            last = next((s for s in reversed(stores) if s['y'] == base), None)
            inside = bus['bytes'][:7]
            same_store = (last is not None and last['develop'] == int(dev) and
                          last['time_ns'] <= t and last['rows'] == [1130, 565])
            marker = mark(list(map(int, taps[3:])), inverse)
            partial = (same_store and writer == '1' and inside[0] > 0 and
                       not any(inside[1:]) and marker == job['raw'])
            iip.append(dict(job, time_ns=t, source=base, marker=marker, writer=int(writer),
                            same_store=same_store, partial_source_witness=partial,
                            inside_current_bytes=inside[0], outside_bytes=bus['bytes'][7]))
    cold.require(len(jobs) == sum(r[0] == 'BY' and r[1] == 'fe' for r in selected)
                 == sum(r[0] == 'TP' and r[2] == 'raw' for r in selected), 'missing MIPU job')
    return list(jobs.values()), stores, iip, sync


def first_or_none(rows, predicate):
    return next((r for r in rows if predicate(r)), None)


def output_paths(lines):
    # PX path is a configured destination trace, before iip_out_run, at millisecond
    # precision. Keep output 2 geometry separate from W8's input row pitch.
    paths = {}
    for line in lines:
        if not line.startswith('PX ') or ' path ' not in line:
            continue
        _, ms, _, turn, window, y, c, w, h, py, pc = line.split()
        key = (int(window), int(w), int(h), int(py), int(pc))
        row = dict(time_ms=int(ms), turn=int(turn), y=y, c=c)
        path = paths.setdefault(key, dict(window=key[0], shape=key[1:3], pitch=key[3:5],
                                          count=0, first=row))
        path['count'] += 1
        path['last'] = row
    return list(paths.values())


def summarize(jobs, stores, iip, sync, timeline):
    start = first_or_none(timeline, lambda r: r['tag'] == 'accepted')
    stop = first_or_none(timeline, lambda r: r['tag'] == 'finished')
    end = first_or_none(sync, lambda r: r['end'])
    pivots = [job for old, job in zip(jobs, jobs[1:]) if old['pitch'] != job['pitch']]
    clock_start = start['time_ns'] if start else None
    clock_stop = stop['time_ns'] if stop else None
    phases = {}
    if clock_start is not None:
        phases['pre_start'] = [j['pitch'] for j in jobs if j['time_ns'] < clock_start]
        phases['record'] = [j['pitch'] for j in jobs if j['time_ns'] >= clock_start
                            and (clock_stop is None or j['time_ns'] < clock_stop)]
    if clock_stop is not None:
        phases['post_stop'] = [j['pitch'] for j in jobs if j['time_ns'] >= clock_stop]
    inside = [s for s in stores if clock_start is not None and clock_stop is not None
              and clock_start <= s['time_ns'] < clock_stop and s['rows'] == [1130, 565]]
    # A store after STOP (or a new job without a store) cannot demonstrate
    # what the active writer was doing at the other guest's pivot.
    written = {s['develop'] for s in inside}
    active = [j for j in jobs if j['develop'] in written and j['pitch'] == 2016
              and clock_start <= j['time_ns'] < clock_stop]
    return dict(job_count=dict(Counter(j['pitch'] for j in jobs)), start=start, stop=stop, avc_end=end,
                last_narrow_record_write_job=active[-1] if active else None,
                record_stores=dict(Counter(s['pitch'] for s in inside)),
                phase_counts={p: dict(Counter(xs)) for p, xs in phases.items()}, pivots=pivots,
                first_wide_job=first_or_none(jobs, lambda r: r['pitch'] == 3024),
                last_narrow_job=first_or_none(reversed(jobs), lambda r: r['pitch'] == 2016),
                first_wide_store=first_or_none(stores, lambda r: r['pitch'] == 3024 and r['rows'] == [1130, 565]),
                first_wide_iip=first_or_none(iip, lambda r: r['pitch'] == 3024),
                first_wide_partial_iip=first_or_none(
                    iip, lambda r: r['pitch'] == 3024 and r['partial_source_witness']))


def native_layout(timeline, jobs, stores, gated):
    """Match the original constructor to model addresses within the same pool epoch."""
    pools, gates, epochs = [], {}, []
    for row in timeline:
        tag, s, ns = row['tag'], row['state'], row['time_ns']
        if tag == 'pool':
            pools.append(dict(time_ns=ns, mode=s['mode'], video=s['video']))
        elif tag == 'w8_gate':
            key = row['cpu'], s['slot']
            cold.require(key not in gates, 'overlapping constructor')
            gates[key] = row
        elif tag == 'w8':
            obj = s['slot']
            gate = gates.pop((row['cpu'], obj), None)
            a, fmt, py, pc, w, h, aw, ah, x, y, reserved, first, second = unpack(
                '<BB9H2I', bytes.fromhex(s['descriptor']))
            if (w, h) != (2014, 1130):
                continue
            cold.require(pools and pools[-1]['time_ns'] < ns and s['mode'] == 0x1a
                         and pools[-1]['video'] == [4, 1, 4]
                         and (aw, ah, x, y, reserved) == (w, h, 4, 4, 0)
                         and (a, fmt, py, pc) in ((2, 0, 2016, 2016), (1, 2, 3024, 3024))
                         and second-first == h*py, 'unexpected native W8 descriptor')
            inputs = None
            if gated:
                cold.require(gate and pools[-1]['time_ns'] < gate['time_ns'] < ns, 'missing local gate')
                v = gate['state']
                inputs = [v[k] for k in ('path', 'flags', 'depth')]
                wide = (v['flags'] & 4) and not v['depth']
                cold.require(v['mode'] == s['mode'] and v['video'] == pools[-1]['video']
                             and v['path'] == 0 and v['depth'] == s['0x16a5'] == v['0x16a5']
                             and (fmt == 2) == bool(wide), 'constructor gate disagrees with descriptor')
            if not epochs or epochs[-1]['pool'] != pools[-1]:
                epochs.append(dict(pool=pools[-1], first_ns=ns, pitch=py, tag=a, format=fmt,
                                   first_gate_ns=gate['time_ns'] if gated else None,
                                   descriptors=0, planes={}, full_writes=Counter(), inputs=[], jobs=0, stores=0))
            epoch = epochs[-1]
            cold.require(epoch['pitch'] == py, 'changed pitch without a pool boundary')
            epoch['descriptors'] += 1
            if gated and inputs not in epoch['inputs']:
                epoch['inputs'].append(inputs)
            epoch['planes'].setdefault(f'{first:x}:{second:x}', ns)
    cold.require(not gates and epochs, 'unpaired gate or absent native FHD descriptors')
    for kind, rows in (('jobs', jobs), ('stores', stores)):
        for r in rows:
            pool = first_or_none(reversed(pools), lambda p: p['time_ns'] < r['time_ns'])
            epoch = first_or_none(epochs, lambda e: e['pool'] == pool)
            cold.require(epoch and epoch['first_ns'] <= r['time_ns'] and epoch['pitch'] == r['pitch'],
                         'no prior matching native epoch')
            if kind == 'stores':
                pair = r['y']+':'+r['c']
                cold.require(pair in epoch['planes'] and epoch['planes'][pair] <= r['time_ns'],
                             'store lacks a preceding plane pair')
                if r['rows'] == [1130, 565]:
                    epoch['full_writes'][pair] += 1
            epoch[kind] += 1
    return dict(pools=pools, epochs=epochs)


def constructor_controls(image, build):
    """Separate one-field replays; never replace the guest's descriptors."""
    from check_nikon_packing import BUILDS, CFG, OBJ, POOL, Trace, VIDEO, descriptor

    cold.require(digest(image) == BUILDS[build][0], 'wrong constructor master')
    trace = Trace(image, BUILDS[build][1])
    rows = []
    for flags, depth in ((1, 0), (5, 0), (5, 1), (1, 1), (4, 0), (0, 0)):
        trace.cpu.mem_write(CFG, bytes(0x500))
        trace.put(CFG, 'BB', 1, 0)
        trace.put(CFG+0xac, 'I', flags)
        trace.put(CFG+0x46c, 'B', depth)
        trace.put(CFG+0x4d4, '3B', 4, 1, 4)
        trace.put(OBJ+4, 'I', POOL)
        trace.put(POOL, 'I', 0x60000000)
        trace.run(VIDEO[build].input_surface, OBJ, CFG, 0x1a)
        d = descriptor(trace, OBJ)
        rows.append(dict(flags=flags, depth=depth, descriptor=d))
    return rows


def capture(directory, master, *, lane_elf=LANE_ELF):
    config, folder, lines = envelope(directory/'replay', directory.with_suffix('.log'))
    build = config['build']
    cold.require(digest(master.read_bytes()) == cold.MASTERS[build], 'wrong master input')
    expected = (config['binary'] in BINARIES if 'lane' not in config else
                config['binary'] == lane_elf and config['lane'] == {'C1.70': '170', 'C1.62': '162'}[build])
    cold.require(expected and config['arm'] == 'late', 'unexpected model or HPD arm')
    expected_keys = SCHEDULES[config['schedule']]
    run = json.loads((folder/'run.json').read_text())
    cold.require(run['keys'] == expected_keys, 'wrong recorded key schedule')
    depth = next((d for d in (8, 10) if config['settings'] == list(map(list, request(1, d, 'off')))), None)
    expected_rec = [f'{float(edge[2:]):.3f}' for edge in expected_keys.split(',') if edge.startswith('r@')]
    actual_rec = [m[1] for line in lines if (m := re.fullmatch(
        r'expeed6.keys: movie-record down at ([0-9.]+) s', line))]
    cold.require(depth is not None and lines.count('LAB-HPD 1 22000') == 1
                 and actual_rec == expected_rec, 'not the matched FHD30 Off key/HPD schedule')
    # The card is intentionally mutable. Preserve its initial digest as witnessed,
    # and check extraction against the final FAT instead of comparing initial bytes.
    for name in ('flash.img', '../scene.bin', '../defaults/factory.bin',
                 *sorted(key for key in config['initial'] if key.startswith('exmcu/'))):
        cold.require(digest((folder/name).read_bytes()) == config['initial'][name], 'changed fixture: '+name)
    events_path = folder/'events.jsonl'
    events = [json.loads(s) for s in events_path.read_text().splitlines()] if events_path.exists() else []
    cold.require(events == run['events'] and not any(r[0] == 'probe_error' for r in events)
                 and (events_path.exists() or config['observer'] == 'plain'), 'missing or changed events')
    movie_files = list(folder.glob('*.MOV'))
    ddc_path = folder/'ddc.jsonl'
    ddc = [json.loads(s) for s in ddc_path.read_text().splitlines()] if ddc_path.exists() else []
    cold.require(not any(r[0] == 'probe_error' for r in ddc), 'state probe error')
    if 'handler' in config['sites']:
        cold.verify_transport(ddc)
    if movie_files:
        movie, = movie_files
        cold.check_card(folder/'card.img', movie)
        if config['observer'] != 'plain':
            cold.verify_flow(events, build)
    timeline = correlate_stops(lines, ddc, config['sites'])
    jobs, stores, iip, sync = pitch_witness(lines, config.get('bars') == 'invert')
    if jobs:
        cold.require(config.get('bars') in ('1', 'invert') and
                     [s for s in lines if s.startswith('VF bars ')] == ['VF bars '+config['bars']],
                     'missing FE polarity witness')
    native = None
    if config['observer'] in ('geometry', 'layout'):
        gated = config['observer'] == 'layout'
        idx = int(build == 'C1.62')
        expected = {k: v[idx] for k, v in W8_SITES.items()}
        if gated:
            expected['w8_gate'] = W8_GATE[idx]
        cold.require({k: v for k, v in config['sites'].items() if k in (*W8_SITES, 'w8_gate')} == expected,
                     'wrong native probe set')
        native = native_layout(timeline, jobs, stores, gated)
        native['isolated_controls'] = constructor_controls(master.read_bytes(), build)
    return dict(build=build, native=native, pin=config['pin'], binary=config['binary'], observer=config['observer'],
                host='FAIL' if config.get('quit_resets') else 'PASS', settings=config['settings'],
                keys=expected_keys, medium=config['medium'], movie=bool(movie_files),
                bars=config.get('bars'), dump_w1=config.get('dump_w1'), upper_request=any(
                    r[0] == 'request' for r in events),
                initial=config['initial'], log_sha256=digest(directory.with_suffix('.log').read_bytes()),
                coverage=dict(jobs=len(jobs), stores=len(stores), iip=len(iip), avc_syncs=len(sync)),
                outputs=output_paths(lines), **summarize(jobs, stores, iip, sync, timeline), timeline=timeline)


def verify_recording_state(result, depth_code=0):
    cold.require(result['start'] and result['stop'], 'missing stock recording edges')
    start = result['start']
    preceding = [r for r in result['timeline'] if r['time_ns'] < start['time_ns']]
    handler = first_or_none(preceding, lambda r: r['tag'] == 'handler')
    selector = first_or_none(reversed(preceding), lambda r: r['tag'] == 'selector')
    active = [r['state'] for r in (start, result['stop'])]
    live = ('sink', '0x161e', '0x1620', '0x1624', '0x126d', '0x16a5', '0x1688', '0x16bf')
    cold.require(handler and selector and handler['time_ns'] < selector['time_ns']
                 and handler['state']['report'] == [1, 18] and selector['state']['value'] == depth_code
                 and all([state[key] for key in live] == [1, 1, 4, 4, depth_code, depth_code, 0, 0]
                         for state in active), 'not the live class-1 FHD30 Off recording controls')


def verify_post_stop(result):
    cold.require(result['movie'] and result['avc_end'], 'missing stock movie closure')
    verify_recording_state(result)
    first = result['first_wide_job']
    store = result['first_wide_store']
    last = result['last_narrow_job']
    cold.require(first and last and store and len(result['pivots']) == 1
                 and result['phase_counts']['record'].keys() == {2016}
                 and result['record_stores'].keys() == {2016}, 'missing or misplaced widening')
    cold.require(result['start']['time_ns'] < result['stop']['time_ns'] < result['avc_end']['time_ns']
                 < last['time_ns'] < first['time_ns'] <= store['time_ns'], 'not the post-sync transition')
    if result.get('native') is not None:
        verify_native_transition(result)


def verify_plane_coverage(epochs):
    cold.require(epochs and all(e['jobs'] and len(e['planes']) == 2
                                and e['full_writes'].keys() == e['planes'].keys()
                                and sum(e['full_writes'].values()) == e['stores'] for e in epochs),
                 'incomplete native FHD pair')


def verify_native_transition(result):
    """Test this cold 10/Off prediction separately from unconstrained capture."""
    native = result['native']
    epochs = native['epochs']
    gated = result['observer'] == 'layout'
    verify_plane_coverage(epochs)
    cold.require([(e['pool']['mode'], e['pitch']) for e in epochs] == [(10, 2016), (11, 3024)],
                 'unexpected native FHD epochs')
    narrow, wide = epochs
    cold.require(narrow['first_ns'] < result['start']['time_ns']
                 and result['avc_end']['time_ns'] < wide['pool']['time_ns']
                 < wide['first_ns'] <= result['first_wide_job']['time_ns'], 'native epoch order')
    if gated:
        cold.require([e['inputs'] for e in epochs] == [[[0, 1, 0]], [[0, 5, 0]]],
                     'unexpected live gate sequence')
    observed = [(c['flags'], c['depth'], c['descriptor']['pitch']) for c in native['isolated_controls']]
    cold.require(observed == [(1, 0, (2016, 2016)), (5, 0, (3024, 3024)), (5, 1, (2016, 2016)),
                              (1, 1, (2016, 2016)), (4, 0, (3024, 3024)), (0, 0, (2016, 2016))],
                 'isolated W8 controls changed')


def verify_narrow_control(result):
    """Same gate probes, but effective depth 1: even flags 5 must stay narrow."""
    verify_recording_state(result, 1)
    cold.require(result['observer'] == 'layout' and result['movie'] and result['avc_end']
                 and result['phase_counts']['record'].keys() == {2016}
                 and result['record_stores'].keys() == {2016}
                 and result['stop']['time_ns'] < result['avc_end']['time_ns']
                 < result['last_narrow_job']['time_ns'], 'missing narrow recording control')
    epochs = result['native']['epochs']
    verify_plane_coverage(epochs)
    cold.require(len(epochs) == 1 and epochs[0]['pool']['mode'] == 10 and epochs[0]['pitch'] == 2016
                 and epochs[0]['inputs'] == [[0, 1, 1], [0, 5, 1]], 'missing 8-bit gate contrast')


def compare_stop(normal, delayed):
    """Same recipe except second REC; report failure to span the target explicitly."""
    verify_post_stop(normal)
    for k in ('build', 'binary', 'observer', 'medium', 'settings', 'initial', 'bars', 'dump_w1'):
        cold.require(normal[k] == delayed[k], 'delayed control changed '+k)
    cold.require(normal['keys'] == SCHEDULES['normal']
                 and delayed['keys'] in (SCHEDULES['half'], SCHEDULES['stop_32']),
                 'delayed control changed keys besides STOP')
    target = normal['first_wide_job']['time_ns']
    if delayed['keys'] == SCHEDULES['half']:
        verify_post_stop(delayed)
    else:
        verify_recording_state(delayed)
    last_written = delayed['last_narrow_record_write_job']
    covers = bool(delayed['start'] and delayed['stop'] and last_written
                  and delayed['start']['time_ns'] < target < delayed['stop']['time_ns']
                  and target < last_written['time_ns'] < delayed['stop']['time_ns']
                  and delayed['phase_counts']['record'].keys() == {2016}
                  and delayed['record_stores'].keys() == {2016})
    deltas = {key: delayed[key]['time_ns']-normal[key]['time_ns']
              for key in ('start', 'stop', 'avc_end', 'first_wide_job', 'first_wide_store') if delayed[key]}
    onset = deltas.get('first_wide_job')
    offset_change = {key: onset-deltas[key] for key in ('stop', 'avc_end')
                     if onset is not None and key in deltas}
    return dict(target_time_ns=target, narrow_active_at_baseline_widening=covers,
                closed_with_widening=bool(delayed['movie'] and delayed['avc_end'] and delayed['first_wide_store']),
                deltas_ns=deltas, change_in_widening_delay_ns=offset_change)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--master', type=Path, required=True)
    expectation = parser.add_mutually_exclusive_group()
    expectation.add_argument('--expect-post-stop', action='store_true')
    expectation.add_argument('--expect-narrow-control', action='store_true')
    parser.add_argument('--delayed', type=Path, help='same setup with only second REC delayed to 28.5 or 32 s')
    args = parser.parse_args()
    result = capture(args.capture, args.master)
    if args.expect_post_stop:
        verify_post_stop(result)
    if args.expect_narrow_control:
        verify_narrow_control(result)
    if args.delayed:
        delayed = capture(args.delayed, args.master)
        result = dict(contrast=compare_stop(result, delayed), normal=result, delayed=delayed)
    print(json.dumps(result, indent=2))
