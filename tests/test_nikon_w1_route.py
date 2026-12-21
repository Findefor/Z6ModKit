"""Synthetic counterexamples for W1 pointer-selection provenance."""

from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_w1_route as route


def pc(prefix, *fields, values):
    return ' '.join([prefix, *fields, *(f'{values.get(i, 0):08x}' for i in range(15))])


def log(*, ns=123, queued=True):
    pointer, y, pool = 0xc2d2db08, 0x950fc000, 0xc235ec10
    mirror, job = 0xc237815c, 0xc235f334
    branch = pc('RU', '102ce45a', values={0: pool+0x70, 13: 0xc5414780}) if queued else \
        pc('RU', '102ce452', values={1: pool, 13: 0xc5414780})
    return [
        pc('RU', '10264cfc', values={2: job+4, 13: 0xc54147a8}),
        branch,
        pc('RU', '102ce466', values={4: pool, 5: pointer, 13: 0xc5414780}),
        pc('RU', '10264e98', values={0: pointer, 1: job+0x10, 5: job+4, 13: 0xc5414790}),
        pc('RU', '102bf070', values={0: 9, 1: 1, 3: job}),
        pc('RU', '102bf7ce', values={0: 1, 1: job+0x738, 3: mirror, 4: 3, 5: pointer, 6: mirror+0xc0}),
        pc('RU', '102bf7d0', values={0: 1, 1: job+0x738, 3: mirror, 4: 3, 5: y, 6: mirror+0xc0}),
        pc('RP', str(ns), '23c4', f'{y:08x}', '103bf8d4', values={
            0: 1, 1: 3, 2: mirror, 3: 0x201023c4, 4: mirror+0xc0, 5: y, 6: 9, 7: job,
        }),
        f'RS set {ns} 23c4 4 {y:x}',
    ]


class RouteTest(unittest.TestCase):
    def test_pointer_and_pool_path_not_just_aligned_mmio_value(self):
        turn = dict(programmed=123, row=7, turn=56, y=0x950fc000)
        rows = log()
        report = route.publication(rows, 'C1.70', turn)
        self.assertEqual(report['pool_route'], ('pool+70', 0xc235ec10))
        self.assertEqual(report['descriptor'], 0xc2d2db08)
        bad_return = rows[:2]+[rows[2].replace('c2d2db08', 'c2d2d940')]+rows[3:]
        with self.assertRaises(ValueError):
            route.publication(bad_return, 'C1.70', turn)

    def test_equal_pointer_requires_fresh_route_load_and_shadow(self):
        first = dict(programmed=122, row=7, turn=55, y=0x950fc000)
        second = dict(first, programmed=123, turn=56)
        a, b = log(ns=122), log(queued=False)
        # The next builder may prepare pointers before the previous shadow reaches MMIO.
        for sequence in (a+b, a[:7]+b[:4]+a[7:]+b[4:], a[:6]+b[:4]+a[6:]+b[4:]):
            results = [route.publication(sequence, 'C1.70', turn) for turn in (first, second)]
            self.assertEqual([r['pool_route'][0] for r in results], ['pool+70', 'replenish'])
        with self.assertRaises(ValueError):
            route.publication(a+b+b[-2:], 'C1.70', second)
        for dropped in ((5, 6), (0,), (1,), (2,), (3,), (4,), (5,), (6,), (7,), (8,)):
            with self.subTest(dropped=dropped), self.assertRaises(ValueError):
                route.publication(a+[line for i, line in enumerate(b) if i not in dropped], 'C1.70', second)
        with self.assertRaises(ValueError):
            route.publication(a[:5]+b[:4]+a[5:]+b[4:], 'C1.70', first)
        for bad in (a[:7]+b[:4]+a[7:]+b[7:], a[:7]+b[:4]+a[8:]+b[4:]):
            with self.assertRaises(ValueError):
                route.publication(bad, 'C1.70', second)

    def test_interleaved_pool_call_on_another_stack_is_not_this_return(self):
        rows = log()
        other = [pc('RU', '102ce452', values={1: 0xc235ec10, 13: 0xc533b7d0}),
                 pc('RU', '102ce466', values={4: 0xc235ec10, 5: 0xc2d2db08, 13: 0xc533b7d0})]
        turn = dict(programmed=123, row=7, turn=56, y=0x950fc000)
        self.assertEqual(route.publication(rows[:2]+other+rows[2:], 'C1.70', turn)['pool_route'][0], 'pool+70')
        with self.assertRaises(ValueError):
            route.publication(rows[:2]+other+rows[3:], 'C1.70', turn)

    def test_baseline_cannot_be_same_path_or_log_bytes(self):
        with self.assertRaisesRegex(ValueError, 'same capture path'):
            route.replay(Path('capture'), Path('unused/../capture'))
        with patch.object(route, 'check', return_value=({'log_sha256': 'copy'}, {'host': 'PASS'})), \
                patch.object(route.fidelity, 'capture', return_value={'log_sha256': 'copy'}), \
                self.assertRaisesRegex(ValueError, 'same capture log'):
            route.replay(Path('capture'), Path('renamed-copy'))
