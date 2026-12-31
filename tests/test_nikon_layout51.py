"""Independent W8 boundary oracles. No master, plugin or private observations."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_layout51 as m
from relink_nikon_layout51 import widened, CPU, DMA


class Layout51(unittest.TestCase):
    def test_independent_axes(self):
        for tag, fmt, pitch, size, code, dy in (
            (1, 2, 3024, 6834240, 0x09010001, 6048),
            (2, 0, 3024, 5125680, 0x09000201, 3024),
            (1, 0, 3024, 6834240, 0x09000001, 6048),
            (2, 2, 3024, 5125680, 0x09010201, 3024),
            (2, 0, 2016, 3417120, 0x09000201, 2016),
        ):
            base = 0xedb82c00
            zero = m.expected(tag, fmt, pitch, base, 0, 0)
            self.assertEqual(zero, (base, base+pitch*1130, size, code))
            self.assertEqual(m.expected(tag, fmt, pitch, base, 2, 2)[:2],
                             (base+pitch*2+2, zero[1]+dy+2))
            self.assertEqual(m.expected(tag, fmt, pitch, base, 2012, 1128)[1],
                             base+size-dy+2012)
        for xy in [(0, 1129), (2014, 0), (1, 1)]:
            with self.assertRaises(ValueError):
                m.expected(1, 2, 3024, base, *xy)

    def test_type_bank_and_copy(self):
        record = bytearray(104)
        struct.pack_into('<BB8H2xII', record, 24, 1, 2, 3024, 3024, 2014, 1130,
                         2014, 1130, 4, 4, 0xedb82c00, 0xedec5020)
        m.check_record(record, 0)
        m.check_record(record, 2)
        for at in (24, 25, 26, 28, 38, 40, 44, 48):
            changed = record.copy()
            changed[at] ^= 1
            with self.assertRaises(ValueError):
                m.check_record(changed, 0)
        for block, index in [(record, 1), (record[:-1], 0)]:
            with self.assertRaises(ValueError):
                m.check_record(block, index)

    def test_owner_not_just_address(self):
        lines = [b'FC 0 sshape49 edb82c00 0 0 0 1000',
                 b'L49 1 0 10308bb4 1070 4 edb82c00',
                 b'L49 1 0 10308bb4 1074 4 1a23e00',
                 b'L49 2 0 102cd78e 1004 4 1070',
                 b'FC 0 salloc49 1']
        def owner(v):
            return m.slot_record(v, 1, 0x1000, 0, 0x10308bb4)
        self.assertEqual(owner(lines), 0x1070)
        for i, old, new in [(1, b'10308bb4', b'10308bb6'), (2, b'1a23e00', b'684840'),
                            (3, b'1070', b'1090'), (3, b'102cd78e', b'102cd80a')]:
            with self.assertRaises(ValueError):
                owner(lines[:i]+[lines[i].replace(old, new)]+lines[i+1:])

    def test_uv_continuation(self):
        for base in m.source.BASES:
            lo, hi = base+5125680, base+6834240
            for addr, length, hit in [(lo-3024, 2014, 0), (lo-1, 1, 0), (lo-1, 2, 1),
                                      (lo, 1, 1), (hi-1, 1, 1), (hi-1, 2, 1), (hi, 1, 0)]:
                self.assertEqual(m.touch(addr, length, lo, hi), hit)
                if hit:
                    for kind in ('R', 'W'):
                        with self.assertRaisesRegex(ValueError, 'continuation'):
                            m.recount([(kind, addr, length, bytes(length), 0)], base, b'', 49)
        for a, n in [(2**32-1, 2), (0, 0)]:
            with self.assertRaises(ValueError):
                m.touch(a, n, 0, 1)
        for template in (CPU, DMA):
            self.assertEqual(widened(template).count('3024*2260'), 2)
            with self.assertRaises(ValueError):
                widened(widened(template))

    def test_late_write_and_generation(self):
        ns = 36837123576
        row = dict(store_ns=ns, select_ns=36872237848, dev=77)
        events = [f'F51 {ns} 1 0 77 0'.encode()]
        for i, base in enumerate(m.source.BASES):
            for r in range(1130):
                for line in (r, r+1130):
                    if line < 1695:
                        events.append(f'D51 {ns} {base+3024*line:x} 2014 0'.encode())
            events.append(f'VF {ns} store 77 {i} {base:x} {base+3417120:x} 3024 2014 1130 565'.encode())
        events.append(b'take')
        m.dma_pair(events, row, b'take')
        for bad in (events+[events[1]], events+[b'C51 unknown'], events[:-2]+[b'take'],
                    events[:2]+[events[2].replace(b'2014', b'3021')]+events[3:],
                    events[:2]+[events[1]]+events[2:]):
            with self.assertRaises(ValueError):
                m.dma_pair(bad, row, b'take')
        with self.assertRaises(ValueError):
            m.dma_pair(events, dict(row, dev=78), b'take')
