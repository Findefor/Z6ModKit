"""Mutations of the reduced unshifted witness, not changes to any guest."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import check_w8_unshifted as clock


class ClockTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(clock.TRACE.read_text())

    def reject(self):
        with self.assertRaises(AssertionError):
            clock.validate(self.data)

    def test_marker_pairs_and_control(self):
        clock.validate(self.data)

    def test_stale_first_surface_at_same_address(self):
        direct = self.data['direct']
        first = direct['reads'][0]
        old = direct['targets'][0]
        self.assertEqual(first['slot'], old['slot'])
        first['planes'] = old['planes']
        first['prior'] = [3, old['write_ms']-first['ms'], *old['planes'], 'edb82c00', None]
        self.reject()

    def test_matching_hash_future_write(self):
        read = self.data['confirm']['reads'][1]
        read['planes'] = read['following'][2:4]
        self.reject()

    def test_missing_last_mark(self):
        self.data['inverse']['reads'].pop()
        self.reject()

    def test_copy_instead_of_inversion(self):
        self.data['inverse'] = self.data['direct']
        self.reject()

    def test_copied_idrs_under_inverted_taps(self):
        for key in ('idrs', 'last'):
            self.data['inverse']['movie'][key] = self.data['direct']['movie'][key]
        self.reject()

    def test_same_luma_despite_changed_chroma(self):
        inv = self.data['inverse']
        digest = self.data['direct']['targets'][1]['planes'][0]
        inv['targets'][1]['planes'][0] = digest
        inv['reads'][0]['planes'][0] = inv['reads'][0]['prior'][2] = digest
        self.reject()

    def test_repeated_raw_in_reused_slot(self):
        targets = self.data['direct']['targets']
        targets[1]['raw'] = targets[0]['raw']
        self.reject()

    def test_corrupted_chroma(self):
        self.data['direct']['reads'][1]['planes'][1] = '0'*64
        self.reject()

    def test_wrong_writer_attribution_despite_equal_byte_count(self):
        row = self.data['direct']['targets'][1]['bus']['bytes']
        row[0] -= 1
        row[2] += 1
        self.reject()

    def test_shifted_phase_and_non_adjacent_fe(self):
        for rows in ([['PX','11','phase','38']],
                     [['PX','1','raw','1'], ['BY','fe','1','3','15','8','3435200','0'],
                      ['PX','1','path','3','875a9400']]):
            with self.assertRaises(AssertionError):
                clock.traffic(rows)
