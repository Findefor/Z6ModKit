from decimal import Decimal as D
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_nlog_affine import (
    HALF, MODELS, ROM_WORDS, WITNESSES, affine_intervals, controls, formula, shadow_rows,
)
from check_nikon_nlog_toe import predict


class NikonNLogAffineTest(unittest.TestCase):
    def test_decisive_toe_node_is_outside_both_upper_anchor_projections(self):
        for model, minimum_gap in zip(MODELS, (0.055, 0.140)):
            with self.subTest(model=model):
                result = affine_intervals(ROM_WORDS, model)
                self.assertTrue(result['excluded'])
                self.assertLess(result['anchors_allow_toe_output'][1], ROM_WORDS[0]-0.5)
                self.assertGreater(result['input_gap'], minimum_gap)

    def test_identity_and_perturbed_controls_share_original_anchors(self):
        for model in MODELS:
            with self.subTest(model=model):
                result = controls(ROM_WORDS, model)
                self.assertFalse(result['identity']['excluded'])
                self.assertTrue(result['perturbed']['excluded'])
                for case in result.values():
                    self.assertEqual(case['words'][1:], ROM_WORDS[1:])

    def test_projection_allows_known_nonidentity_transform(self):
        transformed = [D('1.002') * x + D('1.25') for x in WITNESSES]
        for model in MODELS:
            with self.subTest(model=model):
                words = [int(formula(z, model) + HALF) for z in transformed]
                result = affine_intervals(words, model)
                self.assertFalse(result['excluded'])
                for z, (low, high) in zip(transformed, result['inverse']):
                    self.assertLessEqual(low, float(z))
                    self.assertGreaterEqual(high, float(z))

    def test_decimal_formula_agrees_with_previous_transcription(self):
        for x in (0, 8, 544, 672, 704, 720, 736, 6400, 29440):
            for index, model in enumerate(MODELS):
                with self.subTest(x=x, model=model):
                    expected = predict(x)['unclipped'][index]
                    self.assertAlmostEqual(float(formula(D(x), model)), expected, places=9)

    def test_shadow_green_delta_does_not_change_common_residual(self):
        grid = (8, 544, 736)
        red = (4645, 13186, 14548)
        green = (4251, 13186, 14548)
        first, second = shadow_rows(grid, red, green)
        self.assertEqual(first['green_minus_red'], -394)
        self.assertAlmostEqual(first['residual_red_blue'][0], 0.8229321731)
        self.assertEqual(second['green_minus_red'], 0)
        self.assertGreater(second['residual_red_blue'][0], 0.5)


if __name__ == '__main__':
    unittest.main()
