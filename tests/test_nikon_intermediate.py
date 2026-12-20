import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_intermediate import footprints


class TestNikonIntermediate(unittest.TestCase):
    def test_equal_footprints_do_not_identify_packing(self):
        rows = footprints(2014)
        self.assertEqual(rows['packed12'], 3021)
        self.assertEqual(rows['packed12'], rows['paired12_full_group'])
        self.assertEqual(rows['packed12'], rows['split12_tight'])
        self.assertEqual(rows['split12_aligned_start'], 3023)
        self.assertGreater(rows['Cb_Cr_separate_aligned_row_segments'], 3024)
        self.assertGreater(rows['word16'], 3024)

    def test_reported_geometry_crosses_two_alignment_bounds(self):
        rows = footprints(3626)
        self.assertEqual(rows['packed12'], 5439)
        self.assertEqual(rows['split12_aligned_start'], 5445)
        self.assertEqual(rows['Cb_Cr_separate_aligned_row_segments'], 5440)

    def test_odd_width_distinguishes_terminal_pair_padding(self):
        rows = footprints(2027)
        self.assertEqual(rows['packed12'], 3041)
        self.assertEqual(rows['paired12_full_group'], 3042)
        self.assertNotIn('Cb_Cr_separate_tight_row_segments', rows)
