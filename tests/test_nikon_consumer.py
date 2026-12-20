import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_consumer import packed_row, packing_cases


class ConsumerChartTests(unittest.TestCase):
    def test_packed_vectors_change_only_candidate_low_bits(self):
        high = np.array([[0x12, 0x34, 0x56, 0x78, 0x9A, 0xBC]], dtype=np.uint8)
        packed10 = packed_row(high, 32, 'packed10')[0]
        baseline12 = packed_row(high, 32, 'paired12-le')[0]
        np.testing.assert_array_equal(packed10[:10], [0x12, 0x34, 0x56, 0x78, 0xAA, 0x9A, 0xBC, 0, 0, 0xA])
        np.testing.assert_array_equal(baseline12[:9], [0x22, 0x21, 0x34, 0x62, 0x25, 0x78, 0xA2, 0x29, 0xBC])
        changed10 = packed_row(high, 32, 'packed10', 1)[0]
        changed12 = packed_row(high, 32, 'paired12-le', 1)[0]
        np.testing.assert_array_equal(np.flatnonzero(packed10 ^ changed10), [4, 9])
        np.testing.assert_array_equal(np.flatnonzero(baseline12 ^ changed12), [0, 1, 3, 4, 6, 7])

    def test_split_tail_moves_to_aligned_offset_without_changing_high_prefix(self):
        high = np.full((2, 18), 0x80, dtype=np.uint8)
        baseline = packed_row(high, 48, 'split12')
        aligned = packed_row(high, 48, 'split12-aligned')
        changed = packed_row(high, 48, 'split12-aligned', 1)
        for fixture in (baseline, aligned, changed):
            np.testing.assert_array_equal(fixture[:, :18], high)
        np.testing.assert_array_equal(baseline[0, 18:27], [0x22] * 9)
        np.testing.assert_array_equal(aligned[0, 18:32], [0xA6] * 14)
        np.testing.assert_array_equal(aligned[0, 32:41], [0x22] * 9)
        np.testing.assert_array_equal(changed[0, 32:41], [0x33] * 9)

    def test_decisive_matrix_is_subset(self):
        decisive = set(packing_cases(False))
        exploratory = set(packing_cases(True))
        self.assertLess(decisive, exploratory)
        self.assertIn(('format', 'byte', 0, None, True), decisive)
        self.assertIn(('C-lower-half', 'byte', 0, 'lower', False), decisive)
