"""Boundary checks for the stage-48 historical interval audit."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_nef48_side as side


class SideIntervals(unittest.TestCase):
    def test_padding_is_not_a_write(self):
        span = (1000, 10, 4, 2)
        self.assertEqual(side.written_before(1009, *span), 4)
        self.assertEqual(side.written_before(1012, *span), 6)
        self.assertEqual(side.written_before(1032, *span), 8)

    def test_same_time_partial_uv(self):
        y = 0xeaa20000
        stores = [
            (8, 200, 'W3', [(y, 4, 4, 1)]),
            (10, 200, 'W4', [(y+side.PLANE, 1, 1, 1), (y+side.GAP-1, 4, 4, 1)]),
            (11, 300, 'W2', [(y, 2880, 2880, 1080), (y+side.GAP, 2880, 2880, 1080)]),
        ]
        first_y, first_uv = side.overlap(y, 9, stores)
        self.assertEqual((first_y['line'], first_y['bytes']), (11, side.PLANE))
        self.assertEqual((first_uv['line'], first_uv['bytes']), (10, 3))

    def test_same_address_different_epoch(self):
        lines = [
            'TP 1 iip 0 0',
            'FC 1 side47 0 c235e300 c235f72c 0 4 c235f338 0 0',
            'R47 set 2 2208 4 eaa20000',
            'R47 cpu 1 103bf8d4 20102208 4',
            'R47 set 3 2220 4 edb82c00',
            'R47 cpu 1 103bf8d4 20102220 4',
            'R47 take 4 0 1 0 2200 2001c7e0 84000 3 0 0 eaa20000 0 0 0 0 0 edb82c00 0 0 0 0 0 0 0',
            'R47 set 5 2208 4 eaa20000',
            'R47 cpu 1 103bf8d4 20102208 4',
        ]
        selected = side.publication(lines, 'C1.70', 4)
        self.assertEqual(selected[1]['dst']['end_ns'], 5)
        lines[3] = 'R47 cpu 1 103bf8d4 20102248 4'
        with self.assertRaisesRegex(ValueError, 'unbound ring store'):
            side.publication(lines, 'C1.70', 4)


if __name__ == '__main__':
    unittest.main()
