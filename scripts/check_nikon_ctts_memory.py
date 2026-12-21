"""Find the first observed CTTS fill; fresh #83, memory observer or lower OPEN."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import check_nikon_ctts_origin as ct
from check_nikon_ctts_origin import require
from relink_nikon_ctts import PINS

TABLE, OFFSET, SIZE = 0xfe3c64a8, 0x2a0ca8, 54*8
CTX, SEED, RAM = TABLE-OFFSET, 0x04008fe8, 0x80100000
FILL = {'C1.70': (0x105507f8, 0x10623e6d), 'C1.62': (0x1054cc34, 0x106242fd)}
MASTER = 'expeed6.mas.as'
BANK = 'expeed6.ram'


def source(parts, errors, whole):
    """The OR of all transaction errors is not the status of our slice."""
    require(len(parts) == SIZE//8, 'incomplete slice')
    for pos, part in enumerate(parts):
        pa = SEED + OFFSET + 8*pos
        require(part == ['expeed6.periph04', f'{pa:x}', f'{pa-0x4040000:x}',
                         str(pos*8), '8', '0', '8'], 'wrong source, position, status or data')
    require(whole == 4 and errors == [['expeed6.xdmac', f'{a:x}', '4', '4']
                                     for a in range(0x4251000, 0x4252000, 4)], 'unexpected read fault')
    return dict(first_pa=SEED+OFFSET, last_exclusive=SEED+OFFSET+SIZE, transactions=len(parts),
                bank=parts[0][0], successful_ff_bytes=SIZE, read_status=0,
                entire_read_status=whole, errors_outside=len(errors))


def mapping(record, site, va, data):
    """Emitted only after translated RAM and virtual debug reads agree."""
    sram = va == SEED
    off = va - (0x4000000 if sram else RAM)
    words = [int.from_bytes(data[i:i+4], 'little') for i in (0, 8, len(data)-4)]
    require(record[1:] == [str(site), '1', f'{va:x}', f'{va:x}', '1', 'cpu-secure-memory-1',
                            'expeed6.sram04' if sram else BANK, f'{off:x}', str(len(data)),
                            str(data.count(255)), str(data.count(0)), *[f'{w:x}' for w in words]],
            'wrong translation, site, owner or byte populations')
    return int(record[0])


def workspace(blocks):
    for base, length in blocks:
        require(length > 0 and base+length <= 2**32, 'invalid workspace')
    touching = [(i, base, length) for i, (base, length) in enumerate(blocks)
                if base < CTX+0xadf000 and base+length > CTX-0x800]
    require(touching == [(3, CTX-0x800, 0xadf800)], 'overlap or foreign workspace')


def exits(changes, sentinels, maps, attach, header):
    """Changes can fall between CT hooks; do not infer a per-store timestamp."""
    require(changes and changes[0] == (maps[1][0]+1, 424, 6)
            and changes[-1][1:] == (0, 351) and changes[-1][0] <= header,
            'missing first or last sampled change')
    # Several changes may collapse into one CPU exit. Each measured
    # population must be reachable in order, not a second zero seed.
    populations = iter((ff, zeros) for _, ff, zeros in maps)
    last = attach
    for stamp, ff, zeros in changes:
        require(last < stamp and (ff, zeros) in populations, 'impossible exit population')
        last = stamp
    # Context pointer installs at attachment, three marker words change
    # at their own exits, then the pointer clears after serialization.
    f = 'ffffffff'
    transitions = [(f, f, f), ('0', f, f), ('0', '0', f),
                   ('0', '1000000', f), ('0', '1000000', '0')]
    expected = [['0', 'fe3c64a8', f, *tr, f] for tr in transitions]
    expected.append(['0', '0', *expected[-1][2:]])
    require([row[4:] for row in sentinels] == expected and
            [int(row[0]) for row in sentinels[:2]] == [attach+1, changes[0][0]]
            and all(int(row[0]) in {item[0] for item in changes} for row in sentinels[1:-1])
            and int(sentinels[-1][0]) > header, 'wrong context or sentinel transitions')


def memory(lines, build):
    """A single record process. Match the entire measured prefix, not any FF."""
    events = [s.split() for s in lines if s.startswith(('MF ', 'CT '))]
    i = 0

    def take(name, expected=None):
        nonlocal i
        require(i < len(events) and events[i][:2] == ['MF', name], f'expected {name} at {i}')
        payload = events[i][2:]
        i += 1
        require(expected is None or payload == expected.split(), f'wrong {name} at {i}')
        return payload

    take('init', f'{MASTER} {BANK} 0 0 0 0')
    allocations, blocks = [], []
    for index in range(5):
        row = take('args')
        require(len(row) == 8 and row[:3] == ['86', '1', str(index)], 'workspace sequence')
        base, length = [int(v, 16) for v in row[3:5]]
        blocks.append((base, length))
        allocations.append(mapping(take('map'), 86, TABLE, bytes(SIZE)))
    workspace(blocks)
    entry = take('args')
    require(entry[:6] == '87 1 0 fe125800 adf000 0'.split() and len(entry) == 8
            and int(entry[-1], 16) == FILL[build][1], 'different fill call')
    rr = mapping(take('map'), 87, TABLE, bytes(SIZE))
    require(allocations == sorted(allocations) and 0 < allocations[0] <= allocations[-1] < rr,
            'workspace chronology')
    take('seed', '1 4008fe8 1 adf000 0 fe125800')
    require(mapping(take('map'), 89, SEED, bytes(16)) == rr, 'different seed slice')
    take('xd', f'{rr} {MASTER} 1 11109003 4008fe8 fe125800 adf000')
    errors = [take('err') for _ in range(1024)]
    parts = [take('part') for _ in range(SIZE//8)]
    take('before', '432 0 0')
    take('dma', f'{rr} {BANK} fe125800 adf000 0 0')
    result = take('result', f'{rr} 4 0 432 1 ff ff ff ff')
    origin = source(parts, errors, int(result[1]))
    take('window', f'{rr+1} 1 432 0')
    exit_row = take('rr')
    require(exit_row[:2] == [str(rr+1), '1'] and exit_row[4:] == ['0', '0']+['ffffffff']*5,
            'initial FF at wrong boundary')
    take('pass', '80 1 2a0ca8 fe3c64a8 446aa8 fe125800 ea60')
    attach = mapping(take('map'), 80, CTX, bytes(16))
    require(attach > rr and mapping(take('map'), 80, TABLE, b'\xff'*SIZE) == attach, 'wrong attach')
    take_ct = events[i:]
    require(take_ct and take_ct[0][:5] == ['CT', '80', '1', 'fe125800', 'fe3c64a8'],
            'detached CTTS')
    # CT.verify checks the individual operations against the actual movie.
    # Predict the map summaries at each *pre* (82) and *post* (84) boundary.
    data = bytearray(b'\xff'*SIZE)
    previous = attach
    transitions, changes, sentinels, maps = [], [], [], []
    cursor = 0
    for j, event in enumerate(take_ct):
        if event[:2] in (['MF', 'window'], ['MF', 'rr']):
            require(int(event[2]) >= previous, 'backwards CPU exit')
            previous = int(event[2])
            require(event[3] == '1', 'unexpected CPU at transition')
            if event[1] == 'rr':
                sentinels.append(event[2:])
            else:
                require(len(event) == 6 and len(transitions) >= 2, 'premature change')
                changes.append((previous, int(event[4]), int(event[5])))
            continue
        if event[:2] == ['MF', 'map']:
            require(j+1 < len(take_ct) and take_ct[j+1][:2] == ['CT', event[3]], 'unbound read')
            continue
        require(event[0] == 'CT', 'unexpected writer, fault or event')
        site = int(event[1])
        if site == 82:
            cursor = int(event[5], 16)-TABLE
            data[cursor+4:cursor+8] = int(event[7], 16).to_bytes(4, 'little')
        if site == 84:
            value = (int.from_bytes(data[cursor:cursor+4], 'big')+1) & 0xffffffff
            data[cursor:cursor+4] = value.to_bytes(4, 'big')
        if site in (82, 84, 85):
            require(take_ct[j-1][:2] == ['MF', 'map'], 'missing read')
            stamp = mapping(take_ct[j-1][2:], site, TABLE, data)
            require(stamp >= previous, 'backwards table read')
            previous = stamp
            transitions.append(stamp)
            if site != 85:
                maps.append((stamp, data.count(255), data.count(0)))
    require(len(transitions) == 54+81+1 and transitions[0] > attach, 'not a complete 20 s lever trace')
    exits(changes, sentinels, maps, attach, transitions[-1])
    return dict(changed_exits=1+len(changes), sentinel_exits=1+len(sentinels),
                table_va_pa=TABLE, master_offset=TABLE-RAM, context_va_pa=CTX, as_index=1,
                address_space='cpu-secure-memory-1', bank=BANK, registrations=len(allocations),
                workspace_index=3, workspace_rr=allocations[3], fill_rr=rr, first_ff_exit=rr+1,
                fill_pc=FILL[build][0], seed_pa=SEED, read=origin, write_status=0, matched_bytes=SIZE,
                attach_rr=attach, first_offset_rr=transitions[0], first_count_rr=transitions[1],
                header_rr=transitions[-1], checked_update_maps=len(transitions))


def compare(parent, control, capture, build):
    require(len({p.resolve() for p in (parent, control, capture)}) == 3, 'self-comparison')
    original, movie = ct.PINS[build, 'after_wide']
    digests, records = [], []
    for directory, binary in zip((parent, control, capture), (ct.PARENT, ct.PARENT, PINS['memory'])):
        raw = directory.with_suffix('.log').read_bytes()
        rows = raw.decode().splitlines()
        fixture = json.loads((directory/'replay/fixture.json').read_text())
        data = (directory/'replay/record/DSC_0001.MOV').read_bytes()
        require(fixture == json.loads(rows.pop()) and fixture['binary'] == binary
                and fixture['build'] == build and fixture['schedule'] == 'after_wide'
                and sha256(data).hexdigest() == fixture['final']['DSC_0001.MOV'] == movie,
                'wrong run, executable or movie')
        require(not any(s.startswith(('LN fault', 'MF fault')) for s in rows), 'read fault')
        marker = f'Case: {build} record'
        require(rows.count(marker) == 1, 'ambiguous recording')
        if binary == ct.PARENT:
            require(not any(s.startswith(('CT ', 'MF ')) for s in rows), 'instrumented control')
        projected = [s for s in rows if not s.startswith(('CT ', 'MF ')) and ' s of wall time for ' not in s]
        records.append((projected, dict(fixture, binary=ct.PARENT)))
        digests.append(sha256(raw).hexdigest())
    require(original == digests[0] and len(set(digests)) == 3 and records[0] == records[1] == records[2],
            'self or changed parent projection')
    lines = rows[rows.index(marker)+1:]
    result = ct.analyze([s for s in lines if s.startswith('CT ')], data, build, dict(schedule='after_wide'))
    return dict(result, projection_rows=len(projected), observer=binary, parent=original,
                control=digests[1], capture=digests[2], memory=memory(lines, build))


def lower(build, master):
    """Observe the original host bridge, including Uc writes outside guest hooks."""
    from unittest.mock import patch
    from unicorn import Uc, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_PC, UC_ARM_REG_LR
    from movie_file_backend import SITES, DiskTasks
    table = 0x93000800+OFFSET
    map_ram, write, fill = Uc.mem_map, Uc.mem_write, DiskTasks._dma_fill
    events, stores = [], []

    def store(cpu, access, address, size, value, unused):
        require(events[-1] == 'attach', 'unexpected guest store')
        stores.append((address-table, size, value, cpu.reg_read(UC_ARM_REG_PC)))

    def observe(cpu, pc, width, unused):
        if pc == SITES[build].workspace_set:
            if cpu.reg_read(UC_ARM_REG_R0) != 3:
                return
            require(cpu.reg_read(UC_ARM_REG_R1) == 0x93000000 and cpu.reg_read(UC_ARM_REG_R2) == 0xadf800,
                    'wrong lower workspace')
            events.append('workspace')
        else:
            events.append('attach')
        require(not any(cpu.mem_read(table, SIZE)), 'nonzero lower memory')

    def mapping_hook(cpu, base, size, *args, **kwargs):
        result = map_ram(cpu, base, size, *args, **kwargs)
        if base <= table < base+size:
            require((base, size) == (0x93001000, 0xadf000) and not any(cpu.mem_read(table, SIZE)),
                    'wrong map')
            events.append('map')
            cpu.hook_add(UC_HOOK_MEM_WRITE, store, begin=table, end=table+SIZE-1)
            for pc in (SITES[build].workspace_set, ct.PC[build][0]):
                cpu.hook_add(UC_HOOK_CODE, observe, begin=pc, end=pc)
        return result

    def writing(cpu, base, data):
        if base < table+SIZE and base+len(data) > table:
            require(base == 0x93000800 and len(data) == 0xadf000 and events[-1] == 'fill'
                    and cpu.reg_read(UC_ARM_REG_PC) == FILL[build][0] and not any(data[OFFSET:OFFSET+SIZE]),
                    'wrong host writer')
            events.append('host_write')
        return write(cpu, base, data)

    def filling(task, cpu, pc, width, unused):
        if cpu.reg_read(UC_ARM_REG_R2) == 0xadf000:
            require((pc, cpu.reg_read(UC_ARM_REG_LR)) == FILL[build] and cpu.reg_read(UC_ARM_REG_R0) == 0
                    and cpu.reg_read(UC_ARM_REG_R1) == 0x93000800, 'wrong lower call')
            events.append('fill')
        return fill(task, cpu, pc, width, unused)

    with patch.object(Uc, 'mem_map', mapping_hook), patch.object(Uc, 'mem_write', writing), \
            patch.object(DiskTasks, '_dma_fill', filling):
        rows, data = ct.control(build, master)
    result = ct.analyze(rows, data, build, dict(schedule='lower_open'))
    require(events == ['map', 'workspace', 'fill', 'host_write', 'attach'] and
            ct.parse(rows)[0].table == table and [v[:3] for v in stores[:2]] ==
            [(4, 4, 0xbb0b0000), (0, 4, 0x1000000)], 'unexpected lower sequence')
    return dict(result, sequence=events, first_guest_pc=stores[0][3], table=table,
                mapped_base=0x93001000, host_write_bytes=0xadf000, guest_stores=len(stores))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=FILL)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--cold', nargs=3, type=Path, metavar=('PARENT', 'FRESH', 'MEMORY'))
    modes.add_argument('--master', type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error('assertions required')
    report = compare(*args.cold, args.build) if args.cold else lower(args.build, args.master)
    print(json.dumps(report, indent=2))
