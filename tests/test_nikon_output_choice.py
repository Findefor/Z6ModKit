"""Counterexamples for stage 39. No firmware or guest required."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from trace_nikon_output import verify_choice, verify_gate


class OutputChoiceTest(unittest.TestCase):
    def test_false_guards_do_not_imply_change(self):
        verify_choice([4, 0, 1, 0, 0, 1, 0, 1, 1])
        verify_choice([4, 0, 2, 0, 0, 2, 0, 2, 0])
        with self.assertRaisesRegex(ValueError, 'change'):
            verify_choice([4, 0, 2, 0, 0, 2, 0, 2, 1])

    def test_configuration_and_low_byte(self):
        verify_choice([4, 3, 1, 0, 0, 0, 1, 2, 0])
        verify_choice([4, 2, 1, 0, 1, 1, 0, 2, 0])
        # Arithmetic unit test only. No such saved setting is asserted.
        verify_choice([4, 0, 0x101, 0, 0, 1, 0, 1, 1])
        with self.assertRaisesRegex(ValueError, 'candidate'):
            verify_choice([4, 3, 1, 0, 0, 1, 0, 1, 1])

    def test_request_specific_change(self):
        verify_choice([3, 0, 2, 2, 0, 0, 1, 2, 0])
        verify_choice([0, 0, 2, 2, 0, 3, 1, 2, 1])
        with self.assertRaisesRegex(ValueError, 'change'):
            verify_choice([0, 0, 2, 2, 0, 3, 1, 2, 0])

    def test_saved_not_later_flag(self):
        for old_class, packet in ((1, 3), (4, 6)):
            verify_gate(0, 1, 2, old_class, [packet])
            verify_gate(1, 1, 2, old_class, [])
            verify_gate(2, 1, 2, old_class, [packet])
            with self.assertRaisesRegex(ValueError, 'early mask'):
                verify_gate(0, 1, 2, old_class, [])

    def test_separate_status_after_preparation(self):
        for status in (0, 3, 4):
            verify_gate(0, 1, status, 1, [])
            with self.assertRaisesRegex(ValueError, 'early mask'):
                verify_gate(0, 1, status, 1, [3])
