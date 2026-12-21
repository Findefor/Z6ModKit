"""Paired cold timer-grid replay. Keep measured order separate from #90 predictions."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace

import check_nikon_exmcu_phase as phase
from check_nikon_cold import require
from run_nikon_stage_grid import ARMS, FINE, ELF


LO, HI = 31_400_000_000, 32_400_000_000
FIELDS = ('pc cpu r0 r1 r2 r3 r4 r5 r6 r7 sp lr current id flag full bits tbase count waiter tid '
          'state waitspec waitid mask mode saved_sp user_top system_top head tail qcount payload '
          'code cb base stride capacity used front mutex').split()
EXTRA = ['nested', 'nested_full', 'nested_bits']
P = dict(post=(0x10390B6A, 0x1038FE56), wake=(0x1011121C, 0x101111E8),
         run=(0x1035C95A, 0x1035BA06), loop=(0x103907E6, 0x1038FAD2),
         extract=(0x103908A4, 0x1038FB90), enter=(0x103906F4, 0x1038F9E0),
         pop=(0x10390712, 0x1038F9FE), wait=(0x1035D398, 0x1035C440))


def schedule(grid, arm, level):
    due, slots = ARMS[arm]
    require(grid == dict(arm=arm, slots_ms=list(slots), deadline_ms=due,
                         icount='shift=3,sleep=off', quantum=None,
                         watch=None if level == 'minimal' else '1'), 'wrong clock, timers or observer')
    return [(t*1_000_000, int(t != due)) for t in slots]


def clocks(lines, plan, level):
    """GR..GE are execution intervals, not timestamps inside a translated block."""
    rr, probes, arms, fires, totals = [], [], [], [], []
    active = None
    fields = FIELDS + (EXTRA if level in ('waits', 'source') else [])
    end = LO
    last_clock = LO
    for i, line in enumerate(lines):
        if not line.startswith(('GR ', 'GE ', 'GP ', 'GT ', 'GA ', 'GF ')):
            continue
        tag, *v = line.split()
        if tag == 'GP':
            seq, run = map(int, v[:2])
            require(seq == len(probes) and active and run == active[0] and int(v[3], 16) == active[2]
                    and len(v) == len(fields)+2 and all(0 <= int(k, 16) <= 0xffffffff for k in v[2:]),
                    'wrong task snapshot or RR interval')
            probes.append(SimpleNamespace(seq=seq, run=run, line=i, **dict(zip(fields, (int(x, 16) for x in v[2:])))))
            continue
        row = tuple(map(int, v))
        if tag in ('GR', 'GF', 'GE'):
            # GR/GE carry interval boundaries, GF carries actual callback time.
            # GA is a plan for the future, not an observation of virtual time.
            require(len(row) >= 2 and row[1] >= last_clock, 'scheduler clock moved backwards')
            last_clock = row[1]
        if tag == 'GA':
            require(not totals and not rr and not active, 'timer not armed in advance')
            arms.append(row)
        elif tag == 'GT':
            require(not active and row == (len(rr), len(probes)), 'wrong grid totals')
            totals.append(row)
        elif tag == 'GF':
            due, now, empty = row
            require(due == now and len(totals) == 1 and (active[1] if active else end) <= now,
                    'missed actual timer deadline')
            fires.append((due, empty, i))
        elif tag == 'GR':
            seq, ns, cpu, budget, quantum = row
            require(seq == len(rr) and active is None and end <= ns < HI and cpu in (0, 1)
                    and budget >= 0 and quantum == 0 and len(totals) == 1, 'bad RR start')
            active = row
        else:
            seq, end, reason = row
            require(active and seq == active[0] and end >= active[1], 'bad RR finish')
            rr.append([*active, end, reason])
            active = None
    require(len(totals) == 2 and rr and not active and rr[0][1] < LO+1_000_000 and end >= HI-1_000_000
            and bool(probes) == (level != 'minimal'), 'incomplete scheduler/observer coverage')
    require(arms == [(21+i, *row) for i, row in enumerate(plan)] and [r[:2] for r in fires] == plan,
            'missing, competing or reordered timer')
    return rr, probes, fires


def span(rr, p):
    row = rr[p.run]
    return [row[1], row[5]]


def age(before, after):
    return [max(0, after[0]-before[1]), after[1]-before[0]]


def only(rows, label):
    require(len(rows) == 1, f'{label}: got {len(rows)}')
    return rows[0]


def work_queue(trace, rr, probes):
    """Replay the CPU0 work ring, not the linked delivery queue."""
    origin = (0xC23D9F14, 0xC23D7274)[trace.b]
    pc = trace.pc
    puts, pending, jobs = {}, {}, []
    front = probes[0].front
    early_head = False
    require(probes[0].used == 0, 'work queue not empty at first observation')
    for p in probes:
        require((p.base, p.stride, p.capacity, p.mutex) == (origin+24, 92, 60, 0x01000048)
                and p.used <= 60 and p.front < 60, 'different work queue')
        # A foreign copy can already be visible before its return (C1.62
        # fine 31800). Never treat the post instruction as the commit.
        # The CPU0 dispatch probe is BLX *after* the dequeue. A CPU1
        # snapshot can see the new head first. Only accept that window
        # with an exact one-slot delta and the matching dispatch below.
        if p.pc != pc['get'] and (early_head or p.front != front):
            require(p.cpu == 1 and p.pc != pc['ack'] and front in pending
                    and p.front == (front+1) % p.capacity and p.used+1 == len(pending),
                    'unbound early dequeue')
            early_head = True
        elif p.pc not in (pc['ack'], pc['get']):
            require(len(pending) <= p.used <= len(pending)+len(puts),
                    'work header outside pending copy interval')
        if p.pc not in (pc['put'], pc['ack'], pc['get']):
            continue
        x = trace.one({pc[k]: k for k in ('put', 'ack', 'get')}[p.pc], p.line, p.line+2)
        require(tuple(x)[1:13] == tuple(getattr(p, k) for k in FIELDS[:12]), 'GP/XP disagree')
        if p.pc == pc['put']:
            require(p.r0 == origin and p.r2 == 92 and p.r4 == x.cb and p.cpu not in puts,
                    'bad work source')
            puts[p.cpu] = (p, x)
        elif p.pc == pc['ack']:
            require(p.cpu in puts and p.r0 == 1, 'failed or unmatched work copy')
            post, xp = puts.pop(p.cpu)
            require((post.sp, post.r4) == (p.sp, p.r4) and p.front == front
                    and p.used == len(pending)+1, 'work copy does not advance tail')
            slot = (front+len(pending)) % p.capacity
            pending[slot] = (post, p, xp)
        else:
            require(p.cpu == 0 and front in pending and p.front == (front+1) % p.capacity
                    and p.used+1 == len(pending) and p.r0 == p.base+front*p.stride,
                    'work dispatch out of order or wrong slot')
            post, ack, xp = pending.pop(front)
            require((xp.cb, xp.arg) == (x.cb, x.arg) and x.r1 == x.cb, 'work payload changed')
            jobs.append(dict(post=xp.line, ack=ack.line+1, get=x.line, slot=front, address=p.r0,
                             callback=x.cb, arg=x.arg, cpu=post.cpu, depth=ack.used,
                             put_ns=span(rr, post), copied_ns=span(rr, ack), dispatch_ns=span(rr, p),
                             age_ns=age(span(rr, post), span(rr, p))))
            front = p.front
            early_head = False
    require(not early_head, 'dequeue without dispatch')
    require(not puts, 'unacknowledged copy at observation boundary')
    return dict(jobs=jobs, pending_at_end=len(pending))


def same_waker(wake, ready):
    require((wake.cpu, wake.current, wake.sp) == (ready.cpu, ready.current, ready.sp),
            'different flag setter at ready')


def task_identity(rows, nested):
    fixed = ('tbase', 'count', 'waiter', 'tid', 'system_top', 'user_top', 'waitspec',
             'flag', 'id', 'full')
    require(all(all(getattr(p, k) == getattr(rows[0], k) for k in fixed)
                and p.saved_sp < p.system_top for p in rows), 'changed task identity or stack')
    if nested:
        require(all(p.nested == p.nested_full == 0x010001A6 for p in rows),
                'changed nested flag identity')


def nested_waits(rows, sites, waiter, flag, rr):
    """Each call, matching kernel wake and actual return on this task, never another waiter."""
    pairs = []
    calls = [p for p in rows if p.current == waiter and p.pc in (sites['wait'], sites['wait']+4)]
    require(calls and len(calls) % 2 == 0, 'unpaired wait')
    for start, end in zip(calls[::2], calls[1::2]):
        mask = start.r1
        require(start.pc == sites['wait'] and end.pc == start.pc+4 and start.cpu == end.cpu == 0
                and start.r0 == start.nested == start.nested_full == 0x010001A6
                and start.r2 == 1 and start.sp == end.sp and end.lr == end.pc+1 and end.r0 == 0
                and end.nested_bits & mask and not start.nested_bits & mask, 'wrong nested wait/return')
        during = [p for p in rows if start.seq < p.seq < end.seq]
        wake = only([p for p in during if p.pc == sites['wake'] and p.r0 == waiter], 'nested wake')
        ready = only([p for p in during if p.pc == sites['wake']+4 and p.r4 == flag+32], 'nested ready')
        same_waker(wake, ready)
        require(all(p.state == 2 and p.waitid == start.r0 and p.mask == mask and p.mode == 1
                    for p in during if p.seq <= wake.seq), 'contradictory task state during wait')
        require(wake.seq < ready.seq and wake.r4 == flag+32 and wake.r1 == mask == wake.mask
                and wake.r2 == start.r3 and wake.mode == 1 and wake.state == 2 and ready.state == 1
                and all(p.waiter == waiter and p.nested == p.nested_full == p.waitid == start.r0
                        and p.nested_bits & mask for p in (wake, ready, end)), 'wrong nested flag or context')
        pairs.append(dict(flag_id=start.r0, mask=mask, caller=start.lr, enter=span(rr, start), wake=span(rr, wake),
                          ready=span(rr, ready), returned=span(rr, end), duration_ns=age(span(rr, start), span(rr, end)),
                          lines=[p.line for p in (start, wake, ready, end)]))
    return pairs


def delivery(trace, rr, probes, queued, call, level):
    s = {k: v[trace.b] for k, v in P.items()}
    def point(pc, **fields):
        return only([p for p in probes if queued.line-2 < p.line < call.line and p.pc == pc
                     and all(getattr(p, k) == v for k, v in fields.items())], hex(pc))
    q = point(queued.pc)
    post = point(s['post'])
    signal = point(trace.pc['set'], r0=q.r0-108, r1=16)
    wake = point(s['wake'], r0=q.waiter, r4=q.flag)
    ready = point(s['wake']+4, r4=q.flag)
    run = point(s['run'], r0=16)
    loop = point(s['loop'], r0=16)
    take = point(s['extract'])
    enter = point(s['enter'])
    pop = point(s['pop'])
    out = point(s['pop']+4)
    invoke = point(call.pc, r0=call.r0)
    steps = dict(submit=q, linked=post, signal=signal, wake=wake, ready=ready, wait_return=run,
                 loop=loop, extract=take, enter=enter, pop=pop, removed=out, deliver=invoke)
    phase.ordered(*(p.line for p in steps.values()))
    task_identity(probes[q.seq:invoke.seq+1], level in ('waits', 'source'))
    same_waker(wake, ready)
    require(q.line+1 == queued.line and invoke.line+1 == call.line and q.r0 == queued.r0
            and q.r1 == q.r4 == queued.r4 and q.r5 == invoke.r0 == call.r0 and q.r7 == 5
            and q.r6 == invoke.r5 == call.r5 and q.qcount == q.head == q.tail == 0,
            'wrong delivery submission')
    require(q.waiter and 0 <= q.waiter-q.tbase < q.count*216 and not (q.waiter-q.tbase) % 216
            and q.waitspec == (0xC18AEC48, 0xC18AC1C8)[trace.b] and q.flag == 0xC2C3AC88
            and q.tid == 0x010000DC and q.saved_sp < q.system_top
            and all(p.id == p.full == 0x010001A5 and p.waiter == q.waiter and p.flag == q.flag
                    and p.system_top == q.system_top and p.tid == q.tid for p in steps.values()),
            'different or stale task/flag identity')
    require(all(p.state == 2 and p.waitspec == q.waitspec and p.waitid == p.id
                and p.mask == 0x1ff and p.mode == 0x21 for p in [q, post, signal, wake])
            and wake.r1 == 16 and wake.bits & 16 and ready.state == 1
            and wake.current == ready.current != q.waiter and run.r4 == q.r0-108
            and run.sp == q.system_top-8 and run.r1 == loop.pc+1,
            'wait, ready and actual task execution are not bound')
    require(all(p.current == q.waiter and p.state == 1 and p.cpu == 0
                and q.system_top-128 <= p.sp < q.system_top for p in [run, loop, take, enter, pop, out, invoke])
            and take.sp == enter.sp == pop.sp+24 and enter.lr == take.pc+5
            and pop.sp == out.sp == invoke.sp and pop.r0 == q.r0,
            'different dequeue task or context')
    require(post.r0 and all(p.qcount == 1 and p.head == p.tail == post.r0 and p.payload == q.r4
                            and p.code == q.r5 and p.cb == q.r6 for p in probes[post.seq:pop.seq+1])
            and out.r0 == q.r4 and out.qcount == out.head == out.tail == 0,
            'broken node, payload or removal')
    waits = nested_waits(probes[out.seq+1:invoke.seq], s, q.waiter, q.flag, rr) if level in ('waits', 'source') else None
    return dict(queue=q.r0, generation=[post.seq, post.r0, q.r4], tcb=q.waiter, task_id=q.tid,
                flag_id=q.id, wake_mask=wake.r1, wait_mask=wake.mask, nested_id=waits[0]['flag_id'] if waits else None,
                steps={k: dict(line=p.line, rr=p.run, ns=span(rr, p), current=p.current,
                               state=p.state, sp=p.sp) for k, p in steps.items()},
                link_to_removal_ns=age(span(rr, post), span(rr, out)),
                removed_to_call_ns=age(span(rr, out), span(rr, invoke)), waits=waits)


def media(cap):
    h = cap['hpd_phase']
    mov = h['close']['mov']
    closes = [ns for tag, ns in h['close']['stages'] if tag == 'close']
    present = any(cap['result']['stop_ns'] < ns <= 48_000_000_000 for ns in closes)
    coded = mov and mov['samples'] == 150 and mov['presented'] == 149 and mov['timescale'] == 30000 \
        and list(map(tuple, mov['stts'])) == [(150, 1001)]
    pcm = mov and mov['pcm'] == dict(channels=2, depth=16, sample_rate=48000, sample_count=240240, duration=240240)
    channels = h['avc']
    return dict(close='PASS' if present else 'FAIL', first_close_ns=closes[0] if closes else None,
                movie='PASS' if coded else 'FAIL' if mov else 'BLOCKED',
                pcm='PASS' if pcm else 'FAIL' if mov else 'BLOCKED', tracks=mov,
                avc_end={k: v['end'] for k, v in channels.items()},
                avc_coverage={k: v['coverage'] for k, v in channels.items()}, avc=channels)


def timeline(cap, lines, rr, probes, level, image, due):
    tr = phase.Trace(cap['inputs']['build'], lines)
    data = phase.ledger(lines, cap['inputs']['timed_exmcu'])
    require(sha256(image).hexdigest() == cap['inputs']['master'], 'wrong master')
    visits = phase.stock_transitions(tr, image)
    packet = only([p for p in data['packets'] if p['due_ns'] == due and p['sha'] == phase.origin.PUSH_SHA],
                  'timed instance')
    require(packet['rx_line'] and not packet['reuse'] and packet['drop_ns'] is None
            and packet['push_ns'] == due <= packet['take_ns'] <= packet['rx_ns'], 'not the actual timed packet')
    stop_ns = cap['result']['stop_ns']
    request = only([r for r in data['requests'] if cap['result']['start_ns'] < r['ns'] < stop_ns
                    and (r['op'], r['subtype']) == (0x109, 2)], 'timed request')
    require(request['reply'] is None, 'auto-reply')
    tx, rx = request['line'], packet['rx_line']
    other = data['packets']+data['reuse']
    following = min(p['rx_line'] for p in other if p['rx_line'] is not None and p['rx_line'] > rx)
    replies = []
    for r in data['requests']:
        if r['op'] == 0x208 and LO <= r['ns'] < HI:
            p = only([x for x in other if x['id'] == r['reply'] and x['rx_line']], '0208 reply')
            require(p['rx_line'] > r['line'], 'wrong reply order')
            replies.append(dict(tx=r['ns'], line=r['line'], rx_line=p['rx_line'], rx=p['rx_ns'], id=p['id']))
    stop = only([i for i, t in enumerate(lines) if t == f"TP {stop_ns} stop 0 {tr.pc['stop']} 0"], 'STOP')
    lo = max(i for i in range(tx) if lines[i].startswith('XQ '))
    hi = next(i for i, t in enumerate(lines) if t.startswith('TP ') and int(t.split()[1]) > 33_000_000_000)
    resume = phase.exchange(tr, tx, packet, following, lo, stop, True)
    # Parent requires the next *original* line after TP to be XP.
    cursor = stop+1
    while lines[cursor].startswith(('GR ', 'GE ', 'GP ', 'RK ')):
        cursor += 1
    route = phase.stages(tr, tx, rx, resume, cursor-1, hi)
    six = route['stage6']
    event, entry = phase.sixth_call(tr, six, hi)
    decision = phase.sixth_decision(tr, entry, hi)
    received = tr.one('receive', resume, hi, cpu=0, r0=0x04190042, r1=0)
    optional = tr.one('optional', resume, six, cpu=0, r0=0)
    queued, call = phase.delivery42(tr, resume, optional.line, six, received)
    put, get = tr.job(received.line, hi, 0, (0x10316371, 0x103159FD)[tr.b], 0, 0, call.pc+3)
    table = tr.matches('table', resume, hi)
    step = tr.one('table', get.line, hi, cpu=0, r1=12)
    tr.one('transition', get.line, step.line, cpu=0, r0=12, lr=tr.pc['get']+3, sp=get.sp)
    order = [r for r in table if r.line <= max(decision.line, step.line)]
    require(all(a.r0 == b.r7 for a, b in zip(order, order[1:])), 'state discontinuity')
    ready = tr.one('ready', tx, stop, cpu=1, r0=3)
    five = tr.one('number', stop, six, cpu=0, r0=5)
    source = tr.one('source', tx, stop, cpu=1, r0=0x43040109, r1=3)
    helper = tr.one('helper', source.line, ready.line, cpu=1, lr=(0x1045C307, 0x1045B433)[tr.b])
    keys = dict(route, resume=resume, cpu1_ready=ready.line, cpu1_source=source.line, helper=helper.line,
                submit42=queued.line, deliver=call.line,
                receive=received.line, put42=put.line, get42=get.line, stage5=five.line, event8=event.line,
                transition8=entry.line, rom8=decision.line, rom12=step.line)
    stamps = dict(rx=dict(line=rx, ns=[packet['rx_ns']]*2), stop=dict(line=stop, ns=[stop_ns]*2))
    snapshots = {p.line+1: p for p in probes}
    if probes:
        for key, i in keys.items():
            if key == 'mask20':  # the flag tap filters unrelated objects, XP still runs
                start = next(j for j in range(i-1, -1, -1) if lines[j].startswith(('GR ', 'GE ')))
                require(lines[start].startswith('GR '), 'unbracketed movie flag')
                run = int(lines[start].split()[1])
                require(rr[run][2] == 0, 'wrong movie flag CPU')
                stamps[key] = dict(line=i, rr=run, ns=[rr[run][1], rr[run][5]], cpu=0)
                continue
            require(i in snapshots and lines[i].startswith('XP '), f'unbound {key}')
            p = snapshots[i]
            require([int(v, 16) for v in lines[i].split()[2:14]] == [getattr(p, k) for k in FIELDS[:12]],
                    'task snapshot does not match the trace')
            stamps[key] = dict(line=i, rr=p.run, ns=span(rr, p), cpu=p.cpu, task=p.current,
                               front=p.front, count=p.used,
                               delivery_task=dict(tcb=p.waiter, tid=p.tid, state=p.state, waitid=p.waitid,
                                                  mask=p.mask, mode=p.mode))
    states = [dict(line=r.line, event=r.r1, old=r.r7, new=r.r0,
                   ns=span(rr, snapshots[r.line]) if probes else None) for r in order]
    try:
        original = [s for s in lines if not s.startswith(('RK ', 'RT ', 'GP ', 'GT ', 'GR ', 'GE ', 'GA ', 'GF '))]
        legacy_data = phase.ledger(original, cap['inputs']['timed_exmcu'])
        phase.native(original, legacy_data, due, cap, True, image=image)
        legacy = 'PASS'
    except ValueError as exc:
        legacy = 'FAIL: '+str(exc)
    # In particular, a failed readiness prediction must not suppress the
    # state/finish checks or the measured, possibly absent file outcome.
    try:
        chain = phase.completion(tr, resume, six, hi, bool(cap['hpd_phase']['close']['mov']), True)
        completion = dict(status='PASS', path=chain)
    except ValueError as exc:
        completion = dict(status='FAIL', reason=str(exc))
    return dict(packet=packet, request=request, completion=completion, replies0208=replies, rom_visits=visits, states=states,
                events=stamps, legacy=legacy, resume_before_post=resume < route['ready_put'],
                receive_before_six=received.line < six, media=media(cap),
                delivery=delivery(tr, rr, probes, queued, call, level) if probes else None,
                work=work_queue(tr, rr, probes) if probes else None)

def pinned_setup(manifest, due, *, micro=False):
    # Revert exactly the target instance to the parent's pinned schedule.
    config = {k: v for k, v in manifest.items() if k not in ('binary', 'timer_grid')}
    config['timed_exmcu'] = sorted([[31_600_000_000 if ns == due*(1000 if micro else 1_000_000) and h == phase.origin.PUSH_SHA
                                     else ns, tag, h] for ns, tag, h in manifest['timed_exmcu']], key=lambda r: r[0])
    payload = json.dumps(config, sort_keys=True, separators=(',', ':')).encode()
    require(sha256(payload).hexdigest() == phase.INPUTS_316[manifest['build']], 'changed reference setup')


def check_fire(lines, fires, packet):
    for ns, empty, i in fires:
        row = lines[i+1].split()
        due = row[0] == 'XQ' and row[3] == 'due'
        if empty:
            require(not due, 'no-op emitted a packet')
        else:
            require(due and int(row[2]) == int(row[6]) == ns == packet['due_ns']
                    and int(row[5]) == packet['id'] and i < packet['rx_line'], 'wrong callback instance')


def findings(run, build):
    """Test the observed mechanism without making it a prerequisite for measurement."""
    delivery = run['delivery']
    if not delivery:
        return None
    e = run['events']
    steps = delivery['steps']
    waits = delivery['waits']
    rom = e['rom8']['line']
    removed, call = (steps[k]['line'] for k in ('removed', 'deliver'))
    ready = e['ready_put']['line']
    worker = e['stage6']['task']
    require(e['receive']['task'] == e['put42']['task'] == delivery['tcb'] != worker
            and all(e[k]['task'] == worker for k in ('get42', 'ready_get', 'stage4_get', 'rom8', 'rom12')),
            'delivery and work contexts do not match')
    jobs = run['work']['jobs']
    def age_at(post, get):
        job = only([j for j in jobs if j['post'] == e[post]['line'] and j['get'] == e[get]['line']],
                   'work instance')
        return job['age_ns']
    result = dict(removed_before_rom=removed < rom, work_task=worker,
                  ready_age_ns=age_at('ready_put', 'ready_get'), callback_age_ns=age_at('put42', 'get42'),
                  resume_then_post_without_close=e['resume']['line'] < ready and run['media']['close'] == 'FAIL',
                  rom_order=[[r['event'], r['old'], r['new']] for r in run['states']])
    if waits:
        masks = [128, 32, 1024, 256, 512, 64]
        callers = ([0x10390249, 0x1039049F, 0x103903D3, 0x10390367, 0x103902CB, 0x103906E3]
                   if build == 'C1.70' else
                   [0x1038F535, 0x1038F78B, 0x1038F6BF, 0x1038F653, 0x1038F5B7, 0x1038F9CF])
        result['six_wait_chain'] = ('PASS' if
            [(w['mask'], w['caller']) for w in waits] == list(zip(masks, callers))
            and all(removed < w['lines'][0] < w['lines'][1] < w['lines'][2] < w['lines'][3] < call
                    for w in waits) else 'FAIL')
        result['rom_during_wait_before_wake'] = [w['mask'] for w in waits if w['lines'][0] < rom < w['lines'][1]]
    return result


def observe(directory, master, arm, level):
    due, _ = ARMS[arm]
    binary = ELF[level]
    cap = phase.origin.capture(directory, master, 'hpd-late', binary=binary, grid_deadline=due)
    require(cap['host'] == 'PASS' and 'hpd_phase' in cap, 'unmatched run')
    plan = schedule(cap['inputs']['timer_grid'], arm, level)
    pinned_setup(cap['inputs'], due)
    raw = directory.with_suffix('.log').read_bytes()
    require(sha256(raw).hexdigest() == cap['log'], 'log changed during read')
    lines = raw.decode().splitlines()
    lines = lines[lines.index("Case: "+cap['inputs']['build']+" record")+1:]
    rr, probes, fires = clocks(lines, plan, level)
    r = timeline(cap, lines, rr, probes, level, master.read_bytes(), due*1_000_000)
    check_fire(lines, fires, r['packet'])
    r.update(log=cap['log'], inputs=cap['inputs'], fires=fires, level=level,
             switches=sum(a[2] != b[2] for a, b in zip(rr, rr[1:])), runs=len(rr), probes=len(probes),
             rr_sha256=sha256(json.dumps(rr).encode()).hexdigest(),
             files={f: sha256((directory/'replay'/'record'/f).read_bytes()).hexdigest()
                    for f in ('ddc.jsonl', 'events.jsonl')})
    r['findings'] = findings(r, cap['inputs']['build'])
    return r, lines, rr, cap


def key(arm, build, level):
    return {'tasks': '', 'minimal': 'm', 'waits': 'w', 'source': 's'}[level]+arm+build.replace('C1.', '1')


def projection(lines, scheduler):
    tags = ('RK ', 'RT ', 'GP ', 'GT ', '{"arm"') + (() if scheduler else ('GR ', 'GE ', 'GA ', 'GF '))
    return [s for s in lines if not s.startswith(tags) and ' of wall time for ' not in s]


def first_difference(a, b):
    for index, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return [index, x, y]
    i = min(len(a), len(b))
    return None if len(a) == len(b) else [i, *[rows[i] if i < len(rows) else None for rows in (a, b)]]


def contrast(left, right):
    a, la, ra, _ = left
    b, lb, rb, _ = right
    require(a['log'] != b['log'] and a['level'] == b['level'], 'self or crossed observers')
    def common(r):
        settings = r['inputs'].copy()
        due = settings.pop('timer_grid')['deadline_ms']
        settings['timed_exmcu'] = [[0 if t == due*1_000_000 and h == phase.origin.PUSH_SHA else t, tag, h]
                                   for t, tag, h in settings['timed_exmcu']]
        return settings
    require(common(a) == common(b), 'uncontrolled packet or setup difference')
    return dict(first_rr=first_difference(ra, rb),
                first_wire=first_difference(*[[s for s in lines if s.startswith('XQ ')] for lines in (la, lb)]),
                first_native=first_difference(*[[s for s in lines if s.startswith('XP ')] for lines in (la, lb)]),
                first_projected=first_difference(projection(la, False), projection(lb, False)),
                same_delivery_order=a['receive_before_six'] == b['receive_before_six'],
                same_close=a['media']['close'] == b['media']['close'])


def paired(left, right, scheduler=True):
    a, la, _, ca = left
    b, lb, _, cb = right
    def common(cap):
        setup = {k: v for k, v in cap['inputs'].items() if k not in ('binary', 'timer_grid')}
        return dict(cap, log=None, inputs=setup)
    require(a['log'] != b['log'] and a['level'] != b['level'] and a['files'] == b['files']
            and common(ca) == common(cb) and projection(la, scheduler) == projection(lb, scheduler),
            'observer difference, mixed capture or self-comparison')


def replay(root, depth, master, build, fine):
    variants = {}
    reports = {}
    contrasts = {}
    controls = {}
    suffix = build.replace('C1.', '1')
    def capture(arm, level):
        name = key(arm, build, level)
        current = observe(root/name, master, arm, level)
        require(current[0]['inputs']['build'] == build, 'wrong grid build')
        reports[name] = current[0]
        return current

    for arm in 'ABCD':
        original = variants[arm] = capture(arm, 'tasks')
        if arm in 'AB':
            due = ARMS[arm][0]
            strict = phase.ARMS[due//100]
            cap, lines, files = phase.observe(depth/('d'+str(due//100)+'-'+suffix), master, strict, 'depth')
            require(bool(cap['hpd_phase']['close']['mov']) == (arm == 'A')
                    and original[0]['legacy'] == 'PASS', 'changed parent result')
            phase.native(lines, phase.ledger(lines, cap['inputs']['timed_exmcu']), due*1_000_000,
                         cap, True, image=master.read_bytes())
            paired((dict(log=cap['log'], files=files, level='depth'), lines, [], cap), original, False)
            controls[arm] = cap['log']
        else:
            for level in ('minimal', 'waits'):
                paired(original, capture(arm, level))
    for a, b in ('AC', 'BD', 'CD'):
        contrasts[a+b] = contrast(variants[a], variants[b])
    if fine:
        # Fixed five-slot grid. Compare within this series only. No threshold fit.
        previous = None
        for due in FINE if build == 'C1.70' else FINE[:3]:
            arm = str(due)
            current = capture(arm, 'waits')
            if due == 31825:
                paired(current, capture(arm, 'minimal'))
            if previous:
                contrasts[f'{due-25}:{due}'] = contrast(previous, current)
            previous = current
    require(len({r['log'] for r in reports.values()}) == len(reports), 'reused guest')
    return dict(build=build, controls=controls, runs=reports, contrasts=contrasts)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=('C1.70', 'C1.62'))
    for field in ('root', 'depth', 'master'):
        parser.add_argument(field, type=Path)
    parser.add_argument('--fine', action='store_true')
    args = parser.parse_args()
    print(json.dumps(replay(args.root, args.depth, args.master, args.build, args.fine), sort_keys=True))
