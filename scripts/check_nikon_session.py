"""Audit one volatile session, with separate installation, choice, execution and pixel evidence."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import check_nikon_direct as prior
import check_nikon_direct_color as cc
import check_nikon_session_media as media
import check_nikon_session_origin as origin
import check_nikon_mode10 as baseline
from check_nikon_decision_graph import witness
from check_nikon_mode10 import audit, color, display, fidelity, frames, graph, phase, prod, require
import relink_nikon_session as mod


def digest(data):
    return sha256(data).hexdigest()


def installed(image, i, arm, native):
    size, master, pc, *_ = mod.LANES[i]
    offset = pc - mod.ORIGIN
    require(len(image) == size and digest(image) == master, 'unknown module')
    original = image[offset:offset+4]
    modified = arm in ('M0', 'M1', 'M2')
    block = bytearray(132)
    after = master
    if modified:
        block[:], (_, _, resume) = mod.extension(i)
        block[resume-mod.EXT:resume-mod.EXT+4] = original
        after = digest(image[:offset]+mod.jump(pc, mod.EXT)+image[offset+4:])
    outside = digest(image[:offset]+image[offset+4:])
    return f'IN43 {arm} {int(modified)} {int(native)} {offset} {master} {after} {digest(block)} {outside}'


def settings(lines, arm, attestation):
    require(not any(l.startswith('DR42') for l in lines), 'host color intervention')
    log = [(j, s) for j, s in enumerate(lines) if s.startswith(('IN43 ', 'SW43 ', 'FW43 0 '))]
    on = arm in ('K', 'M1', 'M2')
    require([s for j, s in log if not s.startswith('FW43 ')] ==
            [attestation, f'SW43 0 0 {int(on)}'] + (['SW43 41000000000 1 0'] if arm == 'M2' else [])
            and log[0][1] == attestation and log[1][1].startswith('SW43 '),
            'foreign installation or choice')
    return next((j for j, s in log if s.startswith('SW43 41')), len(lines))


def execution(lines, i, arm, choice, *, transition=None):
    """Match the actual guest instruction stream to each CPU0 link, not an address census."""
    legacy = sum(s.startswith("DR42") for s in lines)
    require(not legacy, "host color intervention")
    changed = arm.startswith('M')
    enabled = changed and choice
    sites = mod.sites(i)
    steps, factories, other = [], [], {}
    for j, line in enumerate(lines):
        if line.startswith(('FW43 0 ', 'FW43 1 ', 'FW43 2 ', 'FW43 3 ')):
            _, seq, *args = line.split()
            pc, cpu, frame, ordinal, cfg, word, gate, mask, dims, r0, r1, r2, lr, _ = [int(x, 16) for x in args]
            require(pc == sites[int(seq)] and not cpu and frame and cfg, 'unexpected entry')
            key = (frame, ordinal, cfg, gate, mask, dims, r1, r2, lr)
            steps.append((int(seq), key, word, r0))
        elif line.startswith('MC40 factory '):
            obj, ordinal, mode, cfg, mask, word = [int(x, 16) for x in line.split()[2:8]]
            if transition is not None:
                # The menu is closed before F1. No ambiguous factory in the
                # button-to-ack interval is allowed by the caller.
                enabled = changed and (choice if j >= transition else not choice)
            target = mode == 10
            take = target and enabled
            expected = [0] + ([1]+([2] if take else [])+[3] if changed else [])
            require([s[0] for s in steps] == expected, 'missing, repeated or out-of-scope guest branch')
            _, key, before, _ = steps[0]
            dc = lines[j-2].split()
            require(all(k == key for _, k, _, _ in steps) and key[:3] == (obj, ordinal, cfg) and key[4] == mask
                    and dc[:3] == ['DC36', f'{sites[0]+8:x}', '0'] and dc[7:12:2] ==
                    [f'{obj:x}', f'{cfg:x}', f'{mode:x}'] and lines[j-1].startswith('DH36 '),
                    'unbound factory')
            require((not changed or steps[1][3] == int(choice if transition is None else enabled))
                    and (not take or steps[2][3] == 1)
                    and all(v == (word if seq == 3 else before) for seq, _, v, _ in steps)
                    and word == (before | 0x10000 if take else before), 'different choice or extra store')
            if target:
                require(transition is None or j >= transition, "factory before menu confirmation")
                require((before, key[3], mask, key[5]) == (1, 1, 1, 0x04380780)
                        and ordinal == len(factories)+1, 'foreign mode-10 factory')
                factories.append((obj, cfg, word, j))
            else:
                other[str(mode)] = other.get(str(mode), 0)+1
            steps.clear()
    require(not steps and len(factories) >= 2, 'missing entry or reinitialization')
    total = sum(other.values()) + len(factories)
    return factories, dict(factories=len(factories), other=other, choice_reads=total if changed else 0,
                           stores=len(factories) if enabled else 0, legacy_dr42_events=legacy,
                           external_cfg=None,  # No independent all-writer watchpoint.
                           fallthrough=total-int(enabled)*len(factories) if changed else 0)


def isolation(image, i):
    """Execute the actual displaced instructions with independent, synthetic guard controls."""
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_PC, UC_ARM_REG_CPSR

    _, h, site, sink, link, log, hlg = mod.LANES[i]
    offset = site-mod.ORIGIN
    require(digest(image) == h, 'wrong EG')
    ops = image[offset:offset+10]
    require([(s.mnemonic, s.op_str) for s in Cs(CS_ARCH_ARM, CS_MODE_THUMB).disasm(ops, site)] ==
            [('sub.w', 'r0, r8, #0x15'), ('str.w', 'r6, [r4, #0x144]'), ('cmp', 'r0, #8')],
            'foreign site or flags')
    frame, cfg = 0x300000, 0x400000
    block, (_, _, resume) = mod.extension(i)
    body = bytearray(block)
    body[resume-mod.EXT:resume-mod.EXT+4] = ops[:4]

    def run(change, overrides):
        cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        for base in {addr & ~4095 for addr in [site, mod.EXT, mod.CHOICE, frame, sink, link, log, hlg]}:
            cpu.mem_map(base, 4096)
        cpu.mem_map(cfg, 0x4000)
        cpu.mem_write(site, (mod.jump(site, mod.EXT) if change else ops[:4])+ops[4:])
        if change:
            cpu.mem_write(mod.EXT, bytes(body))
        fields = {mod.CHOICE: 1, frame+13: 10, cfg+0xac: 1, cfg+0x46c: 1,
                  cfg+0xd6: 0x4380780, cfg+0x2ce5: 1}
        for addr, value in {**fields, **overrides}.items():
            if addr:
                cpu.mem_write(addr, value.to_bytes(4, 'little'))
        for k in range(13):
            cpu.reg_write(UC_ARM_REG_R0+k, {4: frame, 6: cfg, 8: overrides.get(0, 10)}.get(k, 19*k+1))
        stores = []
        cpu.hook_add(UC_HOOK_MEM_WRITE, lambda uc, a, addr, size, value, user:
                     stores.append((addr, size, value)))
        cpu.emu_start(site+1, site+10, count=80)
        require(cpu.reg_read(UC_ARM_REG_PC) == site+10, 'wrong continuation')
        return [cpu.reg_read(reg) for reg in [*range(UC_ARM_REG_R0, UC_ARM_REG_R0+13),
                                             UC_ARM_REG_CPSR]], stores

    controls = [{mod.CHOICE: 0}, {mod.CHOICE: 2}, {0: 21}, {0: 2}, {0: 29},
                {frame+13: 21}, {sink: 1}, {link: 1}, {log: 1}, {hlg: 1},
                {cfg+0xac: 5}, {cfg+0xd6: 0x8700f00}, {cfg+0xd6: 0x4380500},
                {cfg+0xd6: 0x2d00780}, {cfg+0x46c: 0x10001}, {cfg+0x46c: 0x1000001},
                {cfg+0x46c: 0}, {cfg+0x2ce5: 0}]
    if mod.CHOICE != 0x1001f100:
        # The old boot copy alone must not enable an Off guest.
        controls.append({mod.CHOICE: 0, 0x1001f100: 1})
    for overrides in [{}]+controls:
        regs, original = run(False, overrides)
        after, writes = run(True, overrides)
        require(regs == after and original == [(frame+0x144, 4, cfg)]
                and writes == ([] if overrides else [(cfg+0x46e, 1, 1)])+original,
                'changed original registers, flags or side effects')
    return len(controls)


def defaults(lines):
    """The independent defaults boot has no HDMI signal, extension or recording route."""
    require(not any(s.startswith(('DR42', 'IN43 ', 'SW43 ', 'LAB-HPD ', 'PR ', 'BR ')) for s in lines),
            'intervention or external signal in defaults')
    for stage in ('factory', 'refresh'):
        modes = {int(s.split()[4], 16) for s in lines if s.startswith('MC40 '+stage+' ')}
        require(modes == {2}, 'different or absent defaults graph')


def boot(folder, name, image, arm, native, expected, *, observer=None, menu=False, paired=None):
    if not __debug__:
        raise ValueError('run with assertions enabled')
    build = 'C1.'+name[1:3]
    i = int(build == 'C1.62')
    phase.original(image, build)
    display.stock(build, image)
    require(audit.rom(image, build)['a8'][10] == 77, 'different mode table')
    log = folder/'points.log'
    seal = phase.digest(log)
    require(seal == expected, 'foreign boot')
    lines = log.read_text().splitlines()
    cfg = json.loads((folder/'fixture.json').read_text())
    wire = json.loads((folder/'stream.json').read_text())
    initial = ('792bc14b0bf4650b05e4e631623cbb9caa006a92d4b3a93109203624fc991b49',
               display.INPUTS['C1.62', 'nlog'])[i]
    wire48 = wire['timed']
    if paired is not None:
        require(menu and name == name[:3]+paired and paired in ('On', 'Off'), 'foreign pair')
    if menu:
        import run_nikon_menu
        import relink_nikon_menu
        require(arm == 'M0' and not native and mod.CHOICE == relink_nikon_menu.CHOICE, 'wrong menu mode')
        if paired is None:
            menu_keys, _, end_at = run_nikon_menu.schedule('triple')
        else:
            import run_nikon_avc46
            menu_keys, _, end_at = run_nikon_avc46.schedule(paired)
        wire48 = [r for r in wire['timed'] if r[0] <= 48_000_000_000]
        pulse = [r for r in wire48 if r[0] > 46_000_000_000]
        continuation = [[t+delta*10**9, k, v] for delta in range(2, end_at-46, 2)
                        for t, k, v in pulse if t+delta*10**9 <= end_at*10**9]
        require(wire48+continuation == wire['timed'], 'different recurring EX schedule')
        binary = relink_nikon_menu.EXPECTED
    else:
        binary, end_at = mod.EXPECTED, 48
    require(fidelity.digest(json.dumps(cfg['initial'], sort_keys=True).encode()) == initial
            and wire['observer'] == 'wire' and wire['deadline'] == 37600
            and fidelity.digest(json.dumps(wire48).encode()) ==
            '5c9038ae1ac4e0cce1cc73060844706bfaa34bf800a66d9d8b04b0f3901bbe20',
            'changed flash, card, sensor input or EX schedule')
    sites = prod.life.markers(i, 'W')
    sites.update({k: p[i] for k, p in prod.EXTRA.items()})
    require(json.loads(lines[-1]) == cfg and cfg['build'] == build and cfg['master'] == phase.MASTER[name[:3]]
            and cfg['pin'] == fidelity.cold.PIN and cfg['binary'] == binary and cfg['lane'] == name[:3]
            and cfg['case'] == cfg['medium'] == 'record' and cfg['observer'] == 'rec' and cfg['bars'] == '1'
            and cfg['schedule'] == 'after_wide' and cfg['end_at'] == end_at and cfg['arm'] == 'sham'
            and cfg['settings'] == list(map(list, prod.ddc.request(1, 10, 'nlog')))
            and cfg['dump_w1'] is (paired is None) and cfg['sites'] == sites and cfg['sink'] == prod.ddc.SINK[i]
            and cfg['snapshot'] == prod.ddc.full.CELLS[i][2] and phase.host_status(cfg) == 'PASS',
            'changed observer, controls or host outcome')
    require([l for l in lines if l.startswith('Case: ')] ==
            ['Case: '+build+' defaults', 'Case: '+build+' record']
            and not any(' fault ' in l[:28] or 'VTIME-ERROR' in l for l in lines), 'probe failure')
    j = lines.index('Case: '+build+' record')
    require(lines[:j].count('  VTIME-END') == lines[j:].count('  VTIME-END') == 1
            and f'  VTIME-AT {end_at}' in lines[j:], 'missing cold boot or extra intervention')
    defaults(lines[:j])
    lines = lines[j:]
    if (menu or name[3:] in ('VL', 'M2E')) and any(s.startswith('LE ') for s in lines):
        # The additional passive callback can precede DC36 at the *same*
        # instruction. Preserve the sealed unfiltered sequence for the CPU
        # ledger; omit only passive observations from the legacy projection.
        if observer is not None:
            observer.extend(lines)
        extra = ('AV46 ', 'memory_region_ops_') if paired else ()
        lines = [s for s in lines if not s.startswith(('LE ', 'LS ', 'RU ', 'FC ')+extra)]
    code = 'M1' if arm in ('M2L', 'M2E', 'M2S') else arm
    split = settings(lines, code, installed(image, i, code, native))
    for f in ('ddc.jsonl', 'events.jsonl', 'run.json'):
        require(phase.digest(folder/f) == cfg['final'][f], 'cross-run events')
    events, trace = ([json.loads(v) for v in (folder/f).read_text().splitlines()]
                     for f in ('events.jsonl', 'ddc.jsonl'))
    run = json.loads((folder/'run.json').read_text())
    require(run['events'] == events and not any(r[0] == 'probe_error' for r in events+trace)
            and all(run[k] == cfg[k] for k in ('build', 'master', 'pin', 'case'))
            and run['keys'] == (menu_keys if menu else 'v@20,r@35,r@38'+(
                '.50' if name[3:] == 'VL' else
                ',r@41.50,r@44.42' if arm == 'M2S' else
                ',r@42,r@44.92' if arm == 'M2E' else ',r@42,r@45' if arm.startswith('M2') else ''))
            and all(s.get(hex(k)) == v for _, _, s in trace for k, v in cfg['settings']),
            'wrong ledger or saved request')
    life = prod.life
    rows = life.bind(lines, trace, cfg['sites'], cfg['cells'], [e for e in events if e[0] == 'key4'])
    prior.no_link(lines, rows)
    life.publication(rows, i, 'nlog', False, None)
    inputs = [r for r in rows if 'choice43' in r]
    if arm in ('M2L', 'M2E', 'M2S'):
        step, = inputs
        require(step['tag'] == 'phase' and step['phase'] == 7 and step['cpu'] == 0
                and step['choice43'] == [mod.CHOICE, 1, 0], 'unexpected guest choice')
        stop = f"TP {step['t']} stop 0 {cfg['sites']['phase']} 0"
        split = lines.index(stop)+1
    else:
        require(not inputs, 'unregistered user input')
    return cfg, lines, rows, events, trace, split


def single(lines, rows, events, trace, cfg, i, *, late=False, menu=False):
    life, build = prod.life, cfg['build']
    dispatch = life.requests(rows, i, [('boot', 1), ('lever', 1)] + [('boot', 1)]*menu +
                             [('start', 1), ('stop', 1)])
    result = life.recording(rows, trace, events, lines, cfg, 'C', dispatch, late_key=late)
    intent, request, admit, opener, start = [prod.one(rows, k) for k in
                                             ('intent', 'before_request', 'admit', 'opener', 'accepted')]
    prod.order(intent, request, admit, opener, start)
    require(request['regs'][0] == prod.verify_flow(events, build) and not admit['inhibit']
            and opener['preset'] == [1, 2, 0], 'changed admission or encoder preset')
    keys = prod.pick(rows, 'key')
    key = keys[-1]
    require(len(keys) == 2 and key['phase'] == 3 and key['regs'][14] == (0x1020d26d, 0x1020d23f)[i]
            and [r['args'] for r in keys] == [[0, 1]]*2, 'not manual START and STOP')
    times = dict(start=result['accepted'], key=key['t'], stop=result['stop'])
    return times


def registration(lines, rows, build, times, factories):
    route = audit.route
    f, cfg, word, _ = factories[0]
    first, = [r for r in prod.pick(rows, 'refresh') if r['frame34'][1:3] == [1, 10]]
    begin, = [r for r in prod.pick(rows, 'stream_init') if r['regs'][0] == 9]
    release, = [r for r in prod.pick(rows, 'stream_end') if r['regs'][0] == 9 and r['t'] > begin['t']]
    j = rows.index(begin)
    select = prod.pick(rows[:j], 'job_input')[-1]
    builder, post = rows[j+1:j+3]
    require(first['frame34'] == [f, 1, 10, 0, 0, 1, cfg, 1, word, 1]
            and first['phase'] == 2 and f and cfg
            and first['regs'][1:3] == [route.CALLBACKS[build][1], route.OPS[build][1][0]]
            and [builder['tag'], post['tag']] == ['stream_builder', 'stream_publish']
            and all(r['cpu'] == 0 for r in (first, select, begin, builder, post))
            and release['regs'][4] == 10 and release['registered9'] == 1, 'wrong F1 or stream')
    prod.order(first, select, begin, builder, post, release)
    _, call, ret, init, stream = route.STREAM[build]
    job = route.CALLER[build].input_job
    x, y, z, t = (r['regs'] for r in (select, begin, builder, post))
    require(x[14] == route.LINKS[build][3] and x[0] == 10 and y[14] == ret+1
            and y[:2] == [9, job] and y[8] == 9 and f == x[4] == y[4] == t[4]
            and first['regs'][0] == x[9] == y[9] != 0
            and z[:3] == [job, stream+0x88, stream+0x48] and z[9] == 9
            and z[14] == init+0xb3 and z[15] == route.BUILDER[build]
            and t[:4] == [9, 0, 0, job] and t[14] == call+0x2d
            and [r['registered9'] for r in (begin, builder, post)] == [0, 0, 1],
            'foreign job-9 builder or registration')
    active = [r for r in rows if post['t'] <= r['t'] < times['key']]
    require(post['t'] < times['start'] < times['key'] < release['t']
            and all(r['frame34'][2] == 10 for r in prod.pick(active, 'refresh'))
            and all(r['regs'][3] == job for r in prod.pick(active, 'stream_publish')
                    if r['regs'][0] == 9), 'changed registration')
    reg = dict(init=begin['t'], publish=post['t'], release=release['t'])
    end = graph.anchor(lines, release)['index']
    intervals = [graph.bracket(lines, k) for _, _, _, k in factories]
    require(all(b < times['key'] or a > times['key'] for a, b in intervals), 'ambiguous STOP boundary')
    reg.update(before_key=sum(b < times['key'] for _, b in intervals),
               witnesses=graph.continuous(lines, rows, build, reg, end), f1=first['t'],
               job=hex(job), frame=hex(f), cfg=hex(cfg))
    return reg


def samples_in(lines, build):
    i = int(build == 'C1.62')
    site = dict(factory=0x103217f2-0x974*i, refresh=0x102686b6-0x13c*i,
                job=0x102d4bdc-0x3b4*i, rgb=0x103628b4-0xad8*i)
    branch = {site['rgb']-12: 'clear', site['rgb']-4: 'copy', 0x10266012-0x13c*i: 'disarm'}
    cpu1 = {prod.OWNER[k][i]: k for k in ('config34', 'tables34')}
    samples, stamp, waiting = [], 0, []
    for n, line in enumerate(lines):
        if line.startswith('TP '):
            stamp = int(line.split()[1])
            for event in waiting:
                event['upper'] = stamp
            waiting.clear()
        elif line.startswith('LT profile 0 '):
            samples.append(('profile', stamp, None, [int(x, 16) for x in line.split()[3:]], None))
        elif line.startswith('MC40 '):
            event = witness(lines, n-2)
            tag, *values, payload = line.split()[1:]
            require(event['pc'] == site[tag], 'unbound MC40 '+tag)
            if event['cpu'] == 0:
                waiting.append(event)
                samples.append((tag, stamp, event, [int(x, 16) for x in values], bytes.fromhex(payload)))
        elif line.startswith('DC36 ') and int(line.split()[1], 16) in cpu1:
            event = witness(lines, n)
            if event['cpu'] == 1:
                waiting.append(event)
                samples.append((cpu1[event['pc']], stamp, event, None, None))
        elif line.startswith('DC36 ') and int(line.split()[1], 16) in branch:
            event = witness(lines, n)
            if event['cpu'] == 0:
                samples.append((branch[event['pc']], stamp, event, None, None))
    return samples


def transfer_limit(rows, end):
    """The last CPU0 init may straddle 'finished'; never borrow the following init."""
    return next((r['t'] for r in rows if r['t'] >= end and
                 r['tag'] in ('refresh', 'rgb_init', 'stream_end')), end)


def cpu1_windows(scope, samples, build, end):
    """Project only complete CPU1 pairs, keeping every factory and CPU0 descriptor.

    A later recording can have rgb_init without either CPU1 call. Never
    infer a matrix update from that event. matrix_calls below also rejects
    unpaired MMIO; registers independently requires the last measured words.
    """
    starts = prod.pick(scope, 'rgb_init')
    _, frames = cc.mc.refresh_order(scope, build)
    calls = [s for s in samples if s[0] in ('config34', 'tables34') and scope[0]['t'] <= s[1] < end]
    skip, missing = set(), []
    for n, r in enumerate(starts):
        hi = starts[n+1]['t'] if n+1 < len(starts) else end
        pair = [s for s in calls if r['t'] <= s[1] < hi]
        if not pair and n >= 2:
            skip.add(id(r))
            missing.append(frames[n])
        else:
            require([v[0] for v in pair] == ['config34', 'tables34']
                    and pair[1][2]['upper'] <= hi, 'incomplete or straddling CPU1 pair')
    return [r for r in scope if id(r) not in skip], missing


def color_proof(lines, rows, build, image, enabled, jobs, aux, reg, used, complete=True, *, menu=False):
    """Reuse the original consumer prediction, not its external intervention."""
    scope, start, end = cc.mc.mode_interval(rows)
    lines = [s for s in lines if not s.startswith('IO34 ') or
             s.startswith('IO34 expeed6.mipu ') and int(s.split(None, 5)[4], 16) in cc.MATRIX_WORDS]
    samples = samples_in(lines, build)
    report = cc.consumer(scope, [s for s in samples if s[1] < end], build, image, 'D' if enabled else 'A')
    loads = prod.windows(lines, build, image)
    upload = color.once([e for e in loads if scope[0]['t'] <= e[0] < end], 'missing/repeated upload')
    require(all(hi < scope[0]['t'] and tone == 'off' for lo, hi, tone in loads if lo < scope[0]['t']),
            'unexpected override before mode 10')
    report['upload'] = upload
    # The same ordered calls, LR, CFG source and all ten writes are still mandatory.
    limit = transfer_limit(rows, end)
    if menu:
        scope, report['no_cpu1_pair'] = cpu1_windows(scope, samples, build, limit)
    report['cpu1'] = cc.transfer(scope, samples, build, report, upload, limit)
    updates = cc.matrix_calls(lines, scope, samples, build, limit)
    report['matrix_calls'] = len(updates)
    first = report['first']
    require(first['factory_upper'] <= first['conversions'][0] < first['conversions'][1] < reg['f1']
            and first['refresh'] == reg['f1'] and first['cfg'] == reg['cfg']
            and first['settings'] == [int(enabled), 0]
            and first['init'] < upload[0] < upload[1] < reg['init'], 'not the original F1 color load')
    expected = 'nlog' if enabled else 'off'
    require(upload[2] == expected, 'wrong RGB')
    report.update(registers(lines, jobs, aux, build, image, start, end, used, updates, upload, complete))
    return report


def registers(lines, jobs, aux, build, image, start, end, used, updates, upload, complete):
    positions = [j for j, s in enumerate(lines) if s.startswith('LC fe ')]
    expected = {f'regs-{j["raw"]}.bin' for j in jobs.values()}
    require(len(positions) == len(jobs) == len(expected)
            and (not complete or {p.name for p in aux.glob('regs-*.bin')} == expected), 'unpaired registers')
    proofs, sensor, signatures = {}, [], {}
    for (dev, job), pos in zip(jobs.items(), positions):
        g = job['raw']
        regs = (aux/f'regs-{g}.bin').read_bytes()
        require(job['pitch'] == 2016 and digest(regs) == job['registers']
                and job['time'] > upload[1], 'foreign registers or develop before upload')
        sample = color.render(lines[pos:pos+3], job, g)
        matrix_time = cc.check_matrix(regs, job['time'], updates)
        status, values = cc.fingerprint(regs, image, build, upload[2])
        full(status, upload[2], values)
        cc.sensor_change(sensor, g, job['time'], start, sample, values)
        signatures[values['digest']] = values
        if g in used:
            require(job['stores'], 'no W8 store')
            proofs[g] = dict(profile=status, dev=dev, time=job['time'], matrix_write=matrix_time,
                             raw_sha256=job['hashes'][0], regs_sha256=job['registers'],
                             exposure=sample['exposure'], green=sample['green'], gains=sample['gains'])
    require(proofs and set(proofs) == set(used), 'missing requested FE generation')
    return dict(used=proofs, profiles=signatures, jobs=len(jobs), sensor_changes=sensor, profile=upload[2])


def full(status, expected, values):
    require(status == expected and expected in ('off', 'nlog')
            and values['digest'] == prod.FINGERPRINT[expected] and values['weights'] == (256, 0),
            'partial or residual profile')


def pictures(aux, cfg, model, scene_path, lines, jobs, writes, reads, records, reg, seal, evidence,
             inputs, history, *, writer_limit=4):
    observations = []
    history = [s for s in history if s.startswith(('JR ', 'BY '))]
    lines = [s for s in lines if s.startswith(('DI ', 'FE34 ', 'LC fe ', 'TP ', 'PX '))]
    calls = frames.lineage.producer_calls(history)
    with TemporaryDirectory() as tmp:
        lib, exe = color.compile_replay(model, Path(tmp))
        scene = color.marked_scene(scene_path.read_bytes(), cfg['initial']['../scene.bin'])
        end = max(r['consumed']['dev'] for r in records.values() if r['consumed'])
        data = baseline.restore(Path(tmp), aux, history, end, None)
        for k, rec in sorted(records.items()):
            read = reads[k]
            if read['generation'] is None:
                if read['writer'] is None:
                    continue  # media.inputs still checks the actual bytes and counts the presentations.
                w = writes[read['writer']]
                dev = w['develop']
                path = Path(tmp)/f'w1-{dev}.bin'
                if not path.exists():
                    path.symlink_to((aux/path.name).resolve(strict=True))
                surface = (inputs/f'input-{k}.bin').read_bytes()
                negative = display.unresolved(Path(tmp), history, jobs, w, surface, writer_limit=writer_limit)
                observations.append(dict(index=k, verified=False, boot=seal, raw=None, digest=color.digest(surface),
                                      load=read['time'], packet=rec['packet'], w1=w['time'], dev=dev,
                                      status=w['status'], base=w['bus']['base'], census=negative,
                                      stores=[x['y'] for x in jobs[dev]['stores']]))
                continue
            g = rec['consumed']['fe']
            require(g and (inputs/f'input-{k}.bin').read_bytes() ==
                    (aux/f'w1-{rec["consumed"]["dev"]}.bin').read_bytes(),
                    'read does not equal completed W1')
            w = writes[read['writer']]
            dev = w['develop']
            job = jobs[dev]
            match = evidence['used'][g]
            require(g == job['raw'] and reg['publish'] < min(job['time'], rec['enqueue'])
                    and read['time'] < reg['release'] and w['status'] == 'matched_scope'
                    and [s for s in lines if s.startswith('FE34 ') and int(s.split()[2]) == g] ==
                    ['FE34 %d %d 2022 1138 15' % (job['time'], g)], 'out of session or wrong FE')
            regs = (aux/f'regs-{g}.bin').read_bytes()
            sample = color.render(lines, job, g)
            raw = color.render_scene(lib, scene, sample, g)
            frame = subprocess.check_output([exe], input=regs+raw)
            y = color.color.COLD_Y
            require(color.digest(regs) == job['registers'] and len(frame) == y*3//2
                    and [color.digest(v) for v in (raw, frame[:y], frame[y:])] == job['hashes']
                    and match['raw_sha256'] == job['hashes'][0] and match['dev'] == dev
                    and match['exposure'] == sample['exposure'], 'different RAW, register set or MIPU plane')
            baseline.trace(data, history, calls, jobs, w)
            surface = (inputs/f'input-{k}.bin').read_bytes()
            require([surface[1920*525+260+200*j] for j in range(8)] == w['taps'], 'wrong taps')
            observations.append(dict(index=k, verified=bool(rec['before_stop']), mode=10, profile=match['profile'],
                                  instance=reg['publish'], boot=seal, raw=g, raw_ns=job['time'], load=read['time'],
                                  newest=read['latest_raw'], exposure=sample['exposure'], register=job['registers'],
                                  digest=color.digest(surface), dev=dev, packet=rec['packet'], pair=rec['pair'],
                                  queued=rec['queued'], slotted=rec['slotted'], w1=rec['consumed']['ns'],
                                  raw_sha=job['hashes'][0], age=rec['raw_age'], enqueue=rec['enqueue']))
    return observations


def per_frame(lines, events, build, times, reads, jobs, writes, nals, path):
    """Match 3,1,2 programmed slots, including the two trailing bank refills."""
    banks, end = media.avc.inputs.batches(lines, build, events, nals, True)
    pc = frames.owner.PC['enqueue'][int(build == 'C1.62')]
    stamps = [int(r[1]) for r in map(str.split, lines) if r[:1] == ['TP'] and r[2] == 'stop'
              and r[4:] == [str(pc), '0']]
    entries = frames.owner.queues(events, stamps)
    paths = [s for s in lines if s.startswith(('PX ', 'VF '))]
    count = len(media.avc.tracks(path, True)[0])
    records = {}
    require(times['start'] < stamps[0] and 0 < count <= len(reads), 'unbound native queue')
    for k, read in reads.items():
        selected = banks[k//3][k % 3]
        packet = entries[selected['enqueue']-1]
        require(tuple(read['pair']) == selected['pair'] and read['slot'] == selected['slot']
                and [t for t, _ in read['programmed']] == selected['program_ns']
                and packet['ns'] < selected['program_ns'][0] < selected['program_ns'][1] < read['time']
                and not any(p['pair'] == packet['pair'] and p['ns'] < read['time']
                            for p in entries[packet['ordinal']:]), 'competing or stale native packet')
        rec = frames.load(k, read, packet, jobs, writes, times['start'], times['key'])
        rec.update(bank=k//3+1, ack=selected['bank_ack_ns'])
        for label, deadline in (('queued', rec['enqueue']), ('slotted', rec['program'][1])):
            frames.earlier_planes(paths, read['pair'], rec[label], deadline)
        if k < count:
            records[k] = rec
    return records, dict(banks=len(banks), accepted=len(entries), end=end)


def drain_deliveries(rows, lines, build, events, times, jobs, writes, reads, nals, count, *,
                     menu_word=None, end_ns=48_000_000_000):
    """Shifted second keys: distinguish active submission from phase-4 drain.

    Do not give the second IDR source credit or pretend the STOP key was later.
    The original direct checker still requires phase 3 for all ordinary trials.
    """
    i = int(build == 'C1.62')
    entries, groups, records = display.packets(lines, events, build, times['start'], times['key'],
                                               reads, jobs, writes, [])
    if menu_word is None:
        require(count == 30 and sorted(records) == [0, 15], 'different shifted-key publication')
        late = [15]
    else:
        require(menu_word in (1, 0x10001) and sorted(records) == list(range(0, count, 15)),
                'wrong profile or missing published IDR')
        late = [k for k in sorted(records) if reads[k]['time'] >= times['key']]
        require(not late or (late == [max(records)] and late[0] > 0), 'not a single final drain load')
    sends = prod.pick(rows, 'submit34')
    guards = [e[1] for e in events if e[0] == 'guard']
    stamps = [int(s[1]) for s in map(str.split, lines) if s[:1] == ['TP'] and s[2] == 'stop'
              and s[4:] == [str(audit.PC['guard'][i]), '0']]
    require(all(e[2] == 0xc181177c for e in events if e[0] == 'guard')
            and guards == [1]*len(entries)+[3]*(len(sends)-len(entries)), 'different guard')
    accepted = audit.accept(sends, guards, stamps, entries, end_ns=end_ns)
    work = [r for r in rows if r['tag'] in ('job_input', 'refresh', 'rgb_init', 'submit34')]
    for k in sorted(records):
        phase_id = 4 if k in late else 3
        record, packet, send = records[k], entries[k+2], accepted[k+2]
        p = work.index(send)
        frame, _ = audit.route.work_group(work[p-4:p]+[work[p+1]], build, 10, phase_id)
        f, _, m, flag, ordinal, _, cfg, lane, word, option = work[p-3]['frame34']
        x = send['regs']
        descriptor, one, zero, slot, submitted = send['packet34']
        require(f == frame == x[4] != 0 and (m, flag, lane, word, option) == (10, 1, 1, menu_word or 1, 1)
                and cfg and ordinal == submitted and x[0] == x[13] != 0 and send['cpu'] == 1
                and x[2] == audit.route.OPS[build][1][1] and x[14] == audit.route.GRAPH_SITES[build].dispatch+3
                and slot and descriptor == slot+0x18 and (one, zero) == (1, 0)
                and record['packet'] == packet['ordinal'] == k+3 and send['phase'] == phase_id
                and times['start'] < send['t'] < packet['ns'] < record['load'],
                'foreign node, call or acceptance')
        if k not in late:
            require(record['load'] < times['key'], 'late active input')
        else:
            require(times['key'] <= times['stop'] < send['t'] and not record['before_stop'],
                    'expected drain, never a pre-STOP source')
        for label, deadline in (('queued', record['enqueue']), ('slotted', record['program'][1])):
            frames.earlier_planes(lines, reads[k]['pair'], record[label], deadline)
    hits = list(frames.boundary.witnesses(lines, {v: k for k, v in display.sites(i).items()}))
    delivery = display.delivery(lines, nals, hits, i, count)
    return records, dict(delivery, refill=display.refill(hits, entries, groups, i),
                         order=display.refill_order(lines, hits, nals), offers=len(sends),
                         accepted=len(accepted), after_key=[k+1 for k in late])


def second_dispatch(rows, i):
    """The second wrapper can finish before phase 0 advances, unlike the first START."""
    sources = [('start', 1), ('stop', 1)]
    lr = dict(start=(0x10541c65, 0x1053e155), stop=(0x10541d75, 0x1053e265))
    first = prod.pick(rows, 'dispatch_in')[0]['phase']
    require(first in (0, 1), 'late second dispatch')
    tags = ('dispatch_in', 'builder', 'selector', 'update', 'check_gate', 'resolve', 'resolved')
    require([s['tag'] for s in rows if s['tag'] in tags] == list(tags)*len(sources),
            'different or partial dispatch')
    GATE, SITES33 = prod.life.GATE, prod.life.SITES33
    out = {}
    for j, (name, value) in enumerate(sources):
        group = [prod.pick(rows, k)[j] for k in tags]
        prod.order(*group)
        d, b, s, u, test, res, end = group
        require(d['regs'][14] == (0x10620e67, 0x10621327)[i] and d['stack'][9] == lr[name][i]
                and d['regs'][:3] == [1, 1, 0] and {v['cpu'] for v in group} == {0} and
                {v['phase'] for v in group} == {(first if name == 'start' else 6)},
                'invalid dispatch')
        require(b['regs'][14] == (0x106bf50b, 0x106c2227)[i] and
                s['display'][:2] == [(0xc1d0d0bc, 0xc1d0a63c)[i], SITES33['callback'][i]+1],
                'wrong builder or display object')
        require(b['regs'][0] == s['regs'][4] == u['regs'][0] == test['regs'][5] and
                s['value'] == u['candidate'] == value and s['display'][2] == value+1 and
                test['regs'][:2] == [1, value] and test['regs'][6] == GATE and
                test['regs'][13] == res['regs'][1] and res['keys'] == [0x40010000]
                and res['regs'][0] == 1 and not prod.pick(rows, 'setter'), 'changed second gate')
        out[name] = (d, s, res, end)
    return out


def second_start(lines, rows, events, trace, cfg, i, closed, arm, *, menu_keys=None):
    life = prod.life
    dispatch = second_dispatch(rows, i)
    keys = prod.pick(rows, 'key')
    key_start, key_stop = {'M2S': (41_500_000_000, 44_420_000_000),
                           'M2E': (42_000_000_000, 44_920_000_000)}.get(arm, (42_000_000_000, 45_000_000_000))
    if menu_keys is not None:
        key_start, key_stop = menu_keys
    edges = [f'expeed6.keys: movie-record {edge} at {ns/1e9:.3f} s'
             for start in (key_start, key_stop)
             for edge, ns in (('down', start), ('up', start+100_000_000))]
    require([s for s in lines if s.startswith('expeed6.keys: movie-record ')] == edges
            and len(keys) == 2 and all(t <= observed['t'] < t+100_000_000
                                       for t, observed in zip((key_start, key_stop), keys))
            and keys[-1]['phase'] == 3 and keys[-1]['regs'][14] == (0x1020d26d, 0x1020d23f)[i]
            and [r['args'] for r in keys] == [[0, 1]]*2, 'missing second manual recording')
    require([d['cache'][1:] for d in life.decisions(trace, False)] == [[1, 0]]*(3 if menu_keys and menu_keys[0] == 57_920_000_000 else 2), 'upper gate')
    phases = prod.pick(rows, 'phase')
    require([s['phase'] for s in phases] == list(range(8 if closed else 6)), 'phase progression')
    judge = prod.one([s for s in rows if s['phase'] == 2], 'judge')
    require(judge['regs'][:2] == [0, 1] and judge['regs'][14] ==
            (0x1045a68f, 0x104597bb)[i], 'different admission recheck')
    intent, request, admit, opener, start, stop = [prod.one(rows, k) for k in
         ('intent', 'before_request', 'admit', 'opener', 'accepted', 'finished')]
    prod.order(intent, request, admit, opener, start)
    admitted = next(j for j, v in enumerate(events) if v[0] == 'admit')
    free, = {v[3] for v in events[:admitted] if v[:3] == ['slot', 0, 5] and v[3] > 0}
    req = request['regs'][0]
    require(not admit['inhibit'] and opener['preset'] == [1, 2, 0], 'changed preset or admission')
    if closed:
        require(req == prod.verify_flow(events, cfg['build'], free=free), 'different request')
    else:
        tags = ('request', 'admit', 'start', 'stop', 'fs_close', 'moov', 'join', 'joined')
        expected = [['request', req, (0x1045ab75, 0x10459ca1)[i]],
                    ['admit', 1, 0, 1, 1, 1, 1, 5, free], ['start', req, 1], ['stop', 0]]
        require([e for e in events if e[0] in tags] == expected, 'not a stopped incomplete clip')
    if dispatch['start'][0]['phase'] == 0:
        prod.order(intent, dispatch['start'][0], dispatch['start'][-1], phases[0], phases[1])
    else:
        prod.order(intent, phases[0], dispatch['start'][0], dispatch['start'][-1], phases[1])
    prod.order(phases[1], judge, start, phases[2],
               keys[1], phases[3], stop, phases[4], phases[5], dispatch['stop'][0], *phases[6:])
    require(not any(s['phase'] == 3 for s in prod.pick(rows, 'judge')) and
            all(s['snap'] == [0, 1, 0, 0] == [s[k] for k in ('0x3300', '0x16a5', '0x1688', '0x16bf')]
                for s in rows if start['t'] <= s['t'] <= stop['t']), 'active profile or evaluator changed')
    if not closed:
        return dict(start=start['t'], key=keys[1]['t'], stop=stop['t'])
    closes = life.close_times(lines, cfg['build'], stop['t'])
    require(dispatch['stop'][-1]['t'] < closes['fs_close'] < closes['close'] < phases[7]['t'],
            'different order vs writer')
    return dict(start=start['t'], key=keys[1]['t'], stop=stop['t'])


def double(folder, cfg, lines, rows, events, trace, split, image, model, scene, expected, arm):
    """Treat the second session as a new instance, never as new footage of the first."""
    i = int(cfg['build'] == 'C1.62')
    switch = 41_000_000_000 if arm == 'M2' else next(r['t'] for r in rows if 'choice43' in r)
    require(split < len(lines) and len(rows) == len(trace)
            and graph.bracket(lines, split)[0] <= switch <= graph.bracket(lines, split)[1],
            'missing switch boundary')
    boundary = next(n for n, r in enumerate(rows) if r['t'] > switch)
    join = next(n for n, r in enumerate(events) if r[0] == 'joined')
    cut = next(n for n, r in enumerate(events) if n > join and r == ['close', 0])+1
    count = sum(k.endswith('.MOV') for k in cfg['final'])
    require(count in (1, 2), 'missing first clip')
    clips = []
    for ordinal, section, records, log in (
            (1, lines[:split], rows[:boundary], events[:cut]),
            (2, lines[split:], rows[boundary:], events[cut:])):
        times = (single(section, records, log, trace[:boundary], cfg, i) if ordinal == 1
                 else second_start(section, records, log, trace, cfg, i, count == 2, arm))
        # Keep prior RAW/develop ordinals and W1 history; only the codec counter restarts.
        prefix = [] if ordinal == 1 else sensor_only(lines[:split])
        traffic = fidelity.traffic(prefix+section, False, long_session=True, unbound=[])
        clips.append(analyze_clip(folder, cfg, section, records, log, times, arm, False,
                                  image, model, scene, expected, ordinal, prefix+section, traffic, count))
    first, last = clips
    require(first['closing']['close'] < switch < last['registration']['f1']
            and first['registration']['release'] < switch and first['color']['profile'] == 'nlog',
            'switch before closure or during previous registration')
    last['switch_ns'] = switch
    last.update(switch_result(last))
    if count == 2:
        require(first['media']['sha256'] != last['media']['sha256'], 'duplicate movie')
    return clips


def switch_result(last):
    """Restored registers do not establish the owner of the second movie."""
    profile = 'PASS' if last['color']['profile'] == 'off' else 'FAIL'
    start = last['times']['start']
    carry, unknown = [], []
    for source in last.get('sources', []):
        if source.get('w1') is not None and source['w1'] < last['registration']['f1']:
            carry.append(dict(sample=source['index']+1, shown=source['shown'],
                              w1=source['w1'], dev=source['dev'], load=source['load']))
        elif not source['verified'] or source.get('profile') != 'off' or source['raw_ns'] <= start:
            unknown.append(source['index']+1)
    if carry or profile == 'FAIL':
        switch = 'FAIL'
    elif unknown or last['media']['status'] != 'PASS' or not last.get('sources'):
        switch = 'BLOCKED'
    else:
        switch = 'PASS'
    return dict(switch_profile=profile, switch=switch, old_w1=carry, unresolved=unknown)


def sensor_only(lines):
    return [s for s in lines if not (s.startswith(('TP ', 'PX ', 'VF ')) and
                                     s.split()[2] in ('sync', 'read', 'nal'))]


def analyze_clip(folder, cfg, lines, rows, events, times, arm, native, image, model, scene,
                 seal, ordinal, history, traffic, clips):
    build = cfg['build']
    i = int(build == 'C1.62')
    choice = arm in ('K', 'M1', 'M2', 'M2L', 'M2E', 'M2S') and ordinal == 1
    if ordinal == 2:
        # Measure the live read, not the value reported by the boot-window input.
        (observed,) = {int(s.split()[11], 16) for s in lines if s.startswith('FW43 1 ')}
        require(observed in (0, 1), 'unrecognized choice')
        choice = bool(observed)
    enabled = arm.startswith('M') and choice
    factories, execution_report = execution(lines, i, arm, choice)
    reg = registration(lines, rows, build, times, factories)
    jobs, writes, reads, nals = traffic
    aux = folder/'aux'
    inputs = aux if ordinal == 1 else folder/'second'
    if native:
        reads, nals = media.native_reads(aux, lines, writes)
    else:
        audit.stable_inputs(history, writes, reads)
    current = {k: v for k, v in jobs.items() if ordinal == 1 or v['time'] >= reg['f1']}
    if ordinal > clips:
        require(not (folder/'DSC_0002.MOV').exists(), 'unexpected second MOV')
        taps, loads = media.trace(lines, nals, False)
        require(set(reads) == set(loads), 'unbound second encoder read')
        used = [r['generation'] for r in reads.values() if r['generation'] is not None]
        proof = color_proof(lines, rows, build, image, enabled, current, aux, reg, used, False)
        return dict(registration=reg, times=times, execution=execution_report, color=proof,
                    media=dict(status='BLOCKED', emitted=len(nals), taps=len(taps), loads=len(loads),
                               reason='no second fs_close / moov / joined or closed guest MOV'))
    path = folder/f'DSC_{ordinal:04d}.MOV'
    require(phase.digest(path) == cfg['final'][path.name], 'wrong MOV')
    seq = [r for r in rows if r['t'] >= reg['f1']]
    if native:
        records, worker = per_frame(lines, events, build, times, reads, jobs, writes, nals, path)
    else:
        count = len(display.movie.stream.inspect_movie(path)['video']['samples'])
        args = (seq, lines, build, events, times, jobs, writes, reads, nals, count)
        if arm == 'M2S' and ordinal == 2:
            records, worker = drain_deliveries(*args)
        else:
            records, worker = prior.deliveries('D' if enabled else 'A', *args)
    used = [reads[k]['generation'] for k in records if reads[k]['generation'] is not None]
    proof = color_proof(lines, rows, build, image, enabled, current, aux, reg, used, not arm.startswith('M2'))
    sources = pictures(aux, cfg, model, scene, lines, jobs, writes, reads, records, reg, seal,
                       proof, inputs, history)
    require(all(not s['verified'] or times['start'] < s['raw_ns'] <= s['w1'] <
                s['load'] < times['key'] for s in sources), 'outside active recording')
    result = media.check(folder, cfg, lines, times, reads, nals, sources, native, ordinal=ordinal, clips=clips)
    result['credit'] = prior.credit(result['sources'], reg, seal)
    result.update(registration=reg, times=times, worker=worker, color=proof, execution=execution_report)
    return result


def check(folder, image, model, scene, expected):
    name = folder.name
    native = name[3:] in ('VA', 'V0', 'V1', 'V1R', 'VL')
    arm = name[3:].removesuffix('R')
    if native:
        arm = 'A' if arm == 'VA' else 'M1' if arm == 'VL' else 'M'+name[4]
    require(name[:3] in ('170', '162') and arm in ('A', 'K', 'M0', 'M1', 'M2', 'M2L', 'M2E', 'M2S'), 'unknown recipe')
    cfg, lines, rows, events, trace, split = boot(folder, name, image, arm, native, expected)
    build = cfg['build']
    i = int(build == 'C1.62')
    if arm.startswith('M2'):
        results = double(folder, cfg, lines, rows, events, trace, split, image, model, scene, expected, arm)
    else:
        times = single(lines, rows, events, trace, cfg, i, late=name[3:] == 'VL')
        traffic = fidelity.traffic(sensor_only(lines) if native else lines, False, long_session=True, unbound=[])
        results = [analyze_clip(folder, cfg, lines, rows, events, times, arm, native,
                                image, model, scene, expected, 1, lines, traffic, 1)]
    for j, r in enumerate(results, 1):
        section = lines[:split] if j == 1 else lines[split:]
        segment = rows if len(results) == 1 else [
            s for s in rows if (s['t'] <= results[1]['switch_ns']) == (j == 1)]
        # The final in-flight refresh can finish *after* stream_end.
        begin = r['registration']['f1']
        limit = next((v['t'] for v in prod.pick(segment, 'refresh')
                      if v['t'] > begin and v['frame34'][2] != 10), 48_000_000_000)
        scope = [v for v in segment if begin <= v['t'] < limit]
        refresh, init = cc.mc.refresh_order(scope, build)
        events = origin.live(section, build)
        require(all(w['clip'] == 1 for w in events), 'unexpected recording instance')
        expected_store = r['execution']['stores'] > 0
        require(len(events) == r['execution']['factories']
                and all((v['ordinal'], v['selector'], v['narrow'], v['wide']) ==
                        (n, int(expected_store), int(n <= len(refresh)), int(n in init))
                        for n, v in enumerate(events, 1)), 'mismatched source, execution or read count')
        r['writers'] = events
    return dict(name=name, build=build, controls=isolation(image, i), boot=expected, install=installed(image, i, 'M1' if arm in ('M2L', 'M2E', 'M2S') else arm, native),
                initial=cfg['initial'], host='PASS', clips=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('folder', 'master', 'model', 'scene'):
        parser.add_argument(key, type=Path)
    parser.add_argument('--boot', required=True, help='independently retained SHA256 of points.log')
    args = parser.parse_args()
    print(json.dumps(check(args.folder, args.master.read_bytes(), args.model, args.scene, args.boot),
                     indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
