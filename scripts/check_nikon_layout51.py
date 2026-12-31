"""Original W8 descriptor arithmetic, not a physical pixel decoder.

Bind to measured source50 copies and compare both the constructor and
the relative-address window. Only descriptor memory is mapped for ARM.
"""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
from struct import pack, unpack_from

import analyze_frame_producer as frame
import check_nikon_caller51 as caller
import check_nikon_producer50 as stock
import check_nikon_source50 as source
from movie_chroma_stock import SITES as PORT
from movie_worker_resources import SITES as RESOURCES
from unicorn import UC_HOOK_MEM_READ
from unicorn.arm_const import (UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R4,
                               UC_ARM_REG_R5, UC_ARM_REG_R7)

require = stock.require
PITCH, WIDTH, HEIGHT = 3024, 2014, 1130
CAPACITY = 0x1a23e00
FULL = PITCH * HEIGHT * 2
DESC = frame.OBJ + 24
CROPS = [(x, y) for y in range(4) for x in (0, 2, 4, 16)] + [
    (WIDTH-2, 0), (0, HEIGHT-2), (WIDTH-2, HEIGHT-2)]
MODES = [(2, 0, 3024), (1, 0, 3024), (2, 2, 3024), (1, 2, 3024), (2, 0, 2016)]


def check_record(record, index, pitch=3024):
    require(len(record) == 104 and 0 <= index < 4, 'wrong record')
    y = source.BASES[index % 2]
    require(unpack_from('<BB8H2xII', record, 24) == (
        *((1, 2) if pitch == 3024 else (2, 0)), pitch, pitch, WIDTH, HEIGHT,
        WIDTH, HEIGHT, 4, 4, y, y+pitch*HEIGHT), 'W8 shape, crop or bank')


def resources(image, build, lines, boundary):
    """Match records by pointer, chunk, count and resource ID, not pitch.

    Probe the real profile selector on isolated inputs. The control is not
    the current registry; allocation calls, not the profile label, bind it.
    """
    t = frame.Trace(image, frame.BUILDS[build][1])
    end = RESOURCES[build].mode_loop[0]
    tables = []
    for profile in (4, 5):
        t.put(frame.ARG, 'B', profile)
        t.run(end-0x26, stop=end, regs=((UC_ARM_REG_R5, frame.ARG),))
        tables.append(t.cpu.reg_read(UC_ARM_REG_R7))
    table, control = tables
    other, = t.unpack(control+4*0x1a, 'I')
    require(t.unpack(other+16, 'I') == (0xf2d98c00,), 'control profile')
    start = lines.index(f'Case: {build} record'.encode())
    calls = [(i+1, tuple(int(x, 16) for x in lines[i].split()[3:]))
             for i in range(start, boundary-1) if lines[i].startswith(b'FC 0 salloc49 ')]
    owners = {}
    lr = 0x102e884b if build == 'C1.70' else 0x102e853f
    for key, base, n, size in [(0x1b, 0xed0eac00, 6, 0x1c4000),
                               (0x1a, source.BASES[0], 2, CAPACITY),
                               (0x1f, 0xf0fca800, 2, 0x22d400)]:
        ptr, = t.unpack(table+4*key, 'I')
        require(t.unpack(ptr, '6I') == (104, n*size, size, 0, base, 0x700), 'resource extent')
        seen = [(i, r) for i, r in calls if r[14] == lr and r[9] == key]
        require(seen and all(r[1] == n*0x84 and r[4] == ptr and r[7:9] == (n, size)
                             for i, r in seen), 'allocator table differs')
        owners[hex(key)] = dict(address=hex(ptr), base=hex(base), slots=n, capacity=size,
                                end=hex(base+n*size), calls=[i for i, r in seen])
    require(owners['0x1b']['end'] == owners['0x1a']['base'] and
            owners['0x1a']['end'] == owners['0x1f']['base'], 'resource adjacency')
    return dict(tables=list(map(hex, tables)), owners=owners)


def slot_record(lines, number, item, index, pc):
    """The live resource pair written after the constructor, not Y spacing."""
    start = number - 1
    shape = lines[start].split()
    require(shape[:3] == [b'FC', b'0', b'sshape49'] and int(shape[7], 16) == item,
            'foreign constructor')
    latest = {}
    for i, raw in enumerate(lines[start+1:start+40], start+2):
        if raw.startswith(b'FC 0 salloc49 '):
            break
        if raw.startswith(b'L49 '):
            _, _, cpu, writer, addr, n, v = raw.split()
            require(cpu == b'0', 'different CPU')
            stock.remember(latest, int(addr, 16), (i, int(writer, 16), int(n), int(v, 16)))
    else:
        raise ValueError('missing allocation boundary')
    ptr = stock.bytes_at(latest, item+4, 4)
    writer = {0x10308bb4: 0x102cd78e, 0x1030837c: 0x102cd3da}[pc]
    require(all(b and b[0] == ptr[0][0] and b[1:4] == (writer, item+4, 4)
                for b in ptr), 'missing slot owner')
    owner = int.from_bytes(bytes(b[4] for b in ptr), 'little')
    base = source.BASES[index % 2]
    require(owner == item+0x70, 'foreign resource pair')
    for j, value in enumerate((base, CAPACITY)):
        addr = owner+j*4
        stores = stock.bytes_at(latest, addr, 4)
        require(all(b and b[0] == stores[0][0] < ptr[0][0] and
                    b[1:] == (pc, addr, 4, (value >> (k*8)) & 255)
                    for k, b in enumerate(stores)), 'slot bounds')
    require(base + FULL < base + CAPACITY and
            base + CAPACITY == (source.BASES[1] if index % 2 == 0 else 0xf0fca800),
            'overlapping allocation')
    return owner


def transfers(lines, build, setup):
    # The complete 0x68-byte copy to MIPU precedes the two clearing stores.
    # This is not the independent VALUE_QUEUE copy to the IIP job.
    request = int(setup['request'], 16)
    load = 0x1035d1f8 if build == 'C1.70' else 0x1035c2a0
    packed = []
    for index, start in enumerate(setup['constructor_lines']):
        dest = request+0x1ac+index*104
        prefix = f'FC 0 scpy49 {dest:x} '.encode()
        matches = [i for i in range(start, setup['line']) if lines[i].startswith(prefix)]
        require(len(matches) == 1, 'non-unique assignment')
        begin, = matches
        src, size = (int(s, 16) for s in lines[begin].split()[4:6])
        require(size == 104, 'wrong length')
        owner = slot_record(lines, start, src, index, stock.CODE[build][0]+0x524)
        copy = bytearray()
        events = lines[begin+1:begin+53]
        for j in range(0, 26, 4):
            count = min(4, 26-j)
            pc = load + (36 if count == 2 else 12 if j % 8 else 0)
            for k in range(count):
                off = (j+k)*4
                rd, wr = (events[2*j+k+o].split() for o in (0, count))
                require(rd[0] == b'G49' and wr[0] == b'L49' and rd[2] == wr[2] == b'0' and
                        int(rd[3], 16) == pc and int(wr[3], 16) == pc+(8 if pc == load else 4)
                        and int(rd[4], 16) == src+off and int(wr[4], 16) == dest+off
                        and rd[5] == wr[5] == b'4' and rd[6] == wr[6], 'unpaired 104-byte transfer')
                copy.extend(pack('<I', int(rd[6], 16)))
        check_record(copy, index)
        require(unpack_from('<I', copy, 4)[0] == owner, 'foreign slot record')
        after = copy.copy()
        changes = []
        for line, raw in enumerate(lines[begin+53:setup['line']], begin+54):
            if not raw.startswith(b'L49 '):
                continue
            _, _, cpu, writer, addr, n, data = raw.split()
            pos, n = int(addr, 16)-dest, int(n)
            if pos < 104 and pos+n > 0:
                require(cpu == b'0' and 0 <= pos <= 104-n and n <= 8, 'straddling update')
                changes.append((line, pos, int(writer, 16), n, int(data, 16)))
                after[pos:pos+n] = int(data, 16).to_bytes(n, 'little')
        clear = stock.CODE[build][6]+0x198
        require([c[1:] for c in changes] == [(38, clear, 2, 0), (40, clear+4, 2, 0)],
                'unexpected descriptor update')
        packed.append(dict(src=src, dest=dest, owner=owner, copied=begin+1, clears=changes,
                           before=copy.hex(), after=after.hex()))
    require(len(packed) == len({p['owner'] for p in packed}) == 4, 'incomplete backing')
    return packed


def expected(tag, fmt, pitch, base, x, y):
    require((tag, fmt, pitch) in MODES and x % 2 == 0 and
            0 <= x <= WIDTH-2 and 0 <= y <= HEIGHT-2, 'invalid control')
    gap = pitch*HEIGHT
    code = 0x09000001 | (0x200 if tag == 2 else 0) | (0x10000 if fmt == 2 else 0)
    return (base+y*pitch+x, base+gap+(y//tag)*pitch+x,
            gap+pitch*(HEIGHT//tag), code)


def constructor(t, build, index, wide):
    # As in constructor_control, but keep the entire returned object and
    # use each measured base with its original slot capacity.
    t.cpu.mem_write(frame.OBJ, bytes(104))
    t.put(frame.OBJ+4, 'I', frame.POOL)
    t.put(frame.POOL, '2I', source.BASES[index % 2], CAPACITY)
    t.cpu.mem_write(frame.CFG, bytes(0x1000))
    t.put(frame.CFG, 'B', 1)
    t.put(frame.CFG+0xac, 'B', 5 if wide else 1)
    t.put(frame.CFG+0x4d4, '3B', 4, 1, 5)
    t.run(stock.CODE[build][0], frame.OBJ, frame.CFG, 0x1a)
    block = bytes(t.cpu.mem_read(frame.OBJ, 104))
    check_record(block, index, PITCH if wide else 2016)
    return block


def fields(reads, required):
    actual = sorted((offset, n) for _, offset, n in reads)
    require(actual == sorted(required), 'new descriptor access')
    return list(reads)


def matrix(image, build, copies, window):
    origin = PORT[build]
    trace = frame.Trace(image, frame.BUILDS[build][1])
    cpu = trace.cpu
    seed = bytes(cpu.mem_read(window, 64))
    reads = []
    traces = {}
    node = frame.ARG
    wrapper = caller.SITES[build][0]
    cpu.hook_add(UC_HOOK_MEM_READ, lambda machine, kind, a, n, v, user:
                 reads.append((machine.reg_read(UC_ARM_REG_PC), a-DESC, n)), begin=DESC, end=DESC+27)

    def coordinates():
        out = []
        for name, pc, pitch, addr in [('Y', origin.y_origin, 2, 20), ('C', origin.c_origin, 4, 24)]:
            reads.clear()
            trace.run(pc, DESC)
            key = name + str(cpu.mem_read(DESC, 1)[0])
            r = fields(reads, [(0, 1), (pitch, 2), (14, 2), (16, 2), (addr, 4)])
            require(traces.setdefault(key, r) == r, 'different helper branch')
            out.append(cpu.reg_read(UC_ARM_REG_R0))
        return out

    def span(pc, end):
        reads.clear()
        trace.run(pc, stop=end, regs=((UC_ARM_REG_R4, DESC),))
        r = fields(reads, [(0, 1), (2, 2), (8, 2), (20, 4), (24, 4)])
        require(traces.setdefault(hex(pc), r) == r, 'span branch')
        return cpu.reg_read(UC_ARM_REG_R1)

    def port():
        cpu.mem_write(window, seed)
        trace.put(node, '4I', 8 << 8, 0, 0, window)
        cpu.mem_write(0x20100600, bytes([0xa5])*52)
        trace.put(0x2010002c, 'I', 0xffffffff)
        reads.clear()
        trace.run(wrapper, DESC, window)
        r = fields(reads, [(1, 1), (24, 4), (0, 1), (2, 2), (4, 2), (10, 2),
                           (12, 2), (20, 4), (24, 4)])
        require(traces.setdefault('window', r) == r, 'wrapper path')
        trace.run(origin.iip_pack, node, stop=origin.iip_store+12)
        require(trace.unpack(0x2010002c, 'I') == (8,), 'wrong channel')
        return trace.unpack(0x20100600, '13I')

    rows, objects = [], []
    for index, obj in enumerate(copies):
        pre, post = (bytes.fromhex(obj[k]) for k in ('before', 'after'))
        wide = constructor(trace, build, index, True)
        narrow = constructor(trace, build, index, False)
        require(pre[24:] == wide[24:], 'different constructor payload')
        objects.append(dict(wide=wide.hex(), narrow=narrow.hex()))
        base = source.BASES[index % 2]
        for tag, fmt, pitch in MODES:
            data = bytearray(pre if pitch == 3024 else narrow)
            data[24:26] = bytes([tag, fmt])
            cpu.mem_write(frame.OBJ, bytes(data))
            uncut = coordinates()
            size = span(trace.s.span, trace.s.span+44)
            # A different branch computes the +94 span before the optional
            # publisher. Running that slice does NOT assert its gate was on.
            frame94 = caller.SITES[build][4]+0x42
            require(span(frame94, frame94+0x2e) == size, 'different +94 span')
            regs = port()
            require((*uncut, size, regs[0]) == expected(tag, fmt, pitch, base, 4, 4)
                    and regs[1:] == (0x15500, 0, 0, pitch, pitch, 0, 0, 0x046a07de,
                                     0, pitch*HEIGHT, 0, 0), 'wrong interface result')
            if (tag, fmt, pitch) == (1, 2, 3024):
                require(regs == caller.WINDOW, 'live control')
                cpu.mem_write(frame.OBJ, post)
                require(port() == regs and coordinates() == [base, base+stock.GAP],
                        'offset clear is not a packing control')
                cpu.mem_write(frame.OBJ, bytes(data))
            points = []
            for x, y in CROPS:
                trace.put(DESC+10, '4H', 2, 2, x, y)
                pointers = coordinates()
                require(tuple(pointers) == expected(tag, fmt, pitch, base, x, y)[:2],
                        'unexpected address')
                points.append([x, y, *pointers])
            rows.append(dict(index=index, tag=tag, fmt=fmt, pitch=pitch, span=size,
                             words=regs, before=uncut, crops=points))
    return dict(objects=objects, rows=rows, reads=traces)


def touch(addr, length, low, high):
    """Length of a half-open intersection. Excludes an adjacent access."""
    require(length > 0 and 0 <= addr < addr+length <= 2**32, 'invalid transfer')
    return max(0, min(addr+length, high) - max(addr, low))


def recount(tape, base, pixels, first):
    """Sweep the complete IIP tape, including dry traces, not just output 54."""
    masks = [bytearray(PITCH*n) for n in (HEIGHT, HEIGHT//2)]
    other = source.BASES[1-source.BASES.index(base)]
    hits, data, outside = Counter(), Counter(), Counter()
    owner = None
    for kind, a, n, payload, _ in tape:
        if kind == 'O':
            owner = a
        if kind not in ('R', 'W'):
            continue
        require(n == len(payload), 'payload length')
        require(not touch(a, n, base+source.AREA, base+FULL), 'UV continuation accessed')
        require(not touch(a, n, other, other+CAPACITY), 'other W8 slot')
        if not touch(a, n, base, base+CAPACITY):
            outside[(kind, owner, a >> 24)] += n
            continue
        r, x = divmod(a-base, PITCH)
        require(owner == first and kind == 'R' and 0 <= r < HEIGHT*3//2
                and x+n <= WIDTH and payload == pixels[a-base:a-base+n], 'unexpected W8 access')
        p = 'C' if r >= HEIGHT else 'Y'
        pos = (r % HEIGHT)*PITCH+x
        masks[int(p == 'C')][pos:pos+n] = b'\1'*n
        hits[p] += 1
        data[p] += n
    result = {}
    for mask, label, rows in zip(masks, 'YC', (1130, 565)):
        require(mask == (bytes([1])*WIDTH+bytes(PITCH-WIDTH))*rows, 'partial rows or padding')
        result[label] = dict(calls=hits[label], total=data[label], unique=mask.count(1),
                             final_inclusive=hex(base+(HEIGHT if label == 'C' else 0)*PITCH
                                                 +(rows-1)*PITCH+WIDTH-1))
    require((hits['Y'], hits['C'], data['Y'], data['C']) ==
            (46020, 29070, 3222934, 2120172), 'changed transactions')
    return dict(planes=result, last_row=564, continuation_reads=0, continuation_writes=0,
                outside_by_direction_output_high_byte=[
                    [k, w, hex(b), total] for (k, w, b), total in outside.items()])


def historical(build, folder, selection, lines, journal):
    fe, dev, base = selection['fe'], selection['dev'], int(selection['w8'], 16)
    name = f'state50-{fe}.dat.gz'
    data = (folder/name).read_bytes()
    require(source.digest(data) == caller.epochs.hashes(folder/'boot.sha')[name], 'state digest')
    blob = gzip.decompress(data)
    meta, pieces, tape = source.snapshot(blob)
    ns, actual, slot, generation, y, words = meta
    require((ns, actual, generation, y) == (selection['select_ns'], fe, dev, base)
            and words[8] == base, 'wrong selection')
    first = 53 if words[3] % 128 else 49
    start = selection['take_line']-1
    require(lines[start].split() == [s.encode() for s in (
        'R47', 'take', str(ns), '0', str(fe), '0', f'{slot:x}', '2001c7e0', '84000',
        str(dev), *(f'{x:x}' for x in words))], 'different take')
    caller.verify_window(unpack_from('<13I', pieces[0], 0x600), slot, y,
                         [(a, a+stock.GAP) for a in source.BASES]*2, selection)
    # Retain the old same-value publication, cache and terminal checks.
    epoch = dict(take=start+1, set=selection['set_line'], slot=4*selection['bank']+selection['row'],
                 seq=selection['seq'], age_ns=selection['age_ns'])
    tick = dict(t=ns, raw_ns=selection['store_ns'], w8=base, dev=dev, fe=fe)
    ledger = source.journal(journal, build, epoch, tick, words, *map(source.digest, pieces[3:5]))
    source.sweep(source.snapshot(blob)[2], meta, pieces, ledger['outputs'])
    return dict(fe=fe, generation=dev, seq=selection['seq'], bank=selection['bank'],
                ledger=ledger, w3=hex(words[3]),
                row=selection['row'], base=hex(base), first=first, ns=ns,
                **recount(tape, base, pieces[5], first))


def block(lines, row):
    start = f"TP {row['store_ns']} raw {row['fe']}".encode()
    require(lines.count(start) == 1, 'missing or repeated RAW')
    left = lines.index(start)
    right = next(i for i in range(left+1, len(lines))
                 if lines[i].startswith(b'TP ') and b' raw ' in lines[i])
    return lines[left:right]


def common(events):
    # Compare both boots at the same RAW and virtual clock, including dry
    # paths, the selected row, the full sweep and the actual evaluator counts.
    return [s for s in events if s.startswith((b'PX ', b'BY fe ', b'D47 plane ', b'I49 ',
                                                b'R47 path ', b'R47 take ', b'R47 run ',
                                                b'R47 win ')) or
            (s.startswith(b'VF ') and (b' job ' in s or b' store ' in s))]


def dma_pair(events, row, take):
    ns, dev = row['store_ns'], row['dev']
    require(36650000000 <= ns < row['select_ns'] < 37030000000, 'outside observer')
    require([s for s in events if s.startswith(b'F51 ')] == [f'F51 {ns} 1 0 {dev} 0'.encode()],
            'MIPU bank or generation')
    require(events.count(take) == 1, 'selection count')
    left = events.index(f'F51 {ns} 1 0 {dev} 0'.encode())
    right = events.index(take)
    writes = []
    slot = 0
    for i, line in enumerate(events):
        if line.startswith(b'D51 '):
            require(slot < 2 and left < i < right, 'early, late or repeated DMA')
            _, t, a, n, status = line.split()
            writes.append((int(t), int(a, 16), int(n), int(status)))
        elif line.startswith(b'VF ') and b' store ' in line:
            require(slot < 2 and left < i < right, 'store outside frame')
            base = source.BASES[slot]
            source.check_rows(writes, base, ns)
            require(line == (f'VF {ns} store {dev} {slot} {base:x} {base+stock.GAP:x} '
                             '3024 2014 1130 565').encode(), 'different DMA owner')
            writes.clear()
            slot += 1
        elif line.startswith(b'C51 '):
            raise ValueError('CPU alias or unknown store')
    require(slot == 2 and not writes, 'incomplete pair')


def match_boot(build, folder, seal, previous, lines):
    result = caller.live(build, folder, seal, previous)
    hashes = caller.epochs.hashes(folder/'seals.sha')
    recorded = (folder/'points.log').read_bytes().splitlines()
    for row in previous['selected']:
        name = f"regs-{row['fe']}.bin"
        require(source.digest((folder/name).read_bytes()) == hashes[name] == row['registers'],
                'different MIPU registers')
        old, new = block(lines, row), block(recorded, row)
        require(common(old) == common(new), 'boot clocks, planes or evaluators diverged')
        dma_pair(new, row, lines[row['take_line']-1])
        result[str(row['fe'])] = dict(raw_ns=row['store_ns'], dev=row['dev'],
                                      rows_per_slot=[1695, 1695], cpu_stores=0,
                                      dma_bytes_per_slot=WIDTH*(HEIGHT+HEIGHT//2))
    return result


def analysis(build, master, folder, live=None):
    image = master.read_bytes()
    controls = stock.constructor_control(build, image)
    info = caller.run(build, master, folder)
    data = (folder/'points.log').read_bytes()
    require(source.digest(data) == caller.epochs.hashes(folder/'seals.sha')['points.log'], 'points')
    lines = data.splitlines()
    bounds = resources(image, build, lines, info['setup']['constructor_lines'][0])
    copies = transfers(lines, build, info['setup'])
    grid = matrix(image, build, copies, int(info['rom']['window'], 16))
    journal = data.decode().splitlines()
    samples = [historical(build, folder, r, lines, journal) for r in info['selected']]
    record = dict(build=build, master=stock.digest(image), load_base=hex(frame.BASE),
                  seal=caller.PINS[build][0], controls=controls, copies=copies,
                  grid=grid, samples=samples, caller=info, resources=bounds)
    if live:
        record['repeat'] = match_boot(build, Path(live[0]), live[1], info, lines)
    return record


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=caller.PINS)
    parser.add_argument('master', type=Path)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--live', nargs=2, metavar=('FOLDER', 'SEAL'))
    args = parser.parse_args()
    print(json.dumps(analysis(args.build, args.master, args.folder, args.live), sort_keys=True))
