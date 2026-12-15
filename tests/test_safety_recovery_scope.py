"""Regression controls for the host-only recovery evidence model."""

from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import check_safety_recovery_scope as scope


class RecoveryScopeTests(unittest.TestCase):
    def setUp(self):
        self.report = scope.run()

    def test_self_consistency_is_not_coverage_or_equivalence(self):
        cases = self.report['backups']
        self.assertEqual(cases['complete']['verdict'], 'matched')
        for name, missing, changed in (
            ('menu_only', ['adjustment', 'identity', 'program'], []),
            ('changed_and_rehashed', [], ['adjustment']),
        ):
            with self.subTest(case=name):
                row = cases[name]
                self.assertTrue(row['manifest_matches'])
                self.assertEqual(row['comparison'], dict(missing=missing, changed=changed, extra=[]))
                self.assertEqual(row['verdict'], 'rejected')

    def test_invalid_or_interrupted_copy(self):
        cases = self.report['backups']
        incomplete = cases['interrupted_before_identity']
        self.assertFalse(incomplete['manifest_matches'])
        self.assertEqual(incomplete['comparison']['missing'], ['adjustment', 'identity'])
        self.assertEqual(incomplete['verdict'], 'rejected')
        damaged = cases['corrupt_payload']
        self.assertFalse(damaged['manifest_matches'])
        self.assertEqual(damaged['comparison']['changed'], ['adjustment'])
        self.assertEqual(damaged['verdict'], 'rejected')
        wrong_source = cases['wrong_specimen']
        self.assertTrue(wrong_source['manifest_matches'])
        self.assertFalse(wrong_source['binding_matches'])
        self.assertEqual(wrong_source['comparison'], dict(missing=[], changed=[], extra=[]))
        self.assertEqual(wrong_source['verdict'], 'rejected')

    def test_absence_of_inventory_is_not_a_pass(self):
        row = self.report['backups']['unknown_inventory']
        self.assertTrue(row['manifest_matches'])
        self.assertIsNone(row['comparison'])
        self.assertEqual(row['verdict'], 'unverified')

    def test_recovery_independence_is_fault_relative(self):
        cases = {name: row['outcome'] for name, row in self.report['routes'].items()}
        self.assertEqual(cases['independent_intact'], cases['dependent_intact'])
        self.assertEqual(cases['independent_main_unavailable']['verdict'], 'reachable')
        for name, reached, next_stage, dependency in (
            ('dependent_main_unavailable', ['entry'], 'restore', 'main'),
            ('verify_depends_on_main', ['entry', 'restore'], 'verify', 'main'),
            ('common_supply_unavailable', [], 'entry', 'supply'),
        ):
            with self.subTest(case=name):
                self.assertEqual(cases[name], dict(reached=reached, first_incomplete=next_stage,
                                                unavailable=[dependency], unknown=[], verdict='blocked'))
        self.assertEqual(cases['writer_dependency_unresolved'],
                         dict(reached=['entry'], first_incomplete='restore',
                              unavailable=[], unknown=['writer'], verdict='unverified'))

    def test_partial_reset_observer_domains(self):
        views = self.report['reset_views']
        for retained, rows in views.items():
            self.assertEqual(len(rows), 32)
            for row in rows:
                exact = row['mask'] == 15 and not row['disturbed']
                self.assertEqual(row['exact'], exact)
                if retained == 'none':
                    self.assertEqual(row['matched'], exact)
                    self.assertEqual(row['visible'], row['reopened'])
                if retained == 'settings+adjustment':
                    self.assertTrue(row['matched'])
        self.assertEqual(self.report['summary']['false_matches'],
                         {'none': 0, 'settings': 15, 'adjustment': 1, 'settings+adjustment': 31})
        self.assertFalse(views['settings'][-1]['matched'])  # adjacent change visible
        self.assertTrue(views['adjustment'][-1]['matched'])  # same change hidden

    def test_unrecognized_availability_is_not_positive_evidence(self):
        row = scope.assess_route({'entry': ('supply', 'entrypoint')}, {'supply': 'available'})
        self.assertEqual(row, dict(reached=[], first_incomplete='entry', unavailable=[],
                                   unknown=['entrypoint', 'supply'], verdict='unverified'))


if __name__ == '__main__':
    unittest.main()
