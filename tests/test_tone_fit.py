import unittest

import numpy as np

from scripts.fit_tone_model import (
    GAIN_GRID,
    GAIN_SCALE,
    KNOT_CODES,
    MATRIX_SCALE,
    TONE_SCALE,
    Model,
    cube_at,
    fit,
    grid,
    hue_control,
    hue_witness,
    worst_witnesses,
)


class ToneFitTests(unittest.TestCase):
    def test_cube_uses_r_fastest_and_includes_domain_boundaries(self):
        samples = np.array([[0, .4, 1], [.2, 1, .7], [1, 0, .5]])
        nodes = grid(np.linspace(0, 1, 2))
        cube = (nodes[:, [2, 0, 1]] / 2 + .25).reshape(2, 2, 2, 3)
        np.testing.assert_allclose(cube_at(cube, samples), samples[:, [2, 0, 1]] / 2 + .25)

    def test_quantized_lookup_truncates_input_and_rounds_interpolation_half_up(self):
        self.assertEqual(len(KNOT_CODES), 205)
        np.testing.assert_array_equal(KNOT_CODES[[8, 9, -1]], [8, 10, TONE_SCALE])
        tone = np.full((3, len(KNOT_CODES)), 1025)
        tone[:, :9] = 1024
        model = Model(np.eye(3, dtype=int) * MATRIX_SCALE, tone, np.full_like(GAIN_GRID, GAIN_SCALE))
        addresses = np.array([[8.9, 8.9, 8.9], [9, 9, 9]])
        expected = np.array([[1024, 1024, 1024], [1025, 1025, 1025]]) / TONE_SCALE
        np.testing.assert_allclose(model.forward(addresses / TONE_SCALE, quantized=True), expected)

    def test_hue_witness_alternates_and_requires_substantial_channel_error(self):
        witness = hue_witness(hue_control, lambda samples: samples)
        np.testing.assert_array_equal(np.sign(witness["reference_r_minus_g"]), [-1, 1, -1])
        self.assertGreater(witness["shared_curve_lower_bound"], .18)

    def test_worst_witness_reports_all_methods_at_each_methods_own_maximum(self):
        samples = np.array([[.25, .50, .75], [.75, .50, .25]])
        reference = np.zeros_like(samples)
        predictions = {"a": np.array([[0, .50, 0], [0, 0, .25]]),
                       "b": np.array([[.125, 0, 0], [.75, 0, 0]])}
        a, b = worst_witnesses(samples, reference, predictions).values()
        self.assertEqual((a["input_rgb"], a["channel"], a["abs_error"]), ([.25, .50, .75], "G", .50))
        self.assertEqual((b["input_rgb"], b["channel"], b["abs_error"]), ([.75, .50, .25], "R", .75))
        self.assertEqual(a["predicted_rgb"]["b"], [.125, 0, 0])
        self.assertEqual(b["predicted_rgb"]["a"], [0, 0, .25])

    def test_matrix_only_seed_must_satisfy_host_constraints(self):
        with self.assertRaisesRegex(ValueError, "diagonal"):
            fit(hue_control, start_terms=[.5, .5, 0, 0, 0, 0])


if __name__ == "__main__":
    unittest.main()
