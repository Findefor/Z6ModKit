"""Audit compact display observations. Never promote a replay to new pixel evidence."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from check_nikon_panel_evidence import MASTER, OBSERVER, digest, require
from run_nikon_panel import POINTS

CLOCK = 'a49440c55774c1266dc4b127319f50666c2fefb6db111f1abf89282f43ef4449'
FAMILIES = (b'DC36 ', b'EV37 ', b'SC35 ', b'IN35 ', b'IF35 ', b'VC35 ', b'DH36 ')
ROW = [95, 2, 0x04282018, 0x04282118]
OUT = [0, 2, 0, 20, 1, 1, 0]
# For rechecking the three *saved* observations only. Not a criterion
# for accepting a different recording or proof that a log is complete.
SEALED = {
    ('170', True): 'f0cbd02b7ec3d89d07741da36f5e5195f2c58c3740590e935074df291b9b5d3c',
    ('170', False): '911e2c5b922d1b2dc014c4312c64f661744d73c7ef1983679898703f1c92d6ef',
    ('162', False): '8ce4a6edec971e7e4ab15fd6b094a09ce5c946fe582b6bb8c5c9453324d15467',
}


def verify_mask(mask, before, after):
    """Direction zero. Packet bits 1,2,4 are NOT the template bit numbers."""
    require(type(mask) is int and 0 < mask <= 7, 'bad command')
    clear = (mask & 1) | ((mask & 2) << 1) | ((mask & 4) >> 1)
    require(before & ~clear == after, 'wrong physical store for packet')
    return bool(mask & 2)


def read(path):
    return json.loads(path.read_bytes())


def selected(line, pcs):
    if line.startswith(b'DC36 '):
        return line.split(None, 2)[1] in pcs
    if line.startswith((b'TP ', b'PX ')):
        stamp = line.split(None, 2)[1]
        scale = 1000000 if line.startswith(b'TP ') else 1
        return stamp.isdigit() and 35000 <= int(stamp)//scale < 40500
    return False


def points(path, expected, lane):
    """Compare the actual subset too. PX labels are ms, not precise load times."""
    records = (path/'points.log').read_bytes().splitlines()
    actual = [line.split(b' ', 1)[1] for line in records]
    require(expected and actual == expected, 'different targeted witnesses')
    if lane != '162':
        return
    loads = [line.split() for line in actual if line.startswith(b'PX ') and b' read ' in line]
    blank = [sha256(bytes(1920*h)).hexdigest().encode() for h in (1080, 540)]
    require(loads[0][3:7] == [b'0', b'0', b'a0590000', b'a078fe00']
            and all(a != b for a, b in zip(loads[0][-2:], blank))
            and loads[1][3:7] == [b'15', b'32', b'a1c22800', b'a1e22600']
            and loads[1][-2:] == blank, 'wrong PX15 negative')
    sites = {b'%x' % pair[1]: tag for tag, pair in POINTS.items()}
    calls = [(sites[row[1]], [int(v, 16) for v in row[3:18]]) for row in
             (line.split() for line in actual if line.startswith(b'DC36 '))]
    changed = [i for i, (tag, regs) in enumerate(calls) if tag == 'switch' and regs[0] == 4]
    require(len(changed) == 1, 'different withdrawal')
    group = calls[changed[0]:]
    require([tag for tag, _ in group] == ['switch', 'first', 'second', 'compare', 'branch',
                                         'late', 'late_result', 'disable', 'clear'], 'different caller')
    regs = dict(group)
    require(regs['first'][0] == 0 and regs['second'][0] == 1 and regs['compare'][5:9] == [2, 4, 0, 2]
            and regs['branch'][4:8] == [0, 1, 4, 1] and regs['late_result'][0] == 0
            and regs['disable'][:3] == [0, 1, 0] and regs['disable'][14] == 0x105402eb
            and regs['clear'][4] == 0xc23b6214 and regs['clear'][6:8] == [0, 2]
            and regs['clear'][0] == 1, 'different lane decision')


def identity(path, reference, lane, extra_stops):
    cfg = read(path/'fixture.json')
    old = read(reference/'replay/fixture.json')
    require(cfg['master'] == MASTER[lane] and cfg['binary'] == (CLOCK if lane == '170' else OBSERVER)
            and cfg['pin'] == '663416a2eebf9ea67c6e4fd3bfe5e05606525975'
            and cfg['arm'] == 'drop' and cfg['schedule'] == ('same_pair' if lane == '170' else 'single_162')
            and cfg['qemu_exit'] == [['defaults', 0], ['record', 0]]
            and cfg['qmp_barriers'] == [['defaults', 'paused'], ['record', 'paused']]
            and cfg['quit_resets'] == [] and cfg['end_at'] == 48, 'wrong recipe or incomplete host')
    require(old['dump_w1'] and cfg == dict(old, dump_w1=False, final=cfg['final'])
            and read(path/'stream.json') == read(reference/'replay/stream.json'), 'changed stimulus')
    final = dict(cfg['final'])
    require(final.pop('panel38.jsonl') == digest(path/'panel38.jsonl'), 'wrong panel digest')
    for name in ('ddc.jsonl', 'events.jsonl', 'run.json') + (('DSC_0001.MOV',) if lane == '162' else ()):
        require(digest(reference/'replay/record'/name) == old['final'][name], 'reference drift')
    h, original, count = sha256(), sha256(), 0
    pcs = {b'%x' % pair[int(lane == '162')] for pair in POINTS.values()}
    expected = []
    with reference.with_suffix('.log').open('rb') as f:
        for line in f:
            original.update(line)
            if not extra_stops and selected(line, pcs):
                expected.append(line.rstrip(b'\n'))
            if line.startswith(FAMILIES):
                h.update(line)
                count += 1
    require(original.hexdigest().startswith('2c929739ea7e' if lane == '170' else '7c74a70e7a0a'),
            'wrong reference')
    same = read(path/'common.json') == [count, h.hexdigest()]
    require(count and same != extra_stops and (final == old['final']) != extra_stops,
            'unexpected observer comparison')
    if not extra_stops:
        points(path, expected, lane)
    files = ('panel38.jsonl', 'points.log', 'common.json', 'fixture.json', 'stream.json')
    seal = sha256(b''.join(bytes.fromhex(digest(path/name)) for name in files)).hexdigest()
    require(seal == SEALED[lane, extra_stops], 'different capture set')
    return [json.loads(line) for line in (path/'panel38.jsonl').read_bytes().splitlines()]


def check_direct(rows):
    """A timing-sensitive C1.70 control, not a byte-neutral observer."""
    for r in rows:
        require(r['pc'] == POINTS[r['tag']][0] == r['regs'][15] and len(r['regs']) == 16,
                'wrong probe')
    samples = [r for r in rows if r['tag'] == 'sample']
    require(len(samples) == 496 and all(r['descriptor'] == ROW and r['registered'] == 0xc1803964
            and r['service'] == [2*int(i != 0), 0, 95, 0x1044cabf, 0xc1803964]
            and r['regs'][:3] == [1, 2, 0x04282018] for i, r in enumerate(samples)), 'pin')
    require(rows[0] == samples[0] and rows[1]['tag'] == 'seed' and rows[1]['regs'][0] == 2
            and not any(r['tag'] in ('commit', 'notify', 'receive', 'forward', 'early', 'mask')
                        for r in rows), 'transition or synchronous send')
    writes = [(r['regs'][9], r['regs'][7], r['regs'][0]) for r in rows if r['tag'] == 'status_store']
    require(writes == [(0x0410000b, 0xc181c9c4, 1)] + [(0x0410000d, 0xc181c9c4, 2)]*5,
            'status producer')
    for request in (3, 4):
        live = 4-request
        begin, = [j for j, r in enumerate(rows) if r['tag'] == 'switch' and r['regs'][0] == request]
        end = next(j for j in range(begin, len(rows)) if rows[j]['tag'] == 'late_result')
        group = [r for r in rows[begin:end+1] if r['tag'] != 'sample']
        tags = ['switch'] + (['depth', 'permission'] if live else []) + [
            'first', 'candidate', 'getter', 'second', 'compare', 'branch', 'late', 'late_result']
        require([r['tag'] for r in group] == tags and all(
            r['status'] == 2 and r['out'][:5] == OUT[:5] and r['prop'] == live
            and r['phase'] == 0 for r in group), 'different call')
        reg = {r['tag']: r['regs'] for r in group}
        require(reg['switch'][1] == 1 and reg['switch'][14] == 0x10543d95
                and (not live or (reg['depth'][0] == 1 and reg['permission'][0] & 255 == 0))
                and [reg[k][0] for k in ('first', 'candidate', 'getter', 'second')] == [live, 0, 3, 1]
                and reg['compare'][5:9] == [2, request, live, 2] and reg['branch'][4:8] == [0, 1, request, 1]
                and reg['late_result'][0] == live, 'predicates')
    require([r['regs'][14] for r in rows if r['tag'] == 'disable'] == [0x10623445, 0x10543e63],
            'different or repeated withdrawal')


def check_light(rows, reference, lane):
    """DDC offsets are local to the same byte stream, not clock interpolation."""
    callback = 0x1044cabf if lane == '170' else 0x1044bbff
    focus = ('handler', '0x3300', 'key', 'intent', 'accepted', '0x1688', 'stream_end')
    events = []
    with (reference/'replay/record/ddc.jsonl').open('rb') as f:
        last = -1
        for row in rows:
            require(row['offset'] > last and row['descriptor'] == ROW
                    and row['registered'] == 0xc1803964, 'wrong offset or descriptor')
            last = row['offset']
            f.seek(last)
            tag, arg, state = json.loads(f.readline())
            require(tag == row['tag'], 'unbound RAM observation')
            if tag in focus and (tag != 'stream_end' or arg == 9):
                require(row['service'] == [2, 0, 95, callback, 0xc1803964]
                        and row['status'] == 2 and row['out'] == OUT, 'different panel state')
                events.append((tag, state['0x3300'], state['0x1688'], state['phase']))
    fall = [('handler', 1, 1, 0), ('0x3300', 0, 1, 0)]
    if lane == '170':
        expected = fall + [('0x1688', 0, 0, 0), ('stream_end', 0, 0, 0), ('key', 0, 0, 0),
                           ('intent', 0, 0, 0), ('key', 0, 0, 0), ('accepted', 0, 0, 2)]
    else:
        expected = [('key', 1, 1, 0)] + fall + [
            ('key', 0, 1, 0), ('intent', 0, 1, 0), ('accepted', 0, 1, 2),
            ('0x1688', 0, 0, 3), ('stream_end', 0, 0, 3)]
    j, = [i for i, e in enumerate(events) if e == fall[1]]
    start = j - (1 if lane == '170' else 2)
    require(start >= 0 and events[start:start+len(expected)] == expected, 'withdrawal order')
    return expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', type=Path)
    parser.add_argument('clock170', type=Path)
    parser.add_argument('wire162', type=Path)
    args = parser.parse_args()
    check_direct(identity(args.stage/'170C1', args.clock170, '170', True))
    print('170C1 pin and branches checked; observer neutrality FAIL')
    for lane, name, reference in (('170', '170C2', args.clock170), ('162', '162R', args.wire162)):
        rows = identity(args.stage/name, reference, lane, False)
        print(name, len(rows), check_light(rows, reference, lane))


if __name__ == '__main__':
    main()
