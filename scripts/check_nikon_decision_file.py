"""One offline recording: distinguish verified coded sources, visible sources and continuity."""
import argparse
from collections import Counter
import json
from pathlib import Path
from unittest.mock import patch

import numpy as np

import check_nikon_stream as stream
import check_nikon_stream_stop as manual
from check_nikon_stream import color, ddc, fidelity, prod, require


def marker_regions(a, b):
    """Fixed W1 bands around the eight marker taps, with a separate border."""
    delta = (np.frombuffer(a, 'u1') != np.frombuffer(b, 'u1')).reshape(1620, 1920)
    out = {}
    for key, plane, scale in [('y', delta[:1080], 1), ('cb', delta[1080:, ::2], 2),
                              ('cr', delta[1080:, 1::2], 2)]:
        inner = plane[410//scale:620//scale, 220//scale:1780//scale]
        band = plane[380//scale:650//scale, 200//scale:1800//scale]
        out[key] = dict(interior=int(inner.sum()), border=int(band.sum()-inner.sum()),
                        exterior=int(plane.sum()-band.sum()))
    return out


def verdict(sources):
    """Count verified sources only. A hidden IDR can still be shown by its skips."""
    coded, reason = stream.pair_verdict(sources)
    visible = coded == 'PASS' and all(s['shown'] > 0 for s in sources[:2])
    if coded == 'PASS' and not visible:
        reason = 'a coded source has no presentation'
    return dict(coded_pair=coded, visible_pair='PASS' if visible else 'FAIL',
                verified_sources=len({s['digest'] for s in sources if s['verified']}),
                visible_sources=len({s['digest'] for s in sources if s['verified'] and s['shown'] > 0}),
                continuity='FAIL', reason=reason)


def presentation(sources, timeline):
    counts = Counter(s['source_read'] for s in timeline if s['presented'])
    require([s['index'] for s in sources] == [i for i, t in enumerate(timeline)
                                               if t['kind'] == 'I_PCM'], 'missing coded source')
    for s in sources:
        i = s['index']
        require(s['load'] == timeline[i]['ns'], 'different sync')
        s.update(shown=counts[i+1], idr_presented=timeline[i]['presented'])
    return verdict(sources)


def manual_session(root, build):
    """Same stop observer as H1, but insist on the new physical button schedule."""
    with patch.object(prod.life, 'bind', manual.bind):
        cfg, folder, lines, rows = prod.observed(root, build, manual.SITES)
    run = json.loads((folder/'run.json').read_text())
    spec = json.loads((root/'replay/stream.json').read_text())
    require(spec['observer'] == 'stop' and spec['deadline'] == 37600
            and cfg['arm'] == 'late' and cfg['schedule'] == 'two_gops'
            and cfg['settings'] == list(map(list, ddc.request(1, 10, 'off')))
            and run['keys'] == 'v@20,r@39,r@40.30'
            and not any(l.startswith(('PR ', 'BR ')) for l in lines)
            and [l for l in lines if l.startswith('LAB-HPD ')] ==
            ['LAB-HPD 1 22000', 'LAB-HPD 1 36000']
            and [l for l in lines if l.startswith('expeed6.keys: movie-record ')] ==
            [f'expeed6.keys: movie-record {edge} at {stamp} s' for edge, stamp in
             [('down', '39.000'), ('up', '39.100'), ('down', '40.300'), ('up', '40.400')]],
            'wrong Off recording')
    require([k['args'] for k in prod.pick(rows, 'key')] == [[0, 1], [0, 1]]
            and [s['phase'] for s in prod.pick(rows, 'phase')] == list(range(8))
            and not prod.one(rows, 'accepted')['0x1688'], 'not a manual Off session')
    i = int(build == 'C1.62')
    start, stop = (prod.one(rows, tag) for tag in ('accepted', 'finished'))
    key = prod.pick(rows, 'key')[-1]
    prod.order(start, key, stop)
    active = [r for r in rows if prod.pick(rows, 'phase')[2]['t'] < r['t'] <= stop['t']]
    manual.reject_early([r for r in active if r['t'] < key['t']],
                        prod.pick(rows, 'phase')[3]['regs'][15]+1)
    _, work = manual.check_key(active, key, i, False)
    path = [r for r in active if r['t'] < key['t']]
    copy, copied, delivery, device = manual.device_message(path, key, i, False)
    prod.order(copy, copied, delivery, device, key)
    require(40_300_000_000 <= copy['t'] < key['t'] < 40_400_000_000
            and copy['regs'][7] == 1 and key['movie35'] == 3
            and manual.same(0, copy, copied, delivery) == '0x100001f',
            'wrong stop sender')
    manual.stages(active, work, stop, i, False)
    require(not manual.match(rows, 'movie_store', r4=4) and not manual.match(rows, 's35_ui', r0=0x0410003e)
            and not manual.match(rows, 's35_movie', r0=0x04180101) and not prod.pick(rows, 's35_form'),
            'automatic stop path')
    prod.verify_flow(run['events'], build)
    return cfg, folder, lines, rows, run['events'], start, True


def log_session(root):
    cfg = json.loads((root/'replay/fixture.json').read_text())
    if cfg['binary'] != 'aafa5d67a95b3efb44acf554972fadcb7909985d1e9de4d670710ad116437ebe':
        return stream.envelope(root)
    require(cfg['build'] == 'C1.62' and cfg['schedule'] == 'single_162', 'different decision observer')
    with patch.object(prod, 'EXPECTED', cfg['binary']):
        session = stream.envelope(root)
    require(not any(l.startswith(('DC36 fault', 'LN fault')) for l in session[2]), 'probe fault')
    return session


def check(root, model, *, off=False):
    """Never accept a report or a movie from a separate boot as an input."""
    if off:
        build = json.loads((root/'replay/fixture.json').read_text())['build']
        session = manual_session(root, build)
    else:
        session = log_session(root)
    cfg, folder, lines, rows, events, start, closed = session
    stop = prod.one(rows, 'finished')['t'] if prod.pick(rows, 'finished') else None
    result = dict(build=cfg['build'], host=ddc.host_status(cfg), qemu=cfg.get('qemu_exit'),
                  log_sha256=color.digest(root.with_suffix('.log').read_bytes()),
                  profile='off' if off else 'nlog', start=start['t'], stop=stop)
    if not closed:
        require(not list(folder.glob('*.MOV')), 'unexpected file without witnessed closure')
        return dict(result, guest='BLOCKED', coded_pair='FAIL', visible_pair='FAIL',
                    continuity='FAIL', reason='no close', horizon_s=cfg['end_at'])
    require(stop is not None, 'no witnessed STOP')
    closing = prod.life.close_times(lines, cfg['build'], stop)
    movie, = folder.glob('*.MOV')
    fidelity.cold.check_card(folder/'card.img', movie)
    report = stream.inspect_movie(movie)
    media = fidelity.cold.verify_fhd(report)
    jobs, writes, reads, nals = fidelity.traffic(lines, False, long_session=True, unbound=[])
    stream.stable_inputs(lines, writes, reads)
    timeline = fidelity.publication(report['video']['samples'], movie.read_bytes(), reads, nals)
    require(start['t'] < timeline[0]['ns'] <= timeline[-1]['ns'] < closing['fs_close']
            and not len(timeline) % 15, 'incomplete groups')
    owners = [e[7][5:7] for e in events if e[0] == 'owner']
    image = prod.master(folder, cfg['build'])
    sources, hashes, prior = [], {}, None
    for i, read in reads.items():
        if i >= len(timeline):
            continue
        w = writes[read['writer']] if read['writer'] is not None else None
        if w and w['status'] == 'ambiguous_marker':
            return dict(result, guest='PASS', coded_pair='BLOCKED', visible_pair='BLOCKED',
                        continuity='FAIL', reason='ambiguous full FE', media=media)
        observed, frame = stream.source(root, cfg, model, lines, jobs, writes, read, start['t'],
                                        stop, i, image, tone=result['profile'])
        if observed['verified']:
            require([j for j, pair in enumerate(owners, 1)
                     if pair == [int(a, 16) for a in observed['pair']]] == [3+i],
                    'different owner packet')
            job = jobs[w['develop']]
            observed.update(w1_ns=w['time'], vcl=nals[i][1], latest_w1=read['latest_w1'],
                            w8_stores=[s['time'] for s in job['stores']], raw_sha256=job['hashes'][0])
        if prior is not None:
            observed.update(changes=stream.contrast(prior, frame), extent=stream.extent(prior, frame),
                            regions=marker_regions(prior, frame))
        hashes[i+1] = observed['digest']
        prior = frame
        sources.append(observed)
    color.lineage.decoded(movie, timeline, hashes)
    return dict(result, guest='PASS', close=closing['close'], media=media, sources=sources,
                emitted=len(nals), skips=sum(t['kind'] == 'P_SKIP' for t in timeline), **presentation(sources, timeline))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('capture', type=Path)
    cli.add_argument('--model', type=Path, required=True)
    cli.add_argument('--off', action='store_true', help='manual two_gops control, not a log test')
    args = cli.parse_args()
    print(json.dumps(check(args.capture, args.model, off=args.off), sort_keys=True))
