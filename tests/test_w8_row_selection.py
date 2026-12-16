"""Separate ring programming, the active output and actual coded pictures."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import check_w8_row_selection as observe


class RowSelection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(observe.TRACE.read_text())

    def test_reference(self):
        observe.validate(self.data)

    def test_two_banks_and_reuse(self):
        registers = {}
        for record in ('10 2284 4 8d673000', '15 22a0 4 edb82c00', '25 23e0 4 ef5a6a00'):
            observe.program(registers, ('RS set '+record).split())
        row = 'RS take 30 0 3 2 8d673000 0 0 0 edb82c00'.split()
        x = observe.select(registers, row, 3)
        self.assertEqual(x['latest'], [7, 25, 'ef5a6a00'])
        repeated = [*row[:4], '11', *row[5:]]
        self.assertEqual(observe.select(registers, repeated, 11)['set_ns'], 15)
        for alternate in (row[:-1]+['ef5a6a00'], row[:5]+['7']+row[6:]):
            with self.assertRaises(AssertionError):
                observe.select(registers, alternate, 3)
        observe.program(registers, 'RS set 26 22a0 4 ed2aec00'.split())
        with self.assertRaises(AssertionError):
            observe.select(registers, row, 3)

    def test_nearest_address_is_not_a_write(self):
        turns = {10: dict(ns=6, W1='8d339800'), 11: dict(ns=12, W1='8d673000')}
        slot = [[1, '8d673000'], [2, '8d872e00']]
        self.assertEqual(observe.adjacent(turns, 10, slot), 11)
        for target in ('8d673000', '8d339800'):
            turns[10]['W1'] = target
            turns[11]['W1'] = target
            with self.assertRaises(AssertionError):
                observe.adjacent(turns, 10, slot)

    def test_partial_overwrite_and_bounds(self):
        pair = ['8d673000', '8d872e00']
        lo, hi = int(pair[0], 16), int(pair[1], 16)+1036800
        observe.disjoint([(2, 1, lo, hi), (3, 3, lo-1, lo), (4, 4, hi, hi+1),
                          (6, 1, lo, hi)], 2, 5, pair)
        for event in [(3, 1, lo, lo+1), (2, 3, hi-1, hi+1), (5, 6, lo-1, lo+1)]:
            with self.assertRaises(AssertionError):
                observe.disjoint([event], 2, 5, pair)

    def test_reject_false_joins(self):
        for name, pos, key, wrong in [('good', 0, 'written', 3), ('good', 4, 'mark', 59),
                                      ('mixed', 0, 'source', 13), ('mixed', 3, 'cached', True),
                                      ('unshifted', 0, 'written', 11), ('unshifted', 1, 'source', 23),
                                      ('base162', 1, 'written', 25), ('check162', 0, 'written', 13),
                                      ('check162', 1, 'row', 6), ('good', 1, 'latest', 'edb82c00'),
                                      ('complement', 1, 'mark', 23), ('unshifted', 0, 'delta_us', -35979)]:
            data = deepcopy(self.data)
            data[name]['reads'][pos][key] = wrong
            with self.subTest(case=name, field=key), self.assertRaises(AssertionError):
                observe.validate(data)

    def test_missing_tick_and_tail(self):
        for key, wrong in [('coded', 50), ('shown', 48), ('takes', 62), ('holes', [18, 50])]:
            data = deepcopy(self.data)
            data['good'][key] = wrong
            with self.assertRaises(AssertionError):
                observe.validate(data)
