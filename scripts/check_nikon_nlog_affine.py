"""Certify an affine-input obstruction using original N-Log ROM knots."""
import argparse
from decimal import Decimal as D, localcontext
import json
from pathlib import Path

from check_nikon_nlog_octaves import (
    BANKS, BASELINE, MODEL_HASHES, PIN, REF_SHA256, SPEC_SHA256, model_grid,
    nlog_code, read_rom, require, verified,
)
from check_nikon_nlog_toe import FLOOR, RAIL, SCALE, UPPER_BAND_START, predict


WITNESSES = (544, 6400, 29440)
ROM_WORDS = (13186, 24995, 32572)
MODELS = ('F1', 'F2')
HALF = D('0.5')
INPUT_GUARD = D('1e-10')
JOIN = D('0.328')


def formula(z, model):
    """Independent decimal transcription; z is in the original x units."""
    r = z / D(str(SCALE))
    if model == 'F2':
        r *= (D('0.005') * r).exp()
    code = 650 * ((r + D('0.0075')).ln() / 3).exp() if r < JOIN else 150 * r.ln() + 619
    correction = 24 * r if model == 'F1' else 0
    return 32 * code + correction


def inverse_bound(target, model):
    """Return a conservative enclosure on the monotone unbounded formula."""
    low, high = D(0), D(32768)
    require(formula(low, model) < target < formula(high, model), 'target not bracketed')
    for _ in range(64):
        mid = (low + high) / 2
        if formula(mid, model) < target:
            low = mid
        else:
            high = mid
    low, high = low - INPUT_GUARD, high + INPUT_GUARD
    require(formula(low, model) < target < formula(high, model), 'inverse lost its bracket')
    return low, high


def affine_intervals(words, model):
    """Outer bounds on z(544), once z(6400) and z(29440) satisfy their bins."""
    require(len(words) == len(WITNESSES), 'need all three witness words')
    with localcontext() as decimal:
        decimal.prec = 48
        inputs = []
        for word in words:
            require(FLOOR < word - HALF and word + HALF < RAIL, 'clipped witness')
            inputs.append((inverse_bound(word - HALF, model)[0],
                           inverse_bound(word + HALF, model)[1]))
        toe, first_anchor, last_anchor = inputs
        x0, x1, x2 = WITNESSES
        weight = D(x1 - x0) / (x2 - x1)
        low = (1 + weight) * first_anchor[0] - weight * last_anchor[1] - INPUT_GUARD
        high = (1 + weight) * first_anchor[1] - weight * last_anchor[0] + INPUT_GUARD
        gap = max(toe[0] - high, low - toe[1])
        return dict(inverse=[list(map(float, interval)) for interval in inputs],
                    anchor_projection=[float(low), float(high)], input_gap=float(gap),
                    anchors_allow_toe_output=[float(formula(z, model)) for z in (low, high)],
                    excluded=gap > 0)


def controls(words, model):
    """Swap the first word only; leave both original high anchors untouched."""
    model_index = MODELS.index(model)
    rounded = predict(WITNESSES[0])['nearest'][model_index]
    positive = (rounded, *words[1:])
    # Verify a concrete affine solution, not merely a failure to exclude it.
    with localcontext() as decimal:
        decimal.prec = 48
        identity_errors = [float(formula(D(x), model) - word)
                           for x, word in zip(WITNESSES, positive)]
        require(all(abs(error) <= 0.5 for error in identity_errors), 'identity control missed a bin')
    compatible = affine_intervals(positive, model)
    negative = (rounded + 3, *words[1:])
    incompatible = affine_intervals(negative, model)
    require(not compatible['excluded'] and incompatible['excluded'], 'affine controls failed')
    return dict(identity=dict(words=positive, errors=identity_errors, **compatible),
                perturbed=dict(words=negative, **incompatible))


def shadow_rows(grid, red, green):
    rows = []
    for x, r, g in zip(grid, red, green):
        if x >= UPPER_BAND_START:
            break
        predictions = predict(x)['clipped']
        rows.append(dict(x=x, red_blue=r, green=g, green_minus_red=g-r,
                         residual_red_blue=[r-value for value in predictions]))
    return rows


def run(build, master, baseline, model_coordinates):
    banks, _ = read_rom(build, master.read_bytes(), baseline, model_coordinates)
    grid = model_coordinates[:-1] + (baseline['grid']['rom_endpoint'],)
    red, green = banks['R0'], banks['G0']
    require(red == banks['R1'] == banks['B0'] == banks['B1'], 'R/B words differ')
    require(green == banks['G1'], 'G copies differ')
    indices = [grid.index(x) for x in WITNESSES]
    words = tuple(red[i] for i in indices)
    require(words == ROM_WORDS == tuple(green[i] for i in indices), 'changed RGB witness words')
    shadows = shadow_rows(grid, red, green)
    green_split = [row for row in shadows if 0 < row['x'] < WITNESSES[0]]
    require(len(green_split) == 44 and all(row['green_minus_red'] < 0 for row in green_split)
            and red[0] == green[0] and red[indices[0]:] == green[indices[0]:],
            'changed G-versus-R shadow split')
    candidates = {}
    for model in MODELS:
        result = affine_intervals(words, model)
        require(result['excluded'], f'{build}: {model} affine obstruction not reproduced')
        candidates[model] = dict(result, controls=controls(words, model))
    return dict(status='PASS', master_sha256=baseline['master_sha256'],
                grid_addresses=baseline['grid']['sources'], rom=baseline['override_rom'],
                bank_sha256=dict(zip(BANKS, baseline['rgb_sha256'])),
                witnesses=dict(zip(WITNESSES, words)), candidates=candidates, shadows=shadows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', type=Path, required=True, help='local pinned qemu/ source directory')
    parser.add_argument('--nikon-spec', type=Path, required=True)
    parser.add_argument('--baseline', type=Path, required=True, help='private two-build #65 JSON')
    parser.add_argument('--master-170', type=Path)
    parser.add_argument('--master-162', type=Path)
    args = parser.parse_args()
    require(args.master_170 or args.master_162, 'need an extracted master')
    baseline = json.loads(verified(args.baseline, BASELINE))
    require(baseline['model'] == PIN, 'wrong baseline model')
    verified(args.nikon_spec, SPEC_SHA256)
    verified(Path(nlog_code.__code__.co_filename), REF_SHA256)
    source_hash = MODEL_HASHES['mipu_model.c']
    grid = model_grid(verified(args.model / 'mipu_model.c', source_hash))
    builds = {build: run(build, master, baseline['builds'][build], grid)
              for build, master in [('C1.70', args.master_170), ('C1.62', args.master_162)] if master}
    if len(builds) == 2:
        for key in ('bank_sha256', 'witnesses', 'candidates', 'shadows'):
            require(builds['C1.62'][key] == builds['C1.70'][key], f'C1.62 differs: {key}')
    print(json.dumps(dict(scale=SCALE, floor=FLOOR, rail=RAIL, baseline_sha256=BASELINE,
                          spec_sha256=SPEC_SHA256, formula_sha256=REF_SHA256,
                          model=PIN, model_source_sha256=source_hash, builds=builds),
                     indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
