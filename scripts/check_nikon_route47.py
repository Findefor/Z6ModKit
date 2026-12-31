"""Reconcile passive IIP takes with the actual first-take guest and AVC reader."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

import check_nikon_avc46 as avc
from check_nikon_cold import require
import relink_nikon_route47 as observer


def exact(left, right):
    delta = avc.compare(left, right)
    c = delta['contract']
    require(c['common_differences'] == c['tail'] == 0, 'different normalized stores or stream lengths')
    return delta


def parse(lines, start, pc):
    """The ordinal is the number of unmodified legacy lines preceding each record."""
    previous = 0
    pending = row = None
    writes, ticks, channels = {}, {}, {}
    irq = {}
    for text in lines:
        n, kind, event, *v = text.split()
        n = int(n)
        require(n >= previous, 'reordered observation')
        previous = n
        if n < start or kind != 'R47':
            continue
        if event in ('path', 'win', 'hit', 'run'):
            require(row is not None, 'event without selected row')
        if pending:
            t, off, value = pending
            require(event == 'cpu' and len(v) == 4 and int(v[1], 16) == pc and
                    int(v[2], 16) == 0x20100000 + off and v[3] == '4', 'unpaired CPU store')
            writes.setdefault(off, []).append((t, value, int(v[0]), n))
            pending = None
        elif event == 'set':
            t, addr, size, word = v
            off = int(addr, 16)
            require(size == '4' and 0x2200 <= off < 0x2400 and not off % 4, 'bad ring store')
            pending = (int(t), off, int(word, 16))
        elif event == 'channel':
            t, ch, pre, enabled, mode, a, b = v
            channels[int(t), int(ch)] = (int(pre), int(enabled), int(mode), a, b)
            row = None
        elif event == 'take':
            stamp, ch, turn, sweep, base, a, b, gen, *slots = v
            t, ch, turn, sweep, base = int(stamp), int(ch), int(turn), int(sweep), int(base, 16)
            require((t, ch) in channels, 'missing channel snapshot')
            pre, live, mode, ma, mb = channels[t, ch]
            require(live and mode and turn == pre+1 and (ma, mb) == (a, b) and len(slots) == 16,
                    'channel reset, mask mismatch or truncated row')
            offsets = ticks.setdefault((t, ch), [])
            target = 0x2200 + 64*((pre % 8) if not sweep else len(offsets)-1)
            require(base == target and sweep == int(bool(offsets)), 'wrong row or replay selection')
            words = [int(x, 16) for x in slots]
            for i, word in enumerate(words):
                history = writes.get(base+4*i, [])
                require((history[-1][1] if history else 0) == word, 'accepted vs selected ring mismatch')
            row = dict(t=t, turn=turn, gen=int(gen), mode=mode, masks=(ma, mb), base=base,
                       words=words, line=n, paths={}, wins={}, runs={}, hits=[])
            offsets.append(row)
        elif event == 'win':
            win, en, addr, delta, yp, cp, width, height = v
            require(int(win) not in row['wins'], 'duplicate window witness')
            row['wins'][int(win)] = (int(en), int(addr, 16), int(delta, 16),
                                     int(yp), int(cp), int(width), int(height))
        elif event == 'path':
            unit, ok, win, source, stream, *reason = v
            require(int(unit) not in row['paths'] and reason, 'duplicate or incomplete evaluation')
            row['paths'][int(unit)] = (int(ok), int(win), int(source), int(stream), ' '.join(reason))
        elif event == 'run':
            stamp, unit, win, rc, y, c, w, h, p, q, ny, nc, bad, *path = v
            u = int(unit)
            require(int(stamp) == row['t'] and row['paths'][u][:2] == (1, int(win)) and
                    u not in row['runs'] and u not in row['hits'], 'unaccepted or duplicate execution')
            row['runs'][u] = (int(rc), int(y, 16), int(c, 16), int(w), int(h),
                              int(p), int(q), int(ny), int(nc), int(bad))
        elif event == 'hit':
            u = int(v[0])
            require(row['paths'][u][:2] == (1, int(v[1])) and u not in row['runs'], 'false cache hit')
            row['hits'].append(u)
        elif event == 'irq':
            stamp, bits, outs, enabled, status, lv, level = v
            require(int(stamp) not in irq, 'duplicate IRQ')
            irq[int(stamp)] = tuple(int(x, 16) for x in (bits, outs, enabled, status, lv, level))
        else:
            raise ValueError('unexpected ring event: '+event)
    require(not pending and ticks and all(len(group) == 9 and t in irq for (t, _), group in ticks.items()),
            'missing acceptance, sweep or IRQ')
    return writes, ticks, irq


def complete(command, y, c, pitch=1920):
    return command == (0, y, c, 1920, 1080, pitch, pitch, 1080, 540, 0)


def before(runs, pair, stamp):
    """A same-address write at/after the load cannot satisfy a previous generation."""
    return [(t, d) for t, d, cmd in runs if t < stamp and complete(cmd, *pair)]


def binding(folder):
    start = None
    stamps, stores, memory = {}, {}, {}
    seal = sha256()
    with (folder/'points.log').open('rb') as f:
        for i, line in enumerate(f, 1):
            seal.update(line)
            if line.startswith(b'Case: ') and line.endswith(b' record\n'):
                require(start is None, 'duplicate record boot')
                start = i
            if not start:
                continue
            if line.startswith(b'TP ') and b' iip ' in line:
                _, t, _, f0, f1 = line.split()
                stamps[int(t)] = (i, int(f0), int(f1))
            elif line.startswith(b'VF ') and b' store ' in line:
                _, t, _, d, slot, y, c, pitch, w, ny, nc = line.split()
                stores.setdefault(int(d), []).append((int(t), int(y, 16), int(c, 16),
                                                       int(pitch), int(w), int(ny), int(nc)))
            elif line.startswith(b'BY mem '):
                _, _, turn, d, addr, *data = line.split()
                memory[int(turn), int(d)] = (int(addr, 16), list(map(int, data[:-2])))
    require(start and stamps, 'incomplete record')
    return seal.hexdigest(), start, stamps, stores, memory


def trace(folder, arm, route_hash):
    digest, start, stamps, stores, memory = binding(folder)
    data = (folder/'route.log').read_bytes()
    require(digest == arm['boot'] and sha256(data).hexdigest() == route_hash, 'wrong route or traffic seal')
    pc = {'C1.70': 0x103bf8d4, 'C1.62': 0x103beb38}[arm['build']]
    history, groups, irq = parse(data.decode().splitlines(), start, pc)
    require(set(stamps) == set(irq), 'unpaired frame IRQ')
    init, release = (arm['reg'][k] for k in ('init', 'release'))
    turns, runs, side = {}, [], [0, 0, 0]
    for (t, ch), group in groups.items():
        row = group[0]
        if ch or not init <= t < release:
            continue
        turn, gen = row['turn'], row['gen']
        require(stamps[t] == (row['line'], turn-1, 0) and turn == len(turns)+1
                and row['mode'] == 3 and not any(g['runs'].get(53) for g in group[1:]),
                'unbound tick or encoder sweep')
        require(row['masks'] == ('2001c7e0', '84000') and
                all(set(g['paths']) == {49, 53, 54, 55} for g in group) and
                set(row['wins']) == set(range(1, 9)), 'missing output evaluation or window')
        turns[turn] = row
        for g in group:
            cmd = g['runs'].get(53)
            if cmd and g['paths'][53][1] == 1:
                runs.append((t, gen, cmd))
        w2 = row['runs'].get(54)
        if w2 and row['paths'][54][1] == 2 and complete(w2, row['words'][2], row['words'][2]+0x33b900):
            side[int(t >= arm['times']['start'])+int(t >= arm['times']['stop'])] += 1
    load = arm['reads']['15']
    pair = [int(x, 16) for x in load['pair']]
    owner = arm['owners'][15]
    require(owner['q'] == 18 and owner['slot'] == load['slot'] == 32 and pair == owner['pair']
            and load['time'] < owner['ack'], 'wrong Q18 binding')
    earlier = before(runs, pair, load['time'])
    require(len(earlier) == int(load['writer'] is not None), 'wrong or ambiguous first-take provenance')
    if earlier:
        require(arm['w1_log'][load['writer']][:2] == list(earlier[0]), 'different develop')
    selected = {}
    for turn in (20, 27, 28, 29, 30):
        r = turns[turn]
        t, d, base = r['t'], r['gen'], r['base']
        y, w8 = r['words'][1], r['words'][8]
        require(r['wins'][1] == (1, 0, 0x1ffe00, 1920, 1920, 1920, 1080) and
                r['wins'][8] == (1, 0, 0x22c2c0, 2016, 2016, 2014, 1130), 'changed windows')
        path = r['paths'][53]
        source = [x for x in stores.get(d, ()) if x[0] < t and x[1] == w8 and
                  x[2:] == (w8+0x22c2c0, 2016, 2014, 1130, 565)]
        cmd = r['runs'].get(53)
        last = {}
        for j in (1, 2, 8):
            events = [e for e in history[base+4*j] if e[0] < t]
            require(events and events[-1][1] == r['words'][j], 'no last publication')
            last[j] = dict(prior=[e for e in events if e[0] < init][-1:], registration=[
                e for e in events if e[0] >= init])
        if path[0]:
            require(path[1:4] == (1, 8, 0) and complete(cmd, y, y+0x1ffe00)
                    and (turn, d) in memory and memory[turn, d][0] == w8, 'incomplete W1 path')
        else:
            require(not cmd and (turn, d) not in memory and path[4].startswith('window '),
                    'no explicit refusal, or contradictory transaction')
        selected[turn] = dict(t=t, dev=d, row=(base-0x2200)//64, y=hex(y), w8=hex(w8),
                              stores=stores.get(d), ready=bool(source), by=memory.get((turn, d)),
                              w1=cmd, path=path, side=r['paths'].get(54), irq=irq[t], last=last)
    require(selected[29]['row'] == 4 and selected[29]['y'] == '0x9107e000' and
            selected[20]['y'] == '0x90d44800', 'different slot numbers')
    return dict(build=arm['build'], choice=arm['choice'], selected=selected, read=load,
                earlier=earlier, all_w2=side, turns=len(turns), slot20=[
                    (t, d) for t, d, cmd in runs if cmd[1] == 0x9107e000])


def replay(folder, master, seals):
    # Reuse the full original binding with an independent, pinned monitor.
    with patch.object(avc.menu.menu, 'EXPECTED', observer.EXPECTED):
        result = avc.paired(folder, master, seals[0])
    arm = json.loads(json.dumps(result))
    return arm, trace(folder, arm, seals[1])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('master', type=Path)
    parser.add_argument('on', type=Path)
    parser.add_argument('off', type=Path)
    parser.add_argument('--seals', required=True, nargs=4, help='points, route for On then Off')
    a = parser.parse_args()
    left, first = replay(a.on, a.master, a.seals[:2])
    right, second = replay(a.off, a.master, a.seals[2:])
    print(json.dumps(dict(on=first, off=second, contract=exact(left, right)['contract'])))


if __name__ == '__main__':
    main()
