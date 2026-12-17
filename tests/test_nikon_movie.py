"""Public tests of the 15-sample Full HD mode-2 verifier; no masters needed."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from verify_movie_file import fhd30_timing
from avc_pixel_planes import check_slice


class NikonMovieTests(unittest.TestCase):
    def test_edit_list_offset_and_nonmonotonic_packet_pts(self):
        ticks = [1001] * 15
        composition = [(1, 3003), (2, 0)] * 5
        edits = [(15015, 1001, 1, 0)]
        timeline = fhd30_timing(ticks, composition, edits, 30000, 30000, 15015)
        self.assertEqual(timeline[:6], [(2002, -1001), (0, 0), (1001, 1001),
                                        (5005, 2002), (3003, 3003), (4004, 4004)])
        self.assertEqual(timeline[-3:], [(14014, 11011), (12012, 12012), (13013, 13013)])
        with self.assertRaisesRegex(AssertionError, 'mode-2 edit'):
            fhd30_timing(ticks, composition, [(15015, 0, 1, 0)], 30000, 30000, 15015)
        with self.assertRaisesRegex(AssertionError, 'mode-2 ctts'):
            fhd30_timing(ticks, [(15, 0)], edits, 30000, 30000, 15015)
        with self.assertRaisesRegex(AssertionError, 'mode-2 ctts'):
            fhd30_timing(ticks, composition[:-1], edits, 30000, 30000, 15015)

    def test_p_slice_requires_full_skip_count_correct_poc_and_no_tail(self):
        skip = bytes.fromhex('019a20450007f860')
        check_slice(skip, 1, None)
        with self.assertRaisesRegex(AssertionError, 'picture order count'):
            check_slice(skip, 2, None)
        wrong_skip_count = skip[:-1] + bytes([skip[-1] ^ 0x40])
        with self.assertRaisesRegex(AssertionError, 'all-skip P slice'):
            check_slice(wrong_skip_count, 1, None)
        with self.assertRaisesRegex(AssertionError, 'slice tail'):
            check_slice(skip + b'\0', 1, None)


if __name__ == '__main__':
    unittest.main()
