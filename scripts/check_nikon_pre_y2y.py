"""Discriminate scene scaling, gain placement and color basis before model Y2Y."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

import check_nikon_color_fidelity as fidelity
from check_nikon_rgb_route import profiles
from check_tone_bank_pixels import BUILDS, RGB, Y_GAINS, prepare
from color_bench import OLD, chart_registers, compile_probe

# Eight is a pre-existing, unfitted candidate in check_nlog_tables.candidate_tables.
NORMALIZATIONS = (1, 8)
ANCHORS = (0, 32, 512, fidelity.GRAY, 2048, 4095)
IDENTITY = np.eye(3, dtype=np.int64)
SWAP_RG = IDENTITY[[1, 0, 2]]
WIDE_WHITE = 4 * 4095
KNOT_SLACK = .05  # Conservative allowance beyond the half-code output bin.


def forward(signal):
    return np.array([fidelity.nlog_code(x) for x in signal]) / 1023 * 255


def affine_bounds(y, *, slack=0.0, minimum_raw=0):
    """Intersect every valid pair's necessary slope interval without fitting a curve."""
    bins = (y[:, None].astype(float) + np.array([-.5-slack, .5+slack])) * 1023/255
    join = 0.328
    boundaries = (650 * (join + .0075)**(1/3), fidelity.nlog_code(join))
    low = bins[:, 1] < min(boundaries)
    high = bins[:, 0] > max(boundaries)
    # The exact inverse is ambiguous near the documentary join; ignore these
    # bins and interval-censored 0/255 rails instead of guessing their bounds.
    raw = np.flatnonzero((low | high) & (y > 0) & (y < 255) & (np.arange(len(y)) >= minimum_raw))
    if len(raw) < 2:
        raise ValueError('no discriminating affine witness')
    bins = bins[raw]
    reflectance = np.where(low[raw, None], (bins/650)**3 - .0075, np.exp((bins-619)/150))
    lower, upper = -np.inf, np.inf
    for n, a in enumerate(raw[:-1]):
        dx = (raw[n+1:] - a)/4095
        lb = (reflectance[n+1:, 0] - reflectance[n, 1])/dx
        ub = (reflectance[n+1:, 1] - reflectance[n, 0])/dx
        i, j = int(lb.argmax()), int(ub.argmin())
        if lb[i] > lower:
            lower, lower_pair = lb[i], [int(a), int(raw[n+1+i])]
        if ub[j] < upper:
            upper, upper_pair = ub[j], [int(a), int(raw[n+1+j])]
    return dict(lower=float(lower), upper=float(upper), lower_pair=lower_pair,
                upper_pair=upper_pair, uncensored=int(len(raw)))


def documentary_registers(regs):
    # Synthetic normalized R=G=B transfer, sampled at the *model's* 205 knots.
    raw_fraction = fidelity.KNOT_CODES / WIDE_WHITE
    tone = np.floor(forward(raw_fraction) * 32768 / 255 + .5).astype(int)
    for offset in RGB:
        regs = fidelity.changed_regs(regs, offset, '<205H', tone)
    return regs


def d65_bt2020_ycc():
    """Derive linear-Y weights from Nikon §3 xy; use a diagnostic NCL projection."""
    x, y = np.array([[.708, .170, .131], [.292, .797, .046]])
    primaries = np.array([x/y, [1, 1, 1], (1-x-y)/y])
    xw, yw = .3127, .3290
    luma = np.linalg.solve(primaries, [xw/yw, 1, (1-xw-yw)/yw])
    red, _, blue = luma
    matrix = np.array([luma, (IDENTITY[2]-luma)/(2*(1-blue)),
                       (IDENTITY[0]-luma)/(2*(1-red))])
    q9 = np.rint(matrix*512).astype(int)
    q9[:, 1] = [512, 0, 0] - q9[:, 0] - q9[:, 2]
    return luma, q9


def score(y, reference):
    error = y - reference
    return dict(gray_model=round(float(y[fidelity.GRAY]), 6),
                gray_reference=round(float(reference[fidelity.GRAY]), 6),
                gray_delta=round(float(error[fidelity.GRAY]), 6),
                rms=round(float(np.sqrt(np.mean(error**2))), 6),
                peak=round(float(np.abs(error).max()), 6))


def experiment(exe, rgb, regs, explore):
    unity = fidelity.control(regs, Y_GAINS)
    output, arm = {}, {}

    def measure(name, source, uploaded):
        actual, stages, stamp = fidelity.execute(exe, OLD, source, uploaded)
        assert not any(stamp['half_code_ties'].values()), (name, stamp['half_code_ties'])
        output[name] = fidelity.sample_regions(actual)
        arm[name] = dict(**stamp, gray=output[name]['ramp'][fidelity.GRAY].tolist())
        return fidelity.sample_regions(stages['ycc_before_gain'] * 255)['ramp'][:, 0]

    measure('stage14', rgb, regs)
    assert arm['stage14']['planar_sha256'] == fidelity.MOV_WITNESS['nlog']
    continuous = measure('rom_unity_ycc', rgb, unity)
    rom = output['rom_unity_ycc']['ramp'][:, 0]
    measure('documentary_lut', rgb, documentary_registers(unity))
    doc = output['documentary_lut']['ramp'][:, 0]

    raw = np.arange(4096, dtype=float)
    references = {scale: forward(raw/4095 * scale) for scale in NORMALIZATIONS}
    bounds = dict(rom=affine_bounds(rom),
                  rom_without_shadows=affine_bounds(rom, slack=KNOT_SLACK, minimum_raw=1024))
    assert all(v['lower'] > v['upper'] for v in bounds.values()), bounds
    # The model's 205-knot approximation differs slightly from the direct
    # formula. Give the shadow-excluded ROM arm and the positive the same slack.
    assert np.abs(doc-references[1]).max() < .5 + KNOT_SLACK
    positive = affine_bounds(doc, slack=KNOT_SLACK)
    assert positive['lower'] <= 1 <= positive['upper'], positive
    # The control must distinguish the known documentary domain from the ×8 hypothesis.
    wrong_doc = score(doc, references[8])
    assert wrong_doc['rms'] > 50
    scores = {str(s): score(continuous, ref) for s, ref in references.items()}
    assert scores['8']['rms'] < scores['1']['rms']/10

    # Where non-zero post-site offsets sit distinguishes two nominally ×0.5 gains.
    # Values copied from the prior cold Off job; this is a synthetic combination.
    offsets = fidelity.site_offset(unity, True, -1008)
    offsets = fidelity.changed_regs(offsets, 0x724, '<H', (270,))
    offsets = fidelity.site_offset(offsets, False, 300)
    half_primary = fidelity.matrix_words(offsets, 0xb00, IDENTITY*512, 13)
    measure('half_site', rgb, fidelity.balances(offsets, (128,)*4))
    measure('half_primary_wrong', rgb, half_primary)
    measure('half_primary_compensated', rgb, fidelity.site_offset(half_primary, False, 600))
    assert arm['half_site']['planar_sha256'] == arm['half_primary_compensated']['planar_sha256']
    assert arm['half_site']['planar_sha256'] != arm['half_primary_wrong']['planar_sha256']

    # Hold the state before Y2Y fixed except for a defined coordinate remap.
    # Pre-RGB restoration must be exact; post-RGB restoration cannot commute
    # with the unequal R/G tables for all inputs.
    swapped = rgb[..., [1, 0, 2]]
    original_ycc = fidelity.matrix(unity, 0xb64, 12)
    measure('basis_before_rgb', swapped, fidelity.matrix_words(unity, 0xb00, SWAP_RG*1024, 13))
    measure('basis_after_rgb', swapped, fidelity.matrix_words(unity, 0xb64, original_ycc @ SWAP_RG, 12))
    assert arm['basis_before_rgb']['planar_sha256'] == arm['rom_unity_ycc']['planar_sha256']

    def delta(left, right, region):
        return {p: fidelity.plane_delta(a, b) for p, a, b in
                zip(fidelity.chart.NAMES, output[left][region].T, output[right][region].T)}

    basis_delta = {region: delta('rom_unity_ycc', 'basis_after_rgb', region) for region in ('ramp', 'chart')}
    assert basis_delta['ramp']['Cb'][0] and basis_delta['chart']['Y'][0]

    luma, q9 = d65_bt2020_ycc()
    measure('bt2020_q9', rgb, fidelity.matrix_words(unity, 0xb64, q9, 12))
    gamut_delta = {region: delta('rom_unity_ycc', 'bt2020_q9', region) for region in ('ramp', 'chart')}
    assert gamut_delta['ramp']['Y'][1] <= 1 and gamut_delta['chart']['Y'][0] > 0

    result = dict(arms=arm, reflectance_slope_bounds=bounds,
                  documentary_control=dict(slack=KNOT_SLACK, bounds=positive),
                  anchor_raw12=ANCHORS, rom_y8=rom[list(ANCHORS)].tolist(),
                  rom_y_continuous=fidelity.round_list(continuous[list(ANCHORS)]),
                  documentary_y8=doc[list(ANCHORS)].tolist(),
                  rom_vs_reference=scores, documentary_vs_reference=score(doc, references[1]),
                  documentary_vs_wrong_scale=wrong_doc,
                  gain_wrong_delta=delta('half_site', 'half_primary_wrong', 'ramp'),
                  basis_wrong_delta=basis_delta, bt2020_ycc_delta=gamut_delta,
                  supplied_ycc_q9=original_ycc.tolist(), bt2020_y_weights=fidelity.round_list(luma),
                  diagnostic_bt2020_q9=q9.tolist())
    if explore:
        result['anchor_reflectance'] = {str(s): (raw[list(ANCHORS)] * s/4095).tolist() for s in NORMALIZATIONS}
        result['bt2020_q9_patches'] = output['bt2020_q9']['chart'].tolist()
    return result


def run(build, master, exe):
    image = master.read_bytes()
    if fidelity.chart.digest(image) != BUILDS[build][0]:
        raise ValueError(f'{build}: wrong extracted master')
    ordinary, _, _, nlog_reference, _ = prepare(image, build)
    tables, observed = profiles(image, build, ordinary)
    nlog = tables['nlog']
    assert nlog == nlog_reference
    allowed = set(i for offset in RGB for i in range(offset, offset+412))
    assert all(a == b or i in allowed for i, (a, b) in enumerate(zip(nlog, ordinary)))
    rgb = fidelity.target()
    fidelity.check_ramp(rgb)
    assert fidelity.chart.digest(fidelity.chart.pack(rgb)) == fidelity.RAW_SHA256
    result = experiment(exe, rgb, chart_registers(nlog, 3024), build == 'C1.70')
    return dict(status='PASS', master_sha256=BUILDS[build][0], load_base='0x10020000',
                rgb_upload_sha256=observed['nlog']['rgb_sha256'], results=result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('old', 'nikon-spec'):
        parser.add_argument('--'+key, type=Path, required=True)
    for key in ('master-170', 'master-162'):
        parser.add_argument('--'+key, type=Path)
    args = parser.parse_args()
    if not __debug__ or sys.byteorder != 'little':
        parser.error('enable assertions on a little-endian host')
    if not (args.master_170 or args.master_162):
        parser.error('supply at least one extracted master')
    if fidelity.chart.digest(args.nikon_spec.read_bytes()) != fidelity.SPEC_SHA256:
        parser.error('wrong Nikon N-Log specification PDF')
    reference = Path(fidelity.nlog_code.__code__.co_filename)
    if fidelity.chart.digest(reference.read_bytes()) != fidelity.REF_SHA256:
        parser.error('wrong Nikon reference source')
    with TemporaryDirectory() as tmp:
        exe = compile_probe(args.old, OLD, Path(tmp))
        builds = {b: run(b, p, exe) for b, p in [('C1.70', args.master_170), ('C1.62', args.master_162)] if p}
    if len(builds) == 2:
        a, b = [builds[name]['results'] for name in ('C1.70', 'C1.62')]
        if any(a[key] != value for key, value in b.items()):
            raise ValueError('C1.62 decisive controls diverged')
    print(json.dumps(dict(model_source_sha256=fidelity.PINS[OLD], header_sha256=fidelity.HEADERS,
                          nikon_spec_sha256=fidelity.SPEC_SHA256, nikon_reference_sha256=fidelity.REF_SHA256,
                          builds=builds), indent=2))


if __name__ == '__main__':
    main()
