from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_assist import SPAN, packet_delta, validate_delta, snapshot_delta, compare_banks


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

    def test_snapshot_accumulation_is_not_an_assist_delta(self):
        off = bytes(SPAN)
        on = bytearray(off)
        on[0x470] = 1
        self.assertEqual(snapshot_delta(True, [off, on, off]), [0x470])
        for bad in (on, off[:-1]):
            with self.assertRaises(ValueError):
                snapshot_delta(True, [off, on, bad])
        on[0x1864] = 18
        with self.assertRaisesRegex(ValueError, 'snapshot changes'):
            snapshot_delta(True, [off, on, off])

    def test_two_sizes_and_two_distinct_active_banks(self):
        rows = [dict(request=[d, b, t], local_banks=[[], ['common', t] if not b and t != 'off' else [], []])
                for d in (1, 2) for b in (0, 1) for t in ('off', 'nlog', 'hlg')]
        compare_banks(rows)
        with self.assertRaises(ValueError):
            compare_banks(rows[:-1] + [rows[0]])
        for i in [2, 8]:
            rows[i]['local_banks'][1][1] = 'nlog'
            with self.assertRaises(ValueError):
                compare_banks(rows)

    def test_detects_hdmi_byte_and_truncated_packet(self):
        for packet in (bytes(251), bytes(251) + b'\1'):
            with self.subTest(length=len(packet)), self.assertRaises(ValueError):
                validate_delta(True, packet_delta(self.before, [self.after[0], (1, bytes(112), packet)]))


if __name__ == '__main__':
    unittest.main()
