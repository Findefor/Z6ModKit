"""Require one completed FHD output, never credit the other resident surface."""
import argparse
from collections import Counter
import json
from pathlib import Path

import check_nikon_active as active
from check_nikon_live import avc, digest, host_status, require
from relink_nikon_single_store import EXPECTED


def phase(lines, jobs, first):
    records = [(i, s.split()) for i, s in enumerate(lines) if s.startswith('OS ')]
    all_jobs = [(g, j) for g, j in jobs.items() if j['pitch'] == 2016]
    require(all_jobs and not all_jobs[0][1]['stores'], 'missing empty startup development')
    periods = all_jobs[1:]
    require(len(records) == len(periods) > 0 and first in (0, 1), 'partial toggle')
    pair = records[0][1][3:]
    require(len(pair) == 2 and len(set(pair)) == 2 and
            all(int(y, 16) >= 0x80000000 for y in pair), 'not distinct outputs')
    for i, ((g, j), (pos, r)) in enumerate(zip(periods, records)):
        index = first ^ (i & 1)
        require(r == ['OS', str(g), str(index), *pair] and pos+1 < len(lines) and
                lines[pos+1].split() == ['VF', str(j['time']), 'store', str(g), str(index), pair[index],
                                         f'{int(pair[index], 16)+2016*1130:x}', '2016', '2014', '1130', '565'] and
                all_jobs[i][0]+1 == g and len(j['stores']) == 1 and
                j['stores'][0]['ring'] == index and j['stores'][0]['y'] == pair[index],
                'different output, repeated store or missing development')
    return pair


def verify(directory, model, iip, tape, first):
    cfg, lines, jobs, writes, banks, nals, times, epochs, movie = active.evidence(directory, EXPECTED)
    require(not any(s.startswith(('AC bind ', 'WB ')) for s in lines), 'different intervention')
    pair = phase(lines, jobs, first)
    frames = active.chain(lines, jobs, writes, banks, nals, 'single', times)
    scheduled = [s.split() for s in lines if s.startswith('AC row ')]
    classes = Counter()
    turns = []
    for frame in frames:
        r = next(r for r in reversed(scheduled) if int(r[2]) < frame['sync_ns'])
        gen = int(r[3])
        turns.append(int(r[4]))
        require(int(r[2]) > (frames[frame['sample']-2]['sync_ns'] if frame['sample'] > 1 else times['accepted']),
                'stale scheduled row')
        selected = jobs[gen]['stores'][0]['y']
        which = 'updated' if r[5] == selected else 'other' if r[5] in pair else 'foreign'
        classes[which] += 1
        if which != 'updated':
            require(frame['status'] != 'current', 'stale source credited')
    require(all(b == a+1 for a, b in zip(turns, turns[1:])), 'missing turn')
    return dict(build=cfg['build'], host=host_status(cfg), log=digest(directory.with_suffix('.log').read_bytes()),
                first=first, outputs=pair, scheduled=classes, frames=frames,
                counts=Counter(f['status'] for f in frames), movie=avc.movie(movie, nals, frames),
                proof=active.replay(directory, cfg, lines, jobs, writes, frames, 'color', model, iip, tape))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path)
    p.add_argument('--first', type=int, choices=(0, 1), required=True)
    for name in ('model', 'iip', 'tape'):
        p.add_argument('--'+name, type=Path, required=True)
    report = verify(**vars(p.parse_args()))
    print(json.dumps(report, indent=2, sort_keys=True))
    if report['host'] != 'PASS' or report['movie']['clock'] != 'PASS':
        raise SystemExit(1)
