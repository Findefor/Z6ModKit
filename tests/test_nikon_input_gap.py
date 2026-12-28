from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_input_gap as gap


def copy_item(q, ordinal):
    return dict(ordinal=ordinal, pair=[ordinal*0x400000, ordinal*0x400000+0x1ffe00],
                ring=q.ring+[q.offered % 30, q.taken % 30])


def supplied(count):
    q = gap.Ledger()
    for j in range(count):
        q.accept(copy_item(q, j+1))
        q.transfer(0, j+1)
    return q


class Queues(unittest.TestCase):
    def test_duplicate_address_not_an_extra_pop(self):
        q = supplied(2)
        q.pop(1, gap.packet(q.items[0]))
        with self.assertRaises(ValueError):
            q.pop(1, gap.packet(q.items[0]))

    def test_lost_failure(self):
        q = supplied(1)
        data = gap.packet(q.items[0])
        q.pop(1, data)
        q.pop(0, data)
        self.assertEqual((q.balance(), q.used, q.missed), ([0, 0], [1, 1], 1))
        with self.assertRaises(ValueError):
            q.pop(1, data)
        with self.assertRaises(ValueError):
            q.transfer(1, 2)

    def test_capacity_wrap_and_snapshot(self):
        q = supplied(29)
        q.accept(copy_item(q, 30))
        with self.assertRaises(ValueError):
            q.transfer(0, 0)
        q.pop(1, gap.packet(q.items[0]))
        q.transfer(1, 0)
        self.assertEqual(q.balance(), [0, 29])
        item = copy_item(q, 31)
        item['ring'][5] = 1  # stale, should have been cleared
        with self.assertRaises(ValueError):
            q.accept(item)

    def test_marked_is_not_called_or_accepted(self):
        rows = [dict(frame34=[1, j+150, 21, 1, j]) for j in (19, 20)]
        sent = [dict(t=1, packet34=[8, 1, 0, 2, 19], regs=[2])]
        gap.ordinals(rows, sent, 0)
        self.assertEqual(gap.audit.accept(sent, [3], [2], []), [])
        with self.assertRaises(ValueError):
            gap.audit.accept(sent, [1], [2], [])
        sent[0]['packet34'][-1] = 20
        with self.assertRaises(ValueError):
            gap.ordinals(rows, sent, 0)

    def test_same_build_different_recording(self):
        config = dict(build='C1.62', master=gap.phase.MASTER['162'])
        self.assertEqual(gap.bind('162R', config, gap.audit.BOOTS['162R'][0]), 'C1.62')
        for other in (gap.ARCHIVES['162W'], gap.phase.LOG['162U']):
            with self.assertRaises(ValueError):
                gap.bind('162R', config, other)


class Images(unittest.TestCase):
    def setUp(self):
        self.p = dict(mode=21, publish=1, release=8)
        self.s = dict(raw=155, develop=158, raw_ns=3, pair=[1, 2], load=6, verified=True, shown=14)
        self.lease = dict(before_stop=True, pair=[1, 2], load=6,
                          consumed=dict(status='matched_scope', fe=155, dev=158, ns=5))

    def test_neither_21_nor_later_29_is_10(self):
        self.assertEqual(gap.attributed(21, self.p, self.s, self.lease), (21, 155))
        for mode in (21, 29):
            with self.assertRaises(ValueError):
                gap.attributed(10, dict(self.p, mode=mode), self.s, self.lease)

    def test_partial_w1_reused_pair_or_invisible_source(self):
        for changed in (dict(pair=[1, 3]), dict(consumed=None), dict(before_stop=False),
                        dict(consumed=dict(self.lease['consumed'], status='partial'))):
            with self.assertRaises(ValueError):
                gap.attributed(21, self.p, self.s, dict(self.lease, **changed))
        with self.assertRaises(ValueError):
            gap.attributed(21, self.p, dict(self.s, shown=0), self.lease)


if __name__ == '__main__':
    unittest.main()
