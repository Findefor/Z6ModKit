"""Bind early STOP and the two IIP gate clears to observed stock code."""

import argparse
import json
from pathlib import Path
import re

from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB, CS_OP_MEM, CS_OP_REG

import check_nikon_hold_drain as hold
from check_nikon_cold import exactly, require
from run_nikon_ddc import request
from run_nikon_hold_origin import ARMS, OBSERVER_ELF, PROBES, PUSH_ID


LOAD = 0x10020000
IIP = 0x20100000
STOP_SITES = {'C1.70': (0x1045B990, 0x1035C98C), 'C1.62': (0x1045AABC, 0x1035BA38)}
STOP_DISPATCH = {'C1.70': 0x10315624, 'C1.62': 0x10314CB0}
STOP_TAIL = {
    'C1.70': (0x10326E8E, 0x10326EC8, 0x10662E54),
    'C1.62': (0x1032651A, 0x10326554, 0x10665B68),
}
AUX_CUTOUT = {
    'C1.70': ((0x103BF7D8, 0x103B7384, 0x103BF7CE), (0x103BF9D2, 0x103B7390, 0x103BF9C8)),
    'C1.62': ((0x103BEA3C, 0x103B6628, 0x103BEA32), (0x103BEC36, 0x103B6634, 0x103BEC2C)),
}
PUSH_SHA = '89ed21edf7b824a7c67b3905db898a94390721da060283d9cf4330ac4f55e776'
WRITE = re.compile(r'^HO write (\d+) (2000|2608) ([a-f0-9]+) (\d+) ([01])' +
                   r' ([a-f0-9]{8})' * 16 + '$')


def disassemble(image, pc, thumb, length):
    offset = pc - LOAD
    require(0 <= offset < len(image) and offset % (2 if thumb else 4) == 0,
            'PC outside aligned stock image')
    decoder = Cs(CS_ARCH_ARM, CS_MODE_THUMB if thumb else CS_MODE_ARM)
    decoder.detail = True
    return list(decoder.disasm(image[offset:offset+length], pc))


def reg_value(insn, reg, registers):
    name = insn.reg_name(reg)
    aliases = {'sb': 9, 'sl': 10, 'fp': 11, 'ip': 12, 'sp': 13, 'lr': 14, 'pc': 15}
    return registers[aliases[name] if name in aliases else int(name[1:])]


def stock_store(image, pc, thumb, registers, mmio, value):
    """Reject a stale TB PC unless it decodes to the observed effective store."""
    decoded = disassemble(image, pc, thumb, 4)
    require(decoded, 'undecodable MMIO PC')
    insn = decoded[0]
    require(insn.mnemonic in ('str', 'str.w') and len(insn.operands) == 2
            and insn.operands[0].type == CS_OP_REG and insn.operands[1].type == CS_OP_MEM,
            'not a native word store at the MMIO PC')
    mem = insn.operands[1].mem
    require(not mem.index and
            reg_value(insn, mem.base, registers) + mem.disp == mmio and
            reg_value(insn, insn.operands[0].reg, registers) == value,
            'native store operands do not match the observed MMIO')
    return f'{insn.mnemonic} {insn.op_str}'


def link_site(image, lr):
    """An observed LR is a link witness, not a reconstruction of every tail caller."""
    thumb, ret = lr & 1, lr & ~1
    candidates = []
    for size in ((2, 4) if thumb else (4,)):
        rows = disassemble(image, ret - size, thumb, size)
        if len(rows) == 1 and rows[0].size == size and rows[0].mnemonic in ('bl', 'blx'):
            insn = rows[0]
            candidates.append((insn.address, insn.mnemonic, insn.op_str))
    return candidates


def cutoff_writers(lines, cutoff, image):
    expected = [tuple(cutoff['last_ch_start']), tuple(cutoff['last_in_mode'])]
    require(expected[0][1:] == (0x2000, 0x120) and expected[1][1:] == (0x2608, 0)
            and expected[0][0] < expected[1][0] < cutoff['gate'][0],
            'not the matched two-register cutoff')
    # Bind the actual last HD event by index and numeric identity. An
    # equivalent duplicate (even with different hex spelling) cannot
    # impersonate the last write after its corresponding HO line.
    writes, skips = {}, []
    for i, line in enumerate(lines):
        if line.startswith('HD write '):
            _, _, ns, off, value = line.split()
            writes.setdefault((int(ns), int(off, 16), int(value, 16)), []).append(i)
        elif line.startswith('HD gate ') and tuple(map(int, line.split()[2:])) == tuple(cutoff['gate']):
            skips.append(i)
    require(len(skips) == 1, 'missing or duplicated target IIP skip')
    skip, = skips
    for witness in expected:
        indices = writes.get(witness, [])
        require(len(indices) == 1, 'missing or duplicated target MMIO write')
        last = max((i for (_, off, _), matches in writes.items() if off == witness[1]
                    for i in matches if i < skip), default=-1)
        require(indices == [last], 'target MMIO is not the last write before the IIP skip')
    observed = []
    for i, line in enumerate(lines):
        if not line.startswith('HO write'):
            continue
        row = WRITE.fullmatch(line)
        require(row, 'malformed owner observation')
        ns, off, value = int(row[1]), int(row[2], 16), int(row[3], 16)
        require(i-1 in writes.get((ns, off, value), ()),
                'owner observation not adjacent to the same MMIO write')
        if (ns, off, value) not in expected:
            continue
        cpu, thumb = int(row[4]), int(row[5])
        pc, lr, sp, *regs = (int(value, 16) for value in row.groups()[5:])
        registers = regs + [sp, lr, pc]
        observed.append(dict(ns=ns, off=off, value=value, cpu=cpu, pc=pc, lr=lr, sp=sp,
                             insn=stock_store(image, pc, thumb, registers, IIP+off, value),
                             link=link_site(image, lr)))
    require([(r['ns'], r['off'], r['value']) for r in observed] == expected,
            'missing or competing owner for the cutoff')
    return observed


def aux_writer_pair(writers, build):
    expected = AUX_CUTOUT[build]
    for row, (pc, call, leaf) in zip(writers, expected):
        require(row['cpu'] == 1 and row['pc'] == pc and row['lr'] == ((call+4) | 1)
                and row['link'] == [(call, 'bl', f'#{leaf:#x}')],
                'different native AUX writer or call site')
    require(len(writers) == 2 and writers[0]['sp'] == writers[1]['sp'],
            'AUX writes do not share the observed stack')


def bridge_precedes_writes(lines, reconfig, first_writer):
    # The clock bounds can overlap the write; resolve the order using the
    # already-matched destination/source pair in the original event stream.
    prefix = f"LN bridge 0 1e {reconfig['working'][2:]} {reconfig['incoming'][2:]} "
    first_bridge = next((i for i, line in enumerate(lines) if line.startswith(prefix)
                         and line.split()[7] == '5'), None)
    write_prefix = f"HO write {first_writer['ns']} {first_writer['off']:x} {first_writer['value']:x} "
    first_write = next((i for i, line in enumerate(lines) if line.startswith(write_prefix)), None)
    require(first_bridge is not None and first_write is not None and first_bridge < first_write,
            'first matched reconfiguration bridge not before the AUX cutoff')


def stop_notification(lines, config, ddc, report, image):
    build = config['build']
    pc, mask = stop_stub(image, build)
    require(config['sites']['finished'] == pc, 'different STOP probe')
    spans = hold.correlate_stops(lines, ddc, config['sites'])
    stop, = [r for r in spans if r['tag'] == 'finished']
    _, arg, entry = exactly(ddc, 'finished')
    require(stop['time_ns'] == report['stop_ns'] and stop['cpu'] == 0 and arg == 0,
            'unmatched CPU0 STOP notification')
    lr = entry['lr']
    sites = link_site(image, lr)
    require(sites == [(STOP_DISPATCH[build], 'blx', 'r1')],
            'STOP notification did not come through the native queue dispatcher link')
    stage4, tail, veneer = STOP_TAIL[build]
    setup = disassemble(image, stage4, 1, 16)
    require([(r.mnemonic, r.op_str) for r in setup] == [
            ('ldr', 'r0, [pc, #0x64]'), ('push', '{r3, lr}'), ('subs', 'r0, #0x70'),
            ('movs', 'r2, #4'), ('add.w', 'r1, r0, #0x100'), ('strb', 'r2, [r0, #0x12]'),
            ('ldrb', 'r0, [r0, #0x13]')], 'changed stage-4 setup')
    offset = ((stage4+4) & ~3) + 0x64 - LOAD
    stage_arg = int.from_bytes(image[offset:offset+4], 'little') - 0x70 + 0x100
    require(entry['r1'] == stage_arg, 'STOP R1 does not match the stock stage-4 tail argument')
    for src, dst in ((tail, veneer), (veneer, pc)):
        require([(row.mnemonic, row.op_str) for row in disassemble(image, src, 1, 4)] ==
                [('b.w', f'#{dst:#x}')], 'changed static STOP tail route')
    return dict(pc=pc, arg=arg, mask=mask, lr=lr, sp=entry['sp'], link=sites, r1=stage_arg,
                matched_stage4_tail=(stage4, tail, veneer))


def stop_stub(image, build):
    pc, target = STOP_SITES[build]
    code = disassemble(image, pc, 1, 10)
    require([(r.mnemonic, r.op_str) for r in code] ==
            [('ldr', 'r0, [pc, #0x1c0]'), ('movs', 'r1, #0x20'),
             ('subs', 'r0, #0x70'), ('b.w', f'#{target:#x}')],
            'STOP location is not the native mask-0x20 notification stub')
    return pc, 0x20


def rec_timeline(lines, config, ddc):
    # Match the original upper probe names to precise QEMU times. In an
    # unmatched HPD arm the second nominal STOP key can instead start REC.
    sites = {config['sites'][tag]: tag
             for tag in ('trigger', 'intent', 'before_request', 'admit', 'accepted', 'finished')}
    steps = []
    for line in lines:
        hit = hold.STOP.fullmatch(line)
        if hit and int(hit[3]) in sites:
            steps.append((sites[int(hit[3])], int(hit[1])))
    require([tag for tag, _ in steps] == [r[0] for r in ddc if r[0] in sites.values()],
            'unmatched recording probe clock')
    return steps


def avc_channels(lines, *, counted=False):
    """Observe positive edges independently. Only a counted observer can bound absence."""
    rows = {'arm': [], 'sync': []}
    faults = {key: set() for key in rows}
    seq = {key: [] for key in rows}
    totals, pauses, other = [], [], []
    for i, line in enumerate(lines):
        if line.startswith('HC '):
            words = line.split()
            if len(words) == 6 and words[1] == 'total' and all(v.isdecimal() for v in words[2:]):
                totals.append((i, *map(int, words[2:])))
            elif len(words) == 3 and words[1] in rows and words[2].isdecimal():
                seq[words[1]].append((i, int(words[2])))
            elif len(words) > 1 and words[1] in rows:
                faults[words[1]].add('ordinal')
            else:
                other.append(i)
        if line == f'z6ii: EMU_PAUSE_AT: pausing at virtual {hold.END * 1000} ms':
            pauses.append(i)
        if not line.startswith('TP '):
            continue
        parts = line.split()
        if len(parts) < 3 or parts[2] not in rows:
            continue
        channel = parts[2]
        data = rows[channel]
        if (len(parts) != (6 if channel == 'arm' else 7)
                or not all(re.fullmatch(r'-?[0-9]{1,20}', v) for v in parts[1:2]+parts[3:])):
            faults[channel].add('schema')
            continue
        ns, *args = map(int, parts[1:2]+parts[3:])
        if not 0 <= ns <= hold.END*10**9 or (data and ns < data[-1][1]):
            faults[channel].add('clock')
        if channel == 'arm':
            off, value, deadline = args
            if off not in (0x440, 0x454, 0xc00) or not 0 <= value < 2**32 or not -1 <= deadline < 2**63:
                faults[channel].add('schema')
                continue
            terminal = (off, value) == (0xc00, 0x2000)
        else:
            index, end, y, status = args
            if end not in (0, 1) or not (0 <= y < 2**32 and 0 <= status < 2**32):
                faults[channel].add('schema')
                continue
            if index != len(data) or (data and (ns == data[-1][1] or data[-1][-1])):
                faults[channel].add('sequence')
            terminal = bool(end)
        data.append((i, ns, args, terminal))

    # The pinned fixture also pauses at 10 s, before any AVC activity.
    # Totals are cumulative; this checkpoint is never the terminal witness.
    checkpoint = 'z6ii: EMU_PAUSE_AT: pausing at virtual 10000 ms'
    if checkpoint in lines:
        if (lines.count(checkpoint) == 1 and totals
                and totals[0] == (lines.index(checkpoint)-1, 0, 0, 0, 0)
                and not any(i <= totals[0][0] for data in rows.values() for i, *_ in data)):
            totals.pop(0)
        else:
            other.append('bad checkpoint')
    report = {}
    for j, (channel, data) in enumerate(rows.items()):
        errors = faults[channel]
        endings = [(ns, *args) for _, ns, args, end in data if end]
        if not data:
            errors.add('empty')
        if not counted or len(totals) != 1 or other or pauses != [totals[0][0]+1]:
            errors.add('no trusted final counters')
        else:
            total = totals[0]
            if (total[1+j] != len(data) or total[3+j] != len(endings)
                    or any(i >= total[0] for i, *_ in data)):
                errors.add('total')
            if seq[channel] != [(i-1, n) for n, (i, *_) in enumerate(data)]:
                errors.add('ordinal')
        report[channel] = dict(rows=len(data), endings=endings, issues=sorted(errors),
                               coverage='INCOMPLETE' if errors else 'COMPLETE',
                               end='observed' if endings else ('not_registered' if errors else 'absent'))
    return report


def hpd_observations(lines, events, ddc, movies, second, timeline, *, counted=False):
    # AVC telemetry is not an authoritative clock for the native closure path.
    markers = [line for line in lines if not re.match(r'^TP +[^ ]+ +(arm|sync)\b', line)]
    lanes = hold.lane.events(hold.bounded(markers))
    stored = hold.one([row for row in lanes if row.tag == 'stored' and row.args[1] == 5], 'stored')
    commits = [(r.low, r.args[4]) for r in lanes if r.tag == 'bus' and r.args[8] == 0x046a07de]
    require(commits, 'no FHD preview commits in the changed HPD trajectory')
    first_epoch = [(tag, t) for tag, t in timeline if t < second]
    avc = avc_channels(lines, counted=counted)
    tp = hold.traffic([line for line in lines if re.match(r'^TP [0-9]+ iip ', line)])
    gate = hold.gates(lines, tp['iip'], stored, second)
    cutoff_ns = gate['cutoffs'][0]['gate'][0] if gate['cutoffs'] else None
    active = next((tuple(map(int, line.split()[2:])) for line in lines if line.startswith('HD gate ')
                   and cutoff_ns is not None and int(line.split()[2]) > cutoff_ns
                   and all(map(int, line.split()[4:]))), None)
    return dict(avc=avc, first_active_gate=active, first_key_path=first_epoch, upper=timeline, stored_ns=stored[2:], fhd_commits=commits,
                record_status=hold.classification(events, ddc), movies=len(movies),
                iip=gate, iip_after_cutoff=next((row[:2] for row in tp['iip']
                    if gate['cutoffs'] and row[1] and row[0] > gate['cutoffs'][0]['gate'][0]), None),
                ending_commands=avc['arm']['endings'],
                ending_syncs=avc['sync']['endings'])


def capture(directory, master, arm, *, binary=OBSERVER_ELF, grid_deadline=None, micro=False):
    keys, hpd, deadline = ARMS[arm]
    if grid_deadline is None:
        require(not micro, "no microsecond grid")
        require(binary == OBSERVER_ELF or (binary in PROBES.values() and arm.startswith('hpd-late')),
                'wrong HPD probe')
    else:
        from run_nikon_stage_grid import FINE, WINDOW, ELF, MICRO
        timers = MICRO if micro else FINE + WINDOW
        require(arm == 'hpd-late' and grid_deadline in timers and binary in ELF.values(),
                'wrong timer grid probe')
        deadline = grid_deadline
    exploratory_hpd = arm.startswith('hpd-')
    config, manifest, lines, events, ddc, movies, digest = hold.read_capture(
        directory, master, expected_keys=keys, expected_hpd=hpd, observer_elf=binary,
        verify_recording_live=not exploratory_hpd)
    require('timed_exmcu' in manifest, 'missing timed Ex MCU launch ledger')
    checked_pushes(manifest['timed_exmcu'], deadline, micro=micro)
    require(manifest['settings'] == [list(pair) for pair in request(1, 10, 'off')],
            'not the 10-bit FHD/Off fixture')
    evidence = dict(log=digest, inputs=manifest, host='FAIL' if config['quit_resets'] else 'PASS')
    if exploratory_hpd:
        _, second = hold.rec_key_ns(keys)
        timeline = rec_timeline(lines, config, ddc)
        phase = hpd_observations(lines, events, ddc, movies, second, timeline,
                                 counted=binary != OBSERVER_ELF)
        times = dict(phase['first_key_path'])
        if not {'accepted', 'finished'} <= times.keys():
            return dict(evidence, unmatched=phase)
        pointer = exactly(events, 'request')[1]
        first_stop = exactly(ddc, 'finished')
        hold.cold.verify_live(ddc[:ddc.index(first_stop)+1], config['build'], 'late', 'state',
                              manifest['settings'], pointer)
        require(phase['record_status'] in ('closed', 'completion_unobserved'), 'wrong HPD recording result')
        report = dict(start_ns=times['accepted'], stop_ns=times['finished'])
        phase['close'] = hold.file_progress(lines, events, movies, config['build'], report['start_ns'],
                                            include_audio=True)
        require((phase['record_status'] == 'closed') == bool(phase['close']['mov']),
                'different native and file closure outcomes')
        image = master.read_bytes()
        cutoff, = phase['iip']['cutoffs']
        writers = cutoff_writers(lines, cutoff, image)
        aux_writer_pair(writers, config['build'])
        return dict(evidence, result=report, writers=writers, hpd_phase=phase,
                    notification=stop_notification(lines, config, ddc, report, image))
    report = hold.reporter(config, manifest, lines, events, ddc, movies, observer_elf=OBSERVER_ELF)
    image = master.read_bytes()
    cutoff, = report['gate']['cutoffs']
    writers = cutoff_writers(lines, cutoff, image)
    aux_writer_pair(writers, config['build'])
    bridge_precedes_writes(lines, report['first_reconfig'], writers[0])
    return dict(evidence, result=report, writers=writers,
                notification=stop_notification(lines, config, ddc, report, image))


def checked_pushes(pushes, deadline, *, micro=False):
    ns = [at for at, tag, digest in pushes if tuple(tag) == PUSH_ID]
    expected = [t*1_000_000 for t in range(11600, 48001, 2000)]
    expected[expected.index(31_600_000_000)] = deadline*(1000 if micro else 1_000_000)
    require(ns == expected and {digest for _, tag, digest in pushes if tuple(tag) == PUSH_ID} == {PUSH_SHA},
            'wrong timed 09:03 push sequence or bytes')
    require(all(re.fullmatch(r'[a-f0-9]{64}', digest) and 0 <= t <= 48_000_000_000
                for t, _, digest in pushes) and pushes == sorted(pushes, key=lambda row: row[0]),
            'bad timed Ex MCU manifest')


def compare(reference, control, arm):
    """Compare only the declared driver with the observer present in both guests."""
    baseline, altered = (row['inputs'] for row in (reference, control))
    keys, edge, deadline = ARMS[arm]
    reference_arm = 'hpd-late' if arm in ('hpd-late-push-late', 'hpd-late-318', 'hpd-late-319') else 'reference'
    original_keys, original_hpd, original_deadline = ARMS[reference_arm]
    require(baseline == dict(altered, keys=original_keys, hpd_ms=original_hpd,
                             timed_exmcu=baseline['timed_exmcu'])
            and (altered['keys'], altered['hpd_ms']) == (keys, edge),
            'contrast changed more than the declared schedule')
    scheduled = [[deadline*1_000_000 if t == 31_600_000_000 and tuple(tag) == PUSH_ID else t, tag, digest]
                 for t, tag, digest in baseline['timed_exmcu']]
    require(altered['timed_exmcu'] == sorted(scheduled, key=lambda row: row[0]),
            'unexpected changed timed Ex MCU input')
    if 'unmatched' in control:
        return dict(matched_first_rec='accepted' in dict(control['unmatched']['first_key_path']),
                    matched_early_stop=False, hpd_delta_ns=(edge-baseline['hpd_ms'])*1_000_000)
    a, b = (row['result'] for row in (reference, control))
    delta = dict(matched_first_rec=True, start_delta_ns=b['start_ns']-a['start_ns'],
                 stop_delta_ns=b['stop_ns']-a['stop_ns'],
                 gate_clear_delta_ns=control['writers'][0]['ns']-reference['writers'][0]['ns'],
                 first_rec_delta_ns=hold.rec_key_ns(keys)[0]-hold.rec_key_ns(baseline['keys'])[0],
                 hpd_delta_ns=(edge-baseline['hpd_ms'])*1_000_000,
                 push_delta_ns=(deadline-original_deadline)*1_000_000)
    if 'route' in a and 'route' in b:
        delta['callback_upper_bound_delta_ns'] = b['route']['signal_ns'][1]-a['route']['signal_ns'][1]
    return delta


def confirm_push_contrast(reference, control, contrast):
    a, b = (row['result'] for row in (reference, control))
    require(len(reference['writers']) == len(control['writers']) == 2
            and reference['writers'] == control['writers']
            and reference['notification'] == control['notification']
            and all(a[tag] == b[tag] for tag in ('start_ns', 'route', 'stored_ns', 'first_reconfig',
                                                 'first_zero_iip')),
            '09:03 contrast changed the earlier native path or STOP dispatch')
    require(0 < a['stop_ns']-31_600_000_000 < 5_000_000
            and 0 < b['stop_ns']-32_100_000_000 < 5_000_000
            and abs(contrast['stop_delta_ns']-contrast['push_delta_ns']) < 5_000_000
            and not any(report['ending_command'] or report['ending_sync'] or report['close']['mov']
                        for report in (a, b)),
            'STOP did not follow only the rescheduled 09:03 push with the same unclosed boundary')


def confirm_late_hpd(reference):
    """Regression target for the unshifted packet, independent of the delayed arm."""
    require('hpd_phase' in reference, 'no matched START and STOP at late HPD')
    phase = reference['hpd_phase']
    close = phase['close']
    mov = close['mov']
    require(mov and mov['samples'] == 150 and mov['presented'] == 149
            and mov['timescale'] == 30000 and list(map(tuple, mov['stts'])) == [(150, 1001)]
            and mov['pcm'] == dict(channels=2, depth=16, sample_rate=48000,
                                   sample_count=240240, duration=240240),
            'different coded, edited or PCM timeline at late HPD')
    first_close = next((ns for tag, ns in close.get('stages', ()) if tag == 'close'), None)
    active = phase.get('first_active_gate')
    resumed = phase.get('iip_after_cutoff')
    require(first_close is not None and active and resumed
            and reference['result']['stop_ns'] < first_close < active[0] < resumed[0],
            'unconfirmed IIP restart: expected STOP < close < first active gate < first positive count')
    require(any(pitch == 3024 for _, pitch in phase['fhd_commits']),
            'no wide FHD preview commit at late HPD')


def confirm_late_hpd_pair(reference, control):
    confirm_late_hpd(reference)
    require('hpd_phase' in control, 'missing delayed-push STOP at late HPD')
    a, b = (row['hpd_phase'] for row in (reference, control))
    require(reference['writers'] == control['writers'] and reference['notification'] == control['notification']
            and reference['result']['start_ns'] == control['result']['start_ns']
            and a['stored_ns'] == b['stored_ns'] and a['iip']['cutoffs'] == b['iip']['cutoffs'],
            'late-HPD pair changed the earlier native path or STOP dispatch')
    require(31_600_000_000 < reference['result']['stop_ns'] < 32_100_000_000
            and 0 < control['result']['stop_ns']-32_100_000_000 < 5_000_000,
            'late-HPD STOP timing does not match the recorded phase interaction')
    require(not b['close']['mov'] and not b['close']['stages']
            and not b['first_active_gate'] and not b['iip_after_cutoff']
            and [pitch for _, pitch in b['fhd_commits']] == [2016],
            'different late-HPD closure or IIP recovery')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference', type=Path)
    parser.add_argument('--master', required=True, type=Path)
    parser.add_argument('--original', type=Path, help='matched #80 phase-ELF replay')
    parser.add_argument('--rec-late', type=Path)
    parser.add_argument('--hpd-early', type=Path)
    parser.add_argument('--hpd-late', type=Path)
    parser.add_argument('--hpd-late-push-late', type=Path)
    parser.add_argument('--push-late', type=Path)
    args = parser.parse_args()
    if args.hpd_late_push_late and not args.hpd_late:
        parser.error('--hpd-late-push-late also requires its --hpd-late reference')
    reference = capture(args.reference, args.master, 'reference')
    if args.original:
        original = hold.capture(args.original, args.master)
        prior_inputs = {k: v for k, v in reference['inputs'].items() if k != 'timed_exmcu'}
        require(dict(prior_inputs, binary=hold.GATES_BINARY) == original['inputs']
                and reference['result'] == original['result'], 'observer changed the #80 measured path')
    result = dict(reference=reference)
    controls = (('rec-late', args.rec_late), ('hpd-early', args.hpd_early), ('hpd-late', args.hpd_late),
                ('hpd-late-push-late', args.hpd_late_push_late), ('push-late', args.push_late))
    for arm, directory in controls:
        if directory:
            control = capture(directory, args.master, arm)
            baseline = result['hpd-late']['capture'] if arm == 'hpd-late-push-late' else reference
            contrast = compare(baseline, control, arm)
            if arm == 'push-late':
                confirm_push_contrast(reference, control, contrast)
            if arm == 'hpd-late':
                confirm_late_hpd(control)
            if arm == 'hpd-late-push-late':
                confirm_late_hpd_pair(baseline, control)
            if arm == 'rec-late':
                require(abs(contrast['start_delta_ns']) > 5_000_000 and abs(contrast['stop_delta_ns']) < 5_000_000,
                        'shifted REC did not move START independently of the early STOP notification')
            result[arm] = dict(capture=control, contrast=contrast)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
