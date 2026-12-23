"""Initial AVC arm phase vs actual FE age. Never substitute pipeline age for input age."""
import argparse
from bisect import bisect_right
from collections import Counter
import json
from pathlib import Path

import check_nikon_active as active
import check_nikon_handoff as bound
from check_nikon_live import avc, coverage, digest, host_status, require
from relink_nikon_phase import HASH


def spread(values):
    return [min(values), max(values)]


def timing(lines, jobs, frames, phase_ms):
    arms = [r for s in lines if s.startswith('TP ') and (r := s.split())[2:4] == ['arm', '1088']
            and int(r[4]) & 1]
    require(len(arms) == 1 and phase_ms in (-2, 0, 2), 'initial phase intervention')
    markers = [s for s in lines if s.startswith('PX ') and s.split()[2] == 'phase']
    armed = int(arms[0][1])
    require(markers == ([f'PX {armed//1000000} phase {phase_ms}'] if phase_ms else []), 'phase marker')
    raw = [j['time'] for j in jobs.values()]
    iip = [int(s.split()[1]) for s in lines if s.startswith('TP ') and s.split()[2] == 'iip']
    rows = []
    for f in frames:
        ns = f['sync_ns']
        turn = bisect_right(iip, ns)-1
        require(turn >= 0 and iip[turn] < ns, 'no preceding IIP')
        t = iip[turn]
        fe = bisect_right(raw, t)
        require(0 < fe < len(raw) and raw[fe-1] < t < raw[fe], 'missing RAW boundary')
        if rows:
            require(fe == rows[-1][0]+1 and turn == rows[-1][1]+1 and
                    ns-rows[-1][2] in active.PERIOD, 'lost frame or changed cadence')
        if f['status'] == 'current':
            require((f['source_fe'], f['w1_ns'], f['raw_ns']) == (fe, t, raw[fe-1]) and
                    f['newer_raw_at_sync'] == bisect_right(raw, ns)-fe, 'inconsistent current frame')
        rows.append((fe, turn, ns, t-raw[fe-1], ns-t, raw[fe]-ns, ns-raw[fe-1]))
    current = [f for f in frames if f['status'] == 'current']
    return dict(arm_ns=armed, first_fe=rows[0][0], last_fe=rows[-1][0],
                fe_to_iip_ns=spread([r[3] for r in rows]), iip_to_sync_ns=spread([r[4] for r in rows]),
                slack_to_next_raw_ns=spread([r[5] for r in rows]), pipeline_age_ns=spread([r[6] for r in rows]),
                pipeline_newest=sum(r[5] > 0 for r in rows), current=len(current),
                current_and_newest=sum(not f['newer_raw_at_sync'] for f in current), total=len(rows))


def verify(directory, model, iip, tape, mode, phase_ms):
    original = active.EXPECTED if mode == 'color' else bound.EXPECTED
    binary = HASH[mode] if phase_ms else original
    cfg, lines, jobs, writes, banks, nals, times, epochs, movie = active.evidence(
        directory, binary, phase_ms=phase_ms)
    require(not any(s.startswith('WB ') or mode == 'color' and s.startswith('AC bind ') for s in lines),
            'foreign intervention')
    by_gen = bound.bindings(lines, banks, nals) if mode == 'handoff' else None
    frames = active.chain(lines, jobs, writes, banks, nals, mode, times, by_gen)
    report = dict(build=cfg['build'], host=host_status(cfg), phase_ms=phase_ms, mode=mode,
                  log=digest(directory.with_suffix('.log').read_bytes()), frames=frames,
                  counts=Counter(f['status'] for f in frames), movie=avc.movie(movie, nals, frames),
                  timing=timing(lines, jobs, frames, phase_ms))
    if by_gen is not None:
        active.continuity(frames)
        bound.check_pairs(by_gen, frames)
        report.update(freshness=active.age_gate(frames), fixed=active.fixed_age_gate(frames),
                      coverage=coverage(lines, times, frames), alignment=bound.alignment(frames))
    report['proof'] = active.replay(directory, cfg, lines, jobs, writes, frames, mode, model, iip, tape)
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path)
    for name in ('model', 'iip', 'tape'):
        p.add_argument('--'+name, type=Path, required=True)
    p.add_argument('--mode', choices=tuple(HASH), required=True)
    p.add_argument('--phase-ms', type=int, choices=(-2, 0, 2), required=True)
    report = verify(**vars(p.parse_args()))
    print(json.dumps(report, indent=2, sort_keys=True))
    if report['host'] != 'PASS' or report['movie']['clock'] != 'PASS':
        raise SystemExit(1)
