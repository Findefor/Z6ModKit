"""Recheck the three matched late REC captures and compare their PCM tails to #69."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import struct
import subprocess

import check_nikon_late_rec as late
from check_nikon_cold import require


# (coded pictures, active W8 jobs); each entry is a separately booted guest.
REFERENCE = {
    'simultaneous_short': (72, 74),
    'simultaneous': (78, 80),
    'late_short': (75, 74),
}


def pcm_prediction(coded):
    """#69's audited FHD30 PCM16 rule, conditional on a full-group offer."""
    groups, remainder = divmod(coded, 15)
    target = Fraction(coded * 8008, 5)
    prior = groups * 24024
    expected = [(1, 24024, 1)]
    if remainder:
        remaining_bytes = (int(target) - prior) * 4
        tail = (remaining_bytes & ~31) // 4
        expected.append((groups + 1, tail, 1))
    else:
        tail = 0
    return expected, prior + tail, target


def compare(reports):
    """Require the file witness, not a match inferred from elapsed REC time."""
    require(set(reports) == set(REFERENCE), 'need all three schedules')
    main = reports['simultaneous_short']
    build = main['build']
    require(build in ('C1.70', 'C1.62'), 'unknown build')
    require(len({row['log_sha256'] for row in reports.values()}) == len(REFERENCE),
            'reused guest log')
    results = {}
    for schedule, (coded, jobs) in REFERENCE.items():
        row = reports[schedule]
        require((row['build'], row['schedule'], row['depth']) == (build, schedule, 10),
                f'{schedule}: wrong build, schedule or depth')
        require((row['host'], row['stage'], row['outcome']) == ('PASS', 'closed', 'retained_3024'),
                f'{schedule}: incomplete or non-matching guest')
        require(row['independent_ring_jobs'] == jobs and row['record_stores'] == {3024: 2 * jobs},
                f'{schedule}: wrong active W8 coverage')
        require(sum(row.get('standard_records', {}).values()) == 2 * jobs,
                f'{schedule}: incomplete STANDARD coverage')
        movie, pcm, sync = (row[key] for key in ('movie', 'pcm', 'sync'))
        require((movie['coded'], movie['presented']) == (coded, coded - 1),
                f'{schedule}: changed file picture counts')
        table, frames, target = pcm_prediction(coded)
        delta = frames - target
        require(pcm['matches_15_picture_groups'] and list(map(tuple, pcm['stsc'])) == table
                and movie['pcm_frames'] == frames,
                f'{schedule}: PCM chunks differ from conditional #69 prediction')
        require(movie['status'] == ('FAIL' if delta else 'PASS')
                and Fraction(movie.get('pcm_delta_frames', '0')) == delta,
                f'{schedule}: inconsistent strict clock result')
        extra_sync = 2 if build == 'C1.62' and schedule != 'late_short' else 0
        require(sync['non_end_sync'] == coded + extra_sync,
                f'{schedule}: changed sync count')
        results[schedule] = dict(
            log_sha256=row['log_sha256'], movie_sha256=movie['sha256'], edges_ns=row['edges_ns'],
            active_w8_jobs=jobs, coded=coded, presented=movie['presented'],
            non_end_sync=sync['non_end_sync'], pcm_frames=frames, pcm_stsc=table,
            pcm_tail_frames=table[1][1] if len(table) == 2 else 0,
            pcm_delta_frames=str(delta), strict_clock=movie['status'],
        )
    require(all(main['edges_ns'][edge] == reports['simultaneous']['edges_ns'][edge]
                for edge in ('intent', 'before_request', 'admit', 'accepted')),
            'changing STOP altered the observed START path')
    return dict(build=build, status='PASS', controls=results)


def capture(master, directories):
    reports = {}
    reference = None
    for schedule, directory in directories.items():
        report = late.capture(directory, master)
        fixture = json.loads((directory / 'replay' / 'fixture.json').read_text())
        setup = {key: value for key, value in fixture.items() if key not in ('final', 'schedule')}
        if reference is None:
            reference = setup
        require(setup == reference, f'{schedule}: changed initial fixture or observer')
        reports[schedule] = report
    return compare(reports)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--master', type=Path, required=True)
    for schedule in REFERENCE:
        parser.add_argument('--' + schedule.replace('_', '-'), type=Path, required=True)
    args = parser.parse_args()
    try:
        result = capture(args.master, {name: getattr(args, name) for name in REFERENCE})
    except KeyboardInterrupt:
        parser.exit(130, 'BLOCKED: interrupted\n')
    except (FileNotFoundError, StopIteration) as error:
        parser.exit(1, f'BLOCKED: incomplete capture or missing dependency: {error or type(error).__name__}\n')
    except (AssertionError, KeyError, OSError, TypeError, ValueError, struct.error,
            subprocess.SubprocessError) as error:
        parser.exit(1, f'FAIL: {error or type(error).__name__}\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
