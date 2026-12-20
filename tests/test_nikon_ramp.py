"""Public color controls: coordinates and payloads, no stock inputs."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from avc_pixel_planes import CHROMA, C_SIZE, pcm_chroma, planar_chroma
from avc_producer_stream import fresh_output, transfers
from check_nikon_ramp import chart, measure, sensor, target


class NikonRampTest(unittest.TestCase):
    def test_interleave_and_padded_macroblock_are_independently_visible(self):
        rows = np.arange(540, dtype=np.uint16)[:, None]
        cols = np.arange(960, dtype=np.uint16)[None, :]
        u = ((rows + cols) % 127).astype(np.uint8)
        v = (128 + (rows + 3*cols) % 127).astype(np.uint8)
        nv12 = np.stack((u, v), axis=2).tobytes()
        self.assertEqual(len(nv12), C_SIZE)
        self.assertEqual(planar_chroma(nv12), u.tobytes() + v.tobytes())
        with self.assertRaises(ValueError):
            planar_chroma(nv12[:-1])
        for r, c in ((0, 0), (3, 5), (67, 119)):
            indices = np.minimum(np.arange(r*8, r*8+8), 539)
            expected = b''.join(plane[indices, c*8:c*8+8].tobytes() for plane in (u, v))
            self.assertEqual(pcm_chroma(nv12, r, c), expected)
        pair = (0xce000000, 0xce1ffe00)
        bus = list(transfers(pair))
        self.assertTrue(fresh_output(bus, pair, b'y', b'y', nv12, expected_c=nv12))
        self.assertFalse(fresh_output(bus, pair, b'y', b'y', nv12))
        self.assertFalse(fresh_output(bus[:-1], pair, b'y', b'y', nv12, expected_c=nv12))
        self.assertFalse(fresh_output(bus, pair, b'y', b'y', CHROMA, expected_c=nv12))

    def test_complete_even_odd_population_and_bad_decode(self):
        rgb = target()
        scene = sensor(rgb)
        self.assertEqual(scene[4, 4], int(rgb[0, 0, 0])*4)
        self.assertEqual(scene[5, 5], int(rgb[0, 0, 2])*4)
        self.assertEqual(int(scene[:4].sum()), 0)
        self.assertTrue(np.array_equal(chart.unpack(chart.pack(rgb)), rgb))
        lut = np.minimum((np.arange(4096)+1)//16, 255).astype(np.uint8)
        y = lut[rgb[:, :, 0]].repeat(2, 0).repeat(2, 1)
        result = measure(rgb, y.tobytes(), lut)
        self.assertEqual(result['different'], 255)
        self.assertEqual(result['identical'], 2048-255)
        inverted = rgb.copy()
        inverted[:, :, 1:] ^= 4095
        self.assertEqual(measure(inverted, y.tobytes(), lut, invert_gb=True), result)
        with self.assertRaisesRegex(ValueError, 'RAW12 input'):
            measure(inverted, y.tobytes(), lut)
        inverted[500, 4, 0] = 5
        with self.assertRaisesRegex(ValueError, 'RAW12 input'):
            measure(inverted, y.tobytes(), lut, invert_gb=True)
        collision = rgb.copy()
        collision[500, 4] = 5
        self.assertEqual(lut[4], lut[5])
        with self.assertRaisesRegex(ValueError, 'RAW12 input'):
            measure(collision, y.tobytes(), lut)
        y[-1, -1] ^= 1
        with self.assertRaisesRegex(ValueError, 'differing bytes'):
            measure(rgb, y.tobytes(), lut)
        with self.assertRaisesRegex(ValueError, 'low-bit response'):
            measure(rgb, bytes(chart.W*chart.H), np.zeros_like(lut))
