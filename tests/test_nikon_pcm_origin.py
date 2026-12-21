import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_pcm_origin import isolated, observer_pair, verify_ledger


class PcmOriginTest(unittest.TestCase):
    def setUp(self):
        self.chunks = [(24024, 'a'*64), (14408, 'b'*64)]
        self.rows = []
        for pictures, target, total, source, (frames, digest) in zip(
                (15, 24), (24024, 38438), (0, 24024), (0x1234, 0x2345), self.chunks):
            self.rows.extend([
                dict(event='compare', source=source, offered_bytes=96096, target=target,
                     written=total, pictures=pictures, timescale=30000, step=1001, group=15),
                dict(event='submit', source=source, unit=4, sizes=0, count=frames, sha256=digest),
            ])

    def verify_rows(self, rows, chunks=None):
        return verify_ledger(rows, self.chunks if chunks is None else chunks, (30000, 1001, 15), 24)

    def test_complete_offer_and_clipped_tail(self):
        full, tail = self.verify_rows(self.rows)
        self.assertFalse(full['clipped'])
        self.assertEqual(full['submitted_bytes'], 96096)
        self.assertTrue(tail['clipped'])
        self.assertEqual(tail['submitted_bytes'], 57632)

    def test_rejects_unrounded_count_and_different_bytes(self):
        for key, value in (('count', 14414), ('source', 0x1234), ('sha256', 'e'*64)):
            with self.subTest(key=key):
                rows = copy.deepcopy(self.rows)
                rows[-1][key] = value
                with self.assertRaisesRegex(ValueError, 'descriptor differs'):
                    self.verify_rows(rows)

    def test_rejects_reordered_or_missing_probe(self):
        with self.assertRaisesRegex(ValueError, 'incomplete PCM ledger'):
            self.verify_rows(self.rows[:-1])
        with self.assertRaisesRegex(ValueError, 'unordered PCM ledger'):
            self.verify_rows(self.rows[:2] + list(reversed(self.rows[2:])))

    def test_rejects_wrong_writer_state_or_file_extent(self):
        for field, value in (('written', 24016), ('group', 0), ('group', 12)):
            with self.subTest(field=field, value=value):
                rows = copy.deepcopy(self.rows)
                rows[-2][field] = value
                with self.assertRaisesRegex(ValueError, 'wrong PCM clock inputs'):
                    self.verify_rows(rows)
        with self.assertRaisesRegex(ValueError, 'descriptor differs'):
            self.verify_rows(self.rows, self.chunks[:1] + [(14414, self.chunks[-1][1])])

    def test_25p_and_unsupported_clocks(self):
        rows = copy.deepcopy(self.rows)
        chunks = [(23040, 'a'*64), (5760, 'b'*64)]
        for row, pictures, written in ((rows[0], 12, 0), (rows[2], 15, 23040)):
            row.update(timescale=25000, step=1000, group=12, pictures=pictures,
                       written=written, target=pictures*1920, offered_bytes=92160)
        rows[1]['count'], rows[3]['count'] = 23040, 5760
        result = verify_ledger(rows, chunks, (25000, 1000, 12), 15)
        self.assertEqual([r['submitted_bytes'] for r in result], [92160, 23040])
        with self.assertRaisesRegex(ValueError, 'unsupported'):
            verify_ledger(rows, chunks, (24000, 1000, 12), 15)

    def test_25p_observers_must_differ_but_inputs_must_match(self):
        stock = dict(build='C1.70', binary='model', master='170', pin='version', schedule='normal',
                     arm='low', medium='record', settings=[[0xc02, 5]], initial={'flash.img': 'same'},
                     observer='stock')
        rec = dict(stock, observer='rec')
        observer_pair(stock, rec)
        for key in stock:
            with self.subTest(key=key), self.assertRaises(ValueError):
                observer_pair(stock, dict(rec, **{key: 'different'}))

    def test_rejects_unpinned_master(self):
        with self.assertRaisesRegex(ValueError, 'unknown stock master'):
            isolated('C1.70', bytes(64))


if __name__ == '__main__':
    unittest.main()
