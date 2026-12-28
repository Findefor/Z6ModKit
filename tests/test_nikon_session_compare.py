from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_session_compare as compare


class SessionCompare(unittest.TestCase):
    def test_hash_complete_observer_and_reject_truncation(self):
        log = (b'Case: C1.70 defaults\nTP ignored\n  VTIME-END\n'
               b'Case: C1.70 record\nTP 20 raw 1\n  VTIME-END\n{"arm":"sham","build":"C1.70"}\n')
        cfg = dict(arm='sham', build='C1.70')
        with patch.object(Path, 'open', return_value=BytesIO(log)):
            rows, boot = compare.events(Path('points.log'), cfg)
        self.assertEqual(rows, ['TP 20 raw 1'])
        self.assertEqual(boot, sha256(log).hexdigest())
        for data in (log[:-7], log.replace(b'VTIME-END', b'VTIME-ERROR'),
                     log.replace(b'sham', b'other'), log.replace(b'Case: C1.70 defaults', b'')):
            with self.subTest(data=data), patch.object(Path, 'open', return_value=BytesIO(data)):
                with self.assertRaises((ValueError, KeyError)):
                    compare.events(Path('points.log'), cfg)

    def test_raw12_equality_includes_padding(self):
        raw = bytes(compare.live.color.COLD_RAW)
        changed = bytearray(raw)
        changed[3039] = 1
        result = compare.raw_difference(raw, changed)
        self.assertFalse(result['equal'])
        self.assertEqual(result['raw12']['changed'], 0)
        self.assertEqual(result['changed_bytes'], 1)
        changed[0] = 255
        self.assertEqual(compare.raw_difference(changed, raw)['raw12']['max_abs'], 255)
        with self.assertRaisesRegex(ValueError, 'length'):
            compare.raw_difference(raw, raw[:-1])

    def test_clip_not_just_rail_count(self):
        frame = bytes([255])*compare.live.color.COLD_Y + bytes(compare.live.color.COLD_Y//2)
        taps = np.zeros((compare.W*compare.H//4, 3), dtype=np.float32)
        taps[:, 0] = 254.75
        taps[0, 0] = 260
        report = compare.planes(frame, taps)['planes']
        self.assertEqual(report['y']['at_255'], compare.W*compare.H)
        self.assertEqual(report['y']['above_255_blocks'], 1)
        self.assertEqual(report['cb']['above_255_blocks'], 0)
        taps[0, 1] = 10
        with self.assertRaisesRegex(ValueError, 'stored Y/C'):
            compare.planes(frame, taps)
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            compare.planes(frame, taps[:-1])

    def test_crossed_pair_uses_whole_register_snapshot(self):
        captures = {'off': (dict(measured_planes=['a', 'b']), b'R1', b'P1'),
                    'nlog': (dict(measured_planes=['c', 'd']), b'R2', b'P2')}
        def tap(exe, regs, raw, pitch, *, tapped):
            return regs + raw, None

        def measure(frame, codes):
            hashes = {b'P1R1': ('a', 'b'), b'P2R2': ('c', 'd')}
            y, c = hashes.get(frame, ('x', 'y'))
            return dict(y_sha256=y, c_sha256=c)

        with patch.object(compare.subprocess, 'check_output', side_effect=lambda exe, input: input), \
                patch.object(compare.precision, 'replay', side_effect=tap), \
                patch.object(compare, 'planes', side_effect=measure):
            frames, cells = compare.cross(captures, 'plain', 'tap')
            self.assertEqual(frames['off', 'nlog'], b'P2R1')
            self.assertEqual(frames['nlog', 'off'], b'P1R2')
            self.assertTrue(cells['off_off']['diagonal'])
            self.assertFalse(cells['off_nlog']['diagonal'])
            captures['off'][0]['measured_planes'][1] = 'bad'
            with self.assertRaisesRegex(ValueError, 'diagonal'):
                compare.cross(captures, 'plain', 'tap')

    def test_never_overwrite_existing_preview(self):
        with patch.object(Path, 'exists', return_value=True), self.assertRaisesRegex(ValueError, 'already'):
            compare.compare(None, None, None, None, None, 1, 2, Path('existing.png'))


if __name__ == '__main__':
    unittest.main()
