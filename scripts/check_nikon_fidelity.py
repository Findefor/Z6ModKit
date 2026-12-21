"""One private cold capture at a time. Never borrow a writer or a clock from another guest."""
import argparse
from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import re

import check_nikon_cold as cold
from check_nikon_cold import require
from check_w8_input_bytes import memory, STEADY
from check_w8_pixel_audit import plane_ranges
from run_nikon_ddc import request
from w8_recorded_mov import _nal_parts, inspect_movie


def digest(data):
    return sha256(data).hexdigest()


def envelope(root, log):
    """The launcher includes hashes of the initial inputs and the guest-specific final ledgers."""
    if not __debug__:
        raise ValueError('FAT, AVC and memory validators require assertions')
    config = json.loads((root/'fixture.json').read_text())
    folder = root/config['case']
    build = config['build']
    require(config['master'] == cold.MASTERS[build] and config['pin'] == cold.PIN, 'wrong master/model')
    final = {f.name: digest(f.read_bytes()) for f in folder.iterdir()
             if f.suffix in ('.json', '.jsonl', '.MOV')}
    require(config['final'] == final, 'changed guest output')
    initial = config['initial']
    require({'flash.img', '../scene.bin', '../defaults/factory.bin'} <= initial.keys()
            and sum(key.startswith('exmcu/') for key in initial) == 6, 'missing initial inputs')
    lines = log.read_text().splitlines()
    require([line for line in lines if line.startswith('Case: ')] ==
            ['Case: '+build+' defaults', 'Case: '+build+' '+config['case']], 'mixed runs')
    require(json.loads(next(line for line in reversed(lines) if line.startswith('{"arm"'))) == config,
            'different fixture')
    start = lines.index('Case: '+build+' '+config['case'])
    require(lines[:start].count('  VTIME-END') == lines[start:].count('  VTIME-END') == 1
            and not any('VTIME-ERROR' in s for s in lines), 'incomplete run')
    with (folder/'flash.img').open('rb') as flash:
        flash.seek(0x20000)
        size = cold.graph.Graph(cold.graph.ROOT).nodes['claim.nikon-ddc']['runs'][build]['size']
        require(digest(flash.read(size)) == config['master'], 'wrong embedded master')
    run = json.loads((folder/'run.json').read_text())
    require(run['master'] == config['master'] and run['build'] == build and run['pin'] == config['pin']
            and run['case'] == config['case'] and run['files'] ==
            [[f.name, f.stat().st_size] for f in sorted(folder.glob('*.MOV'))], 'wrong run identity')
    require('  VTIME-AT '+str(config.get('end_at', 34)) in lines[start:], 'wrong end time')
    return config, folder, lines[start:]


def mark(taps, inverse):
    # Independent negative control: a blank or collapsed row is NOT generation zero.
    # No fixed amplitude transferred from one build to another.
    levels = sorted(set(taps))
    if len(taps) != 8 or len(levels) != 2 or levels[1]-levels[0] < 32:
        return None
    return sum(int(x == levels[1]) << i for i, x in enumerate(taps)) ^ (255 if inverse else 0)


def binding(writes, pair, planes, when, *, blank_control=False):
    """Fail closed on a later partial overlap, not just another use of the same pair."""
    slabs = list(plane_ranges(*pair, 1920, 1080, 1920, 1920))
    for w in reversed(writes):
        spans = plane_ranges(*w['pair'], 1920, 1080, 1920, 1920)
        if any(a < d and c < b for a, b in spans for c, d in slabs):
            require(w['pair'] == pair and w['planes'] == planes and w['time'] < when,
                    'partial overwrite, mismatch or ambiguous order')
            return w
    if blank_control:
        require(planes == [digest(bytes(1920*h)) for h in (1080, 540)], 'unobserved nonblank input')
        return None
    raise ValueError('no measured writer')


def source_status(job, bus, code):
    if not any(w['y'] == bus['base'] and w['time'] <= bus['time']
               and w['rows'] == [1130, 565] for w in job['stores']):
        return 'no_same_develop_store'
    if bus['bytes'] != [STEADY, 0, 0, 0, 0, 0, 0, 164696, 0]:
        return 'partial_or_different_reader'
    if code != job['raw']:
        return 'ambiguous_marker'
    return 'matched_scope'


def read_scope(row, bus):
    """Separate IIP guest pixel callbacks, control reads and host scratch copies."""
    values = list(map(int, row[2:]))
    require(len(values) == 14 and min(values) >= 0 and int(row[1]) == bus['develop'], 'bad site census')
    inside, outside = values[:5], values[7:12]
    require(sum(inside) == sum(bus['bytes'][:7]) and sum(outside) == bus['bytes'][7]
            and not bus['bytes'][8] and not (values[5] or values[12]), 'unaccounted read')
    tags = ('unclassified', 'pixels', 'scale', 'grid', 'commands')
    return dict(inside=dict(zip(tags, inside)), outside=dict(zip(tags, outside)),
                scratch_prior=values[6], scratch_w1=values[13])


def bind_scope(lines, writes):
    rows = [s.split() for s in lines if s.startswith('VS ')]
    if not rows:
        return None
    require(len(rows) == len(writes), 'missing site census')
    return {w['develop']: read_scope(row, w['bus']) for row, w in zip(rows, writes)}


def traffic(lines, inverse, *, blank_control=False, unbound=None, long_session=False):
    """Parse synchronous model observations, keyed by monotonically advancing develop ID, not turn."""
    jobs, writes, reads, nals, slots, other = {}, [], {}, [], {}, []
    rows = [s.split() for s in lines if s.startswith(('PX ', 'TP ', 'VF ', 'BY '))]
    require([r[2] for r in rows if r[:2] == ['VF', 'bars']] == ['invert' if inverse else '1'],
            'missing polarity')
    counts = Counter((r[0], r[2]) for r in rows if len(r) >= 3)
    raw = 0
    last_raw = last_develop = -1
    pending = None
    end = False
    for i, row in enumerate(rows):
        if len(row) < 3:
            raise ValueError('short event')
        tag = row[0], row[2]
        if tag == ('TP', 'raw'):
            raw += 1
            px, fe, job, dev, out = [r for r in rows[i+1:i+7] if r[:2] != ['VF', 'bars']][:5]
            t = int(row[1])
            require(row[3:] == [str(raw)] and px[:5] == ['PX', str(t//10**6), 'raw', str(raw), '3459520']
                    and fe[:3] == ['BY', 'fe', str(raw)] and fe[4] == '15' and int(fe[5]) in (1, 2, 4, 8)
                    and fe[6:] == ['3435200', '0'], 'FE mirror/read mismatch')
            require(job[:4] == ['VF', str(t), 'job', str(raw)] and
                    job[4:11] == '0 3040 12 4 4 2014 1130'.split() and int(job[11]) in (2016, 3024),
                    'unexpected develop')
            gen = int(fe[3])
            require(gen > last_develop and t > last_raw and dev == ['TP', str(t), 'dev', fe[3], str(int(out[4], 16))]
                    and out[:4] == ['PX', px[1], 'dev', fe[3]], 'misbound RAW')
            last_raw, last_develop = t, gen
            jobs[gen] = dict(raw=raw, time=t, address=out[4], mirror=int(fe[5]), pitch=int(job[11]),
                             registers=job[12], hashes=[px[5], out[5], job[13]], stores=[])
        elif tag == ('VF', 'store') and row[8] == '2014':
            gen = int(row[3])
            job = jobs[gen]
            require(job['time'] <= int(row[1]) and int(row[7]) == job['pitch'], 'wrong store')
            job['stores'].append(dict(time=int(row[1]), ring=int(row[4]), y=row[5], c=row[6],
                                      rows=list(map(int, row[9:]))))
        elif tag == ('PX', 'path') and row[4] != '1':
            other.extend(plane_ranges(*row[5:7], *map(int, row[7:])))
        elif tag == ('PX', 'w1'):
            path, taps, ev, mem, tp = rows[i-5:i]
            bus = memory(mem)
            t = int(tp[1])
            gen = bus['develop']
            job = jobs[gen]
            require(taps[:3] == ['VF', 'taps', str(gen)] and len(taps) == 11 and
                    ev == ['VF', str(t), 'eval', row[3], str(gen), row[5], '1'] and
                    mem[:5] == ['BY', 'mem', row[3], str(gen), row[5]], 'mixed IIP')
            require(path == ['PX', row[1], 'path', row[3], '1', *row[6:8], '1920', '1080', '1920', '1920']
                    and tp == ['TP', str(t), 'w1', row[3], *[str(int(v, 16)) for v in row[6:8]]]
                    and row[4] == '8' and row[8:12] == ['0', '0', '2073600', '1036800']
                    and int(row[1]) == t//10**6 and job['time'] <= t and job['raw'] == raw,
                    'incomplete W1 path')
            bus['time'] = t
            values = list(map(int, taps[3:]))
            code = mark(values, inverse)
            status = source_status(job, bus, code)
            writes.append(dict(time=t, develop=gen, raw_candidate=raw, pair=row[6:8], planes=row[12:],
                               bus=bus, taps=values, marker=code, status=status))
        elif tag == ('TP', 'slot') and row[3] == '1084':
            slots[int(row[4])] = [int(row[1]), int(row[5])]
        elif tag == ('TP', 'sync'):
            require(not end and pending is None and int(row[3]) == len(nals), 'unexpected sync')
            end = row[4] == '1'
            if not end:
                pending = int(row[1])
                require(int(row[6]) & 4095 == 15, 'not GOP 15')
        elif tag == ('PX', 'read'):
            idx, slot = map(int, row[3:5])
            pair = row[5:7]
            require(idx == len(nals) and idx not in reads and idx % 15 == 0 and slot == idx//15 % 2*32
                    and row[7:9] == ['0', '0'] and pending is not None and pending//10**6 == int(row[1]),
                    'read outside IDR')
            programmed = [slots[slot], slots[slot+1]]
            require(all(t < pending and v == int(a, 16) for (t, v), a in zip(programmed, pair)),
                    'slot mismatch')
            w = binding(writes, pair, row[9:], pending,
                        blank_control=unbound is not None or (blank_control and idx == 15))
            if w is None and unbound is not None:
                # Preserve actual reads without a writer, never impute a generation.
                unbound.append(idx)
            reads[idx] = dict(slot=slot, programmed=programmed, time=pending, latest_raw=raw,
                              latest_w1=writes[-1]['raw_candidate'], write_index=len(writes)-1,
                              writer=writes.index(w) if w else None, age_ns=pending-w['time'] if w else None,
                              pair=pair, planes=row[9:],
                              generation=w['marker'] if w and w['status'] == 'matched_scope' else None)
        elif tag == ('VF', 'nal'):
            n = len(nals)
            require(pending == int(row[1]) and row[3:6] == [str(n), '15', str(int(n % 15 == 0))]
                    and (n in reads) == (n % 15 == 0), 'missing read or out-of-order NAL')
            nals.append((pending, row[6]))
            pending = None
    require(all(counts[k] == raw for k in (('PX', 'raw'), ('TP', 'dev'), ('PX', 'dev'), ('VF', 'job')))
            and sum(r[:2] == ['BY', 'fe'] for r in rows) == raw, 'unpaired FE/develop')
    require(counts['VF', 'eval'] == counts['TP', 'w1'] == len(writes)
            and all(a[0] < b[0] for a, b in zip(nals, nals[1:])), 'unpaired W1 or invalid clock')
    require(pending is None and jobs and writes and raw == len(jobs) and
            len({w['develop'] for w in writes}) == len(writes), 'missing or repeated generation')
    hashes = [j['hashes'][0] for j in jobs.values()]
    if long_session:
        # A long guest may have no REC or no closure. Do not unwrap 8-bit
        # markers: source_status only accepts equality to the full FE ordinal.
        require(len(set(hashes[:256])) == min(256, raw), 'repeated RAW before marker wrap')
    else:
        require(end and reads and raw < 256 and len(set(hashes)) == raw, 'missing or repeated generation')
    for r in reads.values():
        for a, b in plane_ranges(*r['pair'], 1920, 1080, 1920, 1920):
            require(all(b <= c or d <= a for c, d in other), 'other observed window overlaps AVC input')
    return jobs, writes, reads, nals


def publication(samples, data, reads, nals):
    require(0 < len(samples) <= len(nals), 'unbound samples')
    timeline = []
    for i, s in enumerate(samples):
        t, expected = nals[i]
        start = s['pos']
        aud, nal = _nal_parts(data[start:start+s['size']])
        require(aud == b'\x09\xf0' and digest(nal) == expected and s['index'] == i+1, 'guest NAL differs')
        if i in reads:
            require(s['kind'] == 'I_PCM' and reads[i]['planes'] ==
                    [s['planes']['y']['sha256'], s['nv12_chroma_sha256']], 'IDR differs from load')
        else:
            require(s['kind'] == 'P_SKIP', 'unread non-skip')
        origin = s['reference_idr']-1
        require(origin == i-i % 15 and origin in reads, 'wrong reference')
        timeline.append(dict(sample=i+1, pts=s['pts'], presented=s['presented'], kind=s['kind'], ns=t,
                             generation=reads[origin]['generation'], source_read=origin+1, slice=expected))
    return timeline


def witness(folder, lines, config, log, diagnostic=None, *, blank_control=False):
    """Keep the original coded timeline separate from the optional W1-only host encode."""
    inverse = config['bars'] == 'invert'
    if blank_control:
        require(config['observer'] == 'fields' and config['build'] == 'C1.62',
                'blank control is specific to the C1.62 fields observer')
    require(config['arm'] == 'late' and config['medium'] == 'record' and config['dump_w1'] and
            config['schedule'] == 'normal' and config['bars'] in ('1', 'invert') and
            config['settings'] == list(map(list, request(1, 10, 'off'))), 'wrong scene or settings')
    if config['observer'] == 'plain':
        require(folder.name == 'plain' and config['sites'] == {} and
                json.loads((folder/'run.json').read_text())['keys'] == cold.RECORD and
                lines.count('LAB-HPD 1 22000') == 1 and
                [s for s in lines if s.startswith('LAB-DDC-READ ')] ==
                [f'LAB-DDC-READ {8*i:02x} {i+1} {8*(i+1)}' for i in range(32)] and
                [s for s in lines if 'movie-record down at' in s] ==
                [f'expeed6.keys: movie-record down at {t}.000 s' for t in (25, 28)],
                'not the matched minimum')
        if not list(folder.glob('*.MOV')):
            require(not any(s.startswith(('VF ', 'PX ', 'BY ')) or
                            re.match(r'^TP \d+ (raw|dev|sync|w1) ', s) for s in lines)
                    and diagnostic is None, 'incomplete pixel sequence')
            return dict(build=config['build'], binary=config['binary'], observer='plain', movie=None,
                        initial=config['initial'], host='FAIL' if config['quit_resets'] else 'PASS',
                        inverse=inverse, summary=dict(result='no_marked_activity_or_extracted_movie'),
                        log_sha256=digest(log.read_bytes()))
    else:
        require(config['observer'] in ('state', 'fields'), 'use fields, state or plain')
        cold_report = cold.check(folder.parent, log)
    jobs, writes, reads, nals = traffic(lines, inverse, blank_control=blank_control)
    sites = bind_scope(lines, writes)
    path, = folder.glob('*.MOV')
    cold.check_card(folder/'card.img', path)
    report = inspect_movie(path)
    movie = cold.verify_fhd(report)
    timeline = publication(report['video']['samples'], path.read_bytes(), reads, nals)
    if blank_control:
        require(len(timeline) >= 16 and reads[15]['writer'] is None, 'expected a published blank without writer')
    root = folder.parent.parent
    split = 1920*1080

    def planes(w):
        frame = (root/('w1-%d.bin' % w['develop'])).read_bytes()
        y, c = frame[:split], frame[split:]
        require(len(y) == split and len(c) == split//2 and [digest(y), digest(c)] == w['planes']
                and [y[1920*525+260+200*i] for i in range(8)] == w['taps'], 'W1 dump or marker mismatch')
        return y, c

    for w in writes:
        planes(w)
    # From the first AVC sync through the last non-ending sync, keep observed order,
    # including stale, unmarked and duplicate payloads. Do NOT manufacture missing turns.
    selected = [w for w in writes if nals[0][0] <= w['time'] <= nals[-1][0]]
    replay = None
    if diagnostic is not None:
        from nikon_codec import Geometry, encode_movie
        geo = Geometry(1920, 1080, (0, 0, 1920, 1080), 'nv12', (1920, 1920))
        replay = encode_movie((planes(w) for w in selected), geo, diagnostic,
                              frame_count=len(selected), fps=Fraction(30000, 1001))
    first = [w for w in writes if w['time'] <= nals[-1][0]]
    summary = dict(renders=len(jobs), pitch=sorted(Counter(j['pitch'] for j in jobs.values()).items()),
                   w1=len(first), status=dict(Counter(w['status'] for w in first)),
                   w1_during_sync=len(selected), matched_during_sync=sum(
                       w['status'] == 'matched_scope' for w in selected),
                   loads=[[n+1, r['latest_raw'], r['latest_w1'], r['generation'], r['age_ns']]
                          for n, r in reads.items()],
                   unpublished=len(nals)-len(timeline), p_skip=report['video']['p_skip_count'],
                   repeated_reference=sum(s['kind'] == 'P_SKIP' and s['presented'] for s in timeline))
    if blank_control:
        summary['blank_without_observed_writer'] = 16
    if config['observer'] == 'fields':
        summary.update(active_conversions=cold_report['active_conversions'], preset='STANDARD',
                       converted=[140, 136, 132])
    return dict(build=config['build'], binary=config['binary'], observer=config['observer'],
                initial=config['initial'], host='FAIL' if config['quit_resets'] else 'PASS',
                inverse=inverse, movie=movie, summary=summary, diagnostic=replay, jobs=jobs, writes=writes,
                reads=reads, nals=nals, timeline=timeline, log_sha256=digest(log.read_bytes()),
                **({'read_sites': sites} if sites else {}))


STATE_IDRS = (1, 16, 31, 46)


def published(arm, *, strict=False):
    rows = arm['timeline']
    idrs = [r for r in rows if r['kind'] == 'I_PCM']
    if strict:
        require(arm['observer'] == 'state' and arm['movie']['coded'] == 60 and
                [r['sample'] for r in rows] == list(range(1, 61)) and
                tuple(r['sample'] for r in idrs) == STATE_IDRS, 'not the 60-picture state experiment')
        generations = [r['generation'] for r in idrs]
        require(all(type(g) is int and 0 < g < 256 for g in generations)
                and len(set(generations)) == 4, 'need four distinct published generations')
        for r in idrs:
            read = arm['reads'].get(r['sample']-1)
            require(read and read['generation'] == r['generation'] and type(read['writer']) is int
                    and 0 <= read['writer'] < len(arm['writes']), 'missing published read or writer')
            write = arm['writes'][read['writer']]
            require(write['status'] == 'matched_scope' and write['marker'] == r['generation']
                    and write['planes'] == read['planes'] and mark(write['taps'], arm['inverse']) == r['generation'],
                    'unattributed published generation')
    return {r['sample']: r['generation'] for r in idrs}


def compare(left, right, *, strict_state=False):
    """Pair only after independent verification. Never fill gaps from another arm."""
    for key in ('binary', 'initial', 'build'):
        require(left[key] == right[key], 'different '+key)
    changed = [key for key in ('inverse', 'observer') if left[key] != right[key]]
    require(len(changed) == 1, 'not a one-factor pair')
    strict = changed == ['inverse'] and left['observer'] == 'state'
    require(not strict_state or strict, 'expected a state polarity pair')
    if not left.get('movie') or not right.get('movie'):
        require(not strict, 'missing state movie')
        return dict(factor=changed[0], media=[bool(x.get('movie')) for x in (left, right)],
                    same_generation_sequence=None, checked_inverse=0)
    a, b = (published(arm, strict=strict) for arm in (left, right))
    checked = 0
    if changed == ['inverse']:
        for ordinal, generation in a.items():
            if generation is None or generation != b.get(ordinal):
                continue
            def values(arm):
                read = arm['reads'][ordinal-1]
                write = arm['writes'][read['writer']]
                require(read['generation'] == generation and write['marker'] == generation,
                        'inconsistent marker')
                return write['taps'], read['planes'][0]
            x, hx = values(left)
            y, hy = values(right)
            require(hx != hy and len(x) == len(y) == 8 and
                    all((u == min(x)) != (v == min(y)) for u, v in zip(x, y)), 'failed inversion')
            checked += 1
        require(checked, 'no common published generation to compare')
        require(not strict or checked == len(STATE_IDRS), 'incomplete state polarity match')
    if strict_state:
        for arm in (left, right):
            require(arm['host'] == 'PASS' and developer_coverage(arm, arm.get('developer', []))['complete'],
                    'strict state needs both same-guest developer joins and clean exits')
    return dict(factor=changed[0], same_generation_sequence=a == b, checked_inverse=checked,
                complete_inverse=checked == len(a) == len(b) and checked > 0,
                same_movie=left['movie']['sha256'] == right['movie']['sha256'],
                unpublished=[arm['summary']['unpublished'] for arm in (left, right)])


def developer_coverage(arm, joined):
    expected = published(arm)
    seen = []
    for row in joined:
        for sample in row['published_idrs']:
            require(sample in expected and expected[sample] is not None
                    and expected[sample] == row['raw'], 'wrong developer generation')
            read = arm['reads'][sample-1]
            require(arm['writes'][read['writer']]['develop'] == row['develop'], 'different W1 developer')
            seen.append(sample)
    require(len(seen) == len(set(seen)), 'duplicate IDR replay')
    return dict(confirmed=sorted(seen), missing=sorted(set(expected)-set(seen)),
                complete=bool(seen) and len(seen) == len(expected))


def join_developer(result, replay):
    require(replay['status'] == 'PASS' and replay['log_sha256'] == result['log_sha256'], 'different guest log')
    strict = result.get('observer') == 'state'
    if strict:
        published(result, strict=True)
    joined = []
    for row in replay['fixtures']:
        dev = row['develop_generation']
        require(dev in result['jobs'], 'missing developer job')
        job = result['jobs'][dev]
        require(job['raw'] == row['generation'] and job['time'] == row['time_ns']
                and job['registers'] == row['registers_sha256'] and job['hashes'] ==
                [row['raw_sha256'], row['y_sha256'], row['c_sha256']], 'different FE job')
        require(row['negative_y_bytes'] and not row['next_raw_swap']['matches'], 'controls did not discriminate')
        samples = []
        for sample in result['timeline']:
            if sample['kind'] != 'I_PCM' or sample['generation'] != job['raw']:
                continue
            samples.append(sample['sample'])
        joined.append(dict(raw=job['raw'], develop=dev, published_idrs=samples))
    coverage = developer_coverage(result, joined)
    require(not strict or (coverage['complete'] and len(joined) == 4 and
            all(len(row['published_idrs']) == 1 for row in joined)), 'incomplete state developer replay')
    return joined


def capture(directory, diagnostic=None, *, blank_control=False, developer=None):
    log = directory.with_suffix('.log')
    config, folder, lines = envelope(directory/'replay', log)
    result = witness(folder, lines, config, log, diagnostic, blank_control=blank_control)
    if developer is not None:
        from check_nikon_color_fidelity import cold_replay
        from tempfile import TemporaryDirectory
        paths = sorted(directory.glob('develop-*.bin'))
        ordinals = sorted(int(path.stem.removeprefix('develop-')) for path in paths)
        require(ordinals in ([4, 11, 26, 48], [13, 20, 43, 58]), 'unexpected cold sample set')
        with TemporaryDirectory() as tmp:
            replay = cold_replay(developer, paths, log, Path(tmp))
        result['developer'] = join_developer(result, replay)
        result['developer_coverage'] = developer_coverage(result, result['developer'])
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path, help='guest directory with replay/ and sibling NAME.log')
    parser.add_argument('--diagnostic', type=Path, help='new host MOV of ordered W1 writes; not guest timing')
    parser.add_argument('--require-scope', action='store_true', help='require call-site evidence on published IDRs')
    parser.add_argument('--developer', type=Path, help='replay pinned C on this run’s RAW/register snapshots')
    parser.add_argument('--blank-control', action='store_true', help='require missing W1 and all-zero sample 16 (C1.62 fields)')
    parser.add_argument('--pair', type=Path, help='independently verified contrast')
    parser.add_argument('--strict-state', action='store_true',
                        help='require both polarities and all four same-run IDR developer joins per guest')
    args = parser.parse_args()
    if args.strict_state and not (args.pair and args.developer):
        parser.error('--strict-state needs --pair and --developer')
    result = capture(args.capture, args.diagnostic, blank_control=args.blank_control, developer=args.developer)
    if args.require_scope:
        require(result.get('read_sites'), 'no byte-level call sites')
        for s in result['timeline']:
            if s['kind'] != 'I_PCM':
                continue
            r = result['reads'][s['sample']-1]
            require(r['writer'] is not None, 'missing W1')
            w = result['writes'][r['writer']]
            c = result['read_sites'][w['develop']]
            require(r['generation'] is not None and c['inside']['pixels'] == STEADY and
                    not c['outside']['unclassified'] and not c['outside']['pixels'] and
                    c['scratch_w1'] == 1920*1620, 'unresolved guest pixels or scratch extent')
    if args.pair:
        other = capture(args.pair, blank_control=args.blank_control, developer=args.developer)
        result['contrast'] = compare(result, other, strict_state=args.strict_state)
        if args.developer:
            result['contrast']['other_developer_coverage'] = other['developer_coverage']
        if args.strict_state:
            result['strict_state'] = 'PASS'
    print(json.dumps(result, indent=2))
