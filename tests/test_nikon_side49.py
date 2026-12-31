"""Synthetic controls for SIDE descriptor lifetime and byte accounting."""
from collections import defaultdict
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_side49 as side


def event(line, tag='', **registers):
    r = [0]*15
    for k, v in registers.items():
        r[int(k[1:])] = v
    return side.Event(line, 10, 0, tag, tuple(r))


class Side49(unittest.TestCase):
    def test_equal_pointer_not_equal_issue(self):
        issues = [event(i, 'sret49', r0=0x1000) for i in (1, 7)]
        self.assertIsNone(side.same_issue([], [], 3, 9))
        self.assertTrue(side.same_issue(issues, [], 3, 6))
        self.assertFalse(side.same_issue(issues, [], 3, 9))
        self.assertFalse(side.same_issue(issues, [event(5)], 3, 6))
        self.assertTrue(side.same_issue(issues, [event(5)], 8, 9))

    def test_partial_writer_across_word_boundary(self):
        stores = [side.Access(1, 10, 1, 0, 0x1000, 8, 0x1122334455667788),
                  side.Access(2, 10, 0, 0, 0x1003, 2, 0xaabb)]
        data, writers = side.replay(stores, 0x1000, 8)
        self.assertEqual(side.word(data, 0), 0xbb667788)
        self.assertEqual(side.word(data, 4), 0x112233aa)
        self.assertEqual([e.line for e in writers], [1, 1, 1, 2, 2, 1, 1, 1])
        with self.assertRaisesRegex(ValueError, 'coverage'):
            side.replay(stores[1:], 0x1000, 8)

    def test_late_single_byte_same_value(self):
        t = side.Trace.__new__(side.Trace)
        t.access = defaultdict(list)
        for i in range(13):
            for kind, line, base in ((b'G49', 2, 0x1000), (b'L49', 3, 0x2000)):
                t.access[kind, base >> 8].append(side.Access(line, 10, 0, 0, base+i*8, 8, 0))
        args = t, 0x1000, 0x2000, event(1), event(4), event(6)
        self.assertEqual(side.copied(*args)['uv'], '0x0')
        t.access[b'L49', 0x20].append(side.Access(5, 10, 1, 0, 0x2033, 1, 0))
        with self.assertRaisesRegex(ValueError, 'record overlap'):
            side.copied(*args)

    def test_intervening_node_reuse(self):
        t = side.Trace.__new__(side.Trace)
        t.build = 'C1.70'
        t.events = defaultdict(list)
        t.pool = 0x1000
        t.ticks = [5, 6]
        t.access = defaultdict(list)
        t.access[b'L49', 0] = [side.Access(3, 10, 0, 0, 15, 4, 12)]
        t.access[b'L49', 0x10] = [side.Access(i, 10, 0, 0, 0x1078, 4, 0) for i in (5, 9)]
        t.events['spush49'] = [event(1, r0=0x1070, r1=12, r13=32)]
        t.events['stailin49'] = [event(2, r0=0x1070, r1=12, r13=32, r14=0x102ce4dd)]
        t.events['stail49'] = [event(4, 'stail49', r4=7, r5=0x1070, r6=12, r13=16)]
        t.events['sdrop49'] = [event(8, r4=0x1070, r5=7, r13=16)]
        t.events['spop49'] = [event(9, r4=7, r5=12, r6=0x1070, r13=32)]
        args = t, 12, 7, event(10, r13=48)
        self.assertEqual(side.queue(*args)[1]['age'], dict(iip=2, us=0))
        t.events['shead49'] = [event(5, r4=7, r5=0x1090, r6=12)]
        with self.assertRaisesRegex(ValueError, 'node lifetime'):
            side.queue(*args)


if __name__ == '__main__':
    unittest.main()
