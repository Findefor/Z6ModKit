"""Offline movie_nlog VALUE_QUEUE observer. Endpoints, not FIFO loads or pixel leases.

One independently sealed boot. Line numbers are absolute; clocks start at record.
Sequence is a publication ordinal, not the original work number or an FE ID.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from


# queue, job, shadow, shadow PC, MMIO PC, enqueue LR, callback LR, free LR
SITES = {
    'C1.70': (0xc235ead0, 0xc235f334, 0xc237815c, 0x102bf7a6, 0x103bf8d4,
              0x102ce429, 0x102ce547, 0x10266ee1),
    'C1.62': (0xc235be90, 0xc235c6f4, 0xc23754dc, 0x102bf3f2, 0x103beb38,
              0x102ce075, 0x102ce193, 0x10266da5),
}


def check(condition, msg):
    if not condition:
        raise ValueError(msg)


def hashes(path):
    return {Path(p).name: h for h, p in (s.split(maxsplit=1) for s in path.read_text().splitlines())}


def w8_write(offset, size):
    """The live MMIO handler stores into reg[off/4], even on a short access."""
    if (offset & ~3) not in range(0x2220, 0x2420, 64):
        return False
    check(offset % 4 == 0 and size == 4, 'partial W8 publication')
    return True


def audit(folder, seal, build=None):
    check(sha256((folder/'seals.sha').read_bytes()).hexdigest() == seal, 'untrusted run')
    seals = hashes(folder/'seals.sha')
    check(sha256((folder/'boot.sha').read_bytes()).hexdigest() == seals['boot.sha'], 'boot seal')
    boot = hashes(folder/'boot.sha')
    d = (folder/'completion.bin').read_bytes()
    check(sha256(d).hexdigest() == boot['completion.bin'] and len(d) == 0x9000, 'completion')
    magic, enabled, n = unpack_from('<3I', d)
    sent, got, fault, empty = unpack_from('<4I', d, 720)
    check((magic, enabled) == (0x514c4142, 1) and 0 < n <= 512 and
          0 <= sent-got <= 4 and got and not fault and not empty, 'not a clean W8 value FIFO')

    record = False
    digest = sha256()
    tick = clock = 0
    stores, ring, vf, gens = {}, {}, defaultdict(list), {}
    offers, pushes, pops, moves, rets, before, loads, items = [], [], [], [], [], [], [], []
    assigns, releases, returns, clears, masks = [], [], [], [], []
    rows = {}
    published = 0
    pending = None
    with (folder/'points.log').open('rb') as log:
        for line, raw in enumerate(log, 1):
            digest.update(raw)
            if raw.startswith(b'Case: '):
                check(not record, 'second boot after record')
                if raw.strip().endswith(b' record'):
                    actual = raw.split()[1].decode()
                    check(build is None or build == actual, 'wrong build')
                    record, build = True, actual
                    q, job, shadow, put, mmio, tail, cb, free = SITES[build]
                    records = [job+24+104*i for i in range(4)]
                continue
            if not record:
                continue
            if pending is not None:
                addr, cpu = pending
                check(raw.split() == f'R47 cpu {cpu} {mmio:x} {addr+0x20100000:x} 4'.encode().split(),
                      f'line {line}: MMIO writer')
                pending = None
            if raw.startswith(b'L49 '):
                _, _, _, pc, a, width, value = raw.split()
                a, width, value = int(a, 16), int(width), int(value, 16)
                for u in range(a & ~3, a+width, 4):
                    word = (value >> (8*(u-a))) & 0xffffffff if a <= u and u+4 <= a+min(width, 8) else None
                    stores[u] = line, int(pc, 16), word
            elif raw.startswith(b'FC '):
                v = raw.split()
                tag, cpu = v[2], int(v[1])
                r = tuple(int(x, 16) for x in v[3:])
                if tag == b'stailin49' and r[0] == q:
                    check(r[14] == tail, 'foreign producer')
                    offers.append((line, r[1], stores.get(r[1]+44)))
                elif tag == b'stail49' and r[5] == q:
                    pushes.append((line, r[4], r[6], stores.get(r[6]+44)))
                elif tag == b'spop49' and r[6] == q:
                    pops.append((line, r[4], r[5], stores.get(r[5]+44)))
                elif tag == b'scpy49' and r[0] in records and r[14] == cb:
                    moves.append((line, *r[:3]))
                elif tag == b'wret49' and r[0] in records:
                    rets.append((line, r[0], r[12], r[14]))
                elif tag in (b'wload49', b'slotout48') and r[:4] == (8, records[0], 4, shadow):
                    (before if tag == b'wload49' else loads).append((line, r[4]-1, r[6], r[9]))
                elif tag == b'item48' and r[0] == 8 and r[2] == shadow:
                    check((cpu == 0 and r[6:9] == (1000, 1, 9)) or r[6:8] == (9, job), 'not job 9')
                    items.append((line, r[1], r[5], r[3], stores.get(r[4]+32), cpu))
                elif tag == b'wassign49':
                    assigns.append((line, r[0], r[4]))
                elif tag == b'wrelease49':
                    releases.append((line, r[0], r[4]))
                elif tag == b'sfreeret49' and r[14] == free:
                    returns.append((line, r[4], r[0]))
                elif tag == b'wclear49':
                    clears.append((line, r[4]))
                elif tag == b'wmask49':
                    masks.append((line, r[5], r[4], r[6]))
            elif raw.startswith(b'TP ') and b' iip ' in raw:
                tick += 1
                clock = int(raw.split()[1])
            elif raw.startswith(b'BY fe '):
                v = raw.split()
                gens[int(v[3])] = int(v[2])
            elif raw.startswith(b'VF ') and b' store ' in raw:
                v = raw.split()
                vf[int(v[3])].append((int(v[1]), int(v[4]), int(v[5], 16), int(v[6], 16),
                                      tuple(map(int, v[7:]))))
            elif raw.startswith(b'R47 set '):
                v = raw.split()
                addr = int(v[3], 16)
                if not w8_write(addr, int(v[4])):
                    continue
                value, seq = int(v[5], 16), None
                if items and items[-1][0] == line-1:
                    it = items[-1]
                    check(it[2:4] == (value, 0x20100000+addr), 'wrong item')
                    published += 1
                    check(published == len(items), "missing item publication")
                    seq, pending = published, (addr, it[5])
                # Even a same-value replacement from a different job ends the epoch.
                ring[addr] = line, int(v[2]), tick, seq, value
            elif raw.startswith(b'R47 take '):
                v = raw.split()
                if not (v[3] == v[5] == b'0' and v[7:9] == [b'2001c7e0', b'84000']):
                    continue
                t, fe, dev, word = int(v[2]), int(v[4]), int(v[9]), int(v[18], 16)
                addr = int(v[6], 16)+32
                start, ns, j, seq, value = ring[addr]
                check(t == clock and tick not in rows and value == word and ns <= t
                      and gens.get(dev) == fe, f'line {line}: mixed epoch or FE')
                pair = vf[dev]
                known = len(pair) == 2 and all(u < t and k == i and c == y+3024*1130 and
                    dims == (3024, 2014, 1130, 565) for i, (u,k,y,c,dims) in enumerate(pair))
                rows[tick] = dict(fe=fe, dev=dev, w8=hex(word), slot=(addr-0x2220)//64,
                    vf_match=word in [x[2] for x in pair] if known else None,
                    take=line, set=start, age_ns=t-ns, age_iip=tick-j, seq=seq,
                    fe_minus_seq=fe-seq if seq is not None else None)

    check(record and rows and pending is None and
          digest.hexdigest() == seals['points.log'] == boot['points.log'], 'log seal or coverage')
    check(published == got and len(offers) == len(pushes) == sent and len(pops) in range(got, sent+1)
          and all(len(x) == got for x in (moves, rets, before, loads, items)), 'unpaired queue')
    for seq in range(max(1, sent-3), sent+1):
        m = unpack_from('<28I', d, 736+112*((seq-1)%4))
        a = offers[seq-1]
        check(a[2] and (m[0], m[1], m[13]) == (seq, a[1], a[2][2]), 'final FIFO snapshot')
    events = []
    for i, (a,b) in enumerate(zip(offers, pushes)):
        check(a[0] < b[0] and a[1] == b[2] and a[2] and a[2] == b[3] and
              a[2][2] is not None, f'offer {i+1}')
        if i >= got:
            continue
        p, m, r, w, l, it = pops[i], moves[i], rets[i], before[i], loads[i], items[i]
        check(b[0] < p[0] < m[0] < r[0] < w[0] < l[0] < it[4][0] < it[0] and
              b[1:3] == p[1:3] and m[2:] == (a[1],104) and
              m[1] == r[1] == w[2] == records[i%4] and w[1] == l[1] == it[1] == i%4 and
              l[3] == i//4%2 and it[3] == 0x20102220+64*(i%8) and
              l[2] == it[2] and it[4][1:] == (put, it[2]), f'chain {i+1}')
        events.append(dict(endpoint_match=a[2][2] == it[2], r12_match=r[2] == i+1,
            pop_changed=(a[2][2] != p[3][2]) if p[3] and p[3][2] is not None else None,
            clear_before_copy=None, writer=hex(a[2][1])))

    counts = Counter()
    if all(len(x) == sent for x in (assigns, releases, returns, clears)):
        for i, (b,a,c,e,f) in enumerate(zip(pushes, assigns, releases, returns, clears)):
            if not (b[0] < a[0] < c[0] < e[0] < f[0] and b[2] == a[1] == c[1] and
                    a[2] == c[2] == e[1] == f[1] and e[2] == 0):
                continue
            pair = [(u,v) for t,key,u,v in masks if a[0] < t < c[0] and key == a[2]]
            counts['3-2-0' if pair == [(3,1),(2,2)] else
                   '3-1-0' if pair == [(3,2),(1,1)] else 'other'] += 1
            if i < got:
                events[i]['clear_before_copy'] = f[0] < moves[i][0]
    for row in rows.values():
        if row['seq'] is not None:
            row.update(events[row['seq']-1])
    gaps, unmatched, prev = [], [], None
    for i in range(n):
        w = unpack_from('<16I', d, 4096+64*i)
        t = w[1]
        if prev is not None and t != prev+1:
            gaps.append([prev,t])
        prev = t
        if t in rows and rows[t]['w8'] == hex(w[9]) and w[4]&w[5] == 0x800000 and w[6] == 1:
            rows[t].setdefault('wait', []).append(i+1)
        else:
            unmatched.append([i+1,t,hex(w[4]),hex(w[9])])

    return dict(build=build, points=digest.hexdigest(), queue=[sent,got,fault,empty],
        endpoints=Counter(x['endpoint_match'] for x in events),
        r12_match=sum(x['r12_match'] for x in events),
        writers=Counter(x['writer'] for x in events), masks=counts,
        clear_before_copy=Counter(str(x['clear_before_copy']) for x in events),
        changed_at_pop_with_prior_clear=sum(x['pop_changed'] is True and x['clear_before_copy'] is True for x in events),
        selected=len(rows), fe_minus_seq=Counter(str(x['fe_minus_seq']) for x in rows.values()),
        vf_match=Counter(str(x['vf_match']) for x in rows.values()),
        waits=n, gaps=gaps, unmatched=unmatched, ticks=rows)


def qualify(report, frames, wait_count):
    """Fail closed for published pictures; audit() also supports negative runs."""
    got = report['queue'][1]
    check(got and report['waits'] == wait_count > 0 and not report['gaps'] and
          not report['unmatched'] and report['endpoints'] == {True: got} and
          report['r12_match'] == got, 'incomplete W8 publication history')
    check(frames, 'missing delivered frames')
    for f in frames:
        row = report['ticks'][f['count']]
        check(row.get('wait') == [f['wait']] and row['fe'] == f['fe'] and
              row['dev'] == f['dev'] and row['w8'] == hex(f['w8']) and
              row['vf_match'] is f['current_w8'] and row['seq'] is not None and
              row.get('endpoint_match') is True and row.get('r12_match') is True and
              isinstance(row.get('clear_before_copy'), bool),
              'unbound W8 epoch or wait')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--build', choices=SITES)
    parser.add_argument('--seal', required=True)
    args = parser.parse_args()
    print(json.dumps(audit(args.folder, args.seal, args.build)))
