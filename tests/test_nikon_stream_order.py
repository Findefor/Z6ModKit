import unittest
from unittest.mock import patch
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from check_nikon_stream_order import BASE, SLICES, compare


class StreamOrder(unittest.TestCase):
    def test_check_thumb_target_not_just_shape(self):
        # A BL to the next instruction. Same opcode and branch shape,
        # but the wrong destination must not be normalized away.
        pc = BASE + 4
        image = bytes(4) + bytes.fromhex('00f000f8')
        with patch.dict(SLICES, {'test': (pc, pc, 4, {0: (pc+4, pc+6)})}, clear=True):
            with self.assertRaisesRegex(ValueError, 'BL test'):
                compare([image, image])
