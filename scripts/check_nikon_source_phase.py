"""Locate the first observed break behind diagnostic N-Log source holds."""

import argparse
from collections import Counter
import json
from pathlib import Path

import check_nikon_avc_inputs as inputs
import check_nikon_iip_mix as mix
import check_nikon_lineage as lineage
import check_nikon_live_color as live
import check_nikon_movie_bridge as bridge
import check_nikon_preroll as preroll
import check_nikon_w1_series as series
import check_nikon_w8_families as families
from check_nikon_fidelity import digest, envelope, traffic
from check_nikon_cold import require
from check_nikon_owner import receipt
from check_w8_input_bytes import STEADY


HOLDS_170 = (3, 11, 15, 19, 23, 27, 31, 35, 39, 43, 47, 55, 59, 67, 71, 79)
EXCEPTIONS_170 = (7, 51, 63, 75)
FIRST, END = series.FIRST, series.END
STORE_WIDTH, PITCH, HEIGHT = 2014, 3024, 1130
REC_PREFIX = ('LC ', 'LT ', 'LN ', 'RP ', 'RS ', 'BY ', 'VF ', 'PX ', 'JR run ')
PUBLISH_PREFIX = ('LC ', 'RP ', 'RS ', 'BY ', 'PX ', 'JR run ')


def geometry(job, take_ns):
    """The two marked stores are distinct complete Y/C footprints at this tick."""
    stores = job['stores']
    require(job['pitch'] == PITCH and [s['ring'] for s in stores] == [0, 1],
            'missing two wide developer stores')
    areas = []
    for store in stores:
        y, c = (int(store[plane], 16) for plane in ('y', 'c'))
        require(store['rows'] == [HEIGHT, HEIGHT // 2] and c == y + HEIGHT * PITCH and
                job['time'] <= store['time'] < take_ns, 'incomplete or late developer store')
        areas.append((y, c + (HEIGHT // 2 - 1) * PITCH + STORE_WIDTH))
    require(not inputs.overlaps(areas[:1], areas[1:]), 'overlapping developer rings')
    return [s['y'] for s in stores]


def classify(family, current, write, w3):
    """A completion is not proof of a current input; an address class is not a writer."""
    if write is None:
        require(not current and family in ('zero', 'below_dram', 'unaligned_dram') and w3 is None,
                'unexplained missing W1 or IIP ran despite refusal')
        return 'no_w1'
    bus = write['bus']
    shared = w3 is not None and w3[1:3] == (0, 0) and w3[3].endswith('2d<(10000000)w8')
    require(family == 'eligible_dram' and bus['cached'] == shared,
            'W1 not bound to an eligible W8 and consistent W3/2D path')
    pixels = bus['bytes'][:7]
    require(sum(pixels) == STEADY and bus['bytes'][7:] == [164696 if shared else 164256, 0],
            'wrong IIP read footprint')
    status = 'matched_scope' if current else 'no_same_develop_store'
    require(write['status'] == status and (pixels[0] == STEADY) == current,
            'inconsistent current-store attribution')
    return status


def trace_rows(lines, build):
    """Read every FE and row, then observe the frozen interval, not a phase fit."""
    events = traffic(lines, False, long_session=True)
    jobs, writes, _, _ = events
    inputs.verify_timers(lines)
    takes = inputs.row_sources(lines)
    w3_destinations = {int(r[2]): int(r[7], 16) for s in lines if s.startswith('RS take ')
                       and (r := s.split())[3] == '0'}
    publications = families.publications(lines, build)
    calls = lineage.producer_calls(lines)
    by_raw = {j['raw']: (d, j) for d, j in jobs.items()}
    by_dev = {w['develop']: w for w in writes}
    out = []
    for fe in range(FIRST, END):
        dev, job = by_raw[fe]
        write = by_dev.get(dev)
        require(dev == fe + 3, 'wrong FE/develop join')
        render = live.render(lines, job, fe)
        row = dict(sample=fe-FIRST+1, fe=fe, dev=dev, ns=job['time'], raw=job['hashes'][0],
                   status=write['status'] if write else 'no_w1')
        if write:
            row.update(time=write['time'], w8=write['bus']['base'], pair=write['pair'],
                       turn=write['bus']['turn'], marker=write['marker'])
        chosen = series.selected_row(row, by_raw[fe+1][1]['time'], takes, publications)
        ns = chosen['take']
        take = takes[ns]
        mix.check_publication(take, build)
        w1 = take['W1']
        require(w1['cpu'][6] == 9 and w1['ns'] < ns and w1['value'] % 128 == 0,
                'invalid or late W1 destination')
        output = [f"{v:08x}" for v in (w1['value'], w1['value'] + 0x1ffe00)]
        require(not write or write['pair'] == output, 'different W1 planes from selected pair')
        stores = geometry(job, ns)
        w3 = calls.get((dev, fe, 3))
        status = classify(chosen['family'], chosen['w8'] in stores, write, w3)
        require(not w3 or w3[0] == w3_destinations[ns], 'wrong W3 destination')
        witness = publications[chosen['programmed']]
        row.update(status=status, selection=chosen, stores=stores, w1_destination=output,
                   mirror=render['slot'], raw_address=job['address'], registers=job['registers'],
                   publisher=witness, pixels=write['bus']['bytes'][:7] if write else None,
                   path=(None if not write else 'w3_cache' if write['bus']['cached'] else 'w1_direct'),
                   w1_programmed_ns=w1['ns'])
        out.append(row)
    return out, events, calls


def phase_summary(rows):
    holds = [r['sample'] for r in rows if r['status'] != 'matched_scope']
    return dict(holds=holds, first60=[i for i in holds if i <= 60],
                phase_exceptions=[r['sample'] for r in rows if r['sample'] % 4 == 3 and
                                  r['status'] == 'matched_scope'],
                off_phase=[i for i in holds if i % 4 != 3],
                status_by_phase=[dict(Counter(r['status'] for r in rows if r['sample'] % 4 == mod))
                                 for mod in range(4)],
                fe_slots=sorted({(r['mirror'], r['raw_address']) for r in rows}),
                store_pairs=sorted({tuple(r['stores']) for r in rows}),
                w1_bases_at_phase3=len({r['w1_destination'][0] for r in rows if r['sample'] % 4 == 3}),
                direct=[r['sample'] for r in rows if r['path'] == 'w1_direct'])


def require_primary_pattern(summary):
    require(summary['holds'] == list(HOLDS_170) and summary['phase_exceptions'] == list(EXCEPTIONS_170),
            'original C1.70 N-Log mask did not reproduce')
    require(summary['status_by_phase'][3] == dict(no_w1=8, no_same_develop_store=8, matched_scope=4),
            'original phase-3 failure families did not reproduce')


def project(lines, prefixes):
    return [s for s in lines if s.startswith(prefixes) or
            s.startswith('TP ') and s.split()[2] in ('iip', 'raw', 'dev', 'w1')]


def capture(directory, build):
    path = directory.with_suffix('.log')
    cfg, folder, lines = envelope(directory/'replay', path)
    require(cfg['build'] == build, 'wrong build')
    return cfg, folder, lines, digest(path.read_bytes())


def receipts(lines, nals, end_ns):
    rows = [s.split() for s in lines if s.startswith('OW ')]
    times = [n[0] for n in nals]
    groups = len(times) // 3
    require(len(rows) == groups * 2, 'missing encoder receipt')
    ends = times[3::3] + [end_ns]
    return dict(bank_receipts=groups, acks_ns=[receipt(g, times[g*3+2], ends[g], rows[g*2:g*2+2])
                                              for g in range(groups)])


def source(directory, reference, build, tone):
    cfg, folder, lines, log = capture(directory, build)
    cfg0, _, old, ref_log = capture(reference, build)
    require(cfg['binary'] == series.EXPECTED and cfg0['binary'] == live.EXPECTED and log != ref_log
            and dict(cfg, binary=cfg0['binary']) == cfg0 and cfg['observer'] == 'rec' and cfg['bars'] == '1'
            and cfg['dump_w1'] and cfg['schedule'] == 'live_color' and cfg['end_at'] == 36
            and cfg['medium'] == 'record' and not cfg['quit_resets']
            and cfg['settings'] == list(map(list, live.request(1, 10, tone))), 'wrong source/control')
    rows, traffic_rows, calls = trace_rows(lines, build)
    require(traffic_rows == traffic(old, False, long_session=True) and
            project(lines, REC_PREFIX) == project(old, REC_PREFIX), 'different reference projection')
    recording = series.recording(directory, folder, cfg, lines, tone, traffic_rows)
    summary = phase_summary(rows)
    summary.update(log=log, reference_log=ref_log, recording=recording,
                   **receipts(lines, traffic_rows[-1], 36_000_000_000),
                   cpu_watch_records=sum(s.startswith(('RU ', 'RW ')) for s in lines))
    return rows, summary, (lines, traffic_rows, calls)


def source_proof(directory, rows, summary, evidence):
    """Verify W1 bytes; reconcile seals for all fresh and separately the stale reads."""
    lines, (jobs, writes, _, _), calls = evidence
    raw_rows = series.sequence(directory, jobs, writes)
    require([(r['dev'], r['status']) for r in raw_rows] == [(r['dev'], r['status']) for r in rows],
            'different W1 dump sequence')
    seals = [(int(r[2]), int(r[3]), r[4]) for r in map(str.split, lines) if r[:2] == ['JR', 'seal']]
    require([d for d, _, _ in seals] == [w['develop'] for w in writes], 'incomplete W1 seals')
    data = lineage.sealed(directory, seals)
    ends = {d: n for d, n, _ in seals}
    passes = {w['develop']: w for w in writes}
    for row, raw in zip(rows, raw_rows):
        dev = row['dev']
        if row['status'] == 'no_w1':
            continue
        w = passes[dev]
        row.update(sha256=raw['sha256'])
        if row['status'] == 'matched_scope':
            begin = int(data['ns'].searchsorted(row['ns']))
            row['bus'] = series.verify_bus(data, begin, ends[dev], row, w, lines, calls, jobs)
        else:
            proof = lineage.observe(data[:ends[dev]], dict(develop=dev, iip_turn=row['turn'],
                w8_base=row['w8'], w1_ns=row['time'], bytes=w['bus']['bytes'], pitch=PITCH,
                generation=None), lines, None, calls, jobs, passes)
            require(proof['reader'] == 3 and proof['buckets'][0] < STEADY, 'not a mixed W3 footprint')
            row.update(prior_writers=proof['writers'], mixed_rows=proof['mixed_rows'])
    selected = series.schedule(rows)
    return dict(rows=rows, plan=digest(series.index_bytes(summary['log'], selected)),
                source_log=summary['log'])


def first60(directory, build, upstream, writer):
    cfg, folder, lines, log = capture(directory, build)
    require(cfg['binary'] == preroll.EXPECTED and cfg['schedule'] == 'preroll_early'
            and not cfg['quit_resets'] and cfg['end_at'] == 48
            and [s for s in lines if s.startswith('LAB-HPD ')] == ['LAB-HPD 1 22000', 'LAB-HPD 0 36000'],
            'wrong closed pre-roll capture')
    prefix = lines[:lines.index('LAB-HPD 0 36000')]
    src_lines, src_traffic, _ = upstream
    data = traffic(prefix, False, long_session=True)
    require(data == src_traffic and project(prefix, PUBLISH_PREFIX) == project(src_lines, PUBLISH_PREFIX),
            'different pre-disconnect W1/row projection')
    rows = series.sequence(directory, *data[:2])
    preroll.save_sites(lines)
    nals, frames = preroll.replay(lines, rows)
    events, ddc = [[json.loads(s) for s in (folder/(name+'.jsonl')).read_text().splitlines()]
                   for name in ('events', 'ddc')]
    require(preroll.late.rec.classification(events, ddc) == 'closed', 'pre-roll did not close')
    pointer = preroll.late.cold.verify_flow(events, build)
    times = preroll.transition(cfg, ddc, lines, pointer)
    require(times['accepted'] < nals[0][0] and times['finished'] < nals[-1][0], 'wrong pre-roll REC interval')
    banks, _ = inputs.batches(lines, build, events, nals, True)
    path = folder/'DSC_0001.MOV'
    preroll.late.cold.check_card(folder/'card.img', path)
    movie = bridge.avc.movie(path, nals, frames)
    key = lambda r: (r['sample'], r['source_fe'], r['hold'], r['diagnostic_sha256'], r['vcl_sha256'])
    require(len(frames) == movie['coded'] == movie['decoded'] == 60 and
            list(map(key, frames)) == list(map(key, writer['frames'][:60])),
            'first 60 pictures differ from separate writer or are not fully published')
    return dict(log=log, movie=movie, banks=len(banks), holds=[r['sample'] for r in frames if r['hold']])


def audit(args):
    rows, summary, upstream = source(args.source, args.reference, args.build, 'nlog')
    if args.build == 'C1.70':
        require_primary_pattern(summary)
        require(all(r['pixels'][0] == 0 for r in rows if r['status'] == 'no_same_develop_store'),
                'C1.70 foreign-input read unexpectedly overlaps current stores')
        require(args.repeat is not None, 'missing independent C1.70 repeat')
    report = dict(build=args.build, source=summary, rows=rows,
                  frozen_mask_matches=summary['holds'] == list(HOLDS_170))
    for tone in ('off', 'hlg'):
        control, report[tone], _ = source(*getattr(args, tone), args.build, tone)
        report[tone]['same_raw_ticks'] = sum(a['raw'] == b['raw'] for a, b in zip(rows, control))
        report[tone]['same_w8_ticks'] = sum(a['selection']['w8'] == b['selection']['w8']
                                            for a, b in zip(rows, control))
    if args.repeat:
        repeated, report['repeat'], other = source(args.repeat, args.reference, args.build, 'nlog')
        require(summary['log'] != report['repeat']['log'] and rows == repeated and upstream[1:] == other[1:]
                and project(upstream[0], REC_PREFIX) == project(other[0], REC_PREFIX),
                'repeat is identical input or changed measured trajectory')
    proof = dict(source_proof(args.source, rows, summary, upstream), build=args.build)
    writer = bridge.writer(args.bridge, args.master, proof)
    require(writer['holds'] == summary['holds'] and writer['local_equal'] == 0,
            'source mask differs from separate writer or decoded output aliases local DI')
    report['bridge'] = {k: writer[k] for k in ('writer_log', 'movie', 'holds', 'local_equal')}
    report['preroll'] = first60(args.preroll, args.build, upstream, writer)
    require(report['preroll']['holds'] == summary['first60'], 'pre-roll hold mask differs')
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source', type=Path)
    cli.add_argument('reference', type=Path)
    cli.add_argument('--build', choices=('C1.70', 'C1.62'), required=True)
    cli.add_argument('--repeat', type=Path)
    for tone in ('off', 'hlg'):
        cli.add_argument(f'--{tone}', nargs=2, type=Path, required=True, metavar=('SOURCE', 'REFERENCE'))
    for name in ('bridge', 'preroll', 'master'):
        cli.add_argument(f'--{name}', type=Path, required=True)
    args = cli.parse_args()
    try:
        report = audit(args)
    except (AssertionError, KeyError, ValueError, OSError, IndexError) as exc:
        cli.exit(1, f'Source phase audit failed: {exc}\n')
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
