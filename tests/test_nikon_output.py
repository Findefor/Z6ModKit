import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_output import validate


def joint_row():
    return dict(record_movie=1, admission=2, template=4, mask=2, live=[0, 0, 0],
                mode=7, job=9, snapshot=dict(flags=4, format=[0, 1, 4], depth_tone=[0]*4,
                                              preset_id=1, preset_name='STANDARD',
                                              preset_pointer=0x119ef678, converted=[140, 136, 132]),
                packets=[[0x103f04c2, 2], [0x1031fb46, 2]],
                writes=dict(admission=[[0x1034f484, 1, 2]], template=[[0x1035638e, 4, 4]],
                            snapshot=[[0x1035d200, 4, 4]]))


class NikonOutputTest(unittest.TestCase):
    def test_defensible_positive_and_short_builder_veto(self):
        row = joint_row()
        validate('C1.70', row)
        row.update(record_movie=0, admission=1, mode=29, job=6)
        row['snapshot']['flags'] = 0
        row['writes']['admission'] = []
        row['writes']['snapshot'].append([0x10355b1e, 4, 0])
        validate('C1.70', row, full_builder=False)
        row['writes']['snapshot'].pop()
        with self.assertRaisesRegex(ValueError, 'snapshot writes'):
            validate('C1.70', row, full_builder=False)

    def test_job_and_retained_standard_are_independent_requirements(self):
        row = joint_row()
        with self.assertRaisesRegex(ValueError, 'job'):
            validate('C1.70', dict(row, job=6))
        changed = copy.deepcopy(row)
        changed['snapshot']['preset_name'] = 'NEUTRAL'
        with self.assertRaisesRegex(ValueError, 'name'):
            validate('C1.70', changed)
        changed = copy.deepcopy(row)
        changed['snapshot']['format'] = [0, 1, 0]
        with self.assertRaisesRegex(ValueError, 'snapshot format'):
            validate('C1.70', changed)

    def test_host_accounting_cannot_replace_the_template_store(self):
        row = joint_row()
        row['writes']['template'] = []
        with self.assertRaisesRegex(ValueError, 'template writes'):
            validate('C1.70', row)

    def test_dequeued_payload_must_match_original_lane_request(self):
        row = joint_row()
        row['packets'][1][1] = 0
        with self.assertRaisesRegex(ValueError, 'original queue packets'):
            validate('C1.70', row)


if __name__ == '__main__':
    unittest.main()
