"""Bound FHD card planes independently of AVC work buffers (offline only)."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct

from analyze_frame_input import NATIVE_ENCODER
import analyze_frame_producer as rom
from check_nikon_cold import require
from check_nikon_packet_order import sites, witnesses
from run_w8_full_movie import PC


CARD, SLOT, GAP = 0x8d000000, 0x339800, 0x1ffe00
WORK = 0x2fd000
SMALL = 0x88edf000
ARCHIVE = {
    'C1.70': ('3a397ad811ce9d558df4523dfa7ed3bf1fc20b15ce63c3890bb30a559ad334e8',
              '42396564d9c187e45ff42e5cfb8f1ac540a596ce2221dc11d3bcefc985f67a13'),
    'C1.62': ('6a776d6fa1122113d4725ec7ce048d4d3cf14f7c8dd52075a84928d4a8d66ec4',
              '1207808591dfac8ef63f309740f2b8c35f66d752101171bde5b1560bad1f4e93'),
}


def interval(base, shift, rows, pitch, active, allocation):
    lo, hi = allocation
    first = base + shift
    last = first + (rows-1)*pitch
    require(0 <= lo <= base <= first and 0 < active <= pitch and rows > 0
            and last+active <= hi <= 1 << 32, 'plane outside allocation')
    return first, last, last+active


def planes(words, allocations, adapter):
    """Independent byte addresses; never apply the source shift to adapter output."""
    tag, fmt, py, pc, width, storage, w, h, dx, dy, pad, y, c = struct.unpack(
        '<BB9H2I', struct.pack('<7I', *words))
    require((tag, fmt, py, pc, width, storage, w, h, dy, pad) ==
            (2, 0, 1920, 1920, 1920, 1088, 1920, 1080, 0, 0), 'unexpected FHD layout')
    spans = [interval(base, dx, rows, pitch, w, allocation)
             for base, rows, pitch, allocation in zip((y, c), (h, h//2), (py, pc), allocations)]
    require(len(allocations) == 2 and
            list(adapter) == [h << 16 | w, spans[0][0], py, spans[1][0], pc], 'different adapter')
    return spans


def card_slot(index, biased, y, pre, c):
    """Operands just before the paired store, including the two alignment biases."""
    base = CARD+index*SLOT
    require(biased == base+511 and y == biased & ~511 and
            pre == y+1920*(1088+4)+255 and c == pre & ~255, 'constructor alignment')
    bounds = ((y, c), (c, base+SLOT))
    y_span = interval(y, 0, 1080, 1920, 1920, bounds[0])
    c_span = interval(c, 0, 540, 1920, 1920, bounds[1])
    require(y_span[1:] == (base+2071680, base+2073600)
            and c_span[1:] == (base+3131520, base+3133440)
            and c+544*1920 == base+3141120 <= bounds[1][1], 'different final row')
    return bounds


def distinct(card_end, base, size, setup):
    require(size >= 3*WORK+0x8000 and 0 < base < base+size <= 1 << 32
            and tuple(setup) == (base+WORK, base+2*WORK), 'different AVC work area')
    require(card_end <= base or base+size <= CARD, 'AVC work aliases card')


def replay(image, build):
    """Bounded Thumb slices, synthetic addresses only. No picture memory."""
    require(__debug__ and sha256(image).hexdigest() == rom.BUILDS[build][0], 'wrong EG')
    s, e = rom.BUILDS[build][1], NATIVE_ENCODER[build]
    trace = rom.Trace(image, s)
    frame = trace.construct(1, False, 0)
    require((frame['gap'], frame['span_by_tag'], frame['slot_bytes']) ==
            (GAP, GAP+544*1920, SLOT), 'different storage')
    # Non-contiguous, reversed bases and non-zero shift distinguish independent loads.
    words = list(trace.unpack(rom.OBJ+0x18, '7I'))
    words[3] |= 16 << 16
    words[5:] = [0x60000000, 0x50000000]
    trace.put(rom.STACK+0x28, '7I', *words)
    trace.run(s.adapter, stop=s.adapter+0x4e)
    adapter = trace.unpack(rom.STACK+12, '5I')
    planes(words, [(v, v+SLOT) for v in words[5:]], adapter)

    # Platform registration, work-area split and the two setup slot calculations.
    ctx, = trace.unpack(e.setup+0x22c, 'I')
    table, = trace.unpack(e.buffers+0x6e, 'I')
    for address in (ctx, table):
        trace.cpu.mem_map(address & ~4095, 4096)

    def skip_cache(cpu, pc, width, unused):
        cpu.reg_write(rom.UC_ARM_REG_PC, cpu.reg_read(rom.UC_ARM_REG_LR))

    trace.cpu.hook_add(rom.UC_HOOK_CODE, skip_cache, begin=e.cache_maintenance, end=e.cache_maintenance)
    trace.run(e.buffers, 0, 0x80000000, 0xc000000)
    trace.put(rom.CFG+0x66, 'B', 1)
    for size, accepted in ((0x8fefff, 0), (0x8ff000, 1)):
        trace.run(e.buffers, 3, 0xba000000, size)
        trace.run(e.preset_caller-0x1ac, rom.CFG, rom.ARG)
        require(trace.cpu.reg_read(rom.UC_ARM_REG_R0) == accepted, 'work bound')
    output = trace.unpack(rom.ARG, '8I')
    require(output[2:] == (0xba000000, WORK, 0xba000000+WORK, 2*WORK,
                           0xba000000+3*WORK, 0x8000), 'work split')
    trace.cpu.mem_write(ctx+0x30, bytes(trace.cpu.mem_read(rom.ARG, 32)))
    trace.run(e.setup+0xfa, stop=e.setup+0x12e,
              regs=((rom.UC_ARM_REG_R6, 0), (rom.UC_ARM_REG_R9, ctx+12)))
    distinct(CARD+SLOT, output[2], size, trace.unpack(ctx+0x50, '2I'))
    return dict(constructor=frame, independent_shift=adapter, work=output)


def clip(lines, owners, build):
    i = int(build == 'C1.62')
    site = rom.BUILDS[build][1].pooled+0x9a
    by_y, by_record, writes, reads, outside, slots, queued, pops = {}, {}, [], [], [], [], [], []
    tags = {sites(i)['pop']: 'pop'}
    observed = {h['pos']: h for h in witnesses(lines, tags) if h['tag'] == 'pop'}
    syncs, terminal, pending, path = 0, False, None, None
    for pos, line in enumerate(lines):
        r = line.split()
        if r[0] == 'LE':
            pc, c, pre, y, _, obj, _, _, biased, *_ = [int(x, 16) for x in r[4:]]
            require(pc == site and obj+24 not in by_record, 'constructor')
            by_y[y] = card_slot(len(by_y), biased, y, pre, c)
            by_record[obj+24] = (y, c)
        elif r[0] == 'TP' and r[2] == 'stop':
            require(len(queued) < len(owners), 'unmatched enqueue')
            event = owners[len(queued)]
            words = event[7]
            y, c = words[5:]
            require(event[3:7] == [1, 0, 0, 0] and event[8] == words+[0]
                    and by_record.get(event[2]) == (y, c) and words[3] == 1080, 'foreign owner or shift')
            adapter = [0x4380780, y, 1920, c, 1920]
            planes(words, by_y[y], adapter)
            queued.append(adapter)
        elif pos in observed:
            h = observed[pos]
            require(h['cpu'] == 1 and h['regs'][4] == 1 and len(pops) < len(queued)
                    and h['regs'][7] == len(pops) % 3 and h['ptr'] == h['regs'][13]+0x30
                    and h['data'] == queued[len(pops)], 'unexpected 20-byte pop')
            pops.append(h['data'])
        elif r[0] == 'TP' and r[2] == 'slot':
            group, inner = divmod(len(slots), 6)
            rank = (2, 0, 1)[inner//2]
            index = 32*(group % 2)+4*(inner//2)+inner % 2
            require(len(pops) >= 3*(group+1) and int(r[4]) == index
                    and int(r[5]) == pops[group*3+rank][1+2*(inner % 2)], 'wrong input or bank')
            slots.append(int(r[5]))
        elif r[0] == 'PX' and r[2] == 'path':
            require(path is None, 'W1 path without commit')
            path = r
        elif r[0] == 'PX' and r[2] == 'w1':
            y, c = [int(x, 16) for x in r[6:8]]
            require(path == ['PX', r[1], 'path', r[3], '1', *r[6:8], '1920', '1080', '1920', '1920']
                    and r[8:12] == ['0', '0', '2073600', '1036800'] and c == y+GAP, 'W1 shape')
            path = None
            if y not in by_y:
                require(y in range(SMALL, SMALL+0x144000, 0x36000), 'unknown non-card W1')
                outside.append([int(r[1]), y, c])
            else:
                writes.append(y)
        elif r[0] == 'TP' and r[2] == 'sync':
            require(not terminal and pending is None and int(r[3]) == syncs, 'unaccounted IDR or sync')
            terminal = r[4] == '1'
            if not terminal:
                if syncs % 15 == 0:
                    pending = (syncs, int(r[1])//10**6)
                syncs += 1
        elif r[0] == 'PX' and r[2] == 'read':
            n, idx = map(int, r[3:5])
            y, c = [int(x, 16) for x in r[5:7]]
            require(pending == (n, int(r[1])) and n == len(reads)*15 and idx == (len(reads)%2)*32 and r[7:9] == ['0', '0']
                    and y in by_y and slots[2*n:2*n+2] == [y, c], 'unbound IDR')
            reads.append((y, c))
            pending = None
    require(terminal and path is None and writes and reads and len(queued) == len(owners) and
            len(pops) == (syncs//3+2)*3 and len(slots) == 2*len(pops), 'missing observations')
    return dict(constructed=len(by_y), enqueued=len(queued), programmed=len(pops),
                bank_groups=len(slots)//6, card_w1=len(writes), other_w1=outside, idrs=reads)


def bind_session(trailer, events, build):
    # The pinned GDB emitter prints one json.dumps list with a newline per event.
    digest = sha256()
    for event in events:
        digest.update((json.dumps(event)+'\n').encode())
    cfg = json.loads(trailer)
    require(cfg.get('build') == build and cfg.get('master') == rom.BUILDS[build][0]
            and cfg.get('case') == 'record' and cfg.get('final', {}).get('events.jsonl') ==
            digest.hexdigest(), 'foreign events or run')


def observe(raw, events, image, build, setup=None):
    """Use one authenticated boot; never merge LE or queue owners from other sessions."""
    require(sha256(image).hexdigest() == rom.BUILDS[build][0], 'wrong master')
    i = int(build == 'C1.62')
    small = (0x11993e38, 0x1197b4f0)[i]
    require(struct.unpack_from('<6I', image, small-rom.BASE) ==
            (0x80, 0x144000, 0x36000, 0, SMALL, 0x700), 'different small-slot row')
    sections, owners, hooks, ordered = [], [], {}, []
    registers, stale, selected = {}, [], None
    opened = False
    for j, e in enumerate(events):
        if e[0] == 'start':
            require(not opened, 'overlapping recordings')
            opened = True
            owners.append([])
        elif e[0] == 'joined':
            require(opened, 'unmatched closing')
            opened = False
        elif e[0] == 'owner':
            require(opened and j and events[j-1] == ['enqueue', 1], 'owner outside accepted queue')
            owners[-1].append(e)
    require(not opened, 'unfinished recording')
    stop = ' stop 1 %d 0' % PC['enqueue'][i]
    pop = 'SC35 %x ' % sites(i)['pop']
    trailer = ''
    for line in raw:
        trailer = line
        if line.startswith('RS set '):
            r = line.split()
            offset = int(r[3], 16)-0x2204
            if 0 <= offset < 512 and offset % 64 == 0:
                require(r[4] == '4', 'short W1 register')
                registers[offset//64] = (int(r[5], 16), int(r[2]), len(sections))
        elif line.startswith('RS take '):
            r = line.split()
            if r[3] == '0':
                selected = (int(r[2]), int(r[4]), int(r[5]), int(r[6], 16))
        elif line.startswith('FC ') and '46 ' in line:
            r = line.split()
            if r[2].endswith('46'):
                require(len(r) == 18, 'partial allocation probe')
                v = [int(x, 16) for x in r[3:]]
                hooks.setdefault(r[2], []).append(v)
                if r[2] == 'lookup46' and v[3] == CARD:
                    ordered.append(('lookup', v[1], v[4], v[5], v[9]))
                if r[2] == 'seed46' and v[2] == (0xc235ec10, 0xc235bfd0)[i]:
                    ordered.append(('seed', v[0], v[1], v[3]))
        elif line.startswith('LE ') and line.split(' ', 4)[3] == '19':
            v = [int(x, 16) for x in line.split()[5:]]
            ordered.append(('store', v[4], v[2]))
            if v[2] == CARD:
                sections.append([])
            sections[-1].append(line)
        elif (line.startswith(pop) or
              (line.startswith('TP ') and (line.endswith(stop) or ' slot 1084 ' in line or ' sync ' in line)) or
              (line.startswith('PX ') and (' w1 ' in line or ' read ' in line or
                                           (' path ' in line and line.split()[4] == '1')))):
            require(sections, 'records before pool')
            if registers and line.startswith('PX ') and ' w1 ' in line:
                r = line.split()
                ns, turn, row, y = selected
                value, when, epoch = registers[row]
                require(ns//10**6 == int(r[1]) and turn == int(r[3]) and row == (turn-1) % 8
                        and value == y == int(r[6], 16) and when < ns, 'different row provenance')
                if y < CARD:
                    require(epoch < len(sections), 'not a retained W1 row')
                    stale.append([len(sections), row, when, ns, y])
            sections[-1].append(line)
    bind_session(trailer, events, build)
    require(len(sections) == len(owners) > 0, 'different pool epochs')
    clips = [clip(lines, group, build) for lines, group in zip(sections, owners)]
    result = dict(clips=clips, setup='BLOCKED', retained_rows=stale if registers else None)
    if setup is not None:
        result.update(allocation(hooks, clips, setup, ordered))
    return result


def allocation(hooks, clips, setup, ordered):
    require(len(clips) == 1, 'expected a single new recording')
    registered = [r[1:3] for r in hooks.get('buffers46', []) if r[0] == 3 and r[2]]
    require(registered and len(hooks.get('split46', [])) == 1, 'missing work area')
    base, size = registered[-1]
    split = hooks['split46'][0]
    require(split[:4] == [base, base+WORK, WORK, 3*WORK] and split[5] == 2*WORK, 'wrong split')
    pools = [r for r in hooks.get('pool46', []) if r[0] == SLOT*r[7] and r[7]]
    require(len(pools) == 1 and pools[0][7] >= clips[0]['constructed'], 'pool size')
    total, count = pools[0][0], pools[0][7]
    distinct(CARD+total, base, size, setup)
    stores = [r[0:2] for r in hooks.get('store46', []) if r[0] in (0x404, 0x408)]
    require(stores == [[0x404, setup[0]], [0x408, setup[1]]], 'different setup writes')
    require(pools[0][4] == 0x2c and len(ordered) == 3*clips[0]['constructed'], 'pool provenance')
    for j in range(clips[0]['constructed']):
        lookup, store, seed = ordered[3*j:3*j+3]
        y = CARD + j*SLOT
        require(lookup == ('lookup', y, SLOT, count, j) and store == ('store', seed[1], y)
                and seed == ('seed', store[1], j, SLOT), 'different slot, owner or order')
    small = [r for r in hooks.get('lookup46', []) if r[3] == SMALL]
    require({r[1] for r in small} == set(range(SMALL, SMALL+0x144000, 0x36000)) and
            all(r[4:6] == [0x36000, 6] for r in small), 'different small-slot population')
    return dict(setup=list(setup), platform=[base, size], pool=[CARD, total, SLOT, count],
                seeded=len(ordered)//3, small_lookups=len(small))


def archive(folder, image, build):
    points, events = folder/'points.log', folder/'events.jsonl'
    seals = (sha256(points.read_bytes()).hexdigest(), sha256(events.read_bytes()).hexdigest())
    require(seals == ARCHIVE[build], 'foreign stage-45 archive')
    with points.open() as stream:
        return observe((line.rstrip() for line in stream if
                        line.startswith(('LE ', 'TP ', 'PX ', 'SC35 ', 'FC ', 'RS ', '{'))),
                       [json.loads(s) for s in events.read_text().splitlines()], image, build)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=ARCHIVE)
    parser.add_argument('master', type=Path)
    parser.add_argument('guest45', type=Path)
    args = parser.parse_args()
    stock = args.master.read_bytes()
    print(json.dumps(dict(build=args.build, rom=replay(stock, args.build),
                          menu45=archive(args.guest45, stock, args.build)), sort_keys=True))
