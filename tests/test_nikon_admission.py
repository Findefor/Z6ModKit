import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_admission import validate


def delivered():
    return dict(picture=dict(flags=4, format=[0, 1, 4], depth_tone=[0, 0, 0, 0], rectangle=[0]*8,
                             preset_id=1, preset_pointer=0x119ef678, preset_name='STANDARD',
                             converted=[140, 136, 132]),
                mask=2, snapshot=[1, 1, 1], live=[1, 1, 1, 1], pending=0,
                decisions=[0x1045c158, 0x10459c36, 0x10459da0],
                notices=[[[0x168c, 0]], [[0x1b0c, 1]], [[0x168c, 1]], [[0x1906, 1]]],
                stores=[[0x1045b22c, 0x18c, 1, 0, 1], [0x1045b17c, 0x35, 1, 0, 1],
                        [0x1045b1e4, 0x168, 4, 0, 1]],
                admission=[dict(pair=[0, 0x80000001], ready=1, slot=0, free=0, inhibit=1)],
                queued=[[0x1906, 1, 1]], derived=[[0x103d4ec0, 1]], accepted=[], result=0, mode_test=[1], output_job=[7, 9])


class AdmissionTest(unittest.TestCase):
    def test_equal_error_bits_do_not_substitute_the_rejection_site(self):
        row = delivered()
        validate('C1.70', 'delivered', row)
        for site in (0x10459cc2, 0x10459d50):
            with self.subTest(site=site), self.assertRaisesRegex(ValueError, 'decisions'):
                validate('C1.70', 'delivered', dict(row, decisions=row['decisions'][:-1]+[site]))

    def test_queued_ready_value_does_not_imply_delivery(self):
        row = delivered()
        row['notices'].pop()
        with self.assertRaisesRegex(ValueError, 'notices'):
            validate('C1.70', 'delivered', row)

    def test_1906_inhibit_without_either_depth_or_lane(self):
        row = delivered()
        row['picture'].update(flags=0, depth_tone=[1, 0, 0, 0])
        row['output_job'] = [29, 6]
        validate('C1.70', 'eight_no_lane', row)
        with self.assertRaisesRegex(ValueError, 'mode and job'):
            validate('C1.70', 'eight_no_lane', dict(row, output_job=[7, 9]))

    def test_ready_record_does_not_imply_admission(self):
        row = copy.deepcopy(delivered())
        row['admission'][0]['pair'] = [1, 0]
        with self.assertRaisesRegex(ValueError, 'admission'):
            validate('C1.70', 'delivered', row)


if __name__ == '__main__':
    unittest.main()
