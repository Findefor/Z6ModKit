"""Reconcile stock REC condition, cached output, intent, upper request and final file."""
import argparse
from fractions import Fraction
import json
from math import gcd, isqrt
from pathlib import Path
import re
from struct import pack

from check_nikon_fidelity import cold, envelope, require
from run_nikon_ddc import BRANCH_SITES, REC_SITES, SCHEDULES


def branch_control(build, image):
    """Separate register-controlled replay. No boot edits; no forced invocation in a cold session."""
    from analyze_frame_producer import ARG, BUILDS, Trace
    from unicorn.arm_const import (UC_ARM_REG_R4 as R4, UC_ARM_REG_R5 as R5,
                                   UC_ARM_REG_R6 as R6, UC_ARM_REG_R7 as R7, UC_ARM_REG_PC as PC)
    from hashlib import sha256
    require(sha256(image).hexdigest() == cold.MASTERS[build], 'unknown master')
    cpu = Trace(image, BUILDS[build][1]).cpu
    index = int(build == 'C1.62')
    start, stop = [BRANCH_SITES[k][index] for k in ('tone_check', 'masked')]
    results = {}
    for log, hlg, expected in [(0, 0, [1, 0]), (1, 0, [0, 512]), (0, 1, [0, 1024]),
                               (1, 1, [0, 512]), (2, 0, [1, 0]), (0, 2, [1, 0])]:
        cpu.mem_write(ARG+0x30, pack('<II', log, hlg))
        for reg, value in [(R4, 1), (R5, 0), (R6, 0), (R7, ARG)]:
            cpu.reg_write(reg, value)
        cpu.emu_start(start | 1, stop, count=20)
        pair = [cpu.reg_read(reg) for reg in (R4, R5)]
        require(cpu.reg_read(PC) == stop and pair == expected, 'unexpected Thumb branch')
        results[f'{log},{hlg}'] = pair
    return results


def cache_control(build, image):
    """Test scalar and optional reason outputs separately; never infer a word read from a probe."""
    from analyze_frame_producer import ARG, BUILDS, Trace
    from unicorn import UC_HOOK_MEM_READ
    from unicorn.arm_const import (UC_ARM_REG_R4 as R4, UC_ARM_REG_R5 as R5,
                                   UC_ARM_REG_R6 as R6, UC_ARM_REG_R9 as R9, UC_ARM_REG_PC as PC)
    from hashlib import sha256
    require(sha256(image).hexdigest() == cold.MASTERS[build], 'unknown master')
    cpu = Trace(image, BUILDS[build][1]).cpu
    index = int(build == 'C1.62')
    start = REC_SITES['cached'][index] - 2
    stop = REC_SITES['precheck'][index] + 16
    reads = []
    cpu.hook_add(UC_HOOK_MEM_READ, lambda uc, access, addr, size, value, user:
                 reads.append([addr-ARG, size]), begin=ARG, end=ARG+7)
    results = []
    for value, reason in [(1, 0), (0, 512), (0, 1024), (256, 512), (1, 1024)]:
        for optional in (False, True):
            reads.clear()
            cpu.mem_write(ARG, pack('<II', value, reason) + b'\xff'*8)
            for reg, data in [(R4, ARG), (R5, ARG+12 if optional else 0), (R6, ARG+8), (R9, 0)]:
                cpu.reg_write(reg, data)
            cpu.emu_start(start | 1, stop, count=20)
            scalar = int(bool(value & 255))
            expected = pack('<II', scalar, reason if optional else 0xffffffff)
            require(cpu.reg_read(PC) == stop and cpu.mem_read(ARG+8, 8) == expected
                    and reads == ([[0, 1], [4, 4]] if optional else [[0, 1]]), 'cache access changed')
            results.append(dict(pair=[value, reason], optional=optional, reads=reads.copy(), scalar=scalar))
    return results


def classification(rows, trace):
    """Observation outcomes are not causal diagnoses. Reject truncated or impossible progress."""
    names = [e[0] for e in rows]
    upper = [e[0] for e in trace]
    require('probe_error' not in names + upper, 'probe error')
    order = ('request', 'admit', 'start', 'stop', 'moov', 'join', 'joined')
    seen = [k for k in names if k in order]
    require(seen == list(order[:len(seen)]), 'out-of-order or multiple starts')
    require(('request' in seen) == ('before_request' in upper), 'unmatched upper request')
    if not seen:
        require(not set(upper) & {'admit', 'accepted', 'finished'} and 'enqueue' not in names, 'orphan activity')
        return 'no_upper_request' if 'intent' in upper else 'no_intent_observed'
    require('intent' in upper and len(seen) >= 2, 'missing intent or admission result')
    admitted = cold.exactly(rows, 'admit')[1]
    require(admitted in (0, 1), 'unrecognized admission result')
    if not admitted:
        require(len(seen) == 2, 'START after denial')
        return 'admission_denied'
    if len(seen) == 2:
        return 'no_start_observed'
    request, start = cold.exactly(rows, 'request'), cold.exactly(rows, 'start')
    require(request[1] == start[1] and start[2] in (0, 1), 'different request or unknown start result')
    if not start[2]:
        require(len(seen) == 3, 'STOP after failed START')
        return 'start_failed'
    if 'stop' not in seen:
        return 'no_stop_observed'
    if cold.exactly(rows, 'stop')[1] or any(r[1] for r in rows[names.index('stop'):]
                                            if r[0] in ('joined', 'close')):
        return 'completion_error'
    if 'joined' not in seen or ['close', 0] not in rows[names.index('joined'):]:
        return 'completion_unobserved'
    return 'closed'


def decisions(trace, full):
    def last(kind, before):
        indices = [i for i in range(before) if trace[i][0] == kind]
        require(indices, 'missing '+kind)
        return indices[-1]

    results = []
    previous = pos = None
    returned = False
    for index, (tag, value, _) in enumerate(trace):
        if tag == 'key':
            require(pos is None or returned, 'lost condition return before next key')
            previous, pos, returned = index, None, False
        elif tag == 'condition':
            require(previous is not None, 'condition without REC key')
            require(pos is None, 'multiple conditions for one REC key')
            pos = index
        if tag != 'result':
            continue

        require(pos is not None and not returned, 'orphan or duplicate REC result')
        _, result, state = trace[pos]
        require(type(result) is int and result in (0, 1)
                and type(value) is int and value == result, 'invalid condition return')
        returned = True
        read = last('cached', pos)
        require(previous < read and trace[previous][2]['args'] == [0, 1], 'wrong REC input')
        cached = trace[read][2]['cache']
        require(trace[read][1] == cached[1] == result, 'cache/return mismatch')
        sequence = ['key', 'check', 'busy', 'derived', 'permission', 'allowed', 'precheck', 'cached', 'condition']
        calls = [(k, v) for k, v, s in trace[previous:pos+1] if k in sequence]
        require([k for k, _ in calls] == sequence and [v for k, v in calls[2:7]] == [0, 1, 1, 1, 0],
                'different precondition')
        commit = last('commit', read)
        row = trace[commit][2]
        require(cached == [row['dest'], *row['pair']] and row['mode'] == 0, 'not latest cache writer')
        outcome = dict(cache=cached, scalar=result, gate=row['words'][11:14], inhibit=row['words'][42],
                       live=[state[k] for k in ('0x16a5', '0x1688', '0x16bf', '0x1906', 'snapshot168')])
        if full:
            times = [last(k, commit) for k in ('tone_check', 'masked', 'inhibit', 'tested')]
            require(times == sorted(times) and all(trace[i][2]['source'] == row['source'] and
                    trace[i][2]['dest'] == row['dest'] and trace[i][2]['words'] == row['words']
                    for i in times), 'changed decision row')
            require(trace[times[0]][2]['pair'] == [1, 0] and
                    all(trace[i][2]['pair'] == row['pair'] for i in times[1:]), 'later inhibition')
            masks = [k for k, _, _ in trace[times[0]:times[1]] if k.endswith('_mask')]
            depth, log, hlg = outcome['live'][:3]
            expected = [0, 512] if log else [0, 1024] if hlg else [1, 0]
            require(masks == (['log_mask'] if log else ['hlg_mask'] if hlg else [])
                    and row['pair'] == expected and not outcome['inhibit'] and outcome['live'][3:] == [0, 0],
                    'unexpected profile branch')
            require(state['snapshot_tone'] == [depth, log, hlg] and outcome['gate'] == [1-depth, log, hlg],
                    'not committed from current snapshot')
            outcome.update(masks=masks, snapshot=state['snapshot_tone'])
        results.append(outcome)
    require(pos is None or returned, 'lost final condition return')
    return results


def sync_counts(lines, coded):
    """Compare final model counter with stsz, without identifying or assuming the omitted samples."""
    rows = [s.split() for s in lines if s.startswith('TP ') and s.split()[2:3] == ['sync']]
    if not rows:
        return None  # The original edge build has no TP instrumentation.
    n = len(rows)-1
    require(0 < coded <= n and all(r[3:5] == [str(i), str(int(i == n))] for i, r in enumerate(rows)),
            'incomplete sync sequence')
    return dict(non_end_sync=n, coded=coded, difference=n-coded)


def chunk_timing(report):
    """Inspect an observed sample-to-chunk table; do not correct or synthesize PCM."""
    v, a = report['video'], report['audio']
    require(v['timescale'] == 30000 and v['duration'] == v['sample_count']*1001
            and a['timescale'] == 48000 and a['duration'] == a['sample_count'], 'unexpected track ticks')
    full, tail = divmod(v['sample_count'], 15)
    nominal = Fraction(tail*1001*48000, 30000)
    residual = a['sample_count'] - full*24024
    expected = [(1, 24024, 1)] if full else []
    if tail:
        expected.append((full+1, residual, 1))
    signature = expected == list(map(tuple, a['stsc'])) and (residual > 0 if tail else residual == 0)
    return dict(stsc=a['stsc'], matches_15_picture_groups=signature, full_groups=full,
                remainder_pictures=tail, ideal_tail=str(nominal), stored_tail=residual if signature else None,
                matches_1600_per_remainder_picture=signature and residual == tail*1600,
                matches_floor_eight=signature and residual == 8*(nominal//8))


def pcm_series(reports):
    """Compare complete, independent MOVs. Never substitute the end-sync count for stsz."""
    first = reports[0]
    samples, counts = [], set()
    common = 0
    for r in reports:
        require(all(r[k] == first[k] for k in ('build', 'binary', 'initial', 'input'))
                and r['observer'] == 'rec' and r['host'] == 'PASS' and r['stage'] == 'closed'
                and r['input'] == list(map(list, cold.request(1, 10, 'off'))), 'unmatched PCM series')
        m, chunks = r['movie'], r['pcm_chunks']
        count = m['coded']
        groups, tail = divmod(count, 15)
        require(count not in counts and groups and chunks['matches_15_picture_groups']
                and chunks['remainder_pictures'] == tail and chunks['full_groups'] == groups,
                'duplicate duration or unexpected grouping')
        counts.add(count)
        actual = chunks['stored_tail']
        nominal = Fraction(tail*48000*1001, 30000)
        delta = actual - nominal
        require(actual == m['pcm_frames'] - 24024*groups and (actual > 0 if tail else actual == 0)
                and nominal == Fraction(chunks['ideal_tail']), 'inconsistent PCM counts')
        require((not delta and m['status'] == 'PASS') or
                (delta and m['status'] == 'FAIL' and Fraction(m['pcm_delta_frames']) == delta
                 and Fraction(m['movie_time']) == Fraction(count*1001, 30000)), 'unexpected clock result')
        if tail:
            common = gcd(common, actual)
        samples.append(dict(coded=count, keys=r['keys'], remainder=tail, ideal=str(nominal), stored=actual,
                            delta=str(delta), clock=m['status'], sync=r['sync_counts']))
    require(len({s['remainder'] for s in samples if s['remainder']}) >= 2,
            'need two different nonempty remainders')
    # A fixed integral quantum must divide every observed tail. Enumerate
    # all divisors, not just powers of two or those preferred by the model.
    units = sorted({q for i in range(1, isqrt(common)+1) if common % i == 0 for q in (i, common//i)})
    def fits(rounding):
        return [q for q in units if all(rounding(Fraction(s['ideal'])/q)*q == s['stored']
                                        for s in samples)]
    return dict(build=first['build'], samples=sorted(samples, key=lambda s: s['coded']),
                floor=fits(lambda x: x//1), nearest_half_up=fits(lambda x: (x+Fraction(1, 2))//1),
                ceiling=fits(lambda x: -(-x//1)),
                flat_1600=all(s['stored'] == 1600*s['remainder'] for s in samples))


def media_result(report):
    """Distinguish a closed allocation from a valid movie; preserve the strict clock failure."""
    try:
        return dict(cold.verify_fhd(report), status='PASS')
    except ValueError as exc:
        if str(exc) != 'clock mismatch':
            raise
    a, v = report['audio'], report['video']
    require(v['sample_count'] == report['untrimmed']['decoded'] and
            v['presented_count'] == report['presentation']['decoded'], 'incomplete decode')
    delta = Fraction(a['sample_count']) - Fraction(v['duration']*48000, v['timescale'])
    return dict(status='FAIL', reason='clock mismatch', coded=v['sample_count'],
                presented=v['presented_count'], pcm_frames=a['sample_count'],
                pcm_delta_frames=str(delta), sha256=report['sha256'],
                media_times={k: str(Fraction(r['duration'], r['timescale']))
                             for k, r in [('sound', a), ('video', v)]},
                movie_time=str(Fraction(report['movie_duration'], report['movie_timescale'])))


def route(config, trace, checks, stage):
    """Only the fully instrumented, post-lever Off/log/HLG tripod qualifies."""
    settings = dict(config['settings'])
    log, hlg = settings[0x126e], settings[0x12a4]
    tone = 'nlog' if log else 'hlg' if hlg else 'off'
    require(config['schedule'] in ('normal', 'rec_late') and config['medium'] == 'record' and
            config['settings'] == list(map(list, cold.request(1, 10, tone))), 'wrong profile input')
    require(checks and len(checks) == (2 if log or hlg else 1), 'missing REC decision')
    require(stage == ('no_intent_observed' if log or hlg else 'closed'), 'profile prediction failed')
    after = trace[trace.index(cold.exactly(trace, 'handler'))+1:]
    key = next(i for i, row in enumerate(after) if row[0] == 'key')
    messages = [(k, s['message'][2:], s['base']) for k, _, s in after[:key] if k.endswith('_message')]
    expected = [('depth_message', [0x16a5, 0], config['snapshot'])]
    if log or hlg:
        expected.append(('log_message' if log else 'hlg_message', [0x1688 if log else 0x16bf, 1],
                         config['snapshot']))
    require(messages == expected, 'not the original notice sequence')
    pair = [0, 512] if log else [0, 1024] if hlg else [1, 0]
    for k, _, s in after[key:]:
        if k in ('key', 'condition'):
            require(all(s[hex(i)] == value for i, value in config['settings']) and s['sink'] == 1
                    and s['0x168c'] == 1 and [s['0x16a5'], s['0x1688'], s['0x16bf']] == [0, log, hlg],
                    'REC property changed')
    require(all(c['cache'][1:] == pair for c in checks), 'wrong cached profile outcome')
    # A store address or a cached value alone is not a producer/consumer join.
    base = checks[0]['cache'][0]
    commits = [i for i, (k, _, s) in enumerate(after[:key]) if k == 'commit' and s['dest'] == base]
    require(commits, 'no pre-REC update')
    end = commits[-1]
    row = after[end][2]
    start = max(i for i, r in enumerate(after[:end]) if r[0] == 'ready')
    bits = [(k, v, s['prefix']) for k, v, s in after[start:end] if k.endswith('_bit')]
    prefixes = ['depth_bit'] + (['log_bit'] if log else ['hlg_bit'] if hlg else [])
    require(bits == [(k, 1, row['source']+0x1c) for k in prefixes] and
            row['words'][11:14] == [1, log, hlg] and row['pair'] == pair, 'not same record')
    if log or hlg:
        require(not any(k in ('command', 'queue', 'alternative', 'intent', 'trigger', 'before_request')
                        for k, _, _ in after), 'unexpected command')
    else:
        chain = ['condition', 'result', 'command', 'action', 'available', 'reserve', 'queue',
                 'alternative', 'mode', 'test', 'intent', 'transition', 'trigger', 'before_request',
                 'admit', 'accepted', 'finished']
        require([k for k, _, _ in after if k in chain] == chain, 'incomplete command chain')
        require(cold.exactly(after, 'queue')[1] == (REC_SITES['alternative'][int(config['build']=='C1.62')] | 1)
                and cold.exactly(after, 'transition')[1] == 1, 'wrong callback or transition')
    return dict(tone=tone, notices=messages, stores=bits, cache=checks[0]['cache'])


def producer_only(config, trace, stage):
    """Diagnostic negative. A cache probe outside REC does not bind a condition return."""
    require(config['settings'] == list(map(list, cold.request(1, 10, 'nlog')))
            and config['medium'] == 'record' and stage == 'no_intent_observed'
            and not any(k in ('key', 'check', 'condition', 'result', 'command', 'queue', 'intent')
                        for k, _, _ in trace), 'not an isolated no-key control')
    after = trace[trace.index(cold.exactly(trace, 'handler'))+1:]
    require([s['message'][2:] for k, _, s in after if k.endswith('_message')] ==
            [[0x16a5, 0], [0x1688, 1]], 'missing log notice')
    commits = [s for k, _, s in after if k == 'commit' and s['snapshot_tone'] == [0, 1, 0]]
    require(commits and all(s['pair'] == [0, 512] and s['words'][11:14] == [1, 1, 0]
                            and not s['mode'] for s in commits), 'no log producer')
    return dict(scope='producer_only', commits=len(commits), pair=commits[-1]['pair'])


def check(directory, *, no_key_control=False):
    config, folder, lines = envelope(directory/'replay', directory.with_suffix('.log'))
    build = config['build']
    full = config['observer'] == 'decision'
    idx = int(build == 'C1.62')
    sites = {**REC_SITES, **(BRANCH_SITES if full else {})}
    require(config['arm'] == 'late' and config['observer'] in ('rec', 'decision') and
            all(config['sites'].get(k) == v[idx] for k, v in sites.items()), 'wrong observer')
    run = json.loads((folder/'run.json').read_text())
    keys = SCHEDULES[config['schedule']]
    require(run['keys'] == keys and config['case'] == run['case'] == config['medium']
            and run['build'] == build and run['master'] == config['master'], 'wrong scheduled guest')
    presses = [Fraction(k[2:]) for k in keys.split(',') if k.startswith('r@')]
    expected = [f'{float(t):.3f}' for t in presses]
    require(re.findall(r'expeed6.keys: movie-record down at ([0-9.]+) s', '\n'.join(lines)) == expected
            and lines.count('LAB-HPD 1 22000') == 1, 'missing edge or keys')
    lever = [int(s.split(' -> ')[-1]) for s in lines if s.startswith('expeed6.keys: photo/movie selector -> ')]
    require(lever == ([1, 0, 1] if config['schedule'].startswith('cycle') else [1])
            and re.findall(r'expeed6.keys: movie-record up at ([0-9.]+) s', '\n'.join(lines))
            == [f'{float(t+Fraction(1, 10)):.3f}' for t in presses], 'wrong lever or release sequence')
    trace, rows = [[json.loads(s) for s in (folder/(name+'.jsonl')).read_text().splitlines()]
                   for name in ('ddc', 'events')]
    require(rows == run['events'], 'changed guest events')
    cold.verify_transport(trace)
    stage = classification(rows, trace)
    checks = decisions(trace, full)
    movies = list(folder.glob('*.MOV'))
    result = dict(build=build, observer=config['observer'], binary=config['binary'],
                  initial=config['initial'], host='FAIL' if config['quit_resets'] else 'PASS', stage=stage,
                  keys=keys, input=config['settings'], decisions=checks, observed_keys=sum(
                      tag == 'key' for tag, _, _ in trace), slot=sorted({tuple(row[2:]) for row in rows
                      if row[:2] == ['slot', 0]}), intent_before_sink=any(k == 'intent' for k, _, _ in
                      trace[:trace.index(cold.exactly(trace, 'handler'))]))
    if config['schedule'] == 'normal' and config['medium'] == 'record' and checks:
        require(['slot', 0, 5, cold.FREE] in rows, 'no ready slot')
        require(all(s['sink'] == 1 and s['0x168c'] == 1 for k, _, s in trace if k == 'key'),
                'not the connected condition')
    if no_key_control:
        require(full, 'no-key control needs a decision trace')
        result['negative'] = producer_only(config, trace, stage)
    elif full:
        require(['slot', 0, 5, cold.FREE] in rows and sum(k == 'key' for k, _, _ in trace) == 2,
                'missing ready medium or REC keys')
        result['route'] = route(config, trace, checks, stage)
    if stage == 'closed':
        cold.verify_flow(rows, build)
        movie, = movies
        cold.check_card(folder/'card.img', movie)
        report = cold.inspect_movie(movie)
        result['movie'] = media_result(report)
        result['pcm_chunks'] = chunk_timing(report)
        result['sync_counts'] = sync_counts(lines, result['movie']['coded'])
    elif stage.startswith('no_intent') or stage == 'no_upper_request':
        require(not movies and not run['files'], 'unexpected MOV')
    return result


def tripod(off, log, hlg):
    """Compare complete arms only. A reduced N-Log observer cannot complete a full tripod."""
    common = {k: off[k] for k in ('build', 'binary', 'observer', 'keys')}
    require(common['keys'] == SCHEDULES['normal'], 'wrong timing')
    base = None
    for report, tone, mask in [(off, 'off', 0), (log, 'nlog', 512), (hlg, 'hlg', 1024)]:
        require(all(report[k] == value for k, value in common.items()), 'mixed tripod')
        initial = {k: v for k, v in report['initial'].items() if k != 'flash.img'}
        require('card.img' in initial and (base is None or initial == base), 'unmatched initial inputs')
        base = initial
        require(report['input'] == list(map(list, cold.request(1, 10, tone))) and
                report['host'] == 'PASS' and report['observed_keys'] == 2 and
                report['stage'] == ('no_intent_observed' if mask else 'closed') and
                len(report['decisions']) == (2 if mask else 1), 'missing key decision or wrong profile')
        log_bit, hlg_bit = int(mask == 512), int(mask == 1024)
        for d in report['decisions']:
            require(d['cache'] == [off['decisions'][0]['cache'][0], int(not mask), mask]
                    and d['scalar'] == int(not mask) and d['gate'] == [1, log_bit, hlg_bit] and not d['inhibit']
                    and d['live'] == [0, log_bit, hlg_bit, 0, 0], 'different decision')
    require(off['movie']['status'] == 'PASS', 'invalid control movie')
    return dict(common, claim='claim.nikon-rec-mask', scope='partial card_movie comparison only',
                cache={name: report['decisions'][0]['cache'][1:] for name, report in
                       [('off', off), ('nlog', log), ('hlg', hlg)]})


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('capture', type=Path)
    cli.add_argument('--master', type=Path, help='optional separate isolated branch replay')
    cli.add_argument('--no-key-control', action='store_true', help='require only the N-Log producer, no REC handler')
    group = cli.add_mutually_exclusive_group()
    group.add_argument('--pcm-series', type=Path, nargs='+', metavar='CAPTURE',
                       help='test integral PCM tail quantizers across distinct closed FHD30 Off MOVs')
    group.add_argument('--tripod', type=Path, nargs=2, metavar=('NLOG', 'HLG'),
                     help='require two matching independent profile arms against Off')
    args = cli.parse_args()
    report = check(args.capture, no_key_control=args.no_key_control)
    if args.tripod:
        report['comparison'] = tripod(report, *(check(folder) for folder in args.tripod))
    if args.pcm_series:
        report['pcm_series'] = pcm_series([report, *(check(folder) for folder in args.pcm_series)])
    if args.master:
        image = args.master.read_bytes()
        report['isolated'] = branch_control(report['build'], image)
        report['isolated_cache_reads'] = cache_control(report['build'], image)
    print(json.dumps(report, indent=2))
