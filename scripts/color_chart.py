"""Full-HD chart, independent numeric references and per-plane measurements."""
from hashlib import sha256
import struct

import numpy as np

from fit_tone_model import GAIN_GRID, KNOT_CODES, YCC

W, H = 1920, 1080
SIZE = W*H*3//2
IDRS = (1, 13, 25, 37, 49)
NAMES = ('Y', 'Cb', 'Cr')
BANDS = ('neutral', 'gradient', 'exposure', 'colors', 'shadows', 'highlights')
COLORS = ((4095, 0, 0), (0, 4095, 0), (0, 0, 4095), (0, 4095, 4095), (4095, 0, 4095),
          (4095, 4095, 0), (1700, 300, 64), (120, 1100, 240), (60, 300, 2100),
          (140, 1200, 1500), (1300, 120, 1100), (1400, 1200, 80))
HIGHLIGHTS = [3800, 3900, 4000, 4048, 4072, 4080, 4084, 4088, 4090, 4092, 4094, 4095]


def digest(data):
    return sha256(data).hexdigest()


def chart(ordinal, inverse=False):
    """One linear 12-bit RGB triple per RGGB quad. All edges on chroma boundaries."""
    if not 1 <= ordinal <= 51:
        raise ValueError('ordinal outside 1..51')
    rgb = np.empty((H//2, W//2, 3), dtype=np.uint16)
    bits = [(ordinal >> i) & 1 for i in range(8)]
    rgb[:60] = (4095*np.repeat(bits + [1-b for b in bits], 60))[:, None]
    stops = np.minimum(1, .18 * 2.0**np.arange(-8, 4))
    bands = (np.linspace(0, 4095, 12), np.linspace(0, 4095, W//2), stops*4095,
             COLORS, np.arange(12)*8, HIGHLIGHTS)
    for i, patch in enumerate(bands):
        row = np.floor(np.asarray(patch).reshape(len(patch), -1)+.5)
        rgb[60+i*80:140+i*80] = np.repeat(row, (W//2)//len(row), axis=0)
    return 4095 - rgb if inverse else rgb


def pack(rgb):
    """Little-endian 12-bit pairs R/Gr then Gb/B; no padding."""
    out = np.empty((H, W//2, 3), dtype=np.uint8)
    for parity in (0, 1):
        a, b = rgb[:, :, parity], rgb[:, :, parity+1]
        out[parity::2, :, 0] = a & 255
        out[parity::2, :, 1] = (a >> 8) | ((b & 15) << 4)
        out[parity::2, :, 2] = b >> 4
    return out.tobytes()


def unpack(data):
    triples = np.frombuffer(data, np.uint8).reshape(H, W//2, 3).astype(np.uint16)
    a = triples[:, :, 0] | ((triples[:, :, 1] & 15) << 8)
    b = (triples[:, :, 1] >> 4) | (triples[:, :, 2] << 4)
    if not np.array_equal(a[1::2], b[::2]):
        raise ValueError('unequal green sites in chart')
    return np.stack((a[::2], b[::2], b[1::2]), axis=-1)


def reference(rgb, transfer='sqrt', registers=None):
    """Continuous full-range 8-bit codes before final rounding/clamping."""
    if transfer in ('linear', 'sqrt'):
        x = rgb.astype(float)/4095
        signals = (np.sqrt(x) if transfer == 'sqrt' else x) @ YCC.T
    else:
        from check_tone_bank_pixels import RGB, Y_GAINS
        if transfer not in ('663416a2', '2a29e303') or registers is None:
            raise ValueError('a pinned model requires its matching ordinary register fixture')

        def table(off, count):
            return np.frombuffer(registers, '<u2', count, off).astype(float)

        # Only the ordinary fixture: identity primary and RGGB, zero offsets, gain A only.
        assert struct.unpack_from('<I', registers, 0xbac) == (256,)
        tones = [table(off, 205) for off in RGB[::2]]
        curves = [np.floor(np.interp(np.arange(4096)*4, KNOT_CODES, t)+.5)/32768 for t in tones]
        toned = np.stack([lut[rgb[..., k]] for k, lut in enumerate(curves)], axis=-1)
        # Signed Q9 coefficients of the fixed #43 ordinary fixture (not the host Q9 matrix).
        coeff = np.array([[200, 313, -1], [-61, -531, 592], [498, -500, 2]]) / 512
        signals = toned @ coeff.T
        y = signals[..., 0].copy()
        signals[..., 0] *= np.interp(y, GAIN_GRID, table(Y_GAINS[0], 257)/4096)
        index = signals[..., 0] if transfer == '663416a2' else y
        signals[..., 1:] *= np.interp(index, GAIN_GRID, table(Y_GAINS[2], 257)/4096)[..., None]
    codes = signals*255 + [0, 128, 128]
    return (np.repeat(np.repeat(codes[..., 0], 2, axis=0), 2, axis=1), codes[..., 1], codes[..., 2])


def quantize(target):
    return tuple(np.floor(np.clip(x, 0, 255)+.5).astype(np.uint8) for x in target)


def split(data, fmt):
    if len(data) != SIZE or fmt not in ('nv12', 'yuv420p'):
        raise ValueError('one full 1920x1080 8-bit 4:2:0 frame required')
    rows = np.frombuffer(data, np.uint8)
    y = rows[:W*H].reshape(H, W)
    chroma = rows[W*H:]
    if fmt == 'nv12':
        return (y, *(chroma[k::2].reshape(H//2, W//2) for k in (0, 1)))
    return (y, *chroma.reshape(2, H//2, W//2))


def join(planes, fmt):
    y, u, v = planes
    if fmt == 'nv12':
        return y.tobytes()+np.stack((u, v), axis=-1).tobytes()
    if fmt == 'yuv420p':
        return y.tobytes()+u.tobytes()+v.tobytes()
    raise ValueError(fmt)


def identify(y, inverse):
    """Require two separated uniform levels and complementary cells; never trust order alone."""
    cells = y[:120].reshape(120, 16, 120)
    means = cells.mean(axis=(0, 2))
    mid = (means.min()+means.max())/2
    if np.ptp(means) < 64 or np.any(np.abs(cells-mid) < 20):
        raise ValueError('indeterminate spatial ID')
    bits = means > mid
    if np.any((cells > mid) != bits[None, :, None]) or np.any(bits[:8] == bits[8:]):
        raise ValueError('invalid complementary spatial ID')
    ordinal = sum(int(x != inverse) << i for i, x in enumerate(bits[:8]))
    if not 1 <= ordinal <= 51:
        raise ValueError('wrong polarity or ordinal outside chart')
    return ordinal


def stats(actual, ideal):
    """Endpoint hits are not necessarily clipping; count predicted overrange separately."""
    bins = np.bincount(actual.ravel(), minlength=256)
    used = np.flatnonzero(bins)
    clipped = np.clip(ideal, 0, 255)
    rounded = np.floor(clipped+.5)
    err = actual - clipped
    delta = actual - rounded
    return dict(min=int(used[0]), max=int(used[-1]), n=actual.size,
                histogram={int(i): int(bins[i]) for i in used},
                rails=[int(bins[0]), int(bins[-1])],
                predicted_clip=[int((ideal < 0).sum()), int((ideal > 255).sum())],
                mean=round(float(actual.mean()), 6), bias=round(float(err.mean()), 6),
                rms=round(float(np.sqrt(np.mean(err*err))), 6),
                quantization_rms=round(float(np.sqrt(np.mean((rounded-clipped)**2))), 6),
                changed=int(np.count_nonzero(delta)), peak=int(np.abs(delta).max()))


def regions():
    # Coordinates are in quads. Whole frame, marker and non-overlapping chart areas.
    yield 'frame', 0, 0, W//2, H//2
    yield 'id', 0, 0, W//2, 60
    for i, band in enumerate(BANDS):
        top = 60+80*i
        if band == 'gradient':
            yield band, 0, top, W//2, top+80
        else:
            for j in range(12):
                yield f'{band}-{j:02}', j*80, top, (j+1)*80, top+80


def measure(planes, targets, ordinal, inverse):
    if identify(planes[0], inverse) != ordinal:
        raise ValueError(f'wrong frame at ordinal {ordinal}')
    report = {}
    for label, x, y, right, bottom in regions():
        area = {}
        for name, a, b, scale in zip(NAMES, planes, targets, (2, 1, 1)):
            at = np.s_[y*scale:bottom*scale, x*scale:right*scale]
            area[name] = stats(a[at], b[at])
        chroma = np.s_[y:bottom, x:right]
        diff = np.hypot(*(a[chroma]-np.clip(b[chroma], 0, 255) for a, b in zip(planes[1:], targets[1:])))
        area['chroma_vector_mae'] = round(float(diff.mean()), 6)
        report[label] = area
    return dict(id=ordinal, planes=[digest(x.tobytes()) for x in planes], areas=report)
