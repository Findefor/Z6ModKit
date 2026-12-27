import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_panel import verify_mask, check_direct, ROW
from run_nikon_panel import POINTS


class PanelTest(unittest.TestCase):
    def test_composite_disables(self):
        for packet, expected in ((2, 1), (3, 0), (6, 1)):
            with self.subTest(packet=packet):
                self.assertTrue(verify_mask(packet, 5, expected))
                with self.assertRaisesRegex(ValueError, 'store'):
                    verify_mask(packet, 5, expected | 4)
        self.assertFalse(verify_mask(1, 5, 4))
        self.assertFalse(verify_mask(4, 5, 5))
        with self.assertRaisesRegex(ValueError, 'store'):
            verify_mask(6, 7, 3)

    def test_eye_descriptor_cannot_witness_panel(self):
        pc = POINTS['sample'][0]
        sample = dict(tag='sample', pc=pc, regs=[1, 2, ROW[2]]+[0]*12+[pc],
                      descriptor=[0x62, 5, ROW[2], ROW[3]], registered=0xc1803964)
        with self.assertRaisesRegex(ValueError, 'pin'):
            check_direct([sample]*496)

    def test_probe_aliases(self):
        for lane in (0, 1):
            sites = [p[lane] for p in POINTS.values()]
            self.assertEqual(len(set(sites)), len(POINTS))
            self.assertTrue(all(pc % 2 == 0 for pc in sites))
