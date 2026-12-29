"""Stage 43: separate the original mode-10 source from the host D contrast."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from
from typing import NamedTuple

from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_READ
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R5

import check_nikon_direct as direct
import check_nikon_launch as launch
import trace_nikon_decision as decision
import trace_nikon_mode_color as color
from check_nikon_producer import require


class Sites(NamedTuple):
    copy: int
    bulk: int
    store: int
    constructor: int
    link: int
    narrow: int
    wide: int
    shadow: int
    block: int


SITES = {
    'C1.70': Sites(0x1030676e, 0x1035590c, 0x1035584a, 0x103215bc, 0x103217f2,
                   0x102751f8, 0x102755fc, 0x1026837e, 0xc23c26d4),
    'C1.62': Sites(0x10305f36, 0x103549d0, 0x1035490e, 0x10320c48, 0x10320e7e,
                   0x102750bc, 0x102754c0, 0x10268242, 0xc23bfa34),
}
OFF = bytes.fromhex('01000000')


def original(image, build):
    """Runtime addresses. The initial 428h copy is not the final byte store."""
    s = launch.rom(image, build)
    p = SITES[build]
    cs = decision.capstone
    md = cs.Cs(cs.CS_ARCH_ARM, cs.CS_MODE_THUMB)

    def check(pc, op, args):
        ins = decision.instruction(md, image, pc)
        require((ins.mnemonic, ins.op_str) == (op, args), 'unexpected instruction '+hex(pc))

    def word(pc):
        return unpack_from('<I', image, pc-color.BASE)[0]

    check(p.bulk, 'ldr', 'r1, [pc, #0x2a8]')
    check(p.bulk+8, 'ldr', 'r0, [pc, #0x2a4]')
    check(p.bulk+4, 'movs', 'r2, #0xde')
    keys = word(p.bulk+12+0x2a4)
    require(word(p.bulk+4+0x2a8) == p.block and word(keys+0x234) == 0x1688
            and word(keys+0x238) == 0x16bf, 'wrong property block')
    check(p.store-4, 'ldrb.w', 'r0, [r5, #0x234]')
    check(p.store, 'strb.w', 'r0, [r4, #0x3c2]')
    check(s.partial+0x68, 'bl', '#'+hex(p.copy))
    check(s.partial-0x2c, 'bl', '#'+hex(p.constructor))
    check(p.link-0x17c, 'ldrb.w', 'r8, [r0, #3]')
    check(p.link-8, 'sub.w', 'r0, r8, #0x15')
    check(p.link, 'cmp', 'r0, #8')
    check(p.shadow-6, 'movs', 'r2, #0x80')
    check(p.shadow-4, 'add.w', 'r0, r4, #0xc50')
    for pc, reg in ((p.narrow, 'r1'), (p.wide, 'r2')):
        check(pc-(20 if pc == p.narrow else 22), 'ldr.w', 'r0, [r5, #0x144]')
        check(pc, 'ldrb.w', reg+', [r0, #0x46e]')
        check(pc+4, 'cmp', reg+', #1')
        check(pc+8, 'ldrb.w', 'r0, [r0, #0x46f]')


def convert(image, build, data, expected):
    """Isolate the two conversions, not the live dispatcher or a new guest."""
    p = SITES[build]
    t = color.Native(image, color.BUILDS[build][1])
    reads = []

    def observe(cpu, kind, address, width, value, unused):
        require(kind == UC_MEM_READ and width == 1 and address == color.CFG+0x46e
                and cpu.reg_read(UC_ARM_REG_R0) == color.CFG
                and cpu.reg_read(UC_ARM_REG_R5) == color.CTX, 'wrong selector access')
        reads.append((cpu.reg_read(color.PC), cpu.mem_read(address, 1)[0]))

    t.cpu.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, observe,
                   begin=color.CFG+0x46e, end=color.CFG+0x46e)
    values = color.prepare(t, build, data)
    require(reads == [(p.narrow, expected), (p.wide, expected)]
            and values['serialized'] == (expected, 0)
            and values['control'][0] == 1+2*expected, 'wrong isolated conversion')
    return values


def compare(s, cfg, bulk, snapshots):
    """The partial transfer is not the 2F90h reverse copy."""
    require(bulk is not None and bulk[0] == 0 and bulk[4] == cfg+0xac,
            'missing or wrong 1688 store')
    require(tuple(snapshots) == s.snapshots, 'incomplete comparison')
    for pc, (regs, snap) in snapshots.items():
        require(snap.old == launch.HISTORY and snap.new == cfg
                and snap.d[0x8c:0x90] == bytes(4)
                and snap.prior[0x46c:0x470] == snap.candidate[0x46c:0x470] == OFF,
                'wrong history or selector')
        if pc in (s.partial+4, s.compare+4):
            require(regs[0] == 0, 'different merge or comparator result')

def stream(path, build, seal):
    """Hash the whole two-guest log; expose only the record boot."""
    digest = sha256()
    live = False
    with path.open('rb') as source:
        for raw in source:
            digest.update(raw)
            if raw.startswith(b'Case: '):
                live = raw.strip() == ('Case: '+build+' record').encode()
            if live and raw.startswith((b'DC36 ', b'CF36 ', b'MC40 ', b'DR42 ', b'FW43 ')):
                yield raw
    require(digest.hexdigest() == seal, 'foreign capture')


def record(path, name, image):
    """Reconstruct by ordinal and live links, never by CFG address alone."""
    require(name in ('170A', '170D', '162A', '162D'), 'unsupported contrast')
    build = 'C1.'+name[1:3]
    arm = name[-1]
    expected = int(arm == 'D')
    p, s = SITES[build], decision.SITES[build]
    original(image, build)
    seen, snapshots, pending, jobs = {}, {}, {}, set()
    bulk = copy = current = delta = None
    samples, initializations = {}, []
    frames = refresh = 0
    for raw in stream(path, build, direct.SEALS[name]):
        if raw.startswith(b'DC36 '):
            head = raw.split(None, 3)
            pc = int(head[1], 16)
            if pc not in (p.copy, p.store, p.link, s.partial-0x2c,
                          s.partial+0x68, s.compare+0x2a, *s.snapshots):
                continue
            require(head[2] == b'0', 'foreign CPU')
            regs = tuple(int(x, 16) for x in head[-1].split()[:15])
            current = decision.Row(0, pc, regs)
            if pc == p.store:
                require(regs[5] == p.block, 'wrong bulk block')
                bulk = regs
            elif pc == p.copy:
                copy = regs
            elif pc in (s.partial+0x68, s.compare+0x2a):
                seen['restore'] = pc
            elif pc == s.partial-0x2c:
                seen['call'] = regs[0]
            elif pc == p.link:
                seen['link'] = regs
        elif raw.startswith(b'CF36 '):
            snap = decision.decode_snapshot(raw.decode().split(), current, s)
            snapshots[current.pc] = current.regs, snap
        elif raw.startswith(b'DR42 '):
            _, pc, frame, cfg, option, seen_before, ready, src, before, after, rc = raw.decode().split()
            require(int(pc, 16) == p.link and (option, seen_before, ready, rc)
                    == (arm, str(int(frames > 0)), '1', '0'), 'unbound external control')
            data, selected = bytes.fromhex(before), bytes.fromhex(after)
            addr = int(src, 16)-color.BASE
            direct.delta(data, selected, arm, image[addr:addr+18])
            delta = (int(frame, 16), int(cfg, 16), selected)
        elif raw.startswith(b'MC40 '):
            tag, *fields, payload = raw.decode().split()[1:]
            values = [int(x, 16) for x in fields]
            if tag == 'job':
                cfg = values[4]-0x1500
                if cfg in pending:
                    require(cfg not in jobs and bytes.fromhex(payload)[6] == 1+2*expected,
                            'wrong or repeated cache')
                    jobs.add(cfg)
                continue
            if tag != 'factory' and tag != 'refresh':
                continue
            frame, ordinal, mode, cfg, lane, word, enum, index = values[:8]
            require(mode != 21, 'prior graph 21')
            if mode != 10:
                if tag == 'factory':
                    pending.pop(cfg, None)
                    jobs.discard(cfg)
                seen.clear()
                snapshots.clear()
                continue
            require(lane == 1 and word == 1+(expected << 16), 'selector changed')
            if tag == 'refresh':
                refresh += 1
                require(ordinal == refresh and pending.pop(cfg, None) == (frame, ordinal)
                        and (enum, index) == (expected, 0), 'foreign refresh')
                if cfg in jobs:
                    jobs.remove(cfg)
                    initializations.append(ordinal)
                continue
            frames += 1
            require(tag == 'factory' and ordinal == frames and cfg not in pending
                    and seen.get('call') == cfg and 'restore' not in seen
                    and seen['link'][4:9:2] == (frame, cfg, 10), 'wrong factory or restore')
            if frames == 1:
                require(copy[:2] == (launch.HISTORY, cfg) and copy[14] == s.partial-0x6f,
                        'missing F1 history copy')
            else:
                compare(s, cfg, bulk, snapshots)
                samples[frames] = snapshots[s.compare+4][1].candidate
            if frames == 1 or expected:
                require(delta and delta[:2] == (frame, cfg), 'missing control')
                samples[frames] = delta[2]
            else:
                require(delta is None, 'external input in A')
            pending[cfg] = (frame, ordinal)
            seen.clear()
            snapshots.clear()
            bulk = delta = None
    require(frames > 1 and refresh > 1 and len(initializations) > 1 and initializations[0] == 1,
            'incomplete capture')
    controls = {n: convert(image, build, samples[n], expected)
                for n in initializations[:2]}
    return dict(build=build, arm=arm, factories=frames, refreshes=refresh, initializations=initializations,
                isolated=controls, unrefreshed=frames-refresh)


class Probe(NamedTuple):
    seq: int
    pc: int
    cpu: int
    frame: int
    ordinal: int
    cfg: int
    word: int
    gate: int
    mask: int
    dims: int
    r0: int
    r1: int
    r2: int
    lr: int
    source: int


def paired(first, second, build):
    """Check that the instruction after the load or store sees the right operand."""
    p = SITES[build]
    require(first.seq in (4, 6, 8, 10) and second.seq == first.seq+1
            and first.pc == {4: p.narrow, 6: p.wide, 8: p.store, 10: p.copy+28}[first.seq]
            and second.pc == first.pc+4 and first.cpu == second.cpu == 0
            and first[3:6] == second[3:6], 'unpaired or foreign instruction')
    if first.seq < 8:
        require(first.r0 == second.r0 == first.cfg and first.gate == second.gate == 1
                and first.word == second.word and first.lr == second.lr
                and (second.r1 if first.seq == 4 else second.r2) == (first.word >> 16 & 255),
                'different selector load')
    elif first.seq == 8:
        require(first.r0 == second.r0 and first.r0 < 256 and second.word >> 16 & 255 == first.r0,
                'wrong 1688 store')
    else:
        require(first.r0 == first.cfg and first.r2 == 0x2f90 and first.r1 != first.cfg
                and first.source == second.source == second.word and second.lr == first.pc+5,
                'wrong full copy')


def probes(lines, build):
    """Bind each probe to the adjacent CPU sample. Never infer a read from a job."""
    previous = None
    pc = None
    p = SITES[build]
    required = {p.link-8, p.narrow, p.narrow+4, p.wide, p.wide+4,
                p.store, p.store+4, p.copy+28, p.copy+32, 0x1001f004, 0x1001f064, 0x1001f068}
    for raw in lines:
        if isinstance(raw, str):
            if not raw.startswith(('DC36 ', 'FW43 ', 'MC40 ', 'SW43 ')):
                continue
            raw = raw.encode('ascii')
        if raw.startswith(b'DC36 '):
            require(pc not in required, 'missing FW43')
            words = raw.split(None, 3)
            pc = int(words[1], 16)
            if pc not in required and not 0x1001f000 <= pc < 0x1001f100:
                continue
            cpu = int(words[2], 16)
            regs = tuple(int(x, 16) for x in words[3].split()[:15])
        if raw.startswith((b'MC40 ', b'SW43 ')):
            yield raw, None
        if not raw.startswith(b'FW43 '):
            continue
        _, seq, *fields = raw.split()
        row = Probe(int(seq), *(int(x, 16) for x in fields))
        require(pc is not None, 'missing CPU evidence')
        require((row.pc, row.cpu, row.r0, row.r1, row.r2, row.lr)
                == (pc, cpu, *regs[:3], regs[14]), 'probe not bound to CPU')
        pc = None
        if row.seq in (8, 9):
            require(regs[4] == row.cfg+0xac and regs[5] == SITES[build].block, 'wrong property address')
        if row.seq in (10, 11):
            require(regs[5] == row.cfg and (row.seq == 11 or regs[6] == row.r1), 'wrong copy direction')
        if row.seq < 8:
            require(regs[4 if row.seq < 4 else 5] == row.frame, 'wrong frame address')
        if previous is not None:
            paired(previous, row, build)
            yield previous, row
            previous = None
        elif row.seq >= 4:
            previous = row
        else:
            yield row, None
    require(previous is None and pc not in required, 'incomplete instruction')


def live(lines, build):
    """Record-boot lines, str or bytes. Report sources by factory, not CFG address."""
    p = SITES[build]
    latest, factories, current = {}, {}, {}
    observations = []
    ordinal_seen = 0
    clip = 0
    switched = False
    for first, last in probes(lines, build):
        if isinstance(first, bytes):
            fields = first.split()
            if fields[0] == b'SW43':
                switched = fields[1] != b'0'
                continue
            if fields[1] != b'factory':
                continue
            frame, ordinal, mode, cfg, lane, word = (int(x, 16) for x in fields[2:8])
            key = frame, ordinal, cfg
            require(key in current, 'no pre-link sample')
            before, writer, selected = current.pop(key)
            factories.pop(cfg, None)
            if mode != 10:
                continue
            require(writer is not None and before.word == writer[1].word == 1
                    and before.gate == 1 and before.mask == lane == 1
                    and before.dims == 0x4380780 and word == 1+(int(selected) << 16),
                    'unbound source or selection')
            source = writer[0]
            if source.seq == 10:
                require(source.r1 == launch.HISTORY, 'foreign history')
            if ordinal == 1:
                clip += 1
                require(clip == 1 or (clip == 2 and switched), 'unexpected clip boundary')
                ordinal_seen = 0
            require(clip and ordinal == ordinal_seen+1, 'missing or repeated factory')
            ordinal_seen = ordinal
            rows = dict(clip=clip, ordinal=ordinal, writer='history' if source.seq == 10 else '1688',
                        selector=int(selected), narrow=0, wide=0)
            factories[cfg] = key, word, rows
            observations.append(rows)
        elif first.seq in (8, 10):
            latest[first.cfg] = first, last
            factories.pop(first.cfg, None)
        elif first.seq == 0:
            key = first.frame, first.ordinal, first.cfg
            require(first.pc == p.link-8 and first.cpu == 0 and key not in current,
                    'wrong constructor entry')
            current[key] = first, latest.pop(first.cfg, None), False
        elif first.seq == 2:
            key = first.frame, first.ordinal, first.cfg
            before, writer, selected = current[key]
            require(not selected and first.r0 == 1 and first.word == before.word,
                    'duplicate or invalid selection')
            current[key] = before, writer, True
        elif first.seq in (4, 6) and first.cfg in factories:
            key, word, rows = factories[first.cfg]
            require(key == (first.frame, first.ordinal, first.cfg) and first.word == word,
                    'reused or overwritten CFG')
            rows['narrow' if first.seq == 4 else 'wide'] += 1
    require(observations and not current, 'no complete mode-10 factory')
    require(all(row['narrow'] <= 1 and row['wide'] <= row['narrow'] for row in observations),
            'unexpected reads')
    return observations


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('master', type=Path)
    parser.add_argument('capture', type=Path)
    args = parser.parse_args()
    print(json.dumps(record(args.capture/'points.log', args.capture.name, args.master.read_bytes())))
