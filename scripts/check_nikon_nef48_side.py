"""Audit the two stage-47 Direct series. No new guest execution or file extraction."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import struct

import check_nikon_route47_direct as direct
from check_nikon_cold import require


# Trace, witness, publication PC, SIDE pool, job, first burst tick.
SERIES = {
    'C1.70': ('b2d38385b47c25530ae2ae727605bc77628202cc5a5b288fd9e77009cec12ee1',
              '89a22e01c0b8697d02f41047fa24129a72282cfedfc32209e12e8d254bb2db23',
              '103bf8d4', 0xc235e300, 0xc235f334, 1034),
    'C1.62': ('1dc1893c28316030f610abd3a189f9733515cd2ef7650ec33f4390dccaa1a8a7',
              '963c968c6841bc536a3666b8ca03c2b0e795f4ab9d500b6f418261cd9d618717',
              '103beb38', 0xc235b6c0, 0xc235c6f4, 1033),
}
PLANE = direct.PLANE
GAP = 0x33b900
CARD = range(0x8d000000, 0x8d000000+240*0x339800, 0x339800)


def role(y):
    """Address families, not a proof of the owner of the backing allocation."""
    if direct.side_slot(y):
        return 'W2'
    if y in CARD:
        return 'card-grid'
    if y in (0xedb82c00, 0xef5a6a00):
        return 'VF'
    if y in range(0xed0eac00, 0xedb82c00, 0x1c4000):
        return 'W3-grid'
    if y in (0xcfdd2200, 0xcff54400, 0xd00d6600):
        return 'W4/5-grid'
    if not y:
        return 'zero'
    if y < 0x80000000 or y >= 0xf1000000:
        return 'outside'
    return 'unaligned' if y % 128 else 'unknown'


def publication(lines, build, first):
    """Find the preceding SIDE call and the exact last store to each selected word."""
    _, _, pc, pool, job, _ = SERIES[build]
    history, batches, selected = {}, {}, {}
    tick = 0
    for i, line in enumerate(lines):
        v = line.split()
        if v[:1] == ['TP'] and v[2] == 'iip':
            tick += 1
        elif v[:1] == ['FC'] and v[2] == 'side47':
            row = int(v[10], 16)
            require(row in range(4) and tuple(int(v[j], 16) for j in (4, 5, 8, 10)) ==
                    (pool, job+0x3f8+0x68*row, job+4, row), 'different SIDE call')
            batches[int(v[1]), row] = i
        elif v[:2] == ['R47', 'set']:
            off = int(v[3], 16)
            if off % 64 not in (8, 32):
                continue
            if int(v[2]) < first-1000000000:
                continue
            cpu = lines[i+1].split()
            require(v[4] == '4' and cpu[:2] == ['R47', 'cpu'] and cpu[2] in ('0', '1') and
                    cpu[3:] == [pc, f'{0x20100000+off:x}', '4'], 'unbound ring store')
            h = history.setdefault(off, [])
            if h:
                h[-1]['end_ns'] = int(v[2])
            h.append(dict(cpu=int(cpu[2]), ns=int(v[2]), y=int(v[5], 16), line=i+1,
                          call_line=batches[int(cpu[2]), (off//64)%4]+1))
        elif v[:2] == ['R47', 'take'] and v[3] == v[5] == '0' and int(v[2]) >= first:
            turn, base = int(v[4]), int(v[6], 16)
            require(v[7:9] == ['2001c7e0', '84000'] and base == 0x2200+64*((turn-1)%8)
                    and tick not in selected, 'unexpected selection')
            words = [int(x, 16) for x in v[10:]]
            dst, src = history[base+8][-1], history[base+32][-1]
            require(dst['y'] == words[2] and src['y'] == words[8] and
                    dst['ns'] < int(v[2]) and src['ns'] < int(v[2]) and
                    dst['call_line'] and dst['call_line'] == src['call_line'],
                    'wrong publication or different batch')
            selected[tick] = dict(turn=turn, base=base, line=i+1, words=words,
                                  dst=dst, src=src, stamp=int(v[2]))
    return selected


def writes(lines):
    """Only successful model stores; no implied CPU or arbitrary DMA coverage."""
    for i, line in enumerate(lines, 1):
        v = line.split()
        if v[:2] == ['R47', 'run']:
            name = 'W'+v[4]
            t, y, c = int(v[2]), int(v[6], 16), int(v[7], 16)
            width, _, py, pc, ny, nc, bad = map(int, v[8:15])
            require(v[5] == '0' and width == py == pc and not bad, 'non-contiguous run')
            pitch = py
        elif v[:1] == ['VF'] and v[2] == 'store':
            name = 'VF'+v[4]
            t, y, c = int(v[1]), int(v[5], 16), int(v[6], 16)
            pitch, width, ny, nc = map(int, v[7:])
            require(width <= pitch, 'invalid VF pitch')
            require(ny and nc, 'empty VF store')
        else:
            continue
        yield i, t, name, [(y, pitch, width, ny), (c, pitch, width, nc)]


def written_before(address, base, pitch, width, rows):
    """Count active bytes below a boundary, excluding row padding."""
    offset = min(max(address-base, 0), rows*pitch)
    whole, tail = divmod(offset, pitch)
    return whole*width + min(tail, width)


def overlap(y, after, stores):
    """First later observed overlap, independently for each plane."""
    hits = []
    for lo in (y, y+GAP):
        hit = None
        for line, ns, writer, spans in stores:
            if line <= after:
                continue
            n = sum(written_before(lo+PLANE, *span) - written_before(lo, *span)
                    for span in spans)
            if n:
                hit = dict(writer=writer, line=line, ns=ns, bytes=n)
                break
        hits.append(hit)
    return hits


def audit(folder, master):
    cfg = json.loads((folder/'fixture.json').read_text())
    build = cfg['build']
    sig, witness_sig, pc, pool, job, start = SERIES[build]
    raw, witness = [(folder/n).read_bytes() for n in ('points.log', 'witness.bin')]
    image = master.read_bytes()
    require([sha256(v).hexdigest() for v in (raw, witness)] == [sig, witness_sig] and
            sha256(image).hexdigest() == cfg['master'] == direct.ddc.full.MASTERS[build] and
            cfg['binary'] == direct.preview.EXPECTED and direct.ddc.host_status(cfg) == 'PASS',
            'changed series, master or monitor')
    lines = raw.decode().splitlines()
    require(json.loads(lines[-1]) == cfg and len(witness) == 101*128, 'wrong trace or count')
    offset = lines.index('Case: '+build+' record')+1
    lines = lines[offset:]
    direct.recipe(folder, cfg, 100, False)
    outputs, generations, planes, _, guest, chosen, rejected = direct.frames(lines, folder, image, build)
    records = [struct.unpack_from('<20I', witness, 128*i) for i in range(1, 101)]
    ticks = [r[1] for r in records]
    require(ticks == sorted(set(ticks)) and ticks[0] == start and ticks[-1] == start+156,
            'invalid interval')
    skipped = direct.gaps(ticks, chosen, rejected, outputs)
    direct.receipt(folder, 100, ticks, skipped, False)
    first = outputs[start]['t']
    pub = publication(lines, build, first)
    # Each skipped tick still has an observed VF develop, even when W2 is rejected.
    turns = {k: dict(t=pub[k]['stamp'], dev=chosen[k][0]) for k in range(start, start+157)}
    matches = direct.residency(lines, turns, chosen)
    stores = list(writes(lines))
    opens = [i for i, line in enumerate(lines, 1)
             if line.startswith('FC 0 open47 ') and line.endswith('d10041c1')]
    require(len(opens) == 100 and [r[0] for r in guest] ==
            ['open47', 'write47', 'write47', 'close47']*100, 'missing file witness')
    rows = []
    for tick in range(start, start+157):
        dev, y, w8 = chosen[tick]
        info = pub[tick]
        fe = generations[dev]
        require(info['turn'] == fe == tick-start+11 and info['stamp'] == first+(tick-start)*40002224
                and info['words'][2] == y and info['words'][8] == w8 and
                len(planes[dev, fe]) == 2 and info['dst']['end_ns'] > info['stamp'] and info['src']['end_ns'] > info['stamp'], 'inconsistent FE')
        src_bad = not 0x80000000 <= w8 < 0xf1000000 or bool(w8%128)
        dst_bad = not direct.side_slot(y)
        reason = 'source' if src_bad else 'destination' if dst_bad else 'copy'
        require(reason == skipped.get(tick, {}).get('cause', 'copy'), 'different gate')
        row = dict(tick=tick, fe=fe, dev=dev, reason=reason, bad=[src_bad, dst_bad],
                   source_gate=('range' if not 0x80000000 <= w8 < 0xf1000000 else
                                'alignment' if w8%128 else 'ok'),
                   role=role(y), alias=[i for i, x in enumerate(info['words']) if i != 2 and x == y and y],
                   publication=info, refused=rejected.get(tick), current_w8=matches[tick])
        if tick in outputs:
            require(outputs[tick]['full'] and outputs[tick]['y'] == y, 'incomplete W2')
            run, = [s for s in stores if s[1] == info['stamp'] and s[2] == 'W2']
            require(run[3] == [(y, 2880, 2880, 1080), (y+GAP, 2880, 2880, 1080)], 'wrong span')
            row['run_line'] = run[0]
            row['next'] = overlap(y, run[0], stores)
            if reason == 'copy':
                j = ticks.index(tick)
                rec = records[j]
                require(rec[0] == 7 and rec[2] == rec[10] == y and rec[9] == tick and rec[19] == w8
                        and rec[11] == PLANE and guest[j*4][2] == tick and opens[j] > run[0]
                        and all(not hit or hit['line'] > opens[j] for hit in row['next']), 'copy bound')
                row['open_line'] = opens[j]
        else:
            require(reason != 'copy' and row['refused'], 'missing W2 resolution')
        rows.append(row)
    # Other roles in this same interval, including later reuse. An address match
    # does not make the other role the source of the SIDE descriptor.
    for row in rows:
        y = row['publication']['dst']['y']
        if not y or row['role'] == 'W2':
            continue
        uses = [(other['fe'], index) for other in rows
                for index, word in enumerate(other['publication']['words'])
                if word == y and index != 2]
        row['other_roles'] = uses
        if row['role'] in ('W3-grid', 'W4/5-grid', 'VF'):
            channels = {'W3-grid': (3,), 'W4/5-grid': (4, 5), 'VF': (8,)}[row['role']]
            require(any(index in channels for _, index in uses), 'no corroborating address role')
    counts = Counter(r['reason'] for r in rows)
    both = sum(all(r['bad']) for r in rows)
    copies = [r for r in rows if r['reason'] == 'copy']
    require(all(all(r['next']) for r in copies), 'missing first overlap')
    y_writers = Counter(r['next'][0]['writer'] for r in copies)
    require(all(r['next'][1]['writer'] == 'W2' for r in copies), 'different UV overlap')
    first_hit = min(h['ns'] - r['publication']['stamp'] for r in copies for h in r['next'])
    observed = (counts['source'], counts['destination'], both, sum(r['current_w8'] for r in copies),
                y_writers['W3'], y_writers['W4'], first_hit)
    require(observed == {'C1.70': (15, 42, 5, 82, 19, 10, 80004448),
                         'C1.62': (17, 40, 6, 83, 23, 9, 80004448)}[build], 'changed series')
    return dict(build=build, pc=pc, pool=pool, job=job, line_offset=offset, rows=rows,
                first_gate=counts, joint=both, first_y=y_writers, min_next_ns=first_hit,
                roles=Counter(r['role'] for r in rows))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.folder, args.master)))
