"""No guest inputs. Mutate synthetic interleavings, sparse geometry and summaries."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import check_safety_w3_last_read as audit


class W3Tests(unittest.TestCase):
    def test_padding_is_not_payload_and_first_partial_touch_counts(self):
        old = audit.Output(1, 3, 10, 100, 200, 8, 2)
        gap = audit.Output(2, 4, 20, 116, 196, 4, 2)
        partial = audit.Output(3, 2, 30, 115, 207, 4, 2)
        self.assertEqual(audit.next_writes([old, gap]), {(1, 0): None, (1, 1): None})
        self.assertEqual(audit.next_writes([old, gap, partial]),
                         {(1, 0): (3, 2, 1, 0), (1, 1): (3, 2, 0, 1)})

    def test_overwrite_splits_live_range_without_erasing_rest(self):
        h = audit.LastWrites()
        h.write(20, 30, (1, 0), (1, 1, 3))
        h.write(23, 26, None, (2, 2, 4))
        h.write(26, 29, (3, 1), (3, 3, 3))
        self.assertEqual(h.read(19, 31, (4, 3, 1)), 7)
        self.assertEqual(h.overwritten, {(1, 0): (2, 2, 4)})
        self.assertEqual(h.reads[1, 0], [4, (4, 3, 1, 20, 3), (4, 3, 1, 29, 1)])
        self.assertEqual(h.reads[3, 1][0], 3)

    def test_w4_c_in_gap_leaves_old_w3_c_live_until_w2_y(self):
        def item(n, w):
            width, height, c = audit.GEOMETRY[w]
            return audit.Output(n, w, n*1000, 0x90000000, 0x90000000+c, width, height)
        series = [item(4, 3), item(7, 4), item(16, 2)]
        hits = audit.next_writes(series)
        self.assertEqual(hits[4, 0], (7, 4, 589824, 0))
        self.assertEqual(hits[4, 1], (16, 2, 294912, 0))
        self.assertEqual(audit.census(series)['split'], [[4, 7, 16, '0x90000000']])

    def setUp(self):
        self.items = [audit.Output(1, 3, 1000, 100, 200, 4, 2),
                      audit.Output(2, 3, 2000, 100, 200, 4, 2)]
        self.turns = {n: dict(W8='0') for n in (1, 2)}
        self.rows = [(n*1000, pos, 4, 0, n, 3 | audit.STORE)
                     for n in (1, 2) for pos in (100, 104, 200)]
        self.rows.insert(3, (2000, 100, 4, 0, 2, 3))

    def encode(self, rows):
        return b''.join(audit.ENTRY.pack(*r) for r in rows)

    def replay(self, data):
        return audit.walk(data, self.items, self.turns)[0]

    def test_same_virtual_time_requires_bus_order(self):
        earlier = self.replay(self.encode(self.rows))
        self.assertEqual(earlier.reads[1, 0][-1], (4, 2, 3, 100, 4))
        self.assertEqual(earlier.overwritten[1, 0], (5, 2, 3))
        self.rows[3], self.rows[4] = self.rows[4], self.rows[3]
        later = self.replay(self.encode(self.rows))
        self.assertNotIn((1, 0), later.reads)
        self.assertEqual(later.reads[2, 0][-1], (5, 2, 3, 100, 4))

    def test_bad_clock_row_width_status_turn_window_and_truncation(self):
        full = self.encode(self.rows)
        for data in (full[:-1], full[:-audit.ENTRY.size], full+full):
            with self.assertRaises(AssertionError):
                self.replay(data)
        for field in range(6):
            with self.subTest(field=field):
                bad = list(self.rows[0])
                bad[field] += 1
                with self.assertRaises(AssertionError):
                    self.replay(self.encode([bad]+self.rows[1:]))

    def test_output_must_match_path_and_both_planes(self):
        path = 'PX 26 path 1 3 ed2aec00 ed3dc000 1024 576 1024 1024'.split()
        event = 'RS out 26000000 0 1 0 3 0 ed2aec00 ed424000 884736 0'.split()
        self.assertEqual(audit.output(path, event).spans[1], (0xed3dc000, 0xed424000))
        for field in (8, 9, 10, 11):
            bad = event.copy()
            bad[field] = '1'
            with self.assertRaises(AssertionError):
                audit.output(path, bad)
        path[6] = 'ed3db000'
        with self.assertRaises(AssertionError):
            audit.output(path, event)

    def test_reads_between_split_writes_include_replaced_plane(self):
        rows = [(0, a, 4, 0, 1, w) for a, w in (
            (98, 1), (100, audit.STORE | 4), (98, 1), (150, 3),
            (202, 3), (200, audit.STORE | 3), (200, 1))]
        self.assertEqual(audit.between(self.encode(rows), 2, 6, self.items[0].spans), [2, 2])

    def test_bad_read_status_or_unmatched_consumer_counter(self):
        self.rows[3] = (2000, 100, 4, 1, 2, 3)
        with self.assertRaises(AssertionError):
            self.replay(self.encode(self.rows))
        self.items[0] = self.items[0]._replace(win=1)
        self.turns[1]['memory'] = {'consumers': [0, 0, 0, 0, 0]}
        rows = [(1000, 100, 64, 0, 1, 1)]
        rows += [(*r[:5], audit.STORE | 1) for r in self.rows[:3]]
        with self.assertRaises(AssertionError):
            self.replay(self.encode(rows+self.rows[4:]))

    def test_public_ledger_and_deliberate_misattribution(self):
        result = json.loads(audit.TRACE.read_text())
        audit.validate_cases(result['cases'])
        self.assertEqual(set(result['journals']), {'mixed', 'check162'})
        for name, row in result['journals'].items():
            audit.validate_journal(name, row, result['cases'][name])
            ledger = row['ledger']
            old = next(r for r in ledger if r[3][0] and r[3][7])
            for seq, key, altered in (
                    (old, 2, '0'*64), (old[3], 0, old[3][0]+1), (old[4], 1, 294913),
                    (old[3], 4, old[3][7]), (old[4], 8, old[0]),
                    (old[4], 10, old[3][10]), (row['turn_ns'], 0, row['turn_ns'][1]),
                    (row['reads'][0], 2, row['reads'][0][0]),
                    (row['reads'][0], 1, 6)):
                with self.subTest(case=name, field=key, bad=altered):
                    original = seq[key]
                    seq[key] = altered
                    with self.assertRaises(AssertionError):
                        audit.validate_journal(name, row, result['cases'][name])
                    seq[key] = original

    def test_missing_plane_and_false_shadow_counts(self):
        result = json.loads(audit.TRACE.read_text())
        row = result['journals']['mixed']
        for field in ('by', 'split_reads'):
            with self.subTest(field=field):
                row[field][0][-1] += 1
                with self.assertRaises(AssertionError):
                    audit.validate_journal('mixed', row, result['cases']['mixed'])
                row[field][0][-1] -= 1
