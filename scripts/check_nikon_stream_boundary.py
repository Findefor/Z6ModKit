"""C1.62 single-withdrawal replay: separate the IIP cut and the last guest sample."""
import argparse
import json
from pathlib import Path

from check_nikon_stream import WIRE, INNER, OUTER, envelope, fidelity, one, prod, require, stable_inputs
from run_nikon_drain_stage import finalization, TAGS


def witnesses(lines, extra=None):
    """Unclocked observers only impose order between independently timed records."""
    tags = {p[1]: k for k, p in {**prod.OWNER, **prod.TASK}.items()}
    tags.update({finalization.SITES[k][1]: k for k in TAGS})
    tags.update(extra or {})
    for pos, line in enumerate(lines):
        if not line.startswith('SC35 '):
            continue
        words = line.split()
        pc = int(words[1], 16)
        if pc not in tags:
            continue
        cpu, ctl, cmd, movie, phase, *tail = [int(x, 16) for x in words[2:]]
        r, ptr, n, data = tail[:15], tail[15], tail[16], tail[17:]
        require(n == len(data), 'truncated observation')
        yield dict(tag=tags[pc], pos=pos, cpu=cpu, regs=r, ptr=ptr, data=data,
                   state=[ctl >> 8 & 255, ctl >> 16 & 255, cmd & 255, cmd >> 8 & 255])


def locate(lines, prefix):
    p, = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    return p


def controller(lines, rows, epoch, start, stop):
    def hit(row):
        return locate(lines, 'TP %d stop %d %d 0' % (row['t'], row['cpu'], row['regs'][15]))

    def write(event):
        return locate(lines, 'IO34 expeed6.mipu 1 %d ' % epoch[event]['t'])

    live = [s for s in rows if start < s['t'] < stop]
    release = one([s for s in live if s['regs'][0] == 9], 'stream_end')
    select = prod.pick([s for s in live if s['t'] < release['t']], 'mode_input')[-1]
    gate = one([s for s in live if s['t'] > release['t']], 'refill_gate')
    require(select['cpu'] == release['cpu'] == 0 and release['regs'][4] == 21
            and select['config'] == [1, 0, 0, 1, 0, 1, 0, 1] and select['regs'][14] == 0x103214d3
            and release['registered9'] == 1 and gate['registered9'] == 0, 'not a mode-21 withdrawal')
    queue, key = 0xc1d4feb8, 0xc23768e8
    begin, end = hit(select), write('reset')
    scope = [s for s in witnesses(lines) if begin < s['pos'] < end]
    post, take, mode, teardown, cancel, put, get, match, irq, notify, drain = found = [
        one([s for s in scope if s['regs'][j] & mask == value], tag)
        for tag, j, mask, value in (
            ('post34', 1, -1, 0x8000), ('take34', 4, 0x8000, 0x8000), ('mode34', 0, -1, 21),
            ('teardown34', 0, 0, 0), ('cancel34', 0, 0, 0), ('cancel_put', 3, -1, key),
            ('cancel_get', 9, -1, key), ('match34', 0, -1, 1), ('irq34', 0, -1, 1),
            ('notify34', 1, -1, 0x80), ('drain34', 0, 0, 0))]
    require([s['cpu'] for s in found] == [0]*6+[1]*5 and
            all(a['pos'] < b['pos'] for a, b in zip(found, found[1:])) and
            teardown['pos'] < hit(release) < cancel['pos'] and
            match['pos'] < write('off') < locate(lines, f"MP34 {epoch['end']} end ") < write('ack') < irq['pos'],
            'foreign CPU or reordered cancellation')
    p, m = post['regs'], post['data']
    require(post['state'] == [2, 21, 2, 21] and p[0] == 0xc2377ad4
            and all(s['state'] == [4, 10, 2, 21] for s in found[1:5])
            and post['ptr'] == p[13] == select['regs'][13]-0x50
            and m[9:11] == [0x103d2215, select['regs'][0]] and m[12] == m[20] == 10
            and m[19] == 0x103215a7 and mode['regs'][:2] == [21, 1]
            and cancel['regs'][:3] == [0, 0x10264591, 0], 'wrong outgoing mode or caller')
    s, g, r = put['data'], get['regs'], match['regs']
    require(put['regs'][:5] == [queue+0x4c, queue+0x8c, 1, key, 1] and put['ptr'] == put['regs'][13]
            and s[:3] == [queue, 1, key] and s[9:11] == [0x102c1575, 21]
            and s[15] == 0x10266085 and s[23:25] == [0x103cd4f9, 0x8000]
            and g[:2] == [1, key] and g[4] == queue and g[10] == queue+0x28 and g[6] == r[13]+8
            and r[13] == drain['regs'][13] == epoch['off']['regs'][13] == match['ptr'] == drain['ptr']
            and r[9:12] == drain['regs'][9:12] == epoch['off']['regs'][9:12]
            and match['data'][1:] == [0x40, 1] and drain['data'][1:] == [0x80, 1]
            and irq['regs'][1:3] == [0x14a0002, prod.OWNER['irq34'][1]+1]
            and notify['regs'][:2] == [queue, 0x80], 'unrelated owner or drain')
    return dict(selector=select['t'], release=release['t'], refill_off=gate['t'],
                halt=epoch['off']['t'], end=epoch['end'], ack=epoch['ack']['t'], reset=epoch['reset']['t'])


def unchanged(original, observed):
    """Compare every retained line, including the unpublished tail. No clock fitting."""
    tags = ('PX', 'VF', 'MP34', 'IO34', 'TP', 'FE34', 'BY', 'LN', 'RS', 'SF34',
            'OW', 'RGB33', 'DI', 'JR')

    def select(log):
        return [s for s in log if s.partition(' ')[0] in tags and not s.startswith('LN fault')]

    a, b = map(select, (original, observed))
    require(a and a == b, 'observer changed witness sequence')
    return len(a)


def destination(lines, events, writes, reads, nals, times):
    """Ordinal 18 is the owner packet carrying the two addresses, not coded index 18."""
    read = reads[15]
    pair = read['pair']
    owners = [s for s in events if s[0] == 'owner']
    require(len(owners) == events.count(['enqueue', 1]) == 19 and
            [e[0] for e in events if e[0] in ('enqueue', 'owner')] == ['enqueue', 'owner']*19 and
            [j for j, r in enumerate(owners, 1) if r[7][5:7] == [int(x, 16) for x in pair]] == [18]
            and owners[17][7] == owners[17][8][:7], 'owner tuple mismatch')
    require(read['slot'] == 32 and read['writer'] is read['generation'] is None
            and read['planes'] == [fidelity.digest(bytes(1920*h)) for h in (1080, 540)]
            and int(pair[1], 16)-int(pair[0], 16) == 0x1ffe00 and read['time'] == nals[15][0]
            and read['latest_raw'] == 165, 'not two blank planes')
    slots = [ns for ns, addr in read['programmed']]
    records = list(map(str.split, lines))
    rp, = [s for s in records if s[:1] == ['RP'] and s[2:4] == ['2244', pair[0]]]
    t = int(rp[1])
    require(rp[4:7] == ['103beb38', '00000001', '00000001'] and rp[8] == '20102244' and rp[10] == pair[0]
            and records.count(['RS', 'set', str(t), '2244', '4', pair[0]]) == 1, 'not row 1')
    reuse = min(int(s[2]) for s in records if s[:2] == ['RS', 'set'] and s[3] == '2244'
                and int(s[2]) > t)
    takes = [s for s in records if s[:2] == ['RS', 'take'] and s[3] == '0' and int(s[2]) < reuse]
    previous, preceding, last = takes[-3:]
    require([s[4:6] for s in takes[-3:]] == [['162', '1'], ['163', '2'], ['164', '3']]
            and previous[6] != pair[0] and int(preceding[2]) < t < int(last[2]) < times['release']
            and not any(s[6] == pair[0] for s in takes)
            and any(w['time'] == int(last[2]) and w['pair'][0] == last[6] for w in writes),
            'row was consumed or last writer missing')
    cut, zero = [s for s in records if s[:1] == ['RP'] and s[2] in ('2000', '2608')
                 and times['release'] < int(s[1]) < times['halt']]
    require(cut[2:5] == ['2000', '00000120', '103bea3c'] and zero[2:5] == ['2608', '00000000', '103bec36']
            and cut[-2] == zero[-2] and int(cut[1])+96 == int(zero[1]), 'unpaired cutoff')
    gated = [s for s in records if s[:2] == ['HD', 'gate'] and int(last[2]) <= int(s[2]) < reuse]
    require(gated[0][2:] == [last[2], '163', '1', '3'] and gated[1][3:] == ['164', '0', '0']
            and all(s[3:] == ['0', '0', '0'] for s in gated[2:])
            and times['halt'] < int(gated[1][2]) < times['end'] < slots[0] < slots[1]
            < read['time'] < times['stop'] < reuse, 'channel still active or slot order changed')
    ack, = [s for s in records if s[:1] == ['OW'] and s[2:4] == ['ack', '18']]
    require(ack[4:] == ['135296', '135296'] and nals[17][0] < int(ack[1]) < nals[18][0],
            'different second bank boundary')
    return dict(yc=pair, posted=t, previous=int(previous[2]), last_take=int(last[2]),
                cutoff=int(cut[1]), disabled=int(gated[1][2]), replaced=reuse, slots=slots,
                sync=read['time'], predicted=reads[0]['time']+500500000, ack18=int(ack[1]))


def chunks(data, n):
    require(not len(data) % n, 'partial tuple')
    return [data[j:j+n] for j in range(0, len(data), n)]


def delivery(lines, nals):
    hits = list(witnesses(lines))
    emitted = [j for j, line in enumerate(lines) if line.startswith('VF ') and line.split()[2] == 'nal']
    def fetch(tag):
        return prod.pick(hits, tag)

    results = [s for s in fetch('result') if len(s['data']) > 2]
    copies, checks = fetch('stage'), fetch('threshold')
    require(len(copies) == len(checks) == 15 and len(emitted) == len(nals) > len(results) >= 18,
            'unexpected group')
    spans, packed = [], []
    for i, x in enumerate(results):
        units = chunks(x['data'][1:], 3)
        digest = lines[x['pos']+1].split()
        require(x['cpu'] == 1 and emitted[i] < x['pos'] < emitted[i+1] and len(units) == x['data'][0] and
                [kind & 255 for kind, _, _ in units] == ([9, 1] if i % 15 else [9, 7, 8, 5])
                and all(a[1]+a[2] == b[2] for a, b in zip(units, units[1:]))
                and digest == ['VC35', '%x' % units[-1][2], '%x' % units[-1][1], nals[i][1]],
                'different callback descriptor or VCL')
        if i >= 15:
            continue
        c, q = copies[i], checks[i]
        require(x['pos'] < c['pos'] < q['pos'] < results[i+1]['pos'] and c['data'] == x['data']
                and c['regs'][:3] == [0xc1d47ea8+196*i, 0xc1d3f59c+196*i, 196]
                and q['regs'][1:3] == [i+1, 15], 'stage or threshold differs')
        spans.extend([units[0][2], sum(u[1] for u in units), 0, 0])
        packed.append([units[-1][2]-units[0][1], units[0][1]+units[-1][1], int(i == 0)])
    notices = fetch('notice')
    group, error, done = (one([s for s in notices if s['regs'][0] == code], 'notice')
                          for code in (0x420c0003, 0x420c0082, 0x420c0001))
    require(error['regs'][4] == 0x240 and error['regs'][14] == 0x1075d9d9
            and done['regs'][5] == 2 and done['regs'][14] == 0x104a40b7, 'different lifecycle')
    accepted, writer, queued, request, file = [one(hits, k) for k in ('accepted', 'writer', 'queued', 'request', 'file')]
    path = [checks[-1], group, accepted, error, writer, queued, done, request, file, results[15]]
    require(all(x['pos'] < y['pos'] for x, y in zip(path, path[1:])) and
            group['data'][0] == 1 and writer['data'][0] == 0 and group['data'][1:] == writer['data'][1:]
            and writer['data'][2:] == spans and [x['regs'][0] for x in (accepted, queued, file)] == [1, 1, 0],
            'output group changed')
    table = chunks(request['data'], 6)
    containers, stored = fetch('container'), fetch('stored')
    require(request['regs'][2] == len(table) == len(containers) == len(stored) == 15
            and [s['tag'] for s in hits if s['tag'] in ('container', 'stored')] == ['container', 'stored']*15,
            'different file delivery')
    for row, expected, call, ret in zip(table, packed, containers, stored):
        def fields(record):
            return record[:3]+[record[3] & 255]+record[4:]
        require(row[:3] == expected and fields(row) == fields(call['data']) and ret['regs'][0] == 0
                and call['pos'] > file['pos'], 'container submission differs')
    retired = [s for s in notices if s['regs'][0] == 0x420c0002]
    require(len(results) == 206 and sum(s.startswith('VC35 ') for s in lines) == len(results)
            and [s['regs'][14] for s in retired] == [0x104a3a41]*15+[0x104a3d31]*4,
            'callback tail or cleanup changed')
    return dict(callback_vcl=len(results), staged=len(copies), file_entries=len(table),
                cleanup_notifications=len(retired)-len(copies))


def refill(records, owners):
    """Source FIFO order is distinct from the device's triplets and from GOP order."""
    get = prod.pick(records, 'pop')
    send = prod.pick(records, 'encode')
    require(len(owners) == 19 and len(get) >= 21 and len(send) >= 7 and
            [x['regs'][4] for x in get[:21]] == [1]*19+[0, 0], 'different underrun')
    for i, x in enumerate(get[:21]):
        r = x['regs']
        out = send[i//3]
        require(x['cpu'] == out['cpu'] == 1 and r[13] == out['regs'][13]
                and r[7] == i % 3 and x['ptr'] == r[13]+0x30 and r[14] == 0x103ddc8d and
                x['pos'] < send[i//3]['pos'] and (not i or get[i-1]['pos'] < x['pos']) and
                (i < 3 or send[i//3-1]['pos'] < x['pos']), 'different refill context')
        if i < 19:
            require(x['data'] == [0x04380780, owners[i][0], 1920, owners[i][1], 1920],
                    'owner and pop disagree')
    for i, x in enumerate(send[:7]):
        group = [owners[min(18, 3*i+j)] for j in (2, 0, 1)]
        require(x['regs'][:3] == [3110400, 1920, 3] and x['ptr'] == x['regs'][3] == x['regs'][13]+4
                and x['data'] == [v for pair in group for v in (3110400, *pair)], 'different triplet')
    return get, send


def inner(lines, events, nals):
    sites = {0x104a386a: 'pop', 0x104a3894: 'reuse', 0x104a3916: 'encode', 0x104a404a: 'mask',
             0x104a4190: 'test', 0x104a41f8: 'failed', 0x104a3de0: 'copied', 0x104a423a: 'offer'}
    records = list(witnesses(lines, sites))

    def select(tag):
        return prod.pick(records, tag)

    def state(x):
        row = lines[x['pos']-1].split()
        require(row[0] == 'IN35' and int(row[1], 16) in sites and sites[int(row[1], 16)] == x['tag']
                and x['cpu'] == 1 and int(row[3], 16) == 0xc1d3f088, 'detached controller state')
        return [int(row[2], 16)]+[int(w, 16) for w in row[4:7]]

    owners = [e[7][5:7] for e in events if e[0] == 'owner']
    pops, send = refill(records, owners)
    offers = select('offer')
    require([x['regs'][3] for x in offers] == list(range(1, 20)) and
            all(x['cpu'] == 1 and x['regs'][1] != x['regs'][3] and x['regs'][2] == 0xc1d3f228
                and x['pos'] < p['pos'] for x, p in zip(offers, pops)), 'input ring rejected a position')
    flags = [(j, [int(w, 16) for w in line.split()[1:]]) for j, line in enumerate(lines)
             if line.startswith('IF35 ')]
    last = one(records, 'failed')
    first = [(j, v) for j, v in flags if j < last['pos'] and v[2] & 0x200]
    fallback = [x for x in select('reuse') if x['pos'] < last['pos']]
    require(len(first) == len(fallback) == 2, 'missing or competing error signal')
    for n, (x, (j, signal)) in enumerate(zip(fallback, first), 19):
        r = x['regs']
        require(pops[n]['pos'] < x['pos'] < j < (pops[n+1] if n == 19 else send[6])['pos']
                and x['cpu'] == 1 and r[:2] == [0xc1d3f088, 0x200] and r[13] == pops[n]['regs'][13]
                and x['ptr'] == r[13]+4
                and signal == [1, *r[:2], r[13], 0x104a3899]
                and x['data'][:3*(n-17)] == [3110400, *owners[-1]]*(n-17), 'wrong fallback or signal')
    masks = select('mask')
    joint = next(x for x in masks if x['regs'][0] & 0x200)
    error, = [x for x in select('notice') if x['regs'][0] == 0x420c0082]
    ready, = [x for x in select('notice') if x['regs'][0] == 0x420c0003]
    result = [x for x in select('result') if len(x['data']) > 2]
    tests = select('test')
    require(joint['regs'][0] == 0x240 and state(joint) == [4, 15, 14, 14]
            and state(last) == [7, 15, 15, 0] and last['regs'][4:6] == [0xc1808d50, 0x240]
            and state(tests[14]) == [4, 15, 14, 14] and tests[14]['regs'][5] == 0x240
            and send[6]['pos'] < joint['pos'] < tests[14]['pos'] < select('stage')[14]['pos']
            < ready['pos'] < last['pos'] < error['pos'] < result[15]['pos'],
            'not the original simultaneous result and error')
    copied = select('copied')
    for j in range(18):
        x = copied[j]
        require(x['cpu'] == 1 and x['data'] == result[j]['data'] and x['ptr'] == 0xc1d3f4d8+(j+1)*196
                and x['regs'][4] == j+1 and x['regs'][7] == 0xc1d3f4d0
                and result[j]['pos'] < x['pos'] < tests[j]['pos'] < result[j+1]['pos'],
                'different result-ring entry')
        if j >= 15:
            require(state(tests[j]) == [7, j+1, 15, 0] and tests[j]['regs'][0] == 7
                    and tests[j]['regs'][5] & 0x40, 'missing state-7 bypass')
    ack, = [int(s.split()[1]) for s in lines if s.startswith('OW ') and s.split()[2:4] == ['ack', '15']]
    require(nals[14][0] < ack < nals[15][0] and locate(lines, f'OW {ack} ack 15 ')
            < pops[18]['pos'] < last['pos'] < locate(lines, f'VF {nals[15][0]} nal 15 '),
            'not the bank-15 refill')
    return dict(pops=19, first_failed=20, mask='240', state=7, second_triplet_order=[18, 16, 17],
                fallback_order=[19, 19, 19], result_slots=[16, 17, 18], last_staged=15)


def check(original, guest):
    a, _, before, _, _, _, original_closed = envelope(original)
    cfg, folder, lines, rows, events, start, closed = envelope(guest)
    require(a['build'] == cfg['build'] == 'C1.62' and a['binary'] == prod.EXPECTED and
            cfg['binary'] in (WIRE, INNER, OUTER) and closed and cfg['schedule'] == a['schedule'] == 'single_162'
            and original_closed and cfg['initial'] == a['initial'] and cfg['final'] == a['final']
            and all(prod.ddc.host_status(s) == 'PASS' for s in (a, cfg))
            and sum(s.count('LN fault') for s in lines) == (90 if cfg['binary'] == WIRE else 0),
            'not paired O')
    epoch = prod.cycles(lines, 1, prod.windows(lines, cfg['build'], prod.master(folder, cfg['build'])))[0]
    stop = one(rows, 'finished')['t']
    times = controller(lines, rows, epoch, start['t'], stop)
    times.update(stop=stop, **prod.life.close_times(lines, cfg['build'], stop))
    _, writes, reads, nals = fidelity.traffic(lines, False, long_session=True, unbound=[])
    stable_inputs(lines, writes, reads)
    require([sum(t < times[k] for t, _ in nals) for k in ('stop', 'close')] == [20, 23]
            and len(nals) == 329 and len(reads) == 22, 'emission population changed')
    out = dict(common=unchanged(before, lines), controller=times, writer=delivery(lines, nals),
               destination=destination(lines, events, writes, reads, nals, times))
    if cfg['binary'] in (INNER, OUTER):
        out['underrun'] = inner(lines, events, nals)
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('original', type=Path)
    parser.add_argument('instrumented', type=Path)
    args = parser.parse_args()
    print(json.dumps(check(args.original, args.instrumented), sort_keys=True))
