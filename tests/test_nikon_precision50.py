import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_precision50 as p


class Precision50(unittest.TestCase):
    def setUp(self):
        self.base = (np.zeros(12, np.uint8), np.zeros((2, 2, 4), np.uint16))
        self.variant = tuple(a.copy() for a in self.base)
        self.variant[1][1, :, 1] = 8

    def test_isolated_chroma(self):
        self.assertEqual(p.proof(self.base, self.variant, 2, 3), 2)
        for channel, bit in ((0, 3), (1, 3), (2, 2)):
            with self.assertRaises(ValueError):
                p.proof(self.base, self.variant, channel, bit)

    def test_reject_cross_component(self):
        self.variant[1][1, 1, 2] = 8
        with self.assertRaises(ValueError):
            p.proof(self.base, self.variant, 2, 3)

    def test_reject_single_legacy_byte(self):
        for index in (0, -1):
            self.variant[0][index] = 1
            with self.assertRaises(ValueError):
                p.proof(self.base, self.variant, 2, 3)
            self.variant[0][index] = 0

    def test_reject_interrupted_inputs(self):
        with self.assertRaises(ValueError):
            p.develop(None, b'', 0, b'')
        with self.assertRaises(ValueError):
            p.develop(None, bytes(0x6000), 0, bytes(3040*1138-1))
        with self.assertRaises(ValueError):
            p.verify(dict(status='PASS', planes=[]))

    def test_raw_padding(self):
        raw = bytes([0x55]) * (3040*1138)
        self.assertEqual(p.packed(raw, p.unpack_raw12(raw)), raw)

    def test_no_vacuous_vertical_chroma(self):
        p.verify_triplets([[1, 2, 3], [1, 4, 5]])
        for sample in ([[], []], [[0, 0, 0], [1, 1, 0]], [[0, 1, 0], [0, 2, 4096]]):
            with self.assertRaises(ValueError):
                p.verify_triplets(sample)
