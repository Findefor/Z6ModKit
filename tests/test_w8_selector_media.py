"""Synthetic PX rows. Neither missing reads nor equal hashes can stand in for order."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import check_w8_selector_media as media


class SelectorMediaTests(unittest.TestCase):
    def setUp(self):
        y, c = media.ZERO
        self.rows = ['PX 1 raw', 'PX 1 dev']
        self.samples = []
        for i in range(0, 49, 12):
            self.rows.append(f'PX {10+i} read {i} 0 1000000 1200000 0 0 {y} {c}')
            self.samples.append(dict(index=i+1, kind='I_PCM', planes={'y': {'sha256': y}},
                                     nv12_chroma_sha256=c))
        self.rows.extend(['PX 59 path 1 1 1000000 1200000 1920 1080 1920 1920',
                          f'PX 59 w1 1 8 abc 1000000 1200000 0 0 2073600 1036800 {y} {c}'])

    def check(self):
        return media.witnesses('\n'.join(self.rows), self.samples)[2]

    def test_equal_future_write_not_a_prior_writer(self):
        rows = self.check()
        self.assertEqual(len(rows), 5)
        self.assertTrue(all(r['previous'] is None and not r['prior_paths'] for r in rows))
        self.assertEqual(rows[-1]['following'], [1, 1, True])

    def test_unrelated_plane_gap_and_one_byte_overlap(self):
        end = 0x1000000+1920*1080
        self.rows.insert(2, f'PX 2 path 1 3 {end:x} {end+4:x} 2 2 2 2')
        self.assertFalse(self.check()[0]['prior_paths'])
        self.rows[2] = self.rows[2].replace(f'{end:x}', f'{end-1:x}')
        self.assertEqual(self.check()[0]['prior_paths'], [[3, 1, False]])

    def test_reject_tie_or_absent_write(self):
        last = self.rows.pop()
        with self.assertRaises(AssertionError):
            self.check()
        self.rows.append(last)
        self.rows[-2:] = [s.replace('PX 59 ', 'PX 58 ') for s in self.rows[-2:]]
        with self.assertRaises(AssertionError):
            self.check()

    def test_reject_wrong_chroma_missing_or_reordered_reads(self):
        self.samples[-1]['nv12_chroma_sha256'] = 'a'*64
        with self.assertRaises(AssertionError):
            self.check()
        self.samples[-1]['nv12_chroma_sha256'] = media.ZERO[1]
        self.rows[2], self.rows[3] = self.rows[3], self.rows[2]
        with self.assertRaises(AssertionError):
            self.check()
        self.rows.pop(2)
        with self.assertRaises(AssertionError):
            self.check()
