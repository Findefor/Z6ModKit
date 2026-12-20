"""Public numerical controls for the RAW12 color revision comparison."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_color_revisions import compare, exposure_references, hue_delta
from check_nlog_tables import nlog_code


class NikonColorRevisionsTest(unittest.TestCase):
    def test_nikon_reference_and_separate_exposure_and_range_controls(self):
        self.assertEqual([round(nlog_code(x)) for x in (0, .18, .9, 1)], [127, 372, 603, 619])
        ref = exposure_references()
        for curve in ('linear', 'nikon'):
            for ev in (-1, 0, 1):
                key = f'{curve}_ev{ev:+}'
                np.testing.assert_allclose(ref[f'{key}_legal'], 16 + ref[f'{key}_full'] * (219/255))
        self.assertEqual(ref['linear_ev+0_full'][[0, -1]].tolist(), [0, 255])
        self.assertEqual(ref['linear_ev+1_legal'][[0, -1]].tolist(), [16, 235])
        self.assertAlmostEqual(ref['linear_ev-1_full'][-1], 127.5)
        np.testing.assert_allclose(ref['nikon_ev+1_full'][[0, -1]],
                                   [nlog_code(value)*255/1023 for value in (0, 2)])
        self.assertGreater(ref['nikon_ev+1_full'][-1], ref['nikon_ev+0_full'][-1])

    def test_chroma_only_change_and_neutral_hue_rejection(self):
        y = np.zeros((1080, 1920), np.uint8)
        u = np.full((540, 960), 128, np.uint8)
        v = u.copy()
        changed = u.copy()
        changed[500, :2] = 126
        delta = compare((y, u, v), (y, changed, v))
        self.assertEqual(delta['frame'], {'Y': [0, 0], 'Cb': [2, 2], 'Cr': [0, 0]})
        self.assertEqual(delta['ramp'], delta['frame'])
        self.assertEqual(delta['patches_changed'], 0)
        self.assertEqual(delta['patches_hue_deg'], [None]*12)

        left = np.array([[0, 120, 129], [0, 130, 128], [0, 129, 128]], dtype=np.uint8)
        right = np.array([[0, 120, 127], [0, 128, 132], [0, 128, 129]], dtype=np.uint8)
        self.assertEqual(hue_delta(left, right), [14.25, None, None])
