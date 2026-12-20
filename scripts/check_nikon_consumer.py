"""Probe two pinned model byte consumers with synthetic W8 packing alternatives."""

import argparse
import ctypes as ct
from hashlib import sha256
import json
from pathlib import Path
from struct import pack
from types import SimpleNamespace

import numpy as np
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB

from analyze_frame_producer import BASE, BUILDS
from check_nikon_packing import live_ports
from movie_chroma_stock import SITES
from movie_iip_model import Device, HASHES, IIP, PIN, baseline_dimensions

SOURCE = 0x80000000
DEST = 0x81000000
LIST = 0x82000000
JPEG = 0x83000000
JPEG_CAPACITY = 0x1000000
FORMAT_BIT = 0x10000


def chart(width, height):
    """Different rows and asymmetric even/odd C lanes (synthetic Cb/Cr)."""
    x = np.arange(width, dtype=np.uint16)
    y = np.arange(height, dtype=np.uint16)[:, None]
    return (32 + (7 * x + 3 * y) % 192,
            64 + (x // 2 + 5 * y) % 48 + 76 * (x % 2))


def packed_row(high, pitch, layout, low_bit=0):
    """Encode separate test hypotheses; none claims Nikon's actual format."""
    rows, width = high.shape
    low = np.full((rows, width), 2 | low_bit, dtype=np.uint8)
    row = np.full((rows, pitch), 0xA6, dtype=np.uint8)
    if layout == 'packed10':
        # Four upper bytes then their four 2-bit fields; zero-fill the last group.
        pad = -width % 4
        groups = np.pad(high, ((0, 0), (0, pad))).reshape(rows, -1, 4)
        lows = np.pad(low, ((0, 0), (0, pad))).reshape(groups.shape)
        size = groups.shape[1] * 5
        slots = row[:, :size].reshape(rows, -1, 5)
        slots[:, :, :4] = groups
        slots[:, :, 4] = lows @ np.array([1, 4, 16, 64], dtype=np.uint8)
    elif layout == 'paired12-le':
        # Two 12-bit samples in one little-endian 24-bit unit.
        high = high.astype(np.uint16, copy=False)
        first = high[:, ::2] << 4 | low[:, ::2]
        second = high[:, 1::2] << 4 | low[:, 1::2]
        row[:, :width * 3 // 2:3] = first & 0xFF
        row[:, 1:width * 3 // 2:3] = (first >> 8) | ((second & 15) << 4)
        row[:, 2:width * 3 // 2:3] = second >> 4
    elif layout in ('split10', 'split12', 'split12-aligned'):
        row[:, :width] = high
        if layout == 'split10':
            size = (width + 3) // 4
            row[:, width:width + size] = (2 | low_bit) * 0x55
        else:
            start = (width + 15) & ~15 if layout == 'split12-aligned' else width
            row[:, start:start + width // 2] = low[:, ::2] | (low[:, 1::2] << 4)
    elif layout == 'byte-shift':
        row[:, 1:width + 1] = high
    elif layout == 'byte':
        row[:, :width] = high
    else:
        raise ValueError(f'unknown chart layout: {layout}')
    return row


def packing_cases(exploratory):
    """Change format alone with the same bytes and fresh devices."""
    yield 'byte', 'byte', 0, None, False
    yield 'format', 'byte', 0, None, True
    layouts = ('split12-aligned', 'packed10', 'paired12-le')
    if exploratory:
        layouts += ('split10', 'split12')
    for layout in layouts:
        yield layout, layout, 0, None, False
        yield f'{layout}-low', layout, 1, None, False
    if exploratory:
        yield 'byte-shift', 'byte-shift', 0, None, False
        yield 'Y-only', 'byte', 0, 'Y', False
    yield 'swap-C-lanes', 'byte', 0, 'swap', False
    yield 'C-lower-half', 'byte', 0, 'lower', False


def window(device, channel, words):
    for i, value in enumerate(words):
        device.write(IIP + 0x400 + 0x40 * channel + 4 * i, 4, value)
    device.write(IIP + 0x2C, 4, channel)


def read_rows(base, count, pitch, width):
    return [('read', base + row * pitch, width) for row in range(count)]


class Consumers:
    def __init__(self, words):
        self.words = words
        self.pitch_y, self.pitch_c = words[4:6]
        self.width, self.height = words[8] & 0xFFFF, words[8] >> 16
        self.source_c = SOURCE + words[10]
        self.target_c = DEST + self.width * self.height
        cpu = self.cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        for base, size in ((SOURCE, words[10] + self.pitch_c * self.height),
                           (DEST, self.width * (self.height + self.height // 2)),
                           (LIST, 0x1000), (JPEG, JPEG_CAPACITY)):
            cpu.mem_map(base, (size + 0xFFF) & ~0xFFF)
        self.trace = SimpleNamespace(cpu=cpu)

    def iip(self, format_control, rows):
        device = Device(self.trace)
        width, height = self.width, self.height
        source = list(self.words)
        source[0] = format_control
        source[9:11] = (SOURCE, self.source_c)  # Relative to absolute for the host one-shot route.
        target = [0x09000201, 0, 0, 0, width, width, 0, 0,
                  self.words[8], DEST, self.target_c, 0, 0]
        window(device, 8, source)
        window(device, 1, target)
        device.lib.iip_unit_block.argtypes = [ct.c_uint]
        device.lib.iip_unit_block.restype = ct.c_uint32
        resize, output = (device.lib.iip_unit_block(i) for i in (0x29, 0x31))
        # No scale descriptor: the pinned model passes W8 through this resize unit.
        # Output unit 0x31 takes its first port (0x06) and writes window 1.
        self.cpu.mem_write(LIST, pack('<2I', 2 << 16 | 0x18, 8 << 4))
        self.cpu.mem_write(LIST + 0x10, pack('<4I', 4 << 16, 0x06 << 16, 0, 1))
        for block, address in ((resize, LIST), (output, LIST + 0x10)):
            device.write(IIP + block + 0x10, 4, address)
            device.write(IIP + block, 4, 1)
        device.targets = [(DEST, width * (height + height // 2))]
        # Clear the register-write IRQ separately from the timed unit completion.
        device.write(IIP + 0x18, 4, device.read(IIP + 0x18))
        assert device.lib.probe_due() >= 0
        if device.lib.probe_fire() != 0:
            raise ValueError((device.lib.probe_path(), device.lib.probe_why()))
        if device.error:
            raise device.error
        assert device.lib.probe_path() == b'w1<31<29<(0)w8', device.lib.probe_path()
        reads = (read_rows(SOURCE, height, self.pitch_y, width)
                 + read_rows(self.source_c, height // 2, self.pitch_c, width))
        actual = [r for r in device.io if r[0] == 'read' and SOURCE <= r[1] < DEST]
        assert actual == reads
        expected_writes = [('write', DEST + n * width, width) for n in range(height + height // 2)]
        assert [r for r in device.io if r[0] == 'write'] == expected_writes
        output = [bytes(self.cpu.mem_read(addr, width * count)) for addr, count in
                  ((DEST, height), (self.target_c, height // 2))]
        assert output == [y[:, :width].tobytes() for y in (rows[0], rows[1][:height // 2])]
        return [sha256(plane).hexdigest() for plane in output]

    def jpeg(self, fmt):
        # A separate peripheral, never fed from the preceding IIP output.
        device = Device(self.trace)
        width, height = self.width, self.height
        device.targets = [(JPEG, JPEG_CAPACITY)]
        lib = device.lib
        for off, value in ((0, fmt), (4, 1), (0x410, self.pitch_y), (0x414, self.pitch_c),
                           (0x418, width), (0x41C, height), (0x430, SOURCE),
                           (0x434, self.source_c), (0x440, JPEG), (0x404, 0x4000)):
            lib.jpeg_write(off, value)
        if device.error:
            raise device.error
        assert lib.jpeg_due() >= 0 and not lib.jpeg_read(0x20)
        lib.jpeg_fire()
        size = lib.jpeg_read(0x20)
        assert lib.jpeg_irq_level() and lib.jpeg_read(0x480) == 0x08001000
        assert 0 < size == lib.jpeg_encoded_bytes() <= JPEG_CAPACITY
        reads = [r for n in range(height) for r in
                 [('read', SOURCE + n * self.pitch_y, width),
                  ('read', self.source_c + (n // 2) * self.pitch_c, width)]]
        assert device.io == reads + [('write', JPEG, size)]
        data = bytes(self.cpu.mem_read(JPEG, size))
        assert baseline_dimensions(data) == [width, height]
        return dict(sha256=sha256(data).hexdigest(), bytes=size)

    def run(self, exploratory):
        width, height = self.width, self.height
        y, c = chart(width, height)
        results = {}
        for name, layout, low_bit, channel, alternate_format in packing_cases(exploratory):
            yc = 255 - y if channel == 'Y' else y
            cc = c
            if channel == 'swap':
                cc = c.reshape(height, -1, 2)[:, :, ::-1].reshape(height, width)
            if channel == 'lower':
                cc = c.copy()
                cc[height // 2:] ^= 0xFF
            rows = (packed_row(yc, self.pitch_y, layout, low_bit),
                    packed_row(cc, self.pitch_c, layout, low_bit))
            for address, plane in zip((SOURCE, self.source_c), rows):
                self.cpu.mem_write(address, plane.tobytes())
            control = self.words[0] ^ (FORMAT_BIT if alternate_format else 0)
            fmt = 2 if alternate_format else 1
            results[name] = dict(input=[sha256(row.tobytes()).hexdigest() for row in rows],
                                 iip_control=control, jpeg_format=fmt,
                                 iip=self.iip(control, rows), jpeg=self.jpeg(fmt))
        return results


def compare(results, exploratory):
    """Control outcomes: require changed inputs, the expected component and both outputs."""
    base = results['byte']
    visible = ('packed10', 'packed10-low', 'paired12-le', 'paired12-le-low')
    invisible = ('split12-aligned', 'split12-aligned-low', 'C-lower-half')
    if exploratory:
        visible += ('byte-shift',)
        invisible += ('split10', 'split10-low', 'split12', 'split12-low')
    assert results['format']['input'] == base['input']
    assert results['format']['iip_control'] ^ base['iip_control'] == FORMAT_BIT
    assert results['format']['jpeg_format'] != base['jpeg_format']
    for name in (*invisible, 'format'):
        case = results[name]
        assert name == 'format' or case['input'] != base['input'], name
        assert case['iip'] == base['iip'] and case['jpeg'] == base['jpeg'], name
    for name in visible:
        case = results[name]
        assert all(a != b for a, b in zip(case['iip'], base['iip'])), name
        assert case['jpeg'] != base['jpeg'], name
    for name in (*visible, *invisible):
        if not name.endswith('-low'):
            continue
        layout = name.removesuffix('-low')
        original, changed = results[layout], results[f'{layout}-low']
        assert original['input'] != changed['input'], layout
        if layout in visible:
            assert all(a != b for a, b in zip(original['iip'], changed['iip'])), layout
            assert original['jpeg'] != changed['jpeg'], layout
    components = [('swap-C-lanes', 1)]
    if exploratory:
        components.append(('Y-only', 0))
    for name, component in components:
        case = results[name]
        assert case['iip'][component] != base['iip'][component], name
        assert case['iip'][1 - component] == base['iip'][1 - component], name
        assert case['jpeg'] != base['jpeg'], name


def inspect(image, build):
    if not __debug__:
        raise ValueError('consumer comparisons require assertions')
    if sha256(image).hexdigest() != BUILDS[build][0]:
        raise ValueError(f'{build}: unrecognized EG master')
    stock, _ = live_ports(image, build, 7)
    words = stock['windows'][8]['words']
    assert (words[0], *words[4:6], words[8], words[10]) == (0x09010001, 3024, 3024, 1130 << 16 | 2014, 3024 * 1130)
    consumer = Consumers(words)
    exploratory = build == 'C1.70'
    cases = consumer.run(exploratory)
    compare(cases, exploratory)
    site = SITES[build].iip_store + 10
    return dict(status='PASS', build=build, master_sha256=BUILDS[build][0], load_base=BASE,
                stock_commit_runtime=site, stock_commit_file_offset=site - BASE, stock_words=words,
                model_commit=PIN, model_sha256=HASHES, cases=cases,
                first_missing='Original mode-7 W8 payload production and a hardware-validated byte interpreter')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=BUILDS)
    parser.add_argument('master', type=Path, help='local stock EG master')
    args = parser.parse_args()
    print(json.dumps(inspect(args.master.read_bytes(), args.build), indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
