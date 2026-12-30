"""One closed mode-10 clip. The caller verifies boot, W8/IIP/W1 and profile proofs."""
from bisect import bisect_left
from fractions import Fraction
from pathlib import Path
import re
import subprocess
from struct import unpack_from

import check_nikon_direct_media as direct
import check_nikon_native_avc as avc
import check_nikon_mov_presentation as presentation
from check_nikon_direct_media import display, fidelity, mov, prod, require, Y


def trace(lines, nals, native):
    """Match the model's tap and emitted VCL to each tick; DI alone never counts."""
    rows = [r for s in lines if (r := s.split()) and
            (r[0] == 'DI' or (len(r) >= 3 and (r[0], r[2]) in {
                ('TP', 'sync'), ('VF', 'nal'), ('PX', 'read')}))]
    require(nals and all(a[0] < b[0] for a, b in zip(nals, nals[1:])), 'bad sync clock')
    taps, loads = {}, {}
    cursor = 0
    for i, (ns, digest) in enumerate(nals):
        require(cursor+2 < len(rows), 'interrupted AVC trace')
        tick, tap = rows[cursor:cursor+2]
        cursor += 2
        slot = avc.inputs.SLOTS[i % 6]
        require(len(tick) == 7 and tick[:5] == ['TP', str(ns), 'sync', str(i), '0']
                and int(tick[6]) & 4095 == 15 and len(tap) == 7
                and tap[:4] == ['DI', str(ns), str(i), str(slot)]
                and re.fullmatch('[0-9a-f]{64}', tap[6])
                and re.fullmatch('[0-9a-f]{64}', digest), 'bad sync or DI')
        taps[i] = tap
        if not native and i % 15 == 0:
            loads[i] = rows[cursor]
            cursor += 1
        require(cursor < len(rows) and rows[cursor] == [
            'VF', str(ns), 'nal', str(i), '1' if native else '15',
            str(int(native or i % 15 == 0)), digest], 'missing or mismatched VCL')
        cursor += 1
    require(len(rows) == cursor+1 and len(rows[-1]) == 7 and rows[-1][:1] == ['TP']
            and rows[-1][2:6] == ['sync', str(len(nals)), '1', '0']
            and int(rows[-1][1]) > nals[-1][0], 'missing terminal sync or extra AVC event')
    return taps, loads


def native_stability(lines, writes, reads):
    """Exclude MIPU writes to either AVC plane between a W1 completion and DI."""
    stores, completions, taps, paths, other = [], [], {}, 0, []
    for pos, line in enumerate(lines):
        r = line.split()
        if r[:1] == ['VF'] and r[2:3] == ['store']:
            pitch, width, y, c = map(int, r[7:])
            require((pitch, width, y, c) in ((3024, 2014, 1130, 565), (2016, 2014, 1130, 565),
                                              (1520, 1508, 846, 423)), 'unknown observed store')
            for ptr, rows in zip(r[5:7], (y, c)):
                base = int(ptr, 16)
                require(0 < base <= 2**32-(rows-1)*pitch-width, 'wrapped plane')
                stores.append((pos, int(r[1]), base, pitch, width, rows))
        elif r[:1] == ['PX'] and r[2:3] == ['path']:
            if r[4] == '1':
                paths += 1
            else:
                other.extend(fidelity.plane_ranges(*r[5:7], *map(int, r[7:])))
        elif r[:1] == ['PX'] and r[2:3] == ['w1']:
            completions.append(pos)
        elif r[:1] == ['DI']:
            taps[int(r[2])] = pos
    require(len(completions) == paths == len(writes) and taps.keys() == reads.keys(),
            'orphan W1 destination or DI')
    for i, read in reads.items():
        w = read['writer']
        start, ns = (-1, -1) if w is None else (completions[w], writes[w]['time'])
        slabs = list(fidelity.plane_ranges(*read['pair'], 1920, 1080, 1920, 1920))
        require(all(hi <= a or b <= lo for a, b in slabs for lo, hi in other),
                'other window overlaps native encoder input')
        require(start < taps[i] and all(0 < a < b <= 2**32 for a, b in slabs), 'invalid AVC planes')
        for pos, stamp, base, pitch, width, rows in stores:
            if start < pos < taps[i] or ns <= stamp <= read['time']:
                require(not any(display.movie.stream.hits_rows(a, b, base, pitch, width, rows)
                                for a, b in slabs), 'MIPU write into native AVC input')


def native_reads(aux, lines, writes):
    """The native patch passes this exact DI buffer to lab_intra; no stock PX."""
    nals = avc.coding(lines)
    taps, _ = trace(lines, nals, True)
    clocks = [w['time'] for w in writes]
    require(all(a < b for a, b in zip(clocks, clocks[1:])), 'unordered W1s')
    reads, slots = {}, {}
    latest_raw = 0
    for line in lines:
        r = line.split()
        if r[:1] == ['TP'] and r[2:4] == ['slot', '1084']:
            slots[int(r[4])] = [int(r[1]), int(r[5])]
        elif r[:1] == ['TP'] and r[2:3] == ['raw']:
            latest_raw += 1
            require(r[3:] == [str(latest_raw)], 'nonconsecutive RAW')
        elif r[:1] == ['DI']:
            i = int(r[2])
            ns = nals[i][0]
            slot = int(r[3])
            pair = r[4:6]
            require(slot in slots and slot+1 in slots, 'missing native slot programming')
            programmed = [slots[slot], slots[slot+1]]
            require(r == taps[i] and programmed[0][0] < programmed[1][0] < ns
                    and [v for _, v in programmed] == [int(a, 16) for a in pair]
                    and programmed[1][1] - programmed[0][1] == 0x1ffe00,
                    'wrong native Y/C slot')
            frame = (Path(aux) / f'input-{i}.bin').read_bytes()
            require(len(frame) == Y*3//2 and fidelity.digest(frame) == r[6], 'different native DI bytes')
            planes = [fidelity.digest(frame[:Y]), fidelity.digest(frame[Y:])]
            latest = bisect_left(clocks, ns)-1
            require(latest >= 0 and ns not in clocks and latest_raw > 0, 'ambiguous latest W1 or RAW')
            w = fidelity.binding(writes[:latest+1], pair, planes, ns, blank_control=True)
            reads[i] = dict(slot=slot, programmed=programmed, time=ns, latest_raw=latest_raw,
                            latest_w1=writes[latest]['raw_candidate'], write_index=latest,
                            writer=writes.index(w) if w else None, age_ns=ns-w['time'] if w else None,
                            pair=pair, planes=planes,
                            generation=w['marker'] if w and w['status'] == 'matched_scope' else None)
    native_stability(lines, writes, reads)
    return reads, nals


def check_card(path, movie, *, ordinal=1):
    """Exact guest filename and bytes. Never infer the clip from directory ordering."""
    require(type(ordinal) is int and ordinal in (1, 2)
            and Path(movie).name == f'DSC_{ordinal:04d}.MOV', 'wrong FAT name or ordinal')
    fidelity.cold.check_card(Path(path), Path(movie), ordinal=ordinal)


def native_movie(path, data, nals):
    """The writer marks only GOP heads in STSS, even though every VCL is an IDR."""
    geometry = avc.inspect_geometry(path)
    require((geometry['width'], geometry['height'], geometry['profile']) == (1920, 1080, 244),
            'wrong native SPS')
    packets, pcm = avc.tracks(path, True)
    edited, edited_pcm = avc.tracks(path, False)
    count = len(packets)
    require(0 < count <= len(nals) and pcm == edited_pcm, 'missing native packets or PCM')
    marks, _, _, _ = avc.sample_tables(data, packets, pcm)
    moov = mov.one(mov.boxes(data), 'moov')
    mvhd = mov._child(data, moov, 'mvhd')
    require(data[mvhd.body] == 0, 'wrong movie header')
    scale, duration = unpack_from('>II', data, mvhd.body+12)
    require(scale > 0, 'bad movie timescale')
    track = next(b for b in mov.boxes(data, moov.body, moov.end) if b.kind == 'trak')
    media = mov._child(data, track, 'mdia')
    mdhd = mov._child(data, media, 'mdhd')
    require(data[mdhd.body] == 0 and unpack_from('>II', data, mdhd.body+12) == (30000, count*1001),
            'wrong video media clock')
    edits, start, end = mov._edit(data, track, scale, 30000, count*1001)
    samples = []
    for i, p in enumerate(packets):
        pos, size = int(p['pos']), int(p['size'])
        require(p['pts'] == p['dts'] == i*1001 and p['duration'] == 1001, 'native DTS/PTS')
        avc.verify_packet(data[pos:pos+size], nals[i][1], i)
        samples.append(dict(index=i+1, pos=pos, size=size, pts=i*1001, dts=i*1001, duration=1001,
                            presented=start <= i*1001 < end, kind='I_PCM'))
    shown = [p for p in edited if 'D' not in p['flags']]
    visible = [s for s in samples if s['presented']]
    require(len(shown) == len(visible) and all(
        int(p['pos']) == s['pos'] and int(p['size']) == s['size']
        and p['dts'] == p['pts'] == s['pts']-start for p, s in zip(shown, visible)), 'native edit mismatch')
    _, audio = avc.video_tables(data)
    sound, _ = mov._track(data, audio)
    video = dict(samples=samples, sample_count=count, presented_count=len(visible),
                 width=1920, height=1080, timescale=30000, duration=count*1001, elst=edits,
                 edited_out_indices=[s['index'] for s in samples if not s['presented']],
                 sync=marks, edit_start_ticks=str(start), edit_end_ticks=str(end))
    return dict(video=video, audio=sound, movie_timescale=scale, movie_duration=duration,
                bytes=len(data), sha256=fidelity.digest(data))


def native_pcm(path, data, report):
    """Use only the audio trak: the stock PCM helper also parses stock-only avcC."""
    _, track = avc.video_tables(data)
    sound, spans = mov._track(data, track)
    require(sound == report['audio'] and sound['timescale'] == 48000
            and (sound['channels'], sound['depth']) == (2, 16)
            and sound['stts'] == [(sound['sample_count'], 1)], 'unexpected PCM layout')
    _, start, end = mov._edit(data, track, report['movie_timescale'], 48000, sound['duration'])
    require(start == 0 and end == sound['duration'], 'unexpected audio edit')
    raw = b''.join(data[a:b] for a, b in spans)
    require(len(raw) == 4*sound['sample_count'], 'unexpected PCM length')
    for ignore in ('0', '1'):
        decoded = subprocess.check_output([
            'ffmpeg', '-v', 'error', '-xerror', '-ignore_editlist', ignore, '-i', str(path),
            '-map', '0:a:0', '-c:a', 'pcm_s16le', '-f', 's16le', 'pipe:1'])
        require(decoded == raw, 'PCM decode differs from MOV')
    return fidelity.digest(raw)


def decoded(path, timeline, sources, ignore):
    """Check all NV12 pictures with and without edits, including hidden references."""
    hashes = {s['index']+1: s['digest'] for s in sources}
    expected = [hashes[t['source_read']] for t in timeline if ignore or t['presented']]
    text = subprocess.check_output([
        'ffmpeg', '-v', 'error', '-xerror', '-ignore_editlist', str(int(ignore)), '-i', str(path),
        '-map', '0:v:0', '-vsync', '0', '-pix_fmt', 'nv12', '-f', 'framehash', '-hash', 'sha256', '-'],
        text=True)
    records = [line.split(',') for line in text.splitlines() if not line.startswith('#')]
    require(len(records) == len(expected) and all(
        int(fields[-2]) == Y*3//2 and fields[-1].strip() == digest
        for fields, digest in zip(records, expected)), 'decoded picture differs from AVC input')
    return expected


def timing(data, video):
    """Stored PTS is unknown on an unassigned CTTS suffix, not an explicit zero."""
    tables, _ = avc.video_tables(data)
    count = video['sample_count']
    info, offsets = presentation.composition(data, tables, count)
    require(not info['nonzero'], 'unexpected composition offset')
    if info['coverage'] == 'partial':
        avc.ctts_coverage(data, tables, count)
    info['pts_basis'] = 'ffprobe_zero_extension' if info['coverage'] == 'partial' else 'container'
    start = Fraction(video['edit_start_ticks'])
    end = Fraction(video['edit_end_ticks'])
    require(start in (0, 1001) and end >= count*1001 and start < count*1001, 'unexpected edit')
    for i, sample in enumerate(video['samples']):
        require(sample['dts'] == sample['pts'] == i*1001 and sample['duration'] == 1001
                and sample['presented'] == (i*1001 >= start), 'wrong clock or visibility')
        sample.update(presentation.tick_fields(i*1001, offsets[i], info['coverage'] == 'absent', start, end))
    return info


def publication(data, video, reads, nals, native):
    samples = video['samples']
    if native:
        timeline = [dict(sample=i+1, pts=s['pts'], presented=s['presented'], kind='I_PCM',
                         ns=nals[i][0], generation=reads[i]['generation'], source_read=i+1,
                         slice=nals[i][1]) for i, s in enumerate(samples)]
    else:
        timeline = fidelity.publication(samples, data, reads, nals)
    return timeline


def continuity(timeline, sources):
    """A streak requires a proven new consecutive FE at every sample, never a skip."""
    by_sample = {s['index']+1: s for s in sources}
    seen, changes = set(), []
    streak = longest = 0
    previous = None
    prefix = 0
    for t in timeline:
        s = by_sample[t['source_read']]
        raw = s['raw'] if s['verified'] else None
        if t['kind'] == 'P_SKIP':
            why = 'P_SKIP'
        elif raw is None:
            why = 'unverified'
        elif raw in seen:
            why = 'repeat'
        elif previous is not None and raw < previous:
            why = 'reversal'
        elif previous is not None and raw != previous+1:
            why = 'gap'
        else:
            why = None
        if not changes and not why:
            prefix += 1
        if why:
            changes.append(dict(sample=t['sample'], reason=why, previous=previous, raw=raw))
        if raw is not None:
            seen.add(raw)
        streak = (streak+1 if why is None else 1 if why in ('gap', 'reversal') else 0)
        longest = max(longest, streak)
        previous = raw
    frames = len(timeline)
    first_break = changes[0] if changes else None
    first_60 = window_60 = 'INSUFFICIENT'
    if frames >= 60:
        first_60 = 'PASS' if prefix >= 60 else 'FAIL'
        window_60 = 'PASS' if longest >= 60 else 'FAIL'
    return dict(status='PASS' if frames and frames == longest else 'FAIL',
                strict_60='PASS' if frames == longest == 60 else 'FAIL',
                first_60=first_60, window_60=window_60,
                longest=longest, frames=frames, generations=len(seen),
                first_break=first_break, breaks=changes)


def shown_pairs(timeline, sources):
    """Use presentation positions, including skips that display an edited-out IDR."""
    by_read = {s['index']+1: s for s in sources}
    shown = [t for t in timeline if t['presented']]

    def witness(samples):
        inputs = [by_read[t['source_read']] for t in samples]
        return dict(samples=[t['sample'] for t in samples],
                    source_reads=[t['source_read'] for t in samples],
                    raws=[s['raw'] if s['verified'] else None for s in inputs])

    pair = witness(shown[:2])
    passed = False
    if len(shown) >= 2 and None not in pair['raws']:
        first, second = (by_read[k] for k in pair['source_reads'])
        passed = (first['raw'] < second['raw'] and first['raw_ns'] < second['raw_ns']
                  and first['digest'] != second['digest'])
    pair['status'] = 'PASS' if passed else 'FAIL'

    reversal = None
    for i in range(1, len(shown)):
        left, right = (by_read[t['source_read']] for t in shown[i-1:i+1])
        if left['verified'] and right['verified'] and left['raw'] > right['raw']:
            reversal = witness(shown[i-1:i+1])
            break
    return dict(first_shown_pair=pair, first_shown_reversal=reversal)


def movement(timeline, sources, reads):
    shown = [t for t in timeline if t['presented']]
    verified = [s for s in sources if s['verified']]
    latest, latest_w1 = [], []
    for s in sources:
        r = reads[s['index']]
        require(s.get('newest', r['latest_raw']) == r['latest_raw'], 'wrong latest RAW witness')
        s.update(newest=r['latest_raw'], latest_w1=r.get('latest_w1'),
                 w1_age_ns=r.get('age_ns'), writer=r['writer'])
        if r['writer'] is not None and r['writer'] == r.get('write_index'):
            latest_w1.append(s['index']+1)
        if s['verified']:
            require(r['writer'] is not None and s.get('status', 'matched_scope') == 'matched_scope'
                    and s['raw'] <= s['newest'] and s.get('age', s['load']-s['raw_ns']) == s['load']-s['raw_ns'],
                    'bad RAW age or latest generation')
            s['age'] = s['load']-s['raw_ns']
            if s['raw'] == s['newest']:
                latest.append(s['index']+1)
        elif not s.get('status'):
            s['status'] = 'no_writer' if r['writer'] is None else 'unverified'
    full = [s for s in verified if s['shown'] and s['profile'] == 'nlog']
    raws = sorted({s['raw'] for s in full})
    off = [s for s in verified if s['shown'] and s['profile'] == 'off']
    return dict(off_raws=sorted({s['raw'] for s in off}), off_presentations=sum(s['shown'] for s in off),
                coded=continuity(timeline, sources), shown=continuity(shown, sources),
                latest_w1_samples=latest_w1, latest_raw_samples=latest, latest_fraction=str(Fraction(len(latest), len(sources))),
                latest_verified_fraction=str(Fraction(len(latest), len(verified))) if verified else None,
                verified_inputs=len(verified), loads=len(sources),
                ages_ns=[s['age'] for s in verified], full_raws=raws,
                full_pixels=len({s['digest'] for s in full}), full_presentations=sum(s['shown'] for s in full),
                over_four=len(raws) > 4, skips=[t['sample'] for t in timeline if t['kind'] == 'P_SKIP'],
                unknown=[s['index']+1 for s in sources if not s['verified']])


def clip_inputs(folder, ordinal, lines, timeline, reads, sources, times):
    # The second encoder resets its input ordinals; never fall back to the first clip.
    aux = folder / ('aux' if ordinal == 1 else 'second')
    return direct.inputs(aux, lines, timeline, reads, sources, times)


def check(folder, cfg, lines, times, reads, nals, sources, native=False, *, ordinal=1, clips=1):
    """Require one guest-closed file and bind only published pictures to their actual inputs."""
    if not __debug__:
        raise RuntimeError('run with assertions enabled')
    folder = Path(folder)
    path = folder / f'DSC_{ordinal:04d}.MOV'
    require(type(clips) is int and clips in (1, 2) and type(ordinal) is int and 1 <= ordinal <= clips
            and cfg['build'] in ('C1.70', 'C1.62') and path.is_file()
            and {p.name for p in folder.glob('*.MOV')} ==
            {f'DSC_{i:04d}.MOV' for i in range(1, clips+1)}, 'wrong build or MOV set')
    require(display.ddc.host_status(cfg) == 'PASS', 'incomplete host termination')
    closing = prod.life.close_times(lines, cfg['build'], times['stop'])
    data = path.read_bytes()
    require(fidelity.digest(data) == cfg['final'][path.name], 'not the guest file')
    check_card(folder / 'card.img', path, ordinal=ordinal)
    taps, loads = trace(lines, nals, native)
    require(set(reads) == (set(taps) if native else set(loads)), 'missing or extra encoder read')
    for i, read in reads.items():
        ns = nals[i][0]
        require(read['time'] == ns and taps[i][3:6] == [str(read['slot']), *read['pair']],
                'wrong load or DI slot')
        if not native:
            require(loads[i] == ['PX', str(ns//10**6), 'read', str(i), str(read['slot']),
                                 *read['pair'], '0', '0', *read['planes']], 'not an actual PX read')
    report = native_movie(path, data, nals) if native else mov.inspect_movie(path)
    video, audio = report['video'], report['audio']
    count = video['sample_count']
    require(0 < count <= len(nals) and video['timescale'] == 30000 and report['sha256'] == cfg['final'][path.name]
            and times['start'] < nals[0][0] <= nals[-1][0] < closing['fs_close'], 'invalid publication interval')
    timeline = publication(data, video, reads, nals, native)
    ctts = timing(data, video)
    for t, s in zip(timeline, video['samples']):
        t.update(ctts=s['offset'], stored_pts=s['pts'], stored_presented=s['presented'],
                 edited_pts=int(s['zero_extended_edited_pts']) if t['presented'] else None)
    bound = clip_inputs(folder, ordinal, lines, timeline, reads, sources, times)
    require(all(not s['verified'] or times['start'] < s['raw_ns'] < s['load'] < times['key']
                and (s.get('w1') is None or s['raw_ns'] <= s['w1'] < s['load'])
                for s in bound), 'source outside accepted recording')
    coded = decoded(path, timeline, bound, True)
    shown = decoded(path, timeline, bound, False)
    visible = display.visible(timeline, bound)
    # Keep the historical two-input verdict separate from the actual presentation pair.
    visible.update(shown_pairs(timeline, bound))
    if native:
        first = bound[:2]
        pair = (len(first) == 2 and all(s['verified'] for s in first)
                and first[0]['raw'] < first[1]['raw'] and first[0]['raw_ns'] < first[1]['raw_ns']
                and first[0]['digest'] != first[1]['digest'])
        visible.update(coded_pair='PASS' if pair else 'FAIL',
                       visible_pair='PASS' if pair and all(s['shown'] for s in first) else 'FAIL',
                       reason='first two native IDRs')
    payload = mov.one(mov.boxes(data), 'mdat')
    pcm = (native_pcm if native else direct.pcm)(path, data, report)
    delta = Fraction(audio['sample_count']) - Fraction(count*1001*48000, 30000)
    movie_time = Fraction(report['movie_duration'], report['movie_timescale'])
    clock = not delta and movie_time == Fraction(count*1001, 30000)
    media = dict(status='PASS', sha256=report['sha256'], bytes=len(data), coded=count,
                 presented=len(shown), distinct_idrs=len({s['digest'] for s in bound}),
                 pcm_frames=audio['sample_count'], pcm_delta_frames=str(delta), pcm_sha256=pcm,
                 clock='PASS' if clock else 'FAIL', movie_time=str(movie_time), scene_sync='UNVERIFIED',
                 mdat_sha256=fidelity.digest(data[payload.body:payload.end]), edit=video['elst'],
                 edited_out=video['edited_out_indices'], ctts=ctts, stss=video['sync'],
                 idrs=[s['index']+1 for s in bound], coded_counts=direct.counts(timeline, bound, coded),
                 shown_counts=direct.counts([t for t in timeline if t['presented']], bound, shown))
    return dict(media=media, closing=closing, visible=visible, sources=bound, timeline=timeline,
                movement=movement(timeline, bound, reads), host='PASS',
                unpublished=[[k, r['time'], r['generation']] for k, r in reads.items() if k >= count])
