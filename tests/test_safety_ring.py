"""Public trace mutations and isolated byte-order controls. No master required."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import check_safety_ring as ring
    from safety_ring import C_OFFSET, decode, replay_writes, source


class SafetyRingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = json.loads(ring.TRACE.read_text())

    def test_builds_match_in_common_intervals(self):
        self.assertEqual(self.records.keys(), ring.ENDS.keys())
        for build, record in self.records.items():
            self.assertEqual(build, record['build'])
            ring.validate(record)
        primary = self.records['C1.70']['cases']
        for name, result in self.records['C1.62']['cases'].items():
            for field in ('turns', 'cards'):
                self.assertEqual(result[field], primary[name][field][:len(result[field])])
            if name in ('freeze', 'late'):
                self.assertEqual(result['proof'], primary[name]['proof'])

    def reject(self, name, tick, field, value):
        record = deepcopy(self.records['C1.70'])
        row = record['cases'][name]['turns'][tick-3]
        self.assertEqual(row[0], tick)
        self.assertNotEqual(row[field], value)
        row[field] = value
        with self.assertRaises(AssertionError):
            ring.validate(record)

    def test_refill_and_signal_are_not_rendering(self):
        self.reject('late', 4, 14, [1, 4, 4, 1])
        self.reject('late_new', 5, 2, '0xcece6000')
        self.reject('defer', 6, 17, [5, True, 5])
        self.reject('early', 9, 5, 0)
        self.reject('late', 9, 7, -2)
        self.reject('late', 13, 8, [0, 0, 0, 0])

    def test_distinguish_source_write_reuse_and_change(self):
        self.reject('fixed', 4, 4, 4524)
        self.reject('early', 31, 12, [12, 1, True])
        self.reject('early', 32, 12, [13, 0, False])
        self.reject('fixed', 33, 8, [1620, 0, 0, 0])
        self.reject('early', 33, 10, 3)
        self.reject('twin', 33, 11, True)
        self.reject('early', 64, 16, [3, 0])

    def test_w6_torn_content_and_frozen_cache(self):
        self.reject('early', 11, 17, [10, True, 10])
        self.reject('early', 12, 17, [11, False, 11])
        self.reject('freeze', 12, 13, [])
        self.reject('freeze', 12, 13, [['0xd003f000', '0xd00d6600', 176536, 0]])
        self.reject('freeze', 50, 11, True)
        self.reject('freeze', 51, 17, [10, True, 10])
        self.reject('freeze', 52, 17, [10, False, 10])
        self.reject('fixed', 11, 13, [['0xcfd05800', '0xcff54400', 1, 0]])

    def test_two_plane_overlay_clips_spans_in_order(self):
        # Both endpoints straddle an active boundary; a gap write is irrelevant.
        before = (b'abcd', b'ef')
        last = 100+C_OFFSET
        writes = [(99, b'XYZ'), (103, b'01'), (108, b'?'), (last-1, b'hi'), (100, b'k')]
        self.assertEqual(replay_writes(100, before, writes), (b'kZc0', b'if'))
        self.assertEqual(replay_writes(100, before, writes[::-1]), (b'YZc0', b'if'))
        self.assertEqual(before, (b'abcd', b'ef'))

    def test_same_zero_pair_different_w3_assignment(self):
        self.reject('zero_late', 9, 18, [0, 1])
        self.reject('zero_early', 9, 2, '0xce000000')
        self.reject('zero_new', 9, 17, [9, True, 9])
        self.reject('zero_early', 9, 17, None)
        self.reject('zero_new', 8, 14, [1, 4, 4, 1])

    def test_slate_is_not_the_body(self):
        original, twin = source(3), source(33, twin=True)
        self.assertFalse((original == twin).all())
        self.assertTrue((original[4:-4, 4:-4] == twin[4:-4, 4:-4]).all())
        for tick in (3, 10, 33, 64):
            line = (source(tick)[4, 4:]//64).astype('uint8').tobytes()
            self.assertEqual(decode(line), tick)
        self.assertIsNone(decode(bytes(480)))
