import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from check_nikon_ledger import Event
from check_nikon_supply import compare_report, Member, position_class, queue_prefixes


BASE = 0xc235ea40


def event(pos, kind, regs=None):
    r = [0]*11
    for slot, value in (regs or {}).items():
        r[slot] = value
    return Event(pos, pos, 0, kind, 0, r)


class SupplyTest(unittest.TestCase):
    def test_supply_and_pop_are_different_boundaries(self):
        put = event(2, 0)
        begin = event(1, 3)
        assign = event(3, 7)
        pop = event(20, 3)
        copy = event(25, 12)
        for release, clear, supply, result in (
            (8, 10, 12, 'before_quartet'),
            (8, 10, 7, 'ready_but_late'),
            (27, 30, 7, 'intact'),
        ):
            with self.subTest(result=result):
                item = Member(begin, put, pop, copy, assign, event(release, 9),
                              event(release+1, 4), event(clear, 10))
                self.assertEqual(position_class(item, supply, {'seq': 26}), result)

    def test_pop_before_clear_does_not_prove_intact_copy(self):
        item = Member(event(1, 3), event(2, 0), event(20, 3), event(23, 12), event(3, 7),
                      event(24, 9), event(25, 4), event(26, 10))
        with self.assertRaisesRegex(ValueError, 'copy overlaps'):
            position_class(item, 7, {'seq': 25})

    def test_fifo_readiness_uses_all_four_actual_enrollments(self):
        inserts = [event(i, 0, {1: i, 4: 0x100+i, 5: BASE+0x90}) for i in range(1, 5)]
        unlink = event(6, 2, {0: 3, 4: BASE+0x90, 5: 0x101})
        pop = event(7, 3, {6: BASE+0x90})
        windows, positions, depths = queue_prefixes([*inserts, unlink, pop], BASE, {7: inserts[0]})
        self.assertEqual(windows[6], ((1, 2, 3, 4), 4))
        self.assertEqual(positions, [1, 2, 3, 4, 6])
        self.assertEqual(depths, [1, 2, 3, 4, 3])
        with self.assertRaisesRegex(ValueError, 'FIFO head'):
            queue_prefixes([*inserts[:3], unlink, pop], BASE, {7: inserts[0]})
        with self.assertRaisesRegex(ValueError, 'FIFO unlink'):
            queue_prefixes([*inserts, unlink, pop], BASE, {7: inserts[1]})

    def test_matching_archive_is_not_an_authority_for_changed_clear(self):
        with self.assertRaisesRegex(ValueError, 'different archived source_clear'):
            compare_report({'source_clear': 14}, {'source_clear': 20})
