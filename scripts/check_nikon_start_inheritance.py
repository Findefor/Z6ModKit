"""Audit stored FHD Off guests and the native post-admission copy, not camera state."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import pack, unpack_from

from unicorn import UC_ARCH_ARM, UC_HOOK_MEM_READ, UC_MODE_THUMB, UC_PROT_EXEC, UC_PROT_READ, Uc
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1,
                               UC_ARM_REG_R2, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R9,
                               UC_ARM_REG_SP)

import check_nikon_late_rec as late
from run_nikon_ddc import host_status
from check_nikon_cold import MASTERS, require
from compare_hdmi_card import SITES as SELECTORS
from run_w8_full_movie import PC

BASE = 0x10020000
DEST = {'C1.70': 0xc29717a0, 'C1.62': 0xc296eae0}
SIZE = 0x33e8
# Private evidence identities, not paths. All logs contain a separate defaults guest.
LOGS = {
    'C1.70': {
        'after_wide': 'd14d6d09be1031ae16a2e8783cfc05375a87374e193cd9e3f24f2e2110af504e',
        'simultaneous': 'a7578e0bbe07cee55dc67260be9f3161d51849fed14d3a316f9dcfd65c07d109',
        'normal': 'c388996ce32064c9aa9019f723a64b7f76e57e8490e1c620ff4201d6187c581f',
        'preview': 'c6a0ffd3343108f52643e66efbb10588e6efc93898370f4f8d8fd331417cb3d1'},
    'C1.62': {
        'after_wide': '85c4b8c66fb36eb4fa311412bef2169f873d560b22eda921471e28d184b61fdb',
        'simultaneous': '7588a0d56f0b6a0480dd4ca5ce2ec78dfb43e4c40f4617768ada9470cdbbdaec',
        'normal': '6d4598491a4fdc5b2e8927a21b68775150c990faee81689853636ecb1b2e8bc4',
        'preview': 'd2908b3eeaca0641e4f10846ab86c4a072e27c005e2e33a3929ac4b4b6b38319'},
}


def check_format_reads(reads, fmt, outer, destination):
    """Require positive format/family reads in the same BL as the negative probes."""
    require({fmt+4, outer+5} <= reads, 'missing format or family witness')
    require(all(destination+k not in reads for k in (0xac, 0x46c, 0x46e, 0x46f, 0x4d8)),
            'format test read probe bytes')


def rom_checks(image, build):
    """Only post-admission metadata preparation and its immediate format gate.
    No service substitutions. Do not equate this local result to admission.
    """
    require(sha256(image).hexdigest() == MASTERS[build], 'unknown EG master')
    i = int(build == 'C1.62')
    entry = PC['admit'][i] + 0x54
    destination = DEST[build]
    fmt = unpack_from('<I', image, entry + 0x37a - BASE)[0] - 0xf0
    require(fmt == {'C1.70': 0xc296e658, 'C1.62': 0xc296b998}[build], 'bad format literal')
    source, record, state, args = 0x20000000, 0x20004000, 0x20005000, 0x20006000
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    cpu.mem_map(BASE, (len(image)+4095) & ~4095)
    cpu.mem_write(BASE, image)
    cpu.mem_protect(BASE, (len(image)+4095) & ~4095, UC_PROT_READ | UC_PROT_EXEC)
    cpu.mem_map(source, 0x10000)
    cpu.mem_map(fmt & ~4095, 0x2000)
    cpu.mem_map(destination & ~4095, 0x5000)
    cpu.mem_write(state, pack('<I', record))
    cpu.mem_write(record, pack('<I', source))
    cpu.mem_write(fmt+4, bytes([1, 2, 4]))
    cpu.mem_write(args+2, b'\0')
    reads = set()

    def observe(uc, access, addr, size, value, user):
        reads.update(range(addr, addr+size))

    result = {}
    for label, flags, depth, tone, hlg, family in (
            ('pattern_a', 5, 0, 0, 0, 1), ('pattern_b', 1, 1, 0, 0, 1),
            ('pattern_c', 5, 0, 1, 0, 1), ('pattern_d', 5, 0, 0, 1, 1),
            ('wrong_family', 5, 0, 0, 0, 2)):
        snapshot = bytearray((j % 251 for j in range(SIZE)))
        snapshot[:0x20] = bytes(0x20)
        snapshot[0] = 2
        # Probes at offsets used by a *different* structure. They are not
        # a claim about the semantics of these bytes in the metadata.
        snapshot[0xac] = flags
        snapshot[0x46c:0x470] = bytes([depth, 0, tone, hlg])
        snapshot[0x4d4:0x4d9] = bytes([4, 1, 4, 4, 1])
        cpu.mem_write(source, bytes(snapshot))
        cpu.mem_write(record+4, bytes(0x90))
        cpu.mem_write(record+5, bytes([family, 4]))
        cpu.mem_write(record+9, b'\1')
        cpu.mem_write(destination, bytes(SIZE))
        cpu.mem_write(state+4, bytes(0x90))
        cpu.reg_write(UC_ARM_REG_R9, state)
        cpu.reg_write(UC_ARM_REG_R5, args)
        cpu.reg_write(UC_ARM_REG_R6, args)
        cpu.reg_write(UC_ARM_REG_SP, 0x2000ff00)
        cpu.emu_start(entry | 1, entry+0x4a, count=200000)
        require(cpu.reg_read(UC_ARM_REG_PC) == entry+0x4a
                and cpu.reg_read(UC_ARM_REG_R0) == fmt and cpu.reg_read(UC_ARM_REG_R1) == state+4,
                'copy did not reach format BL with expected arguments')
        require(cpu.mem_read(state+4, 4) == pack('<I', destination)
                and cpu.mem_read(state+8, 0x8c) == cpu.mem_read(record+4, 0x8c)
                and cpu.mem_read(destination, SIZE) == snapshot, 'metadata copy mismatch')
        reads.clear()
        hook = cpu.hook_add(UC_HOOK_MEM_READ, observe)
        try:
            cpu.emu_start((entry+0x4a) | 1, entry+0x4e, count=5000)
        finally:
            cpu.hook_del(hook)
        require(cpu.reg_read(UC_ARM_REG_PC) == entry+0x4e, 'missing checker return')
        check_format_reads(reads, fmt, state+4, destination)
        result[label] = cpu.reg_read(UC_ARM_REG_R0)
    require(result == dict(pattern_a=1, pattern_b=1, pattern_c=1, pattern_d=1, wrong_family=0),
            'unexpected local format gate: '+str(result))
    # Independent selector inputs, not the upper metadata copy.
    select = SELECTORS[build]
    dispatcher = unpack_from('<I', image, select.mode_selector-0x108-BASE)[0]
    cpu.mem_map(dispatcher & ~4095, 0x2000)
    other = unpack_from('<I', image, select.mode_selector-0x104-BASE)[0]
    require((other-0x38) // 4096 == dispatcher // 4096, 'unmapped selector state')
    frame, stop = 0x20008000, 0x2000f000

    def call(pc, *values):
        for reg, value in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2), values):
            cpu.reg_write(reg, value)
        cpu.reg_write(UC_ARM_REG_LR, stop | 1)
        cpu.emu_start(pc | 1, stop, count=5000)
        require(cpu.reg_read(UC_ARM_REG_PC) == stop, 'missing selector return')
        return cpu.reg_read(UC_ARM_REG_R0)

    modes = {}
    for flags, depth, log, hlg, phase, expected in (
            (5, 0, 0, 0, 0, 11), (5, 0, 0, 0, 3, 11),
            (5, 1, 0, 0, 3, 10), (5, 0, 1, 0, 3, 21),
            (5, 0, 0, 1, 3, 25), (1, 0, 0, 0, 0, 29),
            (1, 0, 0, 0, 3, 10)):
        cfg = bytearray(0x3000)
        cfg[0], cfg[0xac] = 1, flags
        cfg[0x46c:0x470] = bytes([depth, 0, log, hlg])
        cfg[0x4d4:0x4d9] = bytes([4, 1, 4, 4, 1])
        cpu.mem_write(source, bytes(cfg))
        cpu.mem_write(dispatcher+0x12, bytes([phase]))
        cpu.mem_write(frame+4, pack('<I', record))
        cpu.mem_write(record, pack('<I', 0x60000001))
        call(select.input_surface, frame, source, 0x1a)
        pitch = unpack_from('<HH', cpu.mem_read(frame+0x1a, 4))
        mode = call(select.mode_selector, source)
        job = call(select.job_selector, mode)
        require((mode, job, pitch) == (expected, 6 if expected == 29 else 9,
                                        (3024 if flags == 5 and not depth else 2016,)*2),
                'different mode, job or pitch')
        modes[f'{flags}/{depth}/{log}/{hlg}/{phase}'] = [mode, job, pitch[0]]
    return dict(format=result, selectors=modes)


def window(rows, jobs, lo, hi, depth, build):
    """Count bracketed events independently of developer jobs. Do not equate equal counts."""
    watched = ('snapshot', 'copy', 'copied', 'gate', 'pool', 'bridge', 'bus')
    events = [r for r in rows if r.tag in watched and r.low < hi and lo <= r.high]
    require(all(lo <= r.low <= r.high < hi for r in events), 'partial interval coverage')
    selected = [j for j in jobs if lo <= j['time_ns'] < hi]
    require(not any(r.tag in ('pool', 'bridge', 'bus') for r in events), 'new setup within interval')
    require(all(j['pitch'] == (2016 if depth else 3024) for j in selected), 'pitch change')
    require(len(events) == 6*len(selected), 'missing snapshot or gate')
    for offset in range(0, len(events), 6):
        copy, copied, before, after, first, second = events[offset:offset+6]
        cfg = before.args[1]
        sig = (5, 0, depth, 0x4040104, 1080)
        require([r.tag for r in events[offset:offset+6]] ==
                ['copy', 'copied', 'snapshot', 'snapshot', 'gate', 'gate']
                and copy.args == (cfg+0xac, late.lane.SITES[build].template, 0x428, 5)
                and copied.args == (cfg+0xac, 5)
                and before.args == (13, cfg, *sig) and after.args == (14, cfg, *sig)
                and all(g.args[0] and g.args[1:] == (26, cfg, 0, 5, depth, 0x4040104)
                        for g in (first, second)), 'changed frame configuration')
    return len(selected)


def capture(path, master, build, schedule):
    log = path.with_suffix('.log')
    require(sha256(log.read_bytes()).hexdigest() == LOGS[build][schedule], 'unrecognized capture')
    config, folder, lines = late.fidelity.envelope(path/'replay', log)
    profile = schedule in ('after_wide', 'simultaneous')
    binary = late.PROFILE_ELF if profile else late.transition.LANE_ELF
    require(config['build'] == build and config['schedule'] == schedule and config['observer'] == 'state'
            and config['binary'] == binary, 'different guest')
    state = late.transition.capture(path, master, lane_elf=binary)
    depth = int(schedule == 'simultaneous')
    rows = late.lane.events(lines)
    jobs, stores, _, sync = late.transition.pitch_witness(lines, False)
    _, commits = late.channels(rows, build, depth, stores)
    require(len(commits) == (1 if schedule == 'preview' else 2), 'unexpected number of commits')
    first = commits[0]
    result = dict(host=state['host'], bus=[c['bus_ns'] for c in commits], jobs=len(jobs))
    if schedule == 'preview':
        require(not state['upper_request'] and not state['start'] and not state['stop'] and not sync
                and not state['movie'] and first['pitch'] == 3024, 'not a wide preview')
        if build == 'C1.70':
            result['windows'] = [window(rows, jobs, *bounds, depth, build)
                                 for bounds in ((35_094_056_864, 35_327_221_192),
                                                (35_327_221_192, 38_000_878_736))]
            require(result['windows'] == [7, 80], 'preview mismatch')
        return result

    require(state['movie'] and state['start'] and state['stop'] and state['avc_end'], 'no closed recording')
    index = int(build == 'C1.62')
    for tag in ('admit', 'accepted', 'finished'):
        expected_pc = PC[tag] if tag == 'admit' else late.PATH_SITES[tag]
        require(config['sites'][tag] == expected_pc[index], 'wrong recording PC')
    ddc = [json.loads(s) for s in (folder/'ddc.jsonl').read_text().splitlines()]
    edges = late.transition.correlate_stops(lines, ddc, config['sites'], late.EDGES)
    admit, start, stop = (late.cold.exactly([[e['tag'], e['time_ns']] for e in edges], tag)[1]
                          for tag in ('admit', 'accepted', 'finished'))
    require(admit < start < stop < state['avc_end']['time_ns'] < commits[-1]['bus_ns'],
            'bad recording order')
    result['edges'] = [admit, start, stop]
    active = [j for j in jobs if start <= j['time_ns'] < stop]
    if not profile:
        require(admit < first['bus_ns'] < start and first['mode'] == 10 and commits[-1]['mode'] == 11
                and len(active) == 62 and all(j['pitch'] == 2016 for j in active), 'early schedule mismatch')
        return result
    second = commits[-1]
    require(first['store']['time_ns'] < admit and first['mode'] == second['mode'] == 11-depth
            and first['pitch'] == second['pitch'] == (2016 if depth else 3024)
            and not first['reused_pool'] and second['reused_pool'], 'missing settled or reused pool')
    for commit in commits:
        commit['rings'] = late.staged_rings(rows, build, commit)
    result['same_pairs'] = first['rings'] == second['rings']
    require(result['same_pairs'] == (not depth), 'different post-STOP ring comparison')
    late.paired_stores(jobs, stores, start, stop, commits)
    result['windows'] = [window(rows, jobs, lo, hi, depth, build) for lo, hi in ((admit, start), (start, stop))]
    require(result['windows'] == [7, 80], 'missing recording windows')
    result['profile'] = sum(late.profiles(lines, build, start, stop, expected_jobs=len(active)).values())
    result['register_sets'] = len({j['registers'] for j in active})
    result['post_stop_jobs'] = sum(stop <= j['time_ns'] < second['bus_ns'] for j in jobs)
    require(result['post_stop_jobs'] == 16 and all(j['pitch'] == first['pitch'] for j in jobs),
            'wrong post-STOP pitch or coverage')
    return result


def copy_record(sequence, build):
    """Keep the live frame configuration distinct from the recording context."""
    edges = ('admit', 'copy_src', 'copy_dst', 'lower', 'opener', 'accepted', 'finished')
    require([r['tag'] for r in sequence] == list(edges)
            and all(a['time_ns'] < b['time_ns'] for a, b in zip(sequence, sequence[1:])),
            'missing or repeated START event')
    src, dst = (r['state'] for r in sequence[1:3])
    require(src['regs'][0] == dst['regs'][8] == DEST[build]
            and src['regs'][2] == SIZE and src['regs'][1] != DEST[build]
            and dst['regs'][1] == src['regs'][1]+SIZE
            and late.transition.SHA.fullmatch(src['copy']) and src['copy'] == dst['copy']
            and src['config'] == dst['config'] == [2, 0, 0, 0, 0, 0, 0, 0]
            and sequence[4]['state']['preset'] == [1, 2, 0], 'context or opener mismatch')
    return dict(times=[r['time_ns'] for r in sequence], context=src['config'], source=hex(src['regs'][1]))


def observed(path, build, preview):
    """The stage-33 observer measures actual callers, not the earlier LN-only guest."""
    log = path.with_suffix('.log')
    config, folder, lines = late.fidelity.envelope(path/'replay', log)
    index = int(build == 'C1.62')
    require(config['build'] == build and config['binary'] ==
            'ed359ed1831477e93af4594c6526adaf9076607bc51c9f9d2d69ab08e2092238'
            and config['settings'] == list(map(list, late.cold.request(1, 10, 'off')))
            and config['schedule'] == ('preview' if preview else 'after_wide')
            and config['observer'] == 'rec' and config['end_at'] == 48
            and lines.count('LAB-HPD 1 22000') == 1, 'wrong stage-33 arm')
    run = json.loads((folder/'run.json').read_text())
    keys = 'v@20' if preview else 'v@20,r@35,r@38'
    require(run['keys'] == keys and config['arm'] == 'late' and config['bars'] == '1'
            and config['medium'] == 'record', 'different input schedule')
    for name, digest in config['initial'].items():
        if name != 'card.img':  # Mutable by design.
            require(sha256((folder/name).read_bytes()).hexdigest() == digest, 'changed fixture: '+name)
    pcs = dict(copy_src=(0x1045a710, 0x1045983c), copy_dst=(0x1045a714, 0x10459840),
               lower=(0x1045a880, 0x104599ac), opener=(0x10488bca, 0x10487cfa),
               rgb_init=(0x10362802, 0x10361d2a), refresh=(0x102686b6, 0x1026857a),
               mode_input=(0x10315a2c, 0x103150b8), job_input=(0x10264962, 0x10264826),
               builder9=(0x102ba3de, 0x102ba02a), admit=PC['admit'],
               accepted=PC['start'], finished=PC['stop'])
    require(all(config['sites'][tag] == pair[index] for tag, pair in pcs.items()), 'wrong PC')
    ddc = [json.loads(s) for s in (folder/'ddc.jsonl').read_text().splitlines()]
    require(not any(row[0] == 'probe_error' for row in ddc), 'incomplete probes')
    timeline = late.transition.correlate_stops(lines, ddc, config['sites'], pcs)
    for row in timeline:
        require(row['state']['regs'][15] == int(row['pc'], 16), 'wrong stop context')
    events = [json.loads(s) for s in (folder/'events.jsonl').read_text().splitlines()]
    jobs, stores, _, sync = late.transition.pitch_witness(lines, False)
    rows = late.lane.events(lines)
    _, commits = late.channels(rows, build, 0, stores)
    require(len(commits) == (1 if preview else 2) and commits[0]['store']['time_ns'] < 32*10**9
            and all(c['mode'] == 11 and c['pitch'] == 3024 for c in commits), 'not settled wide')
    result = dict(log=sha256(log.read_bytes()).hexdigest(), commits=[c['bus_ns'] for c in commits],
                  host=host_status(config))
    edges = ('admit', 'copy_src', 'copy_dst', 'lower', 'opener', 'accepted', 'finished')
    sequence = [r for r in timeline if r['tag'] in edges]
    if preview:
        require(not sequence and not sync and not any(r[0] == 'request' for r in events), 'recorded control')
        return result, timeline, jobs, config['initial']
    late.cold.verify_flow(events, build)
    result.update(copy_record(sequence, build))
    return result, timeline, jobs, config['initial']


def probe_window(timeline, jobs, lo, hi, build):
    """Join callback and initializer by the original +3C28 address, not just counts."""
    index = int(build == 'C1.62')
    probes = [r for r in timeline if lo <= r['time_ns'] < hi]
    paired = [r for r in probes if r['tag'] in ('refresh', 'rgb_init')]
    require(paired, 'missing RGB probes')
    matched = 0
    for callback, init in zip(paired, paired[1:]):
        if callback['tag'] != 'refresh' or init['tag'] != 'rgb_init':
            continue
        first, second = callback['state']['regs'], init['state']['regs']
        require(callback['cpu'] == init['cpu'] == 0
                and first[14] == (0x1029a77f, 0x1029a553)[index]
                and first[1] == (0x102686b7, 0x1026857b)[index]
                and second[14] == (0x102d4921, 0x102d456d)[index]
                and first[0]+0x3c28 == second[3], 'different RGB caller or request')
        matched += 1
    require(matched == sum(r['tag'] == 'rgb_init' for r in paired), 'unpaired RGB initializer')
    modes = [r for r in probes if r['tag'] == 'mode_input']
    selectors = [r for r in probes if r['tag'] == 'job_input']
    require(modes and all(r['state']['config'] == [1, 0, 0, 5, 0, 0, 0, 1] for r in modes)
            and selectors and all(r['state']['regs'][0] == 11 for r in selectors), 'different mode')
    mode_lr = ((0x103160a5, 0x1032269f, 0x1031ee61), (0x10315731, 0x10321d2b, 0x1031e4ed))[index]
    job_lr = ((0x10268d53, 0x1026a325, 0x1026b0a1, 0x10266155, 0x10265d33, 0x10265ecf),
              (0x10268c17, 0x1026a1e9, 0x1026af65, 0x10266019, 0x10265bf7, 0x10265d93))[index]
    require(all(r['cpu'] == 0 and r['state']['regs'][14] in mode_lr for r in modes)
            and all(r['state']['regs'][14] in job_lr for r in selectors), 'different selector caller')
    return dict(jobs=sum(lo <= j['time_ns'] < hi for j in jobs), refresh=len(paired)-matched,
                init=matched,
                modes=len(modes), selectors=len(selectors),
                builders=sum(r['tag'] == 'builder9' for r in probes))


def live_check(path, control, build):
    result, timeline, jobs, initial = observed(path, build, False)
    ref, other, preview, baseline = observed(control, build, True)
    require(initial == baseline, 'different initial state')
    admit, _, _, _, _, accepted, stop = result['times']
    bounds = [32*10**9, admit, accepted, stop, 40*10**9]
    require(stop < result['commits'][-1] < bounds[-1], 'no post-STOP commit')
    for output, rows, developers in ((result, timeline, jobs), (ref, other, preview)):
        output['windows'] = [probe_window(rows, developers, lo, hi, build)
                             for lo, hi in zip(bounds, bounds[1:])]
    for arm in (result, ref):
        require(all(w['refresh'] == w['init'] for w in arm['windows'][:3]), 'unpaired refresh')
    return dict(wide=result, preview=ref)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=LOGS)
    parser.add_argument('master', type=Path)
    parser.add_argument('after_wide', type=Path)
    parser.add_argument('simultaneous', type=Path)
    parser.add_argument('normal', type=Path)
    parser.add_argument('preview', type=Path)
    parser.add_argument('--live', nargs=2, type=Path, metavar=('WIDE', 'PREVIEW'))
    args = parser.parse_args()
    result = dict(rom=rom_checks(args.master.read_bytes(), args.build))
    for schedule in LOGS[args.build]:
        result[schedule] = capture(getattr(args, schedule), args.master, args.build, schedule)
    if args.live:
        result['live'] = live_check(*args.live, args.build)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
