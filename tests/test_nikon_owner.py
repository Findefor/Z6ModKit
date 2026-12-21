"""Public queue, ring and receipt counterexamples, no private logs."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_owner import lease, polarity_pair, queues, receipt, refusals, ring_witness, turns


class OwnerTest(unittest.TestCase):
    def test_pair_is_not_an_observer_contrast(self):
        from test_nikon_fidelity import FidelityTest
        from check_nikon_fidelity import join_developer
        left, right = (FidelityTest().state_arm(inv) for inv in (False, True))
        for replay in (False, True):
            if replay:
                for arm, fixtures in (left, right):
                    arm['developer'] = join_developer(arm, fixtures)
            for a, b in ((left[0], right[0]), (right[0], left[0])):
                self.assertEqual(polarity_pair(a, b, developer=replay)['checked_inverse'], 4)
                for bad in (dict(a, observer='fields'), dict(b, observer='fields')):
                    with self.assertRaisesRegex(ValueError, 'same observer'):
                        polarity_pair(a, bad, developer=replay)
                for bad in (a, dict(b, inverse=int(b['inverse']))):
                    with self.assertRaisesRegex(ValueError, 'opposite polarities'):
                        polarity_pair(a, bad, developer=replay)

    def test_receipt_is_not_any_later_status(self):
        def rows(n=33, bit=0x10000, at=102):
            return [['OW', '101', 'status', str(n), str(bit)],
                    ['OW', str(at), 'ack', str(n), str(bit), str(bit)]]
        good = rows()
        self.assertEqual(receipt(10, 100, 120, good), 102)
        self.assertEqual(receipt(10, 100, 120, rows(at=119)), 119)
        for bad in ([], good[:1], good[::-1], good+good, rows(at=120), rows(at=101),
                    rows(n=39), rows(bit=0x20000), [good[0], rows(n=39)[1]]):
            with self.assertRaises(ValueError):
                receipt(10, 100, 120, bad)

    def test_queue_requires_the_actual_copy(self):
        src = [0, 0, 1920 << 16, 1080, 0, 100, 100+0x1ffe00]
        events = [['enqueue', 1], ['owner', 5, 6, 1, 0, 0, 0, src, src+[0], [0]*152, [[0]*11]*2]]
        self.assertEqual(queues(events, [10])[0]['pair'], src[5:])
        for index in (3, 5, 6, 7, 8):
            bad = deepcopy(events)
            if index < 7:
                bad[1][index] += 1
            else:
                bad[1][index][-1] += 1
            with self.assertRaises(ValueError):
                queues(bad, [10])
        with self.assertRaises(ValueError):
            queues(events[:1], [10])

    def test_both_planes_triple_rotation_and_same_bank_deadline(self):
        items = [dict(ns=i*10, pair=[i, 100+i]) for i in range(10)]
        order = [8, 6, 7]
        bank = [3]
        for j in order:
            bank.extend([0x2f7600, *items[j]['pair']])
        items[-1]['groups'] = [bank, []]
        slots = [(81+i, k, v) for i, (k, v) in enumerate(zip((0, 1, 4, 5, 8, 9), (8, 108, 6, 106, 7, 107)))]
        timing = [100]*9
        self.assertEqual(lease(2, items, slots, timing, [70, 75, 110]), order)
        for idx in range(6):
            bad = slots.copy()
            bad[idx] = (*bad[idx][:2], 888)
            with self.assertRaises(ValueError):
                lease(2, items, bad, timing, [70, 75, 110])
        for acks in ([81, 85, 110], [70, 75, 89]):
            with self.assertRaises(ValueError):
                lease(2, items, slots, timing, acks)
        wrong = deepcopy(items[-1])
        wrong['ns'] = 95
        wrong['groups'][0][2] = 0
        with self.assertRaisesRegex(ValueError, 'grouped descriptor'):
            lease(2, items+[wrong], slots, timing, [70, 75, 110])

    def test_wrap_does_not_transfer_a_later_consumer(self):
        e = dict(ordinal=33, pair=[5, 6])
        ring = [0]*150+[3, 0]
        ring[15:20] = [0x04380780, 5, 1920, 6, 1920]
        entries = [None]*33 + [dict(ordinal=34, ns=40, ring=ring),
                               dict(ordinal=37, ns=70, ring=[0]*151+[3])]
        self.assertEqual(ring_witness(e, entries, 50, 80),
                         dict(index=3, resident_at=[34], read_cursor_at=37))
        self.assertIsNone(ring_witness(e, entries, 50, 60)['read_cursor_at'])
        entries[-1]['ring'][16] = 1
        with self.assertRaisesRegex(ValueError, 'cleared'):
            ring_witness(e, entries, 50, 80)
        entries[-1]['ring'][16] = 0
        ring[18] = 9
        with self.assertRaisesRegex(ValueError, 'resident'):
            ring_witness(e, entries, 50, 80)

    def test_require_the_actual_failing_window(self):
        row = dict(turn=41, ns=10, y=0x80000000, w8=1, wrote=False)
        line = ('RR 10 41 35 80000000 1 w1<35<48<2d<(10000000)w8 window 8 outside DRAM or implausible: '
                'plane 0 0x1 pitch 2016, plane 1 0x22c2c1 pitch 2016, 2014x1130')
        self.assertEqual(refusals([line], [row]), [41])
        for bad in ([], [line, line], [line.replace('window 8', 'window 1')], [line.replace('41', '42')]):
            with self.assertRaises(ValueError):
                refusals(bad, [row])

    def test_scheduled_row_is_not_a_write(self):
        rows = [s.split() for s in ('RS set 1 2204 4 80000000', 'RS set 2 2220 4 90000001',
                                    'RS take 3 0 1 0 80000000 0 0 0 90000001')]
        self.assertFalse(turns(rows, 1, 3, [])[0]['wrote'])
        rows[1][-1] = rows[2][-1] = '90000000'
        with self.assertRaisesRegex(ValueError, 'eligibility'):
            turns(rows, 1, 3, [])
        write = dict(time=3, pair=['80000000'], bus=dict(turn=1, base='90000000'))
        self.assertTrue(turns(rows, 1, 3, [write])[0]['wrote'])
