"""Join the SIDE-pop supplement to the first refused turn (not a pixel lease)."""
from hashlib import sha256
from pathlib import Path
import argparse
import json

import check_nikon_nef48_side as side
from check_nikon_cold import require


def provenance(lines, build, selected, fe):
    _, _, _, pool, job, _ = side.SERIES[build]
    callback = {'C1.70': 0x102cd759, 'C1.62': 0x102cd3a5}[build]
    # The published register is a Y address. Work backwards from its
    # last live epoch, never the latest object of a repeating row.
    turn, = [v for v in selected.values() if v['turn'] == fe]
    dst = turn['dst']
    row = (fe-1) % 4
    record = job + 0x3f8 + 0x68*row
    start, stop = dst['call_line']-1, dst['line']-1
    events = []
    for line in lines[start:stop]:
        v = line.split()
        if v and v[0] == 'FC' and int(v[1]) == dst['cpu']:
            events.append((v[2], [int(k, 16) for k in v[3:]]))
    require(events[0][0] == 'side47' and events[0][1][1:3] == [pool, record],
            'starting SIDE call')
    require(events[-1][0] == 'item48' and events[-1][1][0] == 2 and
            events[-1][1][3] == 0x20100000+turn['base']+8 and events[-1][1][5] == dst['y'],
            'not the observed W2 store')
    path = [(tag, r) for tag, r in events if tag in ('pop48', 'fill48', 'got48', 'copy48')
            and r[4:6] == [pool, record]]
    require([tag for tag, r in path] in (['pop48', 'got48', 'copy48'], ['fill48', 'got48', 'copy48']),
            'ambiguous dequeue')
    source = path[1][1][0]
    copies = [(tag, r) for tag, r in events if tag == 'mem48' and r[1] == record]
    require(source and path[2][1][:3] == [source, record, callback] and
            len(copies) == 1 and copies[0][1][:3] == [source, record, callback] and
            events.index(path[2]) < events.index(copies[0]),
            'missing object-to-record copy')
    slots = [(tag, r) for tag, r in events if tag == 'slotout48' and
             r[0] == 2 and r[4] == row+1]
    require(len(slots) == 1 and events.index(copies[0]) < events.index(slots[0]) and
            slots[0][1][1]+0x68*row == record and
            slots[0][1][6] == dst['y'] and slots[0][1][5] == events[-1][1][4], 'wrong shadow assignment')
    which = 0 if path[0][0] == 'pop48' else 1
    require(path[0][1][which] == pool+(0 if which else 0x70), 'wrong queue')
    return dict(call=start+1, fe=fe, pool=hex(pool), record=hex(record), source=hex(source), path=path[0][0],
                y=hex(dst['y']), family=side.role(dst['y']), published=dst['ns'],
                selected=turn['stamp'], replaced=dst.get('end_ns'))


def source_word(lines, turn):
    """Report the W8 load, not a dereference of that selected address."""
    word = turn['src']
    row = (turn['turn']-1) % 4
    prefix = 'FC %d ' % word['cpu']
    loads = [s.split() for s in lines[word['call_line']-1:word['line']-1]
             if s.startswith(prefix+'slotout48 8 ') and int(s.split()[7], 16) == row+1]
    store = lines[word['line']-2]
    require(len(loads) == 1 and store.startswith(prefix+'item48 8 '), 'missing W8 load')
    a = [int(x, 16) for x in loads[0][3:]]
    b = [int(x, 16) for x in store.split()[3:]]
    require(b[1:6] == [row, a[3], 0x20100000+turn['base']+0x20, a[5], a[6]]
            and a[6] == word['y'], 'different W8 source')
    return dict(y=hex(a[6]), array=hex(a[1]), shadow=hex(a[5]), published=word['ns'],
                plausible=0x80000000 <= a[6] < 0xf1000000 and not a[6] % 128)


def inspect(lines, build):
    views = side.publication(lines, build, 34290000000)
    # Start with FE11: require both publishing words and a preceding batch.
    history, generations = {}, {}
    for i, line in enumerate(lines):
        if line.startswith('BY fe '):
            fe, develop, mask, used, compared, errors = map(int, line.split()[2:])
            require(develop not in generations and mask == 15 and used in (1, 2, 4, 8)
                    and compared == 3435200 and not errors, 'missing FE check')
            generations[develop] = fe
        if line.startswith('FC '):
            v = line.split()
            if v[2] in ('base48', 'uv48', 'copy48', 'adjust48'):
                obj = v[8] if v[2] == 'adjust48' else v[3]
                history.setdefault(int(obj, 16), []).append((i, v[2], [int(k, 16) for k in v[3:]]))
    rows = []
    for t in views.values():
        dev = int(lines[t['line']-1].split()[9])
        require(generations.get(dev) == t['turn'], 'wrong FE for selected word')
        r = provenance(lines, build, views, t['turn'])
        r['w8'] = source_word(lines, t)
        events = history[int(r['source'], 16)]
        at, = [i for i, tag, args in events if tag == 'copy48' and
               r['call'] <= i < t['dst']['line'] and args[1] == int(r['record'], 16)]
        # Only credit observed constructor operands, not inferred object
        # validity. A later unobserved store can still invalidate a record.
        chain = []
        for i, tag, args in events:
            if i >= at:
                break
            if tag == 'base48':
                chain.append(dict(line=i+1, y=hex(args[1]), w=args[4], h=args[2]))
            if tag == 'uv48' and chain:
                require('uv' not in chain[-1] and args[4] == chain[-1]['w'] and
                        args[2] == chain[-1]['h'], 'unpaired UV')
                chain[-1]['uv'] = hex(args[1])
            if tag == 'adjust48' and chain:
                chain[-1]['adjusted'] = True
        r['copy'] = at+1
        r['constructors'] = chain[-2:]
        r['replaced_wide'] = bool(len(chain) >= 2 and all('uv' in v for v in chain[-2:]) and
            (chain[-2]['w'], chain[-2]['h']) == (1920, 1080) and
            (chain[-1]['w'], chain[-1]['h']) == (1024, 576) and
            chain[-1]['y'] == r['y'] and not chain[-1].get('adjusted'))
        rows.append(r)
    require([r['fe'] for r in rows] == list(range(11, 129)), 'incomplete preview window')
    return rows


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--log-sha256', required=True)
    args = parser.parse_args()
    build = json.loads((args.folder/'fixture.json').read_text())['build']
    data = (args.folder/'points.log').read_bytes()
    require(sha256(data).hexdigest() == args.log_sha256, 'changed log')
    lines = data.decode().splitlines()
    print(json.dumps(inspect(lines[lines.index('Case: '+build+' record')+1:], build)))
