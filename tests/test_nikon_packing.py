from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_packing import verify_iip_words, w8_pitch


class NikonPackingTest(unittest.TestCase):
    def test_discriminating_widths(self):
        # 2027 × 1.5 = 3040.5. Truncating before alignment makes 3040,
        # whereas rounding up first gives 3056; neither asserts row payload.
        self.assertEqual(w8_pitch(2027, 2), 3040)
        self.assertEqual(w8_pitch(2027, 0), 2032)
        self.assertEqual(w8_pitch(1929, 2), 2896)
        self.assertEqual(w8_pitch(1936, 2), 2912)

    def test_iip_control_differential_rejects_pitch_or_tag_change(self):
        live = (0x09010001, 0x15500, 0, 0, 3024, 3024, 0, 0, 0x046a07de, 0, 0x342420, 0, 0)
        expected = (0x09000001, *live[1:])
        verify_iip_words(live, expected, 0, 0x09000001)
        verify_iip_words(live, live, None, None)
        shifted = (*live[:10], 0x342620, 0, 0)
        verify_iip_words(live, shifted, 10, 0x342620)
        with self.assertRaises(AssertionError):
            verify_iip_words(live, shifted, None, None)
        for observed in ((0x09000201, *live[1:]), (*expected[:4], 2016, *expected[5:]), expected[:-1]):
            with self.subTest(observed=observed), self.assertRaises(AssertionError):
                verify_iip_words(live, observed, 0, 0x09000001)


if __name__ == '__main__':
    unittest.main()
