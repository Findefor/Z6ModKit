"""Audit one stock CFG comparison and replay it on private copies, outside QEMU."""
import argparse
from collections import defaultdict, deque
from hashlib import sha256
import json
from pathlib import Path
from typing import NamedTuple

import capstone
from unicorn import (Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_MODE_THUMB,
                     UC_PROT_EXEC, UC_PROT_READ)
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)

from analyze_frame_producer import BASE, BUILDS
from check_nikon_producer import require

LENGTH = 0x2f90
REGS = (*range(UC_ARM_REG_R0, UC_ARM_REG_R0+13), UC_ARM_REG_SP, UC_ARM_REG_LR)


class Sites(NamedTuple):
    dispatcher: int
    partial: int
    compare: int
    entry: int
    component: int
    detail: int
    format: int
    service: int
    check: int

    @property
    def snapshots(self):
        return self.partial, self.partial+4, self.compare, self.compare+4

    @property
    def exits(self):
        return self.compare+0x48, self.compare+0x62  # rebuild, continue


SITES = {
    'C1.70': Sites(0xc1868a70, 0x103225f0, 0x10322664, 0x103220a6, 0x103162de,
                   0x10319536, 0x103277bc, 0x103157fe, 0x10303be8),
    'C1.62': Sites(0xc18685f0, 0x10321c7c, 0x10321cf0, 0x10321732, 0x1031596a,
                   0x10318bc2, 0x10326e48, 0x10314e8a, 0x103033b0),
}


class Snapshot(NamedTuple):
    old: int
    new: int
    d: bytes
    prior: bytes
    candidate: bytes


class Row(NamedTuple):
    line: int
    pc: int
    regs: tuple
    snap: Snapshot = None
    case_line: int = 0


def number(data):
    return int.from_bytes(data, 'little')


def decode_snapshot(terms, row, s):
    require(len(terms) == 7 and int(terms[1], 16) == row.pc, 'unbound CF36')
    old, new = (int(t, 16) for t in terms[2:4])
    d, prior, candidate = map(bytes.fromhex, terms[4:])
    require(len(d) == 0x17c and len(prior) == len(candidate) == LENGTH, 'short snapshot')
    require(0xc0000000 <= min(old, new) and max(old, new)+LENGTH <= 0xd0000000
            and abs(old-new) >= LENGTH, 'aliased or invalid CFG')
    require(number(d[0x88:0x8c]) == old and new == row.regs[7]
            and row.regs[5] == s.dispatcher and row.regs[4] == s.dispatcher+0x80,
            'foreign CFG or dispatcher')
    if row.pc in (s.partial, s.compare):
        require(row.regs[:2] == (old, new), 'wrong call arguments')
    return Snapshot(old, new, d, prior, candidate)


def calls(lines, s):
    """CPU0, from the first BL through a caller exit. Never join consecutive calls."""
    group = []
    case_line = 0
    it = enumerate(lines, 1)
    for line, text in it:
        if text.startswith('Case: '):
            require(not group, 'guest boundary inside call')
            case_line = line
        if not text.startswith('DC36 '):
            require(not text.startswith('CF36 '), 'orphan CF36')
            continue
        pc, cpu, *words = (int(x, 16) for x in text.split()[1:])
        require(len(words) == 40, 'incomplete DC36')
        if cpu:
            continue
        if not group and pc != s.partial:
            # The other BL (103225A6 / 10321C32) has no partial transfer.
            alternate = pc == s.entry and words[14] == s.partial-0x45
            require(pc not in s.snapshots and (pc != s.entry or alternate), 'missing initial call')
            continue
        row = Row(line, pc, tuple(words[:15]), case_line=case_line)
        if pc in s.snapshots:
            terms = next(it, (None, ''))[1].split()
            require(terms and terms[0] == 'CF36', 'missing CF36')
            row = row._replace(snap=decode_snapshot(terms, row, s))
        group.append(row)
        if pc in s.exits:
            yield group
            group = []
    require(not group, 'unfinished comparison')


def bind(rows, s):
    samples = [r for r in rows if r.snap]
    require(tuple(r.pc for r in samples) == s.snapshots, 'skipped or repeated snapshot')
    before, after, call, ret = samples
    require(all((r.snap.old, r.snap.new, r.regs[13]) ==
                (before.snap.old, before.snap.new, before.regs[13]) for r in samples)
            and rows[-1].regs[7] == before.snap.new and rows[-1].regs[13] == before.regs[13],
            'CFG or stack changed owners')
    start = rows.index(call)+1
    end = rows.index(ret)
    require(start < end and rows[start].pc == s.entry and
            rows[start].regs[14] == ret.pc+1 and rows[start].regs[:14] == call.regs[:14]
            and ret.regs[0] in (0, 1), 'missing or foreign compare call')
    return samples, rows[start:end]


def diff(a, b):
    return [i for i, (x, y) in enumerate(zip(a, b)) if x != y]


def instruction(thumb, image, pc):
    return next(thumb.disasm(image[pc-BASE:pc-BASE+4], pc, count=1))


def static_check(image, build):
    require(sha256(image).hexdigest() == BUILDS[build][0], 'unexpected master')
    s = SITES[build]
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)
    for pc, dest in ((s.partial-0x4a, s.entry), (s.partial, s.entry+0x1b0), (s.compare, s.entry),
                     (s.entry+0x58, s.component), (s.entry+0x86, s.component-0x52),
                     (s.entry+0xca, s.detail), (s.entry+0xe8, s.detail),
                     (s.entry+0x2a8, s.format), (s.compare+12, s.service),
                     (s.service+0x26, s.check)):
        op = instruction(md, image, pc)
        require(op.mnemonic == 'bl' and int(op.op_str[1:], 0) == dest, 'different BL '+hex(pc))
    literals = s.partial-0x3c-BASE
    require([number(image[literals+i:literals+i+4]) for i in (0, 4)]
            == [s.dispatcher, s.dispatcher+0x100], 'wrong globals')
    return s


def replay(image, s, snap, entry, *, stop=None):
    """No stubs. Map only ROM, dispatcher bytes, two input copies and an empty stack."""
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    rom_size = (len(image)+4095) & ~4095
    cpu.mem_map(BASE, rom_size)
    cpu.mem_write(BASE, image)
    cpu.mem_protect(BASE, rom_size, UC_PROT_READ | UC_PROT_EXEC)
    if stop is None:
        require(entry.pc == s.entry, 'wrong comparator entry')
        stop = s.compare+4
    require(entry.regs[14] == stop+1, 'wrong Thumb link')
    sp = entry.regs[13]
    inputs = ((snap.old, snap.prior, 'old'), (snap.new, snap.candidate, 'new'),
              (s.dispatcher, snap.d, 'D'), (sp-128, bytes(128), 'stack'))
    pages = set()
    for addr, data, name in inputs:
        for page in range(addr & ~4095, addr+len(data), 4096):
            if page not in pages:
                cpu.mem_map(page, 4096)
                pages.add(page)
        cpu.mem_write(addr, data)
    for reg, value in zip(REGS, entry.regs):
        cpu.reg_write(reg, value)
    trace, reads = [], []

    def step(uc, pc, size, unused):
        trace.append((pc, tuple(uc.reg_read_batch(REGS))))

    def read(uc, access, addr, size, value, unused):
        if BASE <= addr < BASE+len(image):
            return
        for start, data, name in inputs:
            if start <= addr and addr+size <= start+len(data):
                if name != 'stack':
                    reads.append((trace[-1][0], name, addr-start, size, number(uc.mem_read(addr, size))))
                return
        raise ValueError('unsampled memory '+hex(addr))

    cpu.hook_add(UC_HOOK_CODE, step)
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.emu_start(entry.pc | 1, stop, count=512)
    require(cpu.reg_read(UC_ARM_REG_PC) == stop and cpu.reg_read(UC_ARM_REG_SP) == sp,
            'did not return to caller')
    return trace, reads, cpu.reg_read(UC_ARM_REG_R0), bytes(cpu.mem_read(snap.new, LENGTH))


def predicates(image, trace, reads, ret):
    """Emit both operands (including narrowing), branch outcome and actual successor."""
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)
    # The detail helper runs twice at identical PCs with different bases.
    loads = defaultdict(deque)
    for pc, name, offset, size, value in reads:
        loads[pc].append((name, offset, size, value))
    origins, result = {}, []
    comparison = None
    for (pc, regs), (succ, following) in zip(trace, trace[1:]+[(ret, ())]):
        op = instruction(md, image, pc)
        code, args = op.mnemonic.removesuffix('.w'), op.op_str.split(', ')

        def operand(arg):
            if arg.startswith('#'):
                return (arg, 32, int(arg[1:], 0))
            value = regs[int(arg[1:])]
            source, width = origins.get(arg, (arg, 32))
            return source, width, value

        if pc in loads:
            name, offset, size, value = loads[pc].popleft()
            require(following[int(args[0][1:])] == value, 'different load result')
            origins[args[0]] = (f'{name}+{offset:x}', 8*size)
        elif code in ('mov', 'movs', 'movw', 'add', 'adds', 'ldr', 'sub', 'subs'):
            origins.pop(args[0], None)
        if code == 'cmp':
            comparison = (pc, operand(args[0]), operand(args[1]), None)
        elif code == 'lsls' and args[2] == '#0x1d':
            comparison = (pc, operand(args[1]), operand('#0'), 4)
        elif code in ('cbz', 'cbnz'):
            comparison = (pc, operand(args[0]), operand('#0'), None)
        if code in ('cbz', 'cbnz', 'beq', 'bne', 'bpl', 'bge', 'bhs'):
            test, a, b, mask = comparison
            width = min(a[1], b[1])
            target = int(args[-1][1:], 0)
            require(succ in (pc+op.size, target), 'unobserved branch destination')
            result.append(dict(test=hex(test), branch=hex(pc), op=code, bits=width,
                               mask=hex(mask or (1 << width)-1), left=[a[0], a[2]],
                               right=[b[0], b[2]], taken=succ == target, next=hex(succ)))
            comparison = None
    require(not any(loads.values()), 'unbound read')
    return result


def caller(rows, s, ret):
    """Distinguish a changed mode after zero from a positive service after one."""
    sites = {r.pc: r for r in rows[rows.index(ret):]}
    pc = s.compare
    if ret.regs[0] == 0:
        require(all(pc+i in sites for i in (0x34, 0x36, 0x3a, 0x3c, 0x3e))
                and pc+0x10 not in sites, 'missing normal selector or mixed caller')
        selected = sites[pc+0x3a].regs[0]
        changed = sites[pc+0x3c].regs[1] != selected
        require(changed == (pc+0x42 in sites), 'unbound selector write')
        return dict(selector=selected, changed=changed)
    require(all(i in sites for i in (pc+6, pc+10, pc+12, s.service, s.service+0x12,
                                     s.service+0x4c, pc+0x10)) and pc+0x36 not in sites,
            'missing service or mixed caller')
    kind = sites[s.service+0x12].regs[0]
    accepted = sites[pc+0x10].regs[0]
    require(sites[s.service].regs[0] == ret.snap.new and
            sites[s.service+0x4c].regs[0] == accepted and
            (kind == 7 or s.service+0x2a in sites and sites[s.service+0x2a].regs[0] == accepted),
            'foreign CFG or service return')
    if accepted:
        require(all(pc+i in sites for i in (0x12, 0x14, 0x16, 0x1c, 0x1e, 0x20)),
                'missing rebuild branch')
    else:
        require(pc+0x22 in sites, 'missing service rejection')
    return dict(kind=kind, accepted=accepted, changed=bool(accepted))


def outline(rows, s):
    (pre, post, cmp, ret), body = bind(rows, s)
    variants = [r for r in rows if r.pc == s.compare+0x10]
    require(len(variants) == ret.regs[0], 'unexpected service path')
    block = cmp.snap
    changed = diff(block.prior, block.candidate)
    return dict(line=pre.line, old=hex(pre.snap.old), new=hex(pre.snap.new),
                changed={hex(i): [block.prior[i], block.candidate[i]] for i in changed},
                external={hex(i): block.d[i] for i in (0x12, 0x1c, 0x29, 0x2f, 0x30)},
                mode=pre.snap.d[3], phase=pre.snap.d[0x12], partial=post.regs[0],
                result=ret.regs[0], service=variants[0].regs[0] if variants else None,
                exit=hex(rows[-1].pc), count=len(body),
                set_at=[hex(r.pc) for r in body if r.pc-s.entry in
                        (0x4e, 0x5e, 0x78, 0x8c, 0x9a, 0xfc, 0x116, 0x13a,
                         0x148, 0x156, 0x164, 0x16e, 0x194)])


def replace_byte(data, offset, value):
    require(0 <= offset < len(data) and 0 <= value <= 255, 'invalid byte')
    return data[:offset]+bytes([value])+data[offset+1:]


def factors(image, s, snap, entry, trace, reads, result):
    """Match one observed byte or introduce it on an equal pair; never in a guest."""
    def run(candidate):
        path, _, verdict, _ = replay(image, s, snap._replace(candidate=candidate), entry)
        return verdict, path

    touched = {i for _, name, start, size, _ in reads if name != 'D'
               for i in range(start, start+size)}
    unused = LENGTH-1
    require(unused not in touched, 'control field used')
    negative, path = run(replace_byte(snap.candidate, unused, snap.candidate[unused] ^ 1))
    require(path == trace and negative == result, 'unread control changed execution')
    equal, _ = run(snap.prior)
    trials = {}
    for i in diff(snap.prior, snap.candidate):
        if i not in touched:
            continue
        prior, new = snap.prior[i], snap.candidate[i]
        matched, _ = run(replace_byte(snap.candidate, i, prior))
        introduced, _ = run(replace_byte(snap.prior, i, new))
        trials[hex(i)] = dict(old=prior, new=new, matched=matched, introduced=introduced)
    d4 = {str(b): run(replace_byte(snap.candidate, 0xd4, b))[0] for b in (4, 6)}
    return dict(observed=result, unused=negative, equal=equal, trials=trials, d4=d4)


def audit(rows, s, image):
    samples, body = bind(rows, s)
    pre, post, call, ret = samples
    result = outline(rows, s)
    snap = call.snap
    trace, reads, value, candidate = replay(image, s, snap, body[0])
    require(trace == [(r.pc, r.regs) for r in body], 'guest and isolated CPU paths differ')
    require(value == ret.regs[0] and ret.snap.candidate == candidate and
            ret.snap.prior == snap.prior, 'guest return or CFG write differs')
    route = caller(rows, s, ret)
    require(route['changed'] == (rows[-1].pc == s.exits[0]), 'incorrect caller exit')
    result.update(route=route, factors=factors(image, s, snap, body[0], trace, reads, value),
                  predicates=predicates(image, trace, reads, ret.pc), reads=reads,
                  snapshots=[dict(pc=hex(r.pc), hashes=[sha256(b).hexdigest() for b in r.snap[2:]],
                                  differences=diff(r.snap.prior, r.snap.candidate)) for r in samples],
                  prior_changes=diff(pre.snap.prior, post.snap.prior),
                  new_changes=diff(pre.snap.candidate, post.snap.candidate),
                  pending=[number(pre.snap.d[i:i+4]) for i in (0x8c, 0x90)])
    return result


def preview(rows, s, data, rebuild):
    """The two format-equal preview arms: no partial writes or reverse transfer."""
    samples, _ = bind(rows, s)
    pre, post, call, _ = samples
    p = pre.snap
    require(all(r.snap[3:] == p[3:] for r in samples)
            and all(b[0] == 1 and number(b[0xac:0xb0]) == 5 and
                    number(b[0x46c:0x470]) == 0x10000 for b in p[3:])
            and data['pending'] == [0, 0] and data['mode'] == 21 and data['phase'] == 0
            and p.prior[0xd4] == 4 and p.candidate[0xd4] == (6 if rebuild else 4),
            'different preview inputs')
    pcs = {r.pc: r.regs for r in rows[:rows.index(call)]}
    require(post.regs[0] == 0 and pcs.get(s.format, ())[:2] == (p.old, p.new)
            and pcs[s.entry+0x2ac][0] == 0 and s.entry+0x1e6 not in pcs
            and s.compare-8 in pcs and s.compare-12 not in pcs and s.compare-30 not in pcs,
            'partial transfer or full restore')
    require(data['result'] == rebuild and data['factors']['d4'] == {'4': 0, '6': 1}
            and data['factors']['equal'] == 0 and data['factors']['trials'] ==
            ({'0xd4': dict(old=4, new=6, matched=0, introduced=1)} if rebuild else {}),
            'not a single D4 decision')
    require(data['route'] == (dict(kind=4, accepted=1, changed=True) if rebuild else
                              dict(selector=21, changed=False)), 'unexpected caller decision')
    if rebuild:
        check = [r for r in rows if r.pc == s.check+12]
        require(len(check) == 1 and check[0].regs[:2] == (4, 4)
                and check[0].regs[14] == s.service+0x2b, 'different service comparison')


def transferred(prior, new):
    """C1.62, 10321912..103219C6: adjacent stores coalesced, end exclusive."""
    require(len(prior) == len(new) == LENGTH, 'short transfer')
    merged = bytearray(prior)
    for start, end in ((0x40, 0x41), (0xac, 0xb0), (0xb4, 0x109), (0x10c, 0x124),
                       (0x12c, 0x138), (0x144, 0x3fc), (0x408, 0x468), (0x4e2, 0x4e3)):
        merged[start:end] = new[start:end]
    return bytes(merged)


def recording(rows, s, image, data, rebuild, first=False):
    """C1.62 recording pair. Check transfers before testing the effective inputs."""
    require(s == SITES['C1.62'] and data['phase'] == 3 and data['mode'] == 21
            and data['pending'] == [0, 0], 'not the recording pair')
    (pre, post, compare, ret), _ = bind(rows, s)
    p, q, effective = pre.snap, post.snap, ret.snap
    lane = 1 if rebuild else 5
    require(not (first and rebuild) and p.prior[0xd4] == (4 if first else 6)
            and p.candidate[0xd4] == 6 and p.prior[0x50b:0x50e] == bytes([128]*3)
            and p.candidate[0x50b:0x50e] == bytes([140, 136, 132])
            and p.d[0x29] == p.d[0x14] == p.d[0xd] == 0, 'different pre-merge inputs')
    require(p.candidate == q.candidate and q.prior == effective.prior and
            compare.snap[3:] == effective[3:] and post.regs[0] == 1
            and number(p.prior[0xac:0xb0]) == 5 and number(p.candidate[0xac:0xb0]) == lane
            and q.prior == transferred(p.prior, p.candidate)
            and number(p.candidate[0x46c:0x470]) == 1
            and all(number(b[0x46c:0x470]) == 0x10000 for b in (p.prior, q.prior))
            and effective.candidate ==
            q.prior[:0x2be4]+q.candidate[0x2be4:0x2bec]+q.prior[0x2bec:],
            'unexpected partial or reverse transfer')
    path = {r.pc: r.regs for r in rows[:rows.index(compare)]}
    require(path[0x10315990][3:5] == (128, 140) and 0x103159b4 in path
            and path[0x10326ea6][0] == path[0x103219de][0] == 1
            and (0x10326ee4 in path) == rebuild and path[0x103219e6][0] == 0
            and path[0x103219f8][0] == 0 and path[0x10321a00][0] == 3
            and 0x10321910 in path, 'not the phase-three merge')
    require(path[0x10321918][0] == lane and path[0x10321918][4:6] == (p.new, p.old)
            and path[0x10321932][:3] == (p.old+0xd4, p.new+0xd4, 0x20)
            and path[0x10321cdc][1] == 0 and 0x10321cd2 not in path
            and path[0x10321ce4][:2] == path[0x10305f36][:2] == (p.old, p.new)
            and path[0x10305f36][14] == 0x10321ce9, 'wrong transfer sites or arguments')
    require(data['result'] == 0 and data['factors']['d4'] == {'4': 1, '6': 0}
            and data['route'] == dict(selector=10 if rebuild else 21, changed=rebuild),
            'different REC path')

    def test(start, end, snap):
        first, last = ([r for r in rows if r.pc == pc] for pc in (start, end))
        require(len(first) == len(last) == 1, 'missing or repeated helper')
        begin, finish = rows.index(first[0]), rows.index(last[0])
        entry = first[0]
        observed = [(r.pc, r.regs) for r in rows[begin:finish]]
        is_format = start == s.format
        require(entry.regs[:2] == (p.old, p.new) if is_format else entry.regs[0] == p.new,
                'wrong helper arguments')
        report = {}
        for offset in (None, 0xac, 0xd4, LENGTH-1):
            cfg = snap.candidate
            if offset is not None:
                cfg = replace_byte(cfg, offset, cfg[offset] ^ (4 if offset == 0xac else 2))
            trace, reads, result, _ = replay(image, s, snap._replace(candidate=cfg), entry, stop=end)
            if offset is None:
                # The guest watches the selector only up to the tail branch to 10314F0A.
                actual = trace if is_format else [r for r in trace if 0x103150b8 <= r[0] < 0x10315354]
                require(actual == observed and last[0].regs[0] == result,
                        'different helper path or result')
                baseline = trace
            elif offset != 0xac:
                require(baseline == trace and all(not (a <= offset < a+n)
                        for _, name, a, n, _ in reads if name == 'new'), 'unexpected field use')
            report['observed' if offset is None else hex(offset)] = result
        if is_format:
            for label, offsets in (('match_first', (0x50b,)), ('match_three', (0x50b, 0x50c, 0x50d)),
                                   ('match_all', (0x50b, 0x50c, 0x50d, 0xac))):
                cfg = snap.candidate
                for i in offsets:
                    cfg = replace_byte(cfg, i, snap.prior[i])
                report[label] = replay(image, s, snap._replace(candidate=cfg), entry, stop=end)[2]
            for i in (0x50b, 0x50c, 0x50d):
                cfg = replace_byte(snap.prior, i, snap.candidate[i])
                report[hex(i)] = replay(image, s, snap._replace(candidate=cfg), entry, stop=end)[2]
        return report

    fmt = test(s.format, 0x103219de, p)
    mode = test(0x103150b8, 0x10321d2a, effective)
    require(fmt['observed'] == fmt['0xac'] == fmt['match_first'] == 1
            and all(fmt[hex(i)] == 1 for i in (0x50b, 0x50c, 0x50d))
            and fmt['match_three'] == int(rebuild) and fmt['match_all'] == 0
            and mode['0xac'] == (21 if rebuild else 10), 'different format or AC effect')
    return dict(format=fmt, selector=mode)


def control(image, s):
    """Synthetic matching video inputs, plus D4 alone and one unread byte."""
    old, new = 0xc3000000, 0xc3003000
    d = bytearray(0x17c)
    d[3:5] = bytes([21, 21])
    d[0x88:0x8c] = old.to_bytes(4, 'little')
    cfg = bytearray(LENGTH)
    cfg[0], cfg[0xac], cfg[0xd4], cfg[0x46e] = 1, 5, 4, 1
    cfg[0x4d4:0x4d9] = bytes([4, 1, 4, 4, 1])
    entry = Row(0, s.entry, (old, new, *([0]*11), 0xc4000000, s.compare+5))
    snap = Snapshot(old, new, bytes(d), bytes(cfg), replace_byte(bytes(cfg), 0xd4, 6))
    trace, reads, result, _ = replay(image, s, snap, entry)
    report = factors(image, s, snap, entry, trace, reads, result)
    require(report['observed'] == 1 and report['d4'] == {'4': 0, '6': 1}
            and report['equal'] == 0, 'D4 control failed')
    return report


def check_successor(previous, current, s, record):
    """Match the post-call history bytes, even when the candidate address is recycled."""
    first, second = previous[0], current[0]
    prior = bind(previous, s)[0][-1].snap
    require(first.case_line == second.case_line and first.regs[13] == second.regs[13]
            and prior.old == second.snap.old and prior.prior == second.snap.prior,
            'different history, stack or guest')
    if not record:
        prefixes = []
        for group in (previous, current):
            entry = bind(group, s)[1][0]
            prefixes.append([r.pc for r in group if r.line < entry.line])
        require(prefixes[0] == prefixes[1], 'different preview partial path')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=SITES)
    parser.add_argument('master', type=Path)
    parser.add_argument('log', type=Path, nargs='?', help='omit for isolated synthetic controls')
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument('--record', action='store_true', help='C1.62 first post-clear and last two REC calls')
    scope.add_argument('--preview-pair', action='store_true',
                        help='require two adjacent matched calls, continue then rebuild')
    parser.add_argument('--line', type=int, action='append', help='first BL line; omit to list calls')
    args = parser.parse_args()
    image = args.master.read_bytes()
    s = static_check(image, args.build)
    paired = args.preview_pair or args.record
    if not args.log:
        require(not args.line and not paired, 'log required')
        print(json.dumps(control(image, s)))
        return
    if paired:
        require(args.line and len(args.line) == (3 if args.record else 2), 'wrong BL line count')
    found = []
    pair = []
    with args.log.open() as stream:
        for rows in calls(stream, s):
            if paired and len(pair) == len(args.line)-1:
                require(rows[0].line == args.line[-1], 'not adjacent comparisons')
            if args.line and rows[0].line not in args.line:
                continue
            data = audit(rows, s, image) if args.line else outline(rows, s)
            if paired:
                if args.record:
                    data['record'] = recording(rows, s, image, data, len(found) == 2, first=not found)
                else:
                    preview(rows, s, data, bool(found))
                if pair:
                    check_successor(pair[-1], rows, s, args.record)
                pair.append(rows)
            print(json.dumps(data))
            found.append(rows[0].line)
    require(found and (not args.line or sorted(args.line) == found), 'missing requested call')


if __name__ == '__main__':
    main()
