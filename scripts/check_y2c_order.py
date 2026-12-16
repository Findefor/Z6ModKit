"""Measure the effect of the upstream Y→C lookup order; never substitute an effective selector."""
import argparse
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

import check_tone_bank_pixels as bank

TRACE = bank.ROOT / 'docs/experiments/mipu-y2c-order.json'
PINS = {
    '663416a2': '382c2c69925c40a2e9d428a23c6be54e34a926e070869a1eac5fd7301c771e72',
    '2a29e303': 'bf5064ed9e64734b68765e88ccc3ef246cae138468726249c9f1b986d5622318',
}
HEADERS = {'mipu_model.h': '4ffafea7520580bdf45792e9a0a53afb1f720ff891af01cb69fdde94887389ec',
           'mipu_regs.h': 'd1846802f63d6cacb730c634a8d4aabaa434fc44624b87c634318b6183d38b49'}
ARMS = {'measured': (), 'unity_y': bank.Y_GAINS[:2], 'flat_c': bank.Y_GAINS[2:]}
CASES = [name for name, _ in bank.CASES]


def control(regs, offsets):
    """Only on the two explicit diagnostic arms: neutral Q12 gain at all 257 knots."""
    result = bytearray(regs)
    for off in offsets:
        struct.pack_into('<257H', result, off, *([4096]*257))
    return bytes(result)


def compile_model(sources, pin, scratch):
    # Compile only the three reviewed inputs from a clean directory.
    folder = scratch / pin
    folder.mkdir()
    for name, digest in dict(HEADERS, **{'mipu_model.c': PINS[pin]}).items():
        data = (sources / name).read_bytes()
        if bank.digest(data) != digest:
            raise ValueError(f'{pin}: wrong {name}')
        (folder/name).write_bytes(data)
    exe = folder / 'probe'
    subprocess.run(['cc', '-std=c11', '-O2', '-I', folder, '-o', exe,
                    bank.ROOT/'scripts/tone_bank_probe.c', folder/'mipu_model.c', '-lm'], check=True)
    return exe


def capture(exes, build, path):
    image = path.read_bytes()
    if bank.digest(image) != bank.BUILDS[build][0]:
        raise ValueError(f'{build}: wrong master')
    registers = bank.prepare(image, build)
    result = {}
    for arm, offsets in ARMS.items():
        data = bank.packed_target() + b''.join(control(r, offsets) for r in registers)
        result[arm] = {}
        for pin, exe in exes.items():
            raw = subprocess.run([exe], input=data, stdout=subprocess.PIPE, check=True).stdout
            assert len(raw) == 48 * len(CASES)
            result[arm][pin] = {case: raw[i*48:(i+1)*48].hex() for i, case in enumerate(CASES)}
    return result


def compare(arms):
    assert set(arms) == set(ARMS)
    summary = {}
    for arm, pair in arms.items():
        assert set(pair) == set(PINS)
        for readings in pair.values():
            assert set(readings) == set(CASES)
            assert all(len(s) == 96 and bytes.fromhex(s).hex() == s for s in readings.values())
            assert readings['ordinary'] == readings['bank1'] == readings['restore']
            assert readings['bank0'] == readings['both'] != readings['ordinary']
        summary[arm] = {}
        for name in ('ordinary', 'bank0'):
            a, b = [bytes.fromhex(pair[pin][name]) for pin in PINS]
            assert a[:32] == b[:32], 'luma changed between model pins'
            diff = [abs(x-y) for x, y in zip(a[32:], b[32:])]
            summary[arm][name] = [sum(x > 0 for x in diff), max(diff)]
            if arm == 'measured':
                assert bank.digest(a) == bank.EXPECTED_PIXELS[int(name == 'bank0')]
                assert any(diff), 'missing positive chroma control'
            else:
                assert a == b, 'order still matters after diagnostic isolation'
            measured = bytes.fromhex(arms['measured']['663416a2'][name])
            if arm == 'flat_c':
                assert a[:32] == measured[:32] and a[32:] != measured[32:]
            if arm == 'unity_y':
                assert a[:32] != measured[:32]
                assert a[32:] == bytes.fromhex(arms['measured']['2a29e303'][name])[32:]
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('old', 'new', 'master-170', 'master-162'):
        parser.add_argument('--'+name, type=Path)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    if not __debug__ or sys.byteorder != 'little':
        parser.error('use assertions and a little-endian host')
    expected = json.loads(TRACE.read_text())
    summary = compare(expected)
    if any((args.old, args.new, args.master_170, args.master_162)):
        if not (args.old and args.new and (args.master_170 or args.master_162)):
            parser.error('supply both source directories and at least one extracted master')
        with tempfile.TemporaryDirectory() as tmp:
            exes = {k: compile_model(d, k, Path(tmp)) for k, d in zip(PINS, (args.old, args.new))}
            for build, path in [('C1.70', args.master_170), ('C1.62', args.master_162)]:
                if path:
                    actual = capture(exes, build, path)
                    assert compare(actual) == summary and actual == expected, build
                    print(build, 'PASS: all model output bytes', file=sys.stderr)
    print(json.dumps(expected if args.json else summary, indent=2))


if __name__ == '__main__':
    main()
