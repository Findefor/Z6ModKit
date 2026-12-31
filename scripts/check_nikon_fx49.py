"""Passive mode-29 FX controls and independent Thumb cadence replay. Offline only."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
from struct import unpack_from

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from analyze_frame_producer import BASE, BUILDS
from check_nikon_cold import require
from trace_mipu_wait import (R0, REGISTRATION, WaitTrace, initialise,
                             initialise_card_templates)


# list entry, factor, bit predicate, table, SIDE pool, menu table, boot seal
SITES = {
    'C1.70': (0x10266478, 0x102b44da, 0x102b44ac, 0xc2ba8338, 0xc235e300,
              0xc1819614, '480179c8a48a95161cf0ff576b7e471e238a954d2e859797e4a849a86d4497e9'),
    'C1.62': (0x1026633c, 0x102b4126, 0x102b40f8, 0xc2ba818c, 0xc235b6c0,
              0xc18193b4, 'cf47b16f97a1deaf71bcbfba646a95d2da538a1adc86809db13836476704a13b'),
}
GAP = 0x33b900
POOL = tuple(0xeaa20000 + i * 2 * GAP for i in range(6))
ROWS = tuple(bank + 0x40 * i for bank in (0x2200, 0x2300) for i in range(4))


def sealed(root, build):
    head = (root / 'boot.sha').read_bytes()
    require(sha256(head).hexdigest() == SITES[build][-1], 'foreign boot seal')
    expected = {'points.log', 'ui.bin', 'ddc.jsonl', 'events.jsonl', 'fixture.json',
                'run.json', 'stream.json', 'inputs.sha', 'recipe'}
    data = {}
    for line in head.decode().splitlines():
        digest, name = line.split('  ')
        name = Path(name).name
        require(name in expected and name not in data, 'bad inventory')
        data[name] = (root / name).read_bytes()
        require(sha256(data[name]).hexdigest() == digest, name)
    require(data.keys() == expected, 'incomplete boot')
    return data


def cadence(trace, build, target):
    entry, factor, bit, table = SITES[build][:4]
    period, mask = trace.unpack(table + 8 * (5 * 7 + target), '2I')
    require((period, mask) == {5: (1, 1), 6: (24, 0x7fffff)}[target], 'cadence table')
    trace.run(factor, 5, target)
    require(trace.cpu.reg_read(R0) == period, 'factor')
    # Execute the caller's conditional dispatch, stopping before either queue
    # helper. No synthetic queue is presented as a native allocation.
    decisions = []
    for step in range(1, 145):
        trace.run(bit, step, 5, target)
        flag = trace.cpu.reg_read(R0)
        require(flag == (mask >> ((step - 1) % period)) & 1, 'predicate')
        trace.run(entry + 0x52, flag, stop=entry + (0x58 if flag else 0x68))
        decisions.append(flag)
    return decisions


def rom(image, build, ui):
    require(__debug__ and sha256(image).hexdigest() == BUILDS[build][0], 'EG master')
    entry, factor, bit, table, _, menu, _ = SITES[build]
    decoder = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    helpers = (0x1034c098, 0x1034bf6e, 0x1034beea) if build == 'C1.70' else (
        0x1034b174, 0x1034b04a, 0x1034afc6)
    for offset, target in ((0x1c, factor), (0x4e, bit), *zip((0x58, 0x62, 0x68), helpers)):
        call, = decoder.disasm(image[entry + offset - BASE:entry + offset - BASE + 4],
                               entry + offset)
        require(call.mnemonic == 'bl' and call.op_str == f'#{target:#x}', 'call target')
    trace = WaitTrace(image, BUILDS[build][1])
    initialise(trace, REGISTRATION[build])
    initialise_card_templates(trace)
    require(trace.unpack(factor + 0x12, 'I') == (table,), 'table pointer')
    callback, = unpack_from('<I', ui, 0x7c)
    require(len(ui) == 288 and callback == (0x1024736f if build == 'C1.70' else 0x10247233)
            and trace.unpack(menu + 0x7c, 'I') == (callback,), 'menu callback')
    result = {str(target): cadence(trace, build, target) for target in (5, 6)}
    return dict(callback=hex(callback), pop={k: sum(v) for k, v in result.items()},
                peek={k: [i for i, flag in enumerate(v, 1) if not flag]
                      for k, v in result.items()})


def banks(lines, start, outputs=()):
    stores = {row: [] for row in ROWS}
    latest = {}
    snapshots = {}
    for row in lines:
        if row[:2] not in (['R47', 'set'], ['R47', 'take']):
            continue
        if row[1] == 'set':
            address = int(row[3], 16) - 12
            if address in stores:
                require(len(row) == 6 and row[4] == '4', 'bank write width')
                latest[address] = int(row[5], 16)
                if int(row[2]) >= start:
                    stores[address].append(latest[address])
        elif int(row[2]) >= start and row[3] == '0' and row[5] == '1' and row[9] == '2':
            address = int(row[6], 16)
            require(len(row) == 26 and address in latest, 'bank read')
            value = int(row[13], 16)
            require(value == latest[address], 'stale bank read')
            current = snapshots.setdefault((row[2], row[4]), {})
            require(address not in current, 'duplicate bank row')
            current[address] = value
    require(snapshots and all(v.keys() == stores.keys() for v in snapshots.values()),
            'missing bank rows')
    times = {time: rows for (time, _), rows in snapshots.items()}
    require(len(times) == len(snapshots), 'ambiguous timestamp')
    matches = []
    for time, value in outputs:
        require(time in times, 'missing output snapshot')
        addresses = [hex(offset + 12) for offset, base in times[time].items() if base == value]
        require(addresses, 'output absent from banks')
        matches.append(addresses)
    counts = {}
    for address, values in stores.items():
        counts[hex(address + 12)] = [len(values), values.count(0),
                                     sum(bool(v) and v not in POOL for v in values)]
    return dict(snapshots=len(snapshots), stores=counts, matching_rows=matches,
                first=[hex(v) for v in next(iter(snapshots.values())).values()],
                last=[hex(v) for v in list(snapshots.values())[-1].values()],
                foreign=sorted({hex(v) for values in stores.values()
                                for v in values if v and v not in POOL}))


def record_lines(log, build):
    lines = log.decode().splitlines()
    marker = f'Case: {build} record'
    require(lines.count(marker) == 1, 'missing or repeated record case')
    record = lines[lines.index(marker) + 1:]
    require(not any(line.startswith('Case:') for line in record), 'another boot after record')
    return record


def passive(data, build):
    record = record_lines(data['points.log'], build)
    lines = [line.split() for line in record if line]
    header, = [json.loads(line) for line in record if line.startswith('{')]
    run = json.loads(data['run.json'])
    require(header['build'] == run['build'] == build and header['master'] == run['master']
            == BUILDS[build][0] and header['pin'] == '663416a2eebf9ea67c6e4fd3bfe5e05606525975'
            and header['qemu_exit'] == [['defaults', 0], ['record', 0]]
            and header['arm'] == 'sham' and run['keys'] == 'v@20,m@24,m@31.6'
            and not run['files'] and dict(header['settings'])[0xc02] == 5, 'passive setup')
    require(not any(row[0] == 'FC' and row[2] == 'key49' for row in lines), 'key callback')
    frames = [r for r in lines if r[:2] == ['MC40', 'factory'] and r[4] == '1d']
    require([int(r[3], 16) for r in frames] == list(range(1, 56))
            and [r[6] for r in frames] == ['0'] + ['1'] * 54
            and all(r[7:10] == ['1', '0', '0'] and r[11:14] == ['1', '0', '404']
                    for r in frames), 'mode 29 factory')
    # lab49_word excludes c3...; use P49 only for the in-range frame and its
    # pointer to CFG, never for the out-of-range CFG values after that pointer.
    events = [r for r in lines if r[0] == 'P49' and r[5] == '1d']
    require([r[2] for r in events[:4]] == ['list49', 'list49', 'start49', 'start49']
            and all(r[2] == 'work49' for r in events[4:])
            and all(0xc2300000 <= int(r[3], 16) <= 0xc2dffeb8 and r[8].startswith('c3')
                    for r in events), 'frame association')
    start = int(events[0][1])
    entry, _, _, table, pool = SITES[build][:5]
    fc = [r for r in lines if r[:2] == ['FC', '0']]
    lists = [r for r in fc if r[2] == 'list49' and r[3] == '5']
    require([r[4:6] for r in lists] == [['2', '6'], ['6', '6']]
            and int(lists[1][6], 16) == pool and all(r[7] == events[0][3] for r in lists),
            'native list')
    factors = [r for r in fc if r[2] == 'factor49' and r[14] == '5']
    require([r[3:5] for r in factors] == [['1', '2'], ['18', '6']]
            and all(int(r[5], 16) == table and int(r[-1], 16) == entry + 0x21
                    for r in factors), 'native factor')
    for tag in ('start49', 'submit49'):
        seq = [r for r in fc if r[2] == tag][-2:]
        require([r[3] for r in seq] == (['8', '6'] if tag == 'start49' else ['6', '8'])
                and all(r[7] == (events[0][3] if tag == 'start49' else '1d')
                        for r in seq), tag)
    sides = [r for r in lines if r[:3] == ['FC', '1', 'side47'] and r[12] == '6']
    require(len(sides) == 44 and [int(r[10], 16) for r in sides] == [0, 1, 2, 3] * 11
            and all(int(r[4], 16) == pool and r[7] == '4'
                    and int(r[5], 16) == int(r[8], 16) + 0x3f4 + 0x68 * int(r[10], 16)
                    for r in sides), 'SIDE calls')
    ports = [r for r in lines if r[:3] == ['FC', '1', 'port47'] and r[12] == '6']
    depth = [r for r in lines if r[:3] == ['FC', '1', 'depth47'] and r[12] == '6']
    require(len(ports) == (48 if build == 'C1.70' else 47)
            and all(r[3:7] == ['0', '0', '20000000', '1'] for r in ports)
            and [r[8] for r in ports] == [r[8] for r in depth]
            and all(r[3] == '0' and r[5] == '1' for r in depth), 'port calls')
    runs = [r for r in lines if r[:2] == ['R47', 'run'] and int(r[2]) >= start]
    geometry = {'49': ('4', 1024, 576, 0x12d400), '54': ('3', 1920, 1080, GAP),
                '55': ('5', 1024, 576, 0xc1000)}
    for row in runs:
        win, width, height, gap = geometry[row[3]]
        require(row[4:6] == [win, '0'] and int(row[7], 16) - int(row[6], 16) == gap
                and list(map(int, row[8:15])) == [width, height, width, width, height, height//2, 0],
                'output geometry')
    counts = Counter(r[3] for r in runs)
    require(counts == {'49': 15, '54': 12 if build == 'C1.70' else 11,
                       '55': 6 if build == 'C1.70' else 8}, 'output counts')
    side = [int(r[6], 16) for r in runs if r[3] == '54']
    require([v for v in side if v in POOL] == [*POOL[:4], POOL[5], POOL[4]]
            and side[4] == 0xead59800, 'SIDE bases')
    snapshots = banks(lines, start, [(r[2], int(r[6], 16)) for r in runs if r[3] == '54'])
    require(snapshots['snapshots'] == (49 if build == 'C1.70' else 48), 'snapshot count')
    return dict(frames=len(frames), ports=len(ports), side_calls=len(sides), outputs=counts,
                side=[hex(v) for v in side], banks=snapshots)


def verify(report, data, build, master):
    # Reopen the supplied master, validate its digest and replay both
    # predicates. The UI callback is checked against startup RAM in rom().
    actual = rom(master.read_bytes(), build, data['ui.bin'])
    require(report['rom'] == actual, 'ROM mismatch')
    require(report['passive'] == passive(data, build), 'passive mismatch')
    require(report.keys() == {'passive', 'rom'}, 'unexpected report fields')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('verify', 'run'))
    parser.add_argument('build', choices=BUILDS)
    parser.add_argument('master', type=Path)
    parser.add_argument('root', type=Path)
    args = parser.parse_args()
    data = sealed(args.root, args.build)
    if args.action == 'verify':
        report = json.loads((Path(os.environ['Z6_SCRATCH']) / 'report').read_bytes())
        verify(report, data, args.build, args.master)
        print(json.dumps(report))
        return
    print(json.dumps(dict(passive=passive(data, args.build),
                          rom=rom(args.master.read_bytes(), args.build, data['ui.bin']))))


if __name__ == '__main__':
    main()
