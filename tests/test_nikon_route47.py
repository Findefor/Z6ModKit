from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_route47 as route


class Selected(unittest.TestCase):
    def events(self):
        yield '5 R47 set 3 2304 4 9107e000'
        yield '5 R47 cpu 1 103bf8d4 20102304 4'
        yield '7 R47 channel 8 0 28 1 3 2001c7e0 84000'
        for index, off in enumerate([4]+list(range(8))):
            active = off == 4
            yield '7 R47 take 8 0 29 %d %x 2001c7e0 84000 32 0 %x%s' % (
                int(index != 0), 0x2200+64*off, 0x9107e000 if active else 0, ' 0'*14)
            yield '7 R47 path 53 0 1 -1 0 window 8 outside DRAM or implausible: plane 0 0'
            yield '7 R47 path 54 0 -1 -1 0 window 2 outside DRAM or implausible'
        yield '7 R47 irq 8 7bc 71 71 71 7bc 1'

    def setUp(self):
        self.lines = list(self.events())

    def parse(self, lines):
        return route.parse(lines, 1, 0x103bf8d4)

    def test_irq_not_write_or_proof_of_window(self):
        _, ticks, irq = self.parse(self.lines)
        scheduled, *sweeps = ticks[8, 0]
        self.assertEqual(len(sweeps), 8)
        self.assertEqual(irq[8][-1], 1)
        self.assertFalse(scheduled['runs'])
        self.assertEqual(scheduled['paths'][54][1], -1)
        self.assertIn('window 2', scheduled['paths'][54][-1])

    def test_missing_early_late_or_wrong_witness(self):
        for i in [0, 1, 2, 3, -1]:
            with self.subTest(i=i), self.assertRaises(ValueError):
                lines = list(self.lines)
                del lines[i]
                self.parse(lines)
        for i, a, b in [(1, '04 4', '08 4'), (3, '9107e000', '9107f000'), (3, '29 0', '29 1'),
                        (3, '2300', '2380'), (2, '28 1', '28 0')]:
            lines = list(self.lines)
            lines[i] = lines[i].replace(a, b)
            with self.subTest(b=b), self.assertRaises(ValueError):
                self.parse(lines)

    def test_same_address_is_not_a_generation(self):
        cmd = (0, 1, 2, 1920, 1080, 1920, 1920, 1080, 540, 0)
        runs = [(1, 7, cmd), (4, 12, cmd)]
        self.assertEqual(route.before(runs, [1, 2], 3), [(1, 7)])
        self.assertFalse(route.before(runs[1:], [1, 2], 3))
        self.assertFalse(route.before(runs, [1, 3], 8))
        self.assertFalse(route.complete(cmd[:-2]+(0, 0), 1, 2))
        self.assertFalse(route.complete(cmd[:-1]+(1,), 1, 2))

    def test_boot_manifest_uses_unique_primary_name(self):
        from check_nikon_avc46_tags import points_seal
        primary = 'a'*64+'  my run/points.log\n'
        extra = 'b'*64+'  my run/route.log\n'
        for data in (primary, primary+extra, extra+primary):
            self.assertEqual(points_seal(data), 'a'*64)
        for data in (extra, primary+primary, primary.replace('points.log', 'oldpoints.log')):
            with self.assertRaises(ValueError):
                points_seal(data)

    def test_same_geometry_wrong_output(self):
        lines = list(self.lines)
        lines.insert(6, '7 R47 run 8 54 2 0 1 2 1920 1080 1920 1920 1080 540 0 w2')
        with self.assertRaises(ValueError):
            self.parse(lines)

    def test_unequal_normalized_contract(self):
        for diffs, tail in [(0, 1), (1, 0)]:
            delta = dict(contract=dict(common_differences=diffs, tail=tail))
            with patch.object(route.avc, 'compare', return_value=delta), self.assertRaises(ValueError):
                route.exact({}, {})
