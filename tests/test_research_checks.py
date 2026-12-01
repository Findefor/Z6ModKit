import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.fw_inspect import Firmware
from scripts.replay_mipu_surface import compare_cases


ROOT = Path(__file__).resolve().parents[1]


class FirmwareBufferTests(unittest.TestCase):
    def setUp(self):
        # Use an independent synthetic buffer without loading a master image.
        self.firmware = Firmware.__new__(Firmware)
        self.firmware.data = bytes.fromhex('a0 78 56 34 12 b0 78 56 34 12')

    def test_refs_follow_exact_little_endian_bytes(self):
        self.assertEqual(self.firmware.refs(0x12345678), [0x10020001, 0x10020006])
        self.firmware.data = bytes.fromhex('a0 79 56 34 12 b0 78 56 34 12')
        self.assertEqual(self.firmware.refs(0x12345678), [0x10020006])

    def test_words_rejects_address_below_base(self):
        with self.assertRaises(struct.error):
            self.firmware.words(0x1001fffc, 1)

    def test_words_reads_last_full_word(self):
        self.assertEqual(self.firmware.words(0x10020006, 1), (0x12345678,))

    def test_words_rejects_read_past_end(self):
        with self.assertRaises(struct.error):
            self.firmware.words(0x10020007, 1)

    def test_words_rejects_negative_count(self):
        with self.assertRaises(struct.error):
            self.firmware.words(0x10020000, -1)

    def test_words_accepts_zero_count_at_buffer_end(self):
        self.assertEqual(self.firmware.words(0x1002000a, 0), ())


class ReplayTests(unittest.TestCase):
    def test_changed_chroma_plane_is_reported(self):
        reference = [{'shared_Y_C': ['0x60000200', '0x60d12040']}]
        changed = [{'shared_Y_C': ['0x60000200', '0x62d12040']}]
        self.assertIsNone(compare_cases(reference, reference))
        difference = compare_cases(reference, changed)
        self.assertIn('case 1', difference)
        self.assertIn('0x62d12040', difference)

    def test_unrecognized_inputs_block_both_builds(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'synthetic.bin'
            source.write_bytes(b'\x2a\x20')
            run = subprocess.run(
                [sys.executable, '-B', 'scripts/replay_mipu_surface.py',
                 '--source-162', str(source), '--master-170', str(source)],
                cwd=ROOT, capture_output=True, text=True,
            )
        self.assertEqual(run.returncode, 1, run.stderr)
        for version in ('C1.62', 'C1.70'):
            self.assertIn(f'BLOCKED {version} — {version}: unsupported master image', run.stdout)


if __name__ == '__main__':
    unittest.main()
