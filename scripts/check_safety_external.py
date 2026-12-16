"""L0: rescore two pinned public reports and compare a local stock input by digest."""

import argparse
from hashlib import sha256
import json
from pathlib import Path


# Sources, scope and the competing criteria: docs/safety/Z6II_EXTERNAL_VALIDATION.md.
REPORTS = {
    'soak100': ('b6d1f90727c7887ea080b0af64500fff67811db651d4de0f90e8a2ab16564a81', 100),
    'variants_try': ('b150c0475695c0c779fb6e4e11a1735397d2efad7a16b74d395ec3d21058ec68', 29),
}
MASTER = 'bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4'
XIOI_SIZE = 38_750_136
XIOI_RAW = '7b85aa96ea25d6b23481627313082476619ccb4dd3634a585de4ed896d350071'


def qualify(row, threshold):
    """Use measured fields only. An explicit early exit is not missing evidence."""
    if row.get('error') == 'machine exited':
        return False
    if row.get('error') or any(row.get(k) is None for k in
                               ('guest', 'uploads', 'rendered', 'nonblack', 'cpu0')):
        raise ValueError('incomplete boot observation')
    return (row['guest'] >= 2.4 and row['uploads'] >= 250 and row['rendered'] >= 200
            and row['nonblack'] > threshold and int(row['cpu0'], 16) != 0x101034fc)


def rescore(rows):
    observed = [qualify(r, 30) for r in rows]
    return dict(total=len(rows), reported=sum(r['pass_'] for r in rows), gt30=sum(observed),
                disagreements=sum(r['pass_'] != ok for r, ok in zip(rows, observed)),
                gt50=sum(qualify(r, 50) for r in rows),
                early_exits=sum(r.get('error') == 'machine exited' for r in rows),
                hud37=sum(r.get('nonblack') == 37 for r in rows),
                hud37_rejected=sum(r.get('nonblack') == 37 and not ok
                                   for r, ok in zip(rows, observed)))


def pinned_report(name, data):
    digest, count = REPORTS[name]
    if sha256(data).hexdigest() != digest:
        raise ValueError(f'{name}: report SHA-256 mismatch')
    rows = json.loads(data)['runs']
    if len(rows) != count:
        raise ValueError(f'{name}: unexpected row count')
    return rescore(rows)


def match_source(data):
    if len(data) != XIOI_SIZE + 2 or sha256(data).hexdigest() != MASTER:
        raise ValueError('not the pinned full C1.70 master')
    if sha256(data[:XIOI_SIZE]).hexdigest() != XIOI_RAW:
        raise ValueError('reported prefix digest mismatch')
    return dict(full_bytes=len(data), matched_prefix=XIOI_SIZE, omitted=len(data)-XIOI_SIZE)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('soak100', type=Path)
    parser.add_argument('variants_try', type=Path)
    parser.add_argument('--master-170', type=Path, help='optional separate xioi input check')
    args = parser.parse_args()
    try:
        result = {k: pinned_report(k, getattr(args, k).read_bytes()) for k in REPORTS}
        if args.master_170:
            result['xioi_input'] = match_source(args.master_170.read_bytes())
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
