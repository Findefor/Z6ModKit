"""One fixed five-slot STOP experiment. No pooling timestamps between guests."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import check_nikon_ready_source as source
from check_nikon_ready_source import grid, require, ordered
from run_nikon_stage_grid import WINDOW


def relation(a, b):
    """RR bounds, or independently ordered log records within ONE guest."""
    if a['ns'][1] < b['ns'][0]:
        return 'BEFORE'
    if b['ns'][1] < a['ns'][0]:
        return 'AFTER'
    if None not in (a.get('line'), b.get('line')) and a['line'] != b['line']:
        return 'BEFORE' if a['line'] < b['line'] else 'AFTER'
    return 'UNKNOWN'


def evidence(path):
    events = {**path['events'], **path['source'], 'service40': path['service40']}
    for name in ('linked', 'signal', 'wake', 'ready', 'wait_return', 'loop', 'extract', 'removed'):
        events['42_'+name] = path['extraction'][name]
    for name in ('reply', 'follow', 'helper'):
        for tag, record in path[name]['timeline'].items():
            events[name+'_'+tag] = record
    events['park80'] = path['waits'][0]['timeline']['park']
    require(path['waits'][0]['mask'] == 128, 'different first wait')
    times = {key: dict(line=p['line'], ns=p['ns']) for key, p in events.items()}
    for p in path['states']:
        if p['event'] == 16:
            require('rom16' not in times, 'repeated 10')
            times['rom16'] = dict(line=p['line'], ns=p['ns'])
    order = {k: relation(times['bit40'], times[k])
             for k in ('42_linked', '42_wake', '42_ready', '42_wait_return', '42_extract', '42_removed', 'park80')}
    order['service_vs_delivery'] = relation(times['service40'], times['deliver'])
    order['reply_vs_delivery'] = relation(times['reply_store'], times['deliver'])
    return times, order


def worker_delay(report, lines, rr):
    """Identity and wait binding for D, not a general duration threshold."""
    e = report['events']
    tr = source.Trace(report['inputs']['build'], lines)
    a = source.Audit(source.parse(lines, rr, tr.b), rr)
    worker = e['ready_get']['task']
    lo, rx, end = report['request']['line'], e['rx']['line'], e['resume']['line']
    require(worker == e['resume']['task'] == 0xc2c165f8, 'different CPU0 work task')
    wait = tr.one('wait', lo, rx, cpu=0, r1=4, r3=3000)
    signal = tr.one('signal', rx, end, cpu=0, r0=wait.r0, r1=4)
    obj = 0x01000139
    test, park, result = [a.one(k, wait.line, rx, task=worker, full=obj)
                          for k in ('test', 'park', 'result')]
    leave = a.one('leave', result.line, end, task=worker)
    sender, before, store = a.write(obj, 4, rx, end)
    wake, ready, run = a.wake(obj, 4, worker, store, end, mode=0)
    source.same_flag(test, park, result, before, store, wake, ready)
    source.flag(test, obj)
    require(test.sp == park.sp == result.sp and park.r1 == 3000
            and result.waitid == obj and result.state == leave.state == 2
            and result.mode == 0 and result.mask == wake.mask == 4 and not (test.bits | before.bits) & 4
            and signal.line+1 == sender.line and sender.r0 == wait.r0
            and test.tid == park.tid == result.tid == leave.tid == run.tid == 0x0100001b
            and not a.match('install', leave.line, run.line, task=worker)
            and not a.match('wake', leave.line, wake.line, r0=worker), 'worker sleep not continuous')
    jobs = report['work']['jobs']
    job = grid.only([j for j in jobs if j['post'] == e['ready_put']['line']], 'readiness slot')
    require(job['get'] == e['ready_get']['line'] and job['callback'] == tr.pc['prepare']+1
            and job['arg'] == 0 and job['cpu'] == 1, 'different readiness callback')
    prior = [j for j in jobs if leave.line < j['get'] < job['get']]
    require(len(prior)+1 == job['depth'] and all(j['ack'] < job['ack'] and j['get'] > end for j in prior)
            and [j['slot'] for j in prior] == [(job['slot']-len(prior)+i) % 60 for i in range(len(prior))],
            'missing or competing dispatch')
    ordered(lo, wait.line, test.line, park.line, result.line, leave.line, job['post'], job['ack'],
            rx, signal.line, sender.line, wake.line, ready.line, run.line, end, job['get'])
    return dict(job=job, ahead=len(prior), worker=worker, object=obj,
                wake_after_copy_ns=grid.age(job['copied_ns'], a.span(wake)),
                dispatch_after_resume_ns=grid.age(e['resume']['ns'], job['dispatch_ns']),
                brackets={p.kind: a.mark(p) for p in (park, leave, store, wake, ready, run)})


def pair(root, master, build, arm):
    control, measured = (grid.observe(root/grid.key(arm, build, level), master, arm, level)
                         for level in ('waits', 'source'))
    source.compare(control, measured)
    r, lines, rr, _ = measured
    require(r['inputs']['build'] == build, 'wrong build')
    z = source.analyze(r, lines, rr, window=arm.startswith('W'))
    times, order = evidence(z)
    result = dict(arm=arm, build=build, input=r['inputs']['timer_grid'], waits=control[0]['log'],
                  source=r['log'], schedule=r['rr_sha256'], observer='PASS', times=times, order=order,
                  states=z['states'], reply_hit=z['reply']['immediate'], service=z['service40'],
                  media=z['media'], completion=z['completion']['status'], legacy=z['legacy'],
                  packet=r['packet'], request=r['request'])
    if arm in ('D', 'W31900'):
        result['worker'] = worker_delay(r, lines, rr)
    return result, control, measured


def prefix(lines, due):
    # GA is the predeclared plan (already checked, active bits differ).
    # All actual observations, including RK, must match up to the
    # earlier of the two active callbacks.
    boundary = f'GF {due*1000000} '
    i = grid.only([j for j, line in enumerate(lines) if line.startswith(boundary)], 'timer boundary')
    rows = [line for line in lines[:i] if not line.startswith('GA ')]
    return sha256(('\n'.join(rows)+'\n').encode()).hexdigest()


def replay(root, master, build, old):
    data, previous = {}, None
    for due in WINDOW:
        row, c, m = pair(root, master, build, f'W{due}')
        row['pre_window'] = {v[0]['level']: prefix(v[1], WINDOW[0]) for v in (c, m)}
        if previous:
            row['matched_before'] = {}
            for a, b in zip(previous, (c, m)):
                spec = a[0]['inputs']['timer_grid']
                require(spec['slots_ms'] == list(WINDOW), 'different grid')
                grid.contrast(a, b)
                limit = spec['deadline_ms']
                digest = prefix(a[1], limit)
                require(digest == prefix(b[1], limit), 'drift before the first differing timer')
                row['matched_before'][a[0]['level']] = dict(until_ms=limit, sha256=digest)
        data[str(due)] = row
        previous = c, m
    require(len({x[k] for x in data.values() for k in ('waits', 'source')}) == 2*len(WINDOW),
            'duplicate capture')
    return dict(build=build, master=sha256(master.read_bytes()).hexdigest(), window=data,
                historical_D=pair(old, master, build, 'D')[0])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=['C1.70', 'C1.62'])
    for name in ('root', 'master', 'old'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(json.dumps(replay(args.root, args.master, args.build, args.old), indent=2))
