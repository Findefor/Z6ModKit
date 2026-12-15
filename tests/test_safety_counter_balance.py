"""Public checks on scoped counter traces, not a run of the private masters."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import check_safety_counter_balance as balance


class CounterBalanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = json.loads(balance.TRACE.read_text())

    def test_build_controls(self):
        self.assertEqual(set(self.records), set(balance.SCHEDULES))
        for build, record in self.records.items():
            self.assertEqual(record['build'], build)
            balance.validate(record)

    def reject(self, name, n, field, value):
        record = deepcopy(self.records['C1.70'])
        row = record['cases'][name]['turns'][n-16]
        self.assertEqual(row['n'], n)
        self.assertNotEqual(row[field], value)
        row[field] = value
        with self.assertRaises(AssertionError):
            balance.validate(record)

    def test_reject_saturation_or_special_negative_state(self):
        self.reject('lane3-silence', 18, 'end', [0, '0xffffffff'])
        marks = deepcopy(self.records['C1.70']['cases']['aux-two']['turns'][2]['marks'])
        marks[0][-2] = '0xffffffff'
        self.reject('aux-two', 18, 'marks', marks)

    def test_require_the_distinct_waits_and_same_tick_control(self):
        self.reject('aux-one', 17, 'waits', [['0x81000000', 1000]])
        self.reject('lane3-expire-first', 18, 'lane3', [True, 1, '0x23000000', 0])
        marks = deepcopy(self.records['C1.70']['cases']['lane3-one']['turns'][2]['marks'])
        marks[0][2] += 1
        self.reject('lane3-one', 18, 'marks', marks)

    def test_zero_does_not_infer_terminal_or_content(self):
        self.reject('aux-two', 19, 'terminal_skip', 0)
        lv = deepcopy(self.records['C1.70']['cases']['aux-two']['turns'][4]['lv'])
        lv[0][6] = 1
        self.reject('aux-two', 20, 'lv', lv)

    def test_require_native_boot_and_stream_stores(self):
        record = deepcopy(self.records['C1.70'])
        record['scatter']['stores'] = []
        with self.assertRaises(AssertionError):
            balance.validate(record)
        record = deepcopy(self.records['C1.70'])
        del record['cases']['current']['prefix'][0]
        with self.assertRaises(AssertionError):
            balance.validate(record)


if __name__ == '__main__':
    unittest.main()
