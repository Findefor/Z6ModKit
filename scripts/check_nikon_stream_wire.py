"""Offline C1.62 single-packet contrast. Never join XP and a different guest's clock."""
import argparse
import json
from pathlib import Path
from unittest.mock import patch

import check_nikon_exmcu_phase as phase
import check_nikon_producer as prod
from check_nikon_cold import require
from run_nikon_hold_origin import PUSH_ID

BUILD = 'C1.62'
WIRE = 'e34abab26f90e23914b0348879cb89f8f89d44d8a0365b967a384e38da11f60c'
TARGET = 37_600_000_000
DELAY = 38_100_000_000


def schedule(manifest):
    due = manifest['deadline'] * 1_000_000
    timed = manifest['timed']
    require(manifest['observer'] == 'wire' and due in (TARGET, DELAY)
            and timed == sorted(timed, key=lambda x: x[0]), 'wrong observer or deadline')
    pushes = [(ns, sha) for ns, tag, sha in timed if tuple(tag) == PUSH_ID]
    require(pushes == [(due if ns == TARGET else ns, phase.origin.PUSH_SHA)
                       for ns in range(11_600_000_000, 48_000_000_000, 2_000_000_000)],
            'changed periodic pushes')
    return due, timed


def transfer(lines, timed, due):
    data = phase.ledger(lines, timed)
    packet, = [p for p in data['packets'] if p['due_ns'] == due and p['sha'] == phase.origin.PUSH_SHA]
    require(packet['rx_line'] is not None and not packet['reuse'] and packet['drop_ns'] is None
            and due <= packet['push_ns'] <= packet['take_ns'] <= packet['rx_ns'] < due+200_000,
            'missing or delayed full SIO transfer')
    return data, packet


def projection(lines, rows, closed=True):
    start = prod.one(rows, 'accepted')
    stop = prod.one(rows, 'finished')
    keys = prod.pick(rows, 'key')
    require([k['args'] for k in keys] == [[0, 1], [0, 1], [2, 5]]
            and start['0x1688'] == 1, 'wrong key or admission')
    release, = [r for r in prod.pick(rows, 'stream_end') if r['regs'][0] == 9]
    end, = [int(q[1]) for q in map(str.split, lines) if q[:1] == ['MP34']
            and q[2:] == ['end', '0', '1', '1'] and start['t'] < int(q[1]) < stop['t']]
    prod.order(start, release, {'t': end}, keys[-1], stop)
    close = prod.life.close_times(lines, BUILD, stop['t'])['close'] if closed else None
    return dict(start=start['t'], release=release['t'], end=end, key=keys[-1]['t'],
                stop=stop['t'], close=close)


def check_order(due, indices):
    """Separate the CPU1 readiness copy from the later CPU0 phase-4 copy."""
    middle = ('rx', 'resume', 'movie', 'key', 'ready_put') if due == TARGET else (
        'movie', 'key', 'ready_put', 'rx', 'resume')
    sequence = ('tx', 'wait', 'source', *middle, 'ready_get', 'stage4_put', 'stage4_get', 'stop')
    phase.ordered(*(indices[k] for k in sequence))


def native(lines, data, packet, result):
    trace = phase.Trace(BUILD, lines)
    rx = packet['rx_line']
    requests = [r for r in data['requests'] if result['start'] < r['ns'] < result['stop']
                and (r['op'], r['subtype']) == (0x109, 2)]
    request, = requests
    tx = request['line']
    require(request['reply'] is None and tx < rx, 'not a pending 0109/02')
    received = [p for p in data['packets']+data['reuse'] if p['rx_line'] is not None]
    transfers = sorted(p['rx_line'] for p in received)
    interposed = sorted((p for p in received if tx < p['rx_line'] < rx), key=lambda p: p['rx_line'])
    replies = [r for r in data['requests'] if tx < r['line'] < rx and r['op'] == 0x0208]
    require([r['reply'] for r in replies] == [p['id'] for p in interposed]
            and all(p['sha'] != packet['sha'] and 'take_ns' in p for p in interposed),
            'competing or unbound transfer')
    following = next(i for i in transfers if i > rx)
    previous = max(i for i in transfers if i < tx)
    key, = [i for i, line in enumerate(lines) if line == f"TP {result['key']} stop 0 {0x10247232} 0"]
    stop, = [i for i, line in enumerate(lines) if line == f"TP {result['stop']} stop 0 {0x1045AABC} 0"]
    resume = phase.exchange(trace, tx, packet, following, previous, stop, False)
    route = phase.stages(trace, tx, rx, resume, stop, len(lines))
    source = trace.one('source', tx, stop, cpu=1, r0=0x43040109, r1=3).line
    movie = trace.one('movie', source, stop, cpu=1, r0=0x04180101, r1=3).line
    wait = trace.one('wait', tx, rx, cpu=0, r0=0xC1867E2C, r1=4).line
    indices = dict(route, tx=tx, wait=wait, rx=rx, resume=resume, source=source,
                   movie=movie, key=key, stop=stop)
    check_order(result['due'], indices)
    completion = phase.completion(trace, resume, route['stage6'], len(lines),
                                  result['close'] is not None, False)
    indices.update(completion)
    brackets = {tag: phase.bracket(lines, pos) for tag, pos in indices.items()
                if tag not in ('tx', 'rx', 'key', 'stop')}
    wait_lo, wait_hi = brackets['wait']
    resume_lo, resume_hi = brackets['resume']
    return dict(tx=request['ns'], replies=len(replies), order=sorted(indices, key=indices.get),
                brackets=brackets, wait_duration_ns=[resume_lo-wait_hi, resume_hi-wait_lo],
                rx_to_stop_ns=result['stop']-packet['rx_ns'])


def check(root):
    # Wire uses the original producer GDB site set, but a different pinned ELF.
    with patch.object(prod, 'EXPECTED', WIRE):
        cfg, folder, lines, rows = prod.observed(root, BUILD)
    run = json.loads((folder/'run.json').read_text())
    require(run['keys'] == prod.KEYS['single_162'] and not cfg['quit_resets']
            and [l for l in lines if l.startswith('LAB-HPD ')] ==
            ['LAB-HPD 1 22000', 'LAB-HPD 0 36000'], 'different key or display conditions')
    closed = bool(run['files'])
    if closed:
        prod.verify_flow(run['events'], BUILD)
    else:
        events = run['events']
        req = prod.fidelity.cold.exactly(events, 'request')
        after = events[events.index(req):]
        tags = ('start', 'stop', 'fs_close', 'switch', 'moov', 'join', 'joined', 'close')
        require([e for e in after if e[0] in tags] == [['start', req[1], 1], ['stop', 0]]
                and len(prod.pick(rows, 'phase')) == 6, 'not a bounded STOP without closure')
    require(cfg['build'] == BUILD and cfg['schedule'] == 'single_162', 'not C1.62 overlap')
    due, timed = schedule(json.loads((root/'replay/stream.json').read_text()))
    data, packet = transfer(lines, timed, due)
    result = projection(lines, rows, closed)
    result.update(checkpoints=data['checkpoints'], due=due, packet=packet['id'], push=packet['push_ns'], take=packet['take_ns'],
                  rx=packet['rx_ns'])
    result.update(native(lines, data, packet, result))
    require(result['release'] < result['tx'] < result['end'] < result['rx'], 'different release boundary')
    return cfg, timed, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('wire', type=Path)
    parser.add_argument('delayed', type=Path, nargs='?')
    args = parser.parse_args()
    base, _, lines, rows = prod.observed(args.baseline, BUILD)
    require(not any(s.startswith(('XP ', 'XQ ', 'XT ')) for s in lines), 'not the legacy control')
    control = projection(lines, rows)
    require(base['arm'] == 'drop' and base['settings'] == list(map(list, prod.ddc.request(1, 10, 'nlog'))),
            'wrong legacy request')
    print(json.dumps(dict(legacy=control)))
    reference = None
    for root in (args.wire, args.delayed):
        if root is None:
            continue
        cfg, timed, result = check(root)
        require(all(cfg[k] == base[k] for k in ('initial', 'arm', 'schedule', 'settings')),
                'unmatched controls')
        if reference is None:
            require(result['due'] == TARGET and all(result[k] == v for k, v in control.items()),
                    'legacy timing changed')
            reference = timed
            baseline = result
        else:
            expected = [[DELAY if ns == TARGET and tuple(tag) == PUSH_ID else ns, tag, sha]
                        for ns, tag, sha in reference]
            require(timed == sorted(expected, key=lambda x: x[0]), 'not a single-packet contrast')
            result['delta'] = {k: result[k]-baseline[k] for k in ('start', 'release', 'end', 'tx',
                              'rx', 'key', 'stop', 'close') if result[k] is not None}
            require(all(result['delta'][k] == 0 for k in ('start', 'release', 'end', 'tx'))
                    and result['delta']['stop'] > 0, 'different precursor or no STOP shift')
        print(json.dumps(result))


if __name__ == '__main__':
    main()
