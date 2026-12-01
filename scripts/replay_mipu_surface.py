"""Check the existing MIPU/IIP surface trace on two explicit local Z6 II inputs."""
import argparse
import hashlib
import json
from pathlib import Path
import sys


BASELINE = Path(__file__).resolve().parents[1] / 'docs/experiments/mipu-surface-baseline.json'


def compare_cases(expected, observed):
    if len(expected) != len(observed):
        return f'expected {len(expected)} cases, observed {len(observed)}'
    for index, (wanted, got) in enumerate(zip(expected, observed), 1):
        if json.dumps(wanted, sort_keys=True) != json.dumps(got, sort_keys=True):
            return f'case {index}: expected {wanted}, observed {got}'
    return None


def replay_build(version, path, expected_sha256, expected_cases):
    if not path.is_file():
        return 'BLOCKED', f'input is missing or is not a regular file ({path.name})'
    try:
        from trace_mipu_surface import inspect_build, load_master
        image = load_master(path, version)
    except (ImportError, OSError, ValueError) as exc:
        return 'BLOCKED', str(exc)

    master_sha256 = hashlib.sha256(image).hexdigest()
    if master_sha256 != expected_sha256:
        return 'BLOCKED', f'no matching baseline for master sha256={master_sha256}'

    observed = inspect_build(image, version)
    difference = compare_cases(expected_cases, observed)
    if difference:
        return 'FAIL', difference
    return 'PASS', f'{len(observed)} cases, master sha256={master_sha256}'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-162', type=Path, required=True,
                        help='Original C1.62 EG master, or stock package with local extraction inputs.')
    parser.add_argument('--master-170', type=Path, required=True,
                        help='Original extracted C1.70 EG master.')
    args = parser.parse_args()
    if not __debug__:
        print('BLOCKED: run without -O to enable trace assertions')
        return 1

    try:
        baseline = json.loads(BASELINE.read_text(encoding='utf-8'))
        expected_cases = baseline['cases']
        inputs = [('C1.62', args.source_162, baseline['master_sha256']['C1.62']),
                  ('C1.70', args.master_170, baseline['master_sha256']['C1.70'])]
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f'BLOCKED: could not read the MIPU surface baseline ({exc})')
        return 1

    passed = True
    for version, path, expected_sha256 in inputs:
        try:
            status, detail = replay_build(version, path, expected_sha256, expected_cases)
        except Exception as exc:
            status, detail = 'FAIL', f'{type(exc).__name__}: {exc}'
        print(f'{status} {version} — {detail}', flush=True)
        passed &= status == 'PASS'
    return 0 if passed else 1


if __name__ == '__main__':
    sys.exit(main())
