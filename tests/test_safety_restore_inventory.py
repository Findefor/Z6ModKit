"""Public coverage/oracle controls on synthetic data. No EX or camera required."""

from dataclasses import replace
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import check_safety_restore_inventory as inv


class InventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, _, cls.rows = inv.inputs()
        cls.report = inv.run()
        cls.goal = inv.fixture()

    def test_exhaustive_subsets_against_independent_parent_criterion(self):
        subsets = inv.subsets(self.rows)
        self.assertEqual(len({tuple(s['ids']) for s in subsets}), 512)
        for sample in subsets:
            self.assertEqual(not sample['missing'], {0, 2, 7}.issubset(sample['ids']))
        self.assertEqual(self.report['complete'], 64)
        self.assertEqual(self.report['false_length_pass'], 186)
        self.assertEqual(self.report['all_views']['summed'], 16324)
        self.assertEqual(self.report['largest_incomplete'],
                         dict(ids=[0, 1, 2, 3, 4, 5, 6, 8], summed=16300, distinct=8172, missing=20))

    def test_every_blind_byte_including_both_edges_of_each_parent(self):
        expected = set()
        for start, end in [(0, 3628), (3628, 8168), (8168, 8192)]:
            expected.update(range(start, start+16))
            expected.update(range(end-4, end))
        self.assertEqual(self.report['invisible'], 60)
        self.assertEqual({i for a, b in self.report['gaps'] for i in range(a, b)}, expected)
        children = [r for r in self.rows if r.refresh]
        self.assertEqual(len(inv.project(self.goal, children)), 8132)
        for i in [0, 15, 16, 3623, 3624, 3643, 3644, 8163, 8164, 8183, 8184, 8187, 8188, 8191]:
            other = bytearray(self.goal)
            other[i] ^= 0xff
            self.assertEqual(inv.refresh_views(self.rows, self.goal, other) == self.goal,
                             i in expected)

    def test_reject_same_lengths_but_shifted_correspondence(self):
        for attr in ('source', 'start'):
            wrong = self.rows.copy()
            wrong[4] = replace(wrong[4], **{attr: getattr(wrong[4], attr)+1})
            with self.assertRaises(AssertionError):
                inv.subsets(wrong)

    def test_alias_conflict_in_either_order_and_consistent_duplicates(self):
        full = inv.records(self.rows, self.goal)
        self.assertEqual(inv.compare(self.rows, full*2, self.goal), 'exact')
        self.assertEqual(inv.compare(self.rows, [full[0]]*4, self.goal), 'incomplete')
        corrupted = replace(full[1], data=bytes(len(full[1].data)))
        for sample in [[corrupted] + full, full + [corrupted]]:
            self.assertEqual(inv.compare(self.rows, sample, self.goal), 'conflict')
        for change, expected in [(dict(number=-1), 'schema'), (dict(number=9), 'schema'),
                                 (dict(data=full[1].data[1:]), 'length'),
                                 (dict(data=full[1].data + b'!'), 'length')]:
            self.assertEqual(inv.compare(self.rows, full + [replace(full[1], **change)], self.goal),
                             expected)
        with self.assertRaises(ValueError):
            inv.compare(self.rows, full, self.goal[:1])

    def test_freshness_identity_independence_and_excluded_domains(self):
        c = self.report['cases']
        self.assertEqual(c['complete']['verdict'], 'fixture-match')
        self.assertEqual(c['old_readback']['post'], 'binding')
        self.assertEqual(c['partial_readback']['post'], 'incomplete')
        for name in ('mixed_body', 'mixed_epoch'):
            self.assertEqual(c[name]['copy'], 'binding')
        for name, view, underlying in [('retained_hides_change', 'exact', False),
                                       ('retained_invents_change', 'different', True)]:
            self.assertEqual((c[name]['post'], c[name]['medium_equal']), (view, underlying))
        groups = {
            'failed': {'child_only', 'conflicting_alias', 'mixed_body', 'mixed_epoch',
                       'different_backing', 'visible_difference', 'changed_neighbor', 'old_readback'},
            'blocked': {'dependent_observer', 'common_supply_lost'},
            'unverified': {'writer_unknown', 'unknown_inventory', 'unverified_guard',
                           'retained_hides_change', 'retained_invents_change', 'partial_readback'},
            'fixture-match': {'complete'},
        }
        self.assertEqual({k: v['verdict'] for k, v in c.items()},
                         {k: verdict for verdict, cases in groups.items() for k in cases})

    def test_wrong_input_rejected_before_replay(self):
        path = Path(__file__)
        for size in (0, path.stat().st_size):
            with self.assertRaises(ValueError):
                inv.pinned(path, '0'*64, size)
