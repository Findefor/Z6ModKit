"""Adversarial checks on the reduced C1.70 witnesses. No video or firmware."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import check_w8_pixel_audit as audit


class PixelAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence = json.loads(audit.TRACE.read_text())

    def test_reference(self):
        audit.validate(self.evidence)

    def test_distinguish_zero_planes_and_marks(self):
        self.assertIsNone(audit.marker([0]*8))
        self.assertIsNone(audit.marker([9]*7+[80]))
        self.assertIsNone(audit.marker([246]*7))
        for generation in range(1, 67):
            taps = [246 if generation & (1 << bit) else 9 for bit in range(8)]
            self.assertEqual(audit.marker(taps), generation)
            self.assertEqual(audit.marker([255-t for t in taps]), 255-generation)

    def test_timer_and_plane_counterexamples(self):
        for case, i, key, value in [
                ('plain', 0, 'prior', None), ('late_plain', 1, 'slot', ['00000001', '00000002']),
                ('late', 0, 'taps', []), ('late', 1, 'taps', [False]*8),
                ('late', 0, 'taps', [9]*8), ('late_request', 2, 'taps', [246]*8),
                ('ordinary', 2, 'planes', ['0'*64]*2), ('late_inverse', 0, 'taps', [0]*8),
                ('late_plain', 4, 'taps', [246]*8), ('late_plain', 3, 'ms', 0)]:
            v = deepcopy(self.evidence)
            v[case]['reads'][i][key] = value
            with self.subTest(case=case, index=i, field=key), self.assertRaises(AssertionError):
                audit.validate(v)

    def test_identical_repeated_planes_are_not_distinct_reads(self):
        v = deepcopy(self.evidence)
        pair = v['late']['reads'][0]['planes']
        for before, after in zip(v['ordinary']['reads'], v['late']['reads']):
            before['following'][2:4] = after['prior'][2:4] = after['planes'] = pair
        with self.assertRaises(AssertionError):
            audit.validate(v)

    def test_no_credit_for_address_or_chroma_only_match(self):
        for field in (1, 2, 3):
            v = deepcopy(self.evidence)
            v['request']['reads'][0]['following'][field] = 38 if field == 1 else '0'*64
            with self.subTest(field=field), self.assertRaises(AssertionError):
                audit.validate(v)

    def test_profile_not_derived_from_file_name(self):
        rows = [['curve', 'profile', 1, 0, 0, 0], ['curve', 'convert', 1, 0, 0, 1223]]
        for tag in ('admit', 'start', 'stop'):
            rows.extend([['curve', tag, 1, 0, 0, 0], [tag]])
        self.assertEqual(audit.observe_profile(rows, 'nlog_requested')['effective'], 0)
        with self.assertRaises(AssertionError):
            audit.observe_profile(rows, 'ordinary')
        for field in (2, 3, 4, 5):
            wrong = deepcopy(rows)
            wrong[4][field] ^= 1
            with self.assertRaises(AssertionError):
                audit.observe_profile(wrong, 'nlog_requested')
        rows.pop(5)
        with self.assertRaises(AssertionError):
            audit.observe_profile(rows, 'nlog_requested')
