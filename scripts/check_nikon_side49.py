"""Reconstruct selected mode-21 SIDE nodes, allocation epochs and record bytes."""
import argparse
from bisect import bisect_left
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
from typing import NamedTuple

from check_nikon_cold import require
import check_nikon_nef48_owner as owner
from check_nikon_nef48_side import GAP, SERIES, publication, role
from run_w8_full_movie import MASTERS


class Event(NamedTuple):
    line: int
    ns: int
    cpu: int
    tag: str
    r: tuple


class Access(NamedTuple):
    line: int
    ns: int
    cpu: int
    pc: int
    addr: int
    size: int
    value: int


def unique(rows, label):
    rows = list(rows)
    require(len(rows) == 1, f'{label}: got {len(rows)}')
    return rows[0]


def stamp(e):
    return dict(line=e.line, ns=e.ns, cpu=e.cpu)


def replay(events, addr, size):
    """Last observed access per byte in trace order, never timestamp order."""
    data = bytearray(size)
    last = [None] * size
    for e in events:
        for i in range(max(e.addr, addr), min(e.addr + e.size, addr + size)):
            require(i - e.addr < 8, 'unobserved high bytes')
            data[i - addr] = (e.value >> (8 * (i - e.addr))) & 255
            last[i - addr] = e
    require(all(last), 'incomplete byte coverage')
    return bytes(data), last


def word(data, i):
    return int.from_bytes(data[i:i+4], 'little')


def same_issue(issued, released, start, stop):
    """Absence of the initial return is UNKNOWN, not implicit ownership."""
    earlier = [e.line for e in issued if e.line < start]
    if not earlier:
        return None
    return not any(earlier[-1] < e.line < stop for e in issued + released)


class Trace:
    def __init__(self, path, build, expected):
        self.build = build
        self.pool, self.job = SERIES[build][3:5]
        self.lines, self.ticks = [], []
        self.events = defaultdict(list)
        self.access = defaultdict(list)
        self.alloc = defaultdict(list)
        self.free = defaultdict(list)
        allocating, releasing = {}, {}
        self.fe = {}
        digest = sha256()
        ns = None
        active = False
        with path.open('rb') as f:
            for n, raw in enumerate(f, 1):
                digest.update(raw)
                self.lines.append('')
                if raw.startswith(b'Case: '):
                    active = raw.decode().strip() == f'Case: {build} record'
                if not active:
                    continue
                if raw.startswith(b'T49 '):
                    ns = int(raw.split()[1])
                    continue
                if raw.startswith(b'FC '):
                    v = raw.split()
                    require(v[1] in (b'0', b'1') and len(v) == 18, 'incomplete register probe')
                    tag = v[2].decode()
                    if tag.endswith(('47', '48')):
                        self.lines[-1] = raw.decode().strip()
                    if ns is not None or tag in ('sdelta49', 'salloc49', 'sret49'):
                        e = Event(n, ns, int(v[1]), tag, tuple(int(x, 16) for x in v[3:]))
                        self.events[tag].append(e)
                        self.track(e, allocating, releasing)
                elif raw.startswith(b'U49 '):
                    raise ValueError('unsupported CPU access')
                elif raw.startswith((b'L49 ', b'G49 ')):
                    kind, t, cpu, pc, a, width, val = raw.split()
                    m = Access(n, int(t), int(cpu), int(pc, 16), int(a, 16), int(width), int(val, 16))
                    for page in range(m.addr >> 8, ((m.addr + m.size - 1) >> 8) + 1):
                        self.access[kind, page].append(m)
                elif raw.startswith((b'R47 ', b'TP ', b'D47 ', b'BY fe ', b'N48 range ')):
                    self.lines[-1] = raw.decode().strip()
                    v = raw.split()
                    if v[0] == b'TP' and v[2] == b'iip':
                        self.ticks.append(n)
                    if v[:2] == [b'BY', b'fe']:
                        fe, dev, mask, used, compared, errors = map(int, v[2:])
                        require(dev not in self.fe and mask == 15 and used in (1, 2, 4, 8)
                                and compared == 3435200 and not errors, 'missing FE check')
                        self.fe[dev] = fe
                ns = None
        require(digest.hexdigest() == expected, 'changed trace')

    def track(self, e, allocating, releasing):
        r = e.r
        sp = e.cpu, r[13]
        if e.tag == 'salloc49':
            allocating[sp] = e
        elif e.tag == 'sret49':
            start = allocating.pop((e.cpu, r[13]+16), None)
            if start and r[0]:
                self.alloc[r[0]].append((start, e))
        elif e.tag == 'ssvc49':
            releasing[sp] = e
        elif e.tag == 'sfreeret49':
            start = releasing.pop(sp, None)
            if start and r[14] == start.r[14] and not r[0]:
                self.free[start.r[1]].append((start, e))

    def between(self, tag, lo, hi):
        rows = self.events[tag]
        return rows[bisect_left(rows, (lo+1,)):bisect_left(rows, (hi,))]

    def memory(self, kind, addr, size, lo, hi):
        result = set()
        for page in range(addr >> 8, ((addr+size-1) >> 8)+1):
            events = self.access[kind, page]
            for e in events[bisect_left(events, (lo+1,)):bisect_left(events, (hi,))]:
                if e.addr < addr+size and e.addr+e.size > addr:
                    result.add(e)
        return sorted(result)

    def interval(self, start, end):
        if not start:
            return None
        require(start.line < end.line and start.ns <= end.ns, 'event order')
        return dict(iip=bisect_left(self.ticks, end.line)-bisect_left(self.ticks, start.line+1),
                    us=(end.ns-start.ns)/1000)

    def store(self, addr, value, start, stop):
        event = unique(self.memory(b'L49', addr, 4, start.line, stop), 'store or overlap')
        require(event.addr == addr and event.size == 4 and event.value == value
                and event.cpu == start.cpu, 'wrong stored word')
        return event


def queue(t, obj, call, copy):
    """Follow an actual committed node, not an earlier insert of an equal pointer."""
    header = t.pool + 0x70
    pop = unique((e for e in t.between('spop49', call, copy.line)
                  if e.cpu == copy.cpu and e.r[6] == header), 'SIDE pop')
    node = pop.r[4]
    require(node and pop.r[5] == obj and pop.r[13]+16 == copy.r[13], 'wrong queue return')
    drops = [e for e in t.between('sdrop49', 0, pop.line) if e.r[5] == node]
    drop = drops[-1]
    require(call < drop.line and drop.r[4] == header and drop.cpu == pop.cpu and
            drop.r[13]+16 == pop.r[13], 'wrong node removal')
    first = drops[-2].line if len(drops) > 1 else 0
    commit = unique((e for tag in ('stail49', 'shead49') for e in t.between(tag, first, pop.line)
                     if e.r[4] == node), 'node lifetime')
    require(commit.tag == 'stail49' and commit.line < drop.line and
            commit.r[5:7] == (header, obj), 'unmatched insertion')
    push = unique((e for e in t.between('spush49', first, commit.line)
                   if e.cpu == commit.cpu and e.r[:2] == (header, obj) and
                   e.r[13] == commit.r[13]+16), 'SIDE producer')
    entry = unique((e for e in t.between('stailin49', push.line, commit.line)
                    if e.cpu == push.cpu and e.r[:2] == (header, obj) and
                    e.r[13] == push.r[13]), 'tail caller')
    require(entry.r[14] == (0x102ce4dd if t.build == 'C1.70' else 0x102ce129),
            'foreign caller')
    ref, _ = replay(t.memory(b'L49', node+8, 4, entry.line, commit.line), node+8, 4)
    require(word(ref, 0) == obj and not t.memory(b'L49', node+8, 4, commit.line, drop.line),
            'node payload replaced')
    t.store(header+8, commit.r[1], commit, commit.line+2)
    t.store(header+8, drop.r[0], drop, drop.line+2)
    return commit, dict(header=hex(header), node=hex(node), push=stamp(push),
                        commit=stamp(commit), drop=stamp(drop), pop=stamp(pop),
                        age=t.interval(commit, copy))


def copied(t, obj, dst, start, end, load):
    """Demand all 0x68 source and destination bytes and no late record overlap."""
    reads = t.memory(b'G49', obj, 0x68, start.line, end.line)
    writes = t.memory(b'L49', dst, 0x68, start.line, end.line)
    source, src = replay(reads, obj, 0x68)
    record, out = replay(writes, dst, 0x68)
    require(source == record and all(a.line < b.line and a.cpu == b.cpu == start.cpu
                                     for a, b in zip(src, out)), 'different copied bytes')
    require(not t.memory(b'L49', dst, 0x68, end.line, load.line),
            'record overlap after copy')
    require(word(record, 0x2c) == load.r[6], 'different record Y')
    return dict(sha256=sha256(record).hexdigest(), w=word(record, 0x22) & 65535,
                h=word(record, 0x24) & 65535, y=hex(word(record, 0x2c)),
                uv=hex(word(record, 0x30)), first_read=reads[0].line,
                last_write=writes[-1].line)


def window(t, turn):
    """Only activity after primary take and before the next evaluation pass."""
    at = turn['line']
    dev = int(t.lines[at-1].split()[9])
    require(t.fe.get(dev) == turn['turn'], 'different FE generation')
    stop = next(i for i in range(at, len(t.lines)) if t.lines[i].startswith('R47 take '))
    lines = t.lines[at:stop]
    require(lines.count('R47 win 2 1 0 33b900 2880 2880 1920 1080') == 1,
            'different terminal')
    path = unique((s.split() for s in lines if s.startswith('R47 path 54 ')), 'W2 path')
    runs = [s.split() for s in lines if s.startswith('R47 run ') and s.split()[3:5] == ['54', '2']]
    if path[3] == '0':
        require(not runs and path[7] == 'window', 'ambiguous refusal')
        return dict(refused=int(path[8]))
    run = unique(runs, 'W2 run')
    y = turn['dst']['y']
    require(path[3:7] == ['1', '2', '8', '0'] and int(run[2]) == turn['stamp'] and
            run[5] == '0' and [int(v, 16) for v in run[6:8]] == [y, y+GAP] and
            list(map(int, run[8:12])) == [2880, 1080, 2880, 2880] and run[14] == '0',
            'different W2 source or layout')
    rows = tuple(map(int, run[12:14]))
    require(rows in ((1080, 1080), (0, 0)), 'partial plane')
    if rows[0]:
        require(lines.count(f'D47 emit {dev} {y:x} {y+GAP:x}') == 1, 'missing emit')
    ranges = []
    if rows[0] and role(y) == 'W2':
        for plane in (y, y+GAP):
            target = f"N48 range {turn['stamp']} {plane} 3110400 0 1080"
            require(lines.count(target) == 1, 'missing full transfer')
            ranges.append(at+1+lines.index(target))
        require(ranges[0] < ranges[1] < at+1+lines.index(' '.join(run)), 'wrong plane order')
    return dict(y_rows=rows[0], uv_rows=rows[1], uv=hex(y+GAP), measured_ranges=ranges)


def frame(t, obj, commit, copy):
    """Frame+A0 is independent of frame+94. Do not equate release entry with free."""
    top = len(t.lines)
    slot = next(e for e in t.between('sfr49', commit.line, top)
                if e.cpu == commit.cpu and e.r[0] == obj)
    fr = slot.r[4]
    require(slot.line < copy.line, 'missing A0 assignment')
    result = dict(frame=hex(fr), assign=stamp(slot), sp=hex(slot.r[13]), age=None)
    half = unique((e for e in t.between('spop49', commit.line, slot.line)
                   if e.cpu == slot.cpu and e.r[6] == t.pool+0x50), 'A0 source')
    require(half.r[5] == obj and half.r[13]+0x28 == slot.r[13], 'wrong frame producer')
    result['frame_pop'] = stamp(half)
    original = next(e for e in reversed(t.events['spop49']) if e.line < commit.line and
                    e.cpu == slot.cpu and e.r[6] == t.pool+0x10)
    require(original.r[5] == obj, 'different original object')
    swap = unique((e for e in t.between('sswap49', original.line, commit.line)
                   if e.cpu == slot.cpu and e.r[5] == t.pool), 'replacement')
    replace = unique((e for e in t.between('stail49', swap.line, commit.line)
                      if e.cpu == slot.cpu and e.r[5] == t.pool+0x10), 'replacement commit')
    require(swap.r[4] == obj and replace.r[6] == swap.r[0], 'wrong replacement')
    result.update(original=stamp(original), swap=stamp(swap), replacement=hex(swap.r[0]))
    if swap.r[0] != obj:
        mark = unique((e for e in t.between('smark49', swap.line, replace.line)
                       if e.cpu == slot.cpu and e.r[4] == obj and e.r[0] == 1), 'release mark')
        result['mark'] = stamp(mark)
    end = next((e.line for e in t.between('sfr49', slot.line, top) if e.r[4] == fr), top)
    release = [e for e in t.between('srel49', slot.line, end) if e.r[4] == fr]
    if not release:
        return result
    r = unique(release, 'A0 release')
    require(r.r[0] == obj, 'different A0 reference')
    clear = unique((e for e in t.between('sclr49', r.line, end) if e.r[4] == fr), 'A0 clear')
    flag = unique((e for e in t.between('sflag49', r.line, clear.line)
                   if e.cpu == r.cpu and e.r[4] == obj), 'release flag')
    require(r.cpu == clear.cpu and clear.r[13] == r.r[13] == flag.r[13]+8 and
            clear.r[5] == 0, 'different release task')
    result.update(release=stamp(r), clear=stamp(clear), flag=flag.r[0])
    masks = [(e.line, e.r[4], e.r[6]) for e in t.between('wmask49', slot.line, r.line)
             if e.r[5] == fr]
    after = [e for e in t.between('wafter49', slot.line, r.line) if e.r[5] == fr]
    require(len(masks) == len(after) == 2 and masks[0][1] == 3 and
            masks[1][1] == after[0].r[4] and after[1].r[4] == 0 and
            all(n < a.line and a.r[6] == mask and a.r[4] == old & ~mask
                for (n, old, mask), a in zip(masks, after)), 'frame ownership transition')
    dispose, dtor = (unique((e for e in t.between(tag, after[-1].line, r.line)
                             if e.r[0] == fr), tag) for tag in ('wdispose49', 'wdtor49'))
    require(dispose.line < dtor.line and dispose.cpu == dtor.cpu == r.cpu and
            dispose.r[13] == dtor.r[13]+8 == r.r[13]+24, 'wrong disposer')
    result.update(owner_before_mask=masks, dispose=stamp(dispose), destructor=stamp(dtor))
    t.store(fr+0xa0, obj, slot, r.line)
    t.store(fr+0xa0, 0, clear, clear.line+2)
    if flag.r[0]:
        free = unique((e for e in t.between('sfree49', r.line, clear.line)
                       if e.cpu == r.cpu and e.r[0] == obj), 'descriptor free')
        begin, finish = unique(((a, b) for a, b in t.free[obj]
                                if free.line < a.line < b.line < clear.line), 'free result')
        require(free.r[13:] == begin.r[13:] == (r.r[13], 0x10266f27 if t.build == 'C1.70'
                                               else 0x10266deb), 'different free caller')
        child = unique((e for e in t.between('sfree49', flag.line, free.line)
                        if e.cpu == r.cpu and e.r[4] == obj), 'object+4 free')
        _, child_done = unique(((a, b) for a, b in t.free[child.r[0]]
                                if child.line < a.line < b.line < free.line), 'child result')
        result.update(child=hex(child.r[0]), child_return=stamp(child_done),
                      free=stamp(free), returned=stamp(finish), age=t.interval(finish, copy)
                      if finish.line < copy.line else None)
    return result


def issue(t, obj, start, end):
    head = unique((e for e in t.between('sheap49', start.line, end.line)
                   if e.cpu == start.cpu and e.r[4]+8 == obj), 'allocation header')
    low = unique((e for e in t.between('wallocret49', head.line, end.line)
                  if e.cpu == start.cpu and e.r[0] == obj), 'allocation result')
    store = t.store(obj-4, head.r[0], head, low.line)
    require(head.r[0] & 1 and low.r[4] == head.r[4] and low.r[13] == head.r[13]
            and store.pc == (0x10118914 if t.build == 'C1.70' else 0x101188e0),
            'wrong allocator store')
    return dict(id=end.line, header=store.line, ns=end.ns, cpu=end.cpu,
                sp=hex(start.r[13]), lr=hex(start.r[14]), size=start.r[1])


def other_writer(t, obj, commit, copy, last):
    """Distinguish a neighbouring companion or header from a constructor."""
    writer = last[0]
    if t.build != 'C1.70' or writer.pc not in (0x103092fa, 0x10118914):
        return None
    require(len(set(last[:4])) == 1 and writer.addr == obj+0x2c and writer.size == 4,
            'partial Y from another object')
    if writer.pc == 0x103092fa:
        base = obj+0x28
        first = unique(t.memory(b'L49', base, 4, writer.line-2, writer.line), 'first STRD word')
        require(first.pc == writer.pc and first.cpu == writer.cpu and first.addr == base,
                'different companion pair')
        before, after = commit.line, first.line
        kind = 'companion'
    else:
        base = obj+0x30
        before, after = writer.line-1, copy.line
        kind = 'header'
    a, b = unique(((a, b) for a, b in t.alloc[base] if before < b.line < after), kind)
    evidence = issue(t, base, a, b)
    if kind == 'companion':
        require(evidence['size'] == 8, 'not an eight-byte companion')
        evidence.update(first_word=hex(first.value))
    else:
        require(evidence['header'] == writer.line, 'not the observed header')
    return dict(kind=kind, base=hex(base), issue=evidence)


def epoch(t, obj, commit, copy):
    # A serial is a measured allocation-return line, not a constructor count.
    before = [b for a, b in t.alloc[obj] if b.line < commit.line]
    first = before[-1].line if before else 0
    history = [issue(t, obj, a, b) for a, b in t.alloc[obj] if first <= b.line < copy.line]
    caller = '0x102664ef' if t.build == 'C1.70' else '0x102663b3'
    require(first and history[0]['size'] == 0x68 and history[0]['lr'] == caller,
            'no initial SIDE allocation')
    released = [b for a, b in t.free[obj] if first < b.line < copy.line]
    # Absolute same-address history and the current allocation's lifetime
    # are different. Include a release before the last issue in the former.
    prior = [b for a, b in t.free[obj] if b.line < copy.line]
    previous = prior[-1] if prior else None
    changes = [e for e in t.between('base48', first, copy.line) if e.r[0] == obj]
    chain = []
    for i, base in enumerate(changes):
        stop = changes[i+1].line if i+1 < len(changes) else copy.line
        uv = unique((e for e in t.between('uv48', base.line, stop)
                     if e.cpu == base.cpu and e.r[0] == obj), 'UV constructor')
        require(uv.r[2:5] == base.r[2:5], 'different constructor geometry')
        chain.append(dict(**stamp(base), w=base.r[4], h=base.r[2], y=hex(base.r[1]),
                          uv=hex(uv.r[1]), uv_line=uv.line))
    wide = [c for c in chain if c['uv_line'] < commit.line]
    require(wide and wide[-1]['w'] == 1920 and wide[-1]['h'] == 1080, 'not programmed for wide SIDE')
    queued, _ = replay(t.memory(b'L49', obj+0x22, 4, first, commit.line), obj+0x22, 4)
    pair, _ = replay(t.memory(b'L49', obj+0x2c, 8, first, commit.line), obj+0x2c, 8)
    require(word(queued, 0) == 1920+(1080 << 16) and role(word(pair, 0)) == 'W2' and
            word(pair, 4) == word(pair, 0)+GAP and hex(word(pair, 0)) == wide[-1]['y'] and
            hex(word(pair, 4)) == wide[-1]['uv'], 'wrong descriptor at enqueue')
    stores = t.memory(b'L49', obj+0x2c, 8, wide[-1]['line'], copy.line)
    data, last = replay(stores, obj+0x2c, 8)
    for e in t.between('sshape49', commit.line, copy.line):
        if e.r[4] != obj:
            continue
        y = t.store(obj+0x2c, e.r[0], e, e.line+2)
        require(y.pc == (0x10308a2a if t.build == 'C1.70' else 0x103081f2), 'alternate Y')
        chain.append(dict(**stamp(e), y=hex(y.value), alternate=True))
    chain.sort(key=lambda c: c['line'])
    same = same_issue([b for a, b in t.alloc[obj]], prior, commit.line, copy.line)
    changed = [e for e in stores if e.line > commit.line and
               e.addr < obj+0x30 and e.addr+e.size > obj+0x2c]
    return dict(allocated=first or None, issues=history, frees=[stamp(e) for e in released],
                other_writer=other_writer(t, obj, commit, copy, last),
                enqueue_y=hex(word(pair, 0)), enqueue_uv=hex(word(pair, 4)),
                first_y_store=changed[0].line if changed else None,
                same_issue=same, previous=stamp(previous) if previous else None,
                free_age=t.interval(previous, copy), constructors=chain,
                y=hex(word(data, 0)), uv=hex(word(data, 4)),
                last_byte_lines=[e.line for e in last],
                writes=[dict(**stamp(e), addr=hex(e.addr), pc=hex(e.pc), size=e.size,
                             value=hex(e.value)) for e in stores])


def analyse(t, turns, tick):
    turn = turns[tick]
    fe = turn['turn']
    result = owner.provenance(t.lines, t.build, turns, fe)
    obj, record = int(result['source'], 16), int(result['record'], 16)
    cpu, start, stop = (turn['dst'][k] for k in ('cpu', 'call_line', 'line'))
    def pick(tag, test):
        return unique((e for e in t.between(tag, start, stop) if e.cpu == cpu and test(e.r)), tag)
    copy = pick('scpy49', lambda r: r[:3] == (record, obj, 0x68))
    done = pick('sdone49', lambda r: r[4:6] == (t.pool, record))
    load = pick('slotout48', lambda r: r[0] == 2 and r[1]+0x68*(r[4]-1) == record)
    require(copy.line < done.line < load.line, 'wrong callback order')
    shadow = t.store(load.r[5]+8, load.r[6], load, stop)
    require(shadow.pc == (0x102bf7a6 if t.build == 'C1.70' else 0x102bf3f2), 'shadow writer')
    data = copied(t, obj, record, copy, done, load)
    result.update(iip=tick, copy=stamp(copy), record_bytes=data, row=(fe-1) % 4, shadow=stamp(shadow),
                  output=window(t, turn), w8=hex(turn['src']['y']))
    if result['path'] == 'pop48':
        commit, result['queue'] = queue(t, obj, start, copy)
        lifetime = epoch(t, obj, commit, copy)
        require((lifetime['y'], lifetime['uv']) == (data['y'], data['uv']),
                'different source words at copy')
        result.update(epoch=lifetime, owner=frame(t, obj, commit, copy))
        released = result['owner'].get('returned')
        if released and released['line'] < copy.line:
            require(not lifetime['same_issue'] and released in lifetime['frees'],
                    'free not bound to the queued allocation')
            require(released['line'] < result['queue']['drop']['line'],
                    'release after removal')
    return result


def audit(folder, master, expected, last):
    fixture = json.loads((folder/'fixture.json').read_text())
    build = fixture['build']
    require(sha256(master.read_bytes()).hexdigest() == fixture['master'] == MASTERS[build],
            'wrong master')
    t = Trace(folder/'points.log', build, expected)
    turns = publication(t.lines, build, 34190000000)
    rows = [analyse(t, turns, tick) for tick in turns if turns[tick]['turn'] <= last]
    require([r['fe'] for r in rows] == list(range(8, last+1)), 'incomplete preview')
    first = rows[1]
    terminal = unique((e for e in t.events['sdelta49'] if e.ns is not None
                       and e.r[5] == t.job+0x410), 'wide terminal')
    require(first['record_bytes']['last_write'] < terminal.line < first['shadow']['line'] and
            terminal.r[:4] == (0, GAP, int(first['y'], 16), 2880) and
            terminal.r[1]+terminal.r[2] == int(first['record_bytes']['uv'], 16),
            'terminal is not the first wide pair')
    return dict(build=build, log=expected, terminal=dict(**stamp(terminal),
                source=hex(terminal.r[5]), delta=hex(terminal.r[1])), rows=rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('master', type=Path)
    parser.add_argument('--log-sha256', required=True)
    parser.add_argument('--last', type=int, default=128)
    args = parser.parse_args()
    print(json.dumps(audit(args.folder, args.master, args.log_sha256, args.last)))
