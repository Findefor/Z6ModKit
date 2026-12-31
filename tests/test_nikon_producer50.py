from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_producer50 as producer


class ProducerTest(unittest.TestCase):
    def test_width_gate(self):
        self.assertEqual(producer.descriptor(5, 0), (1, 2, 3024))
        for flags, depth in ((1, 0), (5, 1)):
            self.assertEqual(producer.descriptor(flags, depth), (2, 0, 2016))
        self.assertEqual(producer.descriptor(5, 0, 2027), (1, 2, 3040))

    def test_snapshot_rejects_pitch_only_match(self):
        data = bytearray(0x6000)
        pairs = [(y, y+producer.GAP) for y in (0x90000000, 0x91000000)] * 2
        words = {0x300: 2, 0x30c: 3040, 0x400: 0x4046a, 0x40c: 0x7de0004,
                 0x4c8: 3024, 0x404: 2, 0x42c: 2, 0x310: 0x8448dc00}
        for i, (y, c) in enumerate(pairs):
            words[0x488+4*i] = y
            words[0x498+4*i] = c
        for offset, value in words.items():
            struct.pack_into('<I', data, offset, value)
        self.assertEqual(producer.registers(data, pairs), 0x8448dc00)
        for offset in (0x408, 0xe14, 0x4a4, 0x490):
            changed = bytearray(data)
            changed[offset] ^= 1
            with self.assertRaises(ValueError):
                producer.registers(changed, pairs)

    def test_rejects_wrong_build(self):
        with self.assertRaisesRegex(ValueError, 'EG master'):
            producer.stock('C1.70', bytes(0x1000))

    def test_partial_same_value_ends_store(self):
        latest = {}
        addr = 0xc235f16c
        producer.remember(latest, addr, (1, 0x1035d200, 4, 0xedb82c00))
        before = producer.bytes_at(latest, addr, 4)
        producer.remember(latest, addr+1, (4, 0x10300000, 1, 0x2c))
        after = producer.bytes_at(latest, addr, 4)
        self.assertEqual(bytes(x[4] for x in before), bytes(x[4] for x in after))
        self.assertNotEqual(before, after)
        self.assertEqual([x[0] for x in after], [1, 4, 1, 1])
