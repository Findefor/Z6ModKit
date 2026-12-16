"""Public trace regressions, not guest or hardware replays."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import check_w8_selector as sel


class SelectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(sel.TRACE.read_text())

    def test_paired_request_and_control(self):
        self.assertEqual(set(self.report), {'C1.70', 'C1.62'})
        for build, cases in self.report.items():
            self.assertTrue({'ordinary', 'nlog_requested'}.issubset(cases))
            for name, record in cases.items():
                case = name.removesuffix('_repeat')
                summary = sel.validate(case, build, record)
                expected_file = build == 'C1.62' or case == 'nlog_requested'
                self.assertEqual(summary, dict(recorded=expected_file,
                                               comparisons=4 if expected_file else 2,
                                               later_lists=16 if expected_file else 12))
        primary = self.report['C1.70']
        self.assertEqual(primary['ordinary'], primary['ordinary_repeat'])

    def rejected(self, tag, change, occurrence=0):
        for build, cases in self.report.items():
            record = deepcopy(cases['nlog_requested'])
            row = [r for r in record['events'] if r[0] == tag][occurrence]
            change(row)
            with self.subTest(build=build, tag=tag), self.assertRaises(AssertionError):
                sel.validate('nlog_requested', build, record)

    def test_wrong_gate_source_or_destination_and_override(self):
        self.rejected('gate', lambda r: r.__setitem__(4, r[4]+4), 2)
        self.rejected('gate', lambda r: r.__setitem__(5, r[5]-4), 2)
        self.rejected('rule', lambda r: r[5].__setitem__(3, 0))
        self.rejected('rule', lambda r: r[6].__setitem__(4, 1))
        self.rejected('raw', lambda r: r.__setitem__(1, 1))

    def test_a_return_or_marker_cannot_replace_the_actual_append(self):
        self.rejected('done', lambda r: r.__setitem__(3, 30))
        self.rejected('done', lambda r: r[4].__setitem__(0, 0x1689))
        self.rejected('done', lambda r: r[4].__setitem__(1, 1))
        self.rejected('submit', lambda r: r.__setitem__(3, 1))

    def test_later_list_hit_or_changed_producer_is_not_silent(self):
        self.rejected('worklist', lambda r: r[3].append(0), 2)
        self.rejected('incoming', lambda r: r[3].__setitem__(0, 0))
        self.rejected('check_gate', lambda r: r.__setitem__(4, 0))
        self.rejected('check_force', lambda r: r.__setitem__(1, r[1]+4))

    def test_lost_complete_group_or_unexpected_recording(self):
        for build, cases in self.report.items():
            for tag, count in (('startup', 4), ('incoming', 6)):
                altered = deepcopy(cases['nlog_requested'])
                events = altered['events']
                index = max(i for i, row in enumerate(events) if row[0] == tag)
                del events[index:index+count]
                with self.assertRaises(AssertionError):
                    sel.validate('nlog_requested', build, altered)
            altered = deepcopy(cases['ordinary'])
            other = 'C1.70' if build == 'C1.62' else 'C1.62'
            altered['movie'] = self.report[other]['ordinary']['movie']
            with self.assertRaises(AssertionError):
                sel.validate('ordinary', build, altered)

    def test_missing_duplicated_or_cross_build_witness(self):
        for wrong in ('rule', 'done', 'profile', 'start'):
            record = deepcopy(self.report['C1.70']['nlog_requested'])
            rows = record['events']
            row = next(r for r in rows if r[0] == wrong)
            rows.remove(row)
            with self.assertRaises(AssertionError):
                sel.validate('nlog_requested', 'C1.70', record)
            rows.extend([row, row])
            with self.assertRaises(AssertionError):
                sel.validate('nlog_requested', 'C1.70', record)
        with self.assertRaises(AssertionError):
            sel.validate('nlog_requested', 'C1.62', self.report['C1.70']['nlog_requested'])
        with self.assertRaises(ValueError):
            sel.inspect_master(Path(__file__), 'C1.62')
