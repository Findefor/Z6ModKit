import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_spatial as spatial


class SpatialRegressionTests(unittest.TestCase):
    def test_quad_collapses_distinct_one_pixel_orientations(self):
        x = spatial.stripes(1, 'vertical')[:8, :8].astype(np.float32)
        y = spatial.stripes(1, 'horizontal')[:8, :8].astype(np.float32)
        self.assertFalse(np.array_equal(x, y))
        quad = spatial.quad_rgb(x)
        np.testing.assert_array_equal(quad, spatial.quad_rgb(y))
        np.testing.assert_array_equal(quad, np.broadcast_to([512, 1536, 2560], quad.shape))
        self.assertFalse(np.array_equal(quad, spatial.quad_rgb(3072 - x)))
        unequal = y.copy()
        unequal[::2, 1::2] *= 1.25
        unequal[1::2, ::2] *= .75
        self.assertFalse(np.array_equal(spatial.quad_rgb(unequal), quad))
        for width in (2, 4):
            v = spatial.stripes(width, 'vertical')[:8, :8].astype(np.float32)
            h = spatial.stripes(width, 'horizontal')[:8, :8].astype(np.float32)
            self.assertFalse(np.array_equal(spatial.quad_rgb(v), spatial.quad_rgb(h)))

    def test_demosaic_keeps_observed_cfa_samples_at_borders_and_inside(self):
        rgb = np.arange(10 * 12 * 3, dtype=np.float32).reshape(10, 12, 3)
        sites = spatial.mosaic(rgb)
        for edge in (False, True):
            np.testing.assert_array_equal(spatial.mosaic(spatial.demosaic(sites, edge=edge)), sites)
            solid = np.broadcast_to([2944, 1920, 1024], rgb.shape).astype(np.float32)
            np.testing.assert_array_equal(spatial.demosaic(spatial.mosaic(solid), edge=edge), solid)

    def test_edge_preserves_two_pixel_neutral_stripes_but_not_universal_truth(self):
        for orientation in ('horizontal', 'vertical'):
            sites = spatial.stripes(2, orientation)[:10, :12].astype(np.float32)
            target = np.broadcast_to(sites[..., None], (*sites.shape, 3))
            np.testing.assert_array_equal(spatial.demosaic(sites, edge=True), target)
            self.assertFalse(np.array_equal(spatial.demosaic(sites, edge=False), target))
        # Distinct known RGB scenes can share all measured CFA samples.
        alternative = target.copy()
        alternative[::2, ::2, 1] += 800
        np.testing.assert_array_equal(spatial.mosaic(target), spatial.mosaic(alternative))
        self.assertGreater(float(np.abs(alternative - target).sum()), 0)

    def test_420_decimation_rounds_chroma_and_does_not_repeat_y(self):
        words = np.array([[[101, 510, 514], [102, 512, 516]],
                          [[103, 512, 516], [104, 512, 516]]], dtype=np.uint16)
        y, cb, cr = spatial.to_middle10(words)
        np.testing.assert_array_equal(y, [[101, 102], [103, 104]])
        np.testing.assert_array_equal(cb, [[512]])
        np.testing.assert_array_equal(cr, [[516]])

    def test_sine_meter_separates_target_and_spurious_frequency(self):
        pixels = np.arange(256)
        good = np.tile(512 + 256 * np.cos(2*np.pi*24*pixels/256), (256, 1))
        spurious = good + 64 * np.cos(2*np.pi*48*pixels/256)
        result = spatial.sine_metrics(spurious, good, 'vertical', 24)
        self.assertEqual(result['response'], 1.0)
        self.assertEqual(result['phase_deg'], 0.0)
        self.assertEqual(result['off_target_over_input'], .25)


if __name__ == '__main__':
    unittest.main()
