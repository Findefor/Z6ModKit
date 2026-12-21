from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_avc_sample_depth import check_samples, pack_frames, sentinel_frames, sps_format


class SampleDepthTest(unittest.TestCase):
    def test_each_plane_and_low_bit_is_distinguishable(self):
        frames = sentinel_frames()
        base = frames[0]
        for index, frame in enumerate(frames[1:]):
            changed_plane, bit = divmod(index, 2)
            for plane, (actual, original) in enumerate(zip(frame, base)):
                mask = 1 << bit if plane == changed_plane else 0
                self.assertTrue(all((a ^ b) == mask for a, b in zip(actual, original)))
            with self.assertRaisesRegex(ValueError, 'decoded sample mismatch'):
                check_samples(pack_frames([base], 'yuv420p10le'), [frame], 10)

    def test_reject_swapped_chroma_and_wrong_sample_count(self):
        base, *_ = sentinel_frames()
        y, cb, cr = base
        data = pack_frames([base], 'yuv420p10le')
        check_samples(data, [base], 10)
        with self.assertRaisesRegex(ValueError, "'Cb': 256, 'Cr': 256"):
            check_samples(pack_frames([(y, cr, cb)], 'yuv420p10le'), [base], 10)
        for wrong in (data[:-1], data + b'\0', data + data):
            with self.assertRaisesRegex(ValueError, 'wrong decoded byte count'):
                check_samples(wrong, [base], 10)

    def test_sps_depth_fields_not_profile_label(self):
        # SPS prefix ending in ue(seq_parameter_set_id=0, chroma=1, luma=0, chroma=0).
        eight = bytes.fromhex('00000167f4000aac')
        # Same profile, ue(0, 1, 2, 2).
        ten = bytes.fromhex('0000000167f4000aa6c0')
        self.assertEqual(sps_format(eight)['luma_bits'], 8)
        self.assertEqual(sps_format(ten)['chroma_bits'], 10)
        with self.assertRaisesRegex(ValueError, 'missing or inconsistent SPS'):
            sps_format(eight + ten)
        with self.assertRaisesRegex(ValueError, 'Truncated SPS'):
            sps_format(ten[:-1])
