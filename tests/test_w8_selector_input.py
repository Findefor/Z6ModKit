"""Public trace mutations only; no guest state is changed."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import check_w8_selector_input as source


class SelectorInputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(source.TRACE.read_text())

    def test_request_and_original_input_control(self):
        self.assertEqual(set(self.report), set(source.CASES))
        for case, record in self.report.items():
            summary = source.validate(case, record)
            self.assertEqual(summary, {'records': 1, 'table_calls': 0} if case == 'still'
                             else {'records': 4, 'table_calls': 3})

    def reject(self, tag, field, occurrence=0):
        for case in ('record', 'confirm'):
            changed = deepcopy(self.report[case])
            row = [r for r in changed['events'] if r[0] == tag][occurrence]
            row[field] ^= 1
            with self.subTest(case=case, tag=tag, field=field), self.assertRaises(AssertionError):
                source.validate(case, changed)

    def test_changed_event_or_other_call_site(self):
        self.reject('status_write', 2)
        self.reject('status_write', 3, 1)
        self.reject('status', 3)
        self.reject('eligible', 2)
        self.reject('allow', 2)
        self.reject('dispatch', 1)

    def test_two_distinct_early_exits(self):
        self.reject('choice', 1)
        self.reject('key', 1)
        self.reject('key', 2, 1)
        self.reject('depth', 1)
        self.reject('source', 1)
        self.reject('source', 2)
        self.reject('source', 3)
        self.reject('ready', 1)
        self.reject('fetch', 1)
        self.reject('table', 1)

    def test_output_is_bound_to_original_pointer(self):
        self.reject('decision', 1)
        self.reject('one', 2)
        self.reject('stored', 2)
        self.reject('incoming', 2)
        self.reject('update', 2)
        self.reject('check_gate', 4)

    def test_missing_or_unexpected_branch(self):
        for case in ('record', 'confirm'):
            altered = deepcopy(self.report[case])
            rows = altered['events']
            del rows[max(i for i, row in enumerate(rows) if row[0] == 'dispatch'):]
            with self.assertRaises(AssertionError):
                source.validate(case, altered)
            altered = deepcopy(self.report[case])
            altered['events'].insert(6, ['direct', 0, 0])
            with self.assertRaises(AssertionError):
                source.validate(case, altered)

    def test_no_mixed_build_or_case(self):
        for wrong in ('confirm', 'still'):
            altered = deepcopy(self.report[wrong])
            altered.update(build='C1.70', keys=source.RECORD)
            with self.assertRaises(AssertionError):
                source.validate('record', altered)
        with self.assertRaises(ValueError):
            source.inspect_master(Path(__file__), 'C1.70')

    def test_partial_or_earlier_reset_is_not_a_complete_trace(self):
        log = """Case: C1.70 defaults
VTIME-AT 10
VTIME-AT 20
VTIME-AT 22
VTIME-END
Case: C1.70 nlog_requested
VTIME-AT 10
VTIME-AT 34
VTIME-END
Traceback (most recent call last):
File "/emu/scripts/emu/drive_poweron.py", line 478, in main
qmp(f, "quit")
File "/emu/scripts/emu/drive_poweron.py", line 210, in qmp
ConnectionResetError: [Errno 104] Connection reset by peer"""
        args = ('C1.70', 'nlog_requested', '')
        source.check_shutdown_log(log, *args)
        source.check_shutdown_log(log.split('Traceback')[0], *args, complete=True)
        with self.assertRaises(AssertionError):
            source.check_shutdown_log(log, *args, complete=True)
        for text in ('VTIME-AT 34', 'VTIME-END', 'quit', 'ConnectionResetError', 'drive_poweron'):
            with self.subTest(text=text), self.assertRaises(AssertionError):
                source.check_shutdown_log(log.replace(text, ''), *args)
        with self.assertRaises(AssertionError):
            source.check_shutdown_log(log, *args[:2], source.RECORD)
        late_end = log.replace('VTIME-END\nTraceback', 'details\nTraceback').replace(
            'ConnectionResetError', 'VTIME-END\nConnectionResetError')
        with self.assertRaises(AssertionError):
            source.check_shutdown_log(late_end, *args)
        late_case = log.replace('Case: C1.70 nlog_requested\nVTIME-AT 10',
                                'VTIME-AT 10\nCase: C1.70 nlog_requested')
        with self.assertRaises(AssertionError):
            source.check_shutdown_log(late_case, *args)
