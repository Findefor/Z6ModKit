import sys
from pathlib import Path
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_route47_samples as samples


class Route47Samples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.expected = np.empty((2, 1080, 1920), np.uint16)
        cls.expected[0, ::2] = 0xabc
        cls.expected[0, 1::2] = 0xabe
        cls.expected[1, ::2, ::2] = 0x123
        cls.expected[1, ::2, 1::2] = 0x456
        cls.expected[1, 1::2, ::2] = 0x124
        cls.expected[1, 1::2, 1::2] = 0x457
        cls.legacy = cls.expected >> 4
        cls.data = (bytes.fromhex('bc ca ab') * 960 + bytes.fromhex('be ea ab') * 960) * 540
        cls.data += (bytes.fromhex('23 61 45') * 960 + bytes.fromhex('24 71 45') * 960) * 540

    def check(self, data):
        return samples.verify(data, self.expected, self.legacy)

    def test_known_answers(self):
        stats = self.check(self.data)
        self.assertEqual(stats['Y']['low_nibble'][12], 1920*540)
        self.assertEqual(stats['Cb']['differing_vertical_pairs'], 960*540)
        self.assertEqual(stats['Cr']['byte_shift_mismatches'], 960*1080)

    def test_bad_lengths_and_interrupted_payload(self):
        for data in (b'', self.data[:-1], self.data + b'\x00', self.data[:samples.PLANE]):
            with self.assertRaises(ValueError):
                self.check(data)

    def test_filler_swaps_420_and_shift(self):
        head, chroma = self.data[:samples.PLANE], self.data[samples.PLANE:]
        first = chroma[:2880]
        for data in (head + b'\x00'*samples.PLANE, chroma + head,
                     head + (bytes.fromhex('56 34 12') * 960 +
                             bytes.fromhex('57 44 12') * 960) * 540,
                     head + first * 1080,
                     bytes.fromhex('b0 0a ab') * (960*1080) + chroma,
                     self.data[:-1] + bytes([self.data[-1] ^ 1])):
            with self.assertRaises(ValueError):
                self.check(data)

    def test_identical_green_rows_do_not_prove_vertical_detail(self):
        repeated = self.expected.copy()
        repeated[1, 1::2] = repeated[1, ::2]
        head, first = self.data[:samples.PLANE], self.data[samples.PLANE:samples.PLANE+2880]
        stats = samples.verify(head + first*1080, repeated, self.legacy)
        self.assertEqual(stats['Cb']['differing_vertical_pairs'], 0)
        self.assertEqual(stats['Cr']['differing_vertical_pairs'], 0)

    def test_pre_fe_split_and_marker(self):
        marker = 'D47 scene 9 gr-gb'
        self.assertEqual(samples.scene_variant([], None, 9), 'original')
        variant = samples.scene_variant([marker], marker, 9)
        scene = samples.stimulus(np.zeros((1201, 901), np.uint16), variant)
        self.assertEqual(scene[600:602, 300:302].tolist(), [[1600, 1400], [1800, 1600]])
        self.assertEqual(scene[1198:1200, 898:900].tolist(), [[1600, 1400], [1800, 1600]])
        self.assertEqual(np.count_nonzero(scene), 360000)
        for invalid in ([marker, marker], ['D47 scene 8 gr-gb']):
            with self.assertRaises(ValueError):
                samples.scene_variant(invalid, marker, 9)
        with self.assertRaises(ValueError):
            samples.scene_variant([marker], None, 9)

    def test_constant_low_nibble_and_bit_permutation(self):
        triples = np.frombuffer(self.data, np.uint8).reshape(-1, 3)
        for mode in ('constant', 'permuted'):
            modified = triples.copy()
            for column, shift in ((0, 0), (1, 4)):
                high = modified[:, column] & (0xff ^ (15 << shift))
                low = (triples[:, column] >> shift) & 15
                replacement = 5 if mode == 'constant' else (low & 12) | ((low & 1) << 1) | ((low & 2) >> 1)
                modified[:, column] = high | (replacement << shift)
            changed = samples.unpack(modified.tobytes())
            np.testing.assert_array_equal(changed >> 4, self.legacy)
            self.assertTrue(np.any(changed != self.expected))
            with self.assertRaises(ValueError):
                self.check(modified.tobytes())

    def test_reject_incomplete_batch_before_compilation(self):
        for batch in ({}, {1: None}, {1: self.data, 2: self.data[:-1]}, {False: self.data}):
            with self.assertRaises(ValueError):
                samples.samples_many('.', '.', '.', batch, master='.')
