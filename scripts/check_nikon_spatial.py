"""Compare standalone host RAW12 spatial reconstruction; no guest or camera access."""

import argparse
import ctypes as ct
import json
from pathlib import Path
import struct
import subprocess
import zlib

import numpy as np

import check_nikon_precision10 as precision
from check_nikon_cold import require
from check_nikon_raw_precision import H, W, RAW_HEIGHT, RAW_WIDTH, pack_raw12, unpack_raw12


SITES = ((0, 0), (0, 1), (1, 0), (1, 1))
METHODS = ('quad', 'bilinear', 'edge')
SYNTHETIC_METHODS = METHODS + ('site-luma',)
PINNED_DEVELOP10 = 'c03a7ecbf03b88dfc1cdc4cc6e6209242efd305fe23d658acc6cd9ad928f5e8e'
FE55_PINS = {'C1.70': 'da0a449e0e72ebb0f6417a1c934c3e821fcaa4ba2ff7281e4d03b3f24fab3c9e',
             'C1.62': '20b914c41e453a30a5c7c078be16f4f928efb268922991a2ce3099a060bbc438'}


def between(source, first, last):
    """Extract exact pinned statements, failing if either anchor moves or repeats."""
    require(source.count(first) == source.count(last) == 1, 'ambiguous spatial color anchors')
    start = source.index(first)
    return source[start:source.index(last, start)]


def library(model, folder, archive=None):
    """Keep the original tap ABI and share its point color arithmetic, not its spatial rule."""
    original = folder/'original-develop10.c'
    precision.generate(model, original)
    source = original.read_text()
    require(precision.digest(original.read_bytes()) == PINNED_DEVELOP10, 'changed precision10 source')
    if archive is not None:
        require(original.read_bytes() == archive.read_bytes(), 'not the original Live27 develop10.c')
    setup = between(source, '    const float tone_offset = j->tone_offset;',
                    '    for (uint32_t qy = 0; qy < qh; qy++) {')
    pixel = between(source, '            float g[3];', '            precision10_tap(mem.opaque, qx, qy, y, cb, cr);')
    setup = setup.replace('    uint32_t knot[MIPU_TONE_N];',
                          '    if (!tone_lin) { return ENOMEM; }\n    uint32_t knot[MIPU_TONE_N];')
    pixel = '\n'.join(line[4:] for line in pixel.splitlines())
    translation = folder/'spatial-develop.c'
    translation.write_text(source + '''
static int spatial_color(const MipuJob *j, size_t count, const float *rgb, uint16_t *ycc10, uint8_t *ycc8)
{
''' + setup + '''    for (size_t i = 0; i < count; i++, rgb += 3, ycc10 += 3) {
        const float *lin = rgb;
''' + pixel + '''
        if (!isfinite(y) || !isfinite(cb) || !isfinite(cr)) {
            free(tone_lin);
            return EINVAL;
        }
        ycc10[0] = code10(1023.0f * y);
        ycc10[1] = code10(512.0f + 1023.0f * cb);
        ycc10[2] = code10(512.0f + 1023.0f * cr);
        if (ycc8) {
            *ycc8++ = clamp8(255.0f * y);
            *ycc8++ = clamp8(128.0f + 255.0f * cb);
            *ycc8++ = clamp8(128.0f + 255.0f * cr);
        }
    }
    free(tone_lin);
    return 0;
}
#include "nikon_spatial.c"
''')
    executable = folder/'spatial-model.so'
    subprocess.run(['cc', '-std=c11', '-O2', '-fPIC', '-shared', '-I', model,
                    '-I', Path(__file__).resolve().parent, translation, '-lm', '-o', executable], check=True)
    dll = ct.CDLL(str(executable))
    for name, (arguments, result) in {
        'nikon_develop10_observe': ([ct.c_void_p] * 4, ct.c_int),
        'spatial_render': ([ct.c_void_p, ct.c_size_t] + [ct.c_void_p] * 3, ct.c_int),
        'spatial_neutral_regs': ([ct.c_void_p], None),
        'spatial_cfa': ([ct.c_void_p] * 2, None),
    }.items():
        fn = getattr(dll, name)
        fn.argtypes, fn.restype = arguments, result
    return dll


def render(dll, registers, rgb, byte_reference=False):
    rgb = np.ascontiguousarray(rgb, dtype=np.float32)
    words = np.empty(rgb.shape, dtype=np.uint16)
    bytes_ = np.empty(rgb.shape, dtype=np.uint8) if byte_reference else None
    result = dll.spatial_render(registers, rgb.size // 3, rgb.ctypes.data, words.ctypes.data,
                                bytes_.ctypes.data if byte_reference else None)
    require(result == 0, f'point color evaluation failed ({result})')
    return words, bytes_


def cfa_matrix(dll, registers):
    adjust = np.empty((3, 4), dtype=np.int32)
    dll.spatial_cfa(registers, adjust.ctypes.data)
    return adjust


def calibrated(dll, registers, raw):
    """Crop at the pinned even origin and apply the original R/Gr/Gb/B site units."""
    sites = unpack_raw12(raw)[4:4+H, 4:4+W].astype(np.float32) * 4
    gain, pre, post = cfa_matrix(dll, registers)
    for (y, x), g, b, d in zip(SITES, gain, pre, post):
        site = sites[y::2, x::2]
        site[:] = np.maximum((site + b) * (float(g) / 256) + d, 0)
    return sites


def quad_rgb(sites):
    r, gr, gb, b = [sites[y::2, x::2] for y, x in SITES]
    return np.stack((r, (gr + gb) * .5, b), axis=-1)


def shifted(image):
    """One-pixel neighbors with reflected boundaries, preserving CFA parity."""
    u = np.pad(image, 1, mode='reflect')
    return u[:-2, 1:-1], u[2:, 1:-1], u[1:-1, :-2], u[1:-1, 2:]


def interpolate_primary(samples, site, green=None):
    """Bilinear primary samples, optionally interpolating R−G or B−G instead."""
    plane = samples if green is None else samples - green
    y, x = site
    other_y, other_x = 1-y, 1-x
    n, s, w, e = shifted(plane)
    u = np.pad(plane, 1, mode='reflect')
    result = plane.copy()
    result[y::2, other_x::2] = ((w + e) * .5)[y::2, other_x::2]
    result[other_y::2, x::2] = ((n + s) * .5)[other_y::2, x::2]
    diagonal = (u[:-2, :-2] + u[:-2, 2:] + u[2:, :-2] + u[2:, 2:]) * .25
    result[other_y::2, other_x::2] = diagonal[other_y::2, other_x::2]
    if green is not None:
        result += green
        result[y::2, x::2] = samples[y::2, x::2]
    return result


def demosaic(sites, edge=False):
    n, s, w, e = shifted(sites)
    horizontal, vertical = (w + e) * .5, (n + s) * .5
    green = (horizontal + vertical) * .5
    if edge:
        # Estimate G at R/B along the smoother direction. The two-pixel term
        # uses the same primary as the center and supplies a curvature correction.
        u = np.pad(sites, 2, mode='reflect')
        x_curv = 2 * sites - u[2:-2, :-4] - u[2:-2, 4:]
        y_curv = 2 * sites - u[:-4, 2:-2] - u[4:, 2:-2]
        dx = np.abs(w-e) + np.abs(x_curv)
        dy = np.abs(n-s) + np.abs(y_curv)
        horizontal += x_curv * .25
        vertical += y_curv * .25
        green = np.where(dx < dy, horizontal, np.where(dy < dx, vertical, (horizontal + vertical) * .5))
        np.maximum(green, 0, out=green)
    green[::2, 1::2] = sites[::2, 1::2]
    green[1::2, ::2] = sites[1::2, ::2]
    color_difference = green if edge else None
    r, b = [interpolate_primary(sites, site, color_difference) for site in ((0, 0), (1, 1))]
    return np.maximum(np.stack((r, green, b), axis=-1), 0)


def repeat_quad(plane):
    return plane.repeat(2, axis=0).repeat(2, axis=1)


def to_middle10(values, quad=False):
    """Chroma low-pass/decimation at the same centered 2×2 siting as baseline."""
    if quad:
        return repeat_quad(values[..., 0]), values[..., 1], values[..., 2]
    uv = values[..., 1:].astype(np.uint32)
    uv = (uv[::2, ::2] + uv[::2, 1::2] + uv[1::2, ::2] + uv[1::2, 1::2] + 2) // 4
    return values[..., 0], uv[..., 0], uv[..., 1]


def scale10(middle):
    return tuple(precision.box_plane(plane, dw, dh) for plane, dw, dh in zip(
        middle, (1920, 960, 960), (1080, 540, 540)))


def original(dll, registers, raw, sites):
    """Assert independent quad color followed by repeat/scale matches both original arms."""
    taps, bytes_ = render(dll, registers, quad_rgb(sites), byte_reference=True)
    middle = to_middle10(taps, quad=True)
    final10, frame8 = precision.develop(dll, registers, raw)
    predicted8 = repeat_quad(bytes_[..., 0]).tobytes() + np.ascontiguousarray(bytes_[..., 1:]).tobytes()
    require(frame8 == predicted8, 'original MIPU W8 vs independent quad mismatch')
    require(final10 == b''.join(p.astype('<u2', copy=False).tobytes() for p in scale10(middle)),
            'precision10 tap/box vs independent quad mismatch')
    return middle, (frame8, final10)


def alternate(dll, registers, sites, method):
    # An explicitly achromatic prior is a detail upper bound, not an all-scene demosaic.
    rgb = np.broadcast_to(sites[..., None], (*sites.shape, 3)) if method == 'site-luma' else (
        demosaic(sites, edge=method == 'edge'))
    values, _ = render(dll, registers, rgb)
    return to_middle10(values)


def pack_crop(crop):
    raster = np.pad(crop, ((4, RAW_HEIGHT-H-4), (4, RAW_WIDTH-W-4)), mode='reflect')
    return pack_raw12(raster)


def stripes(width, axis, phase=0):
    """Start at an even RGGB crop and swap black/white as the explicit phase control."""
    coordinate = np.arange(W if axis == 'vertical' else H)
    line = np.where((coordinate // width + phase) % 2 == 0, 512, 2560).astype(np.uint16)
    return np.broadcast_to(line if axis == 'vertical' else line[:, None], (H, W))


def extrema(plane):
    return [int(plane.min()), int(plane.max())]


def rms(values):
    return round(float(np.sqrt(np.mean(np.square(values, dtype=np.float64)))), 5)


def evaluate_stripes(dll, registers, widths, *, methods=METHODS, previews=None):
    checks = {}
    phase = pack_crop(stripes(1, 'vertical', phase=1))
    _, inverted = original(dll, registers, phase, calibrated(dll, registers, phase))
    for width in widths:
        comparison_pair = []
        for axis in ('horizontal', 'vertical'):
            stimulus = stripes(width, axis)
            raw = pack_crop(stimulus)
            sites = calibrated(dll, registers, raw)
            quad, buffers = original(dll, registers, raw, sites)
            comparison_pair.append((raw, buffers))
            checks[f'{axis}-{width}'] = {'raw_sha256': precision.digest(raw), **stage_digests(buffers)}
            if previews is not None:
                previews[f'{axis}-{width}'] = {'reference': np.uint8(np.rint(stimulus[:24, :32] / 4096 * 255))}
            for method in methods:
                middle = quad if method == 'quad' else alternate(dll, registers, sites, method)
                y, cb, cr = middle
                checks[f'{axis}-{width}'][method] = {
                    'native_y10': extrema(y), 'fhd_y10': extrema(scale10(middle)[0]),
                    'cb10_cr10': [extrema(cb), extrema(cr)]}
                if previews is not None:
                    previews[f'{axis}-{width}'][method] = preview_rgb(crop_middle(middle, np.s_[:24, :32]))
        (h_raw, horizontal), (v_raw, vertical) = comparison_pair
        require(h_raw != v_raw, f'width-{width} RAW inputs are identical')
        require(all((left == right) == (width == 1) for left, right in zip(horizontal, vertical)),
                f'width-{width} original W8/FHD byte comparison failed')
        if width == 1:
            require(all(a != b for a, b in zip(inverted, vertical)), 'phase control did not change Y/C')
        checks[f'width-{width}-byte-equal'] = {'original_w8': horizontal[0] == vertical[0],
                                               'original_fhd': horizontal[1] == vertical[1]}
    checks['vertical-1-inverted'] = stage_digests(inverted)
    return checks


def stage_digests(buffers):
    return dict(zip(('original_w8_sha256', 'original_fhd_sha256'), map(precision.digest, buffers)))


def chart():
    """Full synthetic RGB truth with 256px panels on an even CFA lattice."""
    tile = 256
    y, x = np.indices((tile, tile), dtype=np.float64)
    xf, yf = x + .5 - tile / 2, y + .5 - tile / 2
    radius = np.hypot(xf, yf)
    # The slanted edge is point-sampled, not a sensor/optical integration model.
    distance = (xf - yf * .113) / np.hypot(1, .113)
    edge = np.where(distance >= 0, 2560, 512)
    star = 1536 + 1024 * np.cos(48 * np.arctan2(yf, xf))
    ramp_tile = 1536 + 1024 * np.cos(2 * np.pi * xf * (0.001 + 0.0019 * abs(xf)))
    # A chromatic edge and a weak achromatic grating superposed on it.
    rgb = np.where((distance >= 0)[..., None], [3456, 1130, 800], [640, 2050, 2000])
    rgb = rgb + (192 * np.cos(2 * np.pi * yf / 9))[..., None]
    output = np.full((H, W, 3), 1536, dtype=np.uint16)
    regions = {}
    for index, (name, image) in enumerate((('slanted-edge', edge), ('siemens-star', star),
                                           ('frequency-wedge', ramp_tile), ('color-edge', rgb))):
        region = np.s_[32:32+tile, 32+index*tile:32+(index+1)*tile]
        regions[name] = region
        output[region] = np.rint(image if image.ndim == 3 else image[..., None]).astype(np.uint16)
    # Known exact Fourier bins for paired directions; Nyquist handled separately by width-1 stripes.
    frequencies = (8, 24, 48, 64, 80, 104, 120)
    for orientation in ('vertical', 'horizontal'):
        for i, count in enumerate(frequencies):
            coordinate = xf if orientation == 'vertical' else yf
            image = 1536 + 1024 * np.cos(2 * np.pi * count * coordinate / tile + .21)
            offset = 32 + (0 if orientation == 'vertical' else 1) * tile
            xs = 32 + tile * i
            region = np.s_[offset+tile:offset+2*tile, xs:xs+tile]
            regions[f'sine-{orientation}-{count}'] = region
            output[region] = np.rint(image[..., None]).astype(np.uint16)
    return output, regions, distance, radius, frequencies


def mosaic(rgb):
    plane = np.empty(rgb.shape[:2], dtype=rgb.dtype)
    for (y, x), c in zip(SITES, (0, 1, 1, 2)):
        plane[y::2, x::2] = rgb[y::2, x::2, c]
    return plane


def edge_mtf(y, distance):
    """Relative slanted-edge SFR: 4× binned ESF, centered finite diff, Hann LS window."""
    bins = np.floor((distance + 16) * 4).astype(np.int32)
    in_roi = (bins >= 0) & (bins < 128)
    bins = bins[in_roi]
    esf = np.bincount(bins, weights=y[in_roi], minlength=128) / np.bincount(bins, minlength=128)
    lsf = np.diff(esf) * np.hanning(127)
    sfr = np.abs(np.fft.rfft(lsf, n=1024))
    require(sfr[0] > 0, 'slanted edge has no measurable contrast')
    sfr /= sfr[0]
    freq = np.fft.rfftfreq(1024, d=.25)
    below = np.flatnonzero(sfr < .5)
    mtf50 = None
    if len(below) and freq[below[0]] <= .5:
        i = below[0]
        mtf50 = round(float(np.interp(.5, sfr[i-1:i+1][::-1], freq[i-1:i+1][::-1])), 5)
    return {'mtf50_cycles_per_pixel': mtf50, 'sfr_0.25': round(float(sfr[64]), 5),
            'sfr_0.4': round(float(np.interp(.4, freq, sfr)), 5)}


def sine_metrics(y, reference, orientation, count):
    """Native tile response plus phase-independent off-target residual (alias/artifact)."""
    # The nearest outer panel pixels affect a few border rows/cols only.
    a, b = (np.moveaxis(p, 0, 1) if orientation == 'horizontal' else p for p in (y, reference))
    a, b = (p[8:-8].astype(np.float64) for p in (a, b))
    fft, ref = (np.fft.rfft(p - p.mean(axis=1, keepdims=True), axis=1) for p in (a, b))
    coherent = np.mean(fft[:, count] / ref[:, count])
    target_code_rms = rms(b - b.mean(axis=1, keepdims=True))
    projected = np.zeros_like(fft)
    projected[:, count] = fft[:, count].mean()
    residual = a - a.mean(axis=1, keepdims=True) - np.fft.irfft(projected, n=a.shape[1], axis=1)
    return {'cycles_per_pixel': count / a.shape[1], 'response': round(abs(coherent), 5),
            'phase_deg': round(float(np.angle(coherent, deg=True)), 5),
            'off_target_over_input': round(rms(residual) / target_code_rms, 5)}


def crop_middle(middle, region):
    """The chart panels are aligned to the same centered 4:2:0 lattice."""
    y, x = region
    half = tuple(slice((s.start or 0)//2, s.stop//2) for s in (y, x))
    return middle[0][region], middle[1][half], middle[2][half]


def preview_rgb(middle):
    """A fixed full-range BT.709-like visualization, not an N-Log display transform."""
    y, cb, cr = middle
    y = y.astype(np.float32)
    cb, cr = [repeat_quad(p).astype(np.float32) - 512 for p in (cb, cr)]
    rgb = np.stack((y + 1.5748 * cr, y - .1873 * cb - .4681 * cr, y + 1.8556 * cb), axis=-1)
    return np.rint(np.clip(rgb, 0, 1023) * (255/1023)).astype(np.uint8)


def png(path, rgb):
    """Write untagged lossless 8-bit RGB; no additional imaging dependencies."""
    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data))
    h, w, channels = rgb.shape
    require(channels == 3 and rgb.dtype == np.uint8, 'expected RGB8 visualization')
    image = b''.join(b'\0' + row.tobytes() for row in rgb)
    path.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
                     + chunk(b'IDAT', zlib.compress(image)) + chunk(b'IEND', b''))


def comparison(path, previews, methods):
    """Draw literal row/column labels above unchanged nearest-neighbor pixels."""
    rows = len(previews)
    h, w = next(iter(next(iter(previews.values())).values())).shape[:2]
    zoom = max(1, 200 // w)
    h, w = h * zoom, w * zoom
    inset, gutter, title, caption = 18, 12, 44, 37
    span = w + gutter
    canvas = np.zeros((title + rows * (h + caption) + inset, inset * 2 + len(methods)*span - gutter, 3), 'u1')
    canvas[:] = (22, 27, 35)
    labels = [(method, inset + col * span, 14) for col, method in enumerate(methods)]
    for i, (name, row) in enumerate(previews.items()):
        y = title + i * (h + caption)
        labels.append((name, inset, y))
        for j, method in enumerate(methods):
            x = inset + j * span
            image = row[method]
            if image.ndim == 2:
                image = np.broadcast_to(image[..., None], (*image.shape, 3))
            canvas[y+24:y+24+h, x:x+w] = image.repeat(zoom, axis=0).repeat(zoom, axis=1)
    system_fonts = ('/System/Library/Fonts/Menlo.ttc', '/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf')
    font = next((f'fontfile={name}' for name in system_fonts if Path(name).is_file()), 'font=monospace')
    filters = ','.join(f'drawtext={font}:text={label}:x={x}:y={y}:fontsize=16:fontcolor=white'
                       for label, x, y in labels)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                    '-video_size', f'{canvas.shape[1]}x{canvas.shape[0]}', '-i', 'pipe:0',
                    '-vf', filters, '-frames:v', '1', '-threads', '1', path],
                   input=canvas.tobytes(), check=True)


def errors(got, expected):
    return {name: rms(p.astype(np.int16) - q.astype(np.int16))
            for name, p, q in zip(('y', 'cb', 'cr'), got, expected)}


def measure_chart(dll, registers, output):
    chart_rgb, regions, distance, radius, frequencies = chart()
    raw = pack_crop(mosaic(chart_rgb))
    sites = calibrated(dll, registers, raw)
    quad, buffers = original(dll, registers, raw, sites)
    truth, _ = render(dll, registers, chart_rgb.astype(np.float32) * 4)
    reference = to_middle10(truth)
    require(np.max(np.abs(truth[..., 0].astype(np.float32) - chart_rgb.dot([109, 366, 37])
                          * (1023 / (4096 * 512)))) <= .501,
            'synthetic-neutral color controls changed')
    previews = {name: {'reference': preview_rgb(crop_middle(reference, region))}
                for name, region in regions.items() if not name.startswith('sine-')}
    probes = {}
    for method in SYNTHETIC_METHODS:
        got = quad if method == 'quad' else alternate(dll, registers, sites, method)
        probes[method] = {'fhd_chart_rmse': errors(scale10(got), scale10(reference)), 'panels': {}}
        panels = probes[method]['panels']
        for name, row in previews.items():
            region = regions[name]
            result, target = crop_middle(got, region), crop_middle(reference, region)
            panels[name] = {'native_rmse': errors(result, target)}
            row[method] = preview_rgb(result)
        slanted = got[0][regions['slanted-edge']]
        panels['slanted-edge']['sfr'] = edge_mtf(slanted, distance)
        star = got[0][regions['siemens-star']].astype(np.int16) - reference[0][regions['siemens-star']]
        panels['siemens-star']['radial_y_rmse'] = {
            f'{lo}-{hi}px': rms(star[(radius >= lo) & (radius < hi)]) for lo, hi in ((8, 15), (16, 40), (40, 100))}
        probes[method]['sine'] = {}
        for orientation in ('vertical', 'horizontal'):
            for count in frequencies:
                name = f'sine-{orientation}-{count}'
                region = regions[name]
                probes[method]['sine'][name] = sine_metrics(got[0][region], reference[0][region], orientation, count)
    # Site-luma must be exact for all neutral panels, yet worse than demosaic on a chromatic edge.
    require(all(probes['site-luma']['panels'][name]['native_rmse']['y'] == 0
                for name in ('slanted-edge', 'siemens-star', 'frequency-wedge')), 'achromatic control lost luma')
    require(probes['site-luma']['panels']['color-edge']['native_rmse']['y'] >
            probes['edge']['panels']['color-edge']['native_rmse']['y'], 'chromatic negative control did not discriminate')
    comparison(output/'synthetic-chart-comparison.png', previews, ('reference', *SYNTHETIC_METHODS))
    return {'raw_sha256': precision.digest(raw), **stage_digests(buffers), 'reference_slanted_edge': edge_mtf(reference[0][regions['slanted-edge']], distance),
            'models': probes}


def unequal_green_control(dll, registers):
    unequal = bytearray(registers)
    struct.pack_into('<H', unequal, 0x708, 320)  # low halfword is Gr in the pinned model
    struct.pack_into('<H', unequal, 0x70e, 192)  # high halfword is Gb
    unequal = bytes(unequal)
    results = []
    for axis in ('horizontal', 'vertical'):
        raw = pack_crop(stripes(1, axis))
        _, buffers = original(dll, unequal, raw, calibrated(dll, unequal, raw))
        results.append(buffers)
    require(all(a != b for a, b in zip(*results)), 'unequal green did not break width-1 collision')
    return dict(zip(('horizontal', 'vertical'), map(stage_digests, results)))


def audit_profile(dll, capture, build, output, widths):
    registers, raw, recorded_w8, binding = precision.load_fixture(capture, build)
    require(binding['fixture_sha256'] == FE55_PINS[build], 'unexpected original FE55 fixture')
    sites = calibrated(dll, registers, raw)
    quad, buffers = original(dll, registers, raw, sites)
    require(buffers[0] == recorded_w8, 'original model disagrees with archived W8')
    baseline = scale10(quad)
    previews = {}
    models = {}
    for method in METHODS:
        middle = quad if method == 'quad' else alternate(dll, registers, sites, method)
        final = baseline if method == 'quad' else scale10(middle)
        rgb = preview_rgb(final)
        png(output/f'{build}-FE55-{method}-fhd.png', rgb)
        previews[method] = rgb[368:624, 832:1088]
        models[method] = {'fhd_sha256': precision.digest(b''.join(p.astype('<u2', copy=False).tobytes() for p in final)),
                          'different_fhd_codes_vs_quad': [int(np.count_nonzero(a != b)) for a, b in zip(final, baseline)],
                          'fhd_rmse_vs_quad': errors(final, baseline)}
    comparison(output/f'{build}-FE55-detail-comparison.png', {'center crop 1x': previews}, METHODS)
    require(models['quad']['fhd_sha256'] == precision.digest(buffers[1]), 'wrong original 10-bit reference round trip')
    return {'status': 'PASS', 'module_load_base': '0x10020000', 'binding': binding,
            **stage_digests(buffers), 'archived_fe55': models,
            'stripes_with_archived_registers': evaluate_stripes(dll, registers, widths)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model', type=Path, help='local pinned 663416a2 MIPU C source/header directory')
    parser.add_argument('output', type=Path, help='private local results directory')
    parser.add_argument('--original-develop10', type=Path, help='optional original Live27 C to verify')
    parser.add_argument('--capture-170', required=True, type=Path, help='archived #96 C1.70 Live N-Log FE55')
    parser.add_argument('--capture-162', type=Path, help='archived #96 C1.62 decisive replay, if available')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    dll = library(args.model, args.output, args.original_develop10)
    profile170 = audit_profile(dll, args.capture_170, 'C1.70', args.output, (1, 2, 4))
    registers = ct.create_string_buffer(0x6000)
    dll.spatial_neutral_regs(registers)
    regs = registers.raw
    require(np.all(cfa_matrix(dll, regs) == [[256] * 4, [0] * 4, [0] * 4]), 'unexpected neutral CFA controls')
    previews = {}
    neutral = evaluate_stripes(dll, regs, (1, 2, 4), methods=SYNTHETIC_METHODS, previews=previews)
    for axis in ('horizontal', 'vertical'):
        reading = neutral[f'{axis}-1']
        require(reading['quad']['native_y10'][0] == reading['quad']['native_y10'][1]
                and reading['site-luma']['native_y10'] == [128, 639], 'width-1 luma discriminator failed')
    comparison(args.output/'synthetic-stripes-comparison.png', previews, ('reference', *SYNTHETIC_METHODS))
    report = {'source_sha256': PINNED_DEVELOP10, 'C1.70': profile170,
              'synthetic_neutral': {'stripes': neutral, 'chart': measure_chart(dll, regs, args.output),
                                    'unequal_green_width1': unequal_green_control(dll, regs)}}
    if args.capture_162:
        report['C1.62'] = audit_profile(dll, args.capture_162, 'C1.62', args.output, (1, 2))
    else:
        report['C1.62'] = {'status': 'BLOCKED', 'reason': 'no original #96 C1.62 capture supplied'}
    (args.output/'measurements.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')


if __name__ == '__main__':
    main()
