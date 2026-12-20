"""Public numerical controls for the ROM-coordinate checks."""
from pathlib import Path
import math
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_nlog_scale as scale


class NikonNLogScaleTest(unittest.TestCase):
    def test_documentary_knots_bracket_known_unfitted_scale(self):
        for factor in (1, 8):
            knots = scale.fidelity.KNOT_CODES
            x = knots * factor / scale.WHITE_INDEX
            payload = np.array([scale.fidelity.nlog_code(v) for v in x]) * 32768 / 1023
            for witness in scale.crossings(payload).values():
                lower, upper = witness['implied_scale']
                self.assertLessEqual(lower, factor)
                self.assertGreaterEqual(upper, factor)

    def test_log_octaves_tolerate_q15_rounding_but_not_changed_slope(self):
        x = np.maximum(1, scale.fidelity.KNOT_CODES)
        y = np.rint((150 * np.log(x / 2048) + 619) * 32768 / 1023).astype(int)
        expected = 150 * math.log(2) * 32768 / 1023
        self.assertTrue(all(abs(v - expected) < 1 for v in scale.double_steps(y)))
        y[x == 16384] += 16
        self.assertGreater(abs(scale.double_steps(y)[-1] - expected), 1)


if __name__ == '__main__':
    unittest.main()
