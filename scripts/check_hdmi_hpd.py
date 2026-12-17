"""C1.70 HPD contrast. Check public observations, or re-read isolated private runs."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

from check_avc_profile_state import reduce_guest
from check_w8_full_movie import check_card, check_clip, summarize
from check_w8_selector_input import check_shutdown_log
from run_w8_full_movie import MASTERS, PIN, RECORD
from run_w8_profile_state import TRANSPORT

TRACE = Path(__file__).resolve().parents[1]/'docs/experiments/avc-hdmi-hpd.json'
BUILD = 'C1.70'
BASE = 0x10020000
CASES = ('low', 'high', 'high-detail')
REQUEST = ['command', 0x2017f810, 4, 0x50, 0]


def check_master(image):
    """Check selected Thumb instructions and literal targets, not just symbol names."""
    if sha256(image).hexdigest() != MASTERS[BUILD]:
        raise ValueError('expected C1.70 EG master')
    cs = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    cs.detail = True

    def instruction(pc):
        return next(cs.disasm(image[pc-BASE:pc-BASE+4], pc, count=1))

    for pc, expected in {
        0x10481cba: 'ldrb r6, [r0]',
        0x10471ca8: 'bl #0x10471af0',
        0x10471b34: 'bl #0x10481a98',
        0x10481afe: 'ldrb r2, [r1]',
        0x10471b42: 'bl #0x10471a50',
        0x10471aa8: 'bl #0x104820a0',
        0x10471ab8: 'bl #0x10481d50',
        0x10481d52: 'b #0x1048183c',
        0x10481a24: 'bl #0x10481890',
        0x104818cc: 'cmp r0, #0x80',
        0x104818d4: 'bl #0x1048183c',
        0x10481934: 'orr r0, r0, #0x800000',
        0x1048194c: 'orr r0, r0, #0x1000000',
        0x10471ce6: 'movs r1, #2',
        0x10471ac4: 'bl #0x1035d3be',
        0x10471ace: 'ldr r0, [r4, #0x1c]',
        0x10471acc: 'bne #0x10471ad4',
        0x10471ad2: 'beq #0x10471adc',
        0x10471ad4: 'movs r0, #0',
        0x10471b48: 'bne #0x10471bd0',
        0x10471bd0: 'movs r0, #0',
        0x10471cb0: 'str.w sb, [r4, #0xc]',
        TRANSPORT['config_return']: 'bl #0x10483966',
        TRANSPORT['prepare_return']: 'ldr r0, [pc, #0x304]',
        TRANSPORT['command']: 'strb r1, [r0]',
        TRANSPORT['irq_status']: 'lsls r0, r4, #0x1e',
        TRANSPORT['completion']: 'str r0, [r2, #0x1c]',
        TRANSPORT['wait_return']: 'cmp r0, #1',
        TRANSPORT['base_return']: 'cmp r0, #1',
        TRANSPORT['setup_return']: 'cmp r0, #1',
    }.items():
        op = instruction(pc)
        assert op.mnemonic+' '+op.op_str == expected, hex(pc)
    for pc, expected in ((0x10481cb6, 0x2016c000), (0x10481af2, 0x2017f800),
                         (0x10481a5e, 0x10481969), (0x10471cfe, 0x10471cd3),
                         (0x1048197e, 0x201605c0), (0x10481896, 0x20160418),
                         (0x10481888, 0x2017f800), (0x10471a98, 0xc1808018)):
        offset = ((pc+4) & ~3) + instruction(pc).operands[1].mem.disp - BASE
        assert int.from_bytes(image[offset:offset+4], 'little') == expected


def samples(log, asserted):
    """Split by boot, not by timestamp: the virtual clock restarts."""
    result = {}
    current = None
    for line in map(str.strip, log.splitlines()):
        if line.startswith('Case:'):
            current = line.split()[-1]
            assert current in ('defaults', 'nlog_requested') and current not in result
            result[current] = []
            previous = -1
        elif line.startswith('HP'):
            assert current and re.fullmatch(r'HP(?: [0-9]+){5}', line)
            ns, off, width, store, value = map(int, line.split()[1:])
            assert ns >= previous and width in (1, 2, 3, 4) and off+width <= 4096
            assert store in (0, 1) and value < 1 << (8*width)
            previous = ns
            if off == 0x10 and not store:
                assert width == 1
                result[current].append((ns, value))
    assert list(result) == ['defaults', 'nlog_requested']
    summary = {}
    for boot, readings in result.items():
        level = 2 if asserted and boot != 'defaults' else 0
        assert len(readings) >= 4 and all(v == level for _, v in readings)
        gaps = [b[0]-a[0] for a, b in zip(readings, readings[1:])]
        summary[boot] = dict(reads=len(readings), level=level,
                             first_ns=readings[0][0], last_ns=readings[-1][0],
                             gap_ns=[min(gaps), max(gaps)])
        if level and len(gaps) >= 4:
            within = [g for i, g in enumerate(gaps) if i % 4 != 3]
            between = gaps[3::4]
            summary[boot].update(within_four_ns=[min(within), max(within)],
                                 after_four_ns=[min(between), max(between)])
    return summary


def transport(flow, name):
    """Cover every extra event; a final incomplete observation is not a failure."""
    if name == 'low':
        assert not flow
        return None
    pattern = [['edge', 1, 0], ['read', 0x10471cad, 2]]
    if name == 'high-detail':
        pattern += [['config_return', 0], ['prepare_return', 0], REQUEST,
                    ['wait_return', 0, 0, 0], ['base_return', 0], ['setup_return', 0]]
    n, tail = divmod(len(flow), len(pattern))
    assert n > 0 and flow == pattern*n + pattern[:tail]
    return dict(observed=flow[:len(pattern)], repeats=n, suffix=flow[n*len(pattern):])


def events(rows, name):
    assert name in CASES and rows[4] == ['edge', 0, 0]
    # The first equal pair is logged once. Repeated unequal pairs, all setup
    # entries and every optional probe must separately account for their order.
    added = {'edge', 'read', *TRANSPORT}
    common = rows[:5] + [r for r in rows[5:] if r[0] not in added]
    state = reduce_guest(common, 0)
    state['first_pair'] = state.pop('edges')[0]
    series = []
    windows = [0, 0, 0]
    phase = 0
    for row in rows[5:]:
        tag = row[0]
        if tag in ('start', 'stop'):
            phase += 1
        if tag == 'read':
            windows[phase] += 1
        if tag in added:
            series.append(row)
    return dict(profile=state, setup_by_window=windows, path=transport(series, name))


def guest(root, name):
    folder = root/name/'nlog_requested'
    for boot in ('defaults', folder.name):
        with (root/name/boot/'flash.img').open('rb') as flash:
            flash.seek(0x20000)
            check_master(flash.read(38750138))
    log = (root/(name+'.log')).read_text()
    rc = int((root/(name+'.rc')).read_text())
    assert rc in (0, 1)
    check_shutdown_log(log, BUILD, folder.name, RECORD, complete=rc == 0)
    raw = (folder/'events.jsonl').read_bytes()
    rows = [json.loads(row) for row in raw.splitlines()]
    if rc == 0:
        run = json.loads((folder/'run.json').read_text())
        assert run['events'] == rows and run['keys'] == RECORD and run['pin'] == PIN
    record = events(rows, name)
    movie = root/(name+'.MOV') if rc else folder/'DSC_0001.MOV'
    if not rc:
        assert [run[k] for k in ('build', 'master', 'case', 'files')] == [
            BUILD, MASTERS[BUILD], folder.name, [[movie.name, movie.stat().st_size]]]
    check_card(folder/'card.img', movie)
    clip = summarize(movie)
    check_clip(clip)
    record.update(exit=rc, host='FAIL: post-end QMP reset' if rc else 'PASS',
                  hpd=samples(log, name != 'low'), movie=clip,
                  events_sha256=sha256(raw).hexdigest(),
                  scene_sha256=sha256((root/name/'scene.bin').read_bytes()).hexdigest(),
                  defaults_sha256=sha256((root/name/'defaults/factory.bin').read_bytes()).hexdigest())
    return record


def validate(records, *, fresh=False):
    assert set(records) == set(CASES)
    for name in CASES:
        record = records[name]
        assert record['exit'] in (0, 1)
        assert record['host'] == ('FAIL: post-end QMP reset' if record['exit'] else 'PASS')
        for key in ('events_sha256', 'scene_sha256', 'defaults_sha256'):
            assert re.fullmatch('[0-9a-f]{64}', record[key])
        for key in ('scene_sha256', 'defaults_sha256'):
            assert record[key] == records['low'][key]
        check_clip(record['movie'])
        assert set(record['hpd']) == {'defaults', 'nlog_requested'}
        for boot, pin in record['hpd'].items():
            assert pin['level'] == (2 if name != 'low' and boot != 'defaults' else 0)
            assert pin['reads'] >= 4 and 0 <= pin['first_ns'] < 10_000_000_000
            assert pin['last_ns'] > (20 if boot == 'defaults' else 28)*1_000_000_000
            assert 0 < pin['gap_ns'][0] <= pin['gap_ns'][1]
        state = record['profile']
        live = [0, 1, 0, 1]
        assert state['source_reads'] >= state['depth_reads'] >= 3
        assert state == dict(depth=0, live=live, packet=[0, 1, 0, 1, 0, 0],
                             collector=[1, 512, 31, [0x1688, 0]], worklists=18, records=4,
                             source_reads=state['source_reads'], depth_reads=state['depth_reads'],
                             first_pair=[0, 0], dispatch=[[v, None] for v in
                             (0x42061015, 0x42061011, 0x42061001, 0x42061001)],
                             profile=0, start=[1, live, 2], stop=[0, live, 2])
        windows = record['setup_by_window']
        path = record['path']
        if name == 'low':
            assert windows == [0]*3 and path is None
            continue
        assert len(windows) == 3 and min(windows) > 0
        count = sum(windows)
        pin = record['hpd']['nlog_requested']
        assert count*4 == pin['reads']
        assert (pin['gap_ns'][0] == pin['within_four_ns'][0] <= pin['within_four_ns'][1]
                < pin['after_four_ns'][0] <= pin['after_four_ns'][1] == pin['gap_ns'][1])
        assert records['low']['hpd']['nlog_requested']['gap_ns'][1] < pin['after_four_ns'][0]
        assert 0 < path['repeats'] <= count
        sequence = path['observed']*path['repeats'] + path['suffix']
        assert sum(r[0] == 'read' for r in sequence) == count
        assert path == transport(sequence, name)
    if not fresh:
        # Audit what is reported in the card, not a determinism requirement.
        low, high, detail = (records[k] for k in CASES)
        assert [records[k]['exit'] for k in CASES] == [1, 0, 0]
        assert [records[k]['hpd']['defaults']['reads'] for k in CASES] == [1027]*3
        assert low['hpd']['nlog_requested']['reads'] == 1525
        assert high['setup_by_window'] == detail['setup_by_window'] == [23, 2, 5]
        assert high['path']['repeats'] == 30 and high['path']['suffix'] == []
        assert detail['path']['repeats'] == 29
        assert detail['path']['suffix'] == detail['path']['observed'][:5]
        assert low['movie'] == high['movie'] and low['movie']['bytes'] == 16235601
        assert detail['movie']['bytes'] == 20935759
        assert low['movie']['sha256'] != detail['movie']['sha256']
        assert all(a != b for a, b in zip(low['movie']['idrs'], detail['movie']['idrs']))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--master-170', type=Path, help='check Thumb landmarks independently')
    parser.add_argument('--guests', type=Path, help='re-read three private guest directories')
    parser.add_argument('--json', action='store_true', help='emit the checked observations')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run without -O')
    if args.master_170:
        check_master(args.master_170.read_bytes())
    records = ({case: guest(args.guests, case) for case in CASES} if args.guests
               else json.loads(TRACE.read_text()))
    validate(records, fresh=args.guests is not None)
    if args.json:
        print(json.dumps(records, indent=2))
    else:
        print(BUILD, 'guest replay' if args.guests else 'public observations',
              'PASS; host exits:', [records[case]['exit'] for case in CASES])


if __name__ == '__main__':
    main()
