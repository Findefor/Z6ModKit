"""Compare pinned MIPU revisions on the same conditional RGB and RAW12 inputs."""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

import avc_w8_mipu as mipu
import color_chart as chart
from avc_pixel_model import MODEL_SHA256, library as avc_library
from check_nikon_bank_index import ordinary_registers
from check_nikon_ramp import ColorMovie, check_ramp, sensor, target
from check_nikon_rgb_route import profiles
from check_nikon_tone import run_arm
from check_nlog_tables import nlog_code
from check_tone_bank_pixels import BUILDS, RGB, Y_GAINS, prepare
from check_y2c_order import HEADERS, PINS, control
from color_bench import NEW, OLD, chart_registers, compile_probe

MAIN = ('STANDARD', 'nlog', 'hlg')
MOV_WITNESS = {
    'STANDARD': 'ba3ca26551a5f06e3d52ae21e97cc1fc0654c5a1e03d23383a4d694a9396bf3b',
    'nlog': '3d3fd34fd83bfd667ef95c6ca9184c57f31adc6598585d9e5e62176a19546601',
    'hlg': '359f95622399964d7e0d27d9e03064dcd6fa1fa89417f8af8264b15c814d2413',
}
RAMP = np.s_[500:508, :512]
PATCHES = np.s_[300, ::80]
EXPOSURE = np.s_[220, ::80]


def exposure_references():
    """Unfitted hypotheses: RAW12/4095 is scene reflectance at 0 EV."""
    x = np.arange(4096, dtype=float) / 4095
    result = {}
    for ev in (-1, 0, 1):
        scene = x * 2.0**ev
        nlog = np.array([nlog_code(value) for value in scene])
        for name, signal in [('linear', np.minimum(scene, 1)), ('nikon', nlog / 1023)]:
            result[f'{name}_ev{ev:+}_full'] = signal * 255
            result[f'{name}_ev{ev:+}_legal'] = 16 + signal * 219
    return result


def plane_summary(actual, ideal):
    return {key: value for key, value in chart.stats(actual, ideal).items() if key != 'histogram'}


def plane_delta(a, b):
    d = b.astype(np.int16) - a
    return [int(np.count_nonzero(d)), int(np.abs(d).max())]


def hue_delta(a, b):
    """Signed displacement of the 8-bit Cb/Cr vector, not perceptual hue."""
    u, v = np.moveaxis(a[..., 1:].astype(float)-128, -1, 0)
    x, y = np.moveaxis(b[..., 1:].astype(float)-128, -1, 0)
    angle = np.degrees(np.arctan2(u*y - v*x, u*x + v*y))
    valid = (np.hypot(u, v) > 2) & (np.hypot(x, y) > 2)
    return [round(float(value), 4) if usable else None for value, usable in zip(angle, valid)]


def samples(planes):
    y, u, v = planes
    return np.stack((y[::2, ::2], u, v), axis=-1)


def measure(planes, ideal, rgb, references):
    sample, predicted = samples(planes), samples(ideal)
    sweep = sample[RAMP].reshape(-1, 3)
    y = sweep[:, 0]
    steps = np.diff(sweep.astype(np.int16), axis=0)
    pairs = sweep[1::2] != sweep[::2]
    plateau = np.diff(np.r_[0, np.flatnonzero(steps[:, 0]) + 1, len(y)])
    return dict(
        nv12_sha256=chart.digest(chart.join(planes, 'nv12')),
        planar_sha256=chart.digest(chart.join(planes, 'yuv420p')),
        plane_sha256=[chart.digest(a.tobytes()) for a in planes],
        frame={p: plane_summary(a, b) for p, a, b in zip(chart.NAMES, planes, ideal)},
        ramp={p: plane_summary(a, b) for p, a, b in
              zip(chart.NAMES, sweep.T, predicted[RAMP].reshape(-1, 3).T)},
        negative_steps=np.count_nonzero(steps < 0, axis=0).tolist(),
        edges=sweep[[0, -1]].tolist(),
        levels=[int(np.unique(p).size) for p in sweep.T],
        triples=int(np.unique(sweep, axis=0).shape[0]),
        longest_y_plateau=int(plateau.max()),
        last_y_change=int(np.flatnonzero(steps[:, 0])[-1] + 1),
        max_neutral_offset=np.abs(sweep[:, 1:].astype(np.int16)-128).max(axis=0).tolist(),
        differing_even_odd_pairs=[*pairs.sum(axis=0).tolist(), int(pairs.any(axis=1).sum())],
        exposure_ycc=sample[EXPOSURE].tolist(),
        patches_ycc=sample[PATCHES].tolist(),
        y_hypotheses={name: dict(
            rms=plane_summary(y, values)['rms'],
            exposure_codes=np.floor(np.clip(values[rgb[EXPOSURE][:, 0]], 0, 255)+.5).astype(int).tolist(),
        ) for name, values in references.items()},
    )


def compare(a, b):
    x, y = samples(a), samples(b)
    return dict(
        frame={p: plane_delta(u, v) for p, u, v in zip(chart.NAMES, a, b)},
        ramp={p: plane_delta(u, v) for p, u, v in
              zip(chart.NAMES, x[RAMP].reshape(-1, 3).T, y[RAMP].reshape(-1, 3).T)},
        patches_changed=int(np.count_nonzero(np.any(x[PATCHES] != y[PATCHES], axis=-1))),
        patches_hue_deg=hue_delta(x[PATCHES], y[PATCHES]),
    )


def develop(exe, pin, rgb, packed, registers):
    regs = chart_registers(registers, 3024)
    if not np.array_equal(chart.unpack(packed), rgb):
        raise ValueError('packed RAW12 differs from expected target')
    output = subprocess.check_output([exe, '--padded'], input=regs + packed)
    planes = chart.split(output, 'nv12')
    ideal = chart.reference(rgb, pin, regs)
    predicted = chart.quantize(ideal)
    if any(not np.array_equal(a, b) for a, b in zip(planes, predicted)):
        errors = [plane_delta(a, b) for a, b in zip(planes, predicted)]
        raise ValueError(f'{pin}: independent full-frame predictor mismatch (count/peak): {errors}')
    return planes, ideal


def compile_movie_mipu(old, new, scratch):
    """Substitute only mipu_model.c in the established conditional W8 adapter."""
    folder = scratch/'guest-new'
    folder.mkdir()
    for name in mipu.MODEL_HASHES:
        source = new if name == 'mipu_model.c' else old
        (folder/name).write_bytes((source/name).read_bytes())
    # Bypass the old banked/non-banked cache: the compile cache key does not
    # include the model pin. Keep its file hashes and build flags in force.
    hashes = {**mipu.MODEL_HASHES, 'mipu_model.c': PINS[NEW]}
    with patch.object(mipu, 'MODEL', folder), patch.object(mipu, 'MODEL_HASHES', hashes):
        return mipu.library.__wrapped__(False)


def movie_replay(image, build, avc_source, latest_mipu, scratch, raw, tables, outputs):
    def scene(variant):
        if variant != 'A':
            raise ValueError(f'unexpected RAW fixture {variant}')
        return raw.copy()

    def model_library(banked):
        if banked:
            raise ValueError('unexpected banked movie adapter')
        return latest_mipu

    results = {}
    raw_hash = chart.digest(mipu.pack12(raw))
    with avc_library(avc_source) as lib, patch.object(mipu, 'scene', scene):
        for pin in (OLD, NEW):
            context = patch.object(mipu, 'library', model_library) if pin == NEW else nullcontext()
            with context:
                results[pin] = {}
                for name in MAIN:
                    planes = outputs[pin][name]
                    y, u, v = planes
                    expected = chart.digest(chart.join(planes, 'yuv420p'))
                    active, arm = run_arm(image, build, lib, 'STANDARD', tables[name],
                                          scratch/f'{build}-{pin}-{name}.MOV', movie_type=ColorMovie)
                    assert active == y.tobytes() and arm['raw_sha256'] == raw_hash
                    assert arm['movie']['decoded_sha256'] == expected
                    expected_c = np.stack((u, v), axis=-1).tobytes()
                    assert arm['idr_reads'][1]['sha256'] == chart.digest(expected_c)
                    results[pin][name] = arm
    setup = {row['initial_registers'] for arms in results.values() for row in arms.values()}
    assert len(setup) == 1
    return results


def replay(build, master, probes, movie=None):
    image = master.read_bytes()
    if chart.digest(image) != BUILDS[build][0]:
        raise ValueError(f'{build}: wrong extracted master')
    ordinary, _, _, nlog_reference, _ = prepare(image, build)
    tables, observed = profiles(image, build, ordinary)
    assert tables['STANDARD'] == ordinary_registers(image, build, ordinary, 1)
    assert tables['nlog'] == nlog_reference
    tables['index1'] = ordinary
    allowed = np.zeros(len(ordinary), dtype=bool)
    for offset in RGB:
        allowed[offset:offset+412] = True
    assert all(not np.any((np.frombuffer(t, 'u1') != np.frombuffer(ordinary, 'u1')) & ~allowed)
               for t in tables.values())

    rgb = target()
    check_ramp(rgb)
    packed = chart.pack(rgb)
    raw = sensor(rgb)
    sensor_hash = chart.digest(mipu.pack12(raw))
    assert sensor_hash == 'ecc89132dd2e00bf7ea8f734646d07140f333dceb4c539c976bade4c85521e2c'
    references = exposure_references()
    outputs, measurements, negatives = {}, {}, {}
    for pin, exe in probes.items():
        outputs[pin], measurements[pin], negatives[pin] = {}, {}, {}
        for profile in (*MAIN, 'NEUTRAL', 'index1'):
            planes, expected = develop(exe, pin, rgb, packed, tables[profile])
            outputs[pin][profile] = planes
            measurements[pin][profile] = measure(planes, expected, rgb, references)
        base = outputs[pin]['STANDARD']
        assert all(compare(base, outputs[pin][name])['patches_changed'] == 12 for name in MAIN[1:])
        assert all(measurements[pin][k]['planar_sha256'] == measurements[pin]['STANDARD']['planar_sha256']
                   for k in ('NEUTRAL', 'index1'))
        wrong = NEW if pin == OLD else OLD
        wrong_order = chart.quantize(chart.reference(rgb, wrong, chart_registers(tables['STANDARD'], 3024)))
        negatives[pin]['wrong_order'] = compare(base, wrong_order)['frame']
        assert negatives[pin]['wrong_order']['Y'] == [0, 0]
        assert all(negatives[pin]['wrong_order'][p][0] > 0 for p in ('Cb', 'Cr'))
        for label, offsets in [('unity_y', Y_GAINS[:2]), ('flat_c', Y_GAINS[2:])]:
            planes, _ = develop(exe, pin, rgb, packed, control(tables['STANDARD'], offsets))
            negatives[pin][label] = chart.digest(chart.join(planes, 'nv12'))
            assert (planes[0].tobytes() == base[0].tobytes()) == (label == 'flat_c')
        swapped = rgb[..., ::-1]
        swap, _ = develop(exe, pin, swapped, chart.pack(swapped), tables['STANDARD'])
        negatives[pin]['swap_rb'] = compare(base, swap)
        assert negatives[pin]['swap_rb']['patches_changed'] == 10
        assert all(d == [0, 0] for d in negatives[pin]['swap_rb']['ramp'].values())
        xor = rgb ^ 1
        check_ramp(xor, 1)
        lowbit, _ = develop(exe, pin, xor, chart.pack(xor), tables['STANDARD'])
        negatives[pin]['xor0'] = compare(base, lowbit)
        assert 0 < negatives[pin]['xor0']['ramp']['Y'][0] < rgb[RAMP].size // 3
        negatives[pin]['cb_cr_swap_rejected'] = not np.array_equal(base[1], base[2])
        assert negatives[pin]['cb_cr_swap_rejected']
    assert all(negatives[OLD][key] == negatives[NEW][key] for key in ('unity_y', 'flat_c'))
    assert {k: measurements[OLD][k]['planar_sha256'] for k in MAIN} == MOV_WITNESS

    revision = {k: compare(outputs[OLD][k], outputs[NEW][k]) for k in MAIN}
    for delta in revision.values():
        assert delta['frame']['Y'] == [0, 0]
        assert all(delta['frame'][p][0] > 0 for p in ('Cb', 'Cr'))
    against_standard = {
        pin: {k: compare(output['STANDARD'], output[k]) for k in MAIN[1:]}
        for pin, output in outputs.items()
    }
    movies = movie_replay(image, build, *movie, raw, tables, outputs) if movie else None
    return dict(status='PASS', master_sha256=chart.digest(image), load_base='0x10020000',
                raw_sha256=chart.digest(packed), fe_raw_sha256=sensor_hash, profiles=observed,
                registers_sha256={k: chart.digest(chart_registers(v, 3024)) for k, v in tables.items()},
                measurements=measurements, controls=negatives, revision_delta=revision,
                against_standard=against_standard, conditional_movies=movies)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('old', 'new', 'master-170', 'master-162'):
        parser.add_argument('--'+key, type=Path, required=key in ('old', 'new'))
    parser.add_argument('--movies', action='store_true',
                        help='replay both MIPU C pins in the established conditional Off movie adapter')
    args = parser.parse_args()
    if not __debug__ or sys.byteorder != 'little' or not (args.master_170 or args.master_162):
        parser.error('use assertions, a little-endian host and at least one extracted master')
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        probes = {pin: compile_probe(src, pin, folder) for pin, src in ((OLD, args.old), (NEW, args.new))}
        movie = None
        if args.movies:
            movie = (mipu.MODEL/'expeed6_h264.c', compile_movie_mipu(args.old, args.new, folder), folder)
        result = {build: replay(build, master, probes, movie)
                  for build, master in [('C1.70', args.master_170), ('C1.62', args.master_162)] if master}
    print(json.dumps(dict(model_source_sha256=PINS, shared_header_sha256=HEADERS,
                          conditional_avc_source_sha256=MODEL_SHA256 if movie else None,
                          builds=result), indent=2))


if __name__ == '__main__':
    main()
