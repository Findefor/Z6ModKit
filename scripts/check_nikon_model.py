"""Check command latch separately from latest-published control and actual W1 traffic."""
import argparse
from bisect import bisect_left
from collections import Counter
import json
from pathlib import Path

import check_nikon_active as active
import check_nikon_ledger as ledger
from check_nikon_live import avc, digest, host_status, require
from relink_nikon_model import EARLY_HASH, EXPECTED, GROUP_HASH, RUN_HASH, Y_HASH


def alignment(rows):
    """Use every measured target. Unavailable predecessors are not successes."""
    return dict(y_now=sum(r['y'] == r['target'] for r in rows),
                y_lag3=sum(a['y'] == b['target'] for a, b in zip(rows, rows[3:])),
                y_published=sum(r['latest'] == r['target'] for r in rows),
                overwritten=sum(r['latest'] != r['y'] for r in rows),
                w8_changed=sum(r['w8'] != r['published_w8'] for r in rows),
                w8_foreign=sum(not r['stored'] for r in rows),
                both=sum(r['stored'] and r['y'] == r['target'] for r in rows))


def queue_order(rows, frames, banks, takes):
    """Test chronological Y assignment, not a way to choose the next address."""
    times = sorted(takes)
    start = times.index(rows[0]['time'])-2
    require(start >= 0, 'missing initial pair of queue turns')
    ticks = times[start:times.index(rows[-1]['time'])+1]
    require([takes[t]['turn'] for t in ticks] == list(range(rows[0]['turn']-2, rows[-1]['turn']+1)),
            'interrupted queue observation')
    window = {takes[t]['turn']: (t, takes[t]['W1']['value']) for t in ticks if takes[t]['W1']}
    counts = Counter()
    for i, (row, frame) in enumerate(zip(rows, frames)):
        ordinal = banks[i//3][i%3]['enqueue']
        turn = rows[0]['turn']-2+ordinal-1
        require(turn in window and turn <= row['turn'], 'missing or future queue turn')
        time, word = window[turn]
        require(time <= row['time'] < frame['sync_ns'], 'not available before sync')
        source = word == row['target']
        actual = source and frame.get('w1_ns') == time
        counts['address'] += source
        counts['written_and_read'] += actual
        counts['with_post_start_store'] += actual and frame['status'] in ('current', 'older')
        row.update(ordinal=ordinal, expected_turn=turn, at_expected_turn=source, same_write=actual)
    return counts


def verify(directory, model, iip, tape, w1=False, running=False, group=None, prepare=None):
    require(sum((w1, running, bool(group), bool(prepare))) <= 1, 'ambiguous latch')
    latch = 'running' if running else 'w1' if w1 else True
    binary = RUN_HASH if running else Y_HASH if w1 else EXPECTED
    if group or prepare:
        latch, expected = ('group', GROUP_HASH) if group else ('prepare', EARLY_HASH)
        binary = ledger.LAUNCHER
        elf, plugin = group or prepare
        observer = ledger.BOOT_PLUGIN if prepare else ledger.PLUGIN
        require(digest(elf.read_bytes()) == expected and digest(plugin.read_bytes()) == observer,
                'wrong group ELF or observer')
    cfg, lines, jobs, writes, banks, nals, times, epochs, movie = active.evidence(
        directory, binary, latch=latch)
    require(not any(s.startswith(('AC bind ', 'WB ')) for s in lines), 'different intervention')
    frames = active.chain(lines, jobs, writes, banks, nals, 'color', times)
    takes = active.programmed_rows(lines, latch=latch)
    ticks = sorted(takes)
    gen = {int(r[2]): int(r[3]) for s in lines if s.startswith('AC row ') and (r := s.split())}
    rows = []
    for frame in frames:
        t = ticks[bisect_left(ticks, frame['sync_ns'])-1]
        a = takes[t]
        w8 = a['W8']['value']
        rows.append(dict(time=t, turn=a['turn'], row=a['row'], y=a['W1']['value'], w8=w8,
                         target=int(frame['programmed'][0], 16), latest=a['published_y']['value'],
                         published_w8=a['published_w8']['value'],
                         stored=w8 in [int(s['y'], 16) for s in jobs[gen[t]]['stores']]))
    require(all(b['turn'] == a['turn']+1 for a, b in zip(rows, rows[1:])), 'turn discontinuity')
    owners = ordered = None
    if group or prepare:
        events = [json.loads(s) for s in (movie.parent/'events.jsonl').read_text().splitlines()]
        owners = ledger.join(lines, cfg['build'], events, jobs, frames, banks, takes)
        ordered = ledger.join(lines, cfg['build'], events, jobs, frames, banks, takes, submission_order=True)
    queue = queue_order(rows, frames, banks, takes)
    if ordered:
        require(all(r['expected_turn'] == o['turn'] and r['ordinal'] == o['target'] and
                    (not o['same'] or r['at_expected_turn']) for r, o in zip(rows, ordered)),
                'address and queue owner disagree')
    return dict(build=cfg['build'], host=host_status(cfg), log=digest(directory.with_suffix('.log').read_bytes()),
                owners=owners, ordered=ordered,
                records=rows, alignment=alignment(rows), frames=frames,
                queue=queue,
                counts=Counter(f['status'] for f in frames), movie=avc.movie(movie, nals, frames),
                proof=active.replay(directory, cfg, lines, jobs, writes, frames, 'color', model, iip, tape))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path)
    p.add_argument('--prepare', nargs=2, type=Path, metavar=('ELF', 'PLUGIN'), help='earlier CMD gate')
    p.add_argument('--group', nargs=2, type=Path, metavar=('ELF', 'PLUGIN'), help='gated bank with ledger')
    p.add_argument('--running', action='store_true', help='use the W1 latch only between AVC enable and end')
    p.add_argument('--w1', action='store_true', help='latch only W1; all other windows stay live')
    for name in ('model', 'iip', 'tape'):
        p.add_argument('--'+name, type=Path, required=True)
    report = verify(**vars(p.parse_args()))
    print(json.dumps(report, indent=2, sort_keys=True))
    if report['host'] != 'PASS' or report['movie']['clock'] != 'PASS':
        raise SystemExit(1)
