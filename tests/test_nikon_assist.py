from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_assist import packet_delta, validate_delta


class AssistPacketTest(unittest.TestCase):
    def setUp(self):
        self.before = [(0, bytes(112), bytes(252)), (1, bytes(112), bytes(252))]
        producer, packet = bytearray(112), bytearray(252)
        producer[0x2b] = packet[0xa8] = 1
        self.after = [(0, bytes(producer), bytes(packet)), self.before[1]]

    def test_native_scope_requires_positive_local_and_unchanged_hdmi(self):
        validate_delta(True, packet_delta(self.before, self.after))
        validate_delta(False, packet_delta(self.before, self.before))
        with self.assertRaisesRegex(ValueError, 'packet delta'):
            validate_delta(True, packet_delta(self.before, self.before))
        with self.assertRaisesRegex(ValueError, 'packet delta'):
            validate_delta(False, packet_delta(self.before, self.after))

    def test_detects_hdmi_byte_and_truncated_packet(self):
        for packet in (bytes(251), bytes(251) + b'\1'):
            with self.subTest(length=len(packet)), self.assertRaises(ValueError):
                validate_delta(True, packet_delta(self.before, [self.after[0], (1, bytes(112), packet)]))


if __name__ == '__main__':
    unittest.main()
