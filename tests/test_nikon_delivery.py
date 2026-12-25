"""Public counterexamples: matching addresses and plausible framing are insufficient."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_delivery as d


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(generation=3, y=0x100000, c=0x300000, y_sha256='Y3', c_sha256='C3',
                        fresh=True, transactions=3240, writes=1620)
        self.stamps = [(3, self.row['y'], d.Y_SIZE), (3, self.row['c'], d.C_SIZE)]
        self.reads = [dict(kind='dma', frame=0, direction='read', address=a, size=size, sha256=value)
                      for (_, a, size), value in zip(self.stamps, ('Y3', 'C3'))]

    def test_completed_pair(self):
        d.verify_reads(self.row, self.reads, self.stamps, [(self.row['c']+d.C_SIZE, 1)])

    def test_stale_even_when_bytes_match(self):
        for i in range(2):
            stamps = self.stamps.copy()
            stamps[i] = (1, *stamps[i][1:])
            with self.assertRaisesRegex(ValueError, 'episode'):
                d.verify_reads(self.row, self.reads, stamps, [])

    def test_intermediate_write_including_restored_bytes(self):
        for _, base, length in self.stamps:
            for at in (base-1, base, base+length-1):
                with self.assertRaisesRegex(ValueError, 'overwrite'):
                    d.verify_reads(self.row, self.reads, self.stamps, [(at, 2)])

    def test_one_plane_or_observer_only(self):
        for i in range(2):
            for changes in (dict(sha256='previous'), dict(kind='observer'), dict(frame=1),
                            dict(direction='write'), dict(size=1), dict(address=0)):
                reads = deepcopy(self.reads)
                reads[i].update(changes)
                with self.assertRaisesRegex(ValueError, 'episode'):
                    d.verify_reads(self.row, reads, self.stamps, [])
        with self.assertRaisesRegex(ValueError, 'missing'):
            d.verify_reads(self.row, self.reads[:1], self.stamps, [])
        with self.assertRaisesRegex(ValueError, 'transfer'):
            d.verify_reads(dict(self.row, writes=1619), self.reads, self.stamps, [])

    def test_command_inversion_does_not_assume_rotation(self):
        rows = [dict(y=10*n, c=10*n+1, generation=n) for n in range(1, 7)]
        order = [2, 1, 3, 5, 6, 4]
        slots = [(bank+plane, n*10+plane)
                 for bank, n in zip((0, 4, 8, 32, 36, 40), order) for plane in range(2)]
        self.assertEqual(d.command_order(rows, slots), order)
        for new in (slots[1:], [(0, 10), *slots[1:]], [(4, 20), *slots[1:]],
                    [(0, 10), (1, 11), *slots[2:]]):
            with self.assertRaises(ValueError):
                d.command_order(rows, new)
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            d.command_order([rows[1], *rows[1:]], slots)

    def test_gray_plateaus_are_not_range_endpoints(self):
        result = d.stats([32]*250 + [33]*3800 + [250]*46)
        self.assertEqual((result['levels'], result['first_change'], result['last_change']), (3, 250, 4050))
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            d.stats([32, 250])
