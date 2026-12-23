"""Audit 10-bit live developer words rather than reinterpreting the parallel byte control."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

import check_nikon_live as live
import check_nikon_precision10 as precision
from check_nikon_live import avc, require, digest
from relink_nikon_depthwriter import EXPECTED, DRIVER, SOURCE


def join(lines, stages, frames):
    """Only D10 supplies the encoder in this variant. LV is its paired negative."""
    for i, s in enumerate(lines):
        if s.startswith('D10 take '):
            require(2 <= i < len(lines)-1 and lines[i-1].startswith('LV take '), 'misplaced word read')
            prev = lines[i-1].split()
            require(lines[i-2].split()[:5] == ['TP', prev[2], 'sync', prev[3], '0']
                    and lines[i+1].split()[:6] == ['VF', prev[2], 'nal', prev[3], '1', '1'],
                    'word read outside synchronous encoder')
        if s.startswith('D10 stage '):
            require(i > 0 and i+1 < len(lines) and lines[i+1].startswith('LV stage ')
                    and lines[i-1].split()[:4] == ['VF', s.split()[2], 'job', s.split()[3]],
                    'misplaced word stage')
    rows = [s.split() for s in lines if s.startswith(('LV stage ', 'LV take ', 'D10 '))]
    require(len(rows) == 2*(len(stages)+len(frames)), 'wrong word ledger extent')
    index = 0
    words = {}
    for a, b in zip(rows[::2], rows[1::2]):
        if a[:2] == ['D10', 'stage']:
            ns, g = map(int, a[2:4])
            require(b[:4] == ['LV', 'stage', str(ns), str(g)] and len(a) == 5 and g not in words
                    and stages[g][0] == ns and a[4] != stages[g][1][-1], 'mixed stage')
            words[g] = a[4]
        else:
            require(index < len(frames), 'extra word input')
            frame = frames[index]
            g = frame['source_fe']
            require(g in words and a[:2] == ['LV', 'take'] and int(a[3]) == index
                    and b == ['D10', 'take', str(frame['sync_ns']), str(g), words[g]],
                    'wrong generation or words sampled')
            frame['byte_control'] = frame['diagnostic_sha256']
            frame['diagnostic_sha256'] = words[g]
            index += 1
    require(list(words) == list(stages) and index == len(frames)
            and len({f['diagnostic_sha256'] for f in frames}) == index, 'missing or repeated 10-bit frame')
    return words


def verify(directory, model, iip):
    report, cfg, lines, stages, movie, nals = live.single(directory, EXPECTED)
    frames = report['frames']
    words = join(lines, stages, frames)
    media = avc.movie(movie, nals, frames, depth=10)
    data = movie.read_bytes()
    tables, _ = avc.video_tables(data)
    entry = avc.mov._child(data, avc.mov.one(tables, 'stsd'), 'avc1', skip=8)
    box = avc.mov._child(data, entry, 'avcC', skip=78)
    codec = data[box.body:box.end]
    sps = precision.avc.sps_format(b'\0\0\0\1'+codec[8:8+int.from_bytes(codec[6:8], 'big')])
    require(sps['luma_bits'] == sps['chroma_bits'] == 10, 'wrong SPS precision')
    selected = {f['source_fe']: f for f in frames}
    hist = np.zeros((3, 4), dtype=np.int64)
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        dll = precision.compile_library(model, folder)
        require(digest((folder/'develop10.c').read_bytes()) == SOURCE and
                digest(Path(precision.__file__).with_name('nikon_precision10.c').read_bytes()) == DRIVER,
                'different precision implementation')

        def compare(g, regs, raw, byte_middle):
            frame, check = precision.develop(dll, regs, raw)
            require(check == byte_middle, 'developer byte control changed')
            if g == 55:
                return
            require(digest(frame) == words[g], f'pre-quantization replay differs at FE{g}')
            if g in selected:
                planes = precision.samples(frame)
                selected[g]['plane_hashes'] = [digest(p.tobytes()) for p in planes]
                for i, p in enumerate(planes):
                    hist[i] += np.bincount(p & 3, minlength=4)

        proof = live.prove(directory, cfg, lines, stages, model, iip, observe=compare)
    require(all('plane_hashes' in f for f in frames), 'missing word evidence')
    require((hist > 0).all(), 'missing low-bit suffix on a plane')
    report.update(proof=proof, movie=media, sps=sps, low2=dict(zip(precision.PLANES, hist.tolist())))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--iip', type=Path, required=True)
    args = parser.parse_args()
    result = verify(args.directory, args.model, args.iip)
    print(json.dumps(result, indent=2, sort_keys=True))
    if result['host'] != 'PASS' or result['movie']['clock'] != 'PASS':
        raise SystemExit(1)
