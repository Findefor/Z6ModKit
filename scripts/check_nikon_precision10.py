"""Compile and prove an offline pre-clamp RAW12 → software IIP → 10-bit AVC path."""

import argparse
import ctypes as ct
import errno
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

import check_avc_sample_depth as avc
import check_nikon_color_fidelity as color
import check_nikon_raw_precision as raw_model
from check_nikon_cold import require
from check_nikon_fidelity import envelope
from check_nikon_live_color import EXPECTED, FE, rom_match
from research_graph import Graph, ROOT


OUT_W, OUT_H = 1920, 1080
SAMPLES = (OUT_W * OUT_H, OUT_W * OUT_H // 4, OUT_W * OUT_H // 4)
SIZES = tuple(n * 2 for n in SAMPLES)
FRAME_BYTES = sum(SIZES)
PLANES = ('Y', 'Cb', 'Cr')
FFMPEG = avc.FFMPEG
PRIVATE_SYMBOLS = ('mipu_job_from_regs', 'mipu_dpcm6_decode', 'mipu_dpcm6_encode',
                   'mipu_model_develop', 'mipu_model_raw_out')


def digest(data):
    return sha256(data).hexdigest()


def generate(model, output):
    """Use a private translation unit; its upstream symbols cannot collide with QEMU's."""
    pins = {**raw_model.HEADERS, 'mipu_model.c': raw_model.PINS[raw_model.OLD]}
    for name, expected in pins.items():
        require(digest((model/name).read_bytes()) == expected, f'changed pinned model file: {name}')
    text = (model/'mipu_model.c').read_text()
    function = ('static void precision10_tap(void *, uint32_t, uint32_t, float, float, float);\n')
    text = raw_model.checked_replace(text, '#include "mipu_model.h"',
                                     '#include "mipu_model.h"\n' + function)
    site = raw_model.CLAMP_SITE
    text = raw_model.checked_replace(text, site,
        '            precision10_tap(mem.opaque, qx, qy, y, cb, cr);\n' + site)
    definitions = ''.join(f'#define {name} nikon_precision10_private_{name}\n' for name in PRIVATE_SYMBOLS)
    # The GPL upstream source is only emitted locally, with its notice intact.
    output.write_text(definitions + text + '\n#include "nikon_precision10.c"\n')


def compile_library(model, folder):
    source, library = (folder/name for name in ('develop10.c', 'develop10.so'))
    generate(model, source)
    subprocess.run(['cc', '-std=c11', '-O2', '-fPIC', '-shared', '-I', model,
                    '-I', Path(__file__).resolve().parent, source, '-lm', '-o', library], check=True)
    dll = ct.CDLL(str(library), use_errno=True)
    api = dll.nikon_develop10_observe
    api.argtypes = [ct.c_void_p] * 4
    api.restype = ct.c_int
    dll.develop10.argtypes = [ct.c_void_p] * 3
    dll.develop10.restype = None
    return dll


def develop(dll, regs, raw):
    require(len(regs) == color.COLD_REGS and len(raw) == color.COLD_RAW, 'wrong register or RAW extent')
    out = ct.create_string_buffer(FRAME_BYTES)
    ref = ct.create_string_buffer(color.COLD_FRAME)
    rc = dll.nikon_develop10_observe(regs, raw, out, ref)
    require(rc == 0, f'10-bit developer rejected the input (errno {rc})')
    samples(out.raw)
    return out.raw, ref.raw


def load_fixture(directory, build):
    path = directory.with_suffix('.log')
    cfg, folder, lines = envelope(directory/'replay', path)
    require(cfg['build'] == build and cfg['binary'] == EXPECTED and cfg['schedule'] == 'live_color'
            and cfg['end_at'] == 36 and not cfg['quit_resets'], 'not the original #96 source')
    regs, raw, standard8, fixture = color.cold_fixture(directory/f'develop-{FE}.bin', lines)
    with (folder/'flash.img').open('rb') as flash:
        flash.seek(0x20000)
        size = Graph(ROOT).nodes['claim.nikon-ddc']['runs'][build]['size']
        rom = flash.read(size)
    require(digest(rom) == cfg['master'], 'wrong embedded master')
    rom_match(rom, build, 'nlog', regs)
    return regs, raw, standard8, dict(log=digest(path.read_bytes()), master=cfg['master'], **fixture)


def stimuli():
    """Neutral ramp, a six-column/four-row color chart, and an isolated RAW bit-0 arm."""
    y, x = np.indices((raw_model.RAW_HEIGHT, raw_model.RAW_WIDTH), dtype=np.int32)
    qx, qy = x // 2, y // 2
    ramp = ((4096 * qx // (raw_model.RAW_WIDTH//2) + qy % 4) % 4096).astype(np.uint16)
    # R / Gr / Gb / B are placed at the exact RGGB sites. This is a
    # synthetic patch chart, not colorimetric reference data.
    palette = np.asarray([[272, 915, 1700, 2284, 2883, 3808],
                          [3721, 2029, 1853, 907, 467, 3072],
                          [2219, 412, 2789, 3271, 1504, 950],
                          [1531, 2242, 641, 1940, 3379, 1237]], dtype=np.int32)
    r = qy * 4 // (raw_model.RAW_HEIGHT//2)
    c = qx * 6 // (raw_model.RAW_WIDTH//2)
    b = palette[r, c]
    bright = ((qx % 128) - 64) * 2 + qy % 4
    green = (b + 1856) // 2
    blue = palette[r, (c+2) % 6]
    chart = np.clip(np.where(y % 2 == 0, np.where(x % 2 == 0, b, green),
                            np.where(x % 2 == 0, green, blue)) + bright, 0, 4095).astype(np.uint16)
    return ramp, chart, chart ^ np.uint16(1)


def samples(frame):
    require(len(frame) == FRAME_BYTES, 'wrong 10-bit frame size')
    values = np.frombuffer(frame, '<u2')
    require(not np.any(values > 1023), 'nonzero upper six bits')
    return np.split(values, np.cumsum(SAMPLES[:-1]))


def box_plane(plane, dw, dh):
    """Independent vector form of the integer box stage."""
    sh, sw = plane.shape
    x = (np.arange(dw+1, dtype=np.int64)*sw + dw-1)//dw
    y = np.arange(dh+1, dtype=np.int64)*sh//dh
    sums = np.add.reduceat(np.add.reduceat(plane, x[:-1], axis=1, dtype=np.uint32),
                           y[:-1], axis=0, dtype=np.uint32)
    count = np.diff(y)[:, None] * np.diff(x)[None, :]
    return ((sums + count//2)//count).astype(np.uint16)


def byte_control(ref):
    require(len(ref) == color.COLD_FRAME, 'wrong byte W8 output size')
    y = np.frombuffer(ref, np.uint8, count=color.COLD_Y).reshape(raw_model.H, raw_model.W)
    uv = np.frombuffer(ref, np.uint8, offset=color.COLD_Y).reshape(raw_model.H//2, raw_model.W)
    return (box_plane(y, OUT_W, OUT_H).ravel(),
            box_plane(uv[:, ::2], OUT_W//2, OUT_H//2).ravel(),
            box_plane(uv[:, 1::2], OUT_W//2, OUT_H//2).ravel())


def reference_box(preclamp, shift):
    codes = (preclamp - [0, 128, 128]) * (1023 / 255) + [0, 512, 512]
    q = np.floor(np.clip(codes + shift, 0, 1023) + .5).astype(np.uint16)
    q = q.reshape(raw_model.H//2, raw_model.W//2, 3)
    y = q[:, :, 0].repeat(2, axis=0).repeat(2, axis=1)
    return (box_plane(y, OUT_W, OUT_H).ravel(),
            box_plane(q[:, :, 1], OUT_W//2, OUT_H//2).ravel(),
            box_plane(q[:, :, 2], OUT_W//2, OUT_H//2).ravel())


def reference_check(tap, regs, raw, output10, w8):
    """Use #77's separate tap and box math; relax only float half-code ties."""
    reference8, pre = raw_model.replay(tap, regs, raw, 3024, tapped=True)
    require(reference8 == w8 and np.isfinite(pre).all(), 'different 8-bit develop or invalid float tap')
    actual = samples(output10)
    midpoint = reference_box(pre, 0)
    # #77's tap scales/adds the 8-bit code in float32. An earlier C tap
    # can differ at a half-code; bound that uncertainty before the box.
    lower = reference_box(pre, -0.0001)
    upper = reference_box(pre, +0.0001)
    require(all(np.all((lo <= a) & (a <= hi)) for lo, a, hi in zip(lower, actual, upper)),
            '10-bit output differs from independent quantizer and box model beyond rounding ties')
    return {name: int(np.count_nonzero(a != b)) for name, a, b in zip(PLANES, actual, midpoint)}


def low_bit_witness(a10, b10, a8, b8):
    report = {}
    for name, a, b, qa, qb in zip(PLANES, samples(a10), samples(b10), a8, b8):
        same = (qa == qb) & ((a >> 2) == (b >> 2))
        diff = a ^ b
        report[name] = dict(changed_low0=int(np.count_nonzero(same & ((diff & 1) != 0))),
                            changed_low1=int(np.count_nonzero(same & ((diff & 2) != 0))),
                            equal_stock8=int(np.count_nonzero(qa == qb)))
        require(report[name]['changed_low0'] and report[name]['changed_low1'],
                f'no RAW bit-0 pair with unchanged upper eight and changed suffix: {name}')
    return report


def describe(frame):
    return {name: dict(sha256=digest(plane.tobytes()), minimum=int(plane.min()), maximum=int(plane.max()),
                       low2=np.bincount(plane & 3, minlength=4).tolist(), codes=int(np.unique(plane).size))
            for name, plane in zip(PLANES, samples(frame))}


def compare(decoded, expected):
    require(len(decoded) == len(expected)*FRAME_BYTES, 'wrong 10-bit decoded byte count')
    for i, original in enumerate(expected):
        decoded_frame = decoded[i*FRAME_BYTES:(i+1)*FRAME_BYTES]
        if decoded_frame != original:
            counts = {name: int(np.count_nonzero(a != b))
                      for name, a, b in zip(PLANES, samples(decoded_frame), samples(original))}
            raise ValueError(f'frame {i}: decoded sample mismatch {counts}')


def check_abi(dll, regs, raw, expected):
    out = ct.create_string_buffer(FRAME_BYTES)
    dll.develop10(regs, raw, out)
    require(not ct.get_errno() and out.raw == expected, 'public C ABI differs from observed output')
    dll.develop10(bytes(color.COLD_REGS), raw, out)
    require(ct.get_errno() == errno.EINVAL and out.raw == expected,
            'invalid geometry produced output or did not signal an error')


def roundtrip(frames):
    fmt = 'yuv420p10le'
    data = b''.join(frames)
    for f in frames:
        samples(f)
    stream = avc.require_success(avc.run((*FFMPEG, '-f', 'rawvideo', '-pixel_format', fmt,
        '-video_size', f'{OUT_W}x{OUT_H}', '-framerate', '30000/1001', '-i', 'pipe:0',
        '-c:v', 'libx264', '-threads', '1', '-preset', 'veryfast', '-qp', '0', '-g', '1',
        '-pix_fmt', '+'+fmt, '-f', 'h264', 'pipe:1'), data), '10-bit libx264 encode')
    sps = avc.sps_format(stream)
    require((sps['luma_bits'], sps['chroma_bits']) == (10, 10), 'wrong SPS depth')
    probe = avc.require_success(avc.run(('ffprobe', '-v', 'error', '-f', 'h264',
        '-show_entries', 'stream=width,height,pix_fmt', '-of', 'json', 'pipe:0'), stream), 'ffprobe')
    require(json.loads(probe)['streams'] == [dict(width=OUT_W, height=OUT_H, pix_fmt=fmt)],
            'decoder did not expose native FHD 10-bit pixels')
    decoded = avc.require_success(avc.run((*FFMPEG, '-f', 'h264', '-i', 'pipe:0', '-pix_fmt', '+'+fmt,
                                         '-f', 'rawvideo', 'pipe:1'), stream), '10-bit decode')
    compare(decoded, frames)
    return dict(sps=sps, decoder_format=fmt, frames=len(frames), sha256=digest(stream),
                samples_per_plane=dict(zip(PLANES, (n*len(frames) for n in SAMPLES))))


def audit(model, capture, build, output):
    regs, raw, expected, fixture = load_fixture(capture, build)
    with TemporaryDirectory() as scratch:
        scratch = Path(scratch)
        dll = compile_library(model, scratch)
        _, tap = raw_model.compile_replays(model, scratch)
        measured10, observed8 = develop(dll, regs, raw)
        require(observed8 == expected, 'added tap changed the original FE55 byte develop')
        check_abi(dll, regs, raw, measured10)
        measured = dict(frame_sha256=digest(measured10), planes=describe(measured10),
                        predictor_ties=reference_check(tap, regs, raw, measured10, observed8),
                        codec=roundtrip([measured10]))
        frames, controls, packed_sha, ties = [], [], [], []
        for chart in stimuli():
            packed = raw_model.pack_raw12(chart)
            require(np.array_equal(raw_model.unpack_raw12(packed), chart), 'invalid RAW12 chart packing')
            frame, baseline = develop(dll, regs, packed)
            frames.append(frame)
            controls.append(byte_control(baseline))
            packed_sha.append(digest(packed))
            ties.append(reference_check(tap, regs, packed, frame, baseline))
        require(len(set(frames)) == 3, 'expected three distinct synthetic input frames')
        witness = low_bit_witness(*frames[1:], *controls[1:])
        words = describe(frames[1])
        require(all(all(plane['low2']) for plane in words.values()), 'base color chart lacks a low-bit code')
        promoted = tuple((plane << 2).astype('<u2') for plane in controls[1])
        promoted_frame = b''.join(plane.tobytes() for plane in promoted)
        require(all(not np.any(plane & 3) for plane in promoted) and promoted_frame != frames[1],
                'byte promotion control did not collapse')
        codec = roundtrip(frames)
        promoted_codec = roundtrip([promoted_frame])
    report = dict(build=build, fixture=fixture, measured_fe55=measured, codec=codec,
                  synthetic_sha256=[digest(f) for f in frames], synthetic_planes=[describe(f) for f in frames],
                  raw_sha256=packed_sha, raw_bit0_effect=witness, synthetic_predictor_ties=ties,
                  byte_promotion=dict(codec=promoted_codec, low2_zero=True, matches_preclamp=False))
    if output:
        output.mkdir(parents=True, exist_ok=True)
        for index, frame in enumerate(frames):
            path = output/f'frame-{index}.yuv'
            if path.exists():
                require(path.read_bytes() == frame, f'will not overwrite a different {path.name}')
            else:
                path.write_bytes(frame)
            require(digest(path.read_bytes()) == report['synthetic_sha256'][index], 'file readback differs')
        manifest = ''.join(f'{h}  frame-{i}.yuv\n' for i, h in enumerate(report['synthetic_sha256']))
        (output/'SHA256SUMS').write_text(manifest)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode', required=True)
    emit = modes.add_parser('emit-c', help='generate a private standalone C translation unit')
    emit.add_argument('model', type=Path)
    emit.add_argument('output', type=Path)
    run = modes.add_parser('audit', help='verify FE55, inspect SPS and round-trip three synthetic frames')
    run.add_argument('model', type=Path)
    run.add_argument('capture', type=Path)
    run.add_argument('--build', choices=('C1.70', 'C1.62'), required=True)
    run.add_argument('--output-dir', type=Path)
    a = parser.parse_args()
    try:
        if a.mode == 'emit-c':
            generate(a.model, a.output)
        else:
            print(json.dumps(audit(a.model, a.capture, a.build, a.output_dir), indent=2, sort_keys=True))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
