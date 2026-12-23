"""Audit a word-route guest against its W8/W1 high bytes, bit witnesses and a host rerender."""
import argparse
import numpy as np
import json
from pathlib import Path
import tempfile

import check_nikon_active as active
import check_nikon_live as ref
import check_nikon_word_route as words
from check_nikon_live import avc, digest, live, require
from relink_nikon_wide import EXPECTED


def suffixes(lines, frames):
    middle, written, reads = {}, {}, []
    last_mid = last_write = None
    for i, line in enumerate(lines):
        if line.startswith('WB develop '):
            _, _, d, count, h = line.split()
            require(d not in middle and count == '568955' and i > 0 and
                    lines[i-1].startswith('PX ') and lines[i-1].split()[2:4] == ['dev', d], 'duplicate or partial MIPU extension')
            middle[d] = h
            last_mid = d
        elif line.startswith('WB written '):
            _, _, d, rd, wr, h = line.split()
            require(d == last_mid and d in middle and d not in written and rd == '5343106' and wr == '3110400'
                    and i+1 < len(lines) and lines[i+1].startswith('AC written ') and lines[i+1].split()[3] == d,
                    'wrong IIP extension')
            written[d] = h
            last_write = d
        elif line.startswith('WB load '):
            _, _, t, ix, d, h = line.split()
            require(len(reads) < len(frames) and ix == str(len(reads)) and d == last_write and d in written
                    and 0 < i < len(lines)-1 and lines[i-1].startswith('AC load ') and lines[i+1].startswith('VF '+t+' nal '+ix+' '),
                    'misplaced word read')
            f = frames[len(reads)]
            require(str(f['sync_ns']) == t and str(f['develop']) == d, 'wrong low-bit generation')
            reads.append(dict(**f, planar=h, low_w8=middle[d], low_w1=written[d]))
    require(len(reads) == len(frames) == len({f['planar'] for f in reads}), 'missing/repeated words')
    return reads


def windows(lines, frames):
    """Accept no other guest output window between selection and W1.

    W3 is a byte preview. The word extension is for W8, private
    intermediate images and W1 only, not for the separate W3 output.
    """
    starts = {str(f['develop']): f for f in frames}
    seen = set()
    f = None
    for line in lines:
        if line.startswith('AC row '):
            require(f is None, 'incomplete word row')
            _, _, stamp, gen, turn, *_ = line.split()
            f = starts.get(gen)
            paths = []
        elif f is not None and line.startswith(('PX ', 'JR run ')):
            r = line.split()
            if r[2] == 'path' or r[:2] == ['JR', 'run']:
                paths.append(r)
        elif f is not None and line.startswith('WB written '):
            require(line.split()[2] == gen and gen not in seen and int(stamp) == f['w1_ns'],
                    'misbound word windows')
            px = ['PX', str(int(stamp)//1000000), 'path', turn]
            expected = []
            if f['consumer'] == 'W3':
                require(paths and len(paths[0]) == 11, 'missing W3')
                y, c = paths[0][5:7]
                require(int(y, 16) and int(c, 16)-int(y, 16) == 0x12d400, 'W3 pair')
                expected += [px+['3', y, c, '1024', '576', '1024', '1024'],
                             ['JR', 'run', gen, turn, '3', y, '0', '0',
                              'w3<31<2a<(10000000)14<3d<2d<(10000000)w8']]
            expected.append(px+['1', *f['pair'], '1920', '1080', '1920', '1920'])
            require(paths == expected, 'unexpected window before word W1')
            seen.add(gen)
            f = None
    require(len(seen) == len(frames), 'incomplete word window coverage')


def verify(directory, model, iip, tape, bound=False):
    binary = EXPECTED
    mode = 'handoff' if bound else 'route'
    if bound:
        import check_nikon_handoff as handoff
        from relink_nikon_combined import EXPECTED as binary
    cfg, lines, jobs, writes, banks, nals, times, epochs, movie = active.evidence(directory, binary)
    if not bound:
        require(not any(s.startswith('AC bind ') for s in lines), 'unexpected handoff')
    dest = handoff.bindings(lines, banks, nals) if bound else None
    frames = active.chain(lines, jobs, writes, banks, nals, mode, times, dest)
    if bound:
        handoff.check_pairs(dest, frames)
    active.continuity(frames)
    frames = suffixes(lines, frames)
    windows(lines, frames)
    route = tape.read_bytes()
    require(digest(route) == active.ROUTE[cfg['build']], 'route pin')
    sample = {}
    raw_jobs = {j['raw']: j for j in jobs.values()}
    active.profile_history(lines, raw_jobs, mode)
    for i, line in enumerate(lines):
        if line.startswith('LC fe '):
            g = int(line.split()[2])
            require(g not in sample, 'duplicate sensor sample')
            sample[g] = live.render(lines[i:i+3], raw_jobs[g], g)
    require(len(sample) == len(jobs), 'missing sensor sample')
    scene = live.marked_scene((directory/'replay/scene.bin').read_bytes(), cfg['initial']['../scene.bin'])
    regs = (directory/'regs-55.bin').read_bytes()
    cal = ref.series.sequence(directory, jobs, writes)[55-ref.series.FIRST]
    require(cal['status'] == 'matched_scope' and cal['marker'] == 55, 'unbound FE55')
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        sensor, _ = live.compile_replay(model, tmp)
        lib = words.compile_route(model, iip, tmp, route)
        active.check_registers(lib, directory, raw_jobs)
        raw = ref.render(sensor, scene, sample[55], 55)
        mid, frame, _, _ = words.run(lib, regs, raw, False)
        require([digest(raw), digest(mid[:ref.Y]), digest(mid[ref.Y:])] == raw_jobs[55]['hashes']
                and digest(frame) == cal['sha256'], 'byte control')
        for f in frames:
            g = f['source_fe']
            raw = ref.render(sensor, scene, sample[g], g)
            mid, high, planar, low = words.run(lib, regs, raw)
            require([digest(raw), digest(mid[:ref.Y]), digest(mid[ref.Y:])] == raw_jobs[g]['hashes']
                    and digest(low) == f['low_w8'], 'RAW or W8 word mismatch')
            y, u, v = words.precision.samples(planar)
            suffix = (y & 3).astype('u1').tobytes() + (np.column_stack((u, v)) & 3).astype('u1').tobytes()
            require(digest(high) == f['diagnostic_sha256'] and digest(suffix) == f['low_w1']
                    and words.validate_words(high, planar) == [15]*3 and digest(planar) == f['planar'],
                    'W1, low bits or AVC input does not match the word-domain route')
            f['high_sha256'], f['diagnostic_sha256'] = f['diagnostic_sha256'], f.pop('planar')
    video = avc.movie(movie, nals, frames, depth=10)
    return dict(build=cfg['build'], host=ref.host_status(cfg), mode='word-'+mode, times=times, epochs=epochs,
                log=digest(directory.with_suffix('.log').read_bytes()), frames=frames,
                alignment=handoff.alignment(frames) if bound else None,
                single_period=active.fixed_age_gate(frames),
                freshness=active.age_gate(frames),
                movie=video, coverage=ref.coverage(lines, times, frames), reference=cal, route=digest(route))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--bound', action='store_true')
    p.add_argument('directory', type=Path)
    p.add_argument('--model', type=Path, required=True)
    p.add_argument('--iip', type=Path, required=True)
    p.add_argument('--tape', type=Path, required=True)
    report = verify(**vars(p.parse_args()))
    print(json.dumps(report, indent=2, sort_keys=True))
    if report['host'] != 'PASS' or report['movie']['clock'] != 'PASS':
        raise SystemExit(1)
