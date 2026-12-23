"""Word-domain route test. Inputs never leave the offline analyst's machine."""
import argparse
import ctypes as ct
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from check_nikon_active import PROFILE_DRIVER, ROUTE
import check_nikon_live as ref
import check_nikon_precision10 as precision
import nikon_word_path as wp
from check_nikon_live import live, digest, require

DRIVER = '''
#include "nikon_live_planes.h"
''' + wp.DECL + wp.PLANAR + '''
static LiveRoute route;
static LiveBuffers x;

void setup(const void *p, size_t n) {
    LOK(n == sizeof(route));
    memcpy(&route, p, n);
}

void measure(const void *regs, const void *raw, unsigned wide, uint8_t *out) {
    word_quads = word_read_count = word_write_count = 0;
    word_sensor = wide;
    live_develop(&x, regs, raw);
    word_sensor = 0;
    /* Host-only counterfactual: remove exactly one live W8 bit. */
    if (wide == 2 || wide == 3) {
        for (size_t i = 0; i < sizeof(low8); i++) {
            low8[i] &= wide == 2 ? 2 : 1;
        }
    }
    word_path = wide != 0;
    word_base = route.slots[8];
    word_pitch = LP;
    word_y = route.slots[1];
    word_c = word_y + 0x1ffe00;
    live_scale(&x, &route);
    word_path = 0;
    memcpy(out, x.middle, sizeof(x.middle));
    out += sizeof(x.middle);
    memcpy(out, x.frame, sizeof(x.frame));
    out += sizeof(x.frame);
    if (wide) {
        word_planar(x.frame, (uint16_t *)out);
        memcpy(out+2*(LY+LC), low8, sizeof(low8));
    }
}
'''


def compile_route(model, iip, folder, tape):
    for name in ('mipu_model.h', 'mipu_regs.h'):
        require(digest((model/name).read_bytes()) == precision.raw_model.HEADERS[name], 'MIPU header')
        (folder/name).write_bytes((model/name).read_bytes())
    for name, sha in ref.IIP.items():
        data = (iip/name).read_bytes()
        require(digest(data) == sha, 'linked IIP pin')
        (folder/name).write_bytes(data)
    (folder/'iip_model.c').write_text(wp.widen_iip((iip/'iip_model.c').read_bytes()))
    (folder/'mipu_model.c').write_text(wp.widen_mipu((model/'mipu_model.c').read_bytes()))
    (folder/'driver.c').write_text(DRIVER+PROFILE_DRIVER)
    subprocess.run(['cc', '-shared', '-fPIC', '-std=c11', '-O2', '-I', folder, '-I', Path(__file__).parent,
                    '-o', folder/'word.so', folder/'driver.c', folder/'mipu_model.c', folder/'iip_model.c',
                    '-lm'], check=True)
    lib = ct.CDLL(str(folder/'word.so'))
    lib.setup.argtypes = [ct.c_void_p, ct.c_size_t]
    lib.measure.argtypes = [ct.c_void_p, ct.c_void_p, ct.c_uint, ct.c_void_p]
    lib.setup.restype = lib.measure.restype = None
    lib.setup(tape, len(tape))
    return lib


def run(lib, regs, raw, wide=True):
    require(len(regs) == 24576 and len(raw) == 3040*1138, 'extent')
    buf = ct.create_string_buffer(2*ref.MID+3*ref.NV12)
    lib.measure(regs, raw, int(wide), buf)
    a = buf.raw
    return (a[:ref.MID], a[ref.MID:ref.MID+ref.NV12],
            a[ref.MID+ref.NV12:-ref.MID], a[-ref.MID:])


def validate_words(high, planar):
    y, u, v = precision.samples(planar)
    a = np.frombuffer(high, np.uint8)
    require(np.array_equal(a[:2073600], y >> 2) and np.array_equal(a[2073600::2], u >> 2)
            and np.array_equal(a[2073601::2], v >> 2), 'W1 high bits differ')
    return [int(np.bitwise_or.reduce(1 << (p & 3))) for p in (y, u, v)]


def reference_words(pre, original):
    """The separate pre-clamp tap is float32 in byte-code units (#77)."""
    codes = (pre.reshape(565, 1007, 3) - [0, 128, 128]) * (1023 / 255) + [0, 512, 512]
    y = codes[:, :, 0].repeat(2, axis=0).repeat(2, axis=1)
    target = np.concatenate((y.ravel(), codes[:, :, 1:].ravel()))
    lo = np.floor(np.clip(target - .0001, 0, 1023) + .5)
    hi = np.floor(np.clip(target + .0001, 0, 1023) + .5)
    require(np.all((lo <= original) & (original <= hi)), 'W8 mismatch outside quantizer ties')
    return int(np.count_nonzero(lo != hi))


def ablate(word, regs, raw, high, low, planar):
    results = []
    for bit in (0, 1):
        kept, _, changed, masked = run(word, regs, raw, bit+2)
        require(kept == high and np.array_equal(np.frombuffer(masked, np.uint8),
                np.frombuffer(low, np.uint8) & (3 ^ (1 << bit))), 'W8 mask or high eight changed')
        affected = [int(np.count_nonzero(a != b)) for a, b in
                    zip(precision.samples(planar), precision.samples(changed))]
        require(all(affected), 'W8 suffix did not affect all three components')
        results.append(affected)
    return results


def compare(model, iip, regs, tape):
    with TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for sub in ('byte', 'word', 'box'):
            (tmp/sub).mkdir()
        _, byte = ref.compile_model(model, iip, tmp/'byte', tape)
        word = compile_route(model, iip, tmp/'word', tape)
        box = precision.compile_library(model, tmp/'box')
        _, tap = precision.raw_model.compile_replays(model, tmp)
        result = []
        charts = []
        for source in precision.stimuli():
            raw = precision.raw_model.pack_raw12(source)
            control = ct.create_string_buffer(ref.MID+ref.NV12)
            byte.frame(regs, raw, control)
            mid, frame, _, _ = run(word, regs, raw, False)
            require(mid+frame == control.raw, '8-bit control changed')
            fixed, w8 = precision.develop(box, regs, raw)
            require(mid == w8, 'ordinary developer mismatch')
            high, upper, planar, low = run(word, regs, raw)
            require(max(low) <= 3 and validate_words(upper, planar) == [15]*3, 'missing suffix')
            # Compare the wide MIPU source to #100 using an independent
            # vector implementation of its *old* scaler, not the routed IIP.
            original = (np.frombuffer(high, np.uint8).astype(np.uint16) << 2) | np.frombuffer(low, np.uint8)
            byte_tap, floats = precision.raw_model.replay(tap, regs, raw, 3024, tapped=True)
            require(byte_tap == mid, 'independent pre-clamp tap changed ordinary bytes')
            ties = reference_words(floats, original)
            removed = ablate(word, regs, raw, high, low, planar)
            y = original[:ref.Y].reshape(1130, 2014)
            c = original[ref.Y:].reshape(565, 1007, 2)
            reduced = [precision.box_plane(a, w, h).ravel() for a, w, h in
                       ((y, 1920, 1080), (c[:, :, 0], 960, 540), (c[:, :, 1], 960, 540))]
            require(all(np.array_equal(a, b) for a, b in zip(reduced, precision.samples(fixed))), 'W8 words')
            delta = [np.abs(a.astype(np.int32)-b) for a, b in zip(precision.samples(planar), reduced)]
            charts.append((planar, [np.frombuffer(frame, np.uint8)[s] for s in
                                   (slice(None, 2073600), slice(2073600, None, 2), slice(2073601, None, 2))]))
            require(all(np.any(d) for d in delta), 'route indistinguishable from box')
            result.append(dict(ties=ties, ablation=removed, route=digest(planar), box=digest(fixed),
                               changed=[int(np.count_nonzero(d)) for d in delta],
                               mean_abs=[float(d.mean()) for d in delta]))
        edge = precision.low_bit_witness(charts[1][0], charts[2][0], charts[1][1], charts[2][1])
        return dict(arms=result, low_bits=edge)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('control', type=Path, help='verified live #100 300-picture directory')
    p.add_argument('--iip', type=Path, required=True)
    p.add_argument('--model', type=Path, required=True)
    args = p.parse_args()
    cfg, folder, lines = ref.fidelity.envelope(args.control/'replay', args.control.with_suffix('.log'))
    tape = (args.control/'live-route.bin').read_bytes()
    regs = (args.control/'regs-55.bin').read_bytes()
    require(digest(tape) == ROUTE[cfg['build']] and cfg['binary'] == ref.EXPECTED, 'wrong reference')
    with (folder/'flash.img').open('rb') as f:
        f.seek(0x20000)
        live.rom_match(f.read(), cfg['build'], 'nlog', regs)
    require([s.split()[12] for s in lines if s.startswith('VF ') and ' job 55 ' in s] == [digest(regs)],
            'unbound FE55')
    print(json.dumps(compare(args.model, args.iip, regs, tape), indent=2))
