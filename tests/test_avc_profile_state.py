"""Public observations and parser inputs only. No private master needed."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1]/'scripts'), *sys.path]):
    import check_avc_profile_state as check
    from trace_avc_profile_state import blocks


class ProfileStateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(check.TRACE.read_text())

    def test_scoped_reports(self):
        for build in check.DISPLAY:
            check.validate_slices(build, self.report[build])
        check.validate_guests(self.report['guests'])

    def test_transport_inputs_are_paired(self):
        base, ext = blocks(check.CASES['eligible'])
        for name, pos in (('other_oui', 7), ('no_422', 3)):
            candidate, alt = blocks(check.CASES[name])
            self.assertEqual(candidate, base)
            self.assertEqual([i for i in range(128) if alt[i] != ext[i]], [pos, 127])
            for block in (candidate, alt, ext):
                self.assertEqual(sum(block) % 256, 0)
        self.assertEqual(blocks(check.CASES['eight_bit']), (base, ext))

    def test_reject_conflation_and_missing_store(self):
        for build in check.DISPLAY:
            for name, field, replacement in (
                    ('read_error', 'state', 0), ('short', 'codes', [check.SIGNAL]),
                    ('eight_bit', 'record', 0), ('no_422', 'sink', 1),
                    ('eligible', 'stores', []), ('eligible', 'work', [[2, 0]]),
                    ('no_request', 'batch', [[0x16a5, 0], [0x1688, 0]])):
                with self.subTest(build=build, name=name, field=field):
                    report = deepcopy(self.report[build])
                    report[name][field] = replacement
                    with self.assertRaises(AssertionError):
                        check.validate_slices(build, report)

    def test_reject_equal_pointer_and_stale_control(self):
        for build in check.DISPLAY:
            data = self.report[build]['eligible']
            for field, replacement in (('loads', data['off']['parameters'][1]['loads']),
                                       ('controls', [512]*3), ('mode', 0x17)):
                with self.subTest(build=build, field=field):
                    report = deepcopy(self.report[build])
                    report['eligible']['parameters'][1][field] = replacement
                    with self.assertRaises(AssertionError):
                        check.validate_slices(build, report)

    def test_no_invented_guest_evaluation_or_depth(self):
        for field, replacement in (('profile', 2), ('depth', 1), ('edges', [[1, 0]]),
                                   ('dispatch', [[check.SIGNAL, 1]])):
            with self.subTest(field=field):
                guests = deepcopy(self.report['guests'])
                guests[0][field] = replacement
                with self.assertRaises(AssertionError):
                    check.validate_guests(guests)

    def test_guest_observation_order_and_worklist_bounds(self):
        state = [0, 1, 0, 1]
        rows = [['initial', 0x104db431, 2]] * 2 + [
            ['dispatch', 0x42061015, None], ['monitor', 0, 2], ['edge', 0, 0],
            ['worklist', 0, 27, []], ['worklist', 1, 515, [40]],
            ['rule', [0, 1, 0, 1, 0, 0], state, 2], ['done', 1, 512, 31, [0x1688, 0]],
            ['profile', 0, state, 2]]
        rows += [['worklist', 2, i, []] for i in range(16)]
        rows += [['dispatch', v, None] for v in (0x42061011, 0x42061001, 0x42061001)]
        for i in range(4):
            rows += [['choice', 0, 0], ['key', int(bool(i)), int(bool(i))]]
            if i:
                rows += [['depth', 0, 0], ['source', 0xc1d0d0bc, 2, 0],
                         ['fetch', 0], ['table', 0, 0, 0]]
            rows += [['decision', 0, 1], ['stored', 1, 1], ['check_gate', 1, check.GATE, 1, 1]]
            if i == 2:
                rows += [['start', 1, state, 2], ['stop', 0, state, 2]]
        self.assertEqual(check.reduce_guest(rows, 0)['records'], 4)
        for tag in ('initial', 'monitor', 'edge', 'worklist'):
            late = sorted(rows, key=lambda row: row[0] == tag)
            with self.subTest(tag=tag), self.assertRaises(AssertionError):
                check.reduce_guest(late, 0)
        for size in (-1, 516):
            rows[10][2] = size
            with self.assertRaises(AssertionError):
                check.reduce_guest(rows, 0)

    def test_reject_foreign_master_before_execution(self):
        for build in check.DISPLAY:
            with self.assertRaises(ValueError):
                check.replay(b'not firmware', build, check.CASES['eligible'])
