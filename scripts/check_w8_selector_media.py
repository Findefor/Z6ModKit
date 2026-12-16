"""Separate, read-only media check for the two original selector-input recording logs."""
import argparse
import json
from pathlib import Path
import re

import check_w8_full_movie as full
from check_w8_pixel_audit import ZERO, marker, plane_ranges
import check_w8_selector_input as source
from w8_recorded_mov import _nal_parts, _slice, inspect_movie


def overlaps(paths, read):
    """Keep the gaps between Y and C out of both footprints."""
    dst = tuple(plane_ranges(*read[5:7], 1920, 1080, 1920, 1920))
    for path in paths:
        width, height, yp, cp = map(int, path[7:])
        assert width == yp == cp and width > 0 and height > 0 and height % 2 == 0
        src = tuple(plane_ranges(*path[5:7], width, height, yp, cp))
        if any(lo < b and hi > a for lo, hi in src for a, b in dst):
            assert int(path[1]) != int(read[1]), 'ambiguous timestamp'
            if int(path[1]) < int(read[1]):
                yield [int(path[4]), int(path[3]), src == dst]


def witnesses(log, samples):
    """Match by ordinal, not by digest. Never map a skip to an invented read."""
    block = log.split('Case: ')[-1]
    rows = [s.split() for s in block.splitlines() if s.startswith('PX ')]
    assert [int(r[1]) for r in rows] == sorted(int(r[1]) for r in rows)
    assert {r[2] for r in rows} == {'path', 'raw', 'dev', 'read', 'w1'}
    all_paths = [r for r in rows if r[2] == 'path']
    paths = [r for r in all_paths if r[4] == '1']
    writes = [r for r in rows if r[2] == 'w1']
    reads = [r for r in rows if r[2] == 'read']
    assert all(r[7:] == ['1920', '1080', '1920', '1920'] for r in paths)
    assert [(r[1], r[3], r[5:7]) for r in paths] == [(r[1], r[3], r[6:8]) for r in writes]
    assert [int(w[3]) for w in writes] == sorted({int(w[3]) for w in writes})
    assert all(w[4] == '8' and w[8:12] == ['0', '0', '2073600', '1036800'] for w in writes)
    assert all(len(r) == size and all(re.fullmatch('[0-9a-f]{64}', h) for h in r[-2:])
               for group, size in ((writes, 14), (reads, 11)) for r in group)
    idrs = [s for s in samples if s['kind'] == 'I_PCM']
    assert [s['index'] for s in idrs] == [int(r[3])+1 for r in reads] == [1, 13, 25, 37, 49]
    result = []
    for read, sample in zip(reads, idrs):
        assert read[4] == '0' and read[7:9] == ['0', '0']
        assert read[9:] == [sample['planes']['y']['sha256'], sample['nv12_chroma_sha256']]
        pair = [w for w in writes if w[6:8] == read[5:7]]
        assert all(int(w[1]) != int(read[1]) for w in pair), 'ambiguous timestamp'
        before = [w for w in pair if int(w[1]) < int(read[1])]
        after = [w for w in pair if int(w[1]) > int(read[1])]

        def relative(w):
            return [int(w[3]), int(w[1])-int(read[1]), w[12:] == read[9:]]

        result.append(dict(sample=sample['index'], ms=int(read[1]), slot=read[5:7],
                           zero=read[9:] == ZERO, prior_paths=list(overlaps(all_paths, read)),
                           previous=relative(before[-1]) if before else None,
                           following=relative(after[0]) if after else None))
    return len(all_paths), len(writes), result


def check_case(root, movies, case):
    guest = source.capture(root, case)
    source.validate(case, guest)
    assert guest == json.loads(source.TRACE.read_text())[case]
    log = (root/(case+'.log')).read_text()
    name = 'nlog_requested' if case == 'record' else 'record'
    source.check_shutdown_log(log, guest['build'], name, guest['keys'])
    movie = movies/(case+'.MOV')
    full.check_card(root/case/name/'card.img', movie)
    report = inspect_movie(movie)
    clip = full.summarize_report(report)
    full.check_clip(clip)
    samples = report['video']['samples']
    paths, count, results = witnesses(log, samples)
    data = movie.read_bytes()
    for obs in results:
        s = samples[obs['sample']-1]
        nal = list(_nal_parts(data[s['pos']:s['pos']+s['size']]))[1]
        _, (y, _, _) = _slice(nal, 1920, 1080)
        obs['taps'] = [y[525*1920+260+200*i] for i in range(8)]
        obs['marker'] = marker(obs['taps'])
    return dict(build=guest['build'], case=case, clip=clip, paths=paths, writes=count, reads=results)


def check_observations(result):
    rows = result['reads']
    assert len(rows) == 5 and all(r['marker'] is None for r in rows)
    if result['case'] == 'record':
        assert result['build'] == 'C1.70' and (result['paths'], result['writes']) == (217, 60)
        assert all(r['zero'] and r['previous'] is None and not r['prior_paths'] for r in rows)
        assert all(r['taps'] == [0]*8 for r in rows)
        assert [r['following'] for r in rows] == [[t, 37, False] for t in (13, 25, 37, 49, 61)]
    else:
        assert result['case'] == 'confirm' and result['build'] == 'C1.62'
        assert (result['paths'], result['writes']) == (230, 63)
        assert all(not r['zero'] for r in rows)
        assert [r['previous'] for r in rows] == [[t, -284, True] for t in (4, 16, 28, 40, 52)]
        for r in rows:
            turn = r['previous'][0]
            assert r['prior_paths'] == [[1, turn, True]]
            # Post-hoc observation only. Do not change the marker acceptance range.
            assert r['taps'] == [57 if turn & (1 << bit) else 2 for bit in range(8)]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('movies', type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error('enable assertions')
    for key in ('record', 'confirm'):
        result = check_case(args.root, args.movies, key)
        print(json.dumps(result, separators=(',', ':')), flush=True)
        check_observations(result)
