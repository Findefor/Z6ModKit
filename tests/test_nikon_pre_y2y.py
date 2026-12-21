"""Public tests of the pre-Y2Y discriminators (no firmware or vendor tree)."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_pre_y2y as pre


class NikonPreY2YTest(unittest.TestCase):
    def test_affine_interval_control_covers_scale_and_pedestal(self):
        x = np.arange(4096, dtype=float)/4095
        for scale, pedestal in ((1, 0), (8, 0), (3, .02)):
            y = pre.fidelity.quantize(pre.forward(x * scale + pedestal))
            bounds = pre.affine_bounds(y, minimum_raw=1024)
            self.assertLessEqual(bounds['lower'], scale)
            self.assertGreaterEqual(bounds['upper'], scale)
        with self.assertRaisesRegex(ValueError, 'no discriminating affine witness'):
            pre.affine_bounds(np.full(4096, 255, dtype=np.uint8))

    def test_affine_interval_rejects_monotonic_non_affine_exposure(self):
        x = np.arange(4096, dtype=float)/4095
        y = pre.fidelity.quantize(pre.forward(x + x*x))
        bounds = pre.affine_bounds(y, minimum_raw=1024, slack=pre.KNOT_SLACK)
        self.assertGreater(bounds['lower'], bounds['upper'])
        for a, b in (bounds['lower_pair'], bounds['upper_pair']):
            self.assertTrue(1024 <= a < b <= 4095)

    def test_d65_bt2020_matrix_preserves_neutral_axis(self):
        luma, matrix = pre.d65_bt2020_ycc()
        np.testing.assert_allclose(luma, [.2627, .6780, .0593], atol=3e-6)
        np.testing.assert_array_equal(matrix.sum(axis=1), [512, 0, 0])
        np.testing.assert_array_equal(matrix[:, 0], [135, -71, 256])


if __name__ == '__main__':
    unittest.main()
