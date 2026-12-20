"""Compare two fixed N-Log reconstructions against every original ROM knot."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path

from check_nikon_nlog_octaves import (
    BANKS, BASELINE, MODEL_HASHES, PIN, RAIL_START, REF_SHA256, SPEC_SHA256,
    UPPER_BAND_START, model_grid, nlog_code, read_rom, require, verified,
)


SCALE = 2203.597
FLOOR, RAIL = 4096, 32736
WITNESSES = (544, 576, 672)


def predict(x):
    r = x / SCALE
    warped = r * math.exp(0.005 * r)
    raw = (32 * nlog_code(r) + 24 * r, 32 * nlog_code(warped))
    clipped = tuple(min(RAIL, max(FLOOR, value)) for value in raw)
    nearest = tuple(math.floor(value + 0.5) for value in clipped)
    return dict(x=x, unclipped=raw, clipped=clipped, nearest=nearest)


def compare(prediction, observed):
    error = tuple(value - observed for value in prediction['clipped'])
    f1, f2 = (abs(delta) <= 0.5 for delta in error)
    match = 'both' if f1 and f2 else 'F1' if f1 else 'F2' if f2 else 'neither'
    return dict(x=prediction['x'], rom=observed, error=error, match=match)


def summarize(rows):
    counts = Counter(row['match'] for row in rows)
    return dict(knots=len(rows), matches={key: counts[key] for key in ('both', 'F1', 'F2', 'neither')},
                max_abs_error=[max(abs(row['error'][i]) for row in rows) for i in range(2)])


def score(predictions, words):
    require(len(predictions) == len(words), 'missing original knots')
    rows = [compare(prediction, word) for prediction, word in zip(predictions, words)]
    toe = [row for row in rows if 0 < row['x'] < UPPER_BAND_START]
    distinct = {p['x'] for p in predictions if p['nearest'][0] != p['nearest'][1]}
    return dict(
        endpoint=rows[0],
        toe=summarize(toe),
        distinct_toe=summarize([row for row in toe if row['x'] in distinct]),
        common_toe=summarize([row for row in toe if row['x'] not in distinct]),
        upper=summarize([row for row in rows if UPPER_BAND_START <= row['x'] < RAIL_START]),
        rail=summarize([row for row in rows if row['x'] >= RAIL_START]),
        floor_last_x=max(row['x'] for row in rows if row['rom'] == FLOOR),
        rail_first_x=next(row['x'] for row in rows if row['rom'] == RAIL),
        witnesses=[row for row in rows if row['x'] in WITNESSES],
        rows=rows,
    )


def controls(predictions, ordinary):
    distinct = [p for p in predictions if p['nearest'][0] != p['nearest'][1]]
    require(len(distinct) == 29 and all(0 < p['x'] < UPPER_BAND_START for p in distinct),
            'changed distinguishing coordinates')
    selected = [p for p in predictions if p['x'] in WITNESSES]
    require(tuple(p['x'] for p in selected) == WITNESSES, 'missing witness')
    generated = {
        model: summarize([compare(p, p['nearest'][i]) for p in distinct])
        for i, model in enumerate(('F1', 'F2'))
    }
    require(all(generated[model]['matches'][model] == len(distinct) for model in generated),
            'synthetic discriminator failed')
    negative = [compare(p, y) for p, y in zip(predictions, ordinary) if p['x'] in WITNESSES]
    require(summarize(negative)['matches']['neither'] == len(WITNESSES),
            'ordinary ROM negative control did not reject both')
    limits = (predictions[0], next(p for p in predictions if p['x'] == RAIL_START))
    require(limits[0]['x'] == 0 and all(value < FLOOR - 0.5 for value in limits[0]['unclipped'])
            and all(value > RAIL + 0.5 for value in limits[1]['unclipped']),
            'unclipped endpoint negative control did not miss both limits')
    return dict(synthetic=generated, ordinary_witnesses=negative, unclipped_limits=limits)


def run(build, master, baseline, model_coordinates):
    banks, ordinary = read_rom(build, master.read_bytes(), baseline, model_coordinates)
    grid = model_coordinates[:-1] + (baseline['grid']['rom_endpoint'],)
    predictions = [predict(x) for x in grid]
    control = controls(predictions, ordinary)
    channels = {}
    for color in ('R', 'G', 'B'):
        words = banks[color + '0']
        require(words == banks[color + '1'], 'bank pair differs')
        result = score(predictions, words)
        require(result['endpoint']['rom'] == FLOOR and result['endpoint']['match'] == 'both'
                and result['rail_first_x'] == RAIL_START and result['rail']['matches']['both'] == 10,
                'changed ROM endpoints')
        require(result['upper']['matches']['both'] == 144, 'upper-band regression')
        channels[color] = result
    distinct = [p['x'] for p in predictions if p['nearest'][0] != p['nearest'][1]]
    return dict(status='PASS', master_sha256=baseline['master_sha256'],
                grid_addresses=baseline['grid']['sources'], rom=baseline['override_rom'],
                bank_sha256=dict(zip(BANKS, baseline['rgb_sha256'])),
                distinct_knots=distinct, predictions=predictions, channels=channels,
                controls=control)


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
        for key in ('bank_sha256', 'predictions', 'channels', 'controls'):
            require(builds['C1.62'][key] == builds['C1.70'][key], f'C1.62 differs: {key}')
    print(json.dumps(dict(scale=SCALE, floor=FLOOR, rail=RAIL, baseline_sha256=BASELINE,
                          spec_sha256=SPEC_SHA256, formula_sha256=REF_SHA256,
                          model=PIN, model_source_sha256=source_hash, builds=builds),
                     indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
