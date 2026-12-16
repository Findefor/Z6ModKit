"""Validate the original +2D4 byte transition and its later lookup in the same guest."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct

import check_w8_selector_input as previous
from run_w8_input_predicate import sites

TRACE = Path(__file__).resolve().parents[1] / 'docs/experiments/avc-w8-input-predicate.json'
CASES = ('record', 'confirm')


def inspect_master(path, build):
    """Reuse the previous per-build property/lookup audit and check its upstream writer."""
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB
    target = previous.inspect_master(path, build)
    image = path.read_bytes()
    if sha256(image).hexdigest() != previous.MASTERS[build]:
        raise ValueError('wrong stock master')
    cs = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    s = sites(build)
    base = previous.BASE
    crt, obj = previous.MAP[build][-2:]

    def ins(pc, mnemonic, operands):
        op = next(cs.disasm(image[pc-base:pc-base+4], pc))
        assert (op.mnemonic, op.op_str) == (mnemonic, operands), (build, hex(pc))

    def word(offset):
        return struct.unpack_from('<I', image, offset)[0]

    phase, init, setter = s['phase'], s['init'], s['setter']
    arm = Cs(CS_ARCH_ARM, CS_MODE_ARM)
    copy = next(arm.disasm(image[0x1002be98-base:0x1002be9c-base], 0x1002be98))
    assert copy.mnemonic == 'stm' and copy.op_str.startswith('r1, {r3, r4, r5, r6, r7, r8}')
    ins(0x10200cc8, 'blx', 'r1')
    ins(0x102019ea, 'ldr', 'r1, [r0]')
    ins(0x102019ee, 'blx', 'r1')
    ins(0x102019d8, 'ldr', 'r0, [pc, #0xa4]')
    assert word(word(0x10201a80-base)+4-base) == s['loop']+1
    for route, n in ((s['route2'], 2), (s['route3'], 3)):
        ins(route-12, 'bl', '#0x102019d8')
        ins(route-8, 'ldr', 'r1, [r0, #4]')
        ins(route-6, 'movs', f'r0, #{n}')
        ins(route, 'bx', 'r1')
    ins(0x10201a14, 'ldr', 'r6, [pc, #0x6c]')
    dispatch = word(0x10201a84-base)
    assert dispatch == (0xc185e058 if build == 'C1.70' else 0xc185dbe4)
    assert word(crt+dispatch-0xc1800000+20*4) == phase-0x62+1
    ins(0x10201a18, 'mov', 'r5, r0')
    ins(0x10201a1a, 'ldr.w', 'r0, [r6, r4, lsl #2]')
    ins(0x10201a1e, 'blx', 'r0')
    ins(0x10201a20, 'ldr', 'r1, [r0, #4]')
    ins(0x10201a22, 'mov', 'r0, r5')
    ins(0x10201a24, 'blx', 'r1')
    ins(0x10201a28, 'cmp', 'r4, #0x1b')
    ins(0x10201a2a, 'blo', '#0x10201a1a')
    ins(phase-0x62, 'ldr', 'r0, [pc, #0xbc]')
    assert word(phase-0x62+4+0xbc-base) == 0xc1807f98
    assert word(crt+0x7f98) == s['earlier']+1
    assert word(crt+0x7f9c) == phase+1
    ins(phase, 'uxtb', 'r0, r0')
    ins(phase+2, 'cmp', 'r0, #1')
    ins(phase+4, 'push', '{r4, lr}')
    ins(phase+6, 'beq', f"#{s['leave']:#x}")
    ins(phase+8, 'cmp', 'r0, #2')
    ins(phase+10, 'bne', f"#{s['leave']:#x}")
    ins(phase+0x1c, 'bl', f'#{init:#x}')
    ins(s['leave'], 'movs', 'r0, #1')
    ins(init, 'push', '{r3, r4, r5, r6, r7, lr}')
    ins(init+12, 'ldr', 'r5, [pc, #0x18c]')
    holder = word(((init+16) & ~3)+0x18c-base)
    assert holder+0x1c == 0xc1808084
    assert word(crt+holder+0x1c-0xc1800000) == obj == target-0x2d4
    ins(s['constant']-2, 'movs', 'r7, #2')
    ins(s['constant'], 'strb.w', 'r7, [sp]')
    ins(s['store']-2, 'ldr', 'r0, [r5, #0x1c]')
    ins(s['store'], 'strb.w', 'r7, [r0, #0x2d4]')
    ins(setter-2, 'ldr', 'r5, [r3, #0x1c]')
    ins(setter, 'strb.w', 'r0, [r5, #0x2d4]')
    ins(setter+0x52, 'cmp', 'r0, #1')
    ins(setter+0x54, 'beq', f'#{setter+0x5e:#x}')
    ins(setter+0x56, 'movs', 'r0, #0')
    ins(setter+0x5c, 'b', f'#{setter+0x86:#x}')
    ins(setter+0x84, 'movs', 'r0, #1')
    ins(setter+0x86, 'bl', f'#{setter-16:#x}')
    return target


def validate(case, record):
    """Require the original order, including the other pass and all later lookups."""
    build, keys = previous.CASES[case]
    assert case in CASES and (record['build'], record['keys']) == (build, keys)
    rows = record['events']
    s = sites(build)
    obj = previous.MAP[build][-1]
    dispatch = 0xc185e058 if build == 'C1.70' else 0xc185dbe4
    phase, nested = s['phase']+1, s['phase']+0x21
    cursor = 0

    def take(*group):
        nonlocal cursor
        assert rows[cursor:cursor+len(group)] == list(group), (case, cursor, group[0][0])
        cursor += len(group)

    take(['slot', 0x1002be9c, phase])
    for n, before in ((2, 0), (3, 2)):
        take(['earlier', n, 0x102019f1, s['earlier']+1, before],
             [f'route{n}', n, s['loop']+1, 0x10200ccb],
             ['loop', n, s['loop']+1, 0x10200ccb],
             ['slot', 0x10201a22, phase],
             ['phase', n, 0x10201a27, phase, before, 20, n, dispatch, phase-0x62])
        if n == 2:
            take(['init', nested, obj, 0], ['constant', 2, 0xc1808068, nested],
                 ['store', 2, obj, obj, 0, nested], ['changed', s['store']+4, obj, 2, 2])
        take(['leave', 0x10201a27, 2])
    take(['rule', [0, 1, 0, 1, 0, 0], 2])
    for i in range(4):
        if i == 3:
            take(['start', 1], ['stop', 0])
        assert cursor < len(rows) and rows[cursor][0] == 'build' and len(rows[cursor]) == 4
        p = rows[cursor][2]
        assert isinstance(p, int) and 0xc0000000 <= p < 0xd0000000 and p % 4 == 0
        mode = int(i > 0)
        take(['build', previous.sites(build)['dispatch']+0x23, p, 2],
             ['lookup', 3, p], ['key', mode, mode])
        if mode:
            take(['source', obj, obj, 2, s['fetch']+1], ['ready', 2], ['fetch', 0], ['table', 0])
        take(['decision', 0, p], ['stored', p, 1], ['check_gate', p, 0x40000113, 1, 1])
    assert cursor == len(rows), (case, 'extra events')
    return {tag: sum(row[0] == tag for row in rows) for tag in ('phase', 'changed', 'setter', 'source')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path)
    parser.add_argument('--master-170', type=Path)
    parser.add_argument('--master-162', type=Path)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    if not __debug__ or bool(args.master_170) != bool(args.master_162):
        parser.error('enable assertions; supply both masters or neither')
    if args.master_170:
        for path, build in ((args.master_170, 'C1.70'), (args.master_162, 'C1.62')):
            addr = inspect_master(path, build)
            if not args.json:
                print(build, f'checked producer and lookup at {addr:08X}')
    report = ({k: previous.capture(args.root, k) for k in CASES} if args.root
              else json.loads(TRACE.read_text()))
    assert set(report) == set(CASES)
    for case, record in report.items():
        summary = validate(case, record)
        if not args.json:
            print(record['build'], case, summary)
    if args.json:
        print(json.dumps(report, separators=(',', ':')))
    elif args.root:
        assert report == json.loads(TRACE.read_text()), 'replay changed: inspect --json'


if __name__ == '__main__':
    main()
