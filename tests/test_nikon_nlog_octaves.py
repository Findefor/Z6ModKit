import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_nlog_octaves import (coefficient_bounds, fit, heldout_predictions, model_grid,
                                     octave_interval, octave_rows, unsaturated)


class NikonNLogOctavesTest(unittest.TestCase):
    def setUp(self):
        self.samples = [(x, int(5*math.log2(x)+2*x+3)) for x in (1, 2, 4, 8, 16, 32, 64)]

    def test_exact_octaves_cancel_linear_and_constant_terms(self):
        rows = octave_rows(self.samples)
        self.assertEqual([r['invariant'] for r in rows], [5]*5)
        self.assertEqual(octave_interval(rows), (2, 8))
        bounds = coefficient_bounds(self.samples[:3])
        self.assertAlmostEqual(bounds['interval'][0], 2)
        self.assertAlmostEqual(bounds['interval'][1], 8)

    def test_unavailable_double_and_saturation_do_not_make_triples(self):
        points, rail = unsaturated((0, 1, 2, 4, 16, 32, 64, 128),
                                   (0, 1, 3, 5, 6, 8, 8, 8))
        self.assertEqual(rail, 32)
        self.assertEqual([row['x'] for row in octave_rows(points)], [1])

    def test_fixed_coefficient_quantization_accepts_linear_and_rejects_alternative(self):
        result, vertices = fit(self.samples, 5)
        self.assertTrue(vertices)
        self.assertTrue(result['feasible'])
        self.assertGreater(result['b_interval'][0], 0)
        self.assertAlmostEqual(result['b'], 2)
        self.assertAlmostEqual(result['c'], 3)
        rejected, vertices = fit(self.samples, 25)
        self.assertFalse(rejected['feasible'])
        self.assertFalse(vertices)

    def test_heldout_data_cannot_influence_frozen_predictions(self):
        original = heldout_predictions(self.samples, 5)
        self.assertEqual(original['centre_misses'], [])
        self.assertEqual(original['envelope_misses'], [])
        changed = list(self.samples)
        changed[1] = (2, 500)
        replay = heldout_predictions(changed, 5)
        self.assertEqual(replay['fit'], original['fit'])
        self.assertEqual([r['interval'] for r in replay['predictions']],
                         [r['interval'] for r in original['predictions']])
        self.assertEqual(replay['envelope_misses'], [2])

    def test_grid_reads_the_model_coordinates_without_interpolation(self):
        source = b"""static void tone_knots(uint32_t *x) {
            static const uint8_t seg_n[] = {8,4,4,12,8,24,16,16,112};
        }"""
        grid = model_grid(source)
        self.assertEqual((len(grid), grid[9], grid[-2], grid[-1]), (205, 10, 32512, 32768))
        with self.assertRaisesRegex(ValueError, 'missing tone_knots'):
            model_grid(b'unknown symbol')


if __name__ == '__main__':
    unittest.main()
