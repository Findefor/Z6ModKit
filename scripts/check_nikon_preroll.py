"""Single cold guest: prove pre-roll origin, mode change and exact FAT publication."""
import argparse
import json
from pathlib import Path
import re

from check_nikon_movie_bridge import avc, digest, fidelity, late, live, require, series
from relink_nikon_preroll import EXPECTED
from run_nikon_preroll import KEYS


def save_sites(lines):
    """A save belongs to this sealed W1 operation, not just a matching timestamp."""
    for i, s in enumerate(lines):
        if not s.startswith('PR save '):
            continue
        r = s.split()
        require(len(r) == 4 and i > 0 and i+2 < len(lines)
                and lines[i-1].startswith('JR seal '+r[3]+' ')
                and lines[i+1].startswith('VF taps '+r[3]+' ')
                and lines[i+2].split()[:5] == ['VF', r[2], 'eval', str(int(r[3])-3), r[3]],
                'save outside its sealed W1')


def replay(lines, rows):
    """In-memory capture only. Neither a DI fallback nor the two-boot bridge is allowed."""
    selected = series.schedule(rows)
    saves = [[str(r['time']), str(r['dev'])] for r in rows if r['status'] == 'matched_scope']
    events = [a for s in lines if (a := s.split()) and (a[0] in ('PR', 'DI', 'BR') or
              (a[0], a[2] if len(a) >= 3 else None) in
              {('TP', 'sync'), ('VF', 'nal'), ('PX', 'read')})]
    require(events[:len(saves)] == [['PR', 'save', *s] for s in saves], 'wrong pre-roll contents')
    events = events[len(saves):]
    require(len(events) > 1 and len(events) % 3 == 1 and len(events) <= 3*len(selected)+1,
            'incomplete or exhausted pre-roll')
    nals, frames = [], []
    for i in range(len(events)//3):
        tick, load, nal = events[3*i:3*i+3]
        r = selected[i]
        require(len(tick) == 7 and tick[0] == 'TP' and tick[2:5] == ['sync', str(i), '0']
                and int(tick[6]) & 4095 == 15 and int(tick[1]) > (nals[-1][0] if i else int(saves[-1][0]))
                and load == ['PR', 'load', tick[1], str(i), str(r['dev']), r['sha256']]
                and len(nal) == 7 and nal[:6] == ['VF', tick[1], 'nal', str(i), '1', '1']
                and re.fullmatch('[0-9a-f]{64}', nal[-1]), 'missing or different in-memory frame')
        ns = int(tick[1])
        nals.append((ns, nal[-1]))
        frames.append(dict(sample=i+1, source_fe=r['fe'], sync_ns=ns, hold=r['fe'] != series.FIRST+i,
                           diagnostic_sha256=r['sha256'], vcl_sha256=nal[-1]))
    end = events[-1]
    require(len(end) == 7 and end[0] == 'TP' and end[2:6] == ['sync', str(len(nals)), '1', '0']
            and int(end[1]) > nals[-1][0], 'no terminal sync')
    return nals, frames


def publication(count, sent, audit_tail):
    require(0 < count <= sent and (count == sent or audit_tail and count == sent-3),
            'incomplete AVC publication')
    return 'PASS' if sent == count else 'FAIL'


def key_windows(schedule, lines, keys):
    """Bind the original handler timestamps to their actual key-down windows."""
    starts = [round(float(k[2:])*1000) for k in KEYS[schedule].split(',')[1:]]
    edges = [f'expeed6.keys: movie-record {edge} at {ms/1000:.3f} s'
             for t in starts for edge, ms in (('down', t), ('up', t+100))]
    require([s for s in lines if s.startswith('expeed6.keys: movie-record ')] == edges
            and len(keys) == len(starts) and all(t*10**6 <= ns < (t+100)*10**6
                                               for ns, t in zip(keys, starts)),
            'unpaired REC key or handler outside its down/up interval')


def cache_commits(commits, decisions):
    """Do not credit an early allow written to another output's cache."""
    dest = decisions[0]['cache'][0]
    require(dest and dest == decisions[1]['cache'][0] and len(commits) == 2
            and commits[0]['source'] == commits[1]['source']
            and all(c['dest'] == dest and c['mode'] == 0 and c['pair'] == [1, 0]
                    and c['words'][11:14] == gate and not c['words'][42]
                    for c, gate in zip(commits, ([1, 1, 0], [0, 0, 0]))),
            'wrong post-HPD cache, mode or gate')


def transition(cfg, trace, lines, pointer):
    decisions = late.rec.decisions(trace, False)
    require([(x['cache'][1:], x['scalar'], x['gate'], x['inhibit']) for x in decisions] ==
            [([0, 512], 0, [1, 1, 0], 0), ([1, 0], 1, [0, 0, 0], 0)], 'wrong REC responses')
    require([d['live'] for d in decisions] == [[0, 1, 0, 0, 0], [1, 0, 0, 0, 0]], 'wrong live gate')
    require([v for k, v, s in trace if k == 'before_request'] == [pointer], 'different request')
    tags = ('key', 'condition', 'result', 'handler', 'commit', 'intent', 'before_request',
            'admit', 'accepted', 'finished')
    timed = live.correlate_stops(lines, trace, cfg['sites'], tags)
    tail = timed[next(i for i, r in enumerate(timed) if r['tag'] == 'key'):]
    require([r['tag'] for r in tail if r['tag'] != 'commit'] ==
            'key condition result handler key condition result intent before_request admit accepted key finished'.split(),
            'unexpected transition')
    key_windows(cfg['schedule'], lines, [r['time_ns'] for r in tail if r['tag'] == 'key'])
    before, after = [i for i, r in enumerate(tail) if r['tag'] == 'key'][:2]
    middle = tail[before:after]
    require([r['tag'] for r in middle] == 'key condition result handler commit commit'.split()
            and middle[3]['state']['report'] == [0, 18]
            and all(r['state']['snapshot_tone'] == ([0, 1, 0] if i < 5 else [1, 0, 0])
                    for i, r in enumerate(tail)), 'missing cache/snapshot split')
    cache_commits([r['state'] for r in middle[4:]], decisions)
    require([(v, s['inhibit']) for tag, v, s in trace if tag == 'admit'] ==
            [(decisions[1]['cache'][0], 0)], 'admission not bound to the same cache')
    times = {tag: next(r['time_ns'] for r in tail if r['tag'] == tag)
             for tag in ('handler', 'intent', 'before_request', 'accepted', 'finished')}
    times.update(cache=middle[4]['time_ns'], snapshot=middle[5]['time_ns'])
    require(35e9 <= tail[0]['time_ns'] < middle[2]['time_ns'] < 36e9 <= times['handler']
            < times['cache'] < times['snapshot'] < 39e9 <= tail[after]['time_ns'], 'misordered HPD')
    return times


def profiles(directory, folder, cfg, lines, times):
    # Sync and VCL are checked separately by replay() and the owner/bank ledger.
    path = [s for s in lines if not (s.startswith('TP ') and ' sync ' in s or
                                    s.startswith('VF ') and ' nal ' in s)]
    jobs = fidelity.traffic(path, False, long_session=True)[0]
    with (folder/'flash.img').open('rb') as flash:
        flash.seek(0x20000)
        image = flash.read()
    epochs = []
    for job in jobs.values():
        g = job['raw']
        regs = (directory/f'regs-{g}.bin').read_bytes()
        require(len(regs) == live.color.COLD_REGS and digest(regs) == job['registers'], 'wrong registers')
        tone = 'nlog' if job['pitch'] == 3024 else 'off'
        live.rom_match(image, cfg['build'], tone, regs)
        if not epochs or epochs[-1]['tone'] != tone:
            epochs.append(dict(tone=tone, first=g, start=job['time'], pitch=job['pitch']))
        epochs[-1].update(last=g, end=job['time'])
    require([e['tone'] for e in epochs] == ['nlog', 'off'] and
            times['snapshot'] < epochs[0]['end'] < times['intent'] < epochs[1]['start']
            < times['accepted'] < times['finished'] < epochs[1]['end'], 'wrong live pipeline epoch')
    return epochs


def verify(directory, reference, model, audit_tail=False):
    cfg, folder, lines = fidelity.envelope(directory/'replay', directory.with_suffix('.log'))
    control, _, other = fidelity.envelope(reference/'replay', reference.with_suffix('.log'))
    require(cfg['binary'] == EXPECTED and cfg['observer'] == 'rec' and cfg['end_at'] == 48
            and cfg['arm'] == 'late' and cfg['lane'] == cfg['build'].replace('C1.', '1')
            and [s for s in lines if s.startswith('VF bars ')] == ['VF bars 1']
            and cfg['schedule'] in KEYS and cfg['settings'] == list(map(list, live.request(1, 10, 'nlog')))
            and cfg['bars'] == '1' and cfg['medium'] == 'record' and cfg['dump_w1']
            and control['binary'] == live.EXPECTED and control['schedule'] == 'live_color'
            and control['end_at'] == 36 and not control['quit_resets']
            and all(cfg[k] == control[k] for k in ('sites', 'build', 'initial', 'settings', 'observer')),
            'not the matched single-boot diagnostic')
    keys = KEYS[cfg['schedule']]
    run = json.loads((folder/'run.json').read_text())
    require(run['keys'] == keys and [s for s in lines if s.startswith('LAB-HPD ')] ==
            ['LAB-HPD 1 22000', 'LAB-HPD 0 36000'], 'wrong HPD/key schedule')
    events, trace = [[json.loads(s) for s in (folder/(name+'.jsonl')).read_text().splitlines()]
                     for name in ('events', 'ddc')]
    require(events == run['events'] and late.rec.classification(events, trace) == 'closed', 'no closure')
    require(not any(r[0] == 'probe_error' for r in trace), 'invalid stop')
    require([r[2]['report'] for r in trace if r[0] == 'handler'] == [[1, 18], [0, 18]], 'wrong HPD reports')
    late.cold.verify_transport(trace[:next(i for i, r in enumerate(trace) if r[0] == 'handler')+1])
    pointer = late.cold.verify_flow(events, cfg['build'])
    movie = folder/'DSC_0001.MOV'
    late.cold.check_card(folder/'card.img', movie)
    times = transition(cfg, trace, lines, pointer)
    epochs = profiles(directory, folder, cfg, lines, times)
    prefix = lines[:lines.index('LAB-HPD 0 36000')]
    traffic = fidelity.traffic(prefix, False, long_session=True)
    live.require_silent_avc(prefix, *traffic[2:])
    require(traffic == fidelity.traffic(other, False, long_session=True), 'observer changed the prefix')
    rows = series.prove_frames(directory, folder, cfg, prefix, 'nlog', *traffic[:2], model)
    save_sites(lines)
    nals, frames = replay(lines, rows)
    require(len(nals) == {'preroll': 63, 'preroll_early': 60}[cfg['schedule']],
            'different measured sync count')
    banks, end = avc.inputs.batches(lines, cfg['build'], events, nals, True)
    require(times['accepted'] < nals[0][0] < times['finished'] < end, 'wrong recording interval')
    count = len(avc.tracks(movie, True)[0])
    status = publication(count, len(nals), audit_tail)
    media = avc.movie(movie, nals[:count], frames[:count])
    require(media['decoded'] == count and media['distinct'] == len({r['source_fe'] for r in frames[:count]}),
            'not all published frames verified')
    require(audit_tail or not cfg['quit_resets'], 'host reset')
    return dict(build=cfg['build'], host='FAIL' if cfg['quit_resets'] else 'PASS',
                schedule=keys, publication=status, times=times, epochs=epochs, banks=len(banks),
                log=digest(directory.with_suffix('.log').read_bytes()), rows=rows,
                published=frames[:count], unpublished=frames[count:], movie=media)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('reference', type=Path, help='same-build #96 N-Log control')
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--audit-tail', action='store_true', help='report, never approve, a lost final triple or host reset')
    args = parser.parse_args()
    result = verify(args.directory, args.reference, args.model, args.audit_tail)
    print(json.dumps(result, indent=2, sort_keys=True))
    if result['publication'] != 'PASS' or result['host'] != 'PASS':
        raise SystemExit(1)
