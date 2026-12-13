"""Measure two firmware RGB banks at the published MIPU model's plane writes."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from unicorn import UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_PC

from analyze_frame_producer import ARG, BUILDS, C162_PACKAGE, OBJ, PATH, Trace, load_master
from fw_inspect import BASE, ROOT

MODEL = ROOT / 'work/vendor/qemu-expeed-tone'
MIPU = 0x20380000
RGB = (0x3900, 0x3aa0, 0x3c40, 0x3de0, 0x3f80, 0x4120)
Y_GAINS = (0x5134, 0x533c, 0x5544, 0x574c)
# Per-build runtime addresses observed at the first table fetch / upload in the
# card-tone replay. The ordinary pair is reused by each channel; the log set
# holds six consecutive 205-halfword arrays in R0/R1/G0/G1/B0/B1 order.
SITES = {
    # RGB chooser, store PC, ordinary RGB, diagnostic RGB, ordinary gain sources
    'C1.70': (0x1036dd70, 0x1036ebd2, 0x11ad965a, 0x11c164ae,
              (0x11b114b6, 0x11b116b8, 0x11b10eb0, 0x11b110b2)),
    'C1.62': (0x1036d574, 0x1036e3d6, 0x11ac0cca, 0x11bfdb1e,
              (0x11af8b26, 0x11af8d28, 0x11af8520, 0x11af8722)),
}
ORDINARY = 'a13ed8a0dadb6171c10d5091f114c318798dfb4113ac73c9f2899d433596d4f1'
LOG_RB = 'a0669ddf26b38d8ae8a9f62b6232c3a8dc340b7065def3f06e4cd72ffe2527f4'
LOG_G = 'f4b6b070c2a200b931de7f883f2513a236f6e557427a56c4b610a9046ed9bd57'
GAIN_HASHES = ('611b425c7e04eea3ec21208d9856c785cd895d19c0c26ed84a50619065067ebd',
               'be9492a4489d3341ae3e9d0bcbeea3109959041e73ca4379296e2821493e8e48',
               '793afe81ff512fb88a27ae4f514e4839a35c54b086cd7aee85052ccaef52de63',
               '793afe81ff512fb88a27ae4f514e4839a35c54b086cd7aee85052ccaef52de63')
EXPECTED_PIXELS = ('08f1f29185c069a1af4aa90188d7ad072ba4457e736f779b619acdd6c7fdd4a8',
                   '804955abca4236a97d6d858c7e036f1c39c52da456b4daaa25fee494b3665925')
CASES = [('ordinary', ()), ('bank0', (0,)), ('bank1', (1,)), ('both', (0, 1)), ('restore', ())]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def packed_target():
    # Eight 2x2 Bayer quads: four neutral patches, then four colored patches.
    patches = [(8, 8, 8), (128, 128, 128), (1024, 1024, 1024), (4000, 4000, 4000),
               (1700, 300, 64), (120, 1100, 240), (60, 300, 2100), (600, 900, 400)]
    raw = bytearray()
    for start in (0, 4):
        for parity in (0, 1):
            for r, g, b in patches[start:start + 4]:
                left, right = (r, g) if parity == 0 else (g, b)
                raw.extend((left | (right << 12)).to_bytes(3, 'little'))
            raw.extend(bytes(4))  # pitch 16, active RAW row 12 bytes
    return bytes(raw)


def prepare(image, build):
    chooser, store_pc, ordinary, diagnostic, gains = SITES[build]
    trace = Trace(image, BUILDS[build][1])
    trace.cpu.mem_map(MIPU, 0x6000)
    # Geometry, identity RGGB gains and zero offsets are bench inputs.
    fields = {0x48: 8 << 16 | 4, 0x300: 2, 0x30c: 16, 0x310: 0x1000,
              0x400: 4, 0x40c: 8 << 16, 0x488: 0x2000, 0x498: 0x3000, 0x4c8: 8,
              0x708: 0x01000100, 0x70c: 0x01000100,
              # Ordinary card capture: primary matrix, RGB-to-YCC and blend weights.
              0xb00: 1024, 0xb08: 1024, 0xb10: 1024, 0xb64: 0xc8, 0xb68: 0x01390fff,
              0xb6c: 0x0fc30ded, 0xb70: 0x025001f2, 0xb74: 0x0e0c0002, 0xbac: 256}
    for reg, value in fields.items():
        trace.put(MIPU + reg, 'I', value)
    for reg, addr, expected in zip(Y_GAINS, gains, GAIN_HASHES):
        start = addr - BASE
        payload = image[start:start + 514] + bytes(2)
        assert digest(payload) == expected, (build, hex(addr))
        trace.cpu.mem_write(MIPU + reg, payload)

    images = []
    writes = []

    def store(cpu, access, addr, size, value, unused):
        assert cpu.reg_read(UC_ARM_REG_PC) == store_pc and size == 4
        writes.append(addr)

    trace.cpu.hook_add(UC_HOOK_MEM_WRITE, store, begin=MIPU, end=MIPU + 0x5fff)
    for name, banks in CASES:
        for index, reg in enumerate(RGB):
            channel, bank = divmod(index, 2)
            if bank in banks:
                addr = diagnostic + 410 * index
                expected = LOG_G if channel == 1 else LOG_RB
            else:
                addr = ordinary + 410 * bank
                expected = ORDINARY
            start = addr - BASE
            payload = image[start:start + 410] + bytes(2)
            assert digest(payload) == expected, (build, name, hex(addr))
            trace.cpu.mem_write(ARG, payload)
            writes.clear()
            trace.run(chooser, OBJ, bank, channel, ARG)
            assert writes == list(range(MIPU + reg, MIPU + reg + 412, 4))
            assert trace.cpu.mem_read(MIPU + reg, 412) == payload
        images.append(bytes(trace.cpu.mem_read(MIPU, 0x6000)))
    for (name, banks), regs in zip(CASES, images):
        changed = {i for i, (a, b) in enumerate(zip(images[0], regs)) if a != b}
        allowed = {i for index, reg in enumerate(RGB) if index % 2 in banks
                   for i in range(reg, reg + 410)}
        assert changed <= allowed and len(changed) == 1225 * len(banks), (build, name)
    return images


def check_run(exe, image, build):
    inputs = prepare(image, build)
    run = subprocess.run([exe], input=packed_target() + b''.join(inputs), stdout=subprocess.PIPE,
                         check=True)
    pixels = run.stdout
    assert len(pixels) == 48 * len(CASES)
    frames = [pixels[i:i+48] for i in range(0, len(pixels), 48)]
    ordinary, first, second, both, restore = frames
    assert ordinary == second == restore and first == both
    assert ordinary[:32] != first[:32] and ordinary[32:] != first[32:]
    assert (digest(ordinary), digest(first)) == EXPECTED_PIXELS, build
    print(build, 'PASS', 'master', digest(image))
    for (name, _), frame in zip(CASES, frames):
        changed = [a != b for a, b in zip(ordinary, frame)]
        print(f'  {name:8} {digest(frame)}  Y {sum(changed[:32])}/32  C {sum(changed[32:])}/16')
    print('  ordinary Y/C', ordinary[:32].hex(), ordinary[32:].hex())
    print('  bank0    Y/C', first[:32].hex(), first[32:].hex())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-162', type=Path, default=C162_PACKAGE)
    parser.add_argument('--master-170', type=Path, default=PATH)
    parser.add_argument('--build', choices=SITES)
    parser.add_argument('--model-dir', type=Path, default=MODEL)
    args = parser.parse_args()
    if not __debug__ or sys.byteorder != 'little':
        parser.error('Use Python without -O on a little-endian host.')
    registry = json.loads((ROOT / 'work/vendor/sources.json').read_text())
    hashes = {Path(row['path']).name: row['sha256'] for row in registry
              if Path(row['path']).parent == MODEL.relative_to(ROOT)}
    for name in ('mipu_model.c', 'mipu_model.h', 'mipu_regs.h'):
        path = args.model_dir / name
        if not path.is_file() or digest(path.read_bytes()) != hashes[name]:
            parser.error(f'Missing or mismatched pinned source: {path}')
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / 'probe'
        subprocess.run(['cc', '-std=c11', '-O2', '-I', args.model_dir, '-o', exe,
                        ROOT / 'scripts/tone_bank_probe.c', args.model_dir / 'mipu_model.c', '-lm'],
                       check=True)
        for build, path in [('C1.70', args.master_170), ('C1.62', args.source_162)]:
            if args.build in (None, build):
                check_run(exe, load_master(path, build), build)


if __name__ == '__main__':
    main()
