"""Small public controls. No C compilation, external media, master or FFmpeg required."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import color_bench as bench
    import color_chart as chart


class ChartTests(unittest.TestCase):
    def test_raw12_order_and_inverse(self):
        image = chart.chart(13)
        inverted = chart.chart(13, True)
        self.assertTrue(np.all(image+inverted == 4095))
        data = chart.pack(image)
        # Full red begins at quad row 300: R=FFF, Gr=0; Gb=B=0.
        start = 600*2880
        self.assertEqual(data[start:start+3], b'\xff\x0f\x00')
        self.assertEqual(data[start+2880:start+2883], bytes(3))
        self.assertTrue(np.array_equal(chart.unpack(data), image))
        with self.assertRaises(ValueError):
            chart.unpack(data[:-1])

    def test_range_histogram_and_quantization(self):
        target = np.array([-7., 0., 4.5, 254.8, 255., 271.])
        observation = chart.stats(np.array([0, 0, 5, 255, 255, 255], np.uint8), target)
        self.assertEqual(observation['histogram'], {0: 2, 5: 1, 255: 3})
        self.assertEqual(observation['predicted_clip'], [1, 1])
        self.assertEqual(observation['rails'], [2, 3])
        self.assertEqual(observation['changed'], 0)
        self.assertAlmostEqual(observation['quantization_rms'], np.sqrt(.29/6), places=6)

    def test_stage_layouts_and_chroma_order(self):
        original = chart.quantize(chart.reference(chart.chart(49)))
        for fmt in ('nv12', 'yuv420p'):
            frame = chart.join(original, fmt)
            self.assertTrue(all(np.array_equal(a, b) for a, b in zip(original, chart.split(frame, fmt))))
            with self.assertRaises(ValueError):
                chart.split(frame[:-1], fmt)
        self.assertFalse(np.array_equal(original[1], original[2]))

    def test_wrong_polarity_and_corrupt_marker(self):
        y = chart.quantize(chart.reference(chart.chart(25, True)))[0]
        self.assertEqual(chart.identify(y, True), 25)
        with self.assertRaises(ValueError):
            chart.identify(y, False)
        y[:120, :120] = y[:120, 960:1080]
        with self.assertRaises(ValueError):
            chart.identify(y, True)

    def test_chroma_shift_frame_substitution_and_wrong_transfer(self):
        bench.controls()

    def test_reference(self):
        bench.validate(json.loads(bench.TRACE.read_text()))

    def test_reject_merged_revisions(self):
        witness = json.loads(bench.TRACE.read_text())
        witness['direct'][bench.NEW] = witness['direct'][bench.OLD]
        with self.assertRaises(AssertionError):
            bench.validate(witness)

    def test_reject_missing_last_idr(self):
        witness = json.loads(bench.TRACE.read_text())
        witness['inverse'][bench.OLD]['ids'][-1] = 50
        with self.assertRaises(AssertionError):
            bench.validate(witness)


if __name__ == '__main__':
    unittest.main()
