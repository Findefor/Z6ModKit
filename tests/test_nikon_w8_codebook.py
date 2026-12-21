import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_w8_codebook as book


class CodebookTests(unittest.TestCase):
    def test_each_site_has_all_codes_without_neighbor_changes(self):
        p = book.p
        raw = book.targets()
        q = raw[4:4+p.H, 4:4+p.W].reshape(p.H//2, 2, p.W//2, 2).transpose(0, 2, 1, 3).reshape(-1, 4)
        for site, values in enumerate(q[:20480].reshape(5, 4096, 4)):
            for lane in range(4):
                expected = np.arange(4096) if site in (4, lane) else np.arange(4096) & 4080
                np.testing.assert_array_equal(values[:, lane], expected)
        np.testing.assert_array_equal(q[20480:], q[:-20480])

    def test_joint_not_product_and_no_pooling(self):
        a = np.arange(book.p.COLD_Y//4) % 16
        values = np.column_stack([a % 2, a % 2, a // 2])
        totals = book.census(values)
        self.assertEqual(totals['00']['joint'], {'16': 256})
        self.assertEqual(totals['all']['C0'], {'2': 256})
        values[-1, 0] ^= 1
        with self.assertRaisesRegex(ValueError, 'replicated'):
            book.census(values)
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            book.census(values[:-1])

    def test_do_not_drop_nonuniform_luma_or_chroma(self):
        frame = bytearray(book.p.COLD_FRAME)
        frame[-2:] = b'\x77\x24'
        self.assertEqual(book.tuples(frame)[-1].tolist(), [0, 119, 36])
        frame[book.p.COLD_Y - 1] = 1
        with self.assertRaisesRegex(ValueError, 'luma'):
            book.tuples(frame)
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            book.tuples(frame[:-1])
