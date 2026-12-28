"""Offline media half of the direct-mode check. Caller authenticates the boot and RAW lineage."""
from collections import Counter
from pathlib import Path
import subprocess

import numpy as np

import check_nikon_display_frames as display
from check_nikon_display_frames import fidelity, prod, require
import w8_recorded_mov as mov

Y = 1920 * 1080
MOVIE = 'DSC_0001.MOV'


def pcm(path, data, report):
    """Compare decoded stereo bytes with the actual audio sample intervals, not silence assumptions."""
    moov = mov.one(mov.boxes(data, 0, len(data)), 'moov')
    for trak in mov.boxes(data, moov.body, moov.end):
        if trak.kind != 'trak':
            continue
        track, intervals = mov._track(data, trak)
        if track['kind'] == 'soun':
            break
    else:
        raise ValueError('missing PCM')
    require(track == report['audio'] and
            (track['channels'], track['depth'], track['sample_rate']) == (2, 16, 48000)
            and track['stts'] == [(track['sample_count'], 1)], 'unexpected PCM layout')
    _, start, end = mov._edit(data, trak, report['movie_timescale'], 48000, track['duration'])
    require(start == 0 and end == track['duration'], 'unexpected audio edit')
    raw = b''.join(data[a:b] for a, b in intervals)
    for ignore in ('0', '1'):
        decoded = subprocess.check_output([
            'ffmpeg', '-v', 'error', '-xerror', '-ignore_editlist', ignore, '-i', str(path),
            '-map', '0:a:0', '-c:a', 'pcm_s16le', '-f', 's16le', 'pipe:1'])
        require(decoded == raw, 'PCM decode differs from MOV')
    return fidelity.digest(raw)


def inputs(aux, lines, timeline, reads, sources, times):
    """Every published IDR must have a DI digest, even if its producer is unproven."""
    proofs = {s['index']: s for s in sources}
    require(len(proofs) == len(sources), 'duplicate source')
    witnesses = {}
    for line in lines:
        if line.startswith('DI '):
            witnesses.setdefault(int(line.split()[2]), []).append(line)
    bound = []
    prior = None
    for sample in timeline:
        if sample['kind'] != 'I_PCM':
            continue
        k = sample['sample'] - 1
        read = reads[k]
        frame = (aux / f'input-{k}.bin').read_bytes()
        digest = fidelity.digest(frame)
        require(len(frame) == Y*3//2 and
                [fidelity.digest(frame[:Y]), fidelity.digest(frame[Y:])] == read['planes']
                and witnesses.get(k) == ['DI %d %d %d %s %s %s' %
                                         (read['time'], k, read['slot'], *read['pair'], digest)],
                'missing or mismatched AVC input')
        proof = proofs.pop(k, None)
        source = dict(index=k, verified=False, raw=None, digest=digest, load=read['time'])
        if proof is not None:
            require(proof['digest'] == digest and proof['load'] == read['time']
                    and type(proof['verified']) is bool, 'foreign input proof')
            source.update(proof)
        if source['verified']:
            require(source['mode'] == 10 and source['raw'] == read['generation']
                    and times['start'] < source['raw_ns'] < read['time'] < times['key']
                    and source['raw_sha'] and source['boot'] and source['instance']
                    and source['profile'] and source['exposure'] is not None, 'not a fresh mode-10 source')
        if prior is not None:
            source['changes'] = display.movie.stream.contrast(prior, frame)
        prior = frame
        bound.append(source)
    require(not proofs, 'source outside published IDRs')
    confirmed = [s for s in bound if s['verified']]
    require(len({(s['boot'], s['instance']) for s in confirmed}) <= 1, 'mixed boots or graphs')
    return bound


def counts(timeline, sources, hashes):
    """Separate repeated pictures from repeated proven generations and unknown origins."""
    require(len(timeline) == len(hashes), 'missing decoded picture')
    origins = {s['index']+1: s for s in sources}
    confirmed = [origins[t['source_read']] for t in timeline if origins[t['source_read']]['verified']]
    generations = {s['raw'] for s in confirmed}
    return dict(frames=len(timeline), skips=sum(t['kind'] == 'P_SKIP' for t in timeline),
                distinct_pixels=len(set(hashes)), repeated_pixels=len(hashes)-len(set(hashes)),
                confirmed_frames=len(confirmed), confirmed_sources=len(generations),
                repeated_sources=len(confirmed)-len(generations), unknown=len(timeline)-len(confirmed),
                by_idr=dict(Counter(t['source_read'] for t in timeline)))


def check(folder, cfg, lines, times, reads, nals, sources):
    """Require one closed FAT MOV and bind the complete published prefix, not unpublished loads."""
    if not __debug__:
        raise RuntimeError('run with assertions enabled')
    folder = Path(folder)
    path = folder / MOVIE
    require(cfg['build'] in ('C1.70', 'C1.62') and list(folder.glob('*.MOV')) == [path],
            'wrong build or MOV set')
    require(display.ddc.host_status(cfg) == 'PASS', 'incomplete host termination')
    closing = prod.life.close_times(lines, cfg['build'], times['stop'])
    data = path.read_bytes()
    require(fidelity.digest(data) == cfg['final'][MOVIE], 'not the guest file')
    fidelity.cold.check_card(folder / 'card.img', path)
    report = mov.inspect_movie(path)
    media = display.rec.media_result(report)
    require(media['status'] == 'PASS' and media['sha256'] == cfg['final'][MOVIE],
            'incomplete media or invalid clock')
    video = report['video']
    samples = video['samples']
    require(all(s['pts'] == s['dts'] == k*1001 and s['presented'] == bool(k)
                for k, s in enumerate(samples)), 'changed timestamp or edit list')
    timeline = fidelity.publication(samples, data, reads, nals)
    require(len(timeline) == media['coded'] and times['start'] < timeline[0]['ns']
            <= timeline[-1]['ns'] < closing['fs_close'], 'publication outside guest interval')
    payload = mov.one(mov.boxes(data, 0, len(data)), 'mdat')
    media.update(mdat_sha256=fidelity.digest(data[payload.body:payload.end]),
                 pcm_sha256=pcm(path, data, report), edit=video['elst'],
                 edited_out=video['edited_out_indices'], idrs=video['sync'])
    bound = inputs(folder / 'aux', lines, timeline, reads, sources, times)
    display.color.lineage.decoded(path, timeline, {s['index']+1: s['digest'] for s in bound})
    visible = display.visible(timeline, bound)
    presented = [t for t in timeline if t['presented']]
    media['coded_counts'] = counts(timeline, bound, report['untrimmed']['frame_sha256'])
    media['shown_counts'] = counts(presented, bound, report['presentation']['frame_sha256'])
    return dict(media=media, closing=closing, visible=visible, sources=bound, timeline=timeline,
                unpublished=[[k, r['time'], r['generation']] for k, r in reads.items() if k >= len(timeline)],
                host='PASS')


def selected(result):
    """First actually presented sample per IDR, including skip-only presentations."""
    by_idr = {}
    for item in result['timeline']:
        if item['presented']:
            by_idr.setdefault(item['source_read'], item['sample'])
    return [(s, by_idr[s['index']+1]) for s in result['sources'] if s['index']+1 in by_idr]


def choose(left, right):
    def rank(pair):
        (a, _), (b, _) = pair
        verified = a['verified'] and b['verified']
        return (verified, verified and a['raw_sha'] == b['raw_sha'],
                verified and a['exposure'] == b['exposure'],
                verified and a['raw'] == b['raw'], a['verified'] + b['verified'])

    pairs = [(a, b) for a in selected(left) for b in selected(right)]
    require(pairs, 'no displayed pictures to compare')
    return max(pairs, key=rank)


def picture(folder, result, choice):
    source, sample = choice
    path = Path(folder) / MOVIE
    require(fidelity.digest(path.read_bytes()) == result['media']['sha256'], 'different comparison MOV')
    position = [t['sample'] for t in result['timeline'] if t['presented']].index(sample)
    frame = subprocess.check_output([
        'ffmpeg', '-v', 'error', '-xerror', '-ignore_editlist', '0', '-i', str(path),
        '-map', '0:v:0', '-vf', f'select=eq(n\\,{position})', '-vsync', '0',
        '-frames:v', '1', '-pix_fmt', 'nv12', '-f', 'rawvideo', 'pipe:1'])
    require(len(frame) == Y*3//2 and fidelity.digest(frame) == source['digest'],
            'different displayed picture')
    info = dict(sample=sample, idr=source['index']+1, sha256=source['digest'],
                verified=source['verified'], raw=source['raw'], raw_sha=source.get('raw_sha'),
                exposure=source.get('exposure'), profile=source.get('profile'))
    return info, frame


def metrics(left, right):
    a, b = [np.frombuffer(frame, 'u1').astype(np.int16) for frame in (left, right)]
    require(a.size == b.size == Y*3//2, 'invalid NV12 comparison')
    result = {}
    for name, grid in [('y', slice(0, Y)), ('cb', slice(Y, None, 2)), ('cr', slice(Y+1, None, 2))]:
        x, y = a[grid], b[grid]
        delta = y-x
        result[name] = dict(mean_a=float(x.mean()), mean_b=float(y.mean()),
                            range_a=[int(x.min()), int(x.max())], range_b=[int(y.min()), int(y.max())],
                            changed=int(np.count_nonzero(delta)), signed_mean=float(delta.mean()),
                            mae=float(np.abs(delta).mean()), max_abs=int(np.abs(delta).max()))
    return result


def preview(left, right, path):
    """One still, no LUT. Identical explicit limited-range BT.709 display conversion."""
    pair = np.hstack([np.frombuffer(frame, 'u1').reshape(1620, 1920) for frame in (left, right)])
    png = subprocess.check_output([
        'ffmpeg', '-v', 'error', '-xerror', '-f', 'rawvideo', '-pix_fmt', 'nv12',
        '-s', '3840x1080', '-i', 'pipe:0', '-vf', 'scale=in_range=tv:out_range=pc:in_color_matrix=bt709',
        '-frames:v', '1', '-threads', '1', '-c:v', 'png', '-pix_fmt', 'rgb24',
        '-f', 'image2pipe', 'pipe:1'], input=pair.tobytes())
    require(png.startswith(b'\x89PNG\r\n\x1a\n') and png.endswith(b'IEND\xaeB\x60\x82'),
            'incomplete PNG')
    with Path(path).open('xb') as output:
        output.write(png)
    return fidelity.digest(png)


def compare(folder_a, result_a, folder_b, result_b, png=None):
    """Prefer a common verified RAW. Otherwise label the comparison as descriptive only."""
    first, second = choose(result_a, result_b)
    a, left = picture(folder_a, result_a, first)
    b, right = picture(folder_b, result_b, second)
    verified = a['verified'] and b['verified']
    matches = {key: a[key] == b[key] if verified else None for key in ('raw_sha', 'exposure', 'raw')}
    result = dict(a=a, b=b, matches=matches, descriptive_only=not all(matches.values()),
                  planes=metrics(left, right))
    if png is not None:
        result.update(png_sha256=preview(left, right, png), display='BT.709 limited to RGB full, no LUT')
    return result
