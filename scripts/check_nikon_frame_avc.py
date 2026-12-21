"""Lossless host counterfactual from RAM snapshots, not a replacement EXPEED encoder."""
import argparse
from fractions import Fraction
import json
from pathlib import Path

import numpy as np

import check_nikon_avc_inputs as inputs
from check_nikon_cold import require
import check_nikon_fidelity as fidelity
import check_nikon_late_rec as late
import check_nikon_lineage as lineage
from nikon_codec import Geometry, encode_movie, verify_movie


FHD = Geometry(1920, 1080, (0, 0, 1920, 1080), 'nv12', (1920, 1920))


def planes(directory, frames):
    for i, frame in enumerate(frames):
        picture = (directory/f'input-{i}.bin').read_bytes()
        require(frame['sample'] == i+1 and len(picture) == inputs.SIZE*3//2
                and fidelity.digest(picture) == frame['diagnostic_sha256'], 'wrong sync input')
        yield picture[:inputs.SIZE], picture[inputs.SIZE:]


def metrics(pictures, ages, developers):
    """Report gaps only between consecutive bound entries; a hole is not a skip."""
    changes = [b-a for a, b in zip(developers, developers[1:]) if None not in (a, b)]
    measured = [a for a in ages if a is not None]
    return dict(pictures=len(pictures), distinct=len(set(pictures)),
                adjacent_repeats=sum(a == b for a, b in zip(pictures, pictures[1:])),
                unknown=ages.count(None), age_ns=[min(measured), max(measured)] if measured else None,
                dev_reversals=sum(n < 0 for n in changes), dev_repeats=changes.count(0),
                dev_forward_jumps=sum(n > 1 for n in changes))


def compare(arm, ledger):
    frames, samples = ledger['frames'], arm['samples']
    require(arm['binary'] == late.INPUT_ELF and ledger['guest'] == arm['log_sha256']
            and len(samples) == arm['decoded'] == sum(f['published'] for f in frames),
            'different or incomplete guest')
    actual = {r['sample']: r for r in arm['evidence'] if r['published']}
    rows = []
    for i, f in enumerate(frames):
        require(f['sample'] == i+1 and f['published'] == (i < len(samples)), 'sample order')
        p = f['positions'][i % 6]
        bound = f['diagnostic_binding'] == 'equal_w1'
        row = dict(sample=i+1, pts_30000=i*1001, sync_ns=f['ns'], diagnostic=f['diagnostic_sha256'],
                   binding=f['diagnostic_binding'], slot=p['slot'], stock=None,
                   latest_w1_dev=f['latest_w1_dev'],
                   dev=p['dev'] if bound else None, age_ns=p['age_ns'] if bound else None,
                   scoped_fe=p['scoped_fe'] if bound else None)
        if f['published']:
            s = samples[i]
            require((s['sample'], s['pts'], s['ns'], s['presented']) == (i+1, i*1001, f['ns'], i != 0)
                    and (s['kind'] == 'I_PCM') == (f['actual_slot'] is not None), 'coded clock or edit')
            src = actual[s['source_read']]
            require(src['sample'] == i-i % 15+1 and
                    (s['kind'] != 'I_PCM' or (bound and src['nv12'] == row['diagnostic'])),
                    'wrong reference or IDR pixels')
            row.update(stock=src['nv12'], stock_source=src['sample'], presented=s['presented'],
                       stock_dev=src['develop'], stock_age_ns=f['ns']-src['w1_ns'],
                       stock_generation=src['generation'], equal=src['nv12'] == row['diagnostic'])
        rows.append(row)
    prefix = rows[:len(samples)]
    # Fixed denominator: ready developer ordinals at published syncs.
    # Exclude no-load and unbound DI snapshots from selection, not from readiness.
    ready = {r['latest_w1_dev'] for r in prefix}
    misses = {}
    for key in ('stock_dev', 'dev'):
        misses[key] = dict(ready=len(ready), never_selected=sorted(ready-{r[key] for r in prefix}),
                           current=sum(r[key] == r['latest_w1_dev'] for r in prefix),
                           older=sum(r[key] is not None and r[key] != r['latest_w1_dev'] for r in prefix))
    return dict(timeline=rows, readiness=misses, unpublished_tail=len(rows)-len(prefix), equal=sum(r['equal'] for r in prefix),
                stock=metrics(*([r[k] for r in prefix] for k in ('stock', 'stock_age_ns', 'stock_dev'))),
                diagnostic=metrics(*([r[k] for r in prefix] for k in ('diagnostic', 'age_ns', 'dev'))))


def pixel_diff(left, right, length=inputs.SIZE):
    """Count differing samples separately on Y, Cb and Cr, including image edges."""
    require(len(left) == len(right) == length*3//2, 'incomplete NV12 picture')
    diff = np.frombuffer(left, dtype=np.uint8) != np.frombuffer(right, dtype=np.uint8)
    return dict(y=int(diff[:length].sum()), cb=int(diff[length::2].sum()), cr=int(diff[length+1::2].sum()))


def compare_planes(rows, directory):
    # Both decoded NV12 sequences have already been checked byte-for-byte
    # against these hashes. Do not compare RGB previews or skip the hidden IDR.
    totals = dict(y=0, cb=0, cr=0)
    origin = reference = None
    for row in rows:
        if row['stock'] is None:
            continue
        if row['stock_source'] != origin:
            origin = row['stock_source']
            reference = (directory/f'input-{origin-1}.bin').read_bytes()
            require(fidelity.digest(reference) == row['stock'], 'changed reference')
        picture = (directory/("input-%d.bin" % (row['sample']-1))).read_bytes()
        require(fidelity.digest(picture) == row['diagnostic'], 'changed compared input')
        row['different_samples'] = diff = pixel_diff(reference, picture)
        require(row['equal'] == (not any(diff.values())), 'plane and frame verdict disagree')
        for k, count in diff.items():
            totals[k] += count
    return totals


def run(directory, master, baseline, developer, destination, verify_existing=False):
    arm = lineage.join(directory, late.capture(directory, master, baseline, developer))
    ledger = inputs.analyze(directory, arm)
    result = compare(arm, ledger)
    frames = ledger['frames']
    fps = Fraction(30000, 1001)
    if verify_existing:
        hashes = [fidelity.digest(b''.join(FHD.packed_planes(p))) for p in planes(directory, frames)]
        movie = verify_movie(destination, width=1920, height=1080, fps=fps, sar=Fraction(1), expected=hashes)
    else:
        movie = encode_movie(planes(directory, frames), FHD, destination, frame_count=len(frames), fps=fps)
    # Independently compare the packed NV12 order to the original RAM taps,
    # including syncs not published by the guest and its edit-hidden sample.
    decoded = lineage.decoded(destination, [dict(source_read=i) for i in range(len(frames))],
                              {i: f['diagnostic_sha256'] for i, f in enumerate(frames)})
    result['different_samples'] = compare_planes(result['timeline'], directory)
    return dict(result, build=arm['build'], schedule=arm['schedule'], guest=ledger['guest'],
                stock_media=arm['movie'], diagnostic_media=movie, decoded=decoded,
                diagnostic_sha256=fidelity.digest(destination.read_bytes()))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('capture', type=Path)
    for arg in ('baseline', 'master', 'developer', 'destination'):
        cli.add_argument('--'+arg, type=Path, required=True)
    cli.add_argument('--verify-existing', action='store_true', help='verify instead of creating the host movie')
    args = cli.parse_args()
    print(json.dumps(run(args.capture, args.master, args.baseline, args.developer, args.destination,
                         args.verify_existing), indent=2))
