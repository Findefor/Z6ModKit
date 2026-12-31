from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_route47_side as side


def frame(turn, y, window=2, pitch=1920):
    rows = np.zeros(1620, dtype=side.EVENT)
    rows['ns'] = 100*turn
    rows['dev'] = turn+3
    rows['turn'] = turn
    rows['kind'] = side.STORE+window
    rows['size'] = 1920
    rows['addr'][:1080] = y+np.arange(1080)*pitch
    rows['addr'][1080:] = y+0x33b900+np.arange(540)*pitch
    return rows


class Side(unittest.TestCase):
    def test_padding_is_not_payload(self):
        rows = frame(55, 0xec3fc800, pitch=2880)
        self.assertEqual(side.verify_rows(rows, 2, 2880, 58, 55), (0xec3fc800, 0xec738100))
        for field, index in [('size', 600), ('ns', 3), ('kind', 1080), ('turn', 0),
                             ('addr', 1079), ('addr', 1619), ('dev', 99)]:
            changed = rows.copy()
            changed[index][field] += 1
            with self.subTest(field=field, index=index), self.assertRaises(ValueError):
                side.verify_rows(changed, 2, 2880, 58, 55)
        with self.assertRaises(ValueError):
            side.verify_rows(rows[:-1], 2, 2880, 58, 55)

    def test_window_not_gap(self):
        rows = frame(3, 0xeaa20000, 3)
        side.verify_rows(rows, 3, 1920, 6, 3)
        with self.assertRaises(ValueError):
            side.verify_rows(rows, 2, 1920, 6, 3)

    def test_partial_overwrite_and_same_clock(self):
        data = np.zeros(5, dtype=side.EVENT)
        data['addr'] = [100, 95, 120, 119, 97]
        data['size'] = [20, 5, 1, 2, 4]
        data['kind'] = side.STORE+4
        hit = side.first_hit(data, 0, 100, 20)
        self.assertEqual((hit['order'], hit['owner']), (3, 4))
        self.assertEqual(side.first_hit(data, 3, 100, 20)['order'], 4)
        self.assertIsNone(side.first_hit(data, 4, 100, 20))

    def test_consecutive_not_adjacent_available(self):
        rows = np.concatenate([frame(n, addr) for n, addr in (
            (8, 0xeaa20000), (9, 0xeaa20000), (10, 0xeb097200), (12, 0xeaa20000))])
        devs = {n+3: (n, 100*n-1) for n in range(8, 13)}
        result = side.census(rows, 790, 1300, devs)
        self.assertEqual((result['consecutive'], result['same'], result['missing']), (2, [8], [11]))
        self.assertEqual(result['y_hit'], result['c_hit'])
        self.assertEqual(result['c_hit'], [8])
        with self.assertRaises(ValueError):
            side.census(np.delete(rows, 1689), 790, 1300, devs)

    def test_post_stop_not_preview(self):
        gates = [('pool', 10, {'mode': 10}), ('accepted', 12, {}), ('w8_gate', 14,
                 {'video': [4, 1, 4], 'flags': 1, 'depth': 0, 'path': 0}),
                 ('finished', 18, {}), ('pool', 20, {'mode': 11}), ('w8_gate', 21,
                 {'video': [4, 1, 4], 'flags': 5, 'depth': 0, 'path': 0})]
        timeline = [dict(tag=k, time_ns=t*1000000, state=s) for k, t, s in gates]
        lines = ['PX 15 path 1 2 a b 1920 1080 1920 1920', 'PX 22 path 1 2 a b 1920 1080 2880 2880']
        with patch.object(side, 'archive', return_value=(lines, timeline)):
            self.assertEqual(side.restart_control(None, None)['wide_ms'], 22)
            lines.insert(0, 'PX 16 path 2 2 a b 1920 1080 2880 2880')
            with self.assertRaises(ValueError):
                side.restart_control(None, None)

    def test_slot_postload_not_source_pointer(self):
        before = [2, 200, 4, 600, 2, 664, 304, 44]
        after = [2, 200, 4, 600, 2, 664, 0xeaa20000, 44]
        self.assertEqual(side.slot_y(before, after, 304, 1), 0xeaa20000)
        with self.assertRaises(ValueError):
            side.slot_y(before, after, 200, 0)
        after[-1] += 1
        with self.assertRaises(ValueError):
            side.slot_y(before, after, 304, 1)

    def test_failure_before_window_assignment(self):
        row = '1 R47 path 54 0 -1 -1 0 window 2'.split()
        self.assertEqual(side.failure_window(row, []), 2)
        with self.assertRaises(ValueError):
            side.failure_window(row, ['run'])
        row[5] = '2'
        with self.assertRaises(ValueError):
            side.failure_window(row, [])
        row[9] = '8'
        self.assertEqual(side.failure_window(row, []), 8)

    def test_no_generation_borrowed_from_pass(self):
        pair = dict(ns=900, turn=9, dev=12, w8='edb82c00', cache='14',
                    y='0xeaa20000', c='0xead5b900')
        w1 = dict(time=900, raw_candidate=9, marker=9, status='no_same_develop_store',
                  bus=dict(turn=9, develop=12, base='edb82c00', cached=True, bytes=[5343106]+[0]*8))
        job = dict(raw=9, address='85d1b800', hashes=['digest'])
        observed = dict(time=900, dev=12, y=pair['y'], c=pair['c'], end=1660)
        side.join_pair(pair, w1, job, 'nlog', observed)
        self.assertEqual((pair['pass_fe'], pair['pass_profile']), (9, 'nlog'))
        self.assertEqual((pair['source_fe'], pair['source_profile']), (None, None))
        w1['status'] = 'matched_scope'
        side.join_pair(pair, w1, job, 'nlog', observed)
        self.assertEqual((pair['source_fe'], pair['source_profile']), (9, 'nlog'))
        for wrong in [dict(dev=11), dict(c='0xead5b901'), dict(time=901)]:
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                side.join_pair(pair, w1, job, 'nlog', dict(observed, **wrong))
        with self.assertRaises(ValueError):
            side.join_pair(pair, w1, job, 'nlog', None)
        with self.assertRaises(ValueError):
            side.join_pair(pair, dict(w1, marker=8), job, 'nlog', observed)
        w1['bus']['bytes'][1] += 1
        with self.assertRaises(ValueError):
            side.join_pair(pair, w1, job, 'nlog', observed)

    def test_unwatched_and_independent_planes(self):
        f = dict(y_first=dict(order=300), c_first=dict(order=301))
        self.assertEqual(side.coverage(f, None), ['BLOCKED', 'BLOCKED'])
        self.assertEqual(side.coverage(f, dict(end=300)), ['overwritten', 'no_watched_hit'])
        self.assertEqual(side.coverage(f, dict(end=301)), ['overwritten', 'overwritten'])

    def test_duplicate_row_and_missing_chroma(self):
        original = frame(8, 0xeaa20000)
        for i in (0, 900, 1080, 1111):
            rows = original.copy()
            rows['addr'][i] = rows['addr'][i+1]
            with self.subTest(i=i), self.assertRaises(ValueError):
                side.verify_rows(rows, 2, 1920, 11, 8)
        with self.assertRaises(ValueError):
            side.verify_rows(original[:1080], 2, 1920, 11, 8)
