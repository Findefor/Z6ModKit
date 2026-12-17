import copy
import hashlib
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_joint import edid, validate


def response():
    payload = edid(True)
    return dict(commands=[[0x50, i] for i in range(0, 256, 8)], bursts=list(range(0, 256, 8)),
                callback=[0x800000, 0x800000], waits=[[16, 100, 0], [2, 1000, 2]]*2,
                block_checks=[[1, 1], [1, 1]], parsed=[hashlib.sha256(block).hexdigest()
                                                       for block in (payload[:128], payload[128:])],
                report=[[0x4206101e, 1, 18]], notice=[[0x42061200, 1]], sink=1, state=1,
                timeline=['callback', 'block_check', 'parser']*2 + ['report', 'notice', 'output_state', 'snapshot'],
                output=dict(saved=[0, 0], live=[0, 0, 0], state_3300=0, record=0, writes=[[0x16a5, 0]],
                            dispatch=[], rule_inputs=[[1, 0, 0, 0, 0, 0]]),
                snapshot=dict(flags=0, format=[0, 1, 4], depth_tone=[0, 0, 0, 0], rectangle=[0]*8,
                              preset_id=0, preset_pointer=0, preset_name=None))


class JointBoundaryTest(unittest.TestCase):
    def test_synthetic_sink_has_two_checksum_balanced_blocks(self):
        data = edid(True)
        alternate = edid(False)
        self.assertEqual(len(data), 256)
        self.assertEqual([sum(data[i:i+128]) % 256 for i in (0, 128)], [0, 0])
        self.assertEqual([i for i in range(256) if data[i] != alternate[i]], [131, 255])
        self.assertEqual(data[133], 34)

    def test_rejects_mismatched_response_evidence(self):
        row = response()
        for build in ('C1.70', 'C1.62'):
            validate(build, 'response', row)
        mutations = {'callback': [0x800000], 'block_checks': [[1, 1], [0, 1]],
                     'notice': [], 'timeline': sorted(row['timeline']),
                     'parsed': row['parsed'][::-1]}
        for field, value in mutations.items():
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                validate('C1.70', 'response', dict(row, **{field: value}))

    def test_no_named_standard_without_native_preset(self):
        modified = copy.deepcopy(response())
        modified['snapshot'].update(preset_id=1, preset_name='STANDARD')
        with self.assertRaisesRegex(ValueError, 'snapshot'):
            validate('C1.62', 'response', modified)

    def test_report_and_delivery_are_not_the_same_event(self):
        with self.assertRaisesRegex(ValueError, 'notice'):
            validate('C1.62', 'queued', response())


if __name__ == '__main__':
    unittest.main()
