from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_packing import gate_budget, stride_models, verify_iip_words, w8_pitch


class NikonPackingTest(unittest.TestCase):
    def test_no_unique_packing_from_even_widths(self):
        for w in range(1984, 2048, 2):
            models = stride_models(w)
            self.assertEqual(models['two_in_three'], models['tight_12'])
            self.assertEqual(models['tight_12'], w8_pitch(w, 2))
            self.assertLess(models['tight_10'], w8_pitch(w, 2))
            self.assertGreater(models['word'], w8_pitch(w, 2))
        self.assertGreater(stride_models(2027)['tight_12'], w8_pitch(2027, 2))

    def test_open_gate_budgets_are_not_sensor_or_codec_claims(self):
        mid = gate_budget(3008, 2000, 4512, 20158464)
        self.assertEqual(mid['square_pixel_dar'], '188/125')
        self.assertEqual(mid['sar_for_exact_3_2'], '375/376')
        self.assertEqual(mid['raw_minimum_bytes'], {'10': 7520000, '12': 9024000})
        self.assertEqual(mid['hypothetical_spare']['422'], 2110464)
        self.assertIsNone(mid['sensor_window'])
        self.assertIsNone(mid['codec'])
        large = gate_budget(6048, 4024, 9072, 20158464)
        self.assertLess(large['hypothetical_spare']['420'], 0)
        with self.assertRaises(ValueError):
            gate_budget(3009, 2000, 4512, 20158464)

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
