"""Public trace regressions only. No changes to a guest or master."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import check_w8_input_predicate as pred


class InputPredicateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(pred.TRACE.read_text())

    def test_original_passes_and_lookup(self):
        self.assertEqual(set(self.report), {'record', 'confirm'})
        for case, record in self.report.items():
            self.assertEqual(pred.validate(case, record),
                             dict(phase=2, changed=1, setter=0, source=3))

    def reject(self, tag, field, occurrence=0):
        for case, record in self.report.items():
            bad = deepcopy(record)
            row = [r for r in bad['events'] if r[0] == tag][occurrence]
            row[field] ^= 1
            with self.subTest(case=case, tag=tag, field=field), self.assertRaises(AssertionError):
                pred.validate(case, bad)

    def test_wrong_dispatch_slot_or_pass(self):
        self.reject('slot', 1, 1)
        self.reject('phase', 3)
        self.reject('phase', 5)
        self.reject('phase', 8)
        self.reject('route2', 1)
        self.reject('route3', 1)
        self.reject('phase', 1, 1)
        self.reject('leave', 2, 1)

    def test_memory_alone_is_not_a_producer(self):
        self.reject('init', 1)
        self.reject('constant', 1)
        self.reject('store', 2)
        self.reject('store', 3)
        self.reject('store', 4)
        self.reject('changed', 1)
        self.reject('changed', 4)

    def test_hidden_other_write_or_repeat_initializer(self):
        for case, record in self.report.items():
            for tag in ('setter', 'init', 'changed'):
                bad = deepcopy(record)
                rows = bad['events']
                extra = (['setter', 0, 0, 1, 2] if tag == 'setter'
                         else next(row for row in rows if row[0] == tag))
                rows.insert(max(i for i, row in enumerate(rows) if row[0] == 'leave'), extra)
                with self.subTest(case=case, tag=tag), self.assertRaises(AssertionError):
                    pred.validate(case, bad)

    def test_other_consumer_or_wrong_gate(self):
        self.reject('rule', 2)
        self.reject('key', 1)
        self.reject('source', 1)
        self.reject('source', 2)
        self.reject('source', 3)
        self.reject('fetch', 1)
        self.reject('check_gate', 1)
        self.reject('check_gate', 4, 3)

    def test_all_rows_required_and_builds_distinct(self):
        for case, record in self.report.items():
            for i, row in enumerate(record['events']):
                bad = deepcopy(record)
                del bad['events'][i]
                with self.subTest(case=case, row=row[0]), self.assertRaises(AssertionError):
                    pred.validate(case, bad)
            other = 'confirm' if case == 'record' else 'record'
            with self.assertRaises(AssertionError):
                pred.validate(case, dict(record, events=self.report[other]['events']))
        with self.assertRaises(ValueError):
            pred.inspect_master(Path(__file__), 'C1.70')
