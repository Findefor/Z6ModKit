"""Public oracles and cross-checks of the trace, without guest code or model sources."""

import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
try:
    from avc_pixel_planes import CHROMA, digest
    from avc_producer_stream import fresh_output, transfers
    from avc_w8_mipu import PITCH, RW, luminance, packed, target
    from check_avc_w8 import TRACE
    from movie_iip_model import W8_PATCH
finally:
    sys.path.pop(0)


class W8Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = json.loads(TRACE.read_text())
        cls.targets = [target('A'), target('B')]

    def test_coordinate_target_and_pitch(self):
        # The top-left cell after removing four rows and columns is
        # sensor code 160*64, not the unshifted code 128*64.
        raw = packed('A')
        start = 4 * PITCH + 6
        pixels = int.from_bytes(raw[start:start+3], 'little')
        self.assertEqual((pixels & 4095, pixels >> 12), (2560, 2560))
        self.assertEqual(raw[RW*3//2:PITCH], bytes(10))
        self.assertEqual(self.targets[0][:2], bytes([159, 159]))
        self.assertEqual(len({luminance('A', x, y).tobytes() for x in (0, 4) for y in (0, 4)}), 4)

    def test_address_alias_is_not_freshness(self):
        first, second = 0xfd861800, 0xfeb9b000
        pair = 0xce000000, 0xce1ffe00
        a, b = self.targets
        bus = list(transfers(pair, first))
        self.assertTrue(fresh_output(bus, pair, b, b, CHROMA, first))
        self.assertFalse(fresh_output(bus, pair, b, b, CHROMA, second))
        self.assertFalse(fresh_output(bus, pair, b, a, CHROMA, first))

    def test_two_pool_slots_to_two_idrs(self):
        self.assertEqual(set(self.cases), {'C1.62', 'C1.70'})
        for build, case in self.cases.items():
            with self.subTest(build=build):
                c = case['continuous']
                m, owner, u = c['movie'], c['owner'], c['mipu']
                self.assertEqual(len(set(owner['frame_94'])), 120)
                self.assertEqual(owner['backing_indices'], [0, 1] * 60)
                self.assertEqual([owner['requests_left_70'], owner['requests_left_90']], [116, 0])
                self.assertEqual(c['generation_before_iip'], [1] * 60 + [2] * 60)
                self.assertEqual(u['status_at_first_write_per_nonempty_callback'], [0, 4096, 4096])
                self.assertEqual([o['traffic']['writes'] for o in u['observations']], [3390, 0, 3394, 0])
                regs = {off: value for _, off, value in u['registers_pc_offset_value']}
                self.assertEqual((regs[0x400], regs[0x40c]), (4 << 16 | 1130, 2012 << 16 | 4))
                self.assertEqual(m['file']['sync'], [1, 61])
                self.assertEqual(m['file']['stts'], [[120, 1001]])
                self.assertEqual(m['file']['decoded_sha256'], [digest(y + CHROMA) for y in self.targets])
                for i, idr in enumerate(m['idrs']):
                    self.assertEqual(idr['w8']['descriptor'], owner['frame_94'][60*i])
                    self.assertEqual(idr['w8']['planes'], [regs[0x488], regs[0x498]])
                    self.assertEqual(idr['avc']['reads'][0]['sha256'], digest(self.targets[i]))
                    self.assertEqual(idr['sample']['pts'], 60060*i)

    def test_paired_controls(self):
        for build, case in self.cases.items():
            with self.subTest(build=build):
                self.assertEqual(case['patches'][W8_PATCH.name], digest(W8_PATCH.read_bytes()))
                ctrl = case['controls']
                self.assertEqual(ctrl['absent_resource']['frames'][0]['object'], 0)
                cache = ctrl['cache']
                self.assertEqual(cache['pending'], [57, 58, 59, 60])
                self.assertEqual(cache['denied_writes'], 4 * 1620)
                old = ctrl['same_key']
                self.assertEqual((old['at'], old['observation']['generation']), (61, 1))
                self.assertEqual(old['observation']['traffic']['writes'], 0)
                self.assertEqual(old['rejected']['submit']['result'], 1)
                self.assertEqual(old['rejected']['y_sha256'], digest(self.targets[0]))
                for name in ('zero_x', 'zero_y'):
                    trial = ctrl[name]
                    expected = luminance('A', *trial['crop'])[:1080, :1920].tobytes()
                    self.assertNotEqual(expected, self.targets[0])
                    self.assertEqual(trial['rejected']['y_sha256'], digest(expected))
