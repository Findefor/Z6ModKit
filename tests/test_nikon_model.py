"""No guest data: distinguish a latched bank from a live fourth row."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from check_nikon_active import programmed_rows
from check_nikon_model import alignment, queue_order


def store(t, offset, word):
    return [f'RP {t} {offset} {word} 1000'+' 0'*15, f'RS set {t} {offset} 4 {word}']


class Latch(unittest.TestCase):
    def test_distinct_last_row_then_refresh_on_reentry(self):
        lines = store(1, '22c4', '10')+store(2, '22e0', '20')
        for n in range(12):
            if n == 3:
                lines += store(5, '22c4', '30')+store(5, '22e0', '40')
            y, w = {3: (10, 20), 11: (30, 40)}.get(n, (0, 0))
            lines += [f'TP {n+3} iip {n} 0', f'RS take {n+3} 0 {n+1} {n%8} {y} 0 0 0 {w}']
        proof = programmed_rows(lines, latch=True)
        self.assertEqual(proof[6]['W1']['ns'], 1)
        self.assertEqual(proof[6]['published_y']['ns'], 5)
        self.assertEqual(proof[14]['W8']['ns'], 5)
        with self.assertRaises(ValueError):
            programmed_rows(lines)
        pos = lines.index('RS take 6 0 4 3 10 0 0 0 20')
        lines[pos] = 'RS take 6 0 4 3 30 0 0 0 40'
        programmed_rows(lines)
        with self.assertRaises(ValueError):
            programmed_rows(lines, latch=True)
        with self.assertRaises(ValueError):
            programmed_rows(lines, latch='w1')
        lines[pos] = 'RS take 6 0 4 3 10 0 0 0 40'
        programmed_rows(lines, latch='w1')
        armed = lines[:pos]+['TP 5 arm 1088 1 9']+lines[pos:]
        programmed_rows(armed, latch='running')
        with self.assertRaises(ValueError):
            programmed_rows(armed, latch='group')
        group = armed.copy()
        group[pos+1] = 'RS take 6 0 4 3 10 0 0 0 20'
        programmed_rows(group, latch='group')
        with self.assertRaises(ValueError):
            programmed_rows(group, latch='prepare')
        prepared = group.copy()
        prepared[pos] = 'TP 5 arm 3072 2048 -1'
        programmed_rows(prepared, latch='prepare')
        with self.assertRaises(ValueError):
            programmed_rows(prepared, latch='group')
        with self.assertRaises(ValueError):
            programmed_rows(group, latch='running')
        with self.assertRaises(ValueError):
            programmed_rows(lines, latch='running')
        with self.assertRaises(ValueError):
            programmed_rows(armed[:pos+1]+['TP 5 arm 3072 8192 6']+armed[pos+1:], latch='running')
        for mode in (False, True):
            with self.assertRaises(ValueError):
                programmed_rows(lines, latch=mode)

    def test_match_is_not_a_full_chain(self):
        data = [dict(y=x, latest=x, target=x, w8=9, published_w8=9, stored=False) for x in range(4)]
        self.assertEqual(alignment(data)['y_now'], 4)
        self.assertEqual(alignment(data)['both'], 0)

    def test_order_is_not_a_read_witness(self):
        rows = [dict(turn=k, time=k, target=y) for k, y in enumerate((30, 10, 20), 3)]
        takes = {k: dict(turn=k, W1=dict(value=k*10)) for k in range(1, 6)}
        banks = [[dict(enqueue=j) for j in (3, 1, 2)]]
        frames = [dict(sync_ns=k+0.5, w1_ns=j, status=s)
                  for k, j, s in ((3, 3, 'current'), (4, 1, 'foreign_w8'), (5, 0, 'older'))]
        self.assertEqual(queue_order(rows, frames, banks, takes),
                         dict(address=3, written_and_read=2, with_post_start_store=1))
        banks[0][0]['enqueue'] = 4
        with self.assertRaises(ValueError):
            queue_order(rows, frames, banks, takes)
