"""Source identity, overwrite, interval and lane controls without private inputs."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_source50 as m


class Source50(unittest.TestCase):
    def test_owner(self):
        base = m.BASES[0]
        epoch = dict(fe=75, dev=77, seq=67, fe_minus_seq=8, slot=2, w8=hex(base), writer='0x10308a2a',
                     set=1, take=2, endpoint_match=True, r12_match=True, vf_match=True, wait=[74])
        frame = dict(fe=75, dev=77, w8=base, t=30, raw_ns=20, current_w8=True, wait=74)
        args = frame, 'C1.70', 0x2280, 75, 77, base, 30
        m.bind(epoch, *args)
        for k, v in [('writer', '0x103081f2'), ('seq', 68), ('seq', 75), ('slot', 3),
                     ('wait', [75]), ('set', 2), ('dev', 76), ('w8', hex(m.BASES[1]))]:
            with self.subTest(field=k), self.assertRaises(ValueError):
                m.bind(dict(epoch, **{k: v}), *args)

    def test_both_planes_and_same_value_reuse(self):
        base = m.BASES[0]
        y = [(42, base+i*3024, 2014, 0) for i in range(1695)]
        writes = [y[j] for i in range(1130) for j in (i, i+1130) if j < len(y)]
        m.check_rows(writes, base, 42)
        for wrong in (writes+[writes[1]], writes[:-1], writes[::2],
                      [writes[0], (42, writes[1][1]+1, 2014, 0)]+writes[2:]):
            with self.assertRaises(ValueError):
                m.check_rows(wrong, base, 42)

    def test_union_not_sum(self):
        mask = bytearray(m.AREA)
        mask[:2] = mask[-3024:-3022] = b'\1\1'
        spans = [[(0, 2), (1, 2)], [(2, 2)]]
        a = m.count_coverage(mask, mask, spans)
        self.assertEqual((a['Y']['transferred'], a['Y']['distinct']), (4, 2))
        used = mask.copy()
        used[-3022] = 1
        with self.assertRaises(ValueError):
            m.count_coverage(mask, used, spans)

    def test_partial_or_trailing_event(self):
        record = struct.pack('<3Q', 82, 123, 2)+b'ab'
        self.assertEqual(list(m.events(record)), [('R', 123, 2, b'ab', 0)])
        for data in (record[:-1], record+b'x', bytes(24)):
            with self.assertRaises(ValueError):
                list(m.events(data))

    def test_alias_overlap(self):
        base = m.BASES[1]
        self.assertFalse(m.overlap(base-4, 4, base))
        self.assertTrue(m.overlap(base-4, 5, base))
        self.assertTrue(m.overlap(base+m.AREA-1, 8, base))
        self.assertFalse(m.overlap(base+m.AREA, 4, base))

    def test_padded_snapshot(self):
        slots = [0]*16
        slots[2], slots[8] = 0xeaa20000, m.BASES[0]
        words = struct.pack('<16I', *slots)
        reg = bytearray(0x4100)
        reg[0x2280:0x22c0] = words
        for offset, pitch, w, h, gap in ((0x480, 2880, 1920, 1080, 0x33b900),
                                         (0x600, 3024, 2014, 1130, 0x342420)):
            struct.pack_into('<11I', reg, offset, 0x09010001, 0, 0, 0, pitch,
                             pitch, 0, 0, w | h << 16, 0, gap)

        def item(key, a, data):
            return m.HEAD.pack(ord(key), a, len(data))+data

        state = bytearray(m.HEAD.pack(70, 30, 75)+m.HEAD.pack(71, 0x2280, 77))
        state += item('A', 0, reg)+item('B', 0, bytes(76))+item('S', 0, words)
        state += item('Y', 0, bytes(2014*1130))+item('C', 0, bytes(2014*565))
        start = len(state)+24
        state += item('P', slots[8], bytes(m.AREA))+item('D', 77, bytes(2*m.PLANE))
        m.snapshot(state)
        state[start+2014] = 1  # Padding is not an active sample.
        m.snapshot(state)
        for offset in (0, 0x342420, m.AREA-3024+2013):
            state[start+offset] = 1
            with self.assertRaisesRegex(ValueError, 'physical planes'):
                m.snapshot(state)
            state[start+offset] = 0

    def test_no_read_from_stream_buffer(self):
        meta = (10, 1, 0x2200, 3, m.BASES[0], [0]*16)
        pieces = (b'', b'')
        for addr in [0x4000000000, 0x4100000000, 0x4200000000]:
            it = [('O', 49, 3, b'', 0), ('H', addr, 1, b'', 24)]
            with self.assertRaisesRegex(ValueError, 'side input|unfilled cache'):
                m.sweep(it, meta, pieces, {})

    def test_journal_guard_only(self):
        from unittest.mock import patch
        import nikon_journal50 as ring
        before = (Path(__file__).resolve().parents[1]/'scripts/nikon_movie49.c').read_text()
        with patch.object(ring.movie, 'source', return_value=before):
            after = ring.source(None)
        self.assertIn('counter>=100', before)
        self.assertNotIn('counter>=100', after)
        self.assertIn('counter%110u', after)
        self.assertEqual(before.count('BACKLOG'), after.count('BACKLOG')+1)
        self.assertIn('load(&frozen) || load(&freezing)', after)

    def test_partial_mmio(self):
        for slot in range(0x2220, 0x2420, 64):
            self.assertTrue(m.movie.epochs.w8_write(slot, 4))
            self.assertFalse(m.movie.epochs.w8_write(slot+4, 4))
            for delta, size in [(0, 1), (1, 1), (2, 2), (3, 4), (0, 8)]:
                with self.assertRaises(ValueError):
                    m.movie.epochs.w8_write(slot+delta, size)
