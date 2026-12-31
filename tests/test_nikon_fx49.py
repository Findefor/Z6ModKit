import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_fx49 as fx


class Banks(unittest.TestCase):
    def setUp(self):
        self.lines = []
        for i, row in enumerate(fx.ROWS):
            value = fx.POOL[i % 6]
            self.lines.append(f'R47 set 1 {row+12:x} 4 {value:x}'.split())
            self.lines.append(f'R47 take 2 0 1 1 {row:x} 0 0 2 0 0 0 {value:x}'.split()
                              + ['0'] * 12)

    def test_inherited_and_ambiguous(self):
        result = fx.banks(self.lines, 2, [('2', fx.POOL[0])])
        self.assertEqual(result['matching_rows'], [['0x220c', '0x238c']])
        self.assertEqual(result['stores']['0x220c'], [0, 0, 0])

    def test_zero_and_foreign(self):
        for index, value in ((0, '0'), (8, 'cfdd2200')):
            self.lines[index][5] = self.lines[index+1][13] = value
        result = fx.banks(self.lines, 1)
        self.assertEqual(result['stores']['0x220c'], [1, 1, 0])
        self.assertEqual(result['stores']['0x230c'], [1, 0, 1])

    def test_truncated_and_duplicate(self):
        for rows in (self.lines[:-1], self.lines + [self.lines[-1]]):
            with self.assertRaises(ValueError):
                fx.banks(rows, 1)

    def test_stale_read_and_foreign_output(self):
        with self.assertRaisesRegex(ValueError, 'absent'):
            fx.banks(self.lines, 1, [('2', 0xead59800)])
        self.lines[1][13] = '0'
        with self.assertRaisesRegex(ValueError, 'stale'):
            fx.banks(self.lines, 1)


if __name__ == '__main__':
    unittest.main()
