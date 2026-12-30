from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_avc46 as check
import check_nikon_avc46_carry as carry
import check_nikon_lineage as lineage


class Bus(unittest.TestCase):
    def setUp(self):
        self.lines = [
            'FC 1 store46 438 20 24070000'+' 0'*12,
            "memory_region_ops_write cpu 1 mr 0x11 addr 0x24070438 value 0x20 size 4 name 'expeed6.h264'",
            'AV46 1 1051f25c 438 4',
            "memory_region_ops_read cpu 1 mr 0x11 addr 0x24070c28 value 0x1080 size 4 name 'expeed6.h264'",
            "memory_region_ops_write cpu 1 mr 0x11 addr 0x24070c30 value 0x1080 size 4 name 'expeed6.h264'",
            'AV46 1 1051f270 c30 4',
        ]

    def test_bus_dropout(self):
        self.assertEqual(len(check.bus(self.lines, 0x1051f25c)), 3)
        for j in range(len(self.lines)):
            with self.subTest(index=j), self.assertRaises(ValueError):
                check.bus(self.lines[:j]+self.lines[j+1:], 0x1051f25c)

    def test_wrong_width_word_cpu_region_or_mirror(self):
        for j, a, b in ((1, 'size 4', 'size 2'), (0, ' 20 ', ' 24 '), (2, ' 1 ', ' 0 '),
                        (3, '0x11', '0x22'), (4, '0x1080', '0x8080')):
            rows = self.lines[:]
            rows[j] = rows[j].replace(a, b)
            with self.assertRaises(ValueError):
                check.bus(rows, 0x1051f25c)

    def test_lost_complete_transaction(self):
        banks = [[dict(slot=(g % 2)*32+4*j, pair=('10', '20')) for j in range(3)] for g in range(3)]
        expected = list(check.protocol(banks, 3, 1040))
        self.assertEqual(len(expected), 69)
        for cut in (1, 23, 32, 42, 44, 58, 68):
            with self.assertRaisesRegex(ValueError, 'different AVC order'):
                check.prove_protocol([()] * 175 + expected[:cut] + expected[cut+1:], banks, 3, 1040)

    def test_distinct_owners(self):
        arm = dict(transactions=[('W', a, v, 4, 1) for a, v in
                                 [(0x438, 0), (0x43c, 1), (0x438, 1), (0x43c, 2)]],
                   owners=[dict(group=0, slot=0, q=3, ordinal=5, pair=[1, 2])])
        before = check.normalized(arm)
        arm['owners'][0]['ordinal'] = 6
        self.assertNotEqual(before, check.normalized(arm))
        arm['owners'][0].update(q=2)
        with self.assertRaises(ValueError):
            check.normalized(arm)

    def test_interleaved_w1_reuse(self):
        w = [dict(pair=('1000', '200e00'), time=ns, develop=i) for i, ns in enumerate((2, 4))]
        slots = [[dict(group=0, slot=0, pair=w[0]['pair'], program_ns=[1, 3], bank_ack_ns=7)]]
        read = {0: dict(time=5, slot=0, writer=1, pair=w[0]['pair'])}
        epochs = check.inputs.lifetime(slots, 8, w, read)
        self.assertEqual([v['actual_samples'] for v in epochs], [[], [1]])
        read[0]['writer'] = 0
        with self.assertRaises(ValueError):
            check.inputs.lifetime(slots, 8, w, read)

    def test_missing_writer_never_receives_pixel_credit(self):
        pair = ('1000', '200e00')
        slot = dict(slot=0, pair=pair, writer=None, state='no_observed_w1', next_overlap_ns=2000000)
        frames = [dict(positions=[slot])]
        digest = 'a'*64
        with TemporaryDirectory() as tmp, patch.object(check.inputs, 'SIZE', 4):
            def probe(data):
                (Path(tmp)/'input-0.bin').write_bytes(data)
                planes = [sha256(p).hexdigest() for p in (data[:4], data[4:])]
                rows = ['TP 1000000 sync 0 0 1 15',
                        'DI 1000000 0 0 1000 200e00 '+sha256(data).hexdigest(),
                        'PX 1 read 0 0 1000 200e00 0 0 '+' '.join(planes),
                        'VF 1000000 nal 0 15 1 '+digest,
                        'TP 3000000 sync 1 1 0 15']
                reads = {0: dict(writer=None, generation=None, planes=planes)}
                return check.diagnostic(Path(tmp), rows, frames, [(1000000, digest)], reads, [])

            self.assertEqual(probe(bytes(6))[0]['status'], 'FAIL:no_w1')
            with self.assertRaisesRegex(ValueError, 'nonblank'):
                probe(bytes(5)+b'x')
            slot['state'] = 'partial_alias'
            with self.assertRaisesRegex(ValueError, 'aliased'):
                probe(bytes(6))

    def test_equal_keys_except_choice(self):
        on, off = [check.runner.schedule(value) for value in ('On', 'Off')]
        self.assertEqual(on[1:], off[1:])
        self.assertEqual(on[0].replace('up@29.8', 'right@29.8'), off[0])
        self.assertTrue(off[0].endswith('r@35,r@38'))
        with self.assertRaises(ValueError):
            check.runner.schedule('triple')


class Carry(unittest.TestCase):
    def test_repeated_reads_and_pitch_tail(self):
        past = np.array([(10, 64, 10, lineage.STORE+2, 0, 0)], dtype=lineage.EVENT)
        reads = np.array([(12, 64, 8, 1, 2, 3), (12, 68, 6, 1, 2, 3)], dtype=lineage.EVENT)
        entry, = carry.classify(past, reads, 64, 2016, 11, [(1, 9)])
        self.assertEqual((entry['reads'], entry['unique'], entry['origin']), (14, 10, 'gap'))
        reads['addr'][1] = 64+2010
        with self.assertRaisesRegex(ValueError, 'padding'):
            carry.classify(past, reads, 64, 2016, 11, [])
