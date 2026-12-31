import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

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

    def test_record_excludes_late_defaults(self):
        log = ('Case: C1.70 defaults\nR47 set 99 220c 4 cff54400\nCase: C1.70 record\n'
               + '\n'.join(' '.join(row) for row in self.lines)).encode()
        rows = [line.split() for line in fx.record_lines(log, 'C1.70')]
        self.assertEqual(fx.banks(rows, 1)['stores']['0x220c'], [1, 0, 0])
        for bad in (b'', log + b'\nCase: C1.70 record', log + b'\nCase: C1.62 defaults'):
            with self.assertRaises(ValueError):
                fx.record_lines(bad, 'C1.70')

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


class Verification(unittest.TestCase):
    def test_master_is_required_and_pinned(self):
        master = Mock()
        master.read_bytes.side_effect = FileNotFoundError
        with self.assertRaises(FileNotFoundError):
            fx.verify({}, {}, 'C1.70', master)
        master.read_bytes.side_effect = None
        master.read_bytes.return_value = b'wrong master'
        with self.assertRaisesRegex(ValueError, 'EG master'):
            fx.verify({}, {'ui.bin': b''}, 'C1.70', master)

    def test_full_rom_mismatch(self):
        expected = dict(callback='0x1024736f', pop={'5': 144, '6': 138},
                        peek={'5': [], '6': [24, 48, 72, 96, 120, 144]})
        report = dict(passive={}, rom=expected)
        with patch.object(fx, 'rom', return_value=expected), patch.object(fx, 'passive', return_value={}):
            fx.verify(report, {'ui.bin': b''}, 'C1.70', Mock())
            for key, value in [('callback', '0x10247233'), ('pop', {}), ('peek', {}), ('extra', 1)]:
                bad = dict(report, rom=dict(report['rom'], **{key: value}))
                with self.assertRaisesRegex(ValueError, 'ROM mismatch'):
                    fx.verify(bad, {'ui.bin': b''}, 'C1.70', Mock())


if __name__ == '__main__':
    unittest.main()
