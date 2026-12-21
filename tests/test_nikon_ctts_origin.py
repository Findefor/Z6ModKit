"""One group, raw little-endian snapshots; no firmware or guest files."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_ctts_origin as ct


def group(old):
    a, b = (old+1) & 0xffffffff, (old+2) & 0xffffffff
    def le(n):
        return int.from_bytes(n.to_bytes(4, 'big'), 'little')
    def snap(site, n, first, second, *, off=3003, operand=0, repeat=False):
        addr = 0x208 if repeat else 0x200
        six = 1001 if site == 81 else operand*1001
        word = second if repeat else first
        values = (0x100, 0x200, addr, le(word), le(off), le(n), six,
                  0x200 if site == 80 else operand, 0, 0x300, le(second))
        return f'CT {site} 0 '+' '.join(f'{v:x}' for v in values)
    return ct.parse([snap(80, 0, old, old, off=old),
                     snap(81, 0, old, old, off=old, operand=3),
                     snap(82, 0, old, old, operand=3), snap(84, 1, a, old, operand=3),
                     snap(81, 1, a, old), snap(82, 1, a, old, off=0, repeat=True),
                     snap(84, 2, a, a), snap(81, 2, a, a),
                     snap(83, 2, a, a, off=0, repeat=True), snap(84, 2, a, b),
                     snap(85, 2, a, b)])


class CountOriginTest(unittest.TestCase):
    def test_same_operands_different_prior_words(self):
        for old, counts in ((0, [1, 2]), (0xffffffff, [0, 1])):
            out = ct.verify(group(old), list(zip(counts, [3003, 0])), 3, old, 0)
            self.assertEqual(out['first_group'], counts)
            self.assertEqual(out['unassigned'], 3-sum(counts))

    def test_wrong_seed_address_group_stack_or_branch(self):
        for i, change in [(0, dict(count=1)), (1, dict(six=1000)), (1, dict(one=2)),
                          (2, dict(cell=0x208)), (4, dict(sp=8)), (5, dict(ctx=1)),
                          (7, dict(cpu=1)), (8, dict(site=82)), (8, dict(count=2)),
                          (9, dict(second=1)), (10, dict(entries=1))]:
            rows = group(0)
            rows[i] = rows[i]._replace(**change)
            with self.subTest(i=i, change=change), self.assertRaises(ValueError):
                ct.verify(rows, [(1, 3003), (2, 0)], 3, 0, 0)

    def test_mismatched_mirror_count_at_increment(self):
        for seed, pair in ((0, [1, 2]), (0xffffffff, [0, 1])):
            for i in (2, 5, 8):
                rows = group(seed)
                if i != 2:
                    self.assertEqual(rows[i].cell, rows[i].table + 8)
                    self.assertEqual(rows[i].count, rows[i].second)
                rows[i] = rows[i]._replace(second=0x12345678)
                with self.subTest(seed=seed, site=rows[i].site, i=i), self.assertRaises(ValueError):
                    ct.verify(rows, list(zip(pair, [3003, 0])), 3, seed, 0)

    def test_full_output_cannot_be_substituted_for_partial(self):
        for rows, stored in [(group(0xffffffff), [(1, 3003), (2, 0)]),
                             (group(0xffffffff)[:-1], [(0, 3003), (1, 0)])]:
            with self.assertRaises(ValueError):
                ct.verify(rows, stored, 3, 0xffffffff, 0)

    def test_reject_self_and_malformed_samples(self):
        with self.assertRaises(ValueError):
            ct.cold(Path('.'), Path('.'), 'C1.70')
        with self.assertRaises(ValueError):
            ct.parse(['CT 82 0 0'])

    def test_sparse_prefix_is_not_an_increment_trace(self):
        rows = [(0, 3003), (1, 0)]*26
        def snapshot(n):
            values = [0, 3003, 1, 0]*26
            return f'CS 31 0 {n} '+' '.join(f'{x:x}' for x in values[:2*n]+[0xffffffff]*(108-2*n))
        a, b, c = map(snapshot, (0, 1, 52))
        actual = ct.snapshots([a, b, c], rows)
        self.assertEqual(actual['sampled_row_counts'], [0, 1, 52])
        self.assertNotIn('wrapped_increments', actual)
        for lines in ([a, c], [a, b], [a, b, b, c], [a, b.replace('31', '80'), c],
                      [a, b.replace('bbb', 'bba'), c], [a.replace('ffffffff', '0', 1), b, c],
                      [a, b.replace('0 1 ', '0 2 '), c], [a, b, c[:-9]]):
            with self.assertRaises(ValueError):
                ct.snapshots(lines, rows)
