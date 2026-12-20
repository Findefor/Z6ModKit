"""Trace last-chunk PCM sizing in the pinned stock Nikon MOV writer, offline."""

import argparse
from fractions import Fraction
from hashlib import sha256
import inspect
import json
import os
from pathlib import Path
import struct
from typing import NamedTuple
from unittest.mock import patch

import run_nikon_ddc as ddc


class Sites(NamedTuple):
    target: int
    group_division: int
    complete_group: int
    partial_group: int
    prepare: int
    compare: int
    align: int
    submit: int
    skip: int
    state: int


SITES = {
    'C1.70': Sites(0x104a7906, 0x104a7928, 0x104a795a, 0x104a7932, 0x104a79fc, 0x104a7a0c, 0x104a7a1c,
                   0x104a7a3c, 0x104a7a5a, 0xc1f59998),
    'C1.62': Sites(0x104a6a36, 0x104a6a58, 0x104a6a8a, 0x104a6a62, 0x104a6b2c, 0x104a6b3c, 0x104a6b4c,
                   0x104a6b6c, 0x104a6b8a, 0xc1f56f18),
}
FIDELITY_ELF = 'bf7d0e2dd8a624f0c53dbf3acff18011e93f180e7bbe999e3fcdcf283a8de5ae'
CLOCKS = {4: (30000, 1001, 15), 5: (25000, 1000, 12)}


class Case(NamedTuple):
    name: str
    clock: tuple
    pictures: int
    prior: int
    offered: int
    target: int
    aligned: bool
    submitted: int


CASES = (
    Case('partial-30', (30000, 1001, 15), 84, 120120, 96096, 134534, True, 14408),
    Case('complete-30', (30000, 1001, 15), 75, 96096, 96096, 120120, False, 24024),
    Case('untrimmed', (30000, 1001, 15), 84, 120120, 4004, 134534, False, 1001),
    Case('subtotal-below-32-bytes', (30000, 1001, 15), 84, 134527, 96096, 134534, True, 0),
    Case('already-at-target', (30000, 1001, 15), 84, 134534, 96096, 134534, False, 0),
    Case('partial-25', (25000, 1000, 12), 27, 46080, 92160, 51840, True, 5760),
    Case('complete-25', (25000, 1000, 12), 24, 23040, 92160, 46080, False, 23040),
    Case('synthetic-partial-50', (50000, 1000, 25), 26, 24000, 96000, 24960, True, 960),
    Case('synthetic-partial-60', (60000, 1001, 30), 33, 24024, 96096, 26426, True, 2400),
    Case('complete-nonmatching-rate', (24000, 1000, 12), 24, 23040, 92160, 46080, False, 23040),
)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def isolated(build, image):
    """Run from the original PCM branch to, but not into, submit or skip."""
    from fw_inspect import BASE
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
    from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_THUMB, UC_PROT_EXEC, UC_PROT_READ
    from unicorn.arm_const import (UC_ARM_REG_R0 as R0, UC_ARM_REG_R1 as R1, UC_ARM_REG_R4 as R4,
                                   UC_ARM_REG_R5 as R5, UC_ARM_REG_R6 as R6, UC_ARM_REG_PC as PC,
                                   UC_ARM_REG_SP as SP, UC_CPU_ARM_CORTEX_A15)

    digest = sha256(image).hexdigest()
    require(digest == ddc.full.MASTERS[build], 'unknown stock master')
    s = SITES[build]
    decoder = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    instruction, = decoder.disasm(image[s.align-BASE:s.align-BASE+4], s.align)
    require((instruction.mnemonic, instruction.op_str) == ('bic', 'r4, r0, #0x1f'),
            'wrong byte mask site')

    rate_pc = s.partial_group + 4
    load, = decoder.disasm(image[rate_pc-BASE:rate_pc-BASE+4], rate_pc)
    require((load.mnemonic, load.op_str) == ('movw', 'r6, #0xbb80'), 'not the fixed 48 kHz partial path')
    multiply = s.partial_group + 10

    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    cpu.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A15)
    size = (len(image) + 4095) & ~4095
    cpu.mem_map(BASE, size)
    cpu.mem_write(BASE, image)
    cpu.mem_protect(BASE, size, UC_PROT_READ | UC_PROT_EXEC)
    stack, source = 0x20002000, 0x50000000
    cpu.mem_map(stack - 0x1000, 0x2000)
    cpu.mem_map(s.state & ~0xfff, 0x1000)
    # No PCM bytes are read at this boundary. Leave the source unmapped.
    hits = {}

    def observe(uc, pc, width, user):
        hits[pc] = uc.reg_read(R6 if pc in (s.group_division, multiply) else R0)
        if pc in (s.submit, s.skip):
            uc.emu_stop()

    for pc in (s.target, s.group_division, s.complete_group, s.partial_group,
               multiply, s.compare, s.align, s.submit, s.skip):
        cpu.hook_add(UC_HOOK_CODE, observe, begin=pc, end=pc)

    rows = []
    for case in CASES:
        hits.clear()
        scale, step, group = case.clock
        clock = s.state - 0x40
        cpu.mem_write(clock + 4, struct.pack('<II', scale, step))
        cpu.mem_write(clock + 0x12, struct.pack('<H', group))
        cpu.mem_write(s.state + 0x50, struct.pack('<IH', 0, 13))
        cpu.mem_write(s.state + 0xa4, struct.pack('<II', case.pictures, case.prior))
        cpu.mem_write(stack, struct.pack('<II', source, case.offered))
        for reg, value in ((SP, stack), (R5, s.state), (R6, 0)):
            cpu.reg_write(reg, value)
        stop = s.submit if case.submitted else s.skip
        cpu.emu_start(s.prepare | 1, 0, count=2000)
        require(hits.get(s.group_division) == group, f'wrong native group divisor for {case.name}')
        complete = case.pictures % group == 0
        require((s.complete_group in hits, s.partial_group in hits) == (complete, not complete),
                f'wrong target helper branch for {case.name}')
        require(hits.get(multiply) == (None if complete else 48000), 'wrong PCM sample-rate operand')
        require(s.target in hits and hits.get(s.compare) == case.target and stop in hits
                and (s.align in hits) == case.aligned and cpu.reg_read(PC) == stop,
                f'unexpected original PCM branch for {case.name}: {hits}')
        raw_bytes = hits.get(s.align)
        expected_bytes = (case.target-case.prior)*4 if case.aligned else None
        require(raw_bytes == expected_bytes, 'different premask byte count')
        descriptor = None
        if case.submitted:
            descriptor = struct.unpack('<4I', cpu.mem_read(cpu.reg_read(R1), 16))
            require(cpu.reg_read(R0) == 13 and descriptor == (source, 4, 0, case.submitted)
                    and cpu.reg_read(R4) == case.submitted * 4, 'different stock descriptor')
        rows.append(dict(case=case.name, clock=case.clock, target=case.target,
                         group_divisor=hits[s.group_division], rate_operand=hits.get(multiply),
                         target_branch='complete' if complete else 'partial',
                         premask_bytes=raw_bytes, descriptor=descriptor))
    return dict(build=build, master=digest, base=BASE, rows=rows)


def observe_pcm(sites):
    """Executed by the existing QEMU GDB client; no writes to the guest."""
    import gdb
    import hashlib
    import json
    log = open('pcm.jsonl', 'w', buffering=1)

    class Observe(gdb.Breakpoint):
        def stop(self):
            def reg(name):
                return int(gdb.parse_and_eval('$' + name)) & 0xffffffff

            cpu = gdb.selected_inferior()

            def mem(addr, size=4):
                return int.from_bytes(cpu.read_memory(addr, size), 'little')

            try:
                if self.tag == 'compare':
                    state = reg('r5')
                    clock = state - 0x40
                    row = dict(source=reg('r7'), offered_bytes=reg('r4'), target=reg('r0'),
                               written=reg('r1'), pictures=mem(state + 0xa4),
                               timescale=mem(clock + 4), step=mem(clock + 8),
                               group=mem(clock + 0x12, 2))
                else:
                    addr = reg('r1')
                    src, unit, sizes, count = [mem(addr + n) for n in (0, 4, 8, 12)]
                    if not (unit == 4 and sizes == 0 and 0 < count <= 48000):
                        raise ValueError('unexpected PCM descriptor')
                    row = dict(source=src, unit=unit, sizes=sizes, count=count,
                               sha256=hashlib.sha256(cpu.read_memory(src, unit * count)).hexdigest())
                print(json.dumps(dict(event=self.tag, **row)), file=log)
            except Exception as error:
                print(json.dumps(dict(event='probe_error', site=self.tag, error=str(error))), file=log)
            return False

    for tag, pc in sites.items():
        hook = Observe('*%#x' % pc, gdb.BP_HARDWARE_BREAKPOINT, internal=True)
        hook.tag = tag


def capture(build, master, upstream, output, schedule, fps, arm, defaults, stock):
    qemu = os.environ.get('QEMU')
    require(qemu and sha256(Path(qemu).read_bytes()).hexdigest() == FIDELITY_ELF,
            'expected the pinned fidelity QEMU ELF')
    sites = SITES[build]
    locations = dict(compare=sites.compare, submit=sites.submit)
    script = inspect.getsource(observe_pcm) + f'\nobserve_pcm({locations!r})\n'
    compile(script, 'pcm-gdb', 'exec')
    prepare, card = ddc.full.prepare, ddc.full.card
    drive = None

    def prepare_observer(*args):
        nonlocal drive
        state = prepare(*args)
        drive = state[0]
        return state

    def append_observer(case):
        card(case)
        drive.MASTER_GDB += '\n' + script

    settings = [(key, 5 if key == 0xc02 and fps == 25 else value)
                for key, value in ddc.request(1, 10, 'off')]
    if defaults:
        require((arm, fps) == ('low', 25), 'original saved defaults require 25p without a sink')
        settings = [(0xc02, 5)]
    if stock:
        require(defaults and schedule == 'normal', 'use the original 25p schedule and defaults')
    with patch.dict(os.environ, LAB_PCM_LEDGER='1'), patch.multiple(
            ddc.full, prepare=prepare_observer, card=append_observer):
        config = ddc.launch(build, master, upstream, output, arm, 'record',
                            settings, observer='stock' if stock else 'rec', schedule=schedule)
    print(json.dumps(config, sort_keys=True))
    if config['quit_resets']:
        raise SystemExit('host FAIL: QMP quit reset; check guest closure separately')


def audio_chunks(data, report):
    """Derive chunk lengths and payload hashes from the audited stock tables."""
    from w8_recorded_mov import _child, _rows, boxes, one

    moov = one(boxes(data), 'moov')
    media = [_child(data, track, 'mdia') for track in boxes(data, moov.body, moov.end)
             if track.kind == 'trak']
    handlers = [(_child(data, box, 'hdlr'), box) for box in media]
    sound, = [box for hdlr, box in handlers if data[hdlr.body+8:hdlr.body+12] == b'soun']
    table = _child(data, _child(data, sound, 'minf'), 'stbl')
    offset_box = one(boxes(data, table.body, table.end), 'stco', 'co64')
    offsets = _rows(data, offset_box, {'stco': 'I', 'co64': 'Q'}[offset_box.kind])
    mdat = one(boxes(data), 'mdat')
    samples = report['audio']['stsc']
    ends = [row[0] for row in samples[1:]] + [len(offsets)+1]
    chunk_sizes = [count for (begin, count, _), end in zip(samples, ends) for _ in range(begin, end)]
    require(len(chunk_sizes) == len(offsets) and sum(chunk_sizes) == report['audio']['sample_count'],
            'unexpected MOV PCM counts')
    chunks = []
    for (offset,), frames in zip(offsets, chunk_sizes):
        require(mdat.body <= offset < offset + frames*4 <= mdat.end, 'chunk outside mdat')
        chunks.append((frames, sha256(data[offset:offset+frames*4]).hexdigest()))
    return chunks


def verify_ledger(rows, chunks, clock, coded):
    """Bind every queued PCM descriptor to the same-run closed MOV chunk."""
    require(clock in CLOCKS.values(), 'unsupported closed-file clock')
    scale, step, group = clock
    require(coded > 0 and len(chunks) == (coded+group-1)//group
            and len(rows) == 2*len(chunks), 'incomplete PCM ledger')
    rows = iter(rows)
    written = 0
    result = []
    for index, (frames, digest) in enumerate(chunks, 1):
        before, submit = next(rows), next(rows)
        require((before['event'], submit['event']) == ('compare', 'submit'), 'unordered PCM ledger')
        pictures = min(index*group, coded)
        # At the two audited recording clocks the complete-group constants
        # equal the rational target. The isolated test checks branch execution.
        target = pictures*step*48000//scale
        offered = before['offered_bytes']
        require((before['timescale'], before['step'], before['group'], before['pictures'],
                 before['target'], before['written']) == (*clock, pictures, target, written)
                and offered >= 32 and offered % 4 == 0, 'wrong PCM clock inputs or queue offer')
        remaining = (target-written)*4
        clipped = remaining < offered
        accepted = remaining & ~31 if clipped else offered
        require(accepted >= 32 and (submit['source'], submit['unit'], submit['sizes'],
                submit['count'], submit['sha256']) == (before['source'], 4, 0, accepted//4, digest)
                and frames == accepted//4, 'descriptor differs from request or MOV PCM chunk')
        result.append(dict(pictures=pictures, target=target, already_written=written,
                           offered_bytes=offered, submitted_bytes=accepted, chunk_frames=frames,
                           clipped=clipped, sha256=digest))
        written += frames
    return result


def audit(directory, log, baseline=None, *, no_key=False):
    from check_nikon_fidelity import cold, envelope
    from check_nikon_rec import classification
    from w8_recorded_mov import inspect_movie

    config, folder, lines = envelope(directory, log)
    require(config['binary'] == FIDELITY_ELF and not config['quit_resets']
            and config['arm'] in ('late', 'low') and config['observer'] in ('rec', 'stock')
            and config['medium'] == config['case'] == 'record', 'wrong cold observer or host FAIL')
    settings = dict(config['settings'])
    rate = settings[0xc02]
    original = config['arm'] == 'low' and config['settings'] == [[0xc02, 5]]
    require(original or rate in CLOCKS and config['settings'] == [
        [k, rate if k == 0xc02 else v] for k, v in ddc.request(1, 10, 'off')], 'wrong REC input')
    for name in config['initial'].keys() - {'flash.img', 'card.img'}:
        require(config['initial'][name] == sha256((folder/name).read_bytes()).hexdigest(),
                'changed cold input ' + name)
    if baseline:
        control = json.loads(baseline.read_text())
        require(all(config[k] == control[k] for k in ('build', 'binary', 'master', 'schedule',
                'arm', 'medium', 'settings', 'initial')), 'changed inputs vs. unprobed capture')

    def rows(name):
        return [json.loads(line) for line in (folder/(name+'.jsonl')).read_text().splitlines()]

    stock = config['observer'] == 'stock'
    if stock:
        require(original and config['schedule'] == 'normal' and not (folder/'ddc.jsonl').exists(),
                'not the original no-sink observer')
    events, trace = rows('events'), [] if stock else rows('ddc')
    run = json.loads((folder/'run.json').read_text())
    keys = ddc.SCHEDULES[config['schedule']]
    pressed = [f'expeed6.keys: movie-record down at {float(k[2:]):.3f} s'
               for k in keys.split(',') if k.startswith('r@')]
    require(events == run['events'] and run['keys'] == keys and len(pressed) == 2 and
            [s for s in lines if s.startswith('expeed6.keys: movie-record down')] == pressed,
            'wrong guest or actual REC schedule')
    if config['arm'] == 'late':
        require(lines.count('LAB-HPD 1 22000') == 1, 'missing late HPD edge')
        cold.verify_transport(trace)
    else:
        require(not any(s.startswith(('LAB-HPD', 'LAB-DDC')) for s in lines)
                and not any(r[0] in ('irq', 'after_wait', 'completion', 'base', 'cta', 'handler') for r in trace),
                'display exchange in the no-sink control')
    if not stock:
        idx = int(config['build'] == 'C1.62')
        require(all(config['sites'].get(k) == pcs[idx] for k, pcs in ddc.REC_SITES.items()),
                'missing REC observer')
        stage = classification(events, trace)
    if no_key:
        require(not stock and rate == 5 and stage == 'no_intent_observed'
                and not any(r[0] == 'key' for r in trace) and not run['files'] and not rows('pcm')
                and ['slot', 0, 5, cold.FREE] in events, 'not a pre-key 25p control')
        return dict(build=config['build'], host='PASS', pcm_origin='BLOCKED', stage=stage, keys=keys)
    if not stock:
        require(stage == 'closed', 'no closed native capture')
    cold.verify_flow(events, config['build'])
    movie, = folder.glob('*.MOV')
    cold.check_card(folder/'card.img', movie)
    report = inspect_movie(movie)
    video, audio = report['video'], report['audio']
    coded = video['sample_count']
    scale, step, group = CLOCKS[rate]
    require(video['timescale'] == scale and video['stts'] == [(coded, step)]
            and (audio['channels'], audio['depth'], audio['sample_rate']) == (2, 16, 48000),
            'different stored track clocks')
    ledger = rows('pcm')
    require(all(row.get('event') in ('compare', 'submit') for row in ledger), 'PCM probe error')
    chunks = verify_ledger(ledger, audio_chunks(movie.read_bytes(), report), CLOCKS[rate], coded)
    drift = audio['sample_count']-Fraction(coded*step*48000, scale)
    result = dict(build=config['build'], host='PASS', pcm_origin='PASS', movie_sha256=report['sha256'],
                  coded=coded, pcm_clock='FAIL' if drift else 'PASS', delta_frames=str(drift),
                  clock=dict(timescale=scale, step=step, group_divisor=group),
                  distinct_idrs=video['distinct_idr_pixels'], chunks=chunks)
    if baseline:
        result['baseline_movie_equal'] = control['final'][movie.name] == report['sha256']
    return result


def observer_pair(stock, blocked):
    """Compare two complete but independent runs, never borrow a missing descriptor."""
    fields = ('build', 'binary', 'master', 'pin', 'schedule', 'arm', 'medium', 'settings', 'initial')
    require(stock['observer'] == 'stock' and blocked['observer'] == 'rec'
            and stock['arm'] == 'low' and stock['settings'] == [[0xc02, 5]]
            and all(stock[k] == blocked[k] for k in fields), 'different 25p observer controls')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    run = commands.add_parser('capture')
    run.add_argument('build', choices=SITES)
    for name in ('master', 'upstream', 'output'):
        run.add_argument(name, type=lambda s: Path(s).resolve())
    run.add_argument('--schedule', choices=ddc.SCHEDULES, default='stop_73')
    run.add_argument('--stock', action='store_true', help='omit extra REC stops on original 25p inputs')
    run.add_argument('--defaults', action='store_true', help='keep only the original no-sink 25p fixture')
    run.add_argument('--arm', choices=('late', 'low'), default='late')
    run.add_argument('--fps', choices=(25, 30), type=int, default=30)
    replay = commands.add_parser('isolated')
    replay.add_argument('build', choices=SITES)
    replay.add_argument('master', type=Path)
    check = commands.add_parser('audit')
    check.add_argument('replay', type=Path)
    check.add_argument('log', type=Path)
    pair = check.add_mutually_exclusive_group()
    pair.add_argument('--baseline-fixture', type=Path)
    pair.add_argument('--blocked-control', type=Path, help='25p REC guest directory with sibling .log')
    check.add_argument('--expect-no-key', action='store_true', help='verify a blocked 25p REC control')
    args = parser.parse_args()
    if args.command == 'capture':
        capture(args.build, args.master, args.upstream, args.output, args.schedule,
                args.fps, args.arm, args.defaults, args.stock)
    elif args.command == 'isolated':
        print(json.dumps(isolated(args.build, args.master.read_bytes()), indent=2))
    else:
        result = audit(args.replay, args.log, args.baseline_fixture, no_key=args.expect_no_key)
        if args.blocked_control:
            other = args.blocked_control
            negative = audit(other/'replay', other.with_suffix('.log'), no_key=True)
            observer_pair(json.loads((args.replay/'fixture.json').read_text()),
                          json.loads((other/'replay'/'fixture.json').read_text()))
            result['separate_rec_control'] = negative
        print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
