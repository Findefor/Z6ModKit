"""Audit N-Log input normalization at independent ROM, sensor and FE boundaries."""
import argparse
import ctypes as ct
import json
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R3, UC_ARM_REG_R4

import check_nikon_color_fidelity as fidelity
from analyze_frame_producer import ARG, OBJ, Trace
from check_frontend_model_writer import MODEL_HASHES, PIN
from check_nikon_ddc import responder
from check_nikon_rgb_route import route, selected
from check_tone_bank_pixels import BUILDS, RGB, Y_GAINS, prepare
from color_bench import OLD, chart_registers, compile_probe

BLACK14, WHITE14 = 1008, 16383
SITE_CODES = (0, BLACK14, 1088, 1248, 2008, 5008, WHITE14)
WHITE_INDEX = 4 * 4095
DOUBLINGS = (1024, 2048, 4096, 8192)
MODEL_FILES = ('sensor_model.c', 'sensor_model.h', 'fe_model.c', 'fe_model.h',
               'mipu_model.c', 'mipu_model.h', 'mipu_regs.h')
SOURCE_HASHES = {**{key: MODEL_HASHES[key] for key in MODEL_FILES},
                 'z6ii_sensor.c': '5f8afb37f1456aee2a81b68ba5afbb650923c0cc1799d396f88e6ea319ba616d',
                 'expeed6_mipu.c': MODEL_HASHES['expeed6_mipu.c']}
WIDTH, HEIGHT = fidelity.chart.W, fidelity.chart.H


class Scene(ct.Structure):
    _fields_ = [('w', ct.c_uint32), ('h', ct.c_uint32), ('px', ct.POINTER(ct.c_uint16))]


class Exposure(ct.Structure):
    _fields_ = [('shr', ct.c_uint), ('t', ct.c_double), ('gain', ct.c_double),
                ('hcg', ct.c_bool), ('sens', ct.c_double)]


class FeJob(ct.Structure):
    _fields_ = [(name, ct.c_uint32) for name in
                ('in_w', 'in_h', 'win_y0', 'win_h', 'out_w', 'out_h')] + [
        ('depth', ct.c_int), ('dpcm', ct.c_int), ('pitch', ct.c_uint32),
        ('exposure', ct.c_float), ('dgain', ct.c_float * 4),
        ('compand', ct.POINTER(ct.c_uint16)),
    ]


def frontend(model, tmp):
    for name, expected in SOURCE_HASHES.items():
        data = (model / name).read_bytes()
        if fidelity.chart.digest(data) != expected:
            raise ValueError(f'wrong {PIN} source: {name}')
        (tmp / name).write_bytes(data)
    image = tmp / 'sensor-fe.so'
    subprocess.run(['cc', '-shared', '-fPIC', '-std=c11', '-O2', '-I', tmp, '-o', image,
                    *(tmp / name for name in ('sensor_model.c', 'fe_model.c', 'mipu_model.c')),
                    '-lm'], check=True)
    lib = ct.CDLL(str(image))
    lib.sensor_exposure.argtypes = [ct.POINTER(ct.c_uint8), ct.c_uint32, ct.c_uint32,
                                    ct.c_uint32, ct.POINTER(Exposure)]
    lib.sensor_exposure.restype = ct.c_int
    lib.fe_render.argtypes = [ct.POINTER(Scene), ct.POINTER(FeJob), ct.POINTER(ct.c_uint8)]
    lib.fe_render.restype = ct.c_int
    return lib


def stimulus(lib):
    # Independent known normalization from a model register fixture: SHR=100,
    # 9000 clocks per line, unity analog gain and low conversion gain.
    sensor_regs = (ct.c_uint8 * 0x10000)()
    sensor_regs[5] = 100
    baseline = 0.1  # t0=0.1 s at ISO0=100; e0=t0*ISO0/100 in z6ii_sensor.c
    estimates = {}
    factors = {}
    for multiplier in (1, 4, 8):
        result = Exposure()
        assert lib.sensor_exposure(sensor_regs, 200 + 800 * multiplier, 9000, 0,
                                   ct.byref(result)) == 0
        assert result.shr == 100 and not result.hcg and result.gain == 1
        assert math.isclose(result.t, baseline * multiplier)
        assert math.isclose(result.sens, baseline * multiplier / 1.121)
        # Reproduce the pinned producer's 1/200 rounding (no half ties here).
        factors[multiplier] = round(result.sens / baseline * 200) / 200
        estimates[multiplier] = [result.t, result.gain, result.sens, factors[multiplier]]
    assert lib.sensor_exposure(sensor_regs, 199, 9000, 0, ct.byref(Exposure())) == -1
    assert factors == {1: .89, 4: 3.57, 8: 7.135}

    # Exact relative exposure factors for the gain-location control. Separately
    # retain the timing-derived factor to distinguish 8× time from 8× scene.
    lane = WIDTH // 2 // len(SITE_CODES)
    x = np.arange(WIDTH) // (2 * lane)
    scene_data = np.tile(np.array(SITE_CODES, '<u2')[x.clip(max=len(SITE_CODES)-1)], (HEIGHT, 1))
    scene = Scene(WIDTH, HEIGHT, scene_data.ctypes.data_as(ct.POINTER(ct.c_uint16)))
    raw = {}
    observations = {}
    for name, exposure, digital in (
        ('unity', 1, 1), ('early_4', 4, 1), ('fe_4', 1, 4),
        ('early_8_fe_half', 8, .5), ('timing_8', factors[8], 1),
    ):
        job = FeJob(WIDTH, HEIGHT, 0, HEIGHT, WIDTH, HEIGHT, 2, 0, WIDTH * 3 // 2,
                    exposure, (ct.c_float * 4)(*([digital] * 4)), None)
        out = (ct.c_uint8 * (job.pitch * HEIGHT))()
        assert lib.fe_render(ct.byref(scene), ct.byref(job), out) == 0
        data = bytes(out)
        rgb = fidelity.chart.unpack(data)
        assert fidelity.chart.pack(rgb) == data
        # Independently predict wire codes, including both clips and FE rounding.
        sites = np.array(SITE_CODES)
        adc = np.clip(BLACK14 + (sites-BLACK14)*exposure, 0, WHITE14)
        fe = np.clip(BLACK14 + (adc-BLACK14)*digital, 0, WHITE14)
        expected = np.clip(np.rint(fe/4), 0, 4095).astype(int)
        assert np.array_equal(rgb[0, np.arange(len(sites))*lane, 0], expected)
        assert np.all(rgb == expected[(x[::2]).clip(max=len(sites)-1)][None, :, None])
        raw[name] = rgb
        observations[name] = dict(raw_sha256=fidelity.chart.digest(data), raw_sites=expected.tolist())
    assert observations['early_4'] == observations['fe_4']
    assert observations['early_4']['raw_sites'][1:5] == observations['early_8_fe_half']['raw_sites'][1:5]
    assert observations['early_4']['raw_sites'][-1] == 4095
    assert observations['early_8_fe_half']['raw_sites'][-1] == 2174
    return raw, np.arange(len(SITE_CODES))*lane, dict(
        scene14_sha256=fidelity.chart.digest(scene_data.tobytes()), scene14_sites=SITE_CODES,
        timing_exposure=estimates, arms=observations)


def double_steps(words):
    codes = fidelity.KNOT_CODES
    by_index = dict(zip(codes, (int(v) for v in words)))
    return [by_index[2*i] - by_index[i] for i in DOUBLINGS]


def crossings(words):
    """Bracket N-Log's documentary codes in the untouched model LUT coordinate."""
    anchors = (.18, .328, .9, 1)
    result = {}
    for x in anchors:
        q15 = fidelity.nlog_code(x) * 32768 / 1023
        i = int(np.searchsorted(words, q15))
        lo, hi = (int(k) for k in fidelity.KNOT_CODES[i-1:i+1])
        result[x] = dict(knots=[lo, hi], implied_scale=[x * WHITE_INDEX / hi, x * WHITE_INDEX / lo])
    return result


def rom_witness(regs, ordinary):
    words = fidelity.table(regs, RGB[0], 205)
    green = fidelity.table(regs, RGB[2], 205)
    blue = fidelity.table(regs, RGB[4], 205)
    assert np.array_equal(words, blue)
    assert np.array_equal(words[45:], green[45:])
    assert words[44] != green[44]
    assert words[0] == 128 << 5 and words[-1] == 1023 << 5
    assert np.count_nonzero(words % 32) == 190
    assert fidelity.KNOT_CODES[np.flatnonzero(words == words[-1])[0]] == 30464

    # A pure log of (scale * index) would have a constant octave step on
    # any scale in the logarithmic branch, regardless of the scale chosen.
    expected = 150 * math.log(2) * 32768 / 1023
    k = fidelity.KNOT_CODES
    ideal = np.floor((150*np.log(np.maximum(k, 1)/2048)+619)*32768/1023+.5).astype(int)
    positive = double_steps(ideal)
    assert max(abs(delta - expected) for delta in positive) < 1  # two rounded endpoints
    measured = double_steps(words)
    expected_shift = 150 * math.log(2) * 32  # Candidate suggested by the 1023 × 32 rail.
    assert min(measured) > expected_shift + 1
    assert min(measured) > expected + 1 and max(measured) - min(measured) > 2
    off = double_steps(fidelity.table(ordinary, RGB[0], 205))
    assert max(off) - min(off) > max(measured) - min(measured)
    brackets = crossings(words)
    assert all(7 < v['implied_scale'][0] < v['implied_scale'][1] < 8 for v in brackets.values())
    return dict(crossings=brackets, octave_steps_q15=measured, log_control_q15=positive,
                ordinary_control_q15=off, ideal_step_q15=expected,
                ideal_step_with_32_units_per_code=expected_shift,
                black_q15=int(words[0]), rail_q15=int(words[-1]), rail_first_index=30464,
                non_multiples_of_32=int(np.count_nonzero(words % 32)))


def identity_grid(image, build):
    """Replay the stock six-pointer identity initializer, not the log chooser."""
    entry = {'C1.70': 0x104112ec, 'C1.62': 0x10410404}[build]
    trace = Trace(image, BUILDS[build][1])
    sentinel = 0xa5a5a5a5
    trace.put(OBJ+0x5c, 'I', sentinel)
    args = ((UC_ARM_REG_R0, ARG), (UC_ARM_REG_R3, OBJ), (UC_ARM_REG_R4, 0))
    trace.run(entry, stop=entry+0x26, regs=args)
    assert trace.unpack(OBJ+0x5c, 'I') == (sentinel,)
    staged = trace.unpack(OBJ+0x300, '6I')
    trace.run(entry, stop=entry+0x28, regs=args)
    group, = trace.unpack(OBJ+0x5c, 'I')
    assert group == OBJ+0x300 and trace.unpack(group, '6I') == staged
    assert staged == tuple(staged[0]+0x1a0*i for i in range(3) for _ in range(2))
    knots = tuple(int(k) for k in fidelity.KNOT_CODES[:-1]) + (32767, 0)
    assert all(trace.unpack(address, '206H') == knots for address in staged[::2])
    return dict(entry=hex(entry), binding_store=hex(entry+0x26),
                sources=[hex(a) for a in staged[::2]], model_endpoint=int(fidelity.KNOT_CODES[-1]),
                rom_endpoint=knots[-2], same_initial_coordinates=len(knots)-2)


def run(build, master, exe, raw, sample):
    image = master.read_bytes()
    if fidelity.chart.digest(image) != BUILDS[build][0]:
        raise ValueError(f'{build}: wrong EG master')
    ordinary, _, _, prior, _ = prepare(image, build)
    with responder() as lib:
        row, snapshot = selected(image, build, 'nlog', lib)
    regs, trace = route(image, build, row, snapshot, ordinary)
    assert regs == prior
    assert route(image, build, row, snapshot, ordinary, refresh=False)[0] is None
    grid = identity_grid(image, build)
    rom = rom_witness(regs, ordinary)
    # Black subtraction comes from the source model, not an asserted native
    # N-Log setting. Keep post and tone offsets zero and the ordinary matrix.
    native_y2y = fidelity.site_offset(chart_registers(regs, 3024), True, -BLACK14)
    unit = fidelity.control(native_y2y, Y_GAINS)
    developed = {}
    for name, signal, registers in (
        ('unity', 'unity', unit),
        ('early_4', 'early_4', unit),
        ('fe_4', 'fe_4', unit),
        ('early_8_fe_half', 'early_8_fe_half', unit),
        ('site_4', 'unity', fidelity.balances(unit, (1024,)*4)),
        ('omit_black', 'unity', fidelity.site_offset(unit, True, 0)),
        ('restore_ordinary_y_gains', 'unity', native_y2y),
    ):
        actual, stages, stamp = fidelity.execute(exe, OLD, raw[signal], registers)
        assert not any(stamp['half_code_ties'].values())
        developed[name] = dict(y8=actual[0, sample, 0].tolist(),
                               tone_index=stages['tone_index'][0, sample, 0].tolist(), **stamp)
    assert developed['early_4'] == developed['fe_4']
    for name in ('early_8_fe_half', 'site_4'):
        assert developed['early_4']['y8'][1:5] == developed[name]['y8'][1:5]
        assert developed['early_4']['y8'][-1] != developed[name]['y8'][-1]
    assert developed['unity']['tone_index'][1] == 0
    assert developed['omit_black']['tone_index'][1] == BLACK14
    assert developed['omit_black']['y8'][1] != developed['unity']['y8'][1]
    assert developed['restore_ordinary_y_gains']['tone_index'] == developed['unity']['tone_index']
    assert developed['restore_ordinary_y_gains']['y8'] != developed['unity']['y8']
    return dict(status='PASS', master_sha256=BUILDS[build][0], override_rom=trace['override_rom'],
                rgb_sha256=trace['rgb_sha256'], grid=grid, rom=rom, arms=developed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--nikon-spec', type=Path, required=True)
    parser.add_argument('--master-170', type=Path)
    parser.add_argument('--master-162', type=Path)
    args = parser.parse_args()
    if not __debug__ or sys.byteorder != 'little' or not (args.master_170 or args.master_162):
        parser.error('need assertions, little endian and an extracted master')
    formula = Path(fidelity.nlog_code.__code__.co_filename)
    for path, digest in ((args.nikon_spec, fidelity.SPEC_SHA256), (formula, fidelity.REF_SHA256)):
        if fidelity.chart.digest(path.read_bytes()) != digest:
            parser.error(f'wrong reference: {path}')
    with TemporaryDirectory() as scratch:
        tmp = Path(scratch)
        raw, sample, fe = stimulus(frontend(args.model, tmp))
        exe = compile_probe(tmp, OLD, tmp)
        builds = {b: run(b, p, exe, raw, sample) for b, p in
                  [('C1.70', args.master_170), ('C1.62', args.master_162)] if p}
    if len(builds) == 2:
        for key in ('rgb_sha256', 'rom', 'arms'):
            if builds['C1.70'][key] != builds['C1.62'][key]:
                raise ValueError(f'C1.62 decisive regression differs: {key}')
        for key in ('model_endpoint', 'rom_endpoint', 'same_initial_coordinates'):
            if builds['C1.70']['grid'][key] != builds['C1.62']['grid'][key]:
                raise ValueError(f'C1.62 identity grid differs: {key}')
    print(json.dumps(dict(model=PIN, source_sha256=SOURCE_HASHES,
                          spec_sha256=fidelity.SPEC_SHA256, formula_sha256=fidelity.REF_SHA256,
                          frontend=fe, builds=builds), indent=2))


if __name__ == '__main__':
    main()
