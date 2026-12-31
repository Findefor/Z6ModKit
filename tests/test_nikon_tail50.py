import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_tail50 as tail


def fixture(n):
    """Synthetic UI and witness only; no substitute for sealed replay."""
    ui = bytearray(16448)
    rows = bytearray(256 * (n+2))
    kinds = [10, 11, 12, 13, 20]+[14]*n+[10, 11, 21, 22]
    fn = tail.BUILDS['C1.70']
    struct.pack_into('<8I', ui, 0, len(kinds), fn, fn, 0, n, 0, 0, n)
    struct.pack_into('<5I', rows, 32, 2*n, 0x42192c02, 0, 0, 4)
    state = [(0, 1, 0, 1), (1, 1, 0, 3), (2, 2, 0, 2), (2, 3, 0, 2)]
    end = [(2, 3, 0, 2), (2, 3, 1, 3), (3, 4, 1, 3), (0, 6, 1, 1)]
    for i, kind in enumerate(kinds):
        count = min(n, max(0, i-4))
        wait = 20 + (count+3 if count else int(i >= 2))
        if i >= len(kinds)-2:
            wait += 1
        status = (state+[(2, 3, 0, 2)]*(n+1)+end)[i]
        t = 100+100*i
        event = [kind, t, *status, 0, wait, *([count]*4), int(i >= 2),
                 count+3 if count else 0, 0, 0]
        struct.pack_into('<16I', ui, 64*(i+1), *event)
        if kind == 14:
            off = 256*count
            struct.pack_into('<I', rows, off, count)
            struct.pack_into('<4I', rows, off+16, t-4, t-3, t-2, t-1)
            struct.pack_into('<I', rows, off+80, t)
            struct.pack_into('<2I', rows, off+88, 1, wait)
    return ui, rows


class Tail50(unittest.TestCase):
    def test_y_copy_outside_publication(self):
        ui, rows = fixture(101)
        struct.pack_into('<I', rows, 101*256+24, 0xffffffff)
        with self.assertRaises(ValueError):
            tail.session(ui, rows, 'C1.70', 101)

    def test_boundaries(self):
        for n in tail.COUNTS:
            self.assertEqual(len(tail.session(*fixture(n), 'C1.70', n)[-1]), n)

    def test_prediction_and_interruption(self):
        ui, rows = fixture(99)
        for args in ((ui, rows, 100), (ui[:-1], rows, 99), (ui, rows[:-256*2], 99)):
            with self.assertRaises(ValueError):
                tail.session(args[0], args[1], 'C1.70', args[2])

    def test_backlog_and_late_copy(self):
        ui, rows = fixture(101)
        struct.pack_into('<I', ui, 64*(101+5), 31)
        with self.assertRaisesRegex(ValueError, 'BACKLOG'):
            tail.session(ui, rows, 'C1.70', 101)
        ui, rows = fixture(101)
        struct.pack_into('<I', rows, 256*101+16, 999999)
        with self.assertRaises(ValueError):
            tail.session(ui, rows, 'C1.70', 101)

    def test_queue_and_trailing_state(self):
        ui, rows = fixture(100)
        struct.pack_into('<I', ui, 64*(100+6)+32, 101)
        with self.assertRaises(ValueError):
            tail.session(ui, rows, 'C1.70', 100)
        ui, rows = fixture(100)
        rows[-1] = 1
        with self.assertRaises(ValueError):
            tail.session(ui, rows, 'C1.70', 100)

    def test_incomplete_w2(self):
        lines = ['Case: C1.70 record', 'TP 100 iip 1 0', 'D47 emit 10 100 33ba00',
                 'R47 run 100 54 2 0 100 33ba00 2880 1080 2880 2880 1080 0 0']
        with self.assertRaisesRegex(ValueError, 'incomplete W2'):
            tail.trace(lines)
