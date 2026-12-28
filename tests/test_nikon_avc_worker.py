import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import trace_nikon_avc_worker as worker


def last():
    a, b = [(3110400, *worker.planes(i)) for i in (19, 20)]
    return dict(pops=[(1, 20, 19), (1, 20, 20), (0, 20, 20)], input=(20, 20),
                banks=[(1, [b, a, b])], assigned_issued=(21, 0), sets=[128, 512, 64, 64],
                turns=[(128, 0, 4, 14, 14, 14), (576, 0, 4, 15, 14, 14), (64, 0, 7, 16, 15, 0)],
                notices=[(0x420c0002, 4, 15, 14, 14), (0x420c0003, 4, 15, 15, 15),
                         (0x420c0082, 7, 15, 15, 0)], state=(7, 16, 15, 0))


class WorkerTests(unittest.TestCase):
    def test_three_slots_are_not_three_removals(self):
        worker.verify(last(), 2)
        a, b = worker.planes(19), worker.planes(20)
        self.assertEqual(worker.triple([a, b]), [b, a, b])
        self.assertEqual(worker.triple([a]), [a, a, a])
        with self.assertRaises(ValueError):
            worker.triple([a, b, b])
        with self.assertRaises(ValueError):
            worker.verify(last(), 3)

    def test_no_hidden_miss_or_wrong_chroma(self):
        for key, bad in [('pops', last()['pops'][:-1]), ('input', (21, 21)),
                         ('sets', [128, 64, 64]), ('sets', [128, 512, 512, 64, 64])]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                worker.verify({**last(), key: bad}, 2)
        row = last()
        pairs = row['banks'][0][1]
        pairs[0] = (*pairs[0][:2], pairs[1][2])
        with self.assertRaises(ValueError):
            worker.verify(row, 2)

    def test_clear_priority_and_delivery_are_distinct(self):
        for turn in ((64, 0, 4, 15, 14, 14), (576, 512, 4, 15, 14, 14), (576, 0, 7, 15, 14, 14)):
            row = last()
            row['turns'][1] = turn
            with self.subTest(turn=turn), self.assertRaises(ValueError):
                worker.verify(row, 2)
        row = last()
        row['notices'].reverse()
        with self.assertRaises(ValueError):
            worker.verify(row, 2)
        with self.assertRaises(ValueError):
            worker.verify({**last(), 'state': (7, 16, 16, 1)}, 2)

    def test_wrong_master_stops_before_execution(self):
        for build in ('C1.62', 'C1.70'):
            with self.assertRaisesRegex(ValueError, 'wrong EG master'):
                worker.run(build, b'')


if __name__ == '__main__':
    unittest.main()
