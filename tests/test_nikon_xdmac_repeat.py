import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_xdmac_repeat as xd


class RepeatTests(unittest.TestCase):
    def setUp(self):
        self.start = 'Case: C1.70 record'
        self.target = 'XD ' + xd.MODE + ' 0 4 0 0000000000000000 ffffffffffffffff'
        self.extra = 'XD 0 11109003 04008fe0 fd546440 00016320 00030f04 00030f00 00000000 0 0 0'
        self.copy = 'XD 2 11109003 bf700000 8cdb7dba 00010e00 00030f00 00030f00 00000000 0 0 0'

    def test_same_go_not_same_source_control(self):
        rows = [self.start, self.copy, self.target, self.extra]
        self.assertEqual(xd.survey(rows, 'C1.70', False)['other_linear_mode'], 1)
        for mutated in (rows+[self.target], rows[:2]+rows[3:], rows[:-1],
                        [self.start, self.target, self.extra],
                        [self.start, self.copy, self.target, self.extra.replace('8fe0', '8fe8')],
                        [self.start, self.copy, self.target.replace('30f04', '30f00'), self.extra],
                        [self.target]+rows, rows+[self.start]):
            with self.assertRaises(ValueError):
                xd.survey(mutated, 'C1.70', False)

    def test_repeat_requires_new_read_status_and_actual_slice(self):
        row = 'XD ' + xd.MODE + ' 1 0 0 0000000000000000 0000000000000000'
        xd.survey([self.start, row], 'C1.70', True)
        for wrong in (row[:-1]+'f', row.replace(' 1 0 0 ', ' 1 4 0 '), self.target):
            with self.assertRaises(ValueError):
                xd.survey([self.start, wrong], 'C1.70', True)

    def test_observer_projection_keeps_event_order_and_requires_warning(self):
        stock = [self.start, 'TP start', xd.WARNING, 'TP end']
        projection = xd.projection(stock, False)
        self.assertEqual(projection, xd.projection([self.start, 'TP start', self.target, 'TP end'], True))
        self.assertNotEqual(projection, xd.projection([self.start, 'TP end', self.target, 'TP start'], True))
        self.assertNotEqual(projection, xd.projection([self.start, self.target, 'TP start', 'TP end'], True))
        for lines, flag in [(stock, True), (stock+[xd.WARNING], False), (projection[0], False)]:
            with self.assertRaises(ValueError):
                xd.projection(lines, flag)

    def test_no_join_to_self(self):
        here = Path.cwd()
        with self.assertRaisesRegex(ValueError, 'self-comparison'):
            xd.compare(here, here/'..'/here.name, here/'other', 'C1.70')

    def test_assigned_is_not_zero_extended_and_pts_is_not_poc(self):
        samples = [dict(dts=i*1001, pts=i*1001 if i == 0 else None, poc=2*i, idr=i == 0)
                   for i in range(3)]
        video = dict(ctts=dict(rows=[(0, 3003), (1, 0)], version=0, assigned=1),
                     stts=[(3, 1001)], timescale=30000, elst=dict(rows=[(3003, 1001, 1, 0)]),
                     samples=samples)
        self.assertEqual(xd.clocks(video, 3, False), 1)
        samples[1]['pts'] = 1001
        with self.assertRaisesRegex(ValueError, 'PTS'):
            xd.clocks(video, 3, False)
        video['ctts'].update(rows=[(1, 3003), (2, 0)], assigned=3)
        samples[0]['pts'], samples[2]['pts'] = 3003, 2002
        self.assertEqual(xd.clocks(video, 3, True), 3)
        for key in ('poc', 'dts', 'pts'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                bad = dict(video, samples=samples[:2]+[dict(samples[2], **{key: 0})])
                xd.clocks(bad, 3, True)
