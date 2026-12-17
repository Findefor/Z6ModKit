"""Public counterexamples only; no firmware or emulated hardware required."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1]/'scripts'), *sys.path]):
    import check_display_notice as check


class DisplayNoticeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(check.TRACE.read_text())

    def test_scoped_contrasts(self):
        self.assertEqual(set(self.data), set(check.SITES))
        for build in check.SITES:
            check.validate(build, self.data[build])
            with self.assertRaises(ValueError):
                check.replay(b'not the stock master', build, check.CASES['connected'])

    def test_negative_controls_are_paired(self):
        primary = check.CASES['connected']
        for name, field in (('queued', 'deliver'), ('early', 'complete'), ('battery', 'battery'),
                            ('wake2', 'wake'), ('wake3', 'wake'), ('depth1', 'case'),
                            ('short', 'case'), ('no_request', 'case')):
            self.assertEqual([f for f in primary._fields if getattr(primary, f) !=
                              getattr(check.CASES[name], f)], [field])

    def test_reject_conflated_messages_and_automatic_update(self):
        for build in check.SITES:
            for name, tag, field, value in (
                    ('connected', 'register', 1, 0), ('connected', 'report', 1, 0x4206101e),
                    ('connected', 'receive', 1, 0), ('connected', 'handler', 1, 5),
                    ('battery', 'guard', 1, 1), ('early', 'guard', 3, 1),
                    ('wake2', 'guard', 2, 1), ('connected', 'service', 2, 1),
                    ('connected', 'packet', 3, 0), ('connected', 'resolve', 1, 0),
                    ('connected', 'boundary', 5, 1), ('connected', 'second', 1, 1),
                    ('depth1', 'fallback', 0, 'direct')):
                with self.subTest(build=build, name=name, tag=tag):
                    rows = deepcopy(self.data[build])
                    event = next(e for e in rows[name]['timeline'] if e[0] == tag)
                    event[field] = value
                    with self.assertRaises(AssertionError):
                        check.validate(build, rows)

    def test_reject_lost_evidence_and_swapped_worklists(self):
        for build in check.SITES:
            for field in ('reads', 'stores', 'timeline', 'work', 'dirty'):
                with self.subTest(build=build, field=field):
                    rows = deepcopy(self.data[build])
                    row = rows['connected']
                    if field in ('work', 'dirty'):
                        row['result'][field].reverse()
                    elif field == 'timeline':
                        row[field] = self.data[build]['queued'][field]
                    else:
                        row[field].pop()
                    with self.assertRaises(AssertionError):
                        check.validate(build, rows)
