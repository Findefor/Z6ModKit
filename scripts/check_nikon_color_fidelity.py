"""Measure unfitted RAW-to-YCC sensitivities around the conditional Nikon color fixture."""
import argparse
import json
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np

import color_chart as chart
from check_nikon_color_revisions import MOV_WITNESS, RAMP, hue_delta, plane_delta
from check_nikon_ramp import check_ramp, target
from check_nikon_rgb_route import profiles
from check_nlog_tables import nlog_code
from check_tone_bank_pixels import BUILDS, RGB, Y_GAINS, prepare
from check_y2c_order import HEADERS, PINS, control
from color_bench import NEW, OLD, chart_registers, compile_probe
from fit_tone_model import GAIN_GRID, KNOT_CODES, YCC_Q9

PROFILES = ('STANDARD', 'NEUTRAL', 'nlog', 'hlg')
EVS = (-1, 0, 1)
GRAY = 737
PATCH_X = slice(40, None, 80)
RAW_SHA256 = '3d7747b1cd12767c366ab34b7b89c32bac9a09c05f794b6cd736d8e7289212b5'
SPEC_SHA256 = '037f4dbd8bce2e63b17e3400588131e4b3a17c12fe058320b30de17a907715b4'
REF_SHA256 = '38a9ca0275a2a10f3f8f79823e03687f6804670b6434effc763653a115aabf11'
STAGES = ('site_rgb14', 'tone_index', 'rgb_q15', 'ycc_before_gain', 'y_gain', 'c_gain', 'full_codes')


def changed_regs(regs, offset, fmt, values):
    out = bytearray(regs)
    struct.pack_into(fmt, out, offset, *values)
    return bytes(out)


def balances(regs, gains):
    return changed_regs(regs, 0x708, '<4H', (gains[1], gains[0], gains[3], gains[2]))


def site_offset(regs, before, value):
    return changed_regs(regs, 0x710 if before else 0x718, '<4H',
                        (value & (0x1fff if before else 0xffff),)*4)


def matrix_words(regs, offset, coeff, bits):
    raw = [int(x) & ((1 << bits)-1) for x in np.asarray(coeff).ravel()]
    words = [raw[0], *(raw[i] << 16 | raw[i+1] for i in range(1, 9, 2))]
    return changed_regs(regs, offset, '<5I', words)


def raw_levels(rgb, black=0, white=4095):
    signal = np.clip((rgb.astype(float)-black)/(white-black), 0, 1)
    return np.floor(signal*4095+.5).astype(np.uint16)


def matrix(regs, offset, bits):
    head, *words = struct.unpack_from('<5I', regs, offset)
    coeff = np.array([head, *(v for w in words for v in (w >> 16, w))], dtype=np.int64)
    sign = 1 << (bits-1)
    return ((coeff & (sign*2-1)) ^ sign).reshape(3, 3) - sign


def site_parameters(regs, *, signed_post=False):
    order = [1, 0, 3, 2]
    gain = np.array(struct.unpack_from('<4H', regs, 0x708))[order]
    pre = np.array(struct.unpack_from('<4H', regs, 0x710))[order]
    pre = ((pre & 0x1fff) ^ 0x1000)-0x1000
    # Both pins: GETS for pre, GET for post. Signed post is a host counterfactual.
    post = np.array(struct.unpack_from('<4h' if signed_post else '<4H', regs, 0x718))[order]
    tone_offset, = struct.unpack_from('<H', regs, 0x724)
    return gain, pre, post, tone_offset


def table(regs, offset, n):
    return np.frombuffer(regs, '<u2', n, offset)


def interpolate(rgb, curves, method):
    if method == 'knot_hold':
        indices = np.searchsorted(KNOT_CODES, rgb, side='right')-1
        return np.stack([curves[c][indices[..., c]] for c in range(3)], axis=-1)
    samples = np.stack([np.interp(rgb[..., c], KNOT_CODES, curves[c]) for c in range(3)], axis=-1)
    return np.floor(samples+.5) if method == 'rounded_linear' else samples


def stages(rgb, regs, pin=OLD, interpolation='rounded_linear', *, signed_post=False, post_rgb_ev=0):
    """Independent array predictor for 2x2 flat quads, not a sensor simulator."""
    gain_q8, pre, post, tone_offset = site_parameters(regs, signed_post=signed_post)
    sites = np.maximum(0, (rgb[..., [0, 1, 1, 2]]*4.0+pre) * (gain_q8/256)+post)
    lin = np.stack((sites[..., 0], sites[..., 1:3].mean(axis=-1), sites[..., 3]), axis=-1)
    idx = np.clip(lin @ (matrix(regs, 0xb00, 13).T/1024)-tone_offset, 0, KNOT_CODES[-1]).astype(np.int32)
    toned = interpolate(idx, [table(regs, o, 205) for o in RGB[::2]], interpolation)
    ycc = (toned/32768 * 2.0**post_rgb_ev) @ (matrix(regs, 0xb64, 12).T/512)
    weights = np.array(struct.unpack_from('<2H', regs, 0xbac))/256

    def gain(y, offsets):
        return sum(w * np.interp(y, GAIN_GRID, table(regs, o, 257)/4096)
                   for w, o in zip(weights, offsets) if w)

    y = ycc[..., 0]
    y_gain = gain(y, Y_GAINS[:2])
    mapped = y*y_gain
    c_gain = gain(mapped if pin == OLD else y, Y_GAINS[2:])
    codes = np.concatenate((mapped[..., None], ycc[..., 1:]*c_gain[..., None]), axis=-1)*255+[0, 128, 128]
    return dict(zip(STAGES, (lin, idx, toned, ycc, y_gain, c_gain, codes)))


def quantize(codes, rounding=True):
    return np.floor(np.clip(codes, 0, 255)+(.5 if rounding else 0)).astype(np.uint8)


def legal(codes):
    # Nominal comparison mapping, not a range inferred from the guest.
    return (codes-[0, 128, 128])*np.array([219, 224, 224])/255+[16, 128, 128]


def sample_regions(data):
    return dict(ramp=data[RAMP].reshape((4096, *data.shape[2:])), gradient=data[180],
                exposure=data[220, PATCH_X], chart=data[300, PATCH_X])


def differences(a, b):
    old, new = sample_regions(a), sample_regions(b)
    return {region: {p: plane_delta(x, y) for p, x, y in zip(chart.NAMES, old[region].T, new[region].T)}
            for region in old}


def predict_checks(actual, codes):
    expected = quantize(codes)
    wrong = actual != expected
    # C single precision / contraction can decide an exact .5 tie differently.
    # A mismatch far from .5, or of more than one code, is never accepted.
    at = codes[wrong]
    errors = np.abs(actual[wrong].astype(int)-expected[wrong])
    if np.any(errors != 1) or np.any(np.abs(at-np.floor(at)-.5) > 0.00006):
        raise ValueError(f'independent Y/C predictor mismatch beyond a half-code tie: {int(wrong.sum())}')
    return {p: int(n) for p, n in zip(chart.NAMES, wrong.sum(axis=(0, 1)))}


def execute(exe, pin, rgb, regs):
    packed = chart.pack(rgb)
    if not np.array_equal(chart.unpack(packed), rgb):
        raise ValueError('RAW12 packing roundtrip failed')
    y, u, v = chart.split(subprocess.check_output([exe, '--padded'], input=regs+packed), 'nv12')
    actual = np.stack((y[::2, ::2], u, v), axis=-1)
    if not all(np.array_equal(a, actual[..., 0]) for a in (y[1::2, ::2], y[::2, 1::2], y[1::2, 1::2])):
        raise ValueError('unexpected quad layout in original MIPU output')
    trace = stages(rgb, regs, pin)
    return actual, trace, dict(raw_sha256=chart.digest(packed), registers_sha256=chart.digest(regs),
                               planar_sha256=chart.digest(chart.join((y, u, v), 'yuv420p')),
                               half_code_ties=predict_checks(actual, trace['full_codes']))


def round_list(values):
    return np.round(values, 6).tolist()


def reference_metrics(actual, codes, ev):
    comparisons = {}
    x = np.arange(4096, dtype=float)/4095 * 2.0**ev
    signal = np.array([nlog_code(v) for v in x])/1023
    full_y = signal*255
    for label, model, reference in (
        ('full', actual[:, 0], full_y),
        ('reference_legal_only', actual[:, 0], 16+219*signal),
        ('both_legal', quantize(legal(codes))[:, 0], 16+219*signal),
    ):
        error = model-reference
        comparisons[label] = dict(gray18_delta=round(float(error[GRAY]), 6),
                                  reference_gray18=round(float(reference[GRAY]), 6),
                                  ramp_rms_y=round(float(np.sqrt(np.mean(error**2))), 6))
    return comparisons


def summarize(actual, trace, ev):
    observed = sample_regions(actual)
    ramp = observed['ramp']
    codes = sample_regions(trace['full_codes'])['ramp']
    stats = {p: dict(rails=[int((a == 0).sum()), int((a == 255).sum())],
                     predicted_clip=[int((c < 0).sum()), int((c > 255).sum())],
                     rounding_rms=round(float(np.sqrt(np.mean((a-np.clip(c, 0, 255))**2))), 6))
             for p, a, c in zip(chart.NAMES, ramp.T, codes.T)}
    gray = {key: round_list(sample_regions(values)['ramp'][GRAY]) for key, values in trace.items()}
    return dict(gray_stages=gray, gray18_ycc=ramp[GRAY].tolist(), ramp_ends=ramp[[0, -1]].tolist(),
                ramp_sha256=chart.digest(ramp.tobytes()), ramp_stats=stats,
                chart_ycc=observed['chart'].tolist(), exposure_ycc=observed['exposure'].tolist(),
                reference=reference_metrics(ramp, codes, ev))


def register_arms(regs, rgb, ev):
    yield 'black64', raw_levels(rgb, black=64), regs
    yield 'white3840', raw_levels(rgb, white=3840), regs
    yield 'offset_pre_plus64', rgb, site_offset(regs, True, 256)
    yield 'offset_post_plus64', rgb, site_offset(regs, False, 256)
    if ev == 0:
        yield 'offset_pre_minus64', rgb, site_offset(regs, True, -256)
        yield 'offset_post_minus64', rgb, site_offset(regs, False, -256)
    gains = tuple(round(v*2.0**ev) for v in (288, 256, 256, 224))
    yield 'wb_rb', rgb, balances(regs, gains)
    # Keep neutral response invariant before RGB curves; redistribute R and B only.
    primary = [[896, 0, 128], [0, 1024, 0], [128, 0, 896]]
    yield 'primary_row_sum_1', rgb, matrix_words(regs, 0xb00, primary, 13)
    yield 'ycc_bt709_q9', rgb, matrix_words(regs, 0xb64, YCC_Q9, 12)
    yield 'unity_y2y', rgb, control(regs, Y_GAINS[:2])
    yield 'flat_y2c', rgb, control(regs, Y_GAINS[2:])


def host_arms(rgb, regs, trace, ev):
    codes = trace['full_codes']
    for rule in ('knot_hold', 'unrounded_linear'):
        values = stages(rgb, regs, interpolation=rule)['full_codes']
        yield rule, quantize(values), values
    mapped = legal(codes)
    yield 'nominal_legal', quantize(mapped), mapped
    yield 'floor', quantize(codes, rounding=False), codes
    clipped = np.clip(codes, [16, 16, 16], [235, 240, 240])
    yield 'clip_at_nominal_legal_rails', quantize(clipped), clipped
    late = stages(rgb, balances(regs, (256,)*4), post_rgb_ev=ev)['full_codes']
    yield 'exposure_after_rgb', quantize(late), late


def run_build(build, master, probes):
    image = master.read_bytes()
    if chart.digest(image) != BUILDS[build][0]:
        raise ValueError(f'{build}: wrong extracted master')
    ordinary, _, _, nlog_reference, _ = prepare(image, build)
    tables, observed = profiles(image, build, ordinary)
    if tables['nlog'] != nlog_reference:
        raise ValueError('N-Log RGB upload identity changed')
    allowed = np.zeros(len(ordinary), dtype=bool)
    for offset in RGB:
        allowed[offset:offset+412] = True
    for regs in tables.values():
        if np.any(np.frombuffer(regs, 'u1')[~allowed] != np.frombuffer(ordinary, 'u1')[~allowed]):
            raise ValueError('profile substitution modified more than RGB uploads')
    rgb = target()
    check_ramp(rgb)
    if chart.digest(chart.pack(rgb)) != RAW_SHA256:
        raise ValueError('stage 13 chart hash changed')
    results = {}
    for ev in EVS:
        exposure = int(256*2.0**ev)
        results[ev] = {}
        for profile in PROFILES:
            # On C1.62 verify all 0 EV profile baselines, plus the decisive order pair.
            if build == 'C1.62' and ev and profile != 'nlog':
                continue
            regs = balances(chart_registers(tables[profile], 3024), (exposure,)*4)
            base, trace, identity = execute(probes[OLD], OLD, rgb, regs)
            if ev == 0 and identity['planar_sha256'] != MOV_WITNESS['STANDARD' if profile == 'NEUTRAL' else profile]:
                raise ValueError(f'{build}: {profile} no longer matches stage 13')
            run = dict(**identity, **summarize(base, trace, ev), model_controls={}, host_controls={})
            results[ev][profile] = run
            # Compare the RGB profiles at every exploratory EV; then vary one
            # factor at a time around N-Log, the only Nikon curve reference.
            if profile != 'nlog':
                continue
            controls = {}
            for tag, raw, reg_arm in register_arms(regs, rgb, ev):
                if build == 'C1.62' and ev and not tag.startswith('offset_'):
                    continue
                try:
                    samples, stage, witness = execute(probes[OLD], OLD, raw, reg_arm)
                except ValueError as exc:
                    raise ValueError(f'{build} {profile} EV{ev:+} {tag}: {exc}') from exc
                controls[tag] = samples
                run['model_controls'][tag] = dict(**witness, **summarize(samples, stage, ev),
                    delta=differences(base, samples), chart_hue_delta=hue_delta(base[300, PATCH_X], samples[300, PATCH_X]))
            verify_controls(controls, base, ev)
            if ev == 0:
                sign_regs = site_offset(regs, False, -256)
                signed = quantize(stages(rgb, sign_regs, signed_post=True)['full_codes'])
                if not np.array_equal(signed, controls['offset_pre_minus64']):
                    raise ValueError('signed interpretation control failed at unity gain')
                run['signed_post_negative'] = dict(gray18_ycc=sample_regions(signed)['ramp'][GRAY].tolist(),
                    delta=differences(controls['offset_post_minus64'], signed))
            for tag, samples, values in host_arms(rgb, regs, trace, ev):
                region = sample_regions(samples)
                delta = differences(base, samples)
                if tag == 'exposure_after_rgb' and (delta['ramp']['Y'][0] == 0) != (ev == 0):
                    raise ValueError('putting exposure after RGB must agree only at unity gain')
                run['host_controls'][tag] = dict(gray18_ycc=region['ramp'][GRAY].tolist(),
                    delta=delta, rounding_rms_y=round(float(np.sqrt(np.mean(
                        (region['ramp'][:, 0]-np.clip(sample_regions(values)['ramp'][:, 0], 0, 255))**2))), 6))
            if NEW in probes and ev == 0:
                switched, stage, witness = execute(probes[NEW], NEW, rgb, regs)
                if not np.array_equal(base[..., 0], switched[..., 0]) or np.array_equal(base[..., 1:], switched[..., 1:]):
                    raise ValueError('Y→C pin contrast must change chroma only')
                run['y2c_order'] = dict(**witness, **summarize(switched, stage, ev), delta=differences(base, switched))
                for name, offsets in [('unity_y2y', Y_GAINS[:2]), ('flat_y2c', Y_GAINS[2:])]:
                    flat, _, _ = execute(probes[NEW], NEW, rgb, control(regs, offsets))
                    if not np.array_equal(flat, controls[name]):
                        raise ValueError(f'{name} did not erase the order difference')
        if 'NEUTRAL' in results[ev]:
            standard, neutral = (results[ev][k]['planar_sha256'] for k in ('STANDARD', 'NEUTRAL'))
            if standard != neutral:
                raise ValueError('conditioned ordinary profiles diverged')
    return dict(status='PASS', master_sha256=chart.digest(image), load_base='0x10020000', routes=observed, results=results)


def verify_controls(controls, baseline, ev):
    pre, post = (controls[name] for name in ('offset_pre_plus64', 'offset_post_plus64'))
    if np.array_equal(pre, post) != (ev == 0):
        raise ValueError('positive pre/post offset must agree only at unity exposure gain')
    if ev == 0:
        minus_pre, minus_post = (controls[name] for name in ('offset_pre_minus64', 'offset_post_minus64'))
        if np.array_equal(minus_pre, minus_post) or not np.all(minus_post[..., 0] == 255):
            raise ValueError('unsigned post-offset saturation contrast did not reproduce')
    if 'flat_y2c' not in controls:
        return
    ramp = sample_regions(baseline)['ramp']
    flat_c = controls['flat_y2c']
    if not np.array_equal(baseline[..., 0], flat_c[..., 0]) or np.array_equal(baseline[..., 1:], flat_c[..., 1:]):
        raise ValueError('flat Y2C must change chroma only')
    primary = controls['primary_row_sum_1']
    if not np.array_equal(sample_regions(primary)['ramp'], ramp) or np.array_equal(primary[300], baseline[300]):
        raise ValueError('row-sum-one primary matrix should affect colors but not a neutral ramp')
    if np.array_equal(controls['unity_y2y'][..., 0], baseline[..., 0]):
        raise ValueError('Y2Y unity did not exercise luma')


COLD_C = r'''
#include "mipu_model.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { W = 2014, H = 1130, PITCH = 3040, RAW_ROWS = 1138 };
#define Y_ADDR 0x1000000000ull
#define C_ADDR 0x2000000000ull
static unsigned char raw[RAW_ROWS * PITCH], y[H * W], c[(H / 2) * W];
static MipuJob job;
static unsigned nr, ny, nc;

static void require(int ok)
{
    if (!ok) {
        fputs("Unexpected cold MIPU job or transfer\n", stderr);
        exit(EXIT_FAILURE);
    }
}

static void read_raw(void *unused, uint64_t address, void *dest, size_t count)
{
    const size_t offset = (job.y0 + nr++) * PITCH;
    require(count == PITCH && address == job.in_addr + offset && offset + count <= sizeof raw);
    memcpy(dest, raw + offset, count);
}

static void store(void *unused, uint64_t address, const void *src, size_t count)
{
    require(count == W);
    if (address >= C_ADDR) {
        require(nc < H / 2 && address == C_ADDR + nc * W);
        memcpy(c + nc++ * W, src, count);
    } else {
        require(ny < H && address == Y_ADDR + ny * W);
        memcpy(y + ny++ * W, src, count);
    }
}

int main(void)
{
    uint32_t regs[MIPU_MODEL_REGS / sizeof(uint32_t)];
    require(fread(regs, 1, sizeof regs, stdin) == sizeof regs);
    require(fread(raw, 1, sizeof raw, stdin) == sizeof raw && getchar() == EOF);
    mipu_job_from_regs(&job, regs);
    require(job.in_bits == 12 && job.in_pitch == PITCH && job.x0 == 4 && job.y0 == 4);
    require(job.w == W && job.h == H && job.in_addr);
    job.out_stream = 0;
    job.y_addr = Y_ADDR;
    job.c_addr = C_ADDR;
    job.out_pitch = W;
    require(mipu_model_develop(&job, (MipuMem){NULL, read_raw, store}) == 0);
    require(nr == H && ny == H && nc == H / 2);
    require(fwrite(y, 1, sizeof y, stdout) == sizeof y && fwrite(c, 1, sizeof c, stdout) == sizeof c);
    return 0;
}
'''
COLD_REGS = 0x6000
COLD_RAW = 3040*1138
COLD_Y = 2014*1130
COLD_FRAME = COLD_Y*3//2


def cold_fixture(path, log):
    data = path.read_bytes()
    if len(data) != COLD_REGS+COLD_RAW+COLD_FRAME:
        raise ValueError(f'{path}: wrong cold fixture size')
    registers = data[:COLD_REGS]
    raw_end = COLD_REGS+COLD_RAW
    raw, frame = data[COLD_REGS:raw_end], data[raw_end:]
    generation = path.stem.removeprefix('develop-')
    hashes = [chart.digest(x) for x in (registers, raw, frame[:COLD_Y], frame[COLD_Y:])]
    witness = [line.split()[1:] for line in log if line.startswith('VF ') and f' job {generation} ' in line]
    fe = [line.split()[2:] for line in log if line.startswith(f'BY fe {generation} ')]
    if (len(witness) != 1 or len(fe) != 1
            or witness[0][3:10] != ['0', '3040', '12', '4', '4', '2014', '1130']
            or witness[0][-2:] != hashes[::3]
            or fe[0][-2:] != [str(3040*1130), '0']):
        raise ValueError(f'{path}: log does not bind this fixture to a matching FE/develop event')
    time = int(witness[0][0])
    tick = time//1_000_000
    developed = int(fe[0][1])
    raw_prefix = f'PX {tick} raw {generation} {COLD_RAW} '
    y_prefix = f'PX {tick} dev {developed} '
    raw_hashes = [line.split()[-1] for line in log if line.startswith(raw_prefix)]
    y_hashes = [line.split()[-1] for line in log if line.startswith(y_prefix)]
    if raw_hashes != [hashes[1]] or y_hashes != [hashes[2]]:
        raise ValueError(f'{path}: RAW/developed-Y digest does not match the same event')
    q8, pre, post, tone = site_parameters(registers)
    knobs = dict(rgb_windows_sha256=[chart.digest(registers[o:o+412]) for o in RGB],
                 gain_windows_sha256=[chart.digest(registers[o:o+516]) for o in Y_GAINS],
                 gain_weights=list(struct.unpack_from('<2H', registers, 0xbac)),
                 rggb_q8=q8.tolist(), pre_offset=pre.tolist(), post_offset=post.tolist(), tone_offset=tone,
                 primary_q10=matrix(registers, 0xb00, 13).tolist(), ycc_q9=matrix(registers, 0xb64, 12).tolist())
    return registers, raw, frame, dict(generation=int(generation), develop_generation=developed, knobs=knobs,
        fixture_sha256=chart.digest(data), registers_sha256=hashes[0], raw_sha256=hashes[1],
        y_sha256=hashes[2], c_sha256=hashes[3],
        y_range=[min(frame[:COLD_Y]), max(frame[:COLD_Y])], fe_compared=3040*1130, time_ns=time)


def cold_replay(source, paths, logpath, scratch):
    for name, digest in {**HEADERS, 'mipu_model.c': PINS[OLD]}.items():
        blob = (source/name).read_bytes()
        if chart.digest(blob) != digest:
            raise ValueError(f'cold replay: wrong {name}')
        (scratch/name).write_bytes(blob)
    driver = scratch/'cold.c'
    driver.write_text(COLD_C)
    exe = scratch/'cold'
    subprocess.run(['cc', '-std=c11', '-O2', '-I', scratch, '-o', exe, driver,
                    scratch/'mipu_model.c', '-lm'], check=True)
    log_bytes = logpath.read_bytes()
    log = log_bytes.decode().splitlines()
    rows = [cold_fixture(path, log) for path in paths]
    if len({row[-1]['generation'] for row in rows}) != len(rows):
        raise ValueError('duplicate cold fixture generation')
    rows.sort(key=lambda row: row[-1]['generation'])
    for idx, (registers, raw, frame, result) in enumerate(rows):
        actual = subprocess.check_output([exe], input=registers+raw)
        if actual != frame:
            raise ValueError(f'generation {result["generation"]}: cold replay bytes differ')
        # Change only the red coefficient of Y in the live matrix. Modifying
        # an unused RGB bank would not be a valid negative control here.
        word, = struct.unpack_from('<I', registers, 0xb64)
        changed = changed_regs(registers, 0xb64, '<I', (word ^ 0x200,))
        negative = subprocess.check_output([exe], input=changed+raw)
        if len(negative) != len(frame) or negative == frame:
            raise ValueError('cold model register-byte negative control did not discriminate')
        result['negative_y_bytes'] = int(np.count_nonzero(np.frombuffer(frame[:COLD_Y], 'u1') !=
                                                         np.frombuffer(negative[:COLD_Y], 'u1')))
        adjacent = rows[(idx+1) % len(rows)]
        if adjacent[1] != raw:
            swapped = subprocess.check_output([exe], input=registers+adjacent[1])
            result['next_raw_swap'] = dict(generation=adjacent[-1]['generation'], matches=swapped == frame)
    return dict(status='PASS', source_sha256=PINS[OLD], headers_sha256=HEADERS,
                log_sha256=chart.digest(log_bytes), fixtures=[row[-1] for row in rows])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('old', 'new', 'nikon-spec', 'master-170', 'master-162'):
        parser.add_argument('--'+key, type=Path, required=key == 'old')
    parser.add_argument('--cold', type=Path, nargs='+', help='replay one cold session’s local develop bundles')
    parser.add_argument('--cold-log', type=Path, help='same session log with VF job and BY fe witnesses')
    args = parser.parse_args()
    if not __debug__ or sys.byteorder != 'little':
        parser.error('use assertions on a little-endian host')
    if args.cold or args.cold_log:
        if not (args.cold and args.cold_log) or any((args.new, args.nikon_spec, args.master_170, args.master_162)):
            parser.error('cold mode requires --old, --cold and --cold-log only')
        with TemporaryDirectory() as tmp:
            result = cold_replay(args.old, args.cold, args.cold_log, Path(tmp))
        print(json.dumps(result, indent=2))
        return
    if not (args.nikon_spec and (args.master_170 or args.master_162)):
        parser.error('chart mode requires --nikon-spec and at least one extracted master')
    if chart.digest(args.nikon_spec.read_bytes()) != SPEC_SHA256:
        parser.error('wrong Nikon N-Log specification PDF')
    if chart.digest(Path(nlog_code.__code__.co_filename).read_bytes()) != REF_SHA256:
        parser.error('N-Log reference source differs from the pinned main copy')
    with TemporaryDirectory() as tmp:
        scratch = Path(tmp)
        probes = {OLD: compile_probe(args.old, OLD, scratch)}
        if args.new:
            probes[NEW] = compile_probe(args.new, NEW, scratch)
        result = {build: run_build(build, path, probes)
                  for build, path in [('C1.70', args.master_170), ('C1.62', args.master_162)] if path}
    if set(result) == set(BUILDS):
        exploratory = result['C1.70']['results']
        verification = result['C1.62']['results']
        if exploratory[0] != verification[0]:
            raise ValueError('decisive 0 EV observations diverged between builds')
        for ev in (-1, 1):
            a, b = (runs[ev]['nlog'] for runs in (exploratory, verification))
            a_controls = a['model_controls']
            expected = dict(a, model_controls={key: a_controls[key] for key in b['model_controls']})
            if b != expected:
                raise ValueError(f'EV{ev:+} order controls diverged between builds')
    print(json.dumps(dict(model_source_sha256={k: PINS[k] for k in probes}, header_sha256=HEADERS,
                          nikon_spec_sha256=SPEC_SHA256, nikon_reference_sha256=REF_SHA256,
                          builds=result), indent=2))


if __name__ == '__main__':
    main()
