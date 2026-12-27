import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import trace_nikon_mode_color as color


def refresh(t, n, work=0x1000):
    return dict(t=t, tag='refresh', frame34=[0x400, n, 10], regs=[work], cpu=0)


def initialize(t, work=0x1000):
    regs = [0]*15
    regs[3], regs[12], regs[14] = work+0x3c28, work+0x21c, 0x102d4921
    return dict(t=t, tag='rgb_init', cpu=0, regs=regs)


class ModeColorTests(unittest.TestCase):
    def test_selected_or_skipped_is_not_f1(self):
        for rows in ([], [refresh(1, 1)], [refresh(1, 1), refresh(2, 2), initialize(3)]):
            with self.assertRaisesRegex(ValueError, 'no F1'):
                color.refresh_order(rows, 'C1.70')

    def test_work_reuse_and_missing_init(self):
        rows = [refresh(1, 1), initialize(2), refresh(3, 2), refresh(4, 3), initialize(5)]
        self.assertEqual(color.refresh_order(rows, 'C1.70')[1], [1, 3])
        for extra in (initialize(6), refresh(6, 1), refresh(6, 5)):
            with self.assertRaises(ValueError):
                color.refresh_order(rows+[extra], 'C1.70')
        with self.assertRaisesRegex(ValueError, 'foreign'):
            color.refresh_order([rows[0], initialize(2, 0x2000)], 'C1.70')

    def test_preview_after_stop_cannot_supply_recording(self):
        start = dict(t=2, tag='accepted')
        end = dict(t=4, tag='finished')
        recording = [refresh(1, 1), start, refresh(3, 2)]
        scope, _, _ = color.mode_interval(recording+[end, refresh(5, 1)])
        self.assertEqual(scope, recording)
        with self.assertRaises(ValueError):
            color.mode_interval([start, end, refresh(5, 1)])
