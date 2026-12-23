"""Both live cycles in one cold guest; no concatenation or clock reset."""
import argparse
import json
from pathlib import Path
from unittest.mock import patch

from check_nikon_live import (EXPECTED, KEYS, avc, digest, fidelity, late, live,
                              pre, prove, queue, require, coverage, host_status, clock_evidence)


def admissions(trace, decisions):
    require([x['live'] for x in decisions] == [[0, 1, 0, 0, 0]] + [[1, 0, 0, 0, 0]]*2 and
            [(v, s['inhibit']) for k, v, s in trace if k == 'admit'] ==
            [(x['cache'][0], 0) for x in decisions[1:]], 'live decision or inhibited admission')


def decision(lines, trace, cfg, requests):
    require(not any(r[0] == 'probe_error' for r in trace)
            and [r[2]['report'] for r in trace if r[0] == 'handler'] == [[1, 18], [0, 18]], 'transport')
    late.cold.verify_transport(trace[:next(i for i, r in enumerate(trace) if r[0] == 'handler')+1])
    decisions = late.rec.decisions(trace, False)
    require([(r['gate'], r['cache'][1:], r['scalar'], r['inhibit']) for r in decisions] ==
            [([1, 1, 0], [0, 512], 0, 0)] + [([0, 0, 0], [1, 0], 1, 0)]*2, 'admission')
    admissions(trace, decisions)
    require([v for k, v, s in trace if k == 'before_request'] == requests,
            'wrong request/cache')
    tags = 'key condition result handler intent before_request admit accepted finished'.split()
    times = live.correlate_stops(lines, trace, cfg['sites'], tags)
    required = 'handler key condition result handler'.split() + 2*(
        'key condition result intent before_request admit accepted key finished'.split())
    require([r['tag'] for r in times] == required, 'unexpected decision path')
    with patch.dict(pre.KEYS, KEYS):
        pre.key_windows('live_twice', lines, [r['time_ns'] for r in times if r['tag'] == 'key'])
    require(all(r['state']['snapshot_tone'] == [1, 0, 0] for r in times[5:]), 'not Off')
    pre.cache_commits([s for k, v, s in trace[next(i for i, r in enumerate(trace) if r[0] == 'key'):
                       next(i for i, r in enumerate(trace) if r[0] == 'intent')] if k == 'commit'], decisions)
    return [{r['tag']: r['time_ns'] for r in times[i:i+9] if r['tag'] != 'key'} for i in (5, 14)]


def verify(directory, model, iip):
    cfg, folder, lines = fidelity.envelope(directory/'replay', directory.with_suffix('.log'))
    run = json.loads((folder/'run.json').read_text())
    require(cfg['binary'] == EXPECTED and cfg['observer'] == 'rec' and cfg['end_at'] == 56
            and cfg['arm'] == 'late' and cfg['lane'] == cfg['build'].replace('C1.', '1')
            and cfg['settings'] == list(map(list, live.request(1, 10, 'nlog')))
            and cfg['bars'] == '1' and cfg['medium'] == 'record' and cfg['dump_w1']
            and cfg['schedule'] == 'live_twice' and run['keys'] == KEYS['live_twice']
            and [s for s in lines if s.startswith('LAB-HPD ')] == ['LAB-HPD 1 22000', 'LAB-HPD 0 36000']
            and [x[0] for x in run['files']] == ['DSC_0001.MOV', 'DSC_0002.MOV'], 'wrong guest')
    clock = clock_evidence(lines, cfg['end_at'])
    events, trace = [[json.loads(s) for s in (folder/(name+'.jsonl')).read_text().splitlines()]
                     for name in ('events', 'ddc')]
    require(events == run['events'], 'changed events')
    split = next(i for i, r in enumerate(events) if r[0] == 'space' and 0 < r[2] < late.cold.FREE)
    chunks = [events[:split], events[split:]]
    requests = [late.cold.verify_flow(chunks[0], cfg['build']),
                late.cold.verify_flow(chunks[1], cfg['build'], free=events[split][2])]
    times = decision(lines, trace, cfg, requests)
    split = lines.index('expeed6.keys: movie-record down at 46.000 s')
    stages, movies = {}, []
    skipped = 0
    for i, (part, events, span, expected) in enumerate(zip(
            [lines[:split], lines[split:]], chunks, times, [60, 30])):
        fresh, takes, nals = queue(part, span['intent'], expected, skipped=skipped)
        require(span['accepted'] < takes[0]['raw_ns'] and not stages.keys() & fresh.keys(),
                'pre-START or reused generation')
        stages.update(fresh)
        skipped += len(fresh)-len(takes)
        banks, end = avc.inputs.batches(part, cfg['build'], events, nals, True)
        require(nals[0][0] < span['finished'] < end, 'wrong drain window')
        movie = folder/f'DSC_{i+1:04d}.MOV'
        late.cold.check_card(folder/'card.img', movie, ordinal=i+1)
        media = avc.movie(movie, nals, takes)
        movies.append(dict(times=span, frames=takes, movie=media, banks=len(banks), end=end,
                           coverage=coverage(part, span, takes),
                           unused=[g for g in fresh if not takes[0]['source_fe'] <= g <= takes[-1]['source_fe']]))
    require(movies[0]['end'] < times[1]['intent'] and
            len({f['diagnostic_sha256'] for m in movies for f in m['frames']}) == 90, 'overlap or repeat')
    commits = live.correlate_stops(lines, trace, cfg['sites'], ['commit'])
    snapshot = next(r['time_ns'] for r in commits if 36e9 < r['time_ns'] < 39e9
                    and r['state']['snapshot_tone'] == [1, 0, 0])
    epochs = pre.profiles(directory, folder, cfg, lines, dict(times[0], snapshot=snapshot))
    proof = prove(directory, cfg, lines, stages, model, iip)
    report = dict(build=cfg['build'], host=host_status(cfg), timing=clock, movies=movies,
                  epochs=epochs, proof=proof, log=digest(directory.with_suffix('.log').read_bytes()))
    for name in ('quit_resets', 'qmp_barriers', 'qemu_exit'):
        if name in cfg:
            report[name] = cfg[name]
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--iip', type=Path, required=True)
    args = parser.parse_args()
    result = verify(args.directory, args.model, args.iip)
    print(json.dumps(result, indent=2, sort_keys=True))
    if result['host'] != 'PASS' or any(m['movie']['clock'] != 'PASS' for m in result['movies']):
        raise SystemExit(1)
