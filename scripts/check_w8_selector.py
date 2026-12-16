"""Public rule witnesses; optionally verify both stock masters and fresh private guests."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import struct

from run_w8_full_movie import MASTERS, PIN, PROFILE_CASES, RECORD

TRACE = Path(__file__).resolve().parents[1] / 'docs/experiments/avc-w8-selector.json'
KEYS = [0x1b0c, 0x126e, 0x1688, 0x40000113, 0x40000134, 0x40000137]
BASE = 0x10020000
# Independent addresses per master; C1.62 confirms the decisive pair.
LAYOUT = {
    'C1.70': (0x11906fa0, 0x119009e4, 0x1033a8b6, 0x1034162a, 0x10327c98,
              0x1035333c, 0x102cacf0, 0x11917284, 0x1190b944, 0xc23c42bc,
              [0xc253e23c, 0xc25730e8, 0xc253daa8, 0xc23c8b6c, 0xc23c8bf0, 0xc23c8bfc]),
    'C1.62': (0x118ee6e8, 0x118e812c, 0x10339f42, 0x10340cb6, 0x10327324,
              0x10352404, 0x102ca93c, 0x118fe940, 0x118f3020, 0xc23c161c,
              [0xc253b594, 0xc257043c, 0xc253ae00, 0xc23c5ecc, 0xc23c5f50, 0xc23c5f5c]),
}


def inspect_master(path, build):
    """Check registration, pointer sources and Thumb calls. Never execute the image."""
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
    image = path.read_bytes()
    if sha256(image).hexdigest() != MASTERS[build]:
        raise ValueError('wrong stock master: ' + build)
    cs = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

    def words(addr, count=1):
        return struct.unpack_from('<' + 'I'*count, image, addr-BASE)

    def instruction(addr, op, args):
        ins = next(cs.disasm(image[addr-BASE:addr-BASE+4], addr))
        assert (ins.mnemonic, ins.op_str) == (op, args), hex(addr)

    descriptor, vector, cb, helper, collector, fill, ext, pages, descs, packet, cells = LAYOUT[build]
    key, _, arglist, _, callback, secondary = words(descriptor, 6)
    assert (key, callback, secondary) == (0x126e, cb+1, cb+0x67)
    assert words(arglist, 2) == (6, vector) and list(words(vector, 6)) == KEYS
    assert words(fill+0x438)[0] - 0x1f4 == packet
    instruction(fill+0xc4, 'bl', f'#{ext+0x5e:#x}')
    instruction(fill+0xe6, 'bl', '#0x10100490')
    instruction(fill+0x12c, 'blx', 'r4')
    instruction(fill+0x142, 'blx', 'r4')
    instruction(ext+0x80, 'ldr', 'r1, [r0]')
    instruction(ext+0x82, 'str.w', 'r1, [r8, r4, lsl #2]')
    instruction(cb+0x20, 'bl', f'#{helper:#x}')
    instruction(cb+0x50, 'bl', f'#{collector:#x}')
    init, gate, setter, source = ((0x1035c128, 0x10356512, 0x1026c828, 0x106bf3aa)
                                  if build == 'C1.70' else
                                  (0x1035b1d4, 0x103555d6, 0x1026c6ec, 0x106c20c6))
    instruction(init, 'cmp', 'r0, #2')
    instruction(init+2, 'beq', f'#{init+26:#x}')
    assert words(init+0x3ec) == (KEYS[3],)
    instruction(init+6, 'movs', 'r1, #1')
    instruction(init+8, 'bl', f'#{setter:#x}')
    instruction(gate-6, 'ldrb.w', 'r1, [r5, #0x44]')
    instruction(gate+2, 'beq', f'#{gate+22:#x}')
    instruction(gate+8, 'bl', f'#{setter:#x}')
    instruction(source+14, 'strb.w', 'r7, [r4, #0x44]')
    instruction(source+20, 'strb.w', 'r5, [r4, #0x44]')
    actual = []
    for key in KEYS[:3]:
        base, count = struct.unpack_from('<HH', image, pages-BASE + (key >> 8)*28 + 12)
        assert (key & 255) < count
        kind, width, address = words(descs + (base+(key & 255))*16, 3)
        assert (kind, width) == (7, 4)
        actual.append(address)
    bank, = words(ext+0x148)
    assert actual + [bank+4*(k & 255) for k in KEYS[3:]] == cells
    return [sha256(image[addr-BASE:addr-BASE+n]).hexdigest()
            for addr, n in ((cb, 0x5e), (helper, 8), (ext, 0x8e))]


def reduce_trace(events, build):
    """Keep ordered rule evidence; aggregate only reads for other descriptors."""
    _, vector, _, _, _, fill, ext, _, _, _, cells = LAYOUT[build]
    reduced, other_reads = [], 0
    for row in events:
        if row[:2] == ['gate', ext+0x82] and row[4] != vector+12:
            assert row[2:4] == [cells[3], 1] and row[6] == fill+0xc9
            other_reads += 1
        else:
            reduced.append(row)
    return dict(other_reads=other_reads, events=reduced)


def validate(case, build, record):
    """Reject missing, duplicated, reordered or mismatched calls, even if the answer is zero."""
    events = record['events']
    request = PROFILE_CASES[case]
    descriptor, vector, _, _, _, fill, ext, _, _, packet, cells = LAYOUT[build]
    load_pc, caller, relay = ((0x1035d20c, 0x106bf573, 0x106bf309) if build == 'C1.70'
                              else (0x1035c2b4, 0x106c228f, 0x106c2025))
    initial = [0, request, 0, 0, 0, 0]
    gated = [0, request, 0, 1, 0, 0]
    live = [1, *gated[1:]]
    boot = ([['request', load_pc, initial]] if request else []) + [
        ['startup', 0, 0, 0, 0],
        ['init', 0, 0, initial], ['set_gate', KEYS[3], 1], ['gate', ext+0xb2, gated],
        ['worklist', 0, 27, []], ['mode', 0, 0],
        ['init', 1, 1, gated], ['set_gate', KEYS[3], 1], ['gate', ext+0xb2, gated],
        ['worklist', 1, 515, [40]],
        ['gate', ext+0x82, cells[3], 1, vector+12, packet+12, fill+0xc9],
        ['before', descriptor, packet, fill+0x12f, 1, gated, gated, [512, 30]],
        ['rule', descriptor, packet, fill+0x145, 1, gated, gated, [512, 30]],
        ['raw', 0], ['result', 0], ['submit', 1, 0x1688, 0, [512, 30]],
        ['done', 1, 512, 31, [0x1688, 0]], ['leave', 1, 1],
        ['hlg', descriptor+24, packet, fill+0x145, 1, [0, 0, 0, 1, 0], gated, [512, 31]],
        ['profile', 0, gated]]
    assert events[:len(boot)] == boot, (build, case, 'rule path')
    tail = events[len(boot):]
    passes = [r for r in tail if r[0] in ('startup', 'mode', 'init', 'worklist')]
    updates = [r for r in tail if r[0] in ('incoming', 'update', 'check_override', 'check_force',
                                          'gate', 'check_gate')]
    movie = [r for r in tail if r[0] in ('admit', 'start', 'stop', 'close')]
    assert len(passes)+len(updates)+len(movie) == len(tail)
    expected_file = build == 'C1.62' or bool(request)
    assert record['other_reads'] > 0
    assert (len(passes), len(updates)) == ((64, 24) if expected_file else (48, 12))
    for i in range(0, len(passes), 4):
        start, mode, init, work = passes[i:i+4]
        key = start[1]
        assert key in (7, 15) and start == ['startup', key, key, 0, 1]
        assert mode == ['mode', key, 1] and init == ['init', 2, 2, gated if key == 7 else live]
        assert work == ['worklist', 2, work[2], []] and 0 <= work[2] <= 515
    for i in range(0, len(updates), 6):
        p = updates[i][2]
        assert updates[i:i+6] == [
            ['incoming', caller, p, [1, 0, 0]], ['update', relay, p, [1, 0, 0]],
            ['check_override', p, KEYS[4], 0, 0], ['check_force', p, KEYS[5], 0, 0],
            ['gate', ext+0x5a, gated if i == 0 else live], ['check_gate', p, KEYS[3], 1, 1]]
    assert movie and movie[0] == ['close', 0, gated]
    if len(movie) > 1:
        assert movie[1:4] == [['admit', [1, 0], live], ['start', 1, live], ['stop', 0, live]]
        assert movie[4:] and all(r == ['close', 0, live] for r in movie[4:])
    assert bool(record['movie']) == (len(movie) > 1) == expected_file
    if record['movie']:
        assert re.fullmatch('[a-f0-9]{64}', record['movie'])
    return dict(later_lists=len(passes)//4, comparisons=len(updates)//6, recorded=bool(record['movie']))


def capture(root, build, case, repeat=False):
    arm, name = ('pair', case) if build == 'C1.70' else ('confirm', 'record')
    if repeat:
        arm = 'repeat'
    folder = root/arm/case/name
    run = json.loads((folder/'run.json').read_text())
    assert [run[k] for k in ('build', 'master', 'pin', 'case', 'keys')] == [
        build, MASTERS[build], PIN, name, RECORD]
    events = [json.loads(line) for line in (folder/'events.jsonl').read_text().splitlines()]
    assert events == run['events']
    files = sorted(folder.glob('*.MOV'))
    assert len(files) <= 1 and run['files'] == [[p.name, p.stat().st_size] for p in files]
    record = reduce_trace(events, build)
    record['movie'] = sha256(files[0].read_bytes()).hexdigest() if files else None
    validate(case, build, record)
    return record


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
        assert inspect_master(args.master_170, 'C1.70') == inspect_master(args.master_162, 'C1.62')
    if args.root:
        report = {b: {c: capture(args.root, b, c) for c in PROFILE_CASES} for b in MASTERS}
        report['C1.70']['ordinary_repeat'] = capture(args.root, 'C1.70', 'ordinary', repeat=True)
    else:
        report = json.loads(TRACE.read_text())
    assert set(report) == set(MASTERS)
    assert report['C1.70']['ordinary'] == report['C1.70']['ordinary_repeat']
    if args.root and not args.json:
        assert report == json.loads(TRACE.read_text()), 'replay changed: inspect --json'
    for build, cases in report.items():
        assert set(cases) == ({*PROFILE_CASES, 'ordinary_repeat'} if build == 'C1.70' else set(PROFILE_CASES))
        for case, record in cases.items():
            summary = validate(case.removesuffix('_repeat'), build, record)
            if not args.json:
                print(build, case, summary)
    if args.json:
        print(json.dumps(report, separators=(',', ':')))


if __name__ == '__main__':
    main()
