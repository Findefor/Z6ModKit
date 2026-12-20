"""Synthetic counterexamples for the packed descriptor and watch join."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_w8_source import publication


def log(value=0xc2d06931):
    def pc(prefix, *fields, values):
        regs = [values.get(i, 0) for i in range(15)]
        return ' '.join([prefix, *fields, *(f'{r:08x}' for r in regs)])

    return [
        pc('RU', '10118914', values={0: value, 4: 0xc2d06948}),
        'RW 0 10118914 c2d0694c 4',
        pc('RU', '102ce544', values={0: 0xc2d06920, 1: 0xc235f34c, 2: 0x102cd759, 4: 0xc235ea40}),
        pc('RU', '102bf070', values={0: 9}),
        pc('RU', '102bf7a6', values={0: 8, 1: 0xc235f34c, 4: 1, 5: 0xc237815c, 6: value}),
        pc('RP', '123', '2220', f'{value:08x}', '103bf8d4', values={
            0: 8, 2: 0xc237815c, 3: 0x20102220, 4: 0xc237815c, 5: value, 6: 9,
        }),
        f'RS set 123 2220 4 {value:x}',
    ]


class SourceTest(unittest.TestCase):
    def test_exact_last_word_not_any_prior_matching_store(self):
        turn = dict(w8_set=123, row=0, turn=41, w8=0xc2d06931, wrote=False)
        rows = log()
        report = publication(rows, 'C1.70', turn, require_allocator=True)
        self.assertEqual(report['descriptor_word'], 0xc2d0694c)
        self.assertEqual(report['mirror'], 0xc237817c)
        self.assertEqual(report['allocator']['return_pointer'], 0xc2d06950)
        for bad in (rows[:2]+['RW 0 10118000 c2d0694e 2']+rows[2:], rows[1:],
                    rows[:3]+rows[4:5]+rows[3:4]+rows[5:], rows[:2]+rows[3:]):
            with self.assertRaises((ValueError, AssertionError)):
                publication(bad, 'C1.70', turn, require_allocator=True)

    def test_aligned_word_uses_same_copy_path(self):
        value = 0xedb82c00
        turn = dict(w8_set=123, row=0, turn=42, w8=value, wrote=True)
        self.assertEqual(publication(log(value)[2:], 'C1.70', turn)['value'], value)
