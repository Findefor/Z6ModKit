import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_precision10 as precision


class Precision10Tests(unittest.TestCase):
    def test_exact_box_rounding_on_asymmetric_footprints(self):
        plane = np.array([[0, 1, 2, 3, 4], [6, 7, 8, 9, 10], [12, 13, 14, 15, 16]], np.uint8)
        self.assertEqual(precision.box_plane(plane, 3, 2).tolist(), [[1, 3, 4], [10, 12, 13]])

    def test_wrong_depth_and_partial_frame_fail_closed(self):
        frame = np.zeros(sum(precision.SAMPLES), dtype='<u2')
        with self.assertRaisesRegex(ValueError, 'wrong 10-bit frame size'):
            precision.samples(frame.tobytes()[:-1])
        frame[-1] = 1024
        with self.assertRaisesRegex(ValueError, 'upper six bits'):
            precision.samples(frame.tobytes())

    def test_equal_high_bytes_cannot_hide_a_lost_low_bit_or_swapped_chroma(self):
        y = np.full(precision.SAMPLES[0], 517, '<u2')
        cb = np.full(precision.SAMPLES[1], 411, '<u2')
        cr = np.full(precision.SAMPLES[2], 663, '<u2')
        original = b''.join(p.tobytes() for p in (y, cb, cr))
        precision.compare(original, [original])
        for name, plane in zip(precision.PLANES, (y, cb, cr)):
            for bit in (1, 2):
                plane[0] ^= bit
                corrupted = b''.join(p.tobytes() for p in (y, cb, cr))
                with self.assertRaisesRegex(ValueError, f"'{name}': 1"):
                    precision.compare(corrupted, [original])
                plane[0] ^= bit
        with self.assertRaisesRegex(ValueError, 'decoded sample mismatch'):
            precision.compare(b''.join(p.tobytes() for p in (y, cr, cb)), [original])
        with self.assertRaisesRegex(ValueError, 'wrong 10-bit decoded byte count'):
            precision.compare(original[:-1], [original])

    def test_raw_perturbation_changes_only_bit_zero(self):
        ramp, chart, control = precision.stimuli()
        self.assertFalse(np.array_equal(ramp, chart))
        self.assertTrue(np.all(chart ^ control == 1))
        self.assertTrue(np.all(chart < 4096))


if __name__ == '__main__':
    unittest.main()
