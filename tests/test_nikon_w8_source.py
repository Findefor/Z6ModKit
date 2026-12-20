"""Synthetic counterexamples for the packed descriptor and watch join."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_w8_source import publication


def log(value=0xc2d06931, descriptor=0xc2d06920, *, build='C1.70', ns=123):
    def pc(prefix, *fields, values):
        regs = [values.get(i, 0) for i in range(15)]
        return ' '.join([prefix, *fields, *(f'{r:08x}' for r in regs)])

    if build == 'C1.62':
        allocator, copier, callback = '101188e0', '102ce190', 0x102cd3a5
        publish, packed, mmio = '102becbc', '102bf3f2', '103beb38'
        staging, pool, mirror, offset = 0xc235c70c, 0xc235be00, 0xc23754dc, 0x2320
    else:
        allocator, copier, callback = '10118914', '102ce544', 0x102cd759
        publish, packed, mmio = '102bf070', '102bf7a6', '103bf8d4'
        staging, pool, mirror, offset = 0xc235f34c, 0xc235ea40, 0xc237815c, 0x2220
    return [
        pc('RU', allocator, values={0: value, 4: descriptor+0x28}),
        f'RW 0 {allocator} {descriptor+0x2c:08x} 4',
        pc('RU', copier, values={0: descriptor, 1: staging, 2: callback, 4: pool}),
        pc('RU', publish, values={0: 9}),
        pc('RU', packed, values={0: 8, 1: staging, 4: 1, 5: mirror, 6: value}),
        pc('RP', str(ns), f'{offset:x}', f'{value:08x}', mmio, values={
            0: 8, 2: mirror, 3: 0x20100000+offset, 4: mirror, 5: value, 6: 9,
        }),
        f'RS set {ns} {offset:x} 4 {value:x}',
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

    def test_regression_joins_each_word_and_checks_build_specific_instruction(self):
        a, b = 0xc2d28300, 0xc2d0fc78
        first = dict(w8_set=123, row=4, turn=37, w8=a+0x11, wrote=False)
        second = dict(w8_set=456, row=4, turn=69, w8=b+0x11, wrote=False)
        rows_a = log(first['w8'], a, build='C1.62')
        rows_b = log(second['w8'], b, build='C1.62', ns=456)
        mixed = rows_a[:2]+rows_b[:2]+rows_a[2:]+rows_b[2:]
        results = [publication(mixed, 'C1.62', turn, require_allocator=True) for turn in (first, second)]
        self.assertEqual([r['descriptor_word'] for r in results], [a+0x2c, b+0x2c])
        for bad in (rows_a+rows_b[2:], rows_a+[line.replace('101188e0', '10118914') for line in rows_b],
                    rows_a+rows_b[:2]+[f'RW 0 10118000 {b+0x2d:08x} 1']+rows_b[2:]):
            with self.assertRaises(ValueError):
                publication(bad, 'C1.62', second, require_allocator=True)
