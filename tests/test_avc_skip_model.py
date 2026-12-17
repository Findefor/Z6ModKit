"""Public mutations of the independent codec and publication witnesses."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import check_avc_skip_model as audit


class SkipTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(audit.TRACE.read_text())
        self.model = self.report['synthetic']

    def reject(self):
        with self.assertRaises(AssertionError):
            audit.validate(self.report)

    def test_reference(self):
        audit.validate(self.report)

    def test_unreported_read_on_a_p_turn(self):
        self.model['base']['reads'].insert(1, 2)
        self.reject()

    def test_unchanged_control_supplied_as_new_p_inputs(self):
        self.model['p_only']['sequence'] = self.model['base']['sequence']
        self.reject()

    def test_p_only_edit_changed_the_stream(self):
        self.model['p_only']['annex_b'] = self.model['idr_only']['annex_b']
        self.reject()

    def test_wrong_changed_idr_position(self):
        self.model['idr_only']['changed_units'] = [25]
        self.reject()

    def test_ignoring_the_gop(self):
        self.model['other_gop']['idrs'] = self.model['base']['idrs']
        self.reject()

    def test_diagnostic_repeated_pixels(self):
        self.model['libx264']['pictures'] = 5
        self.reject()

    def test_same_cadence_does_not_prove_the_observed_word(self):
        self.report['C1.70']['presets'][0]['e10'] = 12
        self.reject()

    def test_published_payload_mismatch(self):
        self.report['C1.62']['ordered_p'] = '0'*64
        self.reject()

    def test_edit_is_not_a_lost_last_sample(self):
        self.report['C1.70']['edited_out'] = [51]
        self.reject()

    def test_guest_picture_count_does_not_transfer(self):
        self.report['C1.62']['unique'] = 5
        self.reject()


if __name__ == '__main__':
    unittest.main()
