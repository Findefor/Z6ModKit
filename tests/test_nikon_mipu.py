from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_mipu import verify_geometry, movie_witness


class NikonMipuTest(unittest.TestCase):
    def test_projection_never_promotes_lower_success_to_permission(self):
        row = dict(picture=dict(preset_name='STANDARD'),
                   movie=dict(sha256='fixture', decoded=15, timescale=30000, duration=15015))
        self.assertEqual(movie_witness('C1.70', row)['observed'],
                         {'file_fps': '29.97', 'video_codec': 'h264_avc'})
        row['movie']['timescale'] = 120000
        self.assertEqual(movie_witness('C1.62', row)['observed']['file_fps'], '119.88')

    def test_matched_rate_wide_geometry_is_not_a_packed_model_write(self):
        descriptor = dict(tag=1, format=2, active=(2014, 1130), pitch=(3024, 3024), crop=(4, 4))
        registers = dict(crop_y_height=0x0004046a, width_crop_x=0x07de0004, pitch=3024)
        verify_geometry(7, descriptor, registers, 1010, [2014])
        for tail, lengths in ((3, [3021]), (0, [3024]), (1010, [2014, 3021])):
            with self.subTest(tail=tail, lengths=lengths), self.assertRaisesRegex(ValueError, 'model widths'):
                verify_geometry(7, descriptor, registers, tail, lengths)

    def test_rejects_stale_geometry_another_pitch_or_overwritten_padding(self):
        descriptor = dict(tag=2, format=0, active=(2014, 1130), pitch=(2016, 2016), crop=(4, 4))
        registers = dict(crop_y_height=0x0004046a, width_crop_x=0x07de0004, pitch=2016)
        verify_geometry(6, descriptor, registers, 2, [2014])
        with self.assertRaisesRegex(ValueError, 'descriptor geometry'):
            verify_geometry(6, dict(descriptor, active=(2012, 1130)), registers, 2, [2014])
        with self.assertRaisesRegex(ValueError, 'MIPU geometry'):
            verify_geometry(6, descriptor, dict(registers, pitch=3024), 2, [2014])
        with self.assertRaisesRegex(ValueError, 'untouched bytes'):
            verify_geometry(6, descriptor, registers, 0, [2014])


if __name__ == '__main__':
    unittest.main()
