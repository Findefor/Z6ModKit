from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_nlog_toe import compare, predict


class NikonNLogToeTest(unittest.TestCase):
    def test_fixed_witnesses_separate_the_toe_candidates(self):
        examples = (
            (544, 13186, (13185, 13184), 'neither'),
            (576, 13432, (13432, 13431), 'F1'),
            (672, 14122, (14122, 14121), 'F1'),
        )
        for x, word, expected_codes, match in examples:
            with self.subTest(x=x):
                prediction = predict(x)
                self.assertEqual(prediction['nearest'], expected_codes)
                self.assertEqual(compare(prediction, word)['match'], match)
                self.assertEqual(compare(prediction, expected_codes[1])['match'], 'F2')

    def test_matches_allow_half_word_ties_without_assuming_rom_rounding(self):
        prediction = dict(x=544, clipped=(15.5, 16.5))
        self.assertEqual(compare(prediction, 16)['match'], 'both')
        self.assertEqual(compare(prediction, 15)['match'], 'F1')
        self.assertEqual(compare(prediction, 17)['match'], 'F2')
        self.assertEqual(compare(prediction, 18)['match'], 'neither')

    def test_observed_limits_are_separate_from_formula(self):
        black, high = predict(0), predict(30464)
        self.assertTrue(all(y < 4095.5 for y in black['unclipped']))
        self.assertTrue(all(y > 32736.5 for y in high['unclipped']))
        self.assertEqual(black['nearest'], (4096, 4096))
        self.assertEqual(high['nearest'], (32736, 32736))

    def test_both_log_branches_agree_above_the_join(self):
        for x in (736, 1024, 30208):
            with self.subTest(x=x):
                first, second = predict(x)['unclipped']
                self.assertAlmostEqual(first, second, places=9)


if __name__ == '__main__':
    unittest.main()
