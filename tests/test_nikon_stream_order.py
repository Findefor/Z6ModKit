import unittest
from unittest.mock import patch
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from check_nikon_stream_order import BASE, SLICES, compare, stopped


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
