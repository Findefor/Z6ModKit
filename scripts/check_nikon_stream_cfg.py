"""Audit the lane, history merge and last two frame owners in one cold guest."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from analyze_frame_producer import BUILDS, CFG, RAM
from check_nikon_job_route import LINKS, overlap as check_overlap, submissions
from check_nikon_lane import Event, SITES as LANE, events
from check_nikon_producer import (EDGE, KEYS, cycles, ddc, fidelity, frames, master, observed,
                                  one, order, pick, require, windows)
from nikon_stream_cfg_probe import SITES
from run_nikon_producer import OWNER, TASK
from trace_mipu_wait import (CLEAR, SET, WAIT, NativeFlags, SITES as KERNEL, R0, R1, R2, R4, R5, R7,
                             REGISTRATION, WaitTrace, code_hooks, initialise, registers, word)

# Runtime return addresses including the Thumb bit. The first is a call
# to disable(0,1,0) in the display worker, not the earlier START resolver.
LINK = {'C1.62': (0x105402eb, 0x1054019d, 0x10315731, 0x103214d3),
        'C1.70': (0x10543e63, 0x10543d15, 0x103160a5, 0x10321e47)}
SCHEDULE = {'O': 'single_162', 'L': 'cross', 'S': 'same_pair'}
LOG = 0x10000


def terminal_rom(t, build):
    """Native single-task event service, synthetic ready bits. No guest I/O or timeout."""
    kernel = KERNEL[build]
    flags = NativeFlags(t, kernel)
    create, size = kernel.image_creators[0]
    context = REGISTRATION[build].handler_context
    event = context+0x1c
    delta = 0 if build == 'C1.62' else 0x13c
    put = 0x1035c41c if build == 'C1.62' else 0x1035d374
    require(word(t, 0x1026aa80+delta)-0x50 == event and word(t, 0x10266508+delta) == context,
            'different event destination')
    results = []
    # Fresh kernel objects and work each time. Hold bit 25 constant in
    # the first two trials. Only the manager's own code sets bit 31.
    for expected in (0x22400000, 0xa2400000, 0xa0400000):
        terminal = bool(expected & 0x80000000)
        t.run(create, stop=create+size)
        handle = word(t, event)
        work, frame = RAM+0xa000+len(results)*0x100, RAM+0xb000
        t.put(work+0xc, 'I', frame)
        t.put(frame+0xd, 'B', 21)
        t.put(frame+0x30, 'I', 1)
        require(not word(t, work+4) and not flags.bits(handle), 'dirty control')
        t.run(put, event, expected & 0x7fffffff)
        if terminal:
            t.run(0x10266108+delta, stop=0x1026612a+delta)
            require(flags.calls[-1][1] == SET and flags.calls[-1][2][:2] == (handle, 0x80000000),
                    'missing abort bit')
        bits = flags.bits(handle)
        t.run(0x1026a810+delta, work, stop=(0x1026a94c if terminal else 0x1026a8e8)+delta)
        (_, wait, args, timeout), (_, clear, cleared, _) = flags.calls[-2:]
        require(wait == WAIT and args[:3] == (handle, 0x82000000, 1) and timeout == 1000
                and bits == word(t, args[3]) == expected
                and clear == CLEAR and cleared[:2] == (handle, 0xfdffffff)
                and flags.bits(handle) == bits & ~0x02000000 and word(t, work+4) == int(terminal),
                'different event service, readback or gate')
        t.run(0x1026aed6+delta, work, stop=(0x1026af86 if terminal else 0x1026aef0)+delta)
        t.run(0x1026b0a4+delta, work, stop=(0x1026b0d0 if terminal else 0x1026b0b4)+delta)
        results.append([hex(bits), word(t, work+4)])
    return results


def compare_rom(image, build):
    """Separate synthetic controls, not additional guest observations or a REC replay."""
    require(__debug__ and sha256(image).hexdigest() == BUILDS[build][0], 'unexpected master')
    t = WaitTrace(image, BUILDS[build][1])
    initialise(t, REGISTRATION[build])
    start = SITES['merge35'][int(build == 'C1.62')]
    d = word(t, start-0x36)
    require(d == (0xc18685f0 if build == 'C1.62' else 0xc1868a70), 'wrong dispatcher')
    bulk = 0x103549d0 if build == 'C1.62' else 0x1035590c
    t.run(bulk, stop=bulk+12)
    keys, values, n = registers(t.cpu, R0, R1, R2)
    require(n == 222 and t.unpack(keys+0x234, '2I') == (0x1688, 0x16bf)
            and values == (0xc23bfa34 if build == 'C1.62' else 0xc23c26d4),
            'different 1688 bulk field')
    history, prior = d+0x80, RAM+0x5000
    store = start-0x35e
    restore = start+0x6e
    results = []
    for flags, pending, mode in ((5, 0, 21), (1, 0, 10), (5, 1, 10)):
        t.put(d+3, '2B', 21, 21)
        t.put(d+0x12, 'B', 3)
        t.put(d+0x29, 'B', 0)
        t.put(history+8, '2I', prior, pending)
        for cfg, ac, tone in ((CFG, flags, 1), (prior, 5, LOG)):
            t.put(cfg, 'B', 1)
            t.put(cfg+0xac, 'I', ac)
            t.put(cfg+0x46c, 'I', tone)
            t.put(cfg+0x4d4, '5B', 4, 1, 4, 4, 1)
        # Use the extended guest's D+29 for the pre-merge predicate.
        # All other compared format fields here are synthetic and equal.
        regs = ((R4, history), (R5, d), (R7, CFG))
        t.run(start, stop=store+0xc6, regs=regs)
        require(registers(t.cpu, R0) == (int(flags == 1),), 'different format predicate')
        # Separate the historical #108 control (synthetic forced merge
        # input, not a reconstruction of actual dispatcher state).
        t.put(d+4, 'B', 0)
        t.put(d+0x29, 'B', 5)
        hits = []

        def see(cpu, pc, width, unused):
            if pc == store:
                hits.append(('field', *registers(cpu, R4, R5, R0)))
            else:
                hits.append(('restore', *registers(cpu, R0, R1), word(t, prior+0xac)))

        expected = [('field', CFG, prior, flags)]
        if not pending:
            expected.append(('restore', prior, CFG, flags))
        with code_hooks(t, {store: see, restore: see}):
            t.run(start, stop=start+(0xdc if mode == 21 else 0xbe),
                  regs=regs)
        require(hits == expected and word(t, CFG+0xac) == word(t, prior+0xac) == flags
                and word(t, prior+0x46c) == LOG and word(t, CFG+0x46c) == (1 if pending else LOG)
                and t.unpack(d+3, '2B') == (mode, 0 if mode == 21 else 21), 'wrong merge or mode')
        results.append([flags, pending, word(t, CFG+0x46c), mode])
    return dict(merge=results, terminal=terminal_rom(t, build))


def disable(lane, build):
    """Only one outstanding update across these two different message pointers."""
    s = LANE[build]
    tags = 'api callback packet update template stored'.split()
    seq = [r for r in lane if r.tag in tags and r.low >= EDGE]
    require([e.tag for e in seq] == tags, 'missing or competing lane event')
    api, callback, packet, update, store, after = [r.args for r in seq]
    require(api == (0, LINK[build][0], 0, 1, 0) and callback == (0, callback[1], 2)
            and packet == (0, packet[1], s.disable | 1, 2) and callback[1] and packet[1]
            and update == (s.disable+0x53, 2, 0) and store == (10, s.template, 2, 0, 5, 1)
            and after == (s.template, 1), 'unconfirmed mask-2 clear')
    return seq[0], seq[-1]


def block(group, cfg, template, flags, tone):
    sig = (flags, 0, tone, 0x04040104, 1080)
    require([(e.tag, e.args) for e in group] == [
        ('copy', (cfg+0xac, template, 0x428, flags)), ('copied', (cfg+0xac, flags)),
        ('snapshot', (13, cfg, *sig)), ('snapshot', (14, cfg, *sig))],
        'no contiguous copy and matching pre/post-filter CFG')


def restore(group, cfg, prior, flags, sp):
    require(len(group) == 2 and prior and cfg and prior != cfg, 'missing full transfer')
    sig = (flags, 0, LOG, 0x04040104, 1080)
    require([(e.tag, e.args) for e in group] == [
        ('bridge', (29, cfg, prior, 0x2f90, *sig)), ('bridge', (30, cfg, prior, sp-32, *sig))],
        'different history source, destination, stack or tone')


def witness(rows, a, b, prior, flags):
    """Direct reads only in the extended observer. Do not assign them to archived O."""
    group = [r for r in rows if a['t'] < r['t'] < b['t'] and r['tag'] in SITES]
    require([r['tag'] for r in group] == ['merge35', 'restore35'], 'missing merge probes')
    m, r = group
    cfg = a['regs'][0]
    h = b['regs'][4]
    require(m['regs'][4:6] == [h, b['regs'][5]] and m['regs'][7] == cfg
            and r['regs'][:2] == [prior, cfg] and r['regs'][8] == h
            and all(s['cpu'] == 0 and s['tone35'] == 0 and
                    s['control35'] == [21, 21, 0, 0, 0, 0] and s['history35'] ==
                    [h, 0, 0, prior, 5 if s in (a, m) else flags, LOG] and
                    s['new35'] == [cfg, flags, LOG if s is b else 1]
                    for s in (a, m, r, b)), 'merge direction, pending frame or tone')
    order(a, m, r, b)


def pairs(rows, lane, clear, release, update, instrumented):
    """Bind the two independent ledgers by time bounds AND actual pointers."""
    modes = [s for s in pick(rows, 'mode_input') if clear < s['t'] < release]
    transfers = [e for e in lane if e.tag in ('copy', 'copied', 'snapshot', 'bridge')
                 and clear <= e.low and e.high <= release]
    count, first = (19, 150) if instrumented else (17, 155)
    require(len(modes) == 2*count+1 and len(transfers) == count*6 and
            all(r['cpu'] == 0 and r['0x1688'] == 0 and
                r['phase'] == (2 if instrumented and i < 2 else 3)
                for i, r in enumerate(modes)), 'comparison coverage')
    refreshed = [r for r in pick(rows, 'refresh') if r['frame34'][2] == 21]
    prior = transfers[4].args[2]
    for n in range(count):
        final = n == count-1
        flags = 1 if final else 5
        a, b = modes[2*n:2*n+2]
        cfg = a['regs'][0]
        group = transfers[n*6:n*6+6]
        block(group[:4], cfg, LANE['C1.62'].template, flags, 1)
        restore(group[4:], cfg, prior, flags, b['regs'][13])
        require(a['regs'][14] == 0x10315731 and b['regs'][14] == 0x10321d2b
                and b['regs'][0] == b['regs'][7] == cfg and b['regs'][5] == 0xc18685f0
                and a['config'] == [1, 0, 0, flags, 1, 0, 0, 1]
                and b['config'] == [1, 0, 0, flags, 0, 1, 0, 1]
                and a['regs'][13]+0xa8 == b['regs'][13] and b['regs'][4] == b['regs'][8] == 0xc1868670
                and group[3].high <= a['t'] < group[4].low <= group[5].high <= b['t']
                and (b['t'] < update.low if not final else update.high <= group[0].low),
                'unbound transfer or lane time')
        if instrumented:
            witness(rows, a, b, prior, flags)
        # A three-address rotation is not enough. Exclude another observed
        # construction of this address before the first matching refresh.
        uses = [r for r in refreshed if r['t'] > b['t'] and r['frame34'][6] == cfg]
        if final:
            require(not uses, 'changed CFG reused by old stream')
            continue
        require(uses and uses[0]['frame34'][1] == first+n and
                not any(e.tag == 'copy' and e.args[0] == cfg+0xac and
                        b['t'] <= e.low < uses[0]['t'] for e in lane), 'reused or missing CFG')
        if instrumented:
            f = uses[0]['frame34']
            issued = one([s for s in rows if b['t'] < s['t'] < uses[0]['t'] and
                          s['tag'] == 'factory35' and s['regs'][6] == cfg], 'factory35')
            require(issued['cpu'] == 0 and issued['regs'][4] == f[0]
                    and issued['factory35'] == f[:3]+f[6:9], 'not the issued frame')
    require(modes[-1]['regs'][14] == 0x103214d3 and modes[-1]['regs'][0] == cfg
            and modes[-1]['config'] == b['config'], 'changed path')
    return dict(pairs=count, prior=hex(prior), last_cfg=hex(cfg), compare_entry=b['t'], changed=modes[-1]['t'])


def preview_control(rows, lane, build, release, request, clear):
    """L and S switch paths before the lane request; not O with different timestamps."""
    _, _, initial, changed = LINK[build]
    before = [r for r in pick(rows, 'mode_input') if r['t'] < release['t']]
    a, b = before[-2:]
    order(a, b, clear if build == 'C1.70' else release, release if build == 'C1.70' else clear)
    require(a['regs'][14] == initial and b['regs'][14] == changed and
            a['regs'][0] == b['regs'][0] != 0 and
            all(r['cpu'] == 0 and r['phase'] == 0 and r['0x1688'] == 1 and
                r['config'] == [1, 0, 0, 5, 0, 1, 0, 1] for r in (a, b)) and
            release['t'] < request.low, 'not a pre-disable preview change')
    copies = [e for e in lane if e.tag in ('copy', 'copied', 'snapshot', 'bridge') and
              before[-3]['t'] <= e.low and e.high <= b['t']]
    block(copies, a['regs'][0], LANE[build].template, 5, LOG)
    require(copies[-1].high <= a['t'], 'late preview snapshot')
    return dict(preview_path=b['t'], release=release['t'])


def manager_handoff(live, release, build):
    """The posted state contains the old mode. Check the stack and the consumer too."""
    i = int(build == 'C1.62')
    target, phase = (10, 3) if i else (21, 0)
    before = [r for r in live if r['t'] < release['t']]
    select = pick(before, 'mode_input')[-1]
    manager = [r for r in before if select['t'] < r['t']]
    post, mode, teardown = (one(manager, tag) for tag in ('post34', 'mode34', 'teardown34'))
    take = one([s for s in manager if s['regs'][4] & 0x8000], 'take34')
    order(select, post, take, mode, teardown, release)
    stack = post['task_stack']
    require(select['regs'][14] == LINK[build][3] and select['regs'][13] == post['regs'][13]+0x50
            and stack[9:11] == [(0x103d3045, 0x103d2215)[i], select['regs'][0]]
            and stack[12] == stack[20] == target and stack[19] == (0x10321f1b, 0x103215a7)[i]
            and post['task34'] == [2, 21, 2, 21]
            and post['regs'][:2] == [(0xc237a754, 0xc2377ad4)[i], 0x8000]
            and all(s['cpu'] == 0 and s['phase'] == phase for s in
                    (select, post, take, mode, teardown, release))
            and all(s['task34'] == [4, target, 2, 21] for s in (take, mode, teardown))
            and mode['regs'][:2] == [21, 1], 'different manager command or selector')
    return dict(post=post['t'], take=take['t'], target=target)


def preview_witness(live, release):
    """C1.70 G2 only: distinguish the same-mode rebuild from a 21-to-10 comparison."""
    before = [r for r in live if r['t'] < release['t']]
    a, b = pick(before, 'mode_input')[-2:]
    m = one(before, 'merge35')
    cfg = a['regs'][0]
    h = 0xc1868af0
    order(a, m, b, one(before, '0x1688'), one(before, 'post34'), release)
    require(not pick(before, 'changed35') and not pick(before, 'restore35') and
            m['regs'][4:6] == [h, h-0x80] and m['regs'][7] == cfg and
            a['regs'][13]+0xa8 == m['regs'][13] == b['regs'][13]+0xe0 and
            all(r['cpu'] == 0 and r['tone35'] == 1 and r['control35'] == [21, 21, 0, 0, 0, 0]
                and r['history35'] == [h, 0, 0, 0xc3c57040, 5, LOG]
                and r['new35'] == [cfg, 5, LOG] for r in (a, m, b)), 'not same-mode preview')
    return dict(merge=m['t'])


def preview_tail(live, release, instrumented):
    """S and G2 both finish two unmarked preview frames. Only G2 observes work+4."""
    following = [r for r in pick(live, 'refresh') if r['t'] > release['t']]
    first, last, restart = following[:3]
    require(restart['frame34'][1:5] == [1, 10, 0, 0]
            and not any(r['frame34'][2] == 21 for r in following[2:]), 'not the next preview')
    tail = [r for r in live if release['t'] < r['t'] < restart['t']]
    wait = one([r for r in tail if r['regs'][14] == LINKS['C1.70'][1]], 'job_input')
    order(release, first, wait, last)
    require(not pick(tail, 'submit34') and wait['cpu'] == 1 and
            wait['regs'][5:7] == [first['frame34'][0], first['regs'][0]] and
            all(frame['cpu'] == frame['phase'] == 0 and
                frame['frame34'][1:5] == [131+i, 21, 0, 0] and frame['frame34'][7:] == [5, LOG, 1]
                for i, frame in enumerate((first, last))), 'wrong preview tail')
    result = dict(preview_frames=[first['t'], last['t']], wait=wait['t'], next_mode10=restart['t'])
    if instrumented:
        x, y = pick(tail, 'node77_35')
        order(first, x, wait, last, y)
        for i, (frame, cb) in enumerate(((first, x), (last, y))):
            require(cb['cpu'] == 1 and cb['phase'] == 0 and
                    cb['regs'][:3] == [frame['regs'][0], 0x1026b013, 0xc2bb10ac] and
                    cb['node35'] == frame['frame34'][:5]+[i, 0], 'foreign preview callback')
        result.update(skipped=y['t'])
    return result


def extended(live, accepted, release):
    changed, stop = one(live, 'changed35'), one(live, 'finished')
    require(changed['control35'] == [10, 21, 0, 0, 0, 0] and changed['regs'][0] == 10 and
            changed['new35'] == [0xc3c5d040, 1, LOG] and accepted['0x1688'] == 0, 'not G')
    refresh = [r for r in pick(live, 'refresh') if r['frame34'][3] == 1]
    sends = pick(live, 'submit34')
    require([r['frame34'][1] for r in refresh] == list(range(151, 168)), 'G tail coverage')
    submissions(refresh[:-1], sends, 'C1.62', 21)
    tail = [r for r in live if refresh[-2]['t'] < r['t'] < stop['t']]
    good, skip = pick(tail, 'node77_35')
    for error, frame, callback in ((0, refresh[-2], good), (1, refresh[-1], skip)):
        require(callback['cpu'] == 1 and callback['regs'][:3] ==
                [frame['regs'][0], 0x1026aed7, 0xc2bb0f00] and
                callback['node35'] == frame['frame34'][:5]+[error, 0], 'changed node 77 owner')
    order(accepted, changed, release, refresh[-2], good, sends[-1], refresh[-1], skip, stop)
    require(not any(r['tag'] == 'job_input' and r['regs'][14] == LINKS['C1.62'][1]
                    and r['t'] > skip['t'] for r in tail), 'late wait')
    return dict(accepted=accepted['t'], release=release['t'], changed_store=changed['t'],
                stop=stop['t'], last_submit=sends[-1]['t'], skipped=skip['t'])


def cg_rows(lines):
    """TCG reads are unclocked. Use neighboring TP bounds within a single record case."""
    out, pending = [], []
    clock = 0
    for line in lines:
        if line.startswith('CG35 '):
            _, tag, *fields = line.split()
            require(len(fields) == {'cfg': 20, 'frame': 8, 'work': 13}.get(tag), 'bad CG35')
            pending.append((tag, tuple(int(s, 16) for s in fields)))
        if line.startswith('TP '):
            now = int(line.split()[1])
            require(now >= clock, 'backwards TP')
            out.extend(Event(tag, args, clock, now) for tag, args in pending)
            pending.clear()
            clock = now
    require(out and not pending, 'missing CG35 or unbounded last sample')
    return out


def cg_pair(group, prior, cfg, flags, final):
    # Pre-STR on the field copy, pre-BL on the full restore, post-STRB
    # only when dispatch changes. Packed little-endian D+3 / D+4.
    sites = [0x10321c76, 0x10321918, 0x10321ce4] + [0x10321d34]*final
    h, d = 0xc1868670, 0xc18685f0
    require([e.args[1] for e in group] == sites, 'missing, repeated or reordered CG35')
    for i, e in enumerate(group):
        cpu, site, a, b, r4, r5, r8, mode, *fields = e.args
        require(cpu == 0 and mode == (0x150a if i == 3 else 0x1515) and
                fields == [0, 0, 0, 0, 0, prior, 5 if i < 2 else flags, LOG,
                           cfg, flags, LOG if i == 3 else 1, 0], 'CG35 history or field')
        if i == 0:
            require((r4, r5) == (h, d), 'wrong dispatcher')
        elif i == 1:
            require((a, r4, r5) == (flags, cfg, prior), 'wrong +AC owner')
        elif i == 2:
            require((a, b, r8) == (prior, cfg, h), 'wrong restore owner')
        else:
            require((a, b, r4, r5) == (10, 21, h, d), 'wrong mode comparison')


def cg_nodes(group, refresh, failed):
    """Distinguish a missing callback from an entered callback with work+4 set."""
    sites = [0x1026a8e4]*failed + [0x1026aed6, 0x1026b0a4]
    require([e.args[1] for e in group] == sites, 'missing, repeated or reordered work')
    w = refresh['regs'][0]
    for e in group:
        cpu, pc, work, error, skip, *tail = e.args
        require(cpu == 1 and w == work and not skip and tail[:5] == refresh['frame34'][:5],
                'foreign node or frame')
        if pc == 0x1026a8e4:
            require(not error and tail[5:7] == [0xa0400000, 1], 'not the negative wait result')
        else:
            require(tail[5] == work and error == int(failed), 'wrong callback argument or gate')


def cg_tail(lines, rows, extra, frames, clocks):
    marked = [r for r in frames if r['frame34'][3] == 1]
    work = [e for e in extra if e.tag == 'work' and e.args[7:9] == (21, 1)]
    active = [r for r in rows if marked[0]['t'] < r['t'] < clocks['stop']]
    waits = [r for r in pick(active, 'job_input') if r['regs'][14] == LINKS['C1.62'][1]]
    sends = pick(active, 'submit34')
    require(len(work) == 41 and len(marked) == 20 and len(waits) == len(sends) == 19,
            'missing node coverage')
    for i, refresh in enumerate(marked):
        failed = i == len(sends)
        group = work[2*i:2*i+2+failed]
        cg_nodes(group, refresh, failed)
        require(refresh['t'] < group[0].low and group[-1].high < clocks['stop'], 'late callback')
        if not failed:
            require(group[0].high == waits[i]['t'] < group[1].low and
                    group[1].high == sends[i]['t'], 'unbound node wait or submit')
    # The translated task probe samples +4/+5 *after* servicing bit 16.
    # It does not sample the event-flag set instruction itself.
    end, = [i for i, s in enumerate(lines) if s.startswith('MP34 %d end ' % clocks['end'])]
    last, = [i for i, s in enumerate(lines) if s.startswith('TP %d stop ' % marked[-1]['t'])]
    scope = [tuple(int(w, 16) for w in s.split()[1:]) for s in lines[end:last]
             if s.startswith(('SC35 102e6d78 ', 'SC35 103ce27c '))]
    drain, task = scope
    require(drain[:6] == (0x102e6d78, 1, 0xa0401, 0x1502, 3, 3) and
            task[:6] == (0x103ce27c, 0, 0xa0401, 0, 3, 3) and
            task[10:12] == (0x10000, 0xc2377af4) and task[20] == 0x103cd95f,
            'different terminal manager or unsatisfied release')
    return dict(wait_mask=hex(work[-3].args[10]), skip=[work[-3].low, work[-1].high],
                callbacks=len(marked))


def event_wait(samples, refresh, result, event, handle):
    """W: bind the frame and work across one kernel wait and both output reads."""
    call, ret, load = samples
    output = call[19]+0x430
    command = 0x1502 if refresh['frame34'][1] == 169 else 0
    frame = refresh['frame34'][0]
    work = refresh['regs'][0]
    for pc, hit in zip((0x1026a8bc, 0x1026a8c0, 0x1026a8dc), samples):
        require(hit[:6] == (pc, 1, 0xa0401, command, 3, 3) and hit[19] == call[19] and
                hit[10:13] == (frame, work, 1), 'different wait owner or task')
    require(call[6:10] == (event, 0x82000000, output, 1000) and call[20] == 0x1029a553
            and call[21:] == (event, 1, handle) and ret[6] == 1
            and ret[18] == WAIT and load[18] == CLEAR
            and ret[21:] == load[21:] == (output, 1, result),
            'wrong wait arguments, status or output buffer')


def event_transition(lines, frames, clocks):
    """W only. Do not assign the manager's SET or the successful waits to X or O."""
    previous, final = frames[-2:]
    require([f['frame34'][1] for f in (previous, final)] == [169, 170], 'different tail')
    first, = [i for i, s in enumerate(lines) if s.startswith('TP %d stop ' % previous['t'])]
    last, = [i for i, s in enumerate(lines) if s.startswith('TP %d ' % clocks['skip'][1])]
    pcs = (0x1026a8bc, 0x1026a8c0, 0x1026a8dc, 0x102e6d78, 0x103ce270, 0x10266108,
           0x10266126, 0x103ce27c)
    prefix = tuple('SC35 %x ' % pc for pc in pcs)
    samples, order_seen = [], []
    for line in lines[first:last]:
        if line.startswith(prefix):
            hit = tuple(int(w, 16) for w in line.split()[1:])
            samples.append(hit)
            order_seen.append(hit[0])
        elif line.startswith('CG35 work '):
            order_seen.append(int(line.split()[3], 16))
        elif line.startswith('TP '):
            time = int(line.split()[1])
            if time in (clocks['last_submit'], 37385332760, final['t'], clocks['skip'][0]):
                order_seen.append(time)
        elif line.startswith('MP34 %d end ' % clocks['end']):
            order_seen.append(clocks['end'])
    require(order_seen == [*pcs[:3], 0x1026aed6, 0x1026b0a4, clocks['last_submit'],
                           clocks['end'], pcs[3], 37385332760, *pcs[4:], final['t'],
                           clocks['skip'][0], *pcs[:3], 0x1026a8e4, 0x1026aed6, 0x1026b0a4],
            'missing, repeated or reordered manager, wait or callback')
    branch, enter, setter, done = samples[4:8]
    event, handle = 0xc1864360, 0x1000184
    require(all(s[1:6] == (0, 0xa0401, 0x1502, 3, 3) for s in (branch, enter, setter))
            and branch[10:12] == done[10:12] == (0x10000, 0xc2377af4)
            and branch[19] == done[19] == enter[19]+16 == setter[19]+40
            and enter[6] == 2 and enter[10] == 0xc1864858 and enter[20] == 0x103cd883
            and setter[6:8] == (event, 0x80000000) and setter[10:12] == (event-0x1c, 0x80000000)
            and setter[21:] == (event, 1, handle), 'wrong terminal SET or manager stack')
    results = [0x22c00000, 0xa0400000]
    event_wait(samples[:3], previous, results[0], event, handle)
    event_wait(samples[-3:], final, results[1], event, handle)
    return dict(set_bracket=[37385332760, final['t']], event_handle=hex(handle),
                wait_results=list(map(hex, results)))


def cg_trace(lines, rows, clocks, inner=False):
    extra = cg_rows(lines)
    clear, release = clocks['clear'], clocks['release']
    changes = [r for r in extra if r.tag == 'cfg' and clear <= r.low and r.high <= release]
    modes = [s for s in pick(rows, 'mode_input') if clear < s['t'] < release]
    issued = [r for r in extra if r.tag == 'frame' and clear <= r.low and r.high <= release]
    frames = [r for r in pick(rows, 'refresh') if r['frame34'][2] == 21]
    n = clocks['pairs']
    require(len(changes) == 3*n+1 and len(issued) == n-1, 'CG35 coverage')
    for i in range(n):
        final = i == n-1
        a, b = modes[2*i:2*i+2]
        group = changes[3*i:3*i+3+final]
        cfg = a['regs'][0]
        cg_pair(group, int(clocks['prior'], 16), cfg, 1 if final else 5, final)
        require(a['t'] <= group[0].low and group[2].high <= b['t'], 'unbound witness')
        if final:
            require(b['t'] <= group[3].low and group[3].high <= modes[-1]['t'], 'unbound change')
        else:
            refresh = frames[-(n-1)+i]
            f = refresh['frame34']
            require(issued[i].args == (0, *f[:3], cfg, cfg, 5, LOG) and
                    b['t'] <= issued[i].low and issued[i].high <= refresh['t'], 'unbound frame')
    result = cg_tail(lines, rows, extra, frames, clocks)
    if inner:
        result.update(event_transition(lines, frames, dict(clocks, **result)))
    return result


def no_restart(lines, loads):
    # G has a terminal channel, unlike the archived restart arms. Do not
    # relax cycles() to fit the instrumented run.
    setup, = [e for e in loads if e[0] > 31500000000]
    rows = [s.split() for s in lines if s.startswith('MP34 ') and
            int(s.split()[1]) > 31500000000 and s.split()[2:5] != ['tick', '0', '0']]
    require([r[2:] for r in rows] == [['run', '0', '1', '0'], ['tick', '0', '1', '1'],
                                    ['end', '0', '1', '1']] and rows[1][1] == rows[2][1],
            'expected one terminal stream')
    halt, = [s.split() for s in lines if s.startswith('IO34 expeed6.mipu 1 ') and
             int(s.split()[3]) > 31500000000 and s.split()[4:7] == ['84', '00000000', '1036b928']]
    require(setup[1] < int(rows[0][1]), 'late log setup')
    return dict(name=setup[2], t=int(rows[0][1]), off=dict(t=int(halt[3])), end=int(rows[2][1])), None


def inspect(root, arm, instrumented=False):
    build = 'C1.70' if arm == 'S' else 'C1.62'
    require(not instrumented or arm in ('O', 'S'), 'G or G2 requires the paired key schedule')
    extra = {**OWNER, **TASK, **SITES} if instrumented else {}
    wire = arm if arm in ('X', 'W') else None
    if wire:
        from check_nikon_stream import INNER, WIRE, envelope
        cfg, folder, lines, rows = envelope(root)[:4]
        require(cfg['binary'] == (INNER if wire == 'W' else WIRE) and cfg['build'] == build, 'wrong TCG observer')
        arm = 'O'
    else:
        cfg, folder, lines, rows = observed(root, build, extra)
    image = master(folder, build)
    run = json.loads((folder/'run.json').read_text())
    require(sha256(image).hexdigest() == BUILDS[build][0] and cfg['arm'] == 'drop'
            and cfg['settings'] == list(map(list, ddc.request(1, 10, 'nlog')))
            and cfg['schedule'] == SCHEDULE[arm] and run['keys'] == KEYS[SCHEDULE[arm]]
            and [l for l in lines if l.startswith('LAB-HPD ')] ==
            ['LAB-HPD 1 22000', 'LAB-HPD 0 36000'] and ddc.host_status(cfg) == 'PASS',
            'wrong master, host or input')
    lane = events(lines)
    request, committed = disable(lane, build)
    live = [r for r in rows if r['t'] >= EDGE]
    release = next(r for r in pick(live, 'stream_end') if r['regs'][0] == 9)
    require(release['phase'] == (3 if arm == 'O' else 0) and release['registered9'] == 1
            and release['regs'][4] == 21 and release['regs'][14] == LINKS[build][-1]+6,
            'not the original mode-21 registration')
    fall, depth, clear = [one(live, k) for k in ('0x3300', '0x16a5', '0x1688')]
    updates = [s for s in live if s['t'] < request.low]
    display = pick(updates, 'dispatch_in')[-1]
    require(display['stack'][9] == LINK[build][1] and display['stack'][10] & 0x2000 and
            fall['0x3300'] == clear['0x1688'] == 0 and depth['0x16a5'] == 1 and
            one(updates, 'done')['collector'] == [[0x16a5, 0x1688], [1, 0]],
            'wrong display call or property update')
    order(fall, one(updates, 'done'), depth, clear)
    clocks = dict(clear=clear['t'], display=display['t'], request=[request.low, request.high],
                  committed=[committed.low, committed.high])
    if arm == 'O':
        start, link = pick(updates, 'dispatch_in')
        accepted = one(live, 'accepted')
        if instrumented:
            order(start, one(updates, 'done'), depth, clear, accepted, link)
        else:
            order(accepted, start, one(updates, 'done'), depth, clear, link)
        require(clear['snap'] == [0, 0, 1, 0] and start['stack'][9] == 0x1053e155 and
                [r['keys'] for r in pick(updates, 'resolve')] == [[0x40000113, 0x40010000], [0x40010000]],
                'not separate START and display recalculations')
        clocks.update(extended(live, accepted, release) if instrumented else check_overlap(rows))
        clocks.update(pairs(rows, lane, clear['t'], release['t'], committed, instrumented))
        if not instrumented:
            require(clocks['compare_entry'] == 37347027224 and
                    release['t']-clocks['compare_entry'] == 1145528, 'different O release interval')
    else:
        clocks.update(preview_control(live, lane, build, release, request, clear))
        if arm == 'S':
            clocks.update(preview_tail(live, release, instrumented))
            if instrumented:
                clocks.update(preview_witness(live, release))
    if instrumented:
        clocks.update(manager_handoff(live, release, build))
    jobs, writes, _, _ = fidelity.traffic(lines, False, long_session=True, unbound=[])
    wide, narrow, _ = frames(root, lines, build, image, 'nlog', traffic=(jobs, writes))
    loads = windows(lines, build, image)
    if instrumented and arm == 'O':
        first, following = no_restart(lines, loads)
    else:
        first, following = cycles(lines, int(build == 'C1.62'), loads)[:2]
    require(first['name'] == 'nlog' and (following is None or following['name'] == 'off') and
            first['t'] == wide[0]['time'] < EDGE and release['t'] < wide[-1]['time'] <
            first['off']['t'] < first['end'] and (not following or first['end'] < following['load']), 'missing final log job')
    before = [w for w in writes if w['time'] < first['end']]
    last = before[-1]
    matched = [w for w in before if w['status'] == 'matched_scope'][-1]
    require(last['time'] < release['t'] and
            last['status'] == ('no_same_develop_store' if arm == 'L' or not following else 'matched_scope')
            and not any(first['end'] <= w['time'] and (not following or w['time'] < following['t'])
                        for w in writes),
            'last W1 or later write changed')
    if wire:
        clocks.update(cg_trace(lines, rows, dict(clocks, end=first['end']), inner=wire == 'W'))
        arm = wire
    if instrumented:
        arm = 'G2' if arm == 'S' else 'G'
    return dict(arm=arm, observer=('tcg' if wire else 'gdb' if instrumented else 'base'),
                build=build, host='PASS', clocks=clocks,
                last_raw=wide[-1]['raw'], last_job=wide[-1]['time'], last_dev=wide[-1]['dev'],
                last_w1=[last['time'], last['develop'], last['raw_candidate'], last['pair'], last['status']],
                last_match=[matched['time'], matched['develop'], matched['raw_candidate']],
                end=first['end'], next_load=following and following['load'], off_jobs=len(narrow))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('arm', choices=(*SCHEDULE, 'X', 'W'))
    parser.add_argument('guest', type=Path)
    parser.add_argument('--instrumented', action='store_true', help='read-only cfg observer')
    parser.add_argument('--rom', action='store_true', help='also run separate isolated Thumb controls')
    args = parser.parse_args()
    result = inspect(args.guest, args.arm, args.instrumented)
    if args.rom:
        b = result['build']
        result['synthetic'] = compare_rom(master(args.guest/'replay'/'record', b), b)
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
