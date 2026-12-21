"""One 48 s cold guest. Classify REC independently of W8 format or file closure."""
import argparse
from collections import Counter
import json
from pathlib import Path

import check_nikon_cold as cold
from check_nikon_cold import require
import check_nikon_fidelity as fidelity
import check_nikon_lane as lane
import check_nikon_rec as rec
import check_nikon_w8_transition as transition
from run_nikon_ddc import LONG_KEYS, PATH_SITES, full

PROFILE_ELF = '02c7a61a58dcd266907faab8cf06c26fa192210769b514061808978c63b41066'
DUMP_ELF = 'db585a7c29f67814b2e55c74473e92233f0e276ebc8c7e4b94e92353c8fd50e0'
INPUT_ELF = 'f71d53cc78dea91e132f5a2928911177c25816ce8355f1ba5888bebcac48ba61'
ROW_ELF = 'e5544d171e522f6a27751c879c17253cf46c3adaa51108aaaee1dcbf15c92760'
ROW_FE = [48, 55, 56, 71, 86, 101, 108, 115, 116, 130, 131, 145, 160, 175, 190]
EDGES = ('intent', 'before_request', 'admit', 'accepted', 'finished')
LATE = ('after_wide', 'simultaneous', 'late_short', 'simultaneous_short')
PREVIEW = ('preview', 'simultaneous_preview')


def producers(rows, build):
    """Keep #66's full initial producer. Also admit a witnessed subsequent clear.

    The clear after enable is a counterfactual, not an observed REC effect.
    Never infer it from the changed pitch or the time of a key.
    """
    s = lane.SITES[build]
    enabled = next((i for i, r in enumerate(rows)
                    if r.tag == 'stored' and r.args == (s.template, 5)), None)
    require(enabled is not None, 'no verified template enable')
    p = lane.producer(rows[:enabled+1], build)
    tail = [(i, r) for i, r in enumerate(rows) if i > enabled and r.tag in
            ('request', 'decision', 'wait', 'issue', 'api', 'callback', 'packet', 'update', 'template', 'stored')]
    if tail:
        require([r.tag for _, r in tail] == ['api', 'callback', 'packet', 'update', 'template', 'stored'],
                'unexpected later producer')
        api, cb, packet, update, change, written = [r.args for _, r in tail]
        require(api == (0, lane.CALLERS[build][1]+0x3c, 0, 1, 0)
                and cb[1] and cb == (0, cb[1], 2)
                and packet[1] and packet == (0, packet[1], s.disable | 1, 2)
                and update == (s.disable+0x53, 2, 0)
                and change == (10, s.template, 2, 0, 5, 1)
                and written == (s.template, 1), 'unbound later clear')
        p['cleared_again'] = tail[-1][0]
    return p


def channels(rows, build, depth, stores):
    """Check all commits, including reuse of an already configured pool after STOP."""
    p = producers(rows, build)
    indexes = [i for i, e in enumerate(rows) if e.tag == 'bus' and e.args[8] == 0x46a07de]
    commits = []
    previous = None
    for i in indexes:
        initial = i < p['stored']
        epoch = p['enter'] if initial else p['stored']
        if 'cleared_again' in p and i > p['cleared_again']:
            epoch = p['cleared_again']
        flags = 5 if epoch == p['stored'] else 1
        ch = lane.channel(rows, i, build, flags, depth, previous_bus=previous)
        copy, gate = ch['copy'], ch.pop('gate')
        # These are initial channel commits of distinct reconfigurations,
        # not the pipelined per-frame refills. Never consume a staged
        # descriptor twice just because the next bus payload is equal.
        require(previous is None or previous < copy, 'reused earlier channel publication')
        require(epoch < copy < gate < i and (not initial or i < p['leave']), 'stale lane snapshot')
        ch['store'] = None
        commits.append(ch)
        previous = i
    require(commits, 'no FHD channel-8 commit')
    for s in stores:
        active = next((c for c in reversed(commits) if c['bus_ns'] <= s['time_ns']), None)
        require(active and s['pitch'] == active['pitch'], 'store outside matching bus epoch')
        if (not active['store'] and s['rows'] == [1130, 565] and
                all(int(s[k], 16) == int(active[k], 16) for k in ('y', 'c'))):
            active['store'] = s
    require(all(c['store'] for c in commits), 'commit lacks full Y/C store at programmed addresses')
    return {key: rows[i][2:] for key, i in p.items()}, commits


def outcome(schedule, depth, classification, keys, edges, commits, jobs, stores):
    """No clock is borrowed from a control guest. Use actual START/STOP, not REC keys."""
    times = {e['tag']: e['time_ns'] for e in edges}
    require(list(times) == list(EDGES[:len(edges)]) and len(times) == len(edges)
            and all(a['time_ns'] < b['time_ns'] for a, b in zip(edges, edges[1:])), 'REC order')
    start, stop = times.get('accepted'), times.get('finished')
    if schedule in PREVIEW:
        require(not keys and not edges and classification == 'no_intent_observed', 'unexpected preview REC')
        return 'preview'
    require(len(keys) == (3 if schedule == 'simultaneous_third' else 2) and
            (not edges or keys[0] <= edges[0]['time_ns'] < 48_000_000_000), 'wrong REC window')
    # A press requested as STOP may be the first to produce an intent.
    # Do not let it qualify as a long recording or a successful late trial.
    second = bool(edges) and edges[0]['time_ns'] >= keys[1]
    if schedule in LATE:
        require(not second, 'no intent in late START window')
        latest = next((c for c in reversed(commits) if c['bus_ns'] < keys[0]), None)
        require(latest and latest['pitch'] == (2016 if depth else 3024)
                and latest['bus_ns'] <= latest['store']['time_ns'] < keys[0], 'late REC without settled Y/C')
    if start is None:
        require(classification in ('no_intent_observed', 'no_upper_request', 'admission_denied',
                                   'no_start_observed', 'start_failed'), 'missing accepted START')
        return classification
    require(classification in ('closed', 'completion_unobserved', 'completion_error', 'no_stop_observed')
            and (stop is None) == (classification == 'no_stop_observed')
            and keys[int(second)] <= start < (keys+[48_000_000_000])[int(second)+1]
            and (stop is None or start < stop), 'inconsistent START/STOP')
    end = stop or 48_000_000_000
    active = [j for j in jobs if start <= j['time_ns'] < end]
    written = {(s['develop'], s['pitch']) for s in stores if start <= s['time_ns'] < end
               and s['rows'] == [1130, 565]}
    pitches = {j['pitch'] for j in active}
    require(pitches and pitches == {j['pitch'] for j in active if (j['develop'], j['pitch']) in written},
            'no complete active W8 job and store for each format')
    if second:
        return 'first_intent_after_second_key'
    if pitches == {2016, 3024}:
        return 'changed_during_rec'
    if pitches == {2016}:
        return 'fell_to_2016' if schedule in LATE and not depth else 'narrow'
    require(pitches == {3024}, 'unexpected active format')
    return 'retained_3024' if schedule in LATE else 'wide'


def staged_rings(rows, build, commit):
    """Four CPU0 initial transfers, not subsequent CPU1 per-frame refills."""
    i, = [i for i, r in enumerate(rows) if r.tag == 'bus' and r.low == commit['bus_ns']
          and r.args[8] == 0x46a07de]
    packed = lane.previous(rows, i, lambda r: r.tag == 'pack')
    transfers = rows[packed-5:packed-1]
    require(len(transfers) == 4 and all(t.tag == 'transfer' for t in transfers),
            'incomplete staged ring list')
    pitch = commit['pitch']
    first = int(commit['staged'], 16)
    require(len({t.args[1] for t in transfers}) == 4, 'reused ring constructor object')
    rings = []
    for k, transfer in enumerate(transfers):
        _, obj, _, _, word, y, c = transfer.args
        require(obj and transfer.args == (21, obj, first+0x68*k, lane.POOL[build].copy | 1, word, y, c)
                and word == (pitch << 16 | (0x201 if pitch == 3024 else 2)), 'wrong ring transfer')
        n = lane.previous(rows, packed-5+k, lambda r:
                          (r.tag == 'desc' and r.args[1] == obj+24) or (r.tag == 'gate' and r.args[0] == obj))
        require(n > 0 and rows[n].tag == 'desc' and rows[n].args ==
                (17, obj+24, 26, word, 2014 << 16 | pitch, 0x7de046a, 0x4046a, 4, y, c)
                and rows[n-1].tag == 'gate' and rows[n-1].args ==
                (obj, 26, int(commit['trail'][-1], 16), 0, commit['flags'], commit['depth'], 0x4040104),
                'different ring descriptor')
        cfg = rows[n-1].args[2]
        signature = (commit['flags'], 0, commit['depth'], 0x4040104, 1080)
        copy, trail = lane.source(rows, n-1, cfg, signature, lane.SITES[build].template)
        require(copy == commit['copy'] and list(map(hex, trail)) == commit['trail'],
                'different ring configuration epoch')
        rings.append((y, c))
    require(rings[:2] == rings[2:] and rings[0] == (int(commit['y'], 16), int(commit['c'], 16)),
            'ring list differs from commit')
    return rings[:2]


def independent_rows(planes, pitch):
    """The model transfers 2014 bytes, not pitch bytes. Intersect all four planes."""
    spans = []
    require(pitch in (2016, 3024) and len(planes) == 2, 'unexpected FHD layout')
    for y, c in planes:
        require(0 < y and c == y+1130*pitch and c+564*pitch+2014 <= 1 << 32,
                'wrong plane offset or address wrap')
        for base, height in ((y, 1130), (c, 565)):
            spans.extend((base+r*pitch, base+r*pitch+2014) for r in range(height))
    spans.sort()
    require(all(a[1] <= b[0] for a, b in zip(spans, spans[1:])), 'overlapping active Y/C rows')


def paired_stores(jobs, stores, start, stop, descriptors=None):
    """A phase count alone cannot show two complete ring writes for every job."""
    active = {j['develop']: j for j in jobs if start <= j['time_ns'] < stop}
    pairs = {key: [] for key in active}
    for s in stores:
        if start <= s['time_ns'] < stop:
            job = active.get(s['develop'])
            require(job and job['time_ns'] <= s['time_ns'] and s['pitch'] == job['pitch']
                    and s['rows'] == [1130, 565], 'partial or different active store')
            pairs[s['develop']].append(s)
    require(pairs and all([s['ring'] for s in pair] == [0, 1] for pair in pairs.values()),
            'incomplete active ring pair')
    layouts = set()
    for dev, pair in pairs.items():
        job = active[dev]
        require(pair[0]['time_ns'] <= pair[1]['time_ns'], 'reversed ring store times')
        planes = tuple((int(s['y'], 16), int(s['c'], 16)) for s in pair)
        if descriptors is not None:
            epoch = next((e for e in reversed(descriptors) if e['bus_ns'] <= job['time_ns']), None)
            require(epoch and epoch['pitch'] == job['pitch'] and tuple(epoch['rings']) == planes
                    and all(not job['time_ns'] < e['bus_ns'] <= pair[-1]['time_ns'] for e in descriptors),
                    'store not bound to active descriptor pair')
        layouts.add((planes, job['pitch']))
    for planes, pitch in layouts:
        independent_rows(planes, pitch)
    return len(active)


def profiles(lines, build, start, stop, *, expected_jobs=None):
    """CPU0 conversions strictly between the two stock return sites. Ignore CPU1 still records."""
    phase = 0
    pointers = Counter()
    pending = []
    pairs = 0
    index = int(build == 'C1.62')
    for line in lines:
        if stop is None and line == 'z6ii: EMU_PAUSE_AT: pausing at virtual 48000 ms' and phase == 1:
            phase = 2
        hit = transition.STOP.fullmatch(line)
        if hit and int(hit[1]) in (start, stop):
            if int(hit[1]) == start and int(hit[3]) == PATH_SITES['accepted'][index]:
                require(phase == 0, 'multiple START returns')
                phase = 1
            if int(hit[1]) == stop and int(hit[3]) == PATH_SITES['finished'][index]:
                require(phase == 1, 'unpaired STOP return')
                phase = 2
        if phase == 1 and line.startswith('LT profile 0 '):
            record, choice, preset, converted = [int(x, 16) for x in line.split()[3:]]
            require(record and (choice, preset, converted) ==
                    (1, cold.PRESETS[build]['STANDARD'], 0x84888c), 'not STANDARD')
            pointers[hex(record)] += 1
            pending.append(record)
        if phase == 1 and expected_jobs is not None and line.startswith('VF ') and ' job ' in line:
            require(len(pending) == 2 and pending[0] == pending[1], 'missing paired profile conversion')
            pending.clear()
            pairs += 1
    require(pointers and phase == 2, 'missing bounded movie conversion')
    if expected_jobs is not None:
        require(pairs == expected_jobs and not pending, 'incomplete profile coverage')
    return dict(pointers)


def compare(config, lines, baseline, master, folder=None):
    """Only BY mem's attribution buckets may change with the wider observer."""
    monitor = config['binary'] == INPUT_ELF
    journal = monitor or config['binary'] == ROW_ELF
    expected = PROFILE_ELF if journal else transition.LANE_ELF
    if monitor:
        expected = ROW_ELF
    control = transition.capture(baseline, master, lane_elf=expected)
    cfg, original, old = fidelity.envelope(baseline/'replay', baseline.with_suffix('.log'))
    require(not config.get('quit_resets') and control['host'] == 'PASS'
            and config['binary'] in (PROFILE_ELF, DUMP_ELF, ROW_ELF, INPUT_ELF) and control['binary'] == expected
            and any(s.startswith('LT ') for s in old) == journal, 'need distinct observer builds')
    for k in ('build', 'arm', 'observer', 'medium', 'case', 'initial', 'settings', 'sites', 'schedule',
              'end_at', 'bars', 'dump_w1', 'lane'):
        require(config[k] == cfg[k], 'different baseline '+k)
    for k in ('events.jsonl', 'ddc.jsonl'):
        if monitor and k == 'events.jsonl':
            rows = [json.loads(s) for s in (folder/k).read_text().splitlines()]
            control_rows = [json.loads(s) for s in (original/k).read_text().splitlines()]
            require(any(e[0] == 'owner' for e in rows) and
                    [e for e in rows if e[0] != 'owner'] == control_rows, 'changed enqueue control')
            continue
        require(config['final'][k] == cfg['final'][k], 'changed '+k)
    movies = lambda c: {k: v for k, v in c['final'].items() if k.endswith('.MOV')}
    require(movies(config) == movies(cfg), 'different movie')

    def trajectory(seq):
        for line in seq:
            if monitor and line.startswith('JR '):
                yield line
            elif journal and line.startswith(('BY mem ', 'LT ')):
                yield line
            elif line.startswith('BY mem '):
                row = line.split()
                yield row[:5]+[sum(map(int, row[5:13]))]+row[13:]
            elif line.startswith(('PX ', 'TP ', 'VF ', 'BY ', 'LN ')):
                yield line

    require(list(trajectory(lines)) == list(trajectory(old)), 'observer changed trajectory')
    return control['log_sha256']


def active_w1(writes, jobs, start, stop):
    """Window by the observed IIP/W1 time. A job may cross the START boundary."""
    active = [w for w in writes if start is not None and start <= w['time'] < stop]
    return dict(count=len(active), sources=dict(Counter(w['status'] for w in active)),
                before_start=sum(jobs[w['develop']]['time'] < start for w in active))


def pixels(folder, lines, state, directory, developer):
    blank = []
    jobs, writes, reads, nals = fidelity.traffic(lines, False, unbound=blank, long_session=True)
    require(len(writes) == state['coverage']['iip'] and len(jobs) == state['coverage']['jobs']
            and len(nals)+bool(state['avc_end']) == state['coverage']['avc_syncs'], 'traffic coverage')
    hashes = [j['hashes'][0] for j in jobs.values()]
    results = dict(raw_cycle_differences=[i+1 for i in range(256, len(hashes)) if hashes[i] != hashes[i-256]],
                   nal_count=len(nals), blank_reads=blank, evidence=[], movie=None)
    results['active_w1'] = active_w1(writes, jobs, state['start'] and state['start']['time_ns'],
                                     state['stop']['time_ns'] if state['stop'] else 48_000_000_000)
    if state['movie']:
        path, = folder.glob('*.MOV')
        report = fidelity.inspect_movie(path)
        movie = rec.media_result(report)
        timeline = fidelity.publication(report['video']['samples'], path.read_bytes(), reads, nals)
        results.update(movie=movie, pcm=rec.chunk_timing(report), sync=rec.sync_counts(lines, len(timeline)),
                       samples=timeline)
    for idx, read in reads.items():
        row = dict(sample=idx+1, read_ns=read['time'], latest=read['latest_w1'], pair=read['pair'],
                   slot=read['slot'], programmed=read['programmed'], age_ns=read['age_ns'],
                   published=idx < len(results.get('samples', [])), generation=read['generation'])
        if read['writer'] is None:
            require(idx in blank and read['generation'] is None, 'unwitnessed AVC read')
            row['source'] = 'blank_without_writer'
        else:
            w = writes[read['writer']]
            job = jobs[w['develop']]
            planes = (directory/('w1-%d.bin' % w['develop'])).read_bytes()
            n = 1920*1080
            require(len(planes) == n*3//2 and [fidelity.digest(planes[:n]), fidelity.digest(planes[n:])] == w['planes']
                    and [planes[1920*525+260+200*i] for i in range(8)] == w['taps'], 'W1 dump mismatch')
            row.update(source=w['status'], raw_candidate=job['raw'], pitch=job['pitch'], raw_ns=job['time'],
                       develop=w['develop'], w1_ns=w['time'], bytes=w['bus']['bytes'], marker=w['marker'],
                       iip_turn=w['bus']['turn'], w8_base=w['bus']['base'], stores=job['stores'])
        results['evidence'].append(row)
    if developer is not None:
        from tempfile import TemporaryDirectory
        from check_nikon_color_fidelity import cold_replay
        require(state['binary'] in (DUMP_ELF, ROW_ELF, INPUT_ELF) and state['movie'], 'need the late dump guest')
        paths = sorted(directory.glob('develop-*.bin'))
        target = ROW_FE if state['binary'] in (ROW_ELF, INPUT_ELF) else [55, 115, 130, 145, 160, 175, 190]
        require(sorted(int(p.stem[8:]) for p in paths) == target,
                'different late dump coverage')
        with TemporaryDirectory() as tmp:
            replay = cold_replay(developer, paths, directory.with_suffix('.log'), Path(tmp))
        arm = dict(observer='late', jobs=jobs, reads=reads, writes=writes,
                   log_sha256=state['log_sha256'], timeline=results['samples'])
        joined = fidelity.join_developer(arm, replay)
        coverage = fidelity.developer_coverage(arm, joined)
        candidates = {r.get('raw_candidate') for r in results['evidence'] if r['published']}
        require(candidates <= {j['raw'] for j in joined} and coverage['confirmed'] ==
                [r['sample'] for r in results['evidence'] if r['published'] and r['generation'] is not None],
                'unreplayed IDR candidate')
        results.update(developer=joined, developer_coverage=coverage)
    return results


def capture(directory, master, baseline=None, developer=None):
    config, folder, lines = fidelity.envelope(directory/'replay', directory.with_suffix('.log'))
    build, binary, schedule = (config[k] for k in ('build', 'binary', 'schedule'))
    require(binary in (PROFILE_ELF, DUMP_ELF, ROW_ELF, INPUT_ELF, transition.LANE_ELF) and config['end_at'] == 48
            and config.get('lane') and config['observer'] == 'state' and config['medium'] == 'record'
            and config['bars'] == '1' and config['dump_w1'] and schedule in (*LONG_KEYS, 'normal', 'preview'),
            'not the matched 48 s guest')
    state = transition.capture(directory, master, lane_elf=binary)
    depth = dict(config['settings'])[0x126d]
    records = lambda name: [json.loads(s) for s in (folder/(name+'.jsonl')).read_text().splitlines()]
    events, ddc = records('events'), records('ddc')
    stage = rec.classification(events, ddc)
    require(state['movie'] == (stage == 'closed') and not any(e[0] == 'dispatch2' for e in events),
            'closure or stock route mismatch')
    index = int(build == 'C1.62')
    pcs = {**PATH_SITES, 'intent': (0x103ec07c, 0x103ed7a0),
           'before_request': full.PC['request'], 'admit': full.PC['admit']}
    require(all(config['sites'][tag] == pcs[tag][index] for tag in (*EDGES, 'handler', 'selector')),
            'wrong state PC')
    edges = transition.correlate_stops(lines, ddc, config['sites'], EDGES)
    jobs, stores, iip, sync = transition.pitch_witness(lines, False)
    rows = lane.events(lines)
    bounds, commits = channels(rows, build, depth, stores)
    keys = [int(float(s[2:])*1e9) for s in state['keys'].split(',') if s.startswith('r@')]
    result = outcome(schedule, depth, stage, keys, edges, commits, jobs, stores)
    for j in jobs:
        current = next((c for c in reversed(commits) if c['bus_ns'] <= j['time_ns']), None)
        require(current and current['pitch'] == j['pitch'], 'job without current matching bus')
    by_id = {j['develop']: j for j in jobs}
    require(all(by_id[c['store']['develop']]['time_ns'] >= c['bus_ns'] for c in commits),
            'store from job predating channel commit')
    require(any(e['tag'] == 'handler' for e in state['timeline']) and
            any(e['tag'] == 'selector' and e['state']['value'] == depth for e in state['timeline']),
            'missing live HDMI')
    if state['start']:
        req = cold.exactly(events, 'request')
        require(req[2] == (0x1045ab75, 0x10459ca1)[index] and
                ['slot', 0, 5, cold.FREE] in events[:events.index(req)]
                and cold.exactly(ddc, 'before_request')[1] == req[1]
                and cold.exactly(ddc, 'admit')[2]['inhibit'] == 0, 'missing ready stock request')
        if state['stop']:
            transition.verify_recording_state(state, depth)
            cold.verify_live(ddc, build, 'late', 'state', config['settings'], req[1])
    require(bool(state['start']) == bool(sync) and (not state['movie'] or state['avc_end'])
            and (not sync or sync[0]['time_ns'] >= state['start']['time_ns'])
            and (not state['avc_end'] or (state['stop'] and
                 state['avc_end']['time_ns'] > state['stop']['time_ns'])), 'START/AVC mismatch')
    expected = None
    if schedule in LATE and state['start'] and state['stop']:
        start, stop = state['start']['time_ns'], state['stop']['time_ns']
        epochs = [dict(c, rings=staged_rings(rows, build, c)) for c in commits if c['bus_ns'] < stop]
        expected = paired_stores(jobs, stores, start, stop, epochs)
    details = pixels(folder, lines, state, directory, developer)
    if binary in (PROFILE_ELF, DUMP_ELF, ROW_ELF, INPUT_ELF) and state['start']:
        details['standard_records'] = profiles(lines, build, state['start']['time_ns'],
                                               state['stop'] and state['stop']['time_ns'], expected_jobs=expected)
    if baseline:
        details['control_sha256'] = compare(config, lines, baseline, master, folder)
    return dict(build=build, binary=binary, schedule=schedule, depth=8 if depth else 10,
                log_sha256=state['log_sha256'], host=state['host'], stage=stage, outcome=result,
                keys_ns=keys, edges_ns={e['tag']: e['time_ns'] for e in edges}, producer_ns=bounds,
                channels=commits, independent_ring_jobs=expected, coverage=state['coverage'], phases=state['phase_counts'],
                record_stores=state['record_stores'], last_job=jobs[-1],
                last_iip=iip[-1] if iip else None, last_sync=sync[-1] if sync else None, **details)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--master', type=Path, required=True)
    parser.add_argument('--baseline', type=Path)
    parser.add_argument('--developer', type=Path, help='pinned qemu-expeed qemu/ sources, late dump guest only')
    args = parser.parse_args()
    print(json.dumps(capture(args.capture, args.master, args.baseline, args.developer), indent=2))
