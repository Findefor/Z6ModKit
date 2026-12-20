"""Follow 4096 RAW12 codes and color patches to decoded Y/C in a conditional FHD movie."""
import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

import avc_w8_mipu as mipu
import color_chart as chart
from check_nikon_tone import CASES, MODEL, RGB, digest, library, load_master, prepare, run_arm
from check_nikon_tone import ToneMipu, TonePlanes, ToneMovie
from check_nikon_lowbits import compare
from check_nikon_bank_index import ordinary_registers
from check_nikon_rgb_route import profiles
from color_bench import chart_registers, compile_probe, OLD
from check_tone_bank_pixels import Y_GAINS
from fit_tone_model import KNOT_CODES


def target():
    rgb = chart.chart(1)
    # Reserve eight rows in the repeated highlight band. Keep the 960-step
    # gradient and all 12 color patches intact. One code per 2x2 Bayer quad.
    rgb[500:508, :512] = np.arange(4096, dtype=np.uint16).reshape(8, 512, 1)
    return rgb


def sensor(rgb):
    # The FE fixture consumes 14-bit sites, then drops two bits. Supply
    # exact multiples of four, with the original 4x4 origin and row padding.
    image = np.zeros((mipu.RH, mipu.RW), '<u2')
    active = image[4:4+chart.H, 4:4+chart.W]
    for i, channel in enumerate((0, 1, 1, 2)):
        active[i//2::2, i%2::2] = rgb[:, :, channel] * 4
    rows = np.frombuffer(mipu.pack12(image), np.uint8).reshape(mipu.RH, mipu.PITCH)
    if rows[4:4+chart.H, 6:6+chart.W*3//2].tobytes() != chart.pack(rgb):
        raise ValueError('active RAW bytes do not match independent chart packing')
    return image


def predictor(tables):
    # Independent interpolation on the host. This only describes the bench
    # identity primary, unity gain, Y=R and neutral C, not a camera transfer.
    red = np.frombuffer(tables, '<u2', 205, RGB[0])
    codes = np.interp(np.arange(4096)*4, KNOT_CODES, red)
    gain = np.floor(codes + 0.5).astype(np.int64)
    return np.clip((255*gain + 16384)//32768, 0, 255).astype(np.uint8)


def check_ramp(rgb, xor=0):
    # Quantized output cannot prove complete input coverage: neighboring
    # codes often collide. Check the original sites before development.
    expected = np.arange(4096, dtype=np.uint16)[:, None] ^ xor
    if not np.all(rgb[500:508, :512].reshape(4096, 3) == expected):
        raise ValueError('missing or reordered RAW12 input codes')


def measure(rgb, y, lut, *, invert_gb=False):
    check_ramp(rgb, np.array([0, 4095, 4095], np.uint16) if invert_gb else 0)
    decoded = np.frombuffer(y, np.uint8).reshape(chart.H, chart.W)
    expected = lut[rgb[:, :, 0]].repeat(2, 0).repeat(2, 1)
    if not np.array_equal(decoded, expected):
        raise ValueError(f'host vs decoded Y: {np.count_nonzero(decoded != expected)} differing bytes')
    quads = decoded[::2, ::2]
    sweep = quads[500:508, :512].flatten()
    if not np.array_equal(sweep, lut):
        raise ValueError('missing or reordered RAW12 codes')
    pairs = sweep.reshape(-1, 2)
    responses = int(np.count_nonzero(pairs[:, 0] != pairs[:, 1]))
    if not 0 < responses < len(pairs):
        raise ValueError('expected both collisions and a low-bit response')
    return dict(levels=int(np.unique(sweep).size), bit0_pairs=len(pairs), different=responses,
                identical=len(pairs)-responses, colors_y=quads[300, ::80].tolist(),
                ramp_sha256=digest(sweep.tobytes()))


class ColorMipu(ToneMipu):
    # #43 ordinary fixture: five packed Q9 coefficient registers and
    # four 257-point gain curves (including 2-byte upload padding).
    extra = ((0xb64, 20), *((offset, 516) for offset in Y_GAINS))
    neutral = False


class ColorPlanes(TonePlanes):
    source_type = ColorMipu


class ColorMovie(ToneMovie):
    planes_type = ColorPlanes


def color_arms(image, build, lib, folder, tables, original):
    results = {}
    exe = compile_probe(MODEL, OLD, folder)
    assert ordinary_registers(image, build, tables['ordinary'], 0) == tables['ordinary']
    routed, observations = profiles(image, build, tables['ordinary'])
    assert routed['STANDARD'] == ordinary_registers(image, build, tables['ordinary'], 1)
    assert routed['nlog'] == tables['both']
    tables.update(routed)
    for name, rgb, bank in [('standard', original, 'STANDARD'), ('neutral', original, 'NEUTRAL'),
                            ('nlog', original, 'nlog'), ('hlg', original, 'hlg'),
                            ('xor0', original ^ 1, 'STANDARD'), ('swap_rb', original[..., ::-1], 'STANDARD'),
                            ('index1', original, 'ordinary')]:
        check_ramp(rgb, int(name == 'xor0'))
        raw = sensor(rgb)
        regs = chart_registers(tables[bank], 3024)
        # Compare an independent layout through the standalone C path,
        # not a copy of the output the movie checker was asked to read.
        nv12 = subprocess.check_output([exe, '--padded'], input=regs + chart.pack(rgb))
        y, u, v = chart.split(nv12, 'nv12')
        assert not np.array_equal(u, v)
        planar = chart.join((y, u, v), 'yuv420p')
        numeric = chart.quantize(chart.reference(rgb, OLD, regs))
        delta = [np.abs(a.astype(int)-b).max().item() for a, b in zip(numeric, (y, u, v))]
        if any(delta):
            raise ValueError(f'independent color reference difference {delta}')
        with patch.object(mipu, 'scene', lambda variant: raw.copy()):
            # These are separate Off guests, including the two table transplants.
            pc = 'NEUTRAL' if bank == 'NEUTRAL' else 'STANDARD'
            active, arm = run_arm(image, build, lib, pc, tables[bank],
                                  folder / ('color-'+name+'.MOV'), movie_type=ColorMovie)
        assert arm['raw_sha256'] == digest(mipu.pack12(raw))
        assert active == y.tobytes()
        assert arm['idr_reads'][1]['sha256'] == digest(nv12[chart.W*chart.H:])
        assert arm['movie']['decoded_sha256'] == digest(planar)
        assert arm['movie']['decoded_sha256'] != digest(chart.join((y, v, u), 'yuv420p'))
        sample = np.stack((y[::2, ::2], u, v), axis=2)
        if name == 'standard':
            baseline = sample
        sweep = sample[500:508, :512].reshape(2048, 2, 3)
        results[name] = dict(arm, max_error=delta, bit0_changed=int(np.any(sweep[:, 0] != sweep[:, 1], 1).sum()),
                            chart_changes=compare(baseline, sample))
    a, b = results['standard'], results['index1']
    assert a['rgb_sha256'][::2] == b['rgb_sha256'][::2]
    assert all(x != y for x, y in zip(a['rgb_sha256'][1::2], b['rgb_sha256'][1::2]))
    for key in ('movie', 'mipu_y_sha256', 'w1_y_sha256', 'idr_reads', 'raw_sha256'):
        assert a[key] == b[key] == results['neutral'][key], key
    assert a['raw_sha256'] == results['nlog']['raw_sha256'] == results['hlg']['raw_sha256']
    for name in ('standard', 'neutral', 'nlog', 'hlg'):
        route = observations[name.upper() if name in ('standard', 'neutral') else name]
        assert results[name]['rgb_sha256'] == route['rgb_sha256']
        results[name]['source_route'] = route
    assert len({row['initial_registers'] for row in results.values()}) == 1
    assert len({row['movie']['decoded_sha256'] for row in results.values()}) == 5
    assert results['swap_rb']['chart_changes']['gradient']['identical'] == 960
    assert 0 < results['xor0']['chart_changes']['gradient']['identical'] < 960
    return results, observations


def probe(image, build, lib, folder):
    tables = dict(zip((key for key, _ in CASES), prepare(image, build)))
    original = target()
    colors, profiles_run = color_arms(image, build, lib, folder, tables, original)
    negative = original.copy()
    negative[:, :, 1:] ^= 4095
    results = {}
    for name, rgb, bank in [('ordinary', original, 'ordinary'), ('reference', original, 'both'),
                            ('invert_gb', negative, 'ordinary')]:
        raw = sensor(rgb)

        def scene(variant):
            if variant != 'A':
                raise ValueError('unexpected second scene')
            return raw.copy()

        lut = predictor(tables[bank])
        with patch.object(mipu, 'scene', scene):
            y, arm = run_arm(image, build, lib, 'STANDARD', tables[bank], folder / (name+'.MOV'))
        assert arm['raw_sha256'] == digest(mipu.pack12(raw))
        results[name] = dict(measure(rgb, y, lut, invert_gb=name == 'invert_gb'), **arm)
    base, ref, control = results.values()
    assert base['raw_sha256'] == ref['raw_sha256'] != control['raw_sha256']
    assert base['initial_registers'] == ref['initial_registers'] == control['initial_registers']
    for key in ('ramp_sha256', 'mipu_y_sha256', 'w1_y_sha256', 'movie'):
        assert base[key] == control[key] and base[key] != ref[key], key
    return dict(build=build, master_sha256=digest(image), status='PASS', arms=results, colors=colors, profiles=profiles_run)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--master-170', type=Path)
    parser.add_argument('--master-162', type=Path)
    args = parser.parse_args()
    if not __debug__ or not (args.master_170 or args.master_162):
        parser.error('enable assertions and supply a pinned master')
    with TemporaryDirectory() as tmp, library(MODEL/'expeed6_h264.c') as lib:
        results = {}
        for build, path in [('C1.70', args.master_170), ('C1.62', args.master_162)]:
            if path:
                folder = Path(tmp)/build
                folder.mkdir()
                results[build] = probe(load_master(path, build), build, lib, folder)
        print(json.dumps(results, sort_keys=True))


if __name__ == '__main__':
    main()
