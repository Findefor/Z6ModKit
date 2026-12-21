import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_raw_precision as precision


class TestNikonRawPrecision(unittest.TestCase):
    def test_known_little_endian_raw_pair_and_padding(self):
        codes = np.array([[0x123, 0xABC, 0x000, 0xFFF], [0x7FF, 0x800, 0, 0]], dtype=np.uint16)
        raw = precision.pack_raw12(codes)
        self.assertEqual(raw[:7], bytes.fromhex('23 c1 ab 00 f0 ff a6'))
        self.assertEqual(raw[precision.RAW_PITCH:precision.RAW_PITCH + 3], bytes.fromhex('ff 07 80'))
        np.testing.assert_array_equal(precision.unpack_raw12(raw, 4), codes)

    def test_reject_out_of_range_raw_code(self):
        with self.assertRaisesRegex(ValueError, 'invalid RAW12'):
            precision.pack_raw12(np.array([[0, 4096]]))

    def test_low_bit_chart_does_not_change_upper_eight(self):
        raw = precision.chart()
        for bit in range(4):
            changed = raw ^ (1 << bit)
            self.assertTrue(np.all(changed != raw))
            np.testing.assert_array_equal(changed >> 4, raw >> 4)

    def test_both_planes_use_row_pitch_not_tight_offsets(self):
        size = precision.COLD_Y
        frame = bytes([0x19]) * size + bytes([0x73]) * (size // 2)
        for pitch in precision.PITCHES:
            y, c = precision.to_rows(frame, pitch)
            self.assertEqual((y.shape, c.shape), ((precision.H, pitch), (precision.H // 2, pitch)))
            self.assertEqual(y[:, :precision.W].tobytes() + c[:, :precision.W].tobytes(), frame)
            self.assertTrue(np.all(y[:, precision.W:] == 0xA6))
            self.assertTrue(np.all(c[:, precision.W:] == 0xA6))

    def test_content_match_does_not_allow_wrong_pitch_replay(self):
        pair = {g: (b'regs', b'raw', b'expected') for g in precision.PRESENT}
        with patch.object(precision, 'replay', side_effect=[(b'expected', ()), (b'different', ())]):
            with self.assertRaisesRegex(ValueError, 'crossover'):
                precision.compare_fixtures(pair, pair, {}, 'unused')


if __name__ == '__main__':
    unittest.main()
