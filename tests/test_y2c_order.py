"""Public controls on synthetic output bytes, not a guest replay."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1]/'scripts'), *sys.path]):
    import check_y2c_order as order


class Y2COrderTests(unittest.TestCase):
    def setUp(self):
        self.arms = json.loads(order.TRACE.read_text())

    def test_exact_differences(self):
        result = order.compare(self.arms)
        self.assertEqual(result['measured'], {'ordinary': [7, 14], 'bank0': [9, 17]})
        for arm in ('flat_c', 'unity_y'):
            self.assertEqual(result[arm], {'ordinary': [0, 0], 'bank0': [0, 0]})

    def test_hidden_luma_error_and_lost_chroma_control(self):
        for arm, pos in [('measured', 0), ('flat_c', 47), ('unity_y', 32)]:
            data = json.loads(order.TRACE.read_text())
            pin = data[arm]['2a29e303']
            for name in ('ordinary', 'bank1', 'restore'):
                buf = bytearray.fromhex(pin[name])
                buf[pos] ^= 1
                pin[name] = buf.hex()
            with self.assertRaises(AssertionError):
                order.compare(data)

    def test_identical_models_and_false_restore(self):
        pair = self.arms['measured']
        pair['2a29e303'] = pair['663416a2']
        with self.assertRaises(AssertionError):
            order.compare(self.arms)
        data = json.loads(order.TRACE.read_text())
        arm = data['measured']['2a29e303']
        arm['restore'] = arm['bank0']
        with self.assertRaises(AssertionError):
            order.compare(data)

    def test_diagnostic_tables_leave_padding_and_neighbors_intact(self):
        original = bytes([0xab])*0x6000
        for arm, starts in order.ARMS.items():
            data = order.control(original, starts)
            self.assertEqual(len(data), len(original))
            self.assertEqual({i for i, b in enumerate(data) if b != 0xab},
                             {i for start in starts for i in range(start, start+514)}, arm)
            for start in starts:
                self.assertEqual(data[start:start+514], b'\0\x10'*257)
