"""Which stock IIP job route serves the live FHD graph? Offline controls only."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from unicorn.arm_const import UC_ARM_REG_R11 as FP
from analyze_frame_input import SOURCE
from analyze_frame_producer import BUILDS, CFG, CTX, RAM, STOP
from avc_producer_config import REFILL, STREAM
from avc_w8_frame import SITES as FRAME
from check_nikon_cold import request as settings, require
from check_nikon_route_scope import TABLES
from check_nikon_start_inheritance import observed, probe_window
from compare_hdmi_card import SITES
from run_nikon_ddc import host_status
from trace_card_avc import ENCODER, GRAPH_SITES, PARAMETER, R6, SB
from trace_card_wait import CALLER
from trace_mipu_image_wait import run_slice
from trace_mipu_wait import (LR, R0, R1, R2, R3, R4, R5, R7, R8, REGISTRATION, WaitTrace,
                             code_hooks, ensure_page, initialise, initialise_card_templates,
                             registers, return_from_service, word)

# Graph node 1 / 77 / 62 operation tables. Narrow *graph* and extended
# graph, not predictions of either HDMI output or card pixel depth.
OPS = {
    'C1.70': ((0xc2baedfc, 0xc2baf5a4, 0xc2baf48c), (0xc2bb0904, 0xc2bb10ac, 0xc2bb0f94)),
    'C1.62': ((0xc2baec50, 0xc2baf3f8, 0xc2baf2e0), (0xc2bb0758, 0xc2bb0f00, 0xc2bb0de8)),
}
# LRs at the job selector. Per-work probes first, session probes last.
LINKS = {
    'C1.70': (0x10268d53, 0x1026b0a1, 0x1026a325, 0x10265d33, 0x10265ecf, 0x10266155),
    'C1.62': (0x10268c17, 0x1026af65, 0x1026a1e9, 0x10265bf7, 0x10265d93, 0x10266019),
}
# Original callback pointers include the Thumb bit.
CALLBACKS = {
    'C1.70': (0x1026892f, 0x102686b7, 0x1026b013, 0x1026a301),
    'C1.62': (0x102687f3, 0x1026857b, 0x1026aed7, 0x1026a1c5),
}
BUILDER = {'C1.70': 0x102bcbd0, 'C1.62': 0x102bc81c}


def graph(t, build, mode, frame, work):
    """Run the graph assignment and resolve operations from relocated EG templates."""
    dest = RAM+0x5000
    run_slice(t, GRAPH_SITES[build].select_graph,
              regs=((R4, frame), (R5, work), (R7, dest), (R8, PARAMETER), (SB, 0)))
    table = word(t, dest+4)
    ext = mode in (10, 11, 21, 25)
    require(table == TABLES[build][ext] and word(t, work+0xc) == frame, 'graph or frame link')
    ops = tuple(word(t, word(t, table+4*n)+0x14) for n in (1, 77, 62))
    one, last, refill = ops
    callbacks = (word(t, one+20), word(t, one+56+12*ext), word(t, last+20), word(t, refill+8))
    require(ops == OPS[build][ext] and callbacks == CALLBACKS[build]
            and word(t, last+32) == (t.s.event_a8 | 1), 'unexpected graph operations')
    return table


def dispatch(t, build, frame):
    """No slot or pixel addresses supplied. Stop before the first descriptor copy."""
    _, call, after, init, stream = STREAM[build]
    builder = BUILDER[build]
    job = CALLER[build].input_job
    for p in (job, job+0x800, stream, stream+0x1d7):
        ensure_page(t, p)
    hits = []

    def see(cpu, pc, width, unused):
        hits.append((pc, *registers(cpu, R0, R1, R2, LR)))

    old = SITES[build].job_builder+0x53c
    with code_hooks(t, dict.fromkeys((init, builder, old), see)):
        t.run(call-14, stop=builder+0x4a, regs=((R4, frame),))
    require(len(hits) == 2 and hits[0][:3] == (init, 9, job) and hits[0][4] == after+1
            and hits[1] == (builder, job, stream+0x88, stream+0x48, init+0xb3),
            'wrong streaming path')
    nodes, count = t.unpack(stream+0x88, 'IB')
    require(word(t, stream+0x84) == stream+0x88 and count == 20
            and nodes == word(t, REFILL[build][3]+0x1f8), 'publisher node table')
    # Contrast: the same job index in the other dispatcher, not a guest observation.
    t.run(SITES[build].job_dispatch, 9, job, 0, stop=old)
    require(t.cpu.reg_read(R0) == job, 'alternate dispatcher')
    # Isolate the enable/disable stores from asynchronous mailbox delivery.
    # No claim of an executed send here: resume at the instruction after it.
    _, _, reform, publish = REFILL[build]
    release = publish-0x8c
    with code_hooks(t, dict.fromkeys(ENCODER[build].ring_locks, return_from_service)):
        require(not word(t, stream+4), 'unexpected initial registration')
        t.run(init+0x15e, stop=init+0x162, regs=((R4, stream),))
        require(word(t, stream+4) == 1, 'stream not registered')
        t.run(reform, 9, 0, 0, job, stop=publish)
        require(registers(t.cpu, R0, R1, R2, R3) == (9, 0, 0, job), 'publisher arguments')
        t.run(release, 9, 0, stop=release+0x28)
        require(not word(t, stream+4), 'stream not disabled')
        t.run(reform, 9, 0, 0, job, stop=reform+0x34)
    return hex(nodes)


def rom(image, build):
    require(__debug__, 'run with assertions enabled')
    require(sha256(image).hexdigest() == BUILDS[build][0], 'different EG master')
    t = WaitTrace(image, BUILDS[build][1])
    initialise(t, REGISTRATION[build])
    initialise_card_templates(t)
    f, phase = SOURCE[build].factory, FRAME[build].phase
    d = word(t, phase+0x248)
    frame, work = CTX, RAM+0xa000
    ensure_page(t, PARAMETER)
    t.put(CFG, 'B', 1)
    t.put(frame+0x144, 'I', CFG)
    t.put(frame, 'I', 1)
    choose = (0x1031ee56 if build == 'C1.70' else 0x1031e4e2)
    compare = (0x10322698 if build == 'C1.70' else 0x10321d24)
    result = []
    # Phase-zero from boot. Re-enter 0 via the stock phase switch after
    # observing the phase-5 disarm store, not by patching the dispatcher.
    zero = 0x10326f52 if build == 'C1.70' else 0x103265de
    # The original selector stores D+3; the factory re-reads this, not
    # a caller-provided mode. Omit the intervening services/allocation.
    for flags, depth, log, hlg, option, request, want in (
            (1, 1, 0, 0, 1, 0, 29), (1, 1, 0, 0, 1, 1, 10),
            (1, 1, 0, 0, 1, 3, 10), (1, 1, 0, 0, 1, 5, 10),
            (1, 1, 0, 0, 1, 0, 29), (5, 0, 0, 0, 0, 0, 7),
            (5, 1, 0, 0, 1, 0, 10), (1, 0, 1, 0, 1, 0, 29),
            (5, 0, 1, 0, 1, 0, 21), (5, 0, 0, 1, 1, 0, 25), (5, 0, 0, 0, 1, 0, 11),
            (5, 0, 0, 0, 1, 3, 11), (5, 0, 0, 0, 1, 5, 11)):
        t.put(CFG+0xac, 'I', flags)
        t.put(CFG+0x46c, '4B', depth, 0, log, hlg)
        t.put(CFG+0x4d4, '5B', 4, 1, 4, 4, option)
        if request or (result and result[-1][0]):
            t.put(frame+0x708, 'BB', 0, request)
            t.run(phase, frame+0x700, stop={0: zero, 1: phase+0x2e,
                                            3: phase+0x5c, 5: phase+0x92}[request])
        require(t.unpack(d+0x12, '3B') == (request, 0, 0) and not word(t, d+0x148),
                'different phase or override')
        if not result:
            t.run(choose, stop=choose+0x10, regs=((R7, CFG), (FP, d)))
        else:
            old_mode = result[-1][1]
            t.run(compare, stop=compare+(0x2e if old_mode == want else 0x10),
                  regs=((R7, CFG), (R5, d)))
            if old_mode != want:
                require(t.unpack(d+4, 'B') == (old_mode,), 'prior mode not saved')
        t.run(f+0xb4, stop=f+0xbe, regs=((R6, CFG),))
        mode = t.cpu.reg_read(R8)
        require(mode == want and t.unpack(d+3, 'B') == (mode,), 'mode cache')
        t.run(f+0x13e, stop=f+0x176, regs=((R4, frame), (R5, 0), (R6, CFG)))
        t.run(f+0x220, stop=f+0x226, regs=((R4, frame),))
        active = int(request == 3)
        require(t.unpack(frame+0xd, 'B') == (mode,) and word(t, frame+0x270) == 1
                and t.unpack(frame+0x30, '2I') == (active, active), 'frame flags')
        table = graph(t, build, mode, frame, work)
        t.run(SITES[build].job_selector, mode)
        job = t.cpu.reg_read(R0)
        require(job == (6 if mode == 29 else 9), 'job')
        nodes = dispatch(t, build, frame) if mode == 11 and request == 0 else None
        # Run the node-77 gate only. No slot is installed; stop before
        # loading +A8 in the enabled case, otherwise require an early return.
        if mode in (10, 11):
            seen = []
            load = t.s.event_a8+0x44
            with code_hooks(t, {load: lambda *_: seen.append(True)}):
                t.run(t.s.event_a8, work, stop=load if active else STOP)
            require(active or (not seen and not t.cpu.reg_read(R0)), 'unexpected card route')
        result.append((request, mode, job, hex(table), active, nodes))
    return result


def work_group(group, build, mode, phase):
    """Match one callback sequence in order; scratch addresses can recur."""
    require([r['tag'] for r in group] == ['job_input', 'refresh', 'rgb_init', 'job_input', 'job_input']
            and [r['cpu'] for r in group] == [0, 0, 0, 1, 1]
            and all(r['phase'] == phase for r in group)
            and all(a['t'] < b['t'] for a, b in zip(group, group[1:])), 'work order or phase')
    setup, refresh, rgb, wait, refill = (r['regs'] for r in group)
    i = int(build == 'C1.62')
    frame, work = setup[4:6]
    require(frame and work and frame != work and frame == wait[5] == refill[6]
            and work == refresh[0] == wait[6] == refill[4]
            and work+0x3c28 == rgb[3] and work+0x21c == rgb[12], 'unrelated work or RGB')
    require((setup[14], wait[14], refill[14]) == LINKS[build][:3]
            and setup[0] == wait[0] == refill[0] == mode
            and refresh[14] == GRAPH_SITES[build].dispatch+3
            and rgb[14] == (0x102d4921, 0x102d456d)[i], 'unexpected caller')
    require((refresh[2], wait[2], refill[2]) == OPS[build][mode in (10, 11, 21, 25)]
            and (refresh[1], wait[1], refill[1]) == CALLBACKS[build][1:]
            and refresh[3]*4+refresh[8] == (68 if mode in (10, 11, 21, 25) else 56), 'different graph')
    return frame, work


def archive(wide, preview, build):
    w, wrows, wjobs, initial = observed(wide, build, False)
    x, xrows, xjobs, control = observed(preview, build, True)
    require(initial == control and w['host'] == x['host'] == 'PASS', 'different or failed hosts')
    admit, *_, accepted, stop = w['times']
    out = {}
    for arm, result, timeline, jobs in (('W', w, wrows, wjobs), ('X', x, xrows, xjobs)):
        counts = probe_window(timeline, jobs, accepted, stop, build)
        require(counts == dict(jobs=80, refresh=80, init=80, modes=160, selectors=240,
                               builders=0), 'changed W/X window')
        group = [dict(r['state'], tag=r['tag'], cpu=r['cpu'], t=r['time_ns'])
                 for r in timeline if r['tag'] in ('job_input', 'refresh', 'rgb_init')
                 and accepted <= r['time_ns'] < stop]
        pairs = [work_group(group[i:i+5], build, 11, 3 if arm == 'W' else 0)
                 for i in range(0, len(group), 5)]
        sessions = [r for r in timeline if r['tag'] == 'job_input' and r['state']['regs'][0] == 11
                    and r['state']['regs'][14] in LINKS[build][3:]]
        setup, enable, end = LINKS[build][3:]
        expected = [(setup, 0), (enable, 0)]
        if arm == 'W':
            expected.extend([(end, 6), (setup, 0), (enable, 0)])
        require([(r['state']['regs'][14], r['state']['phase']) for r in sessions] == expected
                and all(r['cpu'] == 0 for r in sessions), 'changed session calls')
        times = [r['time_ns'] for r in sessions]
        require(times[0] < result['commits'][0] < times[1] < admit < accepted < stop
                and (arm == 'X' or stop < times[2] < times[3] < result['commits'][1] < times[4]),
                'changed session boundaries')
        out[arm] = dict(ordered=len(pairs), different_pairs=len(set(pairs)), session_ns=times)
    return out


def activation(rows, build, mode):
    """F1 and the four setup probes for one job-9 instance, in one guest."""
    require([r['tag'] for r in rows] == ['refresh', 'job_input', 'stream_init',
                                         'stream_builder', 'stream_publish']
            and all(r['cpu'] == 0 for r in rows)
            and all(a['t'] < b['t'] for a, b in zip(rows, rows[1:])), 'activation order')
    _, call, after, init, stream = STREAM[build]
    job = CALLER[build].input_job
    refresh, select, begin, builder, post = (r['regs'] for r in rows)
    f, n, m, flag, ordinal, mark, cfg, flags, tone, option = rows[0]['frame34']
    require(f and cfg and (n, m, flag, ordinal, mark, option) == (1, mode, 0, 0, 1, 1)
            and (flags, tone) == {21: (5, 0x10000), 11: (5, 0), 10: (1, 1)}[mode]
            and refresh[1:3] == [CALLBACKS[build][1], OPS[build][1][0]], 'first configuration')
    require(select[14] == LINKS[build][3] and select[0] == mode and begin[14] == after+1
            and begin[:2] == [9, job] and begin[8] == 9
            and f == select[4] == begin[4] == post[4]
            and refresh[0] == select[9] == begin[9] != 0, 'different startup work')
    require(builder[:3] == [job, stream+0x88, stream+0x48] and builder[9] == 9
            and builder[14] == init+0xb3 and builder[15] == BUILDER[build]
            and post[:4] == [9, 0, 0, job] and post[14] == call+0x2d
            and [r.get('registered9') for r in rows[2:]] == [0, 0, 1], 'builder or registration')


def submissions(frames, sends, build, mode):
    """The BL proves an attempt only. No successful enqueue inferred."""
    marked = [r for r in frames if r['frame34'][3] == 1]
    require(len(marked) == len(sends) > 0, 'missing eligible work or send')
    for n, (r, send) in enumerate(zip(marked, sends), 1):
        f, _, m, _, ordinal, _, cfg, flags, tone, option = r['frame34']
        x = send['regs']
        descriptor, one, zero, slot, submitted = send['packet34']
        require(m == mode and cfg and option == 1 and (flags, tone) ==
                {10: (1, 1), 11: (5, 0), 21: (5, 0x10000)}[mode] and r['cpu'] == 0 and send['cpu'] == 1
                and r['t'] < send['t'] and (n == len(marked) or send['t'] < marked[n]['t'])
                and x[4] == f != 0 and ordinal == submitted == n, 'wrong eligible frame')
        require(x[14] == GRAPH_SITES[build].dispatch+3 and x[0] == x[13] != 0
                and x[2] == OPS[build][1][1] and slot and descriptor == slot+0x18
                and (one, zero) == (1, 0), 'wrong card submission')


def recheck(rows, build, recording):
    """First comparison after the phase request (preview control: 39 s)."""
    links = ((0x103160a5, 0x1032269f, 0x10321e47) if build == 'C1.70'
             else (0x10315731, 0x10321d2b, 0x103214d3))
    dispatcher = 0xc1868a70 if build == 'C1.70' else 0xc18685f0
    lo = 39*10**9
    if recording:
        phases = [r for r in rows if r['tag'] == 'phase' and r['t'] >= lo]
        require(phases and phases[0]['phase'] == 0, 'missing initial phase request')
        lo = phases[0]['t']
    seq = [r for r in rows if r['tag'] == 'mode_input' and r['t'] >= lo]
    require(len(seq) >= 3, 'missing recheck')
    chunk = seq[:3 if recording else 2]
    require(tuple(r['regs'][14] for r in chunk) == links[:len(chunk)]
            and (recording or seq[2]['regs'][14] == links[0])
            and all(r['cpu'] == 0 and r['phase'] == int(recording)
                    and r['config'] == [1, 0, 0, 1, 1, 0, 0, 1]
                    and r['regs'][0] == seq[1]['regs'][7] != 0 for r in chunk)
            and seq[1]['regs'][5] == dispatcher, 'different phase or recheck path')
    return seq[1]['t']


def first_rgb(rows, build, refresh):
    """Establish the frame and work identity before stream registration."""
    work = refresh['regs'][0]
    frame, _, mode = refresh['frame34'][:3]
    prep = [r for r in rows if r['tag'] == 'job_input' and r['regs'][14] == LINKS[build][0]
            and r['t'] < refresh['t']]
    tail = [r for r in rows if r['t'] > refresh['t'] and r['tag'] in ('refresh', 'rgb_init')]
    require(prep and tail and prep[-1]['regs'][0] == mode and prep[-1]['regs'][4:6] == [frame, work]
            and tail[0]['tag'] == 'rgb_init' and prep[-1]['cpu'] == tail[0]['cpu'] == 0
            and tail[0]['regs'][14] == (0x102d4921 if build == 'C1.70' else 0x102d456d)
            and tail[0]['regs'][3] == work+0x3c28 and tail[0]['regs'][12] == work+0x21c,
            'missing F1 RGB link')
    return tail[0]['t']


def preview_restart(frames, events, build, release):
    """An explicitly launched job 8 precedes mode 29's selected job 6."""
    require([r['regs'][0] for r in events] == [8, 6]
            and [r['regs'][14] for r in events] == [STREAM[build][2]-0x81, STREAM[build][2]+1]
            and all(r['cpu'] == 0 and r['phase'] == 0 and r.get('registered9') == 0
                    for r in events), 'different preview stream order')
    initial = [r for r in frames if release < r['t'] < events[0]['t'] and r['frame34'][1] == 1]
    require(len(initial) == 1 and initial[0]['frame34'][2:5] == [29, 0, 0]
            and initial[0]['frame34'][7:] == [1, 1, 1]
            and initial[0]['frame34'][0] == events[0]['regs'][4] == events[1]['regs'][4] != 0
            and initial[0]['regs'][0] == events[0]['regs'][9] == events[1]['regs'][9] != 0
            and initial[0]['regs'][2] == OPS[build][0][0], 'different preview F1')


def settled(frames, sends, build, start, release, accepted, stop):
    """Separate continued stream numbering and rotating per-frame configurations."""
    run = [r for r in frames if start <= r['t'] < release]
    split = len(run)-len(sends)
    require(split >= 3 and len(sends) >= 3, 'short settled interval')
    for n, r in enumerate(run, 1):
        f, number, mode, eligible, count, mark, cfg, flags, tone, option = r['frame34']
        require(f and cfg and number == n and mode == 11 and mark == 1
                and (flags, tone, option) == (5, 0, 1)
                and r['regs'][2] == OPS[build][1][0]
                and (eligible, count) == (int(n > split), max(0, n-split)), 'broken settled sequence')
    configs = [r['frame34'][6] for r in run[split-3:split+3]]
    require(len(set(configs[:3])) == 3 and configs[:3] == configs[3:], 'different configuration cycle')
    require(accepted < run[split-2]['t'] and [r['phase'] for r in run[split-2:split+1]] == [3]*3
            and sends[-1]['t'] < release and sends[0]['t'] < stop < sends[-1]['t']
            and all(r['phase'] == (3 if r['t'] < stop else 4) for r in sends),
            'different settled recording edges')


def live(rows, build, arm):
    """Reconcile the job-9 stream lifecycle with the first refreshed context."""
    rows = [r for r in rows if r['t'] >= 30*10**9]
    require(not any(r['tag'] == 'builder9' for r in rows), 'alternate builder observed')
    frames = [r for r in rows if r['tag'] == 'refresh']
    sends = [r for r in rows if r['tag'] == 'submit34']
    modes = {'A': [21], 'B': [21], 'C': [21, 10], 'H': [11, 11]}[arm]
    starts = [r for r in rows if
              (r['tag'] == 'refresh' and r['frame34'][1] == 1 and r['frame34'][2] in modes)
              or (r['tag'] == 'job_input' and r['regs'][14] == LINKS[build][3]
                  and r['regs'][0] in modes)
              or r['tag'] == 'stream_builder'
              or (r['tag'] in ('stream_init', 'stream_publish') and r['regs'][0] == 9 and not r['cpu'])]
    require(len(starts) == 5*len(modes), 'missing or repeated job-9 activation')
    for i, mode in enumerate(modes):
        activation(starts[5*i:5*i+5], build, mode)
        require(first_rgb(rows, build, starts[5*i]) < starts[5*i+1]['t'], 'late F1 RGB')
    ends = [r for r in rows if r['tag'] == 'stream_end' and r['regs'][0] == 9]
    closing = [r for r in rows if r['tag'] == 'job_input' and r['regs'][14] == LINKS[build][-1]
               and r['regs'][0] in modes]
    expected = modes[:-1] if arm in ('A', 'H') else modes
    require(len(ends) == len(closing) == len(expected), 'wrong release count')
    for i, (mode, select, end) in enumerate(zip(expected, closing, ends)):
        require(starts[i*5+4]['t'] < select['t'] < end['t']
                and (i+1 == len(modes) or end['t'] < starts[i*5+5]['t'])
                and select['cpu'] == end['cpu'] == 0 and select['regs'][0] == end['regs'][4] == mode
                and end['regs'][14] == LINKS[build][-1]+6 and end.get('registered9') == 1,
                'wrong stream release')
    gates = [r for r in rows if r['tag'] == 'refill_gate' and r['regs'][9] == 9]
    publications = [r for r in rows if r['tag'] == 'stream_publish' and r['cpu'] and r['regs'][0] == 9]
    for pub in publications:
        x = pub['regs']
        require(x[1] == x[2] in (0, 1) and x[3] == CALLER[build].input_job and pub['cpu'] == 1
                and x[14] == REFILL[build][2]+0x35 and pub.get('registered9') == 1
                and any(starts[5*i+4]['t'] < pub['t'] and (i >= len(ends) or pub['t'] < ends[i]['t'])
                        for i in range(len(modes))), 'publication without registration')
    require(publications and gates, 'no dynamic stream activity')
    if arm in ('A', 'B', 'C'):
        early = frames[0]['frame34']
        require(early[2:5] == [29, 0, 0] and early[7:] == [1, 0x10000, 1]
                and frames[0]['regs'][2] == OPS[build][0][0], 'unexpected early preview')
    if arm in ('B', 'C'):
        comparison = recheck(rows, build, arm == 'C')
        require(ends[0]['t'] < comparison, 'mode comparison before release')
        late = [g for g in gates if g['t'] > ends[0]['t'] and g['refill'][1] == 21]
        pending = int((arm, build) != ('B', 'C1.62'))
        require(len(late) == 1 and late[0]['refill'][0] == pending
                and late[0].get('registered9') == 0, 'different post-release refill gate')
        restarts = [r for r in rows if r['tag'] == 'stream_init' and r['t'] > ends[-1]['t']]
        preview_restart(frames, restarts, build, ends[-1]['t'])
    edges = [r for r in rows if r['tag'] in ('admit', 'accepted', 'finished')]
    if arm in ('A', 'B'):
        require(not edges and not sends and all(r['frame34'][3:5] == [0, 0] for r in frames),
                'recording in preview')
    else:
        require([r['tag'] for r in edges] == ['admit', 'accepted', 'finished'], 'wrong recording')
        admit, accepted, stop = (r['t'] for r in edges)
        submissions(frames, sends, build, 10 if arm == 'C' else 11)
        require(accepted < sends[0]['t'] < stop < ends[-1]['t'], 'wrong recording window')
        if arm == 'C':
            between = [r for r in rows if r['tag'] in ('stream_init', 'stream_end')
                       and ends[0]['t'] < r['t'] < starts[5]['t']]
            if build == 'C1.62':
                require([(r['tag'], r['regs'][0], r['phase']) for r in between] ==
                        [('stream_init', 8, 0), ('stream_init', 6, 0),
                         ('stream_end', 6, 1), ('stream_end', 8, 1)]
                        and between[1]['t'] < comparison < between[2]['t'],
                        'missing intermediate preview')
                preview_restart(frames, between[:2], build, ends[0]['t'])
            else:
                require(not between, 'unexpected intermediate stream')
            camera = [r for r in frames if r['frame34'][2] == 10]
            before, after = (1, 42) if build == 'C1.70' else (60, 13)
            require([r['frame34'][1] for r in camera] == list(range(1, before+after+10))
                    and all(r['frame34'][3:5] == [int(n > 8), max(0, n-8)]
                            and r['frame34'][7:] == [1, 1, 1] for n, r in enumerate(camera, 1))
                    and [r['phase'] for r in sends] == [3]*before+[4]*after+[6]
                    and sends[before-1]['t'] < stop < sends[before]['t']
                    and sends[-2]['t'] < ends[1]['t'] < sends[-1]['t'], 'changed submission tail')
            require(comparison < admit < starts[5]['t'] < starts[9]['t'] < accepted
                    and starts[7]['phase'] == 2, 'not a fresh pre-acceptance stream')
        else:
            settled(frames, sends, build, starts[0]['t'], ends[0]['t'], accepted, stop)
            require(len(sends) == 43 and sum(r['phase'] == 3 for r in sends) == 18
                    and next(r for r in frames if r['frame34'][3])['frame34'][1] == 231,
                    'different settled recording coverage')
            require(starts[4]['t'] < admit and ends[0]['t'] < starts[5]['t']
                    and any(accepted < r['t'] < stop for r in publications), 'no continuing stream')
    return dict(first=[r['t'] for r in starts[::5]], init=[r['t'] for r in starts[2::5]],
                builders=[r['t'] for r in starts[3::5]],
                send_bounds=[sends[0]['t'], sends[-1]['t']] if sends else [],
                comparison=comparison if arm in ('B', 'C') else None,
                release=[r['t'] for r in ends], publications=len(publications),
                first_eligible=next((r['frame34'][1] for r in frames if r['frame34'][3]), None),
                attempts=len(sends), active_attempts=sum(r['phase'] == 3 for r in sends))


def overlap_rom(image):
    """Can a new comparison retain the old depth/tone despite the first selector?"""
    build = 'C1.62'
    require(__debug__ and sha256(image).hexdigest() == BUILDS[build][0], 'different EG master')
    t = WaitTrace(image, BUILDS[build][1])
    initialise(t, REGISTRATION[build])
    d = word(t, 0x10321c40)
    require(d == 0xc18685f0, 'dispatcher literal')
    history, previous = RAM+0x200, RAM+0x5000
    results = []
    for flags, pending, mode in ((5, 0, 21), (1, 0, 10), (5, 1, 10)):
        # Synthetic branch conditions; D+29 and history+C were not captured.
        t.put(d+3, '2B', 21, 0)
        t.put(d+0xd, 'B', 0)
        t.put(d+0x12, 'B', 3)
        t.put(d+0x1b, '2B', 0, 0)
        t.put(d+0x29, 'B', 5)
        t.put(history+8, '2I', previous, pending)
        for cfg, ac, tone in ((CFG, flags, 1), (previous, 5, 0x10000)):
            t.put(cfg, 'B', 1)
            t.put(cfg+0xac, 'I', ac)
            t.put(cfg+0x46c, 'I', tone)
            t.put(cfg+0x4d4, '5B', 4, 1, 4, 4, 1)
        t.run(0x10321c76, stop=0x10321d52 if mode == 21 else 0x10321d34,
              regs=((R4, history), (R5, d), (R7, CFG)))
        require(word(t, previous+0xac) == word(t, CFG+0xac) == flags
                and word(t, previous+0x46c) == 0x10000
                and word(t, CFG+0x46c) == (1 if pending else 0x10000)
                and t.unpack(d+3, '2B') == (mode, 0 if mode == 21 else 21),
                'changed history merge')
        results.append((flags, pending, word(t, CFG+0x46c), mode))
    return results


def overlap_pairs(rows):
    """Post-clear selectors on the same CFG, not on successive frame addresses."""
    require(len(rows) == 35, 'different post-clear comparison count')
    for n in range(17):
        flags = 5 if n < 16 else 1
        chunk = rows[n*2:n*2+(2 if n < 16 else 3)]
        cfg = chunk[0]['regs'][0]
        require(cfg and chunk[1]['regs'][5] == 0xc18685f0 and chunk[1]['regs'][7] == cfg
                and all(a['t'] < b['t'] for a, b in zip(chunk, chunk[1:])), 'comparison context')
        for j, r in enumerate(chunk):
            require(r['regs'][14] == (0x10315731, 0x10321d2b, 0x103214d3)[j]
                    and r['regs'][0] == cfg and r['cpu'] == 0 and r['phase'] == 3
                    and r['0x1688'] == 0 and r['config'] ==
                    [1, 0, 0, flags, int(j == 0), int(j != 0), 0, 1], 'comparison fields')


def overlap_frames(rows, frames, sends, accepted, clear, release, stop):
    """The final eligible refresh lacks a node-77 observation; do not drop it."""
    build = 'C1.62'
    require(len(frames) == 170 and len(sends) == 19, 'different overlap coverage')
    for n, r in enumerate(frames, 1):
        f, number, mode, eligible, count, mark, cfg, flags, tone, option = r['frame34']
        require(f and cfg and number == n and mode == 21 and mark == 1
                and (flags, tone, option) == (5, 0x10000, 1)
                and r['regs'][2] == OPS[build][1][0]
                and (eligible, count) == (int(n > 150), max(0, n-150)), 'broken log sequence')
    active = frames[148:]
    require(frames[147]['t'] < accepted < active[0]['t'] and active[3]['t'] < clear < active[4]['t']
            and [r['0x1688'] for r in active] == [1]*4+[0]*18
            and [r['0x1688'] for r in sends] == [1]*2+[0]*17
            and all(r['phase'] == 3 for r in active+sends)
            and sends[1]['t'] < clear < sends[2]['t']
            and sends[-2]['t'] < release < frames[-2]['t'] < sends[-1]['t'] < frames[-1]['t'] < stop,
            'different live or release boundary')
    submissions(frames[:-1], sends, build, 21)
    work = [r for r in rows if frames[149]['t'] < r['t'] < stop
            and (r['tag'] in ('refresh', 'rgb_init') or
                 r['tag'] == 'job_input' and r['regs'][14] in LINKS[build][:3])]
    require(len(work) == 101 and [r['tag'] for r in work[:3]] == ['rgb_init', 'job_input', 'job_input']
            and tuple(r['regs'][14] for r in work[1:3]) == LINKS[build][1:3]
            and work[-8]['t'] < release,
            'missing callbacks or extra work')
    for n, send in enumerate(sends):
        group = work[3+5*n:8+5*n]
        frame, _ = work_group(group, build, 21, 3)
        require(group[1] == frames[150+n] and frame == send['regs'][4]
                and group[3]['t'] < send['t'] < group[4]['t'], 'unpaired log submission')
    require([r['tag'] for r in work[-3:]] == ['job_input', 'refresh', 'rgb_init']
            and first_rgb(rows, build, frames[-1]) == work[-1]['t'], 'missing final preparation')


def overlap(rows):
    build = 'C1.62'
    rows = [r for r in rows if r['t'] >= 30*10**9]

    def tagged(tag):
        return [r for r in rows if r['tag'] == tag]

    frames = [r for r in tagged('refresh') if r['frame34'][2] == 21]
    sends = tagged('submit34')
    edges = [r for r in rows if r['tag'] in ('admit', 'accepted', '0x1688', 'finished')
             and r['t'] >= 36*10**9]
    require([(r['tag'], r['phase'], r['0x1688']) for r in edges] ==
            [('admit', 2, 1), ('accepted', 2, 1), ('0x1688', 3, 0), ('finished', 4, 0)],
            'different admission or effective state')
    admit, accepted, clear, stop = (r['t'] for r in edges)
    init = tagged('stream_init')
    require(all(r['frame34'][3:5] == [0, 0] for r in tagged('refresh') if r['frame34'][2] != 21)
            and [r['regs'][0] for r in init] == [9, 8, 6] and not tagged('builder9')
            and len(tagged('stream_builder')) == 1 and frames, 'different overlap stream')
    setup = [r for r in rows if r == frames[0] or r == init[0] or r['tag'] == 'stream_builder'
             or r['tag'] == 'job_input' and r['regs'][14] == LINKS[build][3] and r['regs'][0] == 21
             or r['tag'] == 'stream_publish' and r['cpu'] == 0 and r['regs'][0] == 9]
    activation(setup, build, 21)
    end, = [r for r in tagged('stream_end') if r['regs'][0] == 9]
    release = end['t']
    pubs = [r for r in tagged('stream_publish') if accepted < r['t'] < stop]
    require(first_rgb(rows, build, frames[0]) < setup[1]['t'] and setup[-1]['t'] < admit
            and end['phase'] == 3 and end['regs'][4] == 21 and end['registered9'] == 1
            and end['regs'][14] == LINKS[build][-1]+6 and end['cpu'] == 0
            and len(pubs) == 5 and pubs[0]['t'] < clear < pubs[1]['t'] and pubs[-1]['t'] < release
            and all(r['regs'][0] == 9 and r['cpu'] == 1 and r['registered9'] == 1
                    and r['regs'][14] == REFILL[build][2]+0x35
                    and r['regs'][3] == CALLER[build].input_job for r in pubs), 'log stream lifetime')
    overlap_pairs([r for r in tagged('mode_input') if clear < r['t'] < release])
    overlap_frames(rows, frames, sends, accepted, clear, release, stop)
    gate, = [r for r in tagged('refill_gate') if release < r['t'] < stop]
    require(gate['registered9'] == 0 and gate['refill'] == [1, 21, frames[-2]['frame34'][6]]
            and gate['regs'][6] == frames[-2]['frame34'][0] and sends[-1]['t'] < gate['t'],
            'different final gate')
    preview_restart(tagged('refresh'), init[1:], build, stop)
    alternate = [r for r in rows if frames[-1]['t'] < r['t'] < stop
                 and r['tag'] in ('pool', 'decision', 'key', 'can', 'phase')]
    require([r['tag'] for r in alternate] == ['pool', 'decision', 'key', 'can', 'phase']
            and alternate[0]['mode'] == 10 and alternate[1]['regs'][0] == 4
            and alternate[3]['regs'][0] == 0 and all(r['phase'] == 3 for r in alternate)
            and alternate[2]['regs'][0] == tagged('key')[0]['regs'][0] == tagged('key')[1]['regs'][0]
            and alternate[2]['regs'][1] == alternate[3]['regs'][4] != 0
            and [r['args'] for r in tagged('key')] == [[0, 1], [0, 1], [2, 5]]
            and tagged('key')[1]['t'] < admit, 'different stop path')
    return dict(builder=setup[3]['t'], accepted=accepted, clear=clear, release=release,
                live_submits=[r['t'] for r in sends[:2]], last_submit=sends[-1]['t'],
                unmatched=frames[-1]['t'], stop=stop)


def guest(root, build, arm):
    from check_nikon_producer import observed as capture
    cfg, folder, lines, rows = capture(root, build)
    connected = arm in ('A', 'H')
    schedule, keys = {'C': ('resume', 'v@20,r@39,r@42'),
                      'O': ('single_162', 'v@20,r@36.086,r@36.35'),
                      'H': ('brief', 'v@20,r@39,r@40')}.get(arm, ('preview', 'v@20'))
    require(cfg['settings'] == list(map(list, settings(1, 10, 'off' if arm == 'H' else 'nlog')))
            and cfg['arm'] == ('late' if connected else 'drop')
            and cfg['schedule'] == schedule
            and json.loads((folder/'run.json').read_text())['keys'] == keys
            and [s for s in lines if s.startswith('LAB-HPD ')] ==
            ['LAB-HPD 1 22000', 'LAB-HPD %d 36000' % connected]
            and host_status(cfg) == 'PASS', 'wrong schedule, HPD or host')
    if arm == 'O':
        require(build == 'C1.62' and [s for s in lines if s.startswith('expeed6.keys: movie-record')] ==
                ['expeed6.keys: movie-record %s at %s s' % (direction, when)
                 for direction, when in zip(('down', 'up')*2, ('36.086', '36.186', '36.350', '36.450'))],
                'different overlap keys')
        return overlap(rows)
    return live(rows, build, arm)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=BUILDS)
    parser.add_argument('master', type=Path)
    parser.add_argument('wide', type=Path)
    parser.add_argument('preview', type=Path)
    parser.add_argument('--guests', nargs=4, type=Path, metavar=('A', 'B', 'C', 'H1'))
    parser.add_argument('--overlap', type=Path, metavar='O', help='C1.62 double request, no STOP key')
    args = parser.parse_args()
    if args.overlap and args.build != 'C1.62':
        parser.error('--overlap is scoped to C1.62')
    image = args.master.read_bytes()
    result = dict(rom=rom(image, args.build),
                  archive=archive(args.wide, args.preview, args.build))
    if args.guests:
        for arm, path in zip('ABCH', args.guests):
            result['H1' if arm == 'H' else arm] = guest(path, args.build, arm)
    if args.overlap:
        result.update(history=overlap_rom(image), O=guest(args.overlap, args.build, 'O'))
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
