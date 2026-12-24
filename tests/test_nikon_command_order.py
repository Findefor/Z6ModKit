"""Synthetic negative controls for the sealed command-order verification."""

from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_command_order as check


def fixture():
    report = {name: [] for name in ('owners', 'ordered', 'records', 'frames')}
    for i in range(60):
        coded = i + 1
        bank, slot = divmod(i, 3)
        ordinal = 3 * bank + (3, 1, 2)[slot]
        current = 14 + i
        prior = 11 + ordinal
        good = coded not in {3, 4, 11, 15, 16, 23, 27, 28, 35, 39, 40, 47, 51, 52, 59}
        report['owners'].append(dict(sample=coded, turn=current, target=ordinal,
                                     selected=coded + 2, same=slot == 0))
        report['ordered'].append(dict(sample=coded, turn=prior, target=ordinal, selected=ordinal,
                                      same=True, source_freed=not good, w1_written=True,
                                      take_ns=prior * 10, gen=prior + 100))
        report['records'].append(dict(ordinal=ordinal, turn=current, expected_turn=prior, same_write=True))
        report['frames'].append(dict(sample=coded, w1_ns=prior * 10, develop=prior + 100,
                                     status='current' if slot == 0 else 'older'))
    return report


class CommandOrder(unittest.TestCase):
    def test_decoded_timestamp_aliases_must_agree(self):
        for frame in ({'pts': 0}, {'pkt_pts': 0}, {'pts': 0, 'pkt_pts': 0}):
            check.check_decoded_pts(frame, 0)
        for frame in ({}, {'pts': 0, 'pkt_pts': 1}, {'pts': 1, 'pkt_pts': 0},
                      {'pts': 0, 'pkt_pts': None}, {'pts': False}):
            with self.assertRaisesRegex(ValueError, 'decoded PTS'):
                check.check_decoded_pts(frame, 0)

    def test_fixed_position_and_masks(self):
        rows = check.order_rows(fixture())
        self.assertEqual([row['ordinal'] for row in rows[:6]], [3, 1, 2, 6, 4, 5])
        self.assertEqual([row['lag'] for row in rows[:6]], [0, 3, 3, 0, 3, 3])
        self.assertEqual(sum(r['intact_read'] and r['lag'] == 0 for r in rows), 15)
        self.assertEqual(sum(r['intact_read'] and r['lag'] == 3 for r in rows), 30)

    def test_equal_aggregate_altered_ordinal_is_rejected(self):
        report = fixture()
        report['owners'][1]['target'], report['owners'][2]['target'] = 2, 1
        with self.assertRaisesRegex(ValueError, 'coded 2: unexpected turn/order'):
            check.order_rows(report)

    def test_equal_release_count_does_not_permit_shifting_mask(self):
        report = fixture()
        report['ordered'][1]['source_freed'], report['ordered'][2]['source_freed'] = True, False
        with self.assertRaisesRegex(ValueError, 'coded 2: CMD positional counterexample'):
            check.order_rows(report)

    def test_same_object_and_numeric_pair_are_not_the_actual_generation(self):
        report = fixture()
        stale = deepcopy(report)
        stale['frames'][0]['develop'] -= 1
        with self.assertRaisesRegex(ValueError, 'coded 1: inconsistent actual W1 join'):
            check.order_rows(stale)
        stale['records'][0]['same_write'] = False
        with self.assertRaisesRegex(ValueError, 'coded 1: source-proof mask counterexample'):
            check.order_rows(stale)

    def test_startup_negative_is_not_accepted_as_cmd(self):
        late = fixture()
        late['ordered'][1].update(same=False, selected=-1)
        self.assertFalse(check.order_rows(late, late=True)[1]['expected_object'])
        with self.assertRaisesRegex(ValueError, 'coded 2: CMD positional counterexample'):
            check.order_rows(late)
        with self.assertRaisesRegex(ValueError, 'no longer isolates'):
            check.order_rows(fixture(), late=True)

    def test_pixels_reject_wrong_bytes_and_unverified_marker_is_not_raw(self):
        frame = bytearray(check.FRAME_BYTES)
        frame[check.TAPS[0]] = 64
        row = dict(coded=2, read_sha256=sha256(frame).hexdigest(), read_taps=[64] + [0] * 7,
                   verified_raw=None, intact_read=False)
        image = check.image_witness(frame, row)
        self.assertEqual(image['marker'], 1)
        self.assertIsNone(image['verified_raw'])
        with self.assertRaisesRegex(ValueError, 'differs from actual W1 read'):
            check.image_witness(bytes(len(frame)), row)
        row['verified_raw'] = 2
        with self.assertRaisesRegex(ValueError, 'differs from verified RAW generation'):
            check.image_witness(frame, row)

    def test_unknown_generation_is_not_an_edge(self):
        order = check.direction([(1, 10), (2, None), (3, 8), (4, 7)])
        self.assertEqual(order['unknown'], [[1, 2], [2, 3]])
        self.assertEqual(order['backward'], [[3, 4]])


if __name__ == '__main__':
    unittest.main()
