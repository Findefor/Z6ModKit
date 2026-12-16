"""One short host write during the stock 15-sample movie replay. No device I/O."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

import check_movie_file as movie
import movie_file_backend as backend
from verify_movie_file import inspect

TRACE = movie.TRACE.with_name('movie-short-write.json')
# Ordinal among the three guest writes, requested length, delivered length.
CUTS = {
    'control': None,
    'last_byte': (1, 486218, 486217),
    'last_sample': (1, 486218, 453804),
    'size_only': (2, 8, 4),
    'no_prefix': (3, 131072, 0),
}


class ShortWrite:
    """Replace only the backend's os binding, never the process-wide syscall."""

    def __init__(self, cut):
        self.cut = cut
        self.calls = 0
        self.hit = False

    def __getattr__(self, name):
        return getattr(os, name)

    def write(self, fd, data):
        # The host-only extent join occurs after the targeted guest write.
        self.calls += 1
        if self.cut is not None and self.calls == self.cut[0]:
            _, requested, actual = self.cut
            assert len(data) == requested and 0 <= actual < requested
            assert os.lseek(fd, 0, os.SEEK_CUR) == 0
            self.hit = True
            return os.write(fd, data[:actual])
        return os.write(fd, data)


def prefix_evidence(media, samples):
    """Match only contiguous, known samples. Do not repair, scan or fill a gap."""
    assert media[4:8] == b'mdat'
    cursor = 8
    matched = 0
    for sample in samples:
        block = media[cursor:cursor + sample['size']]
        if len(block) != sample['size'] or sha256(block).hexdigest() != sample['sha256']:
            break
        cursor += len(block)
        matched += 1
    return dict(exact_prefix=matched, unmatched_bytes=len(media) - cursor,
                declared_mdat=int.from_bytes(media[:4], 'big'))


def readback(path):
    """Check demux, header and strict decode separately, including expected errors."""
    probe = subprocess.run([
        'ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
        'stream=nb_frames,duration_ts:packet=pos,size', '-of', 'json', str(path)],
        capture_output=True, check=False)
    decoded = subprocess.run([
        'ffmpeg', '-v', 'error', '-xerror', '-i', str(path), '-map', '0:v:0',
        '-vsync', '0', '-pix_fmt', 'yuv420p', '-f', 'framehash', '-hash', 'sha256', 'pipe:1'],
        capture_output=True, check=False)
    if probe.returncode:
        # Distinguish the specified missing-header case from an unrelated tool failure.
        assert b'moov atom not found' in probe.stderr
        assert decoded.returncode and b'moov atom not found' in decoded.stderr
        return dict(demux='no moov', decode='rejected')
    result = json.loads(probe.stdout)
    stream, = result['streams']
    packets = result['packets']
    assert [int(p['pos']) for p in packets] == [131080 + i * 32414 for i in range(len(packets))]
    sizes = [int(p['size']) for p in packets]
    assert sizes[:-1] == [32414] * (len(sizes) - 1)
    info = dict(demux='ok', declared=int(stream['nb_frames']), duration_ticks=int(stream['duration_ts']),
                packets=len(packets), last_size=sizes[-1])
    if decoded.returncode:
        # A partial output count on error depends on decoder buffering.
        assert b'Invalid NAL unit size' in decoded.stderr
        return dict(info, decode='rejected')
    frames = [line.split(',')[-1].strip() for line in decoded.stdout.decode().splitlines()
              if not line.startswith('#')]
    assert frames and set(frames) == {sha256(bytes([128]) * (3840 * 2160 * 3 // 2)).hexdigest()}
    return dict(info, decode='ok', decoded=len(frames))


def observe(run, cut):
    rows = run['timeline']

    def values(event, key):
        return [r[key] for r in rows if r['event'] == event]

    def one(event, key):
        value, = values(event, key)
        return value

    writes = [r for r in rows if r['event'] == 'write']
    assert values('sample result', 'result') == [0] * 15
    assert one('after sample reply', 'writer_error') == 0
    assert rows.index(next(r for r in rows if r['event'] == 'after sample reply')) < rows.index(writes[0])
    assert values('write', 'position') == [0] * len(writes)
    short = [(i, w['requested'], w['actual']) for i, w in enumerate(writes, 1)
             if w['actual'] != w['requested']]
    assert short == ([cut] if cut else [])
    for w in writes:
        assert w['result'] == (-1 if w['actual'] != w['requested'] else 0)
    assert one('close', 'result') == run['stop']['upper_state'] == 0
    assert run['stop']['writer_error'] == run['stop']['phase10'] == int(bool(cut))
    assert [row[-1] for row in run['latch_changes']] == ([1] if cut else [])
    sample, drain, final = [r for r in rows if r['event'] == 'FS callback']
    assert sample['fields'] == (1, 0, 0, 0, 15)
    status = (one('first FS status', 'r0'), one('finalizer result', 'r0'), one('final FS status', 'r0'))
    assert drain['words'] == (1, status[0]) and final['words'] == (1, status[2])
    if cut:
        assert status == ((4, 0, 1) if cut[0] == 1 else (0, 5, 4))
    else:
        assert status == (0, 0, 0)
    return dict(admitted=sample['fields'][-1], initial_error=one('after sample reply', 'writer_error'),
                writes=[[w['extent'], w['requested'], w['actual'], w['result']] for w in writes],
                drain=status[0], finalizer=status[1], final_fs=status[2],
                close=one('close', 'result'), error_store_pc=[row[0] for row in run['latch_changes']],
                **run['stop'])


def replay(data, build):
    baseline = json.loads(movie.TRACE.read_text())[build]
    assert sha256(data).hexdigest() == baseline['master_sha256']
    units = movie.vectors()
    assert sha256(b''.join(units)).hexdigest() == baseline['annex_b_sha256']
    results = {}
    for case, cut in CUTS.items():
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'fixture.MOV'
            adapter = ShortWrite(cut)
            with patch.object(backend, 'os', adapter):
                run = movie.execute(data, build, units, 'main', path)
            assert adapter.hit == bool(cut)
            state = observe(run, cut)
            blob = path.read_bytes()
            if cut is None:
                movie.validate(run, 'main', path, units)
                assert movie.encode(run['verified_file']) == baseline['runs']['main']['verified_file']
                reference = blob
                samples = run['verified_file']['samples']
                source = run['source']
            else:
                assert run['source'] == source
                try:
                    inspect(blob, units)
                except AssertionError:
                    pass
                else:
                    raise AssertionError(f'{case}: damaged MOV passed exact validation')
            prefix = reference[:movie.ALIGNMENT]
            media = reference[movie.ALIGNMENT:]
            if not cut:
                surviving = blob[movie.ALIGNMENT:]
            elif cut[0] == 1:
                assert blob == prefix + bytes(4) + media[4:cut[2]]
                surviving = blob[movie.ALIGNMENT:]
            else:
                assert blob == media  # independently verified bytes, not a MOV
                surviving = blob
            evidence = prefix_evidence(surviving, samples)
            reading = readback(path)
            assert evidence['exact_prefix'] == (14 if cut and cut[0] == 1 else 15)
            results[case] = dict(state, bytes=len(blob), sha256=sha256(blob).hexdigest(),
                                 **evidence, readback=reading)
    # Pin the demux/decoder counterexample independently of the golden JSON.
    assert results['last_sample']['readback'] == dict(
        demux='ok', declared=15, duration_ticks=15015, packets=14, last_size=32414, decode='ok', decoded=14)
    assert results['last_byte']['readback'] == dict(
        demux='ok', declared=15, duration_ticks=15015, packets=15, last_size=32413, decode='rejected')
    for case in ('size_only', 'no_prefix'):
        assert results[case]['readback'] == dict(demux='no moov', decode='rejected')
    return movie.encode(dict(build=build, master_sha256=baseline['master_sha256'], load_base=movie.BASE,
                             annex_b_sha256=baseline['annex_b_sha256'], cases=results))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=movie.SITES)
    parser.add_argument('master', type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--check-trace', action='store_true')
    modes.add_argument('--trace', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with assertions enabled')
    result = replay(movie.load_master(args.master, args.build), args.build)
    if args.check_trace and result != json.loads(TRACE.read_text())[args.build]:
        raise SystemExit(f'{args.build}: inspect --trace before changing the reference')
    if args.trace:
        print(json.dumps(result, indent=2))
    else:
        print(f'{args.build} PASS: verified control and four short writes; no physical media')


if __name__ == '__main__':
    main()
