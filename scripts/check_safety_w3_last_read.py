"""Reconcile W3 active spans, later writes and bounded IIP reads. Offline only."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
from typing import NamedTuple

import check_w8_row_selection as live

TRACE = live.TRACE.with_name('safety-w3-last-read.json')
ENTRY = struct.Struct('<QQIIII')
STORE = 1 << 31
# Active geometry and C offset for the four scheduled channel-0 outputs.
GEOMETRY = {1: (1920, 1080, 0x1ffe00), 2: (1920, 1080, 3389696),
            3: (1024, 576, 1233920), 4: (1024, 576, 790528)}
WATCH = (0xedb82c00, 0xef5a6a00, 0xed2aec00, 0xcff54400)


class Output(NamedTuple):
    turn: int
    win: int
    ns: int
    y: int
    c: int
    width: int
    height: int

    @property
    def spans(self):
        size = self.width*self.height
        return (self.y, self.y+size), (self.c, self.c+size//2)


def overlap(a, b):
    return max(0, min(a[1], b[1])-max(a[0], b[0]))


def next_writes(outputs):
    """First later logged IIP output touching each active plane, not the pitch gap."""
    result = {}
    for i, current in enumerate(outputs):
        if current.win != 3:
            continue
        for plane, span in enumerate(current.spans):
            hit = None
            for other in outputs[i+1:]:
                count = [overlap(span, s) for s in other.spans]
                if any(count):
                    hit = (other.turn, other.win, *count)
                    break
            result[current.turn, plane] = hit
    return result


def census(outputs):
    later = next_writes(outputs)
    groups = Counter()
    split = []
    for out in outputs:
        if out.win != 3:
            continue
        y, c = [later[out.turn, p] for p in (0, 1)]
        if y is None:
            assert c is None
            groups['end'] += 1
            continue
        n, w, ny, nc = y
        assert n > out.turn and (ny, nc) == (589824, 0)
        assert c and c[0] >= n
        if w == 4:
            assert c[0] > n
            split.append([out.turn, n, c[0], hex(out.y)])
        else:
            assert y[:2] == c[:2]
        assert c[1] in (2, 3) and c[2:] == ((294912, 0) if c[1] == 2 else (0, 294912))
        groups[f'w{w}'] += 1
    return dict(first=[groups[k] for k in ('w2', 'w3', 'w4', 'end')], split=split)


def output(path, row):
    ns, ch, n, sweep, w, rc = map(int, row[2:8])
    assert (ch, sweep, rc) == (0, 0, 0)
    assert path[:5] == ['PX', str(ns//1000000), 'path', str(n), str(w)]
    y, c = [int(x, 16) for x in path[5:7]]
    width, height, pitch, chroma = map(int, path[7:])
    assert (width, height, c-y) == GEOMETRY[w] and pitch == chroma == width
    item = Output(n, w, ns, y, c, width, height)
    assert (int(row[8], 16), int(row[9], 16)) == (y, item.spans[1][1])
    assert list(map(int, row[10:])) == [width*height*3//2, 0]
    return item


def eligible(value):
    addr = int(value, 16)
    return addr >= 0x80000000 and addr % 128 == 0


def inspect(root, name, reference):
    """Do not combine a log, flash or recovered movie with another session."""
    build = 'C1.62' if name.endswith('162') else 'C1.70'
    case = 'ordinary' if name == 'mixed' else 'plain'
    folder = root/'runs'/name/case
    with (folder/'flash.img').open('rb') as flash:
        flash.seek(0x20000)
        data = flash.read(38750138 if build == 'C1.70' else 38637882)
    assert sha256(data).hexdigest() == live.MASTERS[build]
    record, detail = live.capture(root, name)
    assert record == reference[name]
    _, block = (root/(name+'.log')).read_text().split(f'Case: {build} {case}\n')
    lines = [s for s in block.splitlines() if s.startswith(('PX ', 'RS ', 'BY '))]
    rows = [s.split() for s in lines]
    raws = [i for i, r in enumerate(rows) if r[2] == 'raw']
    takes = [r for r in rows if r[1] == 'take']
    # Across the entire selected case, not just the marked recording.
    assert takes and all(r[9] == '0' for r in takes)
    assert not any(r[1] == 'out' and r[6] == '6' for r in rows)
    for old in ('cfdd2200', 'cff54400', 'd00d6600'):
        assert {r[6] for r in rows if r[1] == 'out' and r[8] == old and r[7] == '0'} == {
            '2', '3', '4', '5'}
    marked = rows[raws[0]:raws[-1]]
    outs = [output(marked[i-1], r) for i, r in enumerate(marked) if r[1] == 'out']
    assert [r[3:5] for r in marked if r[2] == 'path'] == [
        [str(x.turn), str(x.win)] for x in outs]
    assert len(outs) == len({(x.turn, x.win) for x in outs})
    if name == 'check162':
        m = detail['turns'][25]['memory']
        assert m['base'] == 'ed0eac00' and int(m['base'], 16) not in WATCH
        assert m['bytes'] == [0]*7+[5343538, 0]
    selected = [r for r in marked if r[1] == 'take']
    assert [(int(r[4]), int(r[7], 16)) for r in selected if eligible(r[7]) and eligible(r[10])] == [
        (x.turn, x.y) for x in outs if x.win == 3]
    # The tracked MIPU develops do not overlap an active marked W3 destination.
    for x in outs:
        if x.win == 3:
            assert x.spans[1][1] <= int(live.DEST[0][0], 16)
    stats = census(outs)
    stats.update(w3=sum(x.win == 3 for x in outs), marked=len(selected), takes=len(takes),
                 eligible_w3=sum(eligible(r[7]) for r in selected),
                 log_events=sha256('\n'.join(lines).encode()).hexdigest())
    # A W3 tag in the CFF54400 watch cannot be from any marked W3 here.
    window = (0xcff54400, 0xcff54400+2**22)
    assert not any(overlap(s, window) for x in outs if x.win == 3 for s in x.spans)
    tagged = [[int(r[2]), int(r[7]), int(r[8])] for r in marked
              if r[:2] == ['BY', 'mem'] and int(r[4], 16) == window[0] and int(r[7])]
    if tagged:
        earlier = [r for r in rows[:raws[0]] if r[1] == 'out' and r[6] == '3'
                   and overlap((int(r[8], 16), int(r[9], 16)), window)]
        assert earlier and all(r[3] == '1' for r in earlier)
    stats['pre_marked_tags'] = tagged
    stamps = [int(r[2]) for r in rows if r[0] == 'RS']
    assert stamps == sorted(stamps) and 0 < stamps[0] < stamps[-1] <= 34_000_000_000
    return stats, outs, detail['turns'], block


class LastWrites:
    """Retain surviving W3 byte spans, not leases. Missing coverage stays unknown."""
    def __init__(self):
        self.live = []
        self.overwritten = {}
        self.completed = {}
        self.short = 0
        self.reads = {}
        self.observed = defaultdict(list)
        self.sources = Counter()

    def write(self, lo, hi, owner, event):
        remaining = []
        for a, b, prev in self.live:
            if b <= lo or a >= hi:
                remaining.append((a, b, prev))
                continue
            self.overwritten.setdefault(prev, event)
            if a < lo:
                remaining.append((a, lo, prev))
            if b > hi:
                remaining.append((hi, b, prev))
        if owner is not None:
            if remaining and remaining[-1][1:] == (lo, owner):
                lo = remaining.pop()[0]
            remaining.append((lo, hi, owner))
            self.completed[owner] = event[0]
        self.live = remaining

    def read(self, lo, hi, event):
        hits = 0
        for a, b, key in self.live:
            if b <= lo or a >= hi:
                continue
            length = min(b, hi)-max(a, lo)
            hit = (*event, max(a, lo), length)
            row = self.reads.setdefault(key, [0, hit, hit])
            self.sources[event[1], event[2], key[0], key[1]] += length
            self.observed[key].append((max(a, lo), min(b, hi)))
            row[0] += length
            row[2] = hit
            hits += length
        return hits


def walk(data, outputs, turns):
    """Match the interleaved bus journal one row at a time in callback order."""
    history = LastWrites()
    consumers = [0]*5
    tagged = Counter()
    seen = set()
    low = min(o.y for o in outputs if o.win == 3)
    high = max(o.spans[1][1] for o in outputs if o.win == 3)
    index = offset = writes = seq = 0
    assert data and len(data) % ENTRY.size == 0
    for seq, (ns, addr, size, rc, n, word) in enumerate(ENTRY.iter_unpack(data), 1):
        win = word & ~STORE
        assert rc == 0 and size > 0 and index < len(outputs)
        item = outputs[index]
        assert (n, win, ns) == (item.turn, item.win, item.ns)
        if n not in seen:
            seen.add(n)
            consumers = [0]*5
        event = (seq, n, win)
        if word & STORE:
            plane = int(offset >= item.height)
            row = offset if not plane else offset-item.height
            assert size == item.width and addr == item.spans[plane][0]+row*size
            key = (n, plane) if win == 3 else None
            history.write(addr, addr+size, key, event)
            offset += 1
            writes += 1
            if offset == item.height*3//2:
                if win == 1:
                    assert turns[n]['memory']['consumers'] == consumers
                index += 1
                offset = 0
        else:
            hits = history.read(addr, addr+size, event) if addr < high and addr+size > low else 0
            if size < 64:
                history.short += 1
            else:
                consumers[win] += size
                base = int(turns[n]['W8'], 16)
                if (win in (1, 3) and 'memory' in turns[n] and base in WATCH and
                        base <= addr and addr+size <= base+2**22):
                    tagged[n] += hits
    assert index == len(outputs) and not offset
    # Compare against an independently collected pair of active-range intersections.
    for key, hit in next_writes(outputs).items():
        if hit is None:
            assert key not in history.overwritten
        else:
            assert history.overwritten[key][1:] == hit[:2]
    return history, tagged, seq, writes


def coverage(spans):
    """Count each touched byte once, even after overlapping or repeated reads."""
    end = count = 0
    for lo, hi in sorted(spans):
        assert 0 <= lo < hi
        count += max(0, hi-max(lo, end))
        end = max(end, hi)
    return count


def between(data, start, stop, spans):
    """Reads strictly between one-based write indices; include already replaced Y."""
    totals = [0, 0]
    part = memoryview(data)[start*ENTRY.size:(stop-1)*ENTRY.size]
    for _, addr, size, _, _, word in ENTRY.iter_unpack(part):
        if not word & STORE:
            for p, span in enumerate(spans):
                totals[p] += overlap((addr, addr+size), span)
    return totals


def journal(path, outputs, turns, block):
    raw = path.read_bytes()
    checksums = re.findall(r'^WR3 (\d+) ([0-9a-f]{64})$', block, re.M)
    assert [int(n) for n, _ in checksums] == [x.turn for x in outputs if x.win == 3]
    checksums = {int(n): h for n, h in checksums}
    history, tagged, count, writes = walk(raw, outputs, turns)
    ledger, split_reads = [], []
    for item in outputs:
        n = item.turn
        if item.win != 3:
            continue
        row = [n, hex(item.y), checksums[n]]
        for p in (0, 1):
            key = n, p
            observed = history.reads.get(key)
            changed = history.overwritten.get(key)
            plane = [0, 0, None, None, None, None, None]
            if observed:
                total, first, last = observed
                assert not changed or last[0] < changed[0]
                plane = [total, coverage(history.observed[key]), *first[:2], *last[:3]]
            row.append([*plane, *(changed or [None, None, None]), history.completed[key]])
        ledger.append(row)
        y, c = row[3:]
        if y[8] != c[8]:
            split_reads.append([n, *between(raw, y[7], c[7], item.spans)])
    assert len(history.completed) == 2*len(ledger)
    traffic = []
    for reader, win, source in sorted({k[:3] for k in history.sources}):
        traffic.append([reader, win, source, history.sources[reader, win, source, 0],
                        history.sources[reader, win, source, 1]])
    by = [[n, a, turns[n]['memory']['bytes'][2]] for n, a in tagged.items() if a]
    assert all(a == b for _, a, b in by)
    return dict(sha256=sha256(raw).hexdigest(), records=count, writes=writes,
                short_reads=history.short, w3_hashes=len(set(checksums.values())),
                hash_chain=sha256(''.join(checksums.values()).encode()).hexdigest(),
                turn_ns=[v['ns'] for v in turns.values()], ledger=ledger, reads=traffic, by=by,
                split_reads=split_reads)


def validate_cases(cases):
    expected = {'good': [8, 30, 2, 6], 'complement': [10, 30, 1, 6],
                'mixed': [10, 31, 1, 7], 'unshifted': [8, 29, 3, 6],
                'base162': [6, 34, 0, 6], 'check162': [6, 34, 0, 6]}
    assert set(cases) == set(expected)
    prior = json.loads(live.TRACE.read_text())
    for name, run in cases.items():
        assert run['first'] == expected[name] and sum(run['first']) == run['w3']
        assert len(run['split']) == run['first'][2]
        assert run['marked'] == prior[name]['takes']
        assert run['eligible_w3'] == dict(good=48, complement=49, unshifted=51,
                                          mixed=51, check162=47, base162=47)[name]
        assert re.fullmatch('[a-f0-9]{64}', run['log_events'])
        for start, y, c, base in run['split']:
            assert 0 < start < y < c <= run['marked'] and eligible(base)
        if name.endswith('162'):
            assert not run['pre_marked_tags']
        else:
            assert run['split'][0] == [4, 7, 16, '0xed7fac00']
            assert run['pre_marked_tags'] == [[13 if name == 'mixed' else 5, 2706637, 2636469]]
    assert sum(r['marked'] for r in cases.values()) == 384
    assert sum(r['takes'] for r in cases.values()) == 5430
    assert sum(r['eligible_w3'] for r in cases.values()) == 293


def validate_journal(name, row, case):
    """Check the reduced ledger against the separate transfer and read censuses."""
    assert name in ('mixed', 'check162')
    records = row['records']
    assert 0 < row['writes'] < records and 0 < row['short_reads'] < records-row['writes']
    assert re.fullmatch('[a-f0-9]{64}', row['sha256'])
    times = row['turn_ns']
    assert 0 < times[0] < times[-1] < 34_000_000_000
    assert len(times) == case['marked'] and all(i < j for i, j in zip(times, times[1:]))
    ledger = row['ledger']
    turns = [r[0] for r in ledger]
    hashes = [r[2] for r in ledger]
    assert turns == sorted(set(turns)) and 1 <= min(turns) <= max(turns) <= len(times)
    assert all(re.fullmatch('[a-f0-9]{64}', h) for h in hashes)
    assert len(hashes) == case['w3'] and len(set(hashes)) == row['w3_hashes']
    assert sha256(''.join(hashes).encode()).hexdigest() == row['hash_chain']
    sources = defaultdict(list)
    calls = defaultdict(list)
    reads = row['reads']
    assert [r[:3] for r in reads] == [list(k) for k in sorted({tuple(r[:3]) for r in reads})]
    for n, win, source, y, c in reads:
        assert source in turns and source < n <= len(times) and win in (1, 3) and min(y, c) > 0
        sources[source].append([n, win, y, c])
        calls[n, win].append(source)
    events = []
    first = Counter()
    split = []
    for n, base, _, y, c in ledger:
        assert eligible(base) and c[-1] == y[-1]+288
        first[y[9]] += 1
        if y[9] == 4:
            assert c[9] in (2, 3) and y[8] < c[8]
            split.append([n, y[8], c[8], base])
        else:
            assert y[8:10] == c[8:10] and y[9] in (2, 3, None)
        hits = sources[n]
        for plane, record in enumerate((y, c)):
            count, distinct, start, t0, end, t1, win, change, t2, writer, commit = record
            assert 0 < commit <= records
            events.append((commit, n))
            if hits:
                assert count == sum(hit[2+plane] for hit in hits)
                assert 0 < distinct <= min(count, 589824 >> plane)
                assert (t0, t1, win) == (hits[0][0], *hits[-1][:2])
                assert c[-1] < start <= end <= records
                events.extend([(start, t0), (end, t1)])
            else:
                assert record[:7] == [0, 0, None, None, None, None, None]
            if change is not None:
                assert (end or c[-1]) < change <= records and (t1 or n) < t2 <= len(times)
                events.append((change, t2))
                if writer == 3:
                    later = ledger[turns.index(t2)]
                    assert later[1] == base and later[3+plane][-1] == change+(576 >> plane)-1
            else:
                assert t2 is None and writer is None
    assert split == case['split']
    assert row['split_reads'] == [[n, 0, 0] for n, *_ in split]
    assert [first[k] for k in (2, 3, 4, None)] == case['first']
    assert [n for _, n in sorted(events)] == sorted(n for _, n in events)
    for n, hits, matched in row['by']:
        assert 0 < hits == matched == sum(y+c for t, _, _, y, c in reads if t == n)
    if name == 'mixed':
        assert (records, row['writes'], row['short_reads']) == (5204603, 282636, 265879)
        assert row['w3_hashes'] == 49 and len(calls) == 24 and len(reads) == 43
        assert Counter(len(v) for v in calls.values()) == {1: 5, 2: 19}
        assert Counter((y[1], c[1]) for _, _, _, y, c in ledger) == {
            (0, 0): 23, (589824, 294912): 17, (589240, 294620): 9}
        assert sum(y+c for _, _, _, y, c in reads) == 57602491
        assert row['by'] == [[t, 2703639, 2703639] for t in (25, 37, 49, 61)]
        for t in (25, 37, 49, 61):
            assert calls[t, 3 if t <= 37 else 1] == [t-10, t-5]
        assert [times[i-1] for i in (5, 7, 16)] == [26071089056, 26151093504, 26511113520]
        assert ledger[turns.index(4)][3:] == [
            [830200, 589240, 337620, 5, 358403, 5, 1, 587900, 7, 4, 333008],
            [416470, 294620, 379801, 5, 390886, 5, 1, 1259208, 16, 3, 333296]]
    else:
        assert (records, row['writes'], row['short_reads']) == (5288837, 287496, 270157)
        y, c = ledger[turns.index(15)][3:]
        assert (y[4], c[4], y[7], c[7]) == (1954339, 1986822, 2178938, 2179514)
        assert row['w3_hashes'] == 46 and len(calls) == 22 and len(reads) == 39
        assert Counter(len(v) for v in calls.values()) == {1: 5, 2: 17}
        assert Counter((y[1], c[1]) for _, _, _, y, c in ledger) == {
            (0, 0): 21, (589824, 294912): 14, (589240, 294620): 11}
        assert sum(y+c for _, _, _, y, c in reads) == 52405512
        assert row['by'] == [[t, 2703639, 2703639] for t in (14, 26, 38, 50, 62)]
        for t in (25, 37, 49, 61):
            assert calls[t, 3 if t == 25 else 1] == [t-10, t-5]
    prior = json.loads(live.TRACE.read_text())[name]
    for entry in prior['reads'][1:]:
        t = entry['written']
        win = 3 if entry['cached'] else 1
        assert calls[t, win] == [t-10, t-5]
        for source, delta in ((t-10, 0), (t-5, 0x1c4000)):
            base = ledger[turns.index(source)][1]
            assert int(base, 16) == int(entry['W8'], 16)+delta
        assert [r[3:] for r in reads if r[:2] == [t, win]] == [[830200, 416470], [908059, 548910]]
    source = ledger[turns.index(15)]
    assert source[3][5:7] == source[4][5:7] == [25, 3]
    assert source[3][8:10] == source[4][8:10] == [27, 3]
    assert [times[i-1] for i in (15, 25, 27)] == [26471111296, 26871133536, 26951137984]


def baseline(root):
    reference = json.loads(live.TRACE.read_text())
    cases = {name: inspect(root, name, reference)[0] for name in live.CASES}
    validate_cases(cases)
    return cases


def replay(root, captures):
    cases = baseline(root)
    reference = json.loads(live.TRACE.read_text())
    journals = {}
    for name, folder in captures.items():
        stats, outputs, turns, block = inspect(folder, name, reference)
        assert stats == cases[name], 'observer trace changed: do not join the two runs'
        journals[name] = journal(folder/'runs/reads.bin', outputs, turns, block)
    return dict(cases=cases, journals=journals)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, help='original six row captures')
    parser.add_argument('--mixed', type=Path, help='C1.70 journal capture directory')
    parser.add_argument('--check162', type=Path, help='C1.62 journal capture directory')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    if not __debug__ or len({bool(args.root), bool(args.mixed), bool(args.check162)}) != 1:
        parser.error('enable assertions; supply --root, --mixed and --check162 for private replay')
    if args.root:
        result = replay(args.root, {'mixed': args.mixed, 'check162': args.check162})
    else:
        result = json.loads(TRACE.read_text())
    validate_cases(result['cases'])
    assert set(result['journals']) == {'mixed', 'check162'}
    for name, row in result['journals'].items():
        validate_journal(name, row, result['cases'][name])
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        assert result == json.loads(TRACE.read_text()), 'replay changed: inspect --json'
        print('PASS:', 'journal replay' if args.root else 'public witness only',
              '280 W3 outputs within 384 marked turns across six captures')


if __name__ == '__main__':
    main()
