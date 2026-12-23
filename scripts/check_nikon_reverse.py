"""Audit the stock recording path when modeled HPD is asserted after START."""

import argparse
from collections import Counter
from itertools import groupby
import json
from pathlib import Path
import re
import subprocess

import check_nikon_avc_inputs as inputs
import check_nikon_fidelity as fidelity
import check_nikon_live_color as live
import check_nikon_rec as rec
from check_nikon_cold import require
from relink_nikon_reverse import EXPECTED
from run_nikon_ddc import PATH_SITES, REC_SITES, request
from run_w8_full_movie import PC
from w8_recorded_mov import inspect_movie


TONES = {'off': ([0, 0, 0], [1, 0], '84888c'),
         'nlog': ([0, 1, 0], [0, 512], '808080'),
         'hlg': ([0, 0, 1], [0, 1024], '828284')}
KEYS = {'after_wide': 'v@20,r@35,r@38', 'reverse_long': 'v@20,r@35,r@42'}
OBSERVED = ('key', 'condition', 'result', 'intent', 'before_request', 'commit',
            'admit', 'accepted', 'handler', 'finished')
SHA = re.compile('[0-9a-f]{64}')
Y_BYTES = 1920*1080
ZERO_PLANES = [fidelity.digest(bytes(n)) for n in (Y_BYTES, Y_BYTES//2)]


def verify_keys(lines, key_times, stop):
    edges = [f'expeed6.keys: movie-record {edge} at {ns/1e9:.3f} s'
             for start in (35_000_000_000, stop)
             for edge, ns in (('down', start), ('up', start+100_000_000))]
    require([s for s in lines if s.startswith('expeed6.keys: movie-record ')] == edges
            and len(key_times) == 2 and all(t <= observed < t+100_000_000
                                          for t, observed in zip((35_000_000_000, stop), key_times)),
            'wrong REC key window')


def cache_path(active, post, dest, tone):
    snapshot, restricted, _ = TONES[tone]
    require(active and post and dest and all(c['dest'] == dest and c['source'] == active[0]['source']
                                            and c['mode'] == 0 and not c['words'][42]
                                            for c in active+post), 'different cache record')
    off = ([1, 0, 0], [1, 0], [0, 0, 0])
    waiting = (snapshot, [1, 0], [1, *snapshot[1:]])
    applied = (snapshot, restricted, waiting[2])
    def signature(state):
        return state['snapshot_tone'], state['pair'], state['words'][11:14]

    signatures = list(map(signature, post))
    expected = [off, applied] if tone == 'off' else [off, waiting, applied]
    require(all(signature(state) == off for state in active) and
            [state for state, _ in groupby(signatures)] == expected,
            'cache or snapshot changed before STOP or lacks ordered post-STOP commit')
    return signatures.index(applied), next(i for i, state in enumerate(signatures) if state[0] == snapshot)


def transition(cfg, lines, trace, pointer, tone):
    index = int(cfg['build'] == 'C1.62')
    fixed_sites = {**REC_SITES, **PATH_SITES}
    require(all(cfg['sites'][t] == fixed_sites[t][index] for t in OBSERVED if t in fixed_sites)
            and cfg['sites']['intent'] == (0x103ec07c, 0x103ed7a0)[index], 'wrong REC observer sites')
    handler, = [i for i, r in enumerate(trace) if r[0] == 'handler']
    fidelity.cold.verify_transport(trace[:handler+1])
    decisions = rec.decisions(trace, False)
    require(len(decisions) == 1, 'expected one REC start condition')
    decision = decisions[0]
    dest = decision['cache'][0]
    require(decision == dict(cache=[dest, 1, 0], scalar=1, gate=[0, 0, 0], inhibit=0,
                             live=[1, 0, 0, 0, 0]), 'not an effective Off START')
    require([v for k, v, _ in trace if k == 'before_request'] == [pointer]
            and [(v, s['inhibit']) for k, v, s in trace if k == 'admit'] == [(dest, 0)],
            'request/admission detached from checked cache')
    timeline = live.correlate_stops(lines, trace, cfg['sites'], OBSERVED)
    first = next(i for i, r in enumerate(timeline) if r['tag'] == 'key')
    tail = timeline[first:]
    require([r['tag'] for r in tail if r['tag'] != 'commit'] ==
            'key condition result intent before_request admit accepted handler key finished'.split(),
            'different native START/HPD/STOP sequence')
    stop = int(KEYS[cfg['schedule']].rsplit('@', 1)[1])*10**9
    keys = [r['time_ns'] for r in tail if r['tag'] == 'key']
    verify_keys(lines, keys, stop)
    times = {r['tag']: r['time_ns'] for r in tail if r['tag'] not in ('key', 'commit')}
    require(keys[0] < times['accepted'] < 36_000_000_000 < times['handler'] < keys[1] < times['finished'],
            'REC was not already active at plug')
    active = [r for r in tail if r['time_ns'] <= times['finished']]
    require(all(r['state']['snapshot_tone'] == [1, 0, 0]
                and r['state']['sink'] == int(r['time_ns'] >= times['handler']) for r in active),
            'changed live snapshot during recording')
    commits = [r for r in active if r['tag'] == 'commit']
    require(commits and all(r['time_ns'] < times['admit'] for r in commits), 'different active cache epoch')
    post = [r for r in tail if r['tag'] == 'commit' and r['time_ns'] > times['finished']]
    require(all(r['state']['sink'] == 1 for r in post), 'HPD lost before post-STOP cache commit')
    cache, snapshot = cache_path([r['state'] for r in commits], [r['state'] for r in post], dest, tone)
    times.update(first_key=keys[0], stop_key=keys[1],
                 post_stop_snapshot=post[snapshot]['time_ns'], post_stop_cache=post[cache]['time_ns'])
    return times


def inspect_developer(directory, folder, cfg, jobs, writes, times):
    with (folder/'flash.img').open('rb') as flash:
        flash.seek(0x20000)
        size = fidelity.cold.graph.Graph(fidelity.cold.graph.ROOT).nodes['claim.nikon-ddc']['runs'][cfg['build']]['size']
        image = flash.read(size)
    require(fidelity.digest(image) == cfg['master'], 'wrong embedded master')
    require({p.name for p in directory.glob('regs-*.bin')} == {f"regs-{j['raw']}.bin" for j in jobs.values()},
            'incomplete or extra developer registers')
    for job in jobs.values():
        regs = (directory/f"regs-{job['raw']}.bin").read_bytes()
        require(len(regs) == live.color.COLD_REGS and fidelity.digest(regs) == job['registers']
                and job['pitch'] == 2016, 'changed developer mode or register dump')
        live.rom_match(image, cfg['build'], 'off', regs)
    require(max(j['time'] for j in jobs.values()) < times['post_stop_snapshot'],
            'developer observed beyond the bounded pre-transition epoch')
    require(writes[0]['develop'] == 3 and writes[0]['raw_candidate'] == 1,
            'different initial W1 observation horizon')
    expected = {f"w1-{w['develop']}.bin" for w in writes[1:]}
    require({p.name for p in directory.glob('w1-*.bin')} == expected, 'missing or orphan W1 plane dump')
    for w in writes[1:]:
        frame = (directory/f"w1-{w['develop']}.bin").read_bytes()
        require(len(frame) == Y_BYTES*3//2 and w['planes'] == [fidelity.digest(frame[:Y_BYTES]),
                                                             fidelity.digest(frame[Y_BYTES:])]
                and w['taps'] == [frame[1920*525+260+200*i] for i in range(8)], 'different W1 planes')
    return dict(total=len(jobs), pitch=2016, rgb_windows='off', first_ns=next(iter(jobs.values()))['time'],
                last_ns=max(j['time'] for j in jobs.values()), w1=len(writes), verified_w1_dumps=len(expected),
                w1_scope=dict(Counter(w['status'] for w in writes)),
                during_recording=sum(times['accepted'] <= j['time'] < times['finished'] for j in jobs.values()),
                after_handler_before_stop=sum(times['handler'] <= j['time'] < times['finished'] for j in jobs.values()))


def bind_input(writes, pair, planes, when):
    """Never infer source from latest profile or matching address alone."""
    address = inputs.spans(pair)
    overlaps = [w for w in writes if w['time'] < when and inputs.overlaps(address, inputs.spans(w['pair']))]
    require(not any(w['time'] == when and inputs.overlaps(address, inputs.spans(w['pair'])) for w in writes),
            'ambiguous W1/AVC order')
    if not overlaps:
        return dict(generation=None, writer=None, scope='blank_no_observed_w1' if planes == ZERO_PLANES else
                    'nonzero_no_observed_w1', rgb_windows=None)
    writer = overlaps[-1]
    require(writer['pair'] == pair and writer['planes'] == planes, 'later W1 overlap or different plane bytes')
    matched = writer['status'] == 'matched_scope' and writer['develop'] != 3
    return dict(generation=writer['marker'] if matched else None, writer=writer['develop'],
                scope=writer['status'] if writer['develop'] != 3 else 'initial_w1_no_dump',
                rgb_windows='off' if matched else None, source_w1_ns=writer['time'])


def encoder(directory, lines, build, events, writes):
    observed = [s.split() for s in lines if re.match(r'^(TP \d+ sync |VF \d+ nal |PX \d+ read )', s)]
    nals = [(int(r[1]), r[6]) for r in observed if r[:1] == ['VF'] and len(r) == 7]
    other = [(int(row[1]), tuple(fidelity.plane_ranges(*row[5:7], *map(int, row[7:]))))
             for line in lines if line.startswith('PX ') and (row := line.split())[2] == 'path' and row[4] != '1']
    banks, end = inputs.batches(lines, build, events, nals, True)
    reads = {}
    cursor = 0
    for i, (ns, digest) in enumerate(nals):
        tick = observed[cursor]
        cursor += 1
        head = i % 15 == 0
        require(len(tick) == 7 and tick[:5] == ['TP', str(ns), 'sync', str(i), '0']
                and int(tick[6]) & 4095 == 15 and SHA.fullmatch(digest), 'wrong stock picture sync')
        if head:
            tap = observed[cursor]
            cursor += 1
            active = banks[i//3][i % 3]
            require(len(tap) == 11 and tap[:9] == ['PX', str(ns//10**6), 'read', str(i),
                    str(active['slot']), *active['pair'], '0', '0'] and all(SHA.fullmatch(p) for p in tap[9:]),
                    'AVC load does not match the programmed Y/C pair')
            require(not any(ms <= ns//10**6 and inputs.overlaps(area, inputs.spans(active['pair']))
                            for ms, area in other), 'other observed window overlaps AVC input')
            reads[i] = dict(sample=i+1, time=ns, pair=active['pair'], planes=tap[9:],
                            **bind_input(writes, list(active['pair']), tap[9:], ns))
        require(observed[cursor] == ['VF', str(ns), 'nal', str(i), '15', str(int(head)), digest],
                'AVC NAL missing or out of order')
        cursor += 1
    require(len(observed) == cursor+1 and len(observed[cursor]) == 7 and observed[cursor][:6] ==
            ['TP', str(end), 'sync', str(len(nals)), '1', '0'], 'missing or ambiguous terminal sync')
    # DI measures one resident pair per sync. Unlike PX read it is not evidence
    # that the stock model used that pair as a new encoded picture.
    history = inputs.histories(writes, {pair['pair'] for bank in banks for pair in bank})
    diagnostic = []
    for i, (ns, _) in enumerate(nals):
        pick = banks[i//3][i % 3]
        pair = pick['pair']
        positions = [None]*6
        positions[i % 6] = dict(pick, **inputs.surface(pair, history[pair], writes, ns))
        diagnostic.append(dict(positions=positions, kind='diagnostic_tap'))
    inputs.diagnostic(directory, lines, nals, diagnostic, writes, True)
    for i, read in reads.items():
        data = (directory/f'input-{i}.bin').read_bytes()
        require(read['planes'] == [fidelity.digest(data[:Y_BYTES]), fidelity.digest(data[Y_BYTES:])],
                'diagnostic planes disagree with stock IDR load')
    return reads, nals, end, dict(Counter(f['diagnostic_binding'] for f in diagnostic))


def close_times(lines, build, end):
    index = int(build == 'C1.62')
    tags = ('fs_close', 'switch', 'moov', 'join', 'joined', 'close')
    sites = {str(PC[tag][index]): tag for tag in tags}
    times = {}
    for line in lines:
        row = line.split()
        if row[:1] == ['TP'] and row[2:4] == ['stop', '1'] and row[5:] == ['0'] and int(row[1]) > end:
            tag = sites.get(row[4])
            if tag and tag not in times:
                times[tag] = int(row[1])
    require(tuple(times) == tags and list(times.values()) == sorted(times.values()), 'missing timely file closure')
    return times


def arm(directory, tone, schedule):
    log = directory.with_suffix('.log')
    cfg, folder, lines = fidelity.envelope(directory/'replay', log)
    require(cfg['binary'] == EXPECTED and cfg['observer'] == 'rec' and cfg['arm'] == 'late'
            and cfg['medium'] == cfg['case'] == 'record' and cfg['end_at'] == 48
            and cfg['bars'] == '1' and cfg['dump_w1'] and cfg['schedule'] == schedule
            and cfg['settings'] == list(map(list, request(1, 10, tone))), 'not a pinned reverse-HPD arm')
    events, ddc = [list(map(json.loads, (folder/(name+'.jsonl')).read_text().splitlines()))
                   for name in ('events', 'ddc')]
    run = json.loads((folder/'run.json').read_text())
    require(run['events'] == events and run['keys'] == KEYS[schedule]
            and [s for s in lines if s.startswith('LAB-HPD ')] == ['LAB-HPD 1 36000'], 'different key or HPD schedule')
    require(not any(row[0] == 'probe_error' for row in ddc), 'incomplete DDC probe')
    require(not any(line.startswith(('PR ', 'BR ')) for line in lines), 'substituted diagnostic pixels')
    pointer = fidelity.cold.verify_flow(events, cfg['build'])
    times = transition(cfg, lines, ddc, pointer, tone)
    finished = f'TP {times["finished"]} stop 0 {cfg["sites"]["finished"]} 0'
    i = lines.index(finished)
    probes = [[s.split()[-1] for s in part if s.startswith('LT profile 0 ')] for part in (lines[:i], lines[i:])]
    require(set(probes[0]) == {TONES['off'][2]} and TONES[tone][2] in probes[1]
            and set(probes[1]) <= {TONES['off'][2], TONES[tone][2]}, 'different CPU0 conversion history')

    scene = (folder.parent/'scene.bin').read_bytes()
    require(fidelity.digest(scene) == cfg['initial']['../scene.bin'], 'wrong initial scene')
    upstream = [s for s in lines if not re.match(r'^(TP \d+ sync |VF \d+ nal |PX \d+ read )', s)]
    jobs, writes, _, _ = fidelity.traffic(upstream, False, long_session=True)
    developer = inspect_developer(directory, folder, cfg, jobs, writes, times)
    reads, nals, end, diagnostic = encoder(directory, lines, cfg['build'], events, writes)
    require(times['accepted'] < nals[0][0] < times['handler'] < times['finished'] < end,
            'missing continuous encoder timing through modeled HPD')
    movie = folder/'DSC_0001.MOV'
    fidelity.cold.check_card(folder/'card.img', movie)
    report = inspect_movie(movie)
    timeline = fidelity.publication(report['video']['samples'], movie.read_bytes(), reads, nals)
    media = rec.media_result(report)
    declared = 60 if schedule == 'after_wide' else 180
    require(len(nals) == len(timeline) == media['coded'] == declared, 'incomplete publication')
    times.update(first_sync=nals[0][0], last_sync=nals[-1][0], end=end)
    times.update(close_times(lines, cfg['build'], end))
    require(times['close'] < times['post_stop_snapshot'], 'override became effective before file closure')
    return cfg, dict(tone=tone, schedule=schedule, publication='PASS',
                     host='FAIL' if cfg['quit_resets'] else 'PASS', times=times, media=media,
                     developer=developer, idr=list(reads.values()), diagnostic_taps=diagnostic, p_skip=report['video']['p_skip_count'],
                     log_sha256=fidelity.digest(log.read_bytes()))


def compare(arms, hold):
    base, *_ = arms[0]
    inputs_to_match = ('master', 'binary', 'lane', 'sites', 'observer', 'arm', 'medium')
    for config, _ in [*arms[1:], *([hold] if hold else [])]:
        require(all(config[k] == base[k] for k in inputs_to_match)
                and {k: v for k, v in config['initial'].items() if k != 'flash.img'} ==
                {k: v for k, v in base['initial'].items() if k != 'flash.img'}, 'mixed build or initial inputs')
    result = dict(build=base['build'], measurement='PASS', short=[report for _, report in arms])
    if hold:
        scfg, short = arms[1]
        hcfg, long = hold
        fields = ('accepted', 'handler', 'first_sync')
        require(scfg['initial'] == hcfg['initial']
                and all(short['times'][k] == long['times'][k] for k in fields)
                and short['idr'] == long['idr'][:len(short['idr'])]
                and short['times']['post_stop_cache'] < long['times']['finished'] < long['times']['post_stop_cache'],
                'long control did not preserve the pre-STOP path')
        result['long_nlog'] = long
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for tone in TONES:
        parser.add_argument(tone, type=Path, help=f'{tone} short arm capture and sibling .log')
    parser.add_argument('--long-nlog', type=Path, help='optional STOP=42 N-Log timing control')
    args = parser.parse_args()
    try:
        arms = [arm(getattr(args, tone), tone, 'after_wide') for tone in TONES]
        long = arm(args.long_nlog, 'nlog', 'reverse_long') if args.long_nlog else None
        result = compare(arms, long)
    except (AssertionError, KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(2, f'Reverse-HPD observation not established: {error}\n')
    print(json.dumps(result, indent=2, sort_keys=True))
    return int(any(report['host'] != 'PASS' or report['media']['status'] != 'PASS'
                   for _, report in [*arms, *([long] if long else [])]))


if __name__ == '__main__':
    raise SystemExit(main())
