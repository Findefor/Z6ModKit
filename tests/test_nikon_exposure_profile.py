import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_exposure_profile as factor


class ExposureProfileTests(unittest.TestCase):
    def test_fixed_raw_convention_is_not_sensor_exposure(self):
        levels = np.array([0., .18, .8, 1.0])
        unit = factor.synthetic_raw(levels, 1)
        high = factor.synthetic_raw(levels, 16.765)
        nominal = factor.synthetic_raw(levels, 1, nominal=True)
        np.testing.assert_array_equal(unit, [252, 944, 3327, 4095])
        np.testing.assert_array_equal(high, [252, 4095, 4095, 4095])
        np.testing.assert_array_equal(nominal, [0, 737, 3276, 4095])
        np.testing.assert_array_equal(nominal, factor.synthetic_raw(levels, 16.765, nominal=True))

    def test_analog_only_cross_holds_scene_marker_and_fe_gain(self):
        scene = object()
        sample = dict(exposure=2.095, gains=[1.00171] * 4, shape='original')
        off = dict(exposure=16.765, gains=[1.00146] * 4, shape='different')
        with patch.object(factor.live, 'render_scene', side_effect=[b'low', b'high', b'digital']) as render:
            raws = factor.same_scene_raws(None, scene, {'nlog': b'low'}, {'nlog': sample, 'off': off})
        self.assertEqual(raws, {'before': b'low', 'after': b'high', 'digital-only': b'digital'})
        for call, changed in zip(render.call_args_list, ({}, {'exposure': off['exposure']}, {'gains': off['gains']})):
            self.assertEqual(call.args[1:], (scene, {**sample, **changed}, factor.live.FE))

    def test_decisive_profile_contrasts_do_not_conflate_interaction(self):
        def triplet(y):
            return np.array([[[y, 512, 512]]], dtype=np.int16)
        values = {('before', 'nlog'): triplet(200), ('before', 'off'): triplet(100),
                  ('after', 'nlog'): triplet(420), ('after', 'off'): triplet(250)}
        d = factor.contrasts(values)
        expected = {'profile_before': 100, 'profile_after': 170, 'exposure_nlog': 220,
                    'exposure_off': 150, 'interaction': 70}
        self.assertEqual({name: row['mean_delta'][0] for name, row in d.items()}, expected)
        self.assertTrue(all(row['changed_quads_y_cb_cr'] == [1, 0, 0] for row in d.values()))

    def test_raw12_chart_packing_preserves_rggb_and_phase(self):
        rgb = np.broadcast_to(np.array([3851, 999, 177], dtype=np.uint16), (factor.QH, factor.QW, 3))
        restored = factor.mipu.unpack_raw12(factor.pack_chart(rgb))
        np.testing.assert_array_equal(restored[4:6, 4:6], [[3851, 999], [999, 177]])

    def test_preclamp_projection_differs_from_byte_promotion(self):
        projected = factor.tap10(np.array([91.9, 128., 128.31], dtype=np.float32))
        np.testing.assert_array_equal(factor.q10(projected), [369, 512, 513])
        self.assertAlmostEqual(factor.nlog_code(.18), 372.032129, places=5)


if __name__ == '__main__':
    unittest.main()
