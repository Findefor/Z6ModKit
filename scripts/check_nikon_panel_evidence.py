#!/usr/bin/env python3
"""Recheck the stage-37 display reports, not a new experiment or a hardware test."""
import argparse
from hashlib import sha256
import json
from pathlib import Path


MASTER = {
    '162': 'cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b',
    '170': 'bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4',
}
OBSERVER = '644328271cda0595b41c49b17335784e75b1dc4f4323935fcec38393d781dd54'
# The display-frames card identifies the boots by prefix. Compare full hashes
# to the original files below, including for the two H runs with no ds report.
BOOTS = {
    '162R': '7c74a70e7a0a', '162A': 'a6f0936bf2e9', '162B': 'e8686e8b2322',
    '162H': '067cdfcd9083', '170A': 'e9a393e9d700', '170B': 'a9d8c23a3080',
    '170H': '6ee894b5df79',
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(path):
    h = sha256()
    with path.open('rb') as stream:
        for data in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(data)
    return h.hexdigest()


def bind(run, frame, fixture, log, mov, *reports):
    build = 'C1.' + run[1:3]
    require(frame['case'] == run[-1] and frame['build'] == fixture['build'] == build
            and frame['master'] == fixture['master'] == MASTER[run[:3]]
            and frame['observer'] == fixture['binary'] == OBSERVER, 'wrong build or observer')
    require(log.startswith(BOOTS[run]) and frame['log'] == log
            and frame['media']['sha256'] == mov == fixture['final']['DSC_0001.MOV'],
            'different boot or MOV')
    for report in reports:
        require(report['log'] == log and report['binary'] == OBSERVER
                and report['master'] == frame['master']
                and report.get('run', run) == run and report.get('build', build) == build
                and report.get('mov', mov) == mov, 'cross-boot join')


def check_job(frame, display, dispatch):
    case = frame['case']
    first = frame['producer']
    job = display['job9' if case == 'R' else 'job']
    require(all(first[k] == job[k] for k in ('slot', 'init', 'publish'))
            and first['release'] == (display['release'] if case == 'R' else job['release'])
            and first['init'] < first['publish'] < frame['start'] < first['release'],
            'different job epoch')
    if case == 'R':
        require(dispatch['write'] == display['admission']['fall'] < frame['start']
                == display['admission']['start'] < dispatch['start']['call'][0]
                < display['disable'][0] < first['release'] < frame['stop'],
                'different active withdrawal')
        return
    require(display['start'] == frame['start'] and display['stop'] == frame['stop']
            < first['release'] < display['idle'] < display['restart'], 'different Off lifecycle')
    if case == 'A':
        require('write' not in dispatch and 'replacement' not in display, 'unexpected A edge')
        return
    new = display['replacement']
    require(first['slot'] == new['slot'] and frame['start'] < dispatch['report'] == display['handler']
            < frame['stop'] < display['idle'] < dispatch['write'] == display['fall']
            < display['restart'] == new['init'] < new['publish'] < display['lane']['disable'][0]
            < new['release'], 'missing deferred edge or distinct registration')


def check_lease(lease, source, packet):
    require(lease['packet'] == packet and lease['index'] == source['index']
            and lease['load'] == source['load'] and lease['pair'] == source['pair']
            and len(lease['pair']) == len(lease['planes']) == 2
            and all(len(p) == 64 and len(bytes.fromhex(p)) == 32 for p in lease['planes']),
            'incomplete Y/C or wrong load')
    if source['verified']:
        take = lease['consumed']
        require(take['fe'] == source['raw'] and take['dev'] == source['develop']
                and take['ns'] == source['w1_ns'] < source['load']
                and lease['last_take']['wrote'] and lease['last_take']['ns'] == take['ns']
                and lease['last_take']['y'] == int(source['pair'][0], 16),
                'unbound W1')


def check_publication(frame):
    media, worker = frame['media'], frame['worker']
    coded = media['coded']
    sources = frame['sources']
    published = [s for s in sources if s['index'] < coded]
    require(frame['host'] == frame['guest'] == 'PASS' and frame['start'] < frame['stop'] < frame['close']
            and worker['file_entries'] == coded <= worker['staged']
            and [s['index'] for s in sources] == list(range(0, coded + (frame['case'] == 'R'), 15))
            and len(published) + frame['skips'] == coded, 'incomplete file or source inventory')
    # On these recordings the edit removes only the first IDR. Count its
    # presented dependants too; an unpublished ring entry has no shown field.
    for source in published:
        index = source['index']
        require(source['idr_presented'] is (index != 0)
                and source['shown'] == min(15, coded - index) - (index == 0),
                'hidden source or inconsistent edit')
    require(all('shown' not in s and 'idr_presented' not in s for s in sources[len(published):]),
            'unpublished source counted')
    verified = [s for s in published if s['verified'] and s['shown']]
    shown = sum(s['shown'] for s in published)
    count = len({s['raw'] for s in verified})
    require(shown == media['presented'] == coded - 1
            and len({s['digest'] for s in verified}) == frame['visible_verified'] == count
            and frame['continuity'] == dict(status='FAIL', first_nonadvancing_sample=3,
                                            presentations=shown, generations=count,
                                            verified_presentations=sum(s['shown'] for s in verified)),
            'repetition is not advancement')
    return count


def check_frames(frame):
    case = frame['case']
    first, second = frame['sources'][:2]
    lease, next_lease = frame['leases'][:2]
    check_lease(lease, first, 3)
    check_lease(next_lease, second, 18)
    count = check_publication(frame)
    worker = frame['worker']
    # Ring bounds are adjacent TP/OW ticks, NOT the PX clock. The original
    # checker orders the actual copy and stage sites by log position.
    lo, hi = worker['ring16']
    require(first['verified'] and first['shown'] == 14 and second['load'] <= lo <= hi
            and frame['start'] < first['raw_ns'] <= first['w1_ns']
            and first['load'] < second['load'] < frame['stop']
            and frame['producer']['publish'] < first['w1_ns'] < first['load'] < frame['producer']['release'],
            'different first group or ring')
    if case == 'R':
        require(frame['profile'] == 'nlog' and frame['producer']['mode'] == 21
                and frame['media']['sha256'].startswith('dc6b3cdc4b3e')
                and first['raw'] == 155 and count == 1
                and frame['coded_pair'] == frame['visible_pair'] == 'FAIL', 'not the 162R negative')
        require(next_lease['consumed'] is None and next_lease['last_take'] is None
                and next_lease['enqueue'] < frame['loss']['assigned'] < frame['producer']['release']
                < frame['producer']['halt'] < next_lease['program'][0] < second['load']
                < frame['loss']['replaced']
                and second['raw'] is None and second['blank'] and not second['verified']
                and next_lease['planes'] == [sha256(bytes(1920 * h)).hexdigest() for h in (1080, 540)],
                'different packet-18 image')
        require(worker['pops'] == 19 and worker['first_failed'] == 20
                and worker['fallback_order'] == [19, 19, 19] and worker['state'] == 7
                and worker['refill19'] == worker['refill21']
                and worker['refill21'][1] < worker['state7'][0] <= worker['state7'][1] < second['load']
                and worker['ring16'][1] < frame['stop_input']['owner4']
                and 'stage16' not in worker and worker['last_staged'] == worker['staged'] == 15,
                'different refill or staging loss')
        return 'N-Log pair FAIL; W1 absent; ring16 not staged'
    expected = (228, 251) if case == 'H' else (108, 131)
    require(frame['profile'] == 'off' and frame['producer']['mode'] == 11
            and (first['raw'], second['raw']) == expected and second['verified']
            and first['digest'] != second['digest'] and second['shown'] == 15
            and first['raw_ns'] < second['raw_ns'] <= second['w1_ns']
            and frame['stop'] < frame['producer']['release']
            and frame['coded_pair'] == frame['visible_pair'] == 'PASS'
            and frame['pops'] == [1, 1, 1] and worker['state7'] == 0
            and worker['stage16'][0] >= worker['ring16'][0] and worker['staged'] >= 16,
            'different Off control or missing staging')
    return 'Off control; visible pair; continuity FAIL; media ' + frame['media']['status']


def check(root, replay=None):
    observed = {}

    def report(name):
        path = root / (name + '.json')
        saved = path.read_bytes()
        observed[path.name] = sha256(saved).digest()
        if replay is not None:
            copy = replay / path.name
            require(not path.samefile(copy) and copy.read_bytes() == saved, 'replay mismatch: ' + name)
        return json.loads(saved)

    results = []
    for run in BOOTS:
        frame = report('fr-' + run)
        capture = root.parent / run
        folder = capture / 'replay'
        fixture = json.loads((folder / 'fixture.json').read_bytes())
        log = digest(capture.with_suffix('.log'))
        mov = digest(folder / 'record' / 'DSC_0001.MOV')
        if run.endswith('H'):
            bind(run, frame, fixture, log, mov)
        else:
            display = report('recovery') if run.endswith('R') else report('pair' + run[:3])[run[-1]]
            dispatch = report('ds-' + run)
            bind(run, frame, fixture, log, mov, display, dispatch)
            check_job(frame, display, dispatch)
        outcome = check_frames(frame)
        if run.endswith('B'):
            outcome += '; 3300 after STOP; same slot, new job'
        results.append(f'{run} {log[:12]}: {outcome}')
    # Bind the original report set too: changing a digest in two summaries
    # together is not a new successful reproduction.
    seal = sha256(b''.join(observed[key] for key in sorted(observed))).hexdigest()
    require(len(observed) == 15 and seal ==
            'b72243d8e75c11ddc183b4633d00f56d1246f4daaea070d6fa05856262cdf4bb',
            'different golden report set')
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reports', type=Path, help='main-37 under the original capture directory')
    parser.add_argument('--replay', type=Path, help='compare the 15 reports to a separate replay')
    args = parser.parse_args()
    try:
        outcomes = check(args.reports, args.replay)
    except (OSError, KeyError, TypeError, IndexError, ValueError) as error:
        parser.exit(1, f'BLOCKED: {error}\n')
    print('Saved reports checked' + ('; replay bytes match' if args.replay else '; no replay comparison'))
    print(*outcomes, sep='\n')
