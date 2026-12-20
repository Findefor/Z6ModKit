import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from check_nikon_return_window import bank_observation, drain_observation, plane_epoch
from check_nikon_w1_next import Event
import check_nikon_return_window as window


class ReturnWindowTest(unittest.TestCase):
    def setUp(self):
        self.pair = ['88000000', '881ffe00']
        self.writer = dict(time=10, marker=8, status='matched_scope', pair=self.pair, planes=['a', 'b'])
        self.read = dict(time=20, writer=0, generation=8, pair=self.pair, planes=['a', 'b'])
        self.overwrite = dict(time=40, pair=self.pair, planes=['c', 'd'])

    def test_selects_first_observed_overlap_and_excludes_other_pair(self):
        other = dict(time=30, pair=['89000000', '891ffe00'], planes=['e', 'f'])
        self.assertEqual(plane_epoch([self.writer, other, self.overwrite], {1: self.read}, 1),
                         (self.writer, self.read, self.overwrite))

    def test_equal_trajectory_is_not_the_named_reason_observer(self):
        guest = dict(binary=window.OBSERVERS[0])
        for binary in (guest['binary'], '38c5419adea9dfb144c0badc9f0d29ea176f9083d4a81062f420ff3a177b0ab6'):
            with patch.object(window, 'verify_inputs', side_effect=[(guest, []), (dict(binary=binary), [])]):
                with self.assertRaisesRegex(ValueError, 'queue and reason'):
                    window.replay('queue', 'other')

    def test_partial_alias_cannot_be_skipped_for_later_full_pair(self):
        partial = dict(time=30, pair=['89000000', '881ffe01'], planes=['e', 'f'])
        with self.assertRaisesRegex(ValueError, 'first overlap'):
            plane_epoch([self.writer, partial, self.overwrite], {1: self.read}, 1)

    def test_later_read_before_overwrite_cannot_be_hidden(self):
        with self.assertRaisesRegex(ValueError, 'later observed overlapping AVC read'):
            plane_epoch([self.writer, self.overwrite], {1: self.read, 2: dict(self.read, time=30)}, 1)

    def test_unchanged_chroma_is_not_a_two_plane_overwrite(self):
        for later in (dict(self.overwrite, planes=['c', 'b']), dict(self.overwrite, time=20)):
            with self.assertRaises(ValueError):
                plane_epoch([self.writer, later], {1: self.read}, 1)

    def test_receipt_not_replaced_by_later_same_bank_word(self):
        nals = [(10, ''), (20, ''), (30, ''), (50, '')]
        status = 'OW 31 status 3 65536'.split()
        ack = 'OW 32 ack 3 65536 65536'.split()
        other = 'OW 33 ack 9 65536 65536'.split()
        self.assertEqual(bank_observation([status, ack, other], nals, 0)['ack_ns'], 32)
        for rows in ([status, other], [status, ack, ack], [status, 'OW 51 ack 3 65536 65536'.split()]):
            with self.assertRaises(ValueError):
                bank_observation(rows, nals, 0)

    def test_drain_requires_same_live_node_and_actual_helper_call(self):
        events = [Event(2, 0, 'tail', 1, 0x200, 0x300, 0x400, 1, 0x1000, 0),
                  Event(9, 0, 'drop', 2, 0x200, 0, 0x400, 0, 0x1000, 0),
                  Event(10, 0, 'pop', 3, 0x200, 0x300, 0x400, 0, 0x1010, 0),
                  Event(11, 0, 'free', 4, 0, 0x300, 0, 0, 0x1020, 0x801)]
        self.assertEqual(drain_observation(events, 0x200, 0x300, 0x801, 5, 15)['pop']['index'], 10)
        changes = [(0, dict(descriptor=0x301)), (2, dict(cpu=1)), (2, dict(stack=0x2000)),
                   (2, dict(node=0x401)), (3, dict(lr=0x803))]
        for index, fields in changes:
            changed = events[:]
            changed[index] = changed[index]._replace(**fields)
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                drain_observation(changed, 0x200, 0x300, 0x801, 5, 15)


if __name__ == '__main__':
    unittest.main()
