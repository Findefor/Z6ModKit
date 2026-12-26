import unittest
from unittest.mock import patch
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from check_nikon_stream_order import BASE, SLICES, compare, contrast, stopped


class StreamOrder(unittest.TestCase):
    def test_check_thumb_target_not_just_shape(self):
        # A BL to the next instruction. Same opcode and branch shape,
        # but the wrong destination must not be normalized away.
        pc = BASE + 4
        image = bytes(4) + bytes.fromhex('00f000f8')
        with patch.dict(SLICES, {'test': (pc, pc, 4, {0: (pc+4, pc+6)})}, clear=True):
            with self.assertRaisesRegex(ValueError, 'BL test'):
                compare([image, image])

    def test_terminal_stream_without_restart(self):
        loads = [(32_000_000_000, 32_000_000_001, 'nlog')]
        lines = [
            'IO34 expeed6.mipu 1 33000000000 8 00000001 1036b90c',
            'IO34 expeed6.mipu 1 37000000000 84 00000000 1036b928',
            'MP34 37000000001 tick 0 1 1',
            'MP34 37000000001 end 0 1 1',
            'IO34 expeed6.mipu 1 37000000002 24 014a0002 1036b300',
            'IO34 expeed6.mipu 1 37000000003 0 00000003 1036b852',
        ]
        self.assertEqual(stopped(lines, loads), (37_000_000_000, 37_000_000_001))
        with self.assertRaisesRegex(ValueError, 'terminal tick'):
            stopped(lines[:3] + lines[4:], loads)
        with self.assertRaisesRegex(ValueError, 'RGB upload'):
            stopped(lines, loads + [(38_000_000_000, 38_000_000_001, 'off')])

    def test_order_does_not_imply_same_start_state(self):
        times = ('handler', 'fall', 'depth', 'clear', 'intent', 'request', 'judge',
                 'upper', 'admit', 'start', 'release', 'halt', 'end')
        archive = dict.fromkeys(times, 10)
        archive.update(inputs=[36086, 36350], scene='scene', binary='binary',
                       keys=[1, 2], checks=[[1, 0, 1, 1], [2, 1, 1, 1]],
                       upper_log=1, start_log=1)
        repeat = dict(archive, clear=9, start_log=0)
        result = contrast(archive, repeat)
        self.assertEqual(result['delta_ns']['clear'], -1)
        self.assertEqual(result['start_log'], [1, 0])
        with self.assertRaisesRegex(ValueError, 'different observer baseline'):
            contrast(archive, dict(repeat, inputs=[36083, 36350]))
