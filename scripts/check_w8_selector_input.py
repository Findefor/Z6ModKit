"""Check the ordered +44 input path, optionally against private masters and full guests."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import sys

from check_w8_selector import BASE, LAYOUT
from run_w8_full_movie import CELLS, MASTERS, PIN, RECORD
import run_w8_selector_input as runner

TRACE = Path(__file__).resolve().parents[1] / 'docs/experiments/avc-w8-selector-input.json'
# Caller, event TBB, status getter and byte, property getter, 3300 test and cell,
# 126D cell, table wrapper and resolver, CRT file offset and expected pointer.
MAP = {
    'C1.70': (0x10632ca8, 0x104acccc, 0x104ac1a6, 0xc181c9c4, 0x1063f9e8,
              0x10635670, 0xc256142c, 0xc25730e4, 0x1063a1de, 0x104da492,
              0x2381c14, 0xc1d0d0bc),
    'C1.62': (0x1063490c, 0x10637614, 0x10636aee, 0xc181c764, 0x10643f00,
              0x10639bf4, 0xc255e780, 0xc2570438, 0x1063e706, 0x104d6ba2,
              0x23691d4, 0xc1d0a63c),
}
CASES = {'record': ('C1.70', RECORD), 'still': ('C1.70', ''), 'confirm': ('C1.62', RECORD)}


def sites(build):
    return (runner.combined(runner.selector.SITES, runner.SITES) if build == 'C1.70'
            else runner.combined(runner.selector.CONFIRM, runner.CONFIRM))


def inspect_master(path, build):
    """Check Thumb branch targets, property descriptors, event stores and pointer arithmetic."""
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
    image = path.read_bytes()
    if sha256(image).hexdigest() != MASTERS[build]:
        raise ValueError('wrong stock master: ' + build)
    cs = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

    def ins(pc, mnemonic, operands):
        op = next(cs.disasm(image[pc-BASE:pc-BASE+4], pc))
        assert (op.mnemonic, op.op_str) == (mnemonic, operands), (build, hex(pc))

    def branch(pc, target, op='bl'):
        ins(pc, op, f'#{target:#x}')

    def literal(pc, reg, displacement):
        ins(pc, 'ldr', f'{reg}, [pc, #{displacement:#x}]')
        return struct.unpack_from('<I', image, ((pc+4) & ~3)+displacement-BASE)[0]

    (caller, tbb, get_status, status, get, test, mode, depth, wrapper, resolve,
     crt, obj) = MAP[build]
    s = sites(build)
    # Index the original per-build property pages, not an inferred RAM delta.
    pages, descs = LAYOUT[build][7:9]
    for key, cell in ((0x3300, mode), (0x168c, CELLS[int(build == 'C1.62')][1]), (0x126d, depth)):
        start, n = struct.unpack_from('<HH', image, pages-BASE+28*(key >> 8)+12)
        assert (key & 255) < n
        assert struct.unpack_from('<III', image, descs-BASE+16*(start+(key & 255))) == (7, 4, cell)

    # Event R0 survives in R9. The TBB dispatches on R9 - 0x04100001.
    ins(tbb-0x5c, 'mov', 'sb, r0')
    ins(tbb-0x28, 'mvn', 'r1, #0x4100000')
    ins(tbb-0x20, 'add.w', 'r3, sb, r1')
    ins(tbb-0x1c, 'add.w', 'r0, r8, #0x70')
    ins(tbb-6, 'add.w', 'r7, r0, #0x3b4')
    ins(tbb, 'tbb', '[pc, r3]')
    ins(tbb-0x2c, 'ldr.w', 'r8, [pc, #0x2cc]')
    assert struct.unpack_from('<I', image, tbb+0x2a4-BASE)[0]+0x424 == status
    for event, val, entry, write in ((0x410000b, 1, 0x6a, 0x7e), (0x410000d, 2, 0x82, 0x82)):
        assert 4+2*image[tbb+4+event-0x4100001-BASE] == entry
        ins(tbb+write, 'movs', f'r0, #{val}')
        branch(tbb+write+2, tbb+0xb0, 'b')
    ins(tbb+0xb0, 'strb', 'r0, [r7]')
    assert literal(get_status, 'r0', 0xfc) == status
    ins(get_status+2, 'ldrb', 'r0, [r0]')

    branch(caller, s['dispatch'])
    branch(s['dispatch']+0x1e, s['build'])
    branch(s['dispatch']+0x86, s['incoming'])
    branch(s['build']-0x26, s['update'])
    branch(s['choice']-4, test)
    ins(test, 'movw', 'r0, #0x3300')
    branch(test+6, get)
    ins(test+10, 'cmp', 'r0, #1')
    ins(s['choice'], 'cbz', f"r0, #{s['lookup']-2:#x}")
    ins(s['lookup']-2, 'mov', 'r0, r5')
    branch(s['lookup'], s['allow']-10)
    branch(s['allow']-4, s['eligible']-8)
    branch(s['eligible']-4, s['status']-8)
    branch(s['status']-4, get_status)
    ins(s['status'], 'cbz', f"r0, #{s['status']+10:#x}")
    ins(s['status']+2, 'cmp', 'r0, #3')
    ins(s['status']+6, 'cmp', 'r0, #4')
    for test_pc, after, key in ((s['eligible'], s['key'], 0x168c), (s['allow'], s['depth'], 0x126d)):
        ins(test_pc+2, 'movw', f'r0, #{key:#x}')
        branch(after-4, get)
    ins(s['key'], 'cmp', 'r0, #1')
    fail = s['table']+10
    for landmark in ('allow', 'table'):
        ins(s[landmark], 'cbz', f'r0, #{fail:#x}')
    ins(s['depth'], 'uxtb', 'r5, r0')
    ins(s['depth']+2, 'cmp', 'r5, #1')
    branch(s['depth']+4, fail, 'bhi')
    ins(s['table']+2, 'cbnz', f'r5, #{fail:#x}')
    ins(s['table']+4, 'ldr', 'r0, [sp, #4]')
    ins(s['table']+6, 'cbz', f'r0, #{fail:#x}')
    branch(s['table']-4, wrapper)
    branch(wrapper+2, s['fetch']-0x18, 'b.w')
    branch(s['fetch']-4, resolve)
    branch(resolve, s['source']-10, 'b.w')

    # Both builds independently resolve the literal and the CRT pointer.
    load = s['source']
    slot = literal(load-10, 'r0', 0xa0)-0x38+0x1c
    ins(load-6, 'subs', 'r0, #0x38')
    ins(load-2, 'ldr', 'r0, [r0, #0x1c]')
    assert slot == 0xc1808084
    assert struct.unpack_from('<I', image, crt+slot-0xc1800000)[0] == obj
    ins(load, 'ldrb.w', 'r0, [r0, #0x2d4]')
    ins(s['ready'], 'cmp', 'r0, #1')
    ins(s['ready']+2, 'mov.w', 'r0, #0')
    branch(s['ready']+6, s['ready']+0x38, 'bne')
    ins(s['fetch'], 'cmp', 'r0, #0')
    branch(s['fetch']+2, s['fetch']+0x84, 'beq')
    ins(s['decision'], 'mov.w', 'r7, #1')
    ins(s['decision']+4, 'mov.w', 'r5, #0')
    ins(s['decision']+8, 'cbz', f"r0, #{s['one']:#x}")
    ins(s['decision']+10, 'cmp', 'r0, #1')
    branch(s['decision']+12, s['zero'], 'beq')
    ins(s['one'], 'strb.w', 'r7, [r4, #0x44]')
    ins(s['zero'], 'strb.w', 'r5, [r4, #0x44]')
    ins(s['stored'], 'strb.w', 'r5, [r4, #0x45]')
    return obj+0x2d4


def validate(case, record):
    """Match complete call groups, including the first branch *not* taken."""
    build, keys = CASES[case]
    assert (record['build'], record['keys']) == (build, keys)
    rows = record['events']
    s = sites(build)
    caller, tbb, _, status, *_, obj = MAP[build]
    assert rows[:2] == [['rule', [0, 1, 0, 1, 0, 0]], ['profile', 0]]
    cursor = 2

    def take(*expected):
        nonlocal cursor
        assert rows[cursor:cursor+len(expected)] == list(expected), (case, cursor, expected[0][0])
        cursor += len(expected)

    def state(number, event):
        take(['status_write', tbb+0xb2, event, status, number, number])

    def chain(number, mode):
        take(['dispatch', caller+5])
        assert cursor < len(rows) and rows[cursor][0] == 'build'
        p = rows[cursor][2]
        assert isinstance(p, int) and 0xc0000000 <= p < 0xd0000000 and p % 4 == 0
        take(['build', s['dispatch']+0x23, p, mode], ['choice', 0, 0], ['lookup', 3, p],
             ['status', number, number, s['eligible']+1], ['eligible', 1, s['allow']+1],
             ['key', mode, mode], ['allow', mode, s['decision']+1])
        if mode:
            take(['depth', 1, 1], ['source', obj, obj, 2, s['fetch']+1], ['ready', 2],
                 ['fetch', 0], ['table', 0, 0])
        take(['decision', 0, p], ['one', 0, p], ['stored', p, 1],
             ['incoming', s['dispatch']+0x8b, p, [1, 0, 0]],
             ['update', s['build']-0x21, p, [1, 0, 0]], ['check_gate', p, 0x40000113, 1, 1])

    state(1, 0x0410000b)
    chain(1, 0)
    state(2, 0x0410000d)
    if keys:
        chain(2, 1)
        chain(2, 1)
        take(['start', 1], ['stop', 0])
        chain(2, 1)
    assert cursor == len(rows), (case, cursor, 'unexpected extra events')
    return {'records': sum(r[0] == 'stored' for r in rows),
            'table_calls': sum(r[0] == 'table' for r in rows)}


def check_shutdown_log(log, build, name, keys, complete=False):
    """Recognize only a reset in host QMP quit *after* the complete guest interval."""
    lines = [line.strip() for line in log.splitlines()]
    controls = [
        'expeed6.keys: photo/movie selector -> 1',
        'expeed6.keys: movie-record down at 25.000 s',
        'expeed6.keys: movie-record up at 25.100 s',
        'expeed6.keys: movie-record down at 28.000 s',
        'expeed6.keys: movie-record up at 28.100 s'] if keys else []
    assert [r for r in lines if r.startswith(('Case:', 'VTIME-', 'expeed6.keys:'))] == [
        f'Case: {build} defaults', 'VTIME-AT 10', 'VTIME-AT 20', 'VTIME-AT 22', 'VTIME-END',
        f'Case: {build} {name}', *controls, 'VTIME-AT 10', 'VTIME-AT 34', 'VTIME-END']
    end = lines.index('VTIME-AT 34')
    assert lines[end+1] == 'VTIME-END'
    if complete:
        assert 'Traceback' not in log and 'ConnectionResetError' not in log
        return
    assert lines.count('Traceback (most recent call last):') == 1
    assert lines.count('qmp(f, "quit")') == 1
    quit_at = lines.index('qmp(f, "quit")')
    assert end+1 < lines.index('Traceback (most recent call last):') < quit_at-1
    assert re.fullmatch(r'File "[^"]*/drive_poweron\.py", line 478, in main', lines[quit_at-1])
    assert re.fullmatch(r'File "[^"]*/drive_poweron\.py", line 210, in qmp', lines[quit_at+1])
    assert lines[-1] == 'ConnectionResetError: [Errno 104] Connection reset by peer'


def capture(root, case):
    build, keys = CASES[case]
    name = 'nlog_requested' if build == 'C1.70' else 'record'
    folder = root/case/name
    with (folder/'flash.img').open('rb') as flash:
        flash.seek(0x20000)
        size = 38750138 if build == 'C1.70' else 38637882
        assert sha256(flash.read(size)).hexdigest() == MASTERS[build]
    events = [json.loads(row) for row in (folder/'events.jsonl').read_text().splitlines()]
    log = root/(case+'.log')
    if (folder/'run.json').is_file():
        if log.exists():
            check_shutdown_log(log.read_text(), build, name, keys, complete=True)
        run = json.loads((folder/'run.json').read_text())
        assert [run[k] for k in ('build', 'master', 'pin', 'case', 'keys')] == [
            build, MASTERS[build], PIN, name, keys]
        assert events == run['events']
    else:
        check_shutdown_log(log.read_text(), build, name, keys)
        print(f'{case}: host quit FAIL after VTIME-END, checking guest events only', file=sys.stderr)
    return dict(build=build, keys=keys, events=events)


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
                print(build, f'checked table predicate at {addr:08X}')
    report = ({k: capture(args.root, k) for k in CASES} if args.root else json.loads(TRACE.read_text()))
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
