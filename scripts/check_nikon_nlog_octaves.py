"""Audit N-Log LUT shape from direct stock ROM knots, not a pixel or exposure replay."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import combinations
import json
import math
from pathlib import Path
import re
from struct import unpack_from

from check_frontend_model_writer import MODEL_HASHES, PIN
from check_nikon_color_fidelity import REF_SHA256, SPEC_SHA256
from check_nlog_tables import nlog_code
from check_tone_bank_pixels import BUILDS, ORDINARY, SITES
from fw_inspect import BASE


BASELINE = 'b51892b71cf2a824e646099e2f14a3926624db5f865bb25f6c76cdf5c42ec0b4'
BANKS = ('R0', 'R1', 'G0', 'G1', 'B0', 'B1')
N = 205
WINDOW = N * 2
EPS = 1e-8
UNIT_MAPS = (32, 32768 / 1023)
A32, A_FULL = (150 * math.log(2) * units for units in UNIT_MAPS)
CANDIDATES = dict(integer_3326=3326, integer_3327=3327, integer_3328=3328,
                  documentary_32=A32, documentary_full=A_FULL)
JOIN = max(nlog_code(.328) * units for units in UNIT_MAPS)
UPPER_BAND_START, RAIL_START = 736, 30464  # #65 join bracket and first rail index.


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


def verified(path, expected):
    data = path.read_bytes()
    require(digest(data) == expected, f'wrong SHA-256 for {path.name}')
    return data


def model_grid(source):
    """Read the pinned tone_knots segment counts; no lookup interpolation."""
    match = re.search(rb'static void tone_knots\([^)]*\)\s*\{\s*[^;]*seg_n\[\]\s*=\s*\{([^}]+)\}', source)
    require(match is not None, 'missing tone_knots source')
    stops = [0]
    for shift, count in enumerate(map(int, match[1].split(b','))):
        for _ in range(count):
            stops.append(stops[-1] + (1 << shift))
    require(len(stops) == N and stops[-1] == 32768, 'changed model grid')
    return tuple(stops)


def read_rom(build, image, report, grid):
    require(digest(image) == report['master_sha256'] == BUILDS[build][0], 'wrong EG master')
    require(report['status'] == 'PASS', 'prior source run did not pass')
    stock = report['grid']
    require(stock['same_initial_coordinates'] == N-1 and stock['model_endpoint'] == grid[-1]
            and stock['rom_endpoint'] == 32767, 'different prior grid')
    for address in stock['sources']:
        values = unpack_from('<206H', image, int(address, 16)-BASE)
        require(values == grid[:-1]+(32767, 0), 'changed stock identity grid')
    require(len(set(stock['sources'])) == 3, 'missing grid source')
    _, _, ordinary, source, _ = SITES[build]
    require(source == int(report['override_rom'], 16), 'different prior override address')
    require(len(report['rgb_sha256']) == len(BANKS), 'missing prior upload hashes')

    def table(address, expected):
        offset = address-BASE
        payload = image[offset:offset+WINDOW]
        require(digest(payload+bytes(2)) == expected, f'{build}: wrong ROM table at {address:#x}')
        return unpack_from('<205H', payload)

    banks = {name: table(source + i*WINDOW, expected)
             for i, (name, expected) in enumerate(zip(BANKS, report['rgb_sha256']))}
    off = tuple(table(ordinary + bank*WINDOW, ORDINARY) for bank in (0, 1))
    require(off[0] == off[1], 'ordinary bank pair changed')
    return banks, off[0]


def octave_rows(points):
    """Return all actual x/2x/4x triples; x=0 and the rail stay excluded by the caller."""
    words = dict(points)
    rows = []
    for x, y in points:
        if x > 0 and 2*x in words and 4*x in words:
            double, quadruple = words[2*x], words[4*x]
            delta = double-y
            next_delta = quadruple-double
            rows.append(dict(x=x, y=[y, double, quadruple], delta=[delta, next_delta],
                             invariant=2*delta-next_delta))
    return rows


def octave_interval(rows):
    # Three round-to-nearest uncertainties with coefficients -2, +3, -1.
    values = [row['invariant'] for row in rows]
    return (max(values)-3, min(values)+3)


def coefficient_bounds(points):
    """All arbitrary real triples independently bound K=A ln(2), eliminating B,C."""
    values = [(x, y, math.log2(x)) for x, y in points]
    lower = (-math.inf, ())
    upper = (math.inf, ())
    for (x1, y1, l1), (x2, y2, l2), (x3, y3, l3) in combinations(values, 3):
        t = (x2-x1)/(x3-x1)
        log_contrast = l2-l1-t*(l3-l1)
        contrast = y2-y1-t*(y3-y1)
        # Eq: K * log_contrast = contrast ± sum(abs(weights))/2 = contrast ± 1.
        low, high = (contrast-1)/log_contrast, (contrast+1)/log_contrast
        if low > lower[0]:
            lower = (low, (x1, x2, x3))
        if high < upper[0]:
            upper = (high, (x1, x2, x3))
    return dict(interval=[lower[0], upper[0]], witnesses=[lower[1], upper[1]])


def slope_bounds(residuals):
    """For fixed K, pairwise constraints are equivalent to intersecting the C strips."""
    lower = (-math.inf, ())
    upper = (math.inf, ())
    for (x1, r1), (x2, r2) in combinations(residuals, 2):
        separation = x2-x1
        low, high = (r2-r1-1)/separation, (r2-r1+1)/separation
        if low > lower[0]:
            lower = (low, (x1, x2))
        if high < upper[0]:
            upper = (high, (x1, x2))
    return (lower[0], upper[0]), (lower[1], upper[1])


def c_bounds(residuals, slope):
    shifted = [r - slope*x for x, r in residuals]
    return max(shifted)-.5, min(shifted)+.5


def fit(points, k):
    residuals = [(x, y-k*math.log2(x)) for x, y in points]
    (lo, hi), witness = slope_bounds(residuals)
    result = dict(b_interval=[lo, hi], b_witnesses=witness, feasible=lo <= hi)
    if lo > hi:
        return result, []
    slope = (lo+hi)/2
    low, high = c_bounds(residuals, slope)
    c = (low+high)/2
    require(low <= high+EPS, 'inconsistent calibration strips')
    result.update(b=slope, c=c, c_interval_at_b=[low, high])
    # Vertices of the frozen calibration region: strip-envelope breakpoints or
    # slope endpoints. Extra feasible points do not change prediction extrema.
    slopes = {lo, hi}
    for (x1, r1), (x2, r2) in combinations(residuals, 2):
        cross = (r2-r1)/(x2-x1)
        if lo < cross < hi:
            slopes.add(cross)
    vertices = [(s, offset) for s in sorted(slopes) for offset in c_bounds(residuals, s)]
    return result, vertices


def heldout_predictions(points, k):
    """Fit on ordinal 0,3,6,... only; no held-out knots change the fit or envelope."""
    train = points[::3]
    holdout = [point for i, point in enumerate(points) if i % 3]
    chosen, vertices = fit(train, k)
    result = dict(calibration_knots=[x for x, _ in train], fit=chosen, holdout_count=len(holdout))
    if not vertices:
        return result
    predictions = []
    for x, y in holdout:
        log_term = k * math.log2(x)
        centre = log_term+chosen['b']*x+chosen['c']
        corners = [log_term+s*x+c for s, c in vertices]
        lo, hi = min(corners), max(corners)
        predictions.append(dict(x=x, observed=y, centre_error=centre-y, interval=[lo, hi],
                                compatible=lo <= y+.5+EPS and hi >= y-.5-EPS))
    return dict(result, predictions=predictions,
                centre_misses=[row['x'] for row in predictions if abs(row['centre_error']) > .5+EPS],
                envelope_misses=[row['x'] for row in predictions if not row['compatible']])


def unsaturated(grid, words):
    require(all(a <= b for a, b in zip(words, words[1:])), 'nonmonotone LUT')
    rail_index = words.index(words[-1])
    return list(zip(grid[1:rail_index], words[1:rail_index])), grid[rail_index]


def channel(grid, words):
    points, rail = unsaturated(grid, words)
    above = [(x, y) for x, y in points if UPPER_BAND_START <= x < RAIL_START]
    require(rail == RAIL_START and above == [(x, y) for x, y in points if y >= JOIN],
            'prior band does not agree with the documentary output comparator')
    trios, high = octave_rows(points), octave_rows(above)
    require(trios and high, 'missing direct octave witnesses')
    interval = octave_interval(high)
    candidates = {}
    for name, k in CANDIDATES.items():
        candidates[name] = dict(k=k, in_octave_interval=interval[0] <= k <= interval[1],
                                all_points=fit(above, k)[0], holdout=heldout_predictions(above, k))
    return dict(rail_index=rail, rail_word=words[-1], raw_knots=list(zip(grid, words)),
                point_count=len(points), all_octaves=trios,
                all_octave_interval=octave_interval(trios),
                above_join=dict(first=above[0][0], last=above[-1][0], points=len(above), trios=len(high),
                                histogram=dict(sorted(Counter(row['invariant'] for row in high).items())),
                                octave_interval=interval, k_interval=coefficient_bounds(above),
                                candidates=candidates))


def controls(grid, off, first, last):
    # Ordinary source words over the same ROM-index band; no retimed colors.
    off_points, _ = unsaturated(grid, off)
    stock = [(x, y) for x, y in off_points if first <= x <= last]
    ordinary = octave_interval(octave_rows(stock))
    synthetic = [(x, round(A32*math.log2(x)+.011*x-17000)) for x, _ in stock]
    pure_log = [(x, round(A32*math.log2(x)-17000)) for x, _ in stock]
    positive = fit(synthetic, A32)[0]
    pure = fit(pure_log, A32)[0]
    require(ordinary[0] > ordinary[1]
            and positive['b_interval'][0] <= .011 <= positive['b_interval'][1]
            and pure['b_interval'][0] <= 0 <= pure['b_interval'][1],
            'changed numerical control')
    return dict(ordinary_octave_interval=ordinary, synthetic_log_linear=positive, synthetic_pure_log=pure)


def run(build, master, baseline, grid):
    windows, off = read_rom(build, master.read_bytes(), baseline, grid)
    grid = grid[:-1] + (baseline['grid']['rom_endpoint'],)
    channels = {}
    for color in ('R', 'G', 'B'):
        words = windows[color+'0']
        require(words == windows[color+'1'], 'bank pair differs')
        result = channel(grid, words)
        hi = result['above_join']
        candidates = hi['candidates']
        k_low, k_high = hi['k_interval']['interval']
        require(result['all_octave_interval'][0] > result['all_octave_interval'][1],
                'pre-rail all-domain negative changed')
        require(k_low <= A32 <= k_high and candidates['documentary_32']['all_points']['feasible'] and
                not candidates['documentary_32']['holdout']['envelope_misses'] and
                candidates['documentary_32']['all_points']['b_interval'][0] > 0,
                'lost the compatible Q15 ×32 witness')
        require(all(not candidates[name]['all_points']['feasible'] for name in candidates
                    if name != 'documentary_32'), 'alternate coefficient fits all original points')
        channels[color] = result
    first = channels['R']['above_join']['first']
    last = channels['R']['above_join']['last']
    require(all((result['above_join']['first'], result['above_join']['last']) == (first, last)
                for result in channels.values()), 'different join band')
    return dict(status='PASS', master_sha256=baseline['master_sha256'],
                grid_addresses=baseline['grid']['sources'], rom=baseline['override_rom'],
                rgb_sha256=dict(zip(BANKS, baseline['rgb_sha256'])),
                channels=channels, controls=controls(grid, off, first, last))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', type=Path, required=True, help='local pinned qemu/ source directory')
    parser.add_argument('--nikon-spec', type=Path, required=True)
    parser.add_argument('--baseline', type=Path, required=True, help='private two-build #65 JSON')
    parser.add_argument('--master-170', type=Path)
    parser.add_argument('--master-162', type=Path)
    args = parser.parse_args()
    require(args.master_170 or args.master_162, 'need an extracted master')
    base = json.loads(verified(args.baseline, BASELINE))
    require(base['model'] == PIN, 'wrong baseline model')
    verified(args.nikon_spec, SPEC_SHA256)
    verified(Path(nlog_code.__code__.co_filename), REF_SHA256)
    source = verified(args.model/'mipu_model.c', MODEL_HASHES['mipu_model.c'])
    grid = model_grid(source)
    builds = {b: run(b, p, base['builds'][b], grid)
              for b, p in [('C1.70', args.master_170), ('C1.62', args.master_162)] if p}
    if len(builds) == 2:
        for key in ('rgb_sha256', 'channels', 'controls'):
            require(builds['C1.62'][key] == builds['C1.70'][key], f'C1.62 differs: {key}')
    print(json.dumps(dict(baseline_sha256=BASELINE, spec_sha256=SPEC_SHA256,
                          formula_sha256=REF_SHA256, model=PIN,
                          model_source_sha256=digest(source), join_word=JOIN, builds=builds),
                     indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
