"""Public controls for EX load attribution and the whole-span oracle; no images."""

from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import check_safety_ex_consumer as ex
    from check_safety_restore_inventory import inputs


class ConsumerTests(unittest.TestCase):
    def setUp(self):
        self.span = ex.fixture()
        self.reads = [(pc, offset, self.span[offset:offset+1]) for pc, offset in
                      [(ex.COMPARE, 16), (0x08036190, 300), (0x08036198, 302),
                       (0x080361a0, 930), (ex.COMPARE, 4460), (0x080361ec, 4508)]]
        self.stores = [(0x08036194, ex.OUT1, 219), (0x0803619c, ex.OUT1+1, 187),
                       (0x080361a4, ex.OUT1+2, 127), (0x080361f0, ex.OUT6, 98)]

    def test_first_load_and_every_output_store_are_required(self):
        self.assertEqual(ex.read_oracle(self.reads, self.stores, self.span), ([219, 187, 127], 98))
        for bad in (self.reads[1:], self.reads[:1]+self.reads, self.reads[::-1],
                    self.reads+[(ex.COMPARE, 8168, b'')]):
            with self.assertRaises(AssertionError):
                ex.read_oracle(bad, self.stores, self.span)
        for i in range(len(self.stores)):
            with self.assertRaises(AssertionError):
                ex.read_oracle(self.reads, self.stores[:i]+self.stores[i+1:], self.span)

    def test_zero_header_excludes_the_three_payload_reads(self):
        span = self.span[:16] + bytes(4) + self.span[20:]
        reads = [(ex.COMPARE, i, b'\x00') for i in range(16, 20)] + self.reads[4:]
        stores = [(0x080361ac+i*2, ex.OUT1+i, 0) for i in range(3)] + self.stores[3:]
        self.assertEqual(ex.read_oracle(reads, stores, span), ([0, 0, 0], 98))
        with self.assertRaises(AssertionError):
            ex.read_oracle(reads[:4]+self.reads[1:], stores, span)

    def test_first_consumer_can_miss_a_stale_suffix(self):
        observed = ex.read_oracle(self.reads, self.stores, self.span)
        for offset in (300, 4508, 8168):
            changed = bytearray(self.span)
            changed[offset] ^= 0xff
            if offset == 8168:
                self.assertEqual(ex.read_oracle(self.reads, self.stores, changed), observed)
            else:
                with self.assertRaises(AssertionError):
                    ex.read_oracle(self.reads, self.stores, changed)

    def test_parent_order_and_invisible_byte_at_a_copy_boundary(self):
        parents = [r for r in inputs()[2] if not r.refresh]
        calls = [(ex.WORK+p.start, p.source, p.length) for p in parents]
        old = bytes(x ^ 0xff for x in self.span)
        cuts = {pc: bytes(ex.WORK-ex.RAM)+self.span[:n]+old[n:]
                for pc, n in [(0x0802f878, 3628), (0x0802f884, 8168)]}
        ex.check_copy(calls, parents, self.span, old, self.span, cuts, 1)
        ex.check_copy([], parents, self.span, old, None, {}, 2)
        with self.assertRaises(AssertionError):
            ex.check_copy(calls[::-1], parents, self.span, old, self.span, cuts, 1)
        with self.assertRaises(AssertionError):
            ex.check_copy(calls, parents, self.span, old, self.span, cuts, 2)
        damaged = bytearray(cuts[0x0802f884])
        damaged[ex.WORK-ex.RAM+8167] ^= 0xff
        cuts[0x0802f884] = damaged
        with self.assertRaises(AssertionError):
            ex.check_copy(calls, parents, self.span, old, self.span, cuts, 1)
