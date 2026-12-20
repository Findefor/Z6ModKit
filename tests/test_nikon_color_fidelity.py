"""Public tests of the transfer controls; no firmware or vendor tree required."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_color_fidelity as fidelity


class NikonColorFidelityTest(unittest.TestCase):
    def fixture(self):
        regs = fidelity.balances(bytes(0x6000), (256,)*4)
        regs = fidelity.changed_regs(regs, 0xbac, '<I', (256,))
        regs = fidelity.matrix_words(regs, 0xb00, np.eye(3)*1024, 13)
        regs = fidelity.matrix_words(regs, 0xb64, fidelity.YCC_Q9, 12)
        for reg in fidelity.RGB[::2]:
            tone = np.minimum(fidelity.KNOT_CODES*2, 32768)
            regs = fidelity.changed_regs(regs, reg, '<205H', tone)
        return fidelity.control(regs, fidelity.Y_GAINS)

    def test_gain_order_and_signedness(self):
        rgb = np.array([[[100, 100, 100]]], dtype=np.uint16)
        regs = fidelity.balances(self.fixture(), (512,)*4)
        pre = fidelity.stages(rgb, fidelity.site_offset(regs, True, 256))
        post = fidelity.stages(rgb, fidelity.site_offset(regs, False, 256))
        self.assertEqual(pre['tone_index'].ravel().tolist(), [1312]*3)
        self.assertEqual(post['tone_index'].ravel().tolist(), [1056]*3)
        # Negative post input is stored as uint16 in both pinned C jobs.
        post = fidelity.site_offset(self.fixture(), False, -256)
        signed = fidelity.stages(rgb, post, signed_post=True)
        self.assertEqual(signed['tone_index'].ravel().tolist(), [144]*3)
        self.assertEqual(fidelity.stages(rgb, post)['tone_index'].ravel().tolist(), [32768]*3)
        pre = fidelity.site_offset(self.fixture(), True, -256)
        np.testing.assert_array_equal(signed['rgb_q15'], fidelity.stages(rgb, pre)['rgb_q15'])

    def test_independent_mapping_and_rounding(self):
        neutral = np.array([[0, 128, 128], [255, 128, 128]])
        np.testing.assert_array_equal(fidelity.legal(neutral), [[16, 128, 128], [235, 128, 128]])
        codes = np.array([[[42.5, 0, 256.0]]])
        np.testing.assert_array_equal(fidelity.quantize(codes), [[[43, 0, 255]]])
        np.testing.assert_array_equal(fidelity.quantize(codes, rounding=False), [[[42, 0, 255]]])
        self.assertEqual(fidelity.predict_checks(np.array([[[42, 0, 255]]]), codes), {'Y': 1, 'Cb': 0, 'Cr': 0})
        with self.assertRaisesRegex(ValueError, 'beyond a half-code tie'):
            fidelity.predict_checks(np.array([[[40, 0, 255]]]), codes)
        with self.assertRaisesRegex(ValueError, 'beyond a half-code tie'):
            fidelity.predict_checks(np.array([[[43, 1, 255]]]), codes)

    def test_fixed_raw_calibration_and_nominal_18_percent_coordinates(self):
        np.testing.assert_array_equal(fidelity.raw_levels(np.array([0, 64, 4095]), black=64), [0, 0, 4095])
        np.testing.assert_array_equal(fidelity.raw_levels(np.array([0, 3840, 4095]), white=3840), [0, 4095, 4095])
        rgb = fidelity.target()
        sample = fidelity.sample_regions(rgb)
        self.assertEqual(sample['ramp'][fidelity.GRAY].tolist(), [737]*3)
        self.assertEqual(sample['exposure'][8].tolist(), [737]*3)
        self.assertEqual([round(fidelity.nlog_code(x)) for x in (0, .18, .9, 1)], [127, 372, 603, 619])


    def test_cold_fixture_requires_all_same_event_digests(self):
        regs = self.fixture()
        raw = bytes(fidelity.COLD_RAW)
        y = bytes(fidelity.COLD_Y)
        c = bytes(fidelity.COLD_FRAME-fidelity.COLD_Y)
        hash_of = fidelity.chart.digest
        log = [f'VF 26049331000 job 4 0 3040 12 4 4 2014 1130 2016 {hash_of(regs)} {hash_of(c)}',
               'BY fe 4 7 15 1 3435200 0',
               f'PX 26049 raw 4 {fidelity.COLD_RAW} {hash_of(raw)}',
               f'PX 26049 dev 7 82c00000 {hash_of(y)}']
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'develop-4.bin'
            path.write_bytes(regs+raw+y+c)
            self.assertEqual(fidelity.cold_fixture(path, log)[-1]['develop_generation'], 7)
            path.write_bytes(regs+b'\xff'+raw[1:]+y+c)
            with self.assertRaisesRegex(ValueError, 'same event'):
                fidelity.cold_fixture(path, log)
            path.write_bytes(regs+raw+y+c)
            log[-1] = log[-1].replace('26049', '26050')
            with self.assertRaisesRegex(ValueError, 'same event'):
                fidelity.cold_fixture(path, log)


if __name__ == '__main__':
    unittest.main()
