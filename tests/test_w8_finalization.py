"""Public controls: coded results, group admission and presentation are distinct."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import check_w8_finalization as final


class Finalization(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reference = json.loads(final.TRACE.read_text())

    def test_reference(self):
        final.validate(self.reference)

    def test_guest_schedule_not_just_runner_metadata(self):
        events = ''.join('expeed6.keys: movie-record '+edge+' s\n' for edge in
                         ('down at 25.000', 'up at 25.100', 'down at 28.040', 'up at 28.140'))
        final.check_keys(events, 'one')
        for arm in ('short', 'extend'):
            with self.assertRaises(AssertionError):
                final.check_keys(events, arm)
        with self.assertRaises(AssertionError):
            final.check_keys(events.replace('28.140', '28.100'), 'one')

    def test_shared_prefix_does_not_make_streams_identical(self):
        for build in self.reference:
            altered = deepcopy(self.reference)
            pair = altered[build]
            pair['extend']['stream'] = pair['short']['stream']
            with self.assertRaises(AssertionError):
                final.validate(altered)
            altered = deepcopy(self.reference)
            for record in altered[build].values():
                record['read49'][0] += 1
            with self.assertRaises(AssertionError):
                final.validate(altered)

    def rejected(self, arm, field, value):
        for build in self.reference:
            altered = deepcopy(self.reference)
            altered[build][arm][field] = value
            with self.subTest(build=build, arm=arm, field=field), self.assertRaises(AssertionError):
                final.validate(altered)

    def test_do_not_credit_an_unpublished_read(self):
        self.rejected('short', 'mov49', self.reference['C1.70']['short']['sample49'])
        self.rejected('short', 'groups', [12]*4 + [2])
        self.rejected('short', 'formatted', 0)
        self.rejected('short', 'remaining', 0)
        self.rejected('short', 'container', 50)

    def test_same_count_is_not_same_content(self):
        self.rejected('extend', 'prefix49', '0'*64)
        self.rejected('extend', 'sample49', '0'*64)
        self.rejected('extend', 'mov49', '0'*64)
        self.rejected('extend', 'read49', [28352, '0'*64, '0'*64])
        self.rejected('extend', 'keys', final.RECORD)

    def test_no_inferred_writer_acceptance_or_timing(self):
        self.rejected('extend', 'fs', [12]*4)
        self.rejected('extend', 'formatted', None)
        self.rejected('extend', 'remaining', 3)
        self.rejected('short', 'decoded', 47)
        self.rejected('short', 'presented', 48)
        self.rejected('extend', 'ctts', 51)

    def test_bad_callback_cannot_be_substituted_by_a_file(self):
        log = 'PX 26315 phase 38\n' + ''.join(
            f'PX {26393 + 40*n} read {n} 0 y c 0 0 yhash chash\n' for n in range(0, 49, 12))
        records = [[9, 6, 100], [7, 16, 106], [8, 8, 122], [5, 120, 130]]
        for damaged in (records[:-1], records, [*records[:-1], [1, 120, 130]]):
            with self.subTest(damaged=damaged), self.assertRaises(AssertionError):
                final.codec([damaged], b'\0\0\0\1\x09\xf0', log)
