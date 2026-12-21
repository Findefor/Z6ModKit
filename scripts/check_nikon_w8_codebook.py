"""Count low-nibble equivalence classes at fixed upper RAW codes, not frame hashes."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

import check_nikon_raw_precision as p


def require(ok, why):
    if not ok:
        raise ValueError(why)


def targets():
    """All 256 high bytes, each with 16 residues. Quad raster, not interleaved rows."""
    count = p.W * p.H // 4
    index = np.arange(count, dtype=np.uint32) % (5 * 4096)
    site, code = divmod(index, 4096)
    quads = np.stack([np.where((site == n) | (site == 4), code, code & 4080)
                      for n in range(4)], axis=1)
    raw = np.zeros((p.RAW_HEIGHT, p.RAW_WIDTH), np.uint16)
    raw[4:4+p.H, 4:4+p.W] = quads.reshape(p.H//2, p.W//2, 2, 2).transpose(0, 2, 1, 3).reshape(p.H, p.W)
    return raw


def tuples(frame):
    require(len(frame) == p.COLD_FRAME, 'incomplete frame')
    y = np.frombuffer(frame[:p.COLD_Y], np.uint8).reshape(p.H, p.W)
    one = y[::2, ::2]
    require(np.array_equal(y, one.repeat(2, 0).repeat(2, 1)), 'not a single luma per quad')
    uv = np.frombuffer(frame[p.COLD_Y:], np.uint8).reshape(-1, 2)
    return np.column_stack([one.ravel(), uv])


def census(values):
    """Never mix sites or high bytes. Report distinct triples, not per-channel products."""
    require(values.shape == (p.W*p.H//4, 3) and np.isfinite(values).all(), 'incomplete finite raster')
    require(np.array_equal(values[20480:], values[:-20480]), 'replicated codes differ')
    groups = values[:20480].reshape(5, 256, 16, 3)
    result = {}
    for name, group in zip(('00', '01', '10', '11', 'all'), groups):
        components = {}
        for key, subset in [('Y', group[:, :, :1]), ('C0', group[:, :, 1:2]),
                            ('C1', group[:, :, 2:]), ('joint', group)]:
            counts = [len(np.unique(row, axis=0)) for row in subset]
            components[key] = {str(n): counts.count(n) for n in sorted(set(counts))}
        result[name] = components
    return result


def replay(registers, devices, plain, tap, raw):
    packed = p.pack_raw12(raw) if not isinstance(raw, bytes) else raw
    if isinstance(raw, bytes):
        raw = p.unpack_raw12(packed)
    require(np.array_equal(p.unpack_raw12(packed), raw), 'RAW packing')
    require(len(devices) == len(p.PITCHES), "both consumers required")
    baseline = None
    for pitch, device in zip(p.PITCHES, devices):
        frame = p.replay(plain, registers, packed, pitch)[0]
        traced, pre = p.replay(tap, registers, packed, pitch, tapped=True)
        require(frame == traced, 'observer changed the frame')
        sink = p.consume(device, p.to_rows(frame, pitch))[0]
        require(sink == frame, 'IIP byte projection')
        if baseline is None:
            baseline = (frame, pre)
        require(frame == baseline[0] and np.array_equal(pre, baseline[1]), 'pitch effect')
    return baseline


def experiment(build, master, captures, model, iip):
    require(__debug__ and p.source_hash(master) == p.BUILDS[build][0], 'master or assertions')
    p.movie_iip_model.MODEL = iip
    narrow, _, active = p.PROFILES[build]
    _, nw, _ = p.read_capture(captures, narrow, build, master, model, 2016)
    fixtures, ww, _ = p.read_capture(captures, active, build, master, model, 3024)
    devices = [p.Consumers(bus) for bus in (nw, ww)]
    registers, original, expected = fixtures[115]
    with TemporaryDirectory() as folder:
        plain, tap = p.compile_replays(model, Path(folder))
        require(replay(registers, devices, plain, tap, original)[0] == expected,
                'FE 115 guest control')
        raw = targets()
        frame, pre = replay(registers, devices, plain, tap, raw)
        stored = tuples(frame)
        report = dict(build=build, registers=p.digest(registers), raw=p.digest(p.pack_raw12(raw)),
                      before=census(pre), stored=census(stored), frame=p.digest(frame))
        # Select only a non-clipped, mid-scale, all-site pair differing in bit 0.
        # Change one quad in a second full frame, not just a per-channel example.
        candidates = np.arange(4*4096 + 64*16, 4*4096 + 192*16, 2)
        inside = ((pre > 1) & (pre < 254)).all(axis=1)
        valid = inside[candidates] & inside[candidates+1]
        valid &= (pre[candidates] != pre[candidates+1]).any(axis=1)
        equal = (stored[candidates] == stored[candidates+1]).all(axis=1)
        for key, mask in [('collision', equal), ('visible', ~equal)]:
            picks = candidates[valid & mask]
            require(picks.size, 'missing bit-0 ' + key)
            index = int(picks[0])
            y, x = divmod(index, p.W//2)
            modified = raw.copy()
            modified[4+2*y:6+2*y, 4+2*x:6+2*x] ^= 1
            other, measured = replay(registers, devices, plain, tap, modified)
            changed = np.flatnonzero(np.any(pre != measured, axis=1)).tolist()
            require(changed == [index] and np.array_equal(measured[index], pre[index+1]),
                    'wrong changed quad or non-local pre-clamp response')
            require(index % 4096 == (1024 if key == 'collision' else 1034), 'changed witness')
            expected_bytes = stored.copy()
            expected_bytes[index] = stored[index+1]
            require((frame == other) == (key == 'collision') and
                    np.array_equal(tuples(other), expected_bytes), 'bit-0 prediction')
            report[key] = dict(quad=index, code=index % 4096, changed=p.changed(other, frame),
                               ycc=stored[index:index+2].tolist(), frame=p.digest(other))
        return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=p.PROFILES)
    for arg in ('master', 'captures', 'model', 'iip'):
        parser.add_argument('--'+arg, type=Path, required=True)
    print(json.dumps(experiment(**vars(parser.parse_args())), indent=2))
