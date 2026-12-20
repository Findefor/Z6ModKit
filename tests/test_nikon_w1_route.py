"""Synthetic counterexamples for W1 pointer-selection provenance."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_w1_route import publication


def log():
    def pc(prefix, *fields, values):
        return ' '.join([prefix, *fields, *(f'{values.get(i, 0):08x}' for i in range(15))])

    pointer, y, pool = 0xc2d2db08, 0x950fc000, 0xc235ec10
    mirror = 0xc237815c
    return [
        pc('RU', '102ce45a', values={0: pool+0x70}),
        pc('RU', '102ce466', values={4: pool, 5: pointer}),
        pc('RU', '10264e98', values={0: pointer, 1: 0xc235f344}),
        pc('RU', '102bf7ce', values={0: 1, 1: 0xc235fa6c, 4: 3, 5: pointer, 6: mirror+0xc0}),
        pc('RU', '102bf7d0', values={0: 1, 1: 0xc235fa6c, 4: 3, 5: y, 6: mirror+0xc0}),
        pc('RP', '123', '23c4', f'{y:x}', '103bf8d4', values={
            0: 1, 1: 3, 2: mirror, 3: 0x201023c4, 4: mirror+0xc0, 5: y, 6: 9,
        }),
        f'RS set 123 23c4 4 {y:x}',
    ]


class RouteTest(unittest.TestCase):
    def test_pointer_and_pool_path_not_just_aligned_mmio_value(self):
        turn = dict(programmed=123, row=7, turn=56, y=0x950fc000)
        rows = log()
        report = publication(rows, 'C1.70', turn)
        self.assertEqual(report['pool_route'], ('pool+70', 0xc235ec10))
        self.assertEqual(report['descriptor'], 0xc2d2db08)
        for bad in (rows[:2]+rows[3:], rows[:3]+rows[4:],
                    rows[:1]+[rows[1].replace('c2d2db08', 'c2d2d940')]+rows[2:]):
            with self.assertRaises(ValueError):
                publication(bad, 'C1.70', turn)
