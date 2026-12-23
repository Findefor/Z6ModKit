"""Confirm each scheduled read consumes its already-programmed pair, including the tail."""
import argparse
import json
from pathlib import Path

import check_nikon_active as active
from check_nikon_live import avc, coverage, digest, host_status, require
from relink_nikon_handoff import EXPECTED


def bindings(lines, banks, nals):
    result = {}
    positions = active.program_positions(lines)
    reads = 0
    for j, line in enumerate(lines):
        if line.startswith('AC load '):
            reads += 1
        if not line.startswith('AC bind '):
            continue
        _, _, stamp, gen, ix, slot, original, y, c = line.split()
        i, t, d = int(ix), int(stamp), int(gen)
        require(i == reads == len(result) and i < len(nals) and d not in result,
                'missing, repeated or out-of-order bind')
        bank = banks[i//3][i%3]
        require(j and lines[j-1].startswith('AC row '+stamp+' '+gen+' ') and
                lines[j-1].split()[-1] == original and int(slot) == bank['slot'] and
                (y, c) == bank['pair'] and active.programmed_before(positions, bank, j) and
                max(bank['program_ns']) < t < nals[i][0] and
                (not i or t > nals[i-1][0]), 'not bound to this live programmed bank')
        result[d] = (t, original, [y, c])
    require(len(result) == len(nals), 'missing handoff')
    return result


def check_pairs(by_gen, frames):
    require(len(by_gen) == len(frames), "incomplete handoff")
    for d, f in zip(by_gen, frames):
        ns, y, pair = by_gen[d]
        require(f['develop'] == d and ns == f['w1_ns'] and pair == f['pair'] == f['programmed'],
                'W1 did not reach the originally programmed AVC pair')
        f['original_y'] = y


def alignment(frames):
    """Falsify a constant nonnegative lag within one eight-row IIP cycle.

    Use the same target ordinals (8..N) for all lags. Even an address
    match is only a necessary condition, not proof of available pixels.
    """
    require(len(frames) >= 8, 'less than one full row cycle')
    def unmodified(f):
        return f['original_w8'] == f['w8']
    hits = []
    for lag in range(8):
        pairs = [(frames[i-lag], frames[i]) for i in range(7, len(frames))]
        matches = [a for a, b in pairs if a['original_y'] == b['programmed'][0]]
        hits.append(dict(lag=lag, y=len(matches), both=sum(map(unmodified, matches))))
    return dict(eligible=len(frames)-7, hits=hits,
                unchanged=sum(unmodified(f) and f['original_y'] == f['pair'][0] for f in frames),
                w8_changed=sum(not unmodified(f) for f in frames),
                w1_changed=sum(f['original_y'] != f['pair'][0] for f in frames))


def verify(directory, model, iip, tape):
    cfg, lines, jobs, writes, banks, nals, times, epochs, movie = active.evidence(directory, EXPECTED)
    require(not any(s.startswith('WB ') for s in lines), 'word extension present')
    by_gen = bindings(lines, banks, nals)
    frames = active.chain(lines, jobs, writes, banks, nals, 'handoff', times, by_gen)
    active.continuity(frames)
    check_pairs(by_gen, frames)
    video = avc.movie(movie, nals, frames)
    proof = active.replay(directory, cfg, lines, jobs, writes, frames, 'handoff', model, iip, tape)
    return dict(build=cfg['build'], host=host_status(cfg), mode='handoff', times=times, epochs=epochs,
                log=digest(directory.with_suffix('.log').read_bytes()), frames=frames,
                alignment=alignment(frames), single_period=active.fixed_age_gate(frames),
                freshness=active.age_gate(frames),
                movie=video, coverage=coverage(lines, times, frames), proof=proof)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path)
    p.add_argument('--model', type=Path, required=True)
    p.add_argument('--iip', type=Path, required=True)
    p.add_argument('--tape', type=Path, required=True)
    report = verify(**vars(p.parse_args()))
    print(json.dumps(report, indent=2, sort_keys=True))
    if report['host'] != 'PASS' or report['movie']['clock'] != 'PASS':
        raise SystemExit(1)
