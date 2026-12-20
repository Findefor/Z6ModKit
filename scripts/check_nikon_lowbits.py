"""One-bit changes before quantization, using the existing RGGB12 color chart."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from check_frontend_model_writer import MODEL
from check_tone_bank_pixels import BUILDS, digest, prepare
from color_bench import chart_registers, compile_probe, OLD, chart


def sample(frame):
    y, cb, cr = chart.split(frame, 'nv12')
    if not np.array_equal(y, y[::2, ::2].repeat(2, 0).repeat(2, 1)):
        raise ValueError('developer did not duplicate quad Y')
    return np.stack((y[::2, ::2], cb, cr), axis=2)


def populations(a, b):
    """Count distinct tested quads, not their identical vertical repetitions."""
    changed = a != b
    if not np.array_equal(changed, np.broadcast_to(changed[0], changed.shape)):
        raise ValueError('nonuniform response along repeated target rows')
    return dict(changed=changed[0].sum(axis=0).tolist(),
                identical=int((~changed[0].any(axis=1)).sum()), tested=len(a[0]))


def compare(before, after):
    return {'gradient': populations(before[140:220], after[140:220]),
            'colors': populations(before[300:380, ::80], after[300:380, ::80])}


def run(exe, image, build):
    if digest(image) != BUILDS[build][0]:
        raise ValueError('wrong stock master')
    registers = prepare(image, build)
    base = chart.chart(1)
    results = {}
    for name, index in [('ordinary', 0), ('reference', 3)]:
        def develop(rgb, padded=True):
            raw = chart.pack(rgb)
            if not np.array_equal(chart.unpack(raw), rgb):
                raise ValueError('RAW12 round-trip')
            regs = chart_registers(registers[index], 3024 if padded else chart.W)
            command = [exe, '--padded'] if padded else [exe]
            return subprocess.check_output(command, input=regs + raw)

        original = develop(base)
        if develop(base, False) != original:
            raise ValueError('pitch-only change affected active pixels')
        controls = {}
        for bit in (0, 1, 2, 3, 6):
            # One selected bit per photosite. XOR avoids carry and clipping.
            changed = base ^ (1 << bit)
            controls[str(bit)] = compare(sample(original), sample(develop(changed)))
        if not (0 < controls['0']['gradient']['identical'] < chart.W//2 and
                controls['6']['gradient']['identical'] < controls['0']['gradient']['identical']):
            raise ValueError('expected both collisions and a measurable low-bit response')
        results[name] = dict(raw_sha256=digest(chart.pack(base)), active_sha256=digest(original),
                             pitches=[1920, 3024], xor=controls)
    if results['ordinary']['active_sha256'] == results['reference']['active_sha256']:
        raise ValueError('table contrast lost')
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--master-170', type=Path)
    parser.add_argument('--master-162', type=Path)
    args = parser.parse_args()
    if not __debug__ or not (args.master_170 or args.master_162):
        parser.error('provide stock master and enable assertions')
    with TemporaryDirectory() as scratch:
        exe = compile_probe(MODEL, OLD, Path(scratch))
        print(json.dumps({build: run(exe, p.read_bytes(), build)
                          for build, p in [('C1.70', args.master_170), ('C1.62', args.master_162)]
                          if p}, sort_keys=True))


if __name__ == '__main__':
    main()
