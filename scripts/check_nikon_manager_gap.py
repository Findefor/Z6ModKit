"""Original graph admission predicates and the stop-to-factory gap, offline."""
import argparse
import json
from pathlib import Path
from struct import pack, unpack_from

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R4, UC_ARM_REG_R5,
                               UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R10, UC_ARM_REG_R11,
                               UC_ARM_REG_SP, UC_ARM_REG_PC)

import check_nikon_launch as launch
import check_nikon_phase_entry as phase
from check_nikon_launch import graph, route, routes, pick, one, require

BASE = 0x10020000
# Previous command mode (zero if already cleared) and active F1 lane, not REC phase.
CASES = {'170V32': (21, 5), '170T': (0, 1), '162U': (29, 1), '162R': (21, None)}


def surface_trials(image, i):
    """Run the original list walk, between the lock and unlock, on private fixtures."""
    delta = i*0x3b4
    outputs = []
    for lead, items in ((0, 'ABC'), (0, 'ABCD'), (0, 'BCDA'), (1, 'BCDA'), (1, 'BCDEA'),
                        (0, 'ABCA'), (1, 'ABCA'), (1, 'ABCDA'), (0, 'ABCDABCD')):
        cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        cpu.mem_map(0x102c0000, 0xc0000)
        cpu.mem_write(0x102c0000, image[0x102c0000-BASE:0x10380000-BASE])
        obj, sp, head = 0x200000, 0x200800, 0x200100
        cpu.mem_map(obj, 4096)
        cpu.mem_write(obj+0x94, pack('<II', head, len(items)))
        for j, member in enumerate(items):
            cpu.mem_write(head+j*12, pack('<III', head+(j+1)%len(items)*12, 0, ord(member)))
        cpu.mem_write(sp+0x18, pack('<I', lead))
        cpu.mem_write(sp+0x40, pack('<I', 4))
        for reg, x in ((UC_ARM_REG_R4, 0), (UC_ARM_REG_R6, 0), (UC_ARM_REG_R7, 0),
                       (UC_ARM_REG_R10, ord('A')), (UC_ARM_REG_R11, obj), (UC_ARM_REG_SP, sp)):
            cpu.reg_write(reg, x)
        cpu.emu_start((0x102ce590-delta) | 1, 0x102ce6a4-delta, count=2000)
        require(cpu.reg_read(UC_ARM_REG_PC) == 0x102ce6a4-delta, 'list walk did not finish')
        outputs.append(cpu.reg_read(UC_ARM_REG_R5))
    result = [-1 if r == 0xffffffff else r for r in outputs]
    require(result == [-1, -1, 0, -1, 1, 0, -1, 1, 3], 'different surface gate')
    return result


def gates(image, build):
    """Stop at allocation or refusal, and before SET or at its bypass. No services replaced."""
    phase.original(image, build)
    i = int(build == 'C1.62')
    d, m, n = 0x974*i, 0xe30*i, 0x13c*i
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

    def word(pc):
        return unpack_from('<I', image, pc-BASE)[0]

    def check(pc, op):
        a = next(md.disasm(image[pc-BASE:pc-BASE+4], pc))
        require(a.mnemonic+' '+a.op_str == op, 'different instruction '+hex(pc))

    for pc, dest in (
            (0x10321fae-d, 0x10233c0c-0xc0*i), (0x1031f676-d, 0x10225994-0x48*i),
            (0x10321ce6-d, 0x103d3464-m), (0x103ce6ae-m, 0x10266244-n),
            (0x103ce550-m, (0x1035d43a, 0x1035c4e2)[i]),
            (0x103d3622-m, (0x1034bf6e, 0x1034b04a)[i]),
            (0x103d3686-m, 0x10266770-n), (0x103d37e0-m, 0x103ce86c-m),
            (0x103ceffa-m, (0x1034c098, 0x1034b174)[i]),
            (0x103cf012-m, (0x1034bf6e, 0x1034b04a)[i]),
            (0x103cf020-m, 0x102457ae-n), (0x103cec1e-m, 0x102659d4-n),
            (0x10265ace-n, (0x102ce574, 0x102ce1c0)[i]),
            (0x10265d4c-n, (0x1035d43a, 0x1035c4e2)[i]),
            (0x10265d62-n, (0x102bf070, 0x102becbc)[i]),
            (0x10265d76-n, (0x1035d43a, 0x1035c4e2)[i])):
        check(pc, 'bl #'+hex(dest))
    for site, callee in ((0x10233fb8, 0x1023000a), (0x1023002c, 0x1023881e),
                         (0x10238870, 0x102387b6), (0x1023889e, 0x1023c5a6)):
        check(site-0xc0*i, 'bl #'+hex(callee-0xc0*i))
    check(0x102387fc-0xc0*i, 'movs r3, #0xc8')
    check(0x10238804-0xc0*i, 'bl #'+hex((0x1035d43a, 0x1035c4e2)[i]))
    check(0x10322466-d, 'beq #'+hex(0x10322558-d))
    check(0x10322558-d, 'b #'+hex(0x103226cc-d))
    check(0x1031638e-d, 'b.w #'+hex(0x1031f668-d))
    check(0x103ce574-m, 'strb r1, [r4, #1]')
    check(0x103cf8fe-m, 'strd r4, r5, [r6, #0x54]')
    check(0x10268e86-n, 'blx r2')
    table = word(0x102259b0-0x48*i)
    require(table == (0x1190a57c, 0x118f1cc4)[i], 'transition table')
    def row(state):
        return image[table-BASE+20*state:table-BASE+20*(state+1)]

    require(row(9)[17] == 6 and list(row(6)).count(8) == 1 and row(6)[12] == 8
            and row(8)[16] == 9, 'wrong transition')
    src, dest = unpack_from('<II', image, 0x14020)
    ops = route.OPS[build][1][0]
    require(word(src+word(src+route.TABLES[build][1]+4-dest)+0x14-dest) == ops
            and [word(src+ops+o-dest) for o in (0x14, 0x44, 0x50)]
            == [*route.CALLBACKS[build][:2], 0x10268dd5-n]
            and word(0x10269074-n)+0x3e == word(0x103cfc08-m)+0x4f == 0x041b0080,
            'different node-1 handoff')

    manager = word(0x103ce6f0-m)-0x3c
    queue = word(0x103ce6f4-m)
    event = word(0x103ce6f8-m)
    require(manager == (0xc1864cd0, 0xc1864858)[i] and word(0x103cfc04-m) == manager
            and queue == word(0x103d32d4-m) == word(0x103d36e0-m)-0x40 == word(0x103cf340-m)
            and event == word(0x103cfc1c-m) == (0xc237a754, 0xc2377ad4)[i], 'manager literals')

    def trial(start, accept, decline, cells, regs):
        u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        for pc, length in ((0x10340000, 0x10000), (0x103c0000, 0x20000)):
            u.mem_map(pc, length)
            u.mem_write(pc, image[pc-BASE:pc-BASE+length])
        for page in {addr & ~4095 for addr in cells}:
            u.mem_map(page, 4096)
        for addr, value in cells.items():
            u.mem_write(addr, bytes([value]))
        for reg, value in regs:
            u.reg_write(reg, value)
        outcome = []

        def observe(cpu, pc, width, unused):
            if pc in (accept-m, decline-m):
                outcome.append(pc == accept-m)
                cpu.emu_stop()

        u.hook_add(UC_HOOK_CODE, observe)
        u.emu_start((start-m) | 1, 0, count=100)
        require(len(outcome) == 1, 'missing exit')
        return outcome[0], u

    frame = 0x200000
    accepts = []
    for state in range(7):
        for mode, candidate in ((10, 10), (10, 21), (21, 21), (21, 10), (10, 29)):
            ok, _ = trial(0x103d34a0, 0x103d3562, 0x103d34b4,
                          {manager+1: state, manager+2: mode, frame+13: candidate},
                          [(UC_ARM_REG_R4, frame), (UC_ARM_REG_R6, manager+0x3c)])
            require(ok == (state in (1, 2) and mode == candidate), 'wrong admission')
            if ok:
                accepts.append([state, mode, candidate])
    for start, send, skip in ((0x103d2ee8, 0x103d2f0e, 0x103d2f12),
                              (0x103ce6c0, 0x103ce6e6, 0x103ce6ea),
                              (0x103d33fe, 0x103d3424, 0x103d3428)):
        for mask in range(16):
            cells = {queue+32*j+8: mask >> j & 1 for j in range(3)}
            cells[manager+4] = 2 if mask & 8 else 0
            ok, cpu = trial(start, send, skip, cells, [(UC_ARM_REG_R4, manager)])
            require(ok == (mask == 0) and (not ok or
                    (cpu.reg_read(UC_ARM_REG_R0), cpu.reg_read(UC_ARM_REG_R1)) == (event, 0x2000)),
                    'wrong drain gate')
    return dict(accepted=accepts, drain_cases=48, manager=hex(manager), queues=hex(queue),
                surface_returns=surface_trials(image, i))


def bounds(lines, hit):
    return graph.bracket(lines, hit['index'])


def state(lines, hit):
    j = hit['index']+1
    j += int(lines[j].startswith('CF36 '))
    return int(lines[j].split()[2], 16) >> 8 & 255


def generation(factory, frame, cfg):
    require(factory['regs'][4] == frame and factory['regs'][6] == cfg
            and factory['regs'][8] == factory['mode'] == 10 and factory['task'] == [1, 10, 0, 0]
            and not factory['registered'], 'different F1 generation')


def gap(lines, rows, name):
    """Unclocked instructions keep both TP bounds even when in one interval."""
    i = int(name.startswith('162'))
    d, m = 0x974*i, 0xe30*i
    outgoing, lane = CASES[name]
    build = 'C1.'+name[1:3]
    launch_times = launch.setup(rows, build, lane) if lane else launch.no_launch(rows)
    pool = one([r for r in rows if r.get('mode') == 10], 'pool')
    until = launch_times['prep' if lane else 'stop']
    call, ret, skip, step, make = [a-d for a in (0x10321fae, 0x10321fb2, 0x10322558,
                                                  0x103226b6, 0x103217f2)]
    copy = (0x1030676e, 0x10305f36)[i]
    take = 0x103cf0ac-m
    limit = lines.index('TP %d stop 0 %d 0' % (until, next(r['regs'][15] for r in rows if r['t'] == until)))
    jobs = [w for w in routes.core(lines, 0, limit, [call]) if w['task'][1] == 10]
    require(len(jobs) == 1, 'wrong call count')
    job = jobs[0]
    hits = routes.core(lines, job['index'], limit, [call, ret, copy, skip, step, make, take])
    stream = [h for h in hits if h['pc'] != copy or h['regs'][14] in (0x10322061-d, 0x10322581-d)]
    prefix = [0x8000, 0x10000, 0x2000] if outgoing else [0x2000]
    before = len(prefix)
    flags = [h for h in stream if h['pc'] == take]
    require([h['regs'][4] for h in flags] == prefix+[0x1000]*(2 if lane else 1)
            and all(h['task'] == [1, 10, 0, 0] for h in flags[before-1:])
            and (not outgoing or [h['task'] for h in flags[:2]] ==
                 [[4, 10, 2, outgoing], [4, 10, 0, 0]]), 'wrong manager sequence')
    rejects = [h for h in stream if h['pc'] == skip]
    require(len(rejects) == {'170V32': 47, '170T': 56, '162U': 19, '162R': 10}[name]
            and all(state(lines, h) == h['regs'][0] == 6 for h in rejects), 'wrong dispatcher gate')
    expected = [call]+[take]*before+[ret, copy, step]+[skip]*len(rejects)+[copy, make, step, take]
    require([h['pc'] for h in stream] == expected+([make, step, take] if lane else []),
            'competing call or extra factory')
    result, save, block = stream[before+1:before+4]
    restore, factory, issued = stream[before+4+len(rejects):before+7+len(rejects)]
    require(job['task'] == [4, 10, 2 if outgoing else 0, outgoing]
            and job['regs'][6] == 10 and job['regs'][0] == job['regs'][13] == result['regs'][13]
            and job['stack'][:5] == result['stack'][:5] and job['stack'][4] == 10
            and result['regs'][0] == 0 and result['task'] == [1, 10, 0, 0]
            and save['regs'][:2] == [job['regs'][4], launch.HISTORY]
            and save['regs'][14] == 0x10322061-d and restore['regs'][14] == 0x10322581-d
            and restore['regs'][0] == launch.HISTORY
            and [state(lines, h) for h in (block, restore, factory, issued, flags[before])] == [9, 8, 8, 8, 9]
            and [block['regs'][0], issued['regs'][0]] == [17, 16], 'wrong transfer or dispatcher')
    generation(factory, pool['regs'][4], restore['regs'][1])
    require(bounds(lines, factory)[1] <= pool['t'] <= bounds(lines, issued)[0]
            and bounds(lines, flags[before])[1] <= until,
            'wrong pool-to-service interval')
    return dict(launch_times, call=bounds(lines, job), resume=bounds(lines, result),
                declined=len(rejects), last_declined=bounds(lines, rejects[-1]),
                restore=bounds(lines, restore), factory=bounds(lines, factory),
                masks=[(hex(h['regs'][4]), bounds(lines, h)) for h in flags])


def setup_service(lines, rows, times, build):
    """Count completed services, not flag SETs or measurements of buffer availability."""
    i = int(build == 'C1.62')
    take = 0x103cf0ac-0xe30*i
    start, publish = [graph.anchor(lines, next(s for s in rows if s['t'] == times[key]))
                      for key in ('refresh', 'publish')]
    enable = graph.anchor(lines, next(s for s in pick(rows, 'job_input')
                                      if s['t'] > times['publish'] and s['regs'][14] == route.LINKS[build][4]))
    visits = routes.core(lines, start['index'], enable['index'], [take])
    before = [w for w in visits if w['index'] < publish['index']]
    after = [w for w in visits if w['index'] > publish['index']]
    expected = 32 if i else 48
    require(len(before) == expected and [s['regs'][4] for s in before] ==
            [0x41000 if j in (16, 32) else 0x40000 for j in range(expected)]
            and [s['regs'][4] for s in after] == [0x40000, 0x1000]
            and all(w['registered'] == 0 for w in before)
            and all(w['registered'] == 1 for w in [publish, *after, enable])
            and all(s['task'] == [1, 10, 0, 0] for s in [start, *visits, publish, enable]),
            'wrong retry sequence or epoch')
    active = routes.core(lines, enable['index'], len(lines), [take])[0]
    require(active['regs'][4] == 0x4000 and active['registered'] == 1 and
            active['task'] == [2, 10, 0, 0], 'wrong enable or state')
    return dict(pre_publish_services=len(before), active=bounds(lines, active))


def terminal(rows, stop):
    """Same tests, separately, on each complete GDB record. F170 is not an AVC send."""
    refresh = [f for f in pick(rows, 'refresh') if f['frame34'][2] == 21]
    old = refresh[-2:]
    end = one([s for s in rows if s['regs'][0] == 9 and s['t'] < stop], 'stream_end')
    start = pick([s for s in rows if s['t'] < end['t'] and s['regs'][0] == 9], 'stream_publish')[-1]
    segment = [s for s in rows if start['t'] < s['t'] < stop]
    prep = [s for s in pick(segment, 'job_input') if s['regs'][14] == route.LINKS['C1.62'][0]]
    send, gate = one(segment, 'submit34'), one(segment, 'refill_gate')
    require([s['frame34'][1:5] for s in old] == [[169, 21, 1, 19], [170, 21, 1, 20]]
            and len(prep) == 2 and all(p['regs'][4:6] == [r['frame34'][0], r['regs'][0]]
                                      for p, r in zip(prep, old))
            and send['regs'][4] == old[0]['frame34'][0] and gate['regs'][4] == old[0]['regs'][0]
            and end['regs'][4] == 21 and [s['registered9'] for s in (start, end, gate)] == [1, 1, 0]
            and not pick(segment, 'stream_publish') and not pick(segment, 'stream_init')
            and start['t'] < prep[0]['t'] < end['t'] < old[0]['t'] < send['t']
            < gate['t'] < prep[1]['t'] < old[1]['t'] < stop, 'different outgoing tail')
    return dict(last_publish=start['t'], release=end['t'], last_submit=send['t'],
                disabled=gate['t'], prep170=prep[1]['t'], final_refresh=old[1]['t'])


def recording(lines, rows, obs, report):
    tail = terminal(rows, report['stop'])
    scope = [s for s in lines if s.startswith('TP ') and
             tail['last_publish'] < int(s.split()[1]) < report['stop']]
    planes = [s.split()[1:4] for s in scope if s.split()[2] in ('w1', 'raw', 'dev')]
    require(planes == [['37344730736', 'w1', '164'], ['37351895264', 'raw', '165'],
                       ['37351895264', 'dev', '168']], 'changed final RAW or W1')
    start = tail['last_publish']
    end = 37385265264
    require([s for s in obs if s.startswith('MP34 ') and start < int(s.split()[1]) < report['stop']]
            == ['MP34 37351895264 tick 0 0 1', 'MP34 37385265264 tick 0 1 1',
                'MP34 37385265264 end 0 1 1'], 'channel did not halt as observed')
    samples = [w for w in routes.core(obs, 0, len(obs), [0x10320e7e, 0x103ce27c, 0x1026857a])
               if 37314000000 < bounds(obs, w)[0] < 37700000000]
    require([s['pc'] for s in samples] ==
            [0x10320e7e, 0x103ce27c, 0x1026857a, 0x103ce27c, 0x1026857a, 0x103ce27c,
             0x1026857a, 0x103ce27c, 0x10320e7e, 0x103ce27c, 0x103ce27c],
            'missing or competing graph')
    f, task, _, teardown, a, drain, b, idle, new, first, after = samples
    require(f['regs'][4] == new['regs'][4] == 0xc2d22300 and f['regs'][8] == 21
            and f['task'] == task['task'] == [2, 21, 0, 0] and task['regs'][4] == 0x1000
            and a['task'] == teardown['task'] == [4, 10, 2, 21]
            and b['task'] == drain['task'] == [4, 10, 0, 0]
            and [w['registered'] for w in (f, task, teardown, a, b, new)] == [1, 1, 1, 0, 0, 0]
            and after['task'] == [5, 10, 0, 0] and after['phase'] == 6 and after['regs'][4] == 0x2000
            and all(s['phase'] == 3 for s in samples[:-1])
            and tail['disabled'] < 37351895264 < tail['prep170'] < end < bounds(obs, drain)[0]
            and bounds(obs, drain)[1] <= tail['final_refresh'] < bounds(obs, idle)[0]
            and bounds(obs, idle)[1] < report['resume'][0]
            and bounds(obs, first)[1] <= report['key'] < report['stop'] < bounds(obs, after)[0],
            'changed manager ownership')
    lo, hi = report['resume']
    idle_lo, idle_hi = bounds(obs, idle)
    return dict(tail, end=end, factory170=bounds(obs, f), idle_to_resume=[lo-idle_hi, hi-idle_lo],
                end_to_pool=report['pool']-end)


def sif_control(root):
    """The SIF writes inside R's call interval precede service of 8000h, not vice versa."""
    digest = launch.sha256()
    rows = []
    with root.with_suffix('.log').open('rb') as src:
        for line in src:
            digest.update(line)
            if line.startswith(b'Case: '):
                rows.clear()
            if line.startswith((b'DC36 1032163a ', b'DC36 103ce27c ', b'IO34 expeed6.sif ')):
                rows.append(line.decode().split())
    require(digest.hexdigest() == launch.audit.BOOTS['162R'][0], 'foreign SIF record')
    begin, = [j for j, r in enumerate(rows) if r[1:4] == ['1032163a', '0', 'c51c1ef0']
              and r[7:10] == ['c3c5d040', 'c1868670', 'a']]
    end = next(j for j in range(begin+1, len(rows)) if rows[j][0] == 'DC36')
    io = rows[begin+1:end]
    require(rows[end][7] == '8000' and len(io) == 10 and io[-1][4] == '5504'
            and all(r[2] == '0' and r[4] == '800c' and r[6] == '1020a82e'
                    and r[7] == '20068000' and r[5] == r[8] for r in io[:9])
            and [int(r[5], 16) for r in io[:9]] == [512, 2, 32, 128, 16, 2048, 4, 8, 1]
            and io[0][-2:] == ['c51c1c80', '1023c517']
            and [int(r[3]) for r in (io[0], io[-2], io[-1])] ==
            [37347830240, 37347833456, 37348030936], 'different SIF order')
    return [int(io[0][3]), int(io[-2][3])]


def wait_control(root):
    """Stage 35 W contains the SET/wait arguments missing in full stage 37 R."""
    cfg = launch.cfg
    _, rows, _ = launch.clipped(root, '162W')
    times = launch.no_launch(rows)
    tail = terminal(rows, times['stop'])
    data = root.with_suffix('.log').read_bytes()
    require(launch.sha256(data).hexdigest() == launch.CONTROLS['162W'], 'different W')
    lines = data.decode().splitlines()
    lines = lines[lines.index('Case: C1.62 record'):]
    frames = [f for f in pick(rows, 'refresh') if f['frame34'][2] == 21]
    clocks = dict(tail, end=37385265264, stop=times['stop'])
    clocks.update(cfg.cg_tail(lines, rows, cfg.cg_rows(lines), frames, clocks))
    return dict(tail, skip=clocks['skip'], **cfg.event_transition(lines, frames, clocks))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=('C1.70', 'C1.62'))
    parser.add_argument('master', type=Path)
    parser.add_argument('work', type=Path)
    args = parser.parse_args()
    report = {'gates': gates(args.master.read_bytes(), args.build)}
    for name in CASES:
        if name[1:3] != args.build[-2:]:
            continue
        if name == '170V32':
            _, obs, rows, _ = routes.observations(args.work/'routes39', name)
        elif name == '162R':
            lines, rows, obs = launch.clipped(args.work/'display37'/name, name)
        else:
            _, obs, rows, _, _ = phase.boot(args.work/'mode10_40'/name, name)
        report[name] = gap(obs, rows, name)
        if name in ('170T', '162U'):
            report[name].update(setup_service(obs, rows, report[name], args.build))
        if name == '162R':
            report[name]['outgoing'] = recording(lines, rows, obs, report[name])
            report[name]['sif'] = sif_control(args.work/'display37'/name)
            report['162W'] = wait_control(args.work/'stream35'/'162W')
    print(json.dumps(report, sort_keys=True))


if __name__ == '__main__':
    main()
