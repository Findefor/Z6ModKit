import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_lowbits import compare, populations


class LowBitsTest(unittest.TestCase):
    def test_quad_counts_not_repeated_rows_or_components(self):
        a = np.zeros((540, 960, 3), dtype=np.uint8)
        b = a.copy()
        b[140:220, 0, :2] = 1
        b[300:380, 160, 2] = 1
        b[300:380, 161, 2] = 1
        result = compare(a, b)
        self.assertEqual(result['gradient'], dict(changed=[1, 1, 0], identical=959, tested=960))
        self.assertEqual(result['colors'], dict(changed=[0, 0, 1], identical=11, tested=12))
        with self.assertRaisesRegex(ValueError, 'nonuniform'):
            populations(a, b)
