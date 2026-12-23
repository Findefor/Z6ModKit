"""Audit ordinary writer readiness, the second queue and SD completion timing."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import struct

import check_nikon_drain_stage as stage
from check_nikon_writer_closure import (LAYOUT, STAGING_SITES, disassemble, disposition,
                                        envelope, host_status, observed_rows, original_routes,
                                        queue_identity, require)
from fw_inspect import BASE
from relink_nikon_writer_service import EXPECTED
from run_nikon_writer_service import sites


def replay(image, build):
    """Run original ready gate after queue-count reads. Stop before any OS call."""
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_PROT_EXEC, UC_PROT_READ
    from unicorn.arm_const import (UC_ARM_REG_R0 as R0, UC_ARM_REG_R2 as R2, UC_ARM_REG_R5 as R5,
                                   UC_ARM_REG_R1 as R1, UC_ARM_REG_R4 as R4, UC_ARM_REG_R6 as R6,
                                   UC_ARM_REG_R7 as R7, UC_ARM_REG_R8 as R8,
                                   UC_ARM_REG_LR as LR, UC_ARM_REG_PC as PC,
                                   UC_CPU_ARM_CORTEX_A15)
    pts = sites(build)
    start, end = pts['counts'], pts['result']
    # The two literal pools name the same writer and timer state on all cases.
    def literal(pc):
        insn, = disassemble(image, pc, True, 2)
        require(insn.mnemonic == 'ldr', 'wrong gate literal')
        addr = ((pc+4) & ~3)+insn.operands[1].mem.disp
        return struct.unpack_from('<I', image, addr-BASE)[0]
    base = literal(start-6)
    flags = literal(start+2)
    require(base-0xf8 == LAYOUT[build][0] and literal(pts['audio']-28) == base+32,
            'different video or audio ring base')
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    cpu.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A15)
    page = pts['closing'] & ~4095
    cpu.mem_map(page, 8192)
    cpu.mem_write(page, image[page-BASE:page-BASE+8192])
    cpu.mem_protect(page, 8192, UC_PROT_READ | UC_PROT_EXEC)
    for addr in (base, flags):
        cpu.mem_map(addr & ~4095, 8192)

    def evaluate(video, audio, wait=0, busy=0, other_busy=0, mode=0):
        cpu.mem_write(base+0xb0, struct.pack('<IIII', 1, 0, busy, other_busy))
        cpu.mem_write(flags, struct.pack('<I', 1 | (mode << 8)))
        cpu.mem_write(flags+0x24, struct.pack('<II', wait, 0))
        for reg, value in ((R0, base), (R2, audio), (R5, 0), (R7, video), (LR, 0)):
            cpu.reg_write(reg, value)
        stop = pts['signal'] if video and not audio and wait >= 59 else end
        cpu.emu_start(start | 1, stop, count=48)
        require(cpu.reg_read(PC) == stop, 'unexpected gate control flow')
        return (cpu.reg_read(R5), *struct.unpack('<II', cpu.mem_read(flags+0x24, 8)))

    for count in (1, 2, 3):
        require(evaluate(count, 0) == (0, 1, 0) and evaluate(count, 1) == (1, 0, 0)
                and evaluate(count, 0, 58, mode=1) == (0, 59, 0)
                and evaluate(count, 0, 59, mode=1) == (0, 60, 1)
                and evaluate(count, 1, 59, mode=1) == (1, 0, 0), 'different count/counter gate')
    require(evaluate(0, 1) == evaluate(1, 1, busy=1) == evaluate(1, 1, other_busy=1)
            == evaluate(1, 1, mode=3) == (0, 0, 0), 'gate negative control')
    # Replay the separate close predicate from the original CMP to
    # either its flush call or the next, slower fallback counter.
    for latch, video, submitted, sound, in_flight, release in (
            (1, 1, 0, 0, 0, True), (0, 1, 0, 0, 0, False),
            (1, 0, 0, 0, 0, False), (1, 1, 1, 0, 0, False),
            (1, 1, 0, 1, 0, False), (1, 1, 0, 0, 1, False)):
        for reg, value in ((R1, latch), (R8, video), (R7, submitted),
                           (R6, sound), (R0, in_flight), (R4, 0)):
            cpu.reg_write(reg, value)
        stop = pts['release'] if release else pts['release']+0x2a
        cpu.emu_start(pts['closing'] | 1, stop, count=24)
        require(cpu.reg_read(PC) == stop, 'different close guard')
    call, = disassemble(image, pts['release'], True, 4)
    require(call.mnemonic == 'bl' and call.operands[0].imm == pts['release']-0x170,
            'unexpected flush target')
    return base, flags


def service_rows(lines, events, build):
    mapping = {str(pc): name for name, pc in sites(build).items()}
    marks = [(mapping[m[2]], int(m[1])) for line in lines
             if (m := re.fullmatch(r'TP (\d+) stop \d+ (\d+) 0', line)) and m[2] in mapping]
    require([tag for tag, _ in marks] == [tag for tag, _ in events]
            and all(a[1] < b[1] for a, b in zip(marks, marks[1:])), 'service witness order')
    return [(tag, ns, value) for (tag, ns), (_, value) in zip(marks, events)]


def xqd_timing(lines, ms):
    """Match held NVMe MSI bits to actual timer firings (timestamps in us)."""
    transactions = []
    waiting = None
    for line in lines:
        if line.startswith('XQD wait '):
            _, _, start, bits, delay = line.split()
            start, bits = int(start), int(bits)
            require(start >= 40_000_000 and bits > 0 and int(delay) == 20+ms*1000
                    and (not transactions or transactions[-1][1] <= start*1000), 'wrong XQD arm')
            if waiting:
                require(waiting != (start, bits) and waiting[0] <= start < waiting[0]+int(delay)
                        and bits & waiting[1] == waiting[1], 'lost coalesced MSI')
            waiting = start, bits
        elif line.startswith('XQD done '):
            _, _, end, bits = line.split()
            require(waiting and int(bits) == waiting[1]
                    and int(end)-waiting[0] == 20+ms*1000, 'wrong XQD completion')
            transactions.append((waiting[0]*1000, int(end)*1000))
            waiting = None
        elif line.startswith('XQD '):
            raise ValueError('unknown XQD witness')
    require(waiting is None and transactions, 'absent or unfinished XQD transactions')
    return transactions


def inspect_arm(directory, reference_movie, ms):
    cfg, data, report = stage.capture(directory, 'preroll', binary=EXPECTED)
    build = cfg['build']
    _, folder, lines = envelope(directory/'replay', directory.with_suffix('.log'))
    require(host_status(cfg) == 'PASS', 'incomplete QMP or process')
    def events(name):
        return [json.loads(row) for row in (folder/(name+'.jsonl')).read_text().splitlines()]

    # Reuse the native stage, packet, FAT and compressed-byte gates.
    expected = stage.expected_access_units(reference_movie, report['frames'])
    readback = stage.ledger(lines, report['frames'], report['banks']['terminal_sync_ns'], expected)
    require(readback['measurement'] == 'PASS', 'unverified terminal DMA')
    native = events('stage')
    pipeline = stage.staging(native, (folder/'stage.264').read_bytes(), expected,
                             stage.device_descriptors(lines), build)
    times = stage.native_times(lines, native, build)
    require(pipeline['published'] == list(range(1, 61)) and
            pipeline['container_count'] == pipeline['container_success'] == report['movie']['coded'] == 60
            and times['stage'][-1] < times['tail'][0] < times['writer'][-1] < times['queued'][-1]
            < report['observed']['fs_close'] and times['stored'][-1] < report['observed']['fs_close'],
            'missing staged or closed-file join')
    rows = observed_rows(lines, events('writer'), build)
    items, accepted = queue_identity(rows, [r[1:] for r in native if r[0] == 'writer'])
    request = STAGING_SITES['request'][int(build == 'C1.62')]
    requests = [int(m[1]) for line in lines if (m := re.fullmatch(rf'TP (\d+) stop \d+ {request} 0', line))]
    with (folder/'flash.img').open('rb') as flash:
        flash.seek(0x20000)
        image = flash.read()
    callers = original_routes(image, build)
    fate = disposition(rows, items, accepted, requests, callers)
    base, flags = replay(image, build)
    checks = service_rows(lines, events('service'), build)
    transactions = xqd_timing(lines, ms)
    fate['empty_flushes'] = followup(checks, rows, fate['fs_close_ns'], callers['close_flush'], build)
    return cfg, data, report, fate, checks, base, flags, transactions


def followup(checks, rows, close, caller, build):
    """Separate extra empty flushes after fs_close from the actual tail pop."""
    post = [(tag, ns, data) for tag, ns, data in rows if ns > close]
    mode_pc = 0x104A84FD-(0xED0 if build == 'C1.62' else 0)
    count = 0
    while checks and checks[-1][0] == 'flush':
        require(len(checks) >= 2, 'missing post-close caller')
        _, stamp, value = checks.pop()
        tag, dispatch, args = checks.pop()
        require(tag == 'dispatch' and args == [0, 0, mode_pc] and value == []
                and close < dispatch < stamp and len(post) >= 3, 'wrong post-close dispatch')
        attempts = post[-3:]
        del post[-3:]
        for (kind, when, row), delta in zip(attempts, (-10, 0, 10)):
            require(kind == 'pop' and stamp < when and row == [0, caller+delta, None, []],
                    'not an empty post-close flush')
        count += 1
    require(not post, 'unaccounted post-close writer operations')
    return count


def readiness(rows, groups, base, flags, build, close):
    """Match all count observations to pending lane 0 and to the direct gates."""
    caller = 0x104A84C9-(0xED0 if build == 'C1.62' else 0)
    trace = iter(rows)

    def take(name, value=None):
        tag, ns, data = next(trace, (None, None, None))
        require(tag == name and (value is None or value == data), 'missing or wrong '+name)
        return ns, data

    counts = Counter()
    ordinary, waits, slips = [], [], []
    closing = []
    timeout = None
    while timeout is None:
        _, (run, ptr, pc) = take('dispatch')
        require(run == 1 and ptr and pc == caller, 'not ordinary worker dispatch')
        take('mode', [0])
        ns, (video, audio, split, origin, paired, v_busy, a_busy) = take('counts')
        depth = sum(g['enqueue_ns'] < ns < g.get('peek_ns', g['pop_ns']) for g in groups)
        require(video == depth and audio in (0, 1) and origin == base and (split, paired) == (0, 1)
                and v_busy in (0, 1) and a_busy in (0, 1), 'different queues or mode')
        counts[(video, audio)] += 1
        if video and not audio:
            stamp, values = take('wait')
            state = values[2]
            require(state in (1, 257) and values == [0, flags, state, len(waits), 0],
                    'bad wait or counter baseline')
            waits.append(stamp)
            if len(waits) == 60:
                timeout, _ = take('signal', [0, flags, state, 60, 1])
        elif video and audio:
            slips.append(len(waits))
            waits = []
        ready = int(video > 0 and audio > 0 and not v_busy and not a_busy)
        _, values = take('result')
        require(values[2] in (1, 257) and values == [
            ready, flags, values[2], len(waits), int(timeout is not None)], 'different gate result')
        if ready:
            require(len(ordinary) < 4, 'extra service')
            group = groups[len(ordinary)]
            selected, _ = take('select', [])
            sound, (ok, ptr, descriptor) = take('audio')
            submitted, (src, unit, zero, count) = take('submit')
            returned, _ = take('returned', [0])
            require(ok == 1 and ptr == base+32 and descriptor and src and (unit, zero, count) == (4, 0, 24024)
                    and ns < selected < group['peek_ns'] < group['fs_request_ns'] < sound
                    < submitted < returned < group['pop_ns'], 'different service or PCM submission')
            ordinary.append(selected)
        if values[2] == 257 and not v_busy and not a_busy:
            stamp, check = take('closing')
            require(check == [int(timeout is not None), 1, 0, 0, 0, 0, len(waits)],
                    'different close guard')
            closing.append(stamp)
    latched, _ = take('latch', [1, 1, 0, 0, 0, 0, 60])
    release, _ = take('release', [])
    fs, _ = take('fs', [])
    require(next(trace, None) is None and len(ordinary) == 4 and len(waits) == 60 and closing
            and groups[-2]['pop_ns'] < waits[0] < waits[-1] < timeout < closing[-1] < latched < release
            < groups[-1]['pop_ns'] < fs < close, 'wrong flush or close order')
    return dict(counts={f'{v}/{a}': n for (v, a), n in counts.items()}, previous_waits=slips,
                first_wait_ns=waits[0], last_wait_ns=waits[-1], signal_ns=timeout,
                release_ns=release, fs_ns=fs, close_checks=len(closing))


def verify(fast, slow, reference_movie):
    arms = [inspect_arm(path, reference_movie, ms) for path, ms in ((fast, 0), (slow, 8))]
    cfg, data, report = arms[0][:3]
    results = []
    for ms, (current, movie, guest, fate, rows, base, flags, transactions) in zip((0, 8), arms):
        require(all(cfg[k] == current[k] for k in ('build', 'master', 'initial', 'settings', 'schedule',
                                                   'pin', 'binary', 'sites', 'lane')), 'different control')
        keys = ('source_fe', 'source_fe_ns', 'source_w1_ns', 'diagnostic_sha256', 'vcl_sha256')
        require(guest['publication'] == 'FAIL' and len(guest['frames']) == len(report['frames']) == 63
                and all(a[k] == b[k] for a, b in zip(report['frames'], guest['frames']) for k in keys),
                'different compressed or source identity')
        groups = fate['groups']
        gate = readiness(rows, groups, base, flags, cfg['build'], fate['fs_close_ns'])
        before = [t for t, _ in transactions if t < gate['signal_ns']]
        # A late storage perturbation cannot be counted as pre-gate pressure.
        require(not before and len(transactions) == 29 and groups[-1]['pop_ns'] < transactions[0][0]
                and guest['observed']['fs_close'] == fate['fs_close_ns'],
                'unexpected storage exposure relative to the verified flush')
        require(gate['counts'] == {'0/0': 19, '1/0': 85, '2/0': 8, '2/1': 4}
                and gate['previous_waits'] == [13, 9, 9, 2] and gate['close_checks'] == 59,
                'different measured occupancy history')
        results.append(dict(ms=ms, delay_count=len(transactions), before_signal=len(before),
                            first_irq_arm_ns=transactions[0][0], last_irq_ns=transactions[-1][1],
                            close_path=guest['observed'],
                            same_mov=movie == data, log=guest['log_sha256'], host=host_status(current),
                            publication=guest['publication'], gate=gate, **fate))
    control, loaded = results
    require(loaded['same_mov'] and loaded['gate'] == control['gate']
            and loaded['groups'] == control['groups'] and loaded['first_irq_arm_ns'] == control['first_irq_arm_ns']
            and (control['empty_flushes'], loaded['empty_flushes']) == (0, 1),
            'different paired writer or post-close path')
    delta = loaded['close_path']['close'] - control['close_path']['close']
    require(delta > 0, 'no later close under storage load')
    return dict(build=cfg['build'], measurement='PASS', close_delta_ns=delta, arms=results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('fast', 'slow', 'reference_movie'):
        parser.add_argument(name, type=Path)
    print(json.dumps(verify(**vars(parser.parse_args())), indent=2))
