from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_lifecycle49 as check
from check_nikon_nef48 import OK
from check_nikon_route47_direct import side_slot


def dual():
    journal = bytearray(0x6f00)
    receipt = [0]*32
    receipt[12] = 2
    for i, target in enumerate((7, 25)):
        t = check.SIGNALS[i]*48//1000
        cmd = 1024+target
        receipt[18+2*i:20+2*i] = [cmd, t]
        fields = [cmd, 0, 100+i, 3, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, t, i+1, t+1000, 1]
        struct.pack_into('<19I', journal, i*0x900, *fields)
    return journal, receipt


def decode(journal, receipt, early=4):
    return list(check.sessions(journal, struct.pack('<32I', *receipt), early, 25))


class Boundaries(unittest.TestCase):
    def test_two_receipts(self):
        journal, receipt = dual()
        self.assertEqual(len(decode(journal, receipt)), 2)
        for word in (6, 12, 13, 14, 18, 19, 20, 21):
            changed = receipt.copy()
            changed[word] ^= 1
            with self.subTest(word=word), self.assertRaises(ValueError):
                decode(journal, changed)
        for index in (0, 1, 4, 5, 8, 11, 15, 16, 18):
            changed = journal.copy()
            changed[4*index] ^= 1
            with self.subTest(index=index), self.assertRaises(ValueError):
                decode(changed, receipt)
        splice = journal.copy()
        splice[0x900:0x1200] = journal[:0x900]
        with self.assertRaises(ValueError):
            decode(splice, receipt)
        with self.assertRaises(ValueError):
            decode(journal, receipt, 0)
        struct.pack_into('<I', journal, 4*17, receipt[21]+1)
        with self.assertRaises(ValueError):
            decode(journal, receipt)

    def test_fd_zero_requires_close(self):
        journal, receipt = dual()
        end = receipt[19]+5000
        for word, value in [(1, 1), (4, 1), (7, end), (8, 2), (9, OK), (10, end-6), (17, end+1),
                            (64+20, end-1), (64+46, end-6)]:
            struct.pack_into('<I', journal, word*4, value)
        self.assertEqual(len(decode(journal, receipt)), 2)
        struct.pack_into('<I', journal, 5*4, 1)
        with self.assertRaises(ValueError):
            decode(journal, receipt)

    def test_first_gate(self):
        state, rows = [0]*20, [[1, 1064, 0xebd85600, 0xc2d37869, 500, 0]]
        state[2], state[3], state[15], state[17] = 1064, 3, 400, 600
        selected = {1064: (43, *rows[0][2:4])}
        self.assertTrue(side_slot(rows[0][2]))
        rows = [tuple(rows[0])]
        self.assertFalse(check.first_failure(state, rows, selected)['checked_w2'])
        state[3] = 4
        with self.assertRaises(ValueError):
            check.first_failure(state, rows, selected)

    def test_separate_series(self):
        self.assertEqual(check.metrics([True]*5+[False]+[True]*3+[False]+[True]*3),
                         {'count': 11, 'longest': 5})
        self.assertEqual(check.metrics([]), {'count': 0, 'longest': 0})


if __name__ == '__main__':
    unittest.main()
