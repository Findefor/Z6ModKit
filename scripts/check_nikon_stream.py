"""Verify published log sources without assuming O's clock, FE, build, length or STOP sender."""
import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np

import check_nikon_producer as prod
from check_nikon_overlap import color, ddc, fidelity, inspect_movie, one, order, replay, require, store_pair
from relink_nikon_stream import EXPECTED as WIRE, INNER, OUTER


def envelope(root):
    cfg, folder, lines = fidelity.envelope(root/'replay', root.with_suffix('.log'))
    build = cfg['build']
    require(cfg['binary'] in (prod.EXPECTED, WIRE, INNER, OUTER) and cfg['medium'] == cfg['case'] == 'record'
            and cfg['observer'] == 'rec' and cfg['dump_w1'] and cfg['bars'] == '1'
            and cfg['arm'] == 'drop' and cfg['lane'] == build.replace('C', '').replace('.', '')
            and cfg['settings'] == list(map(list, ddc.request(1, 10, 'nlog')))
            and not any(l.startswith(('PR ', 'BR ')) for l in lines)
            and [l for l in lines if l.startswith('LAB-HPD ')] ==
            ['LAB-HPD 1 22000', 'LAB-HPD 0 36000'], 'different scene or observer')
    run = json.loads((folder/'run.json').read_text())
    events, trace = [[json.loads(s) for s in (folder/(name+'.jsonl')).read_text().splitlines()]
                     for name in ('events', 'ddc')]
    require(events == run['events'] and run['keys'] == prod.KEYS[cfg['schedule']]
            and not any(s[0] == 'probe_error' for s in trace), 'wrong ledger')
    sites = prod.life.markers(int(build == 'C1.62'), 'W')
    sites.update({k: p[int(build == 'C1.62')] for k, p in prod.EXTRA.items()})
    i = int(build == 'C1.62')
    cells = ((0xc253db24, 0xc253daa8, 0xc253db84, 0xc256142c),
             (0xc253ae7c, 0xc253ae00, 0xc253aedc, 0xc255e780))
    require(tuple(cfg['cells'][k] for k in prod.life.WATCH) == cells[i]
            and cfg['snapshot'] == ddc.full.CELLS[i][2], 'wrong live or snapshot address')
    fixed = {'../scene.bin', '../defaults/factory.bin'} | {
        f'exmcu/{k}.bin' for k in ('0101', '0106', '0202', '0205', '0207', '0208')}
    require(cfg['initial'].keys() == fixed | {'card.img', 'flash.img'} and
            all(color.digest((folder/k).read_bytes()) == cfg['initial'][k] for k in fixed),
            'different initial inputs')
    binder = prod.life.bind
    if 's35_pop' in cfg['sites']:
        from check_nikon_stream_stop import bind as binder, SITES
        sites.update({k: p[i] for k, p in SITES.items()})
    elif 'merge35' in cfg['sites']:
        from nikon_stream_cfg_probe import SITES
        sites.update({k: p[i] for k, p in {**prod.OWNER, **prod.TASK, **SITES}.items()
                      if k in prod.OWNER or k in prod.TASK or
                      k in ('merge35', 'restore35', 'changed35', 'factory35', 'node77_35')})
    require(sites == cfg['sites']
            and len(set(cfg['sites'].values())) == len(cfg['sites']), 'missing or aliased PC')
    rows = binder(lines, trace, cfg['sites'], cfg['cells'], [r for r in events if r[0] == 'key4'])
    prod.verify_transport([r for r in trace if r[0] != 'handler' or r[2]['report'][0]])
    require([s['report'] for s in prod.pick(rows, 'handler')] == [[1, 18], [0, 18]]
            and all(s.get(hex(k)) == v for _, _, s in trace for k, v in cfg['settings']),
            'different stored inputs')
    intent, request, admit, opener, start = [one(rows, k) for k in
                                             ('intent', 'before_request', 'admit', 'opener', 'accepted')]
    order(intent, request, admit, opener, start)
    closed = ['fs_close'] in events
    if closed:
        ptr = prod.verify_flow(events, build)
    else:
        stop = ['stop', 0]
        require([e for e in events if e[0] == 'stop'] ==
                [stop]*len(prod.pick(rows, 'finished')) and not any(e[0] in
                ('fs_close', 'moov', 'switch', 'join', 'joined', 'probe_error') for e in events),
                'ambiguous unfinished record')
        ptr = prod.open_flow(events[:events.index(stop)] if stop in events else events, build)
    require(request['regs'][0] == ptr and not admit['inhibit'] and opener['preset'] == [1, 2, 0],
            'no admitted upper request')
    return cfg, folder, lines, rows, events, start, closed


def hits_rows(lo, hi, base, pitch, width, rows):
    """First row whose active end is strictly beyond lo; ignore padding."""
    first = max(0, (lo-base-width)//pitch+1)
    return first < rows and base+first*pitch < hi


def stable_inputs(lines, writes, reads):
    """Close the gap after the IIP journal seal, including preview and blank reads."""
    stores, completed, actual, paths = [], [], {}, 0
    for pos, line in enumerate(lines):
        if not line.startswith(('VF ', 'PX ')):
            continue
        s = line.split()
        if s[0] == 'VF' and s[2] == 'store':
            pitch, width, y, c = map(int, s[7:])
            require((pitch, width, y, c) in ((3024, 2014, 1130, 565), (2016, 2014, 1130, 565),
                                             (1520, 1508, 846, 423)), 'unknown observed store')
            for ptr, rows in zip(s[5:7], (y, c)):
                addr = int(ptr, 16)
                require(0 < addr <= 2**32-(rows-1)*pitch-width, 'wrapped plane')
                stores.append((pos, int(s[1]), addr, pitch, width, rows))
        elif s[0] == 'PX' and s[2] == 'path' and s[4] == '1':
            paths += 1
        elif s[0] == 'PX' and s[2] == 'w1':
            completed.append(pos)
        elif s[0] == 'PX' and s[2] == 'read':
            actual[int(s[3])] = pos
    require(len(completed) == paths == len(writes) and actual.keys() == reads.keys(),
            'orphan W1 destination or read')
    # traffic() already binds every W1 to a preceding path and rejects
    # later partial W1 writes and overlapping non-W1 windows.
    for i, read in reads.items():
        w = read['writer']
        start, ns = (-1, -1) if w is None else (completed[w], writes[w]['time'])
        slabs = list(fidelity.plane_ranges(*read['pair'], 1920, 1080, 1920, 1920))
        require(all(0 < a < b <= 2**32 for a, b in slabs)
                and (slabs[0][1] <= slabs[1][0] or slabs[1][1] <= slabs[0][0])
                and start < actual[i], 'invalid or overlapping AVC planes')
        for pos, stamp, base, pitch, width, rows in stores:
            if start < pos < actual[i] or ns <= stamp <= read['time']:
                require(not any(hits_rows(a, b, base, pitch, width, rows) for a, b in slabs),
                        'MIPU write into AVC input before consumption')


def contrast(a, b):
    """Byte differences, not just changing metadata or a generation label."""
    y = color.W1_Y
    require(len(a) == len(b) == y*3//2, 'invalid NV12 length')
    changed = np.frombuffer(a, 'u1') != np.frombuffer(b, 'u1')
    return dict(y=int(changed[:y].sum()), cb=int(changed[y::2].sum()), cr=int(changed[y+1::2].sum()))


def extent(a, b):
    """Inclusive changed-pixel bounds in each plane's own grid."""
    mask = (np.frombuffer(a, 'u1') != np.frombuffer(b, 'u1')).reshape(1620, 1920)

    def bounds(plane):
        y, x = np.where(plane)
        if not len(y):
            return None
        return list(map(int, (x.min(), y.min(), x.max(), y.max())))

    return dict(y=bounds(mask[:1080]), cb=bounds(mask[1080:, ::2]), cr=bounds(mask[1080:, 1::2]))


def pair_verdict(sources):
    # Do not silently skip a blank IDR to find a more convenient pair.
    if len(sources) < 2:
        return 'FAIL', 'no second coded group'
    first, second = sources[:2]
    if not first['verified'] or not second['verified']:
        return 'FAIL', 'unverified IDR input'
    if (first['index'] != 0 or second['index'] != 15 or second['raw'] <= first['raw']
            or second['raw_ns'] <= first['raw_ns'] or second['load'] <= first['load']):
        return 'FAIL', 'wrong group or generation order'
    if first['digest'] == second['digest'] or not any(second['changes'].values()):
        return 'FAIL', 'identical pixels'
    return 'PASS', 'two sources, not continuity'


def source(root, cfg, model, lines, jobs, writes, read, start, stop, index, image, *, tone='nlog'):
    frame = (root/f'input-{index}.bin').read_bytes()
    digest = color.digest(frame)
    require(len(frame) == color.W1_Y*3//2 and
            [color.digest(frame[:color.W1_Y]), color.digest(frame[color.W1_Y:])] == read['planes']
            and [s for s in lines if s.startswith('DI ') and int(s.split()[2]) == index] ==
            ['DI %d %d %d %s %s %s' % (read['time'], index, read['slot'], *read['pair'], digest)],
            'tap differs from the actual load')
    result = dict(verified=False, index=index, digest=digest, newest=read['latest_raw'],
                  pair=read['pair'], load=read['time'], raw=read['generation'])
    if read['writer'] is None or read['generation'] is None:
        return dict(result, reason='no bound W1 generation', blank=not any(frame)), frame
    w = writes[read['writer']]
    dev = w['develop']
    job = jobs[dev]
    if not start < job['time'] <= w['time'] < read['time'] < stop:
        return dict(result, reason='not inside recording'), frame
    require(read['generation'] == w['marker'] == w['raw_candidate'] == job['raw']
            and w['pair'] == read['pair'] and read['planes'] == w['planes']
            and w['status'] == 'matched_scope' and len(read['programmed']) == 2
            and all(start < ns < read['time'] and addr == int(plane, 16)
                    for (ns, addr), plane in zip(read['programmed'], read['pair'])),
            'not a fresh bound picture')
    if job['pitch'] != 3024:
        return dict(result, reason='not the measured wide path'), frame
    store_pair(job)
    require([s for s in lines if s.startswith('FE34 ') and int(s.split()[2]) == job['raw']] ==
            ['FE34 %d %d 2022 1138 15' % (job['time'], job['raw'])], 'not one fresh FE render')
    regs = (root/f'regs-{job["raw"]}.bin').read_bytes()
    sample = color.render(lines, job, job['raw'])
    prod.profile(regs, image, cfg['build'], tone, sample)
    checked, count = replay(root, cfg, model, lines, jobs, w, index=index)
    require(digest == checked and count == 75090, 'different encoder image or incomplete IIP batch')
    return dict(result, verified=True, develop=dev, iip_reads=count, exposure=sample['exposure'],
                taps=w['taps'],
                raw_ns=job['time'], age_ns=read['time']-job['time'], w1_age_ns=read['time']-w['time']), frame


def manual_control(root, model):
    """Positive control for the two-group writer; explicitly not an N-Log input."""
    import check_nikon_stream_stop as manual
    cfg, folder, lines = fidelity.envelope(root/'replay', root.with_suffix('.log'))
    require(cfg['schedule'] == 'brief' and cfg['arm'] == 'late' and
            cfg['settings'] == list(map(list, ddc.request(1, 10, 'off'))), 'not the Off control')
    timing = manual.check(root, cfg['build'])
    movie, = folder.glob('*.MOV')
    fidelity.cold.check_card(folder/'card.img', movie)
    report = inspect_movie(movie)
    media = fidelity.cold.verify_fhd(report)
    jobs, writes, reads, nals = fidelity.traffic(lines, False, long_session=True, unbound=[])
    stable_inputs(lines, writes, reads)
    timeline = fidelity.publication(report['video']['samples'], movie.read_bytes(), reads, nals)
    owners = [e[7][5:7] for e in json.loads((folder/'run.json').read_text())['events'] if e[0] == 'owner']
    close = prod.life.close_times(lines, cfg['build'], timing['stop'])
    require((media['coded'], media['presented'], media['distinct_idrs']) == (30, 29, 2)
            and list(reads) == [0, 15] and timeline[-1]['ns'] < close['fs_close'], 'unexpected control file')
    image = prod.master(folder, cfg['build'])
    verified = []
    for k in (0, 15):
        # Allow post-STOP drain only in this separately named negative.
        s, _ = source(root, cfg, model, lines, jobs, writes, reads[k], timing['start'],
                      close['fs_close'], k, image, tone='off')
        require(s['verified'] and s['raw'] == (251 if k else 228)
                and [j+1 for j, p in enumerate(owners) if p == [int(a, 16) for a in s['pair']]] == [3+k],
                'different Off consumer')
        verified.append(s)
    require(verified[0]['load'] < timing['stop'] < verified[1]['raw_ns'], 'not the Off drain')
    color.lineage.decoded(movie, timeline, {s['index']+1: s['digest'] for s in verified})
    return dict(build=cfg['build'], host=ddc.host_status(cfg), guest='PASS', profile='off',
                two_sources='FAIL', reason='Off, second RAW after STOP', media=media, sources=verified,
                stop=timing['stop'], close=timing['close'], owners=len(owners))


def check(root, model):
    cfg, folder, lines, rows, events, start, closed = envelope(root)
    host = ddc.host_status(cfg)
    jobs, writes, reads, nals = fidelity.traffic(lines, False, long_session=True, unbound=[])
    stable_inputs(lines, writes, reads)
    result = dict(build=cfg['build'], host=host, accepted=start['t'], typed=start['0x1688'],
                  emitted=len(nals), idr_reads=len(reads), enqueue=events.count(['enqueue', 1]))
    stop = one(rows, 'finished')['t'] if prod.pick(rows, 'finished') else None
    timeline = []
    if closed:
        require(stop is not None, 'no witnessed STOP')
        closing = prod.life.close_times(lines, cfg['build'], stop)
        movie, = folder.glob('*.MOV')
        fidelity.cold.check_card(folder/'card.img', movie)
        report = inspect_movie(movie)
        media = fidelity.cold.verify_fhd(report)
        timeline = fidelity.publication(report['video']['samples'], movie.read_bytes(), reads, nals)
        require(start['t'] < timeline[0]['ns'] <= timeline[-1]['ns'] < closing['fs_close'],
                'publication outside recording')
    image = prod.master(folder, cfg['build'])
    sources, hashes, prior = [], {}, None
    visible = Counter(s['source_read'] for s in timeline if s['presented'])
    attempts = []
    end = stop if stop is not None else cfg['end_at']*10**9
    for i in sorted(reads):
        published = i < len(timeline)
        if not published and (i > 15 or reads[i]['time'] >= end):
            continue
        observed, frame = source(root, cfg, model, lines, jobs, writes, reads[i], start['t'], end, i, image)
        if prior is not None:
            observed['changes'] = contrast(prior, frame)
            observed['extent'] = extent(prior, frame)
        observed['vcl'] = nals[i][1]
        prior = frame
        if not published:
            attempts.append(observed)
            continue
        require(reads[i]['time'] == timeline[i]['ns'], 'different sync')
        observed.update(shown=visible[i+1], idr_presented=timeline[i]['presented'])
        sources.append(observed)
        hashes[i+1] = observed['digest']
    result.update(unpublished=attempts, stop=stop)
    if not closed:
        require(not list(folder.glob('*.MOV')), 'unexpected file without witnessed closure')
        return dict(result, guest='BLOCKED', two_sources='FAIL', reason='no close')
    color.lineage.decoded(movie, timeline, hashes)
    verdict, reason = pair_verdict(sources)
    return dict(result, guest='PASS', close=closing['close'], sources=sources,
                skips=sum(s['kind'] == 'P_SKIP' for s in timeline), media=media,
                two_sources=verdict, reason=reason)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('capture', type=Path)
    cli.add_argument('--model', type=Path, required=True)
    cli.add_argument('--off-control', action='store_true', help='manual 39/40 STOP observer, not a log test')
    args = cli.parse_args()
    audit = manual_control if args.off_control else check
    print(json.dumps(audit(args.capture, args.model), sort_keys=True))
