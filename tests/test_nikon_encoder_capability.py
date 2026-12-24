"""Public controls on ordered stores. No firmware or Unicorn execution."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import check_nikon_encoder_capability as audit


class EncoderCapabilityTests(unittest.TestCase):
    def setUp(self):
        self.base = [(0xe30, 100), (0xe48, 0x400), (0xe68, 0x3701), (0xe6c, 0x101),
                     (0x480, 0x40000780), (0x438, 0), (0x43c, 100), (0x438, 1), (0x43c, 200)]
        self.wide = self.base.copy()
        self.wide[4] = (0x480, 0x40000f00)

    def test_exact_contrast(self):
        audit.check_controls(self.base, self.base, self.wide, 1920)

    def test_pitch_not_propagated(self):
        with self.assertRaises(ValueError):
            audit.check_controls(self.base, self.base, self.base, 1920)

    def test_tag_changes_earlier_indexed_plane(self):
        tag = self.base.copy()
        tag[6] = (0x43c, 201)
        with self.assertRaises(ValueError):
            audit.check_controls(self.base, tag, self.wide, 1920)

    def test_transient_or_changed_format(self):
        with self.assertRaises(ValueError):
            audit.check_writes([(0xe48, 0x442)] + self.base, audit.FORMAT)
        self.wide[1] = (0xe48, 0x442)
        with self.assertRaises(ValueError):
            audit.check_controls(self.base, self.base, self.wide, 1920)

    def test_unknown_master(self):
        with self.assertRaises(ValueError):
            audit.run(Path(__file__), 'C1.70')
