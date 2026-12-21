"""Synthetic checks of transfer success, range and bank (no guest data)."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_ctts_memory as mem


class MemoryTest(unittest.TestCase):
    def setUp(self):
        self.parts = [['expeed6.periph04', f'{0x42a9c90+i:x}', f'{0x269c90+i:x}',
                       str(i), '8', '0', '8'] for i in range(0, 432, 8)]
        self.failures = [['expeed6.xdmac', f'{0x4251000+i:x}', '4', '4'] for i in range(0, 4096, 4)]

    def test_bulk_read_failure_is_not_the_slice(self):
        result = mem.source(self.parts, self.failures, 4)
        self.assertEqual((result['successful_ff_bytes'], result['read_status']), (432, 0))
        for errors, status in ((self.failures, 0), ([], 4), (self.failures[:-1], 4)):
            with self.assertRaisesRegex(ValueError, 'unexpected read fault'):
                mem.source(self.parts, errors, status)
        self.failures[0][1] = '42a9c90'
        with self.assertRaises(ValueError):
            mem.source(self.parts, self.failures, 4)

    def test_every_slice_part_requires_own_success_and_coverage(self):
        for index, wrong in enumerate(('expeed6.ram', '4008fe8', '0', '0', '4', '4', '7')):
            parts = [row.copy() for row in self.parts]
            parts[25][index] = wrong
            with self.subTest(field=index), self.assertRaises(ValueError):
                mem.source(parts, self.failures, 4)
        for parts in (self.parts[:-1], self.parts[:1]*54, self.parts[::-1]):
            with self.assertRaises(ValueError):
                mem.source(parts, self.failures, 4)

    def test_translation_rejects_foreign_or_faulted_bank(self):
        record = ('100 80 1 fe3c64a8 fe3c64a8 1 cpu-secure-memory-1 expeed6.ram 7e2c64a8 '
                  '432 432 0 ffffffff ffffffff ffffffff').split()
        self.assertEqual(mem.mapping(record, 80, mem.TABLE, b'\xff'*432), 100)
        for field in range(1, len(record)):
            other = record.copy()
            other[field] = '7d2c64a8' if field == 8 else 'bad'
            with self.subTest(field=field), self.assertRaises(ValueError):
                mem.mapping(other, 80, mem.TABLE, b'\xff'*432)
        with self.assertRaises(ValueError):
            mem.memory(['MF fault 80 fe3c64a8'], 'C1.70')

    def test_alias_in_header_is_also_an_overlap(self):
        blocks = [(0x1000, 0x1000), (0x5000, 0x100), (0x8000, 0x100),
                  (mem.CTX-0x800, 0xadf800), (0x200000, 0x100)]
        mem.workspace(blocks)
        for offset in (-0x801, 0, mem.OFFSET, 0xadefff):
            blocks[1] = (mem.CTX+offset, 0x100)
            with self.assertRaisesRegex(ValueError, 'overlap'):
                mem.workspace(blocks)

    def test_changes_are_ordered_and_bound_to_headers(self):
        f = 'ffffffff'
        changes = [(11, 424, 6), (12, 416, 14), (13, 416, 13), (99, 0, 351)]
        maps = [(10, 428, 2)] + [(n-1, a, b) for n, a, b in changes]
        words = [(f, f, f), ('0', f, f), ('0', '0', f), ('0', '1000000', f),
                 ('0', '1000000', '0'), ('0', '1000000', '0')]
        ticks = [3, 11, 12, 13, 99, 101]
        markers = [[str(t), '1', '0', '0', '0', '0' if t == 101 else 'fe3c64a8',
                    f, *triple, f] for t, triple in zip(ticks, words)]
        mem.exits(changes, markers, maps, 2, 100)
        for altered in ([], changes[1:], [(3, 0, 432)]+changes, changes[:-1],
                        changes[:1]+[(12, 416, 15)]+changes[2:]):
            with self.assertRaises(ValueError):
                mem.exits(altered, markers, maps, 2, 100)
        with self.assertRaises(ValueError):
            mem.exits(changes, markers[1:], maps, 2, 100)

    def test_control_cannot_be_itself(self):
        with self.assertRaisesRegex(ValueError, 'self-comparison'):
            mem.compare(Path('same'), Path('./same'), Path('other'), 'C1.62')
