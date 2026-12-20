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

    def test_publication_uses_restart_local_turn_and_channel(self):
        take = 'RS take 40 0 17 0 88000000 0 0 0 ed0eac00'
        lines = ['RS set 2 2204 4 89000000', 'RS set 3 2220 4 ed0eac00',
                 'RS take 10 0 17 0 89000000 0 0 0 ed0eac00',
                 'RS set 35 2204 4 88000000', take,
                 'RS take 40 1 17 0 89000000 0 0 0 ed0eac00']
        write = dict(self.overwrite, bus=dict(turn=17, base='ed0eac00'))
        with patch.object(window, 'publication', return_value={'descriptor': 0x100}) as publication:
            self.assertEqual(window.publication_at_write(lines, [s.split() for s in lines], 'C1.70', write),
                             (4, {'descriptor': 0x100}))
            publication.assert_called_once_with(
                lines, 'C1.70', dict(turn=17, row=0, programmed=35, y=0x88000000), include_pop_index=True)

    def test_publication_rejects_t17_row_seven_even_if_w1_and_w8_match(self):
        lines = ['RS set 35 23c4 4 88000000', 'RS set 36 23e0 4 ed0eac00',
                 'RS take 40 0 17 7 88000000 0 0 0 ed0eac00']
        write = dict(self.overwrite, bus=dict(turn=17, base='ed0eac00'))
        with patch.object(window, 'publication') as publication:
            with self.assertRaisesRegex(ValueError, 'row'):
                window.publication_at_write(lines, [s.split() for s in lines], 'C1.70', write)
            publication.assert_not_called()

    def test_publication_rejects_conflicting_same_time_channel_takes(self):
        take = 'RS take 40 0 17 0 88000000 0 0 0 ed0eac00'
        lines = ['RS set 32 2220 4 ed0eac00', 'RS set 35 2204 4 88000000', take,
                 'RS set 40 2204 4 88000000', take]
        write = dict(self.overwrite, bus=dict(turn=17, base='ed0eac00'))
        # Both takes claim the same W1 Y, but their publication epochs can
        # correspond to different descriptors.
        reports = [{'descriptor': 0x100}, {'descriptor': 0x200}]
        with patch.object(window, 'publication', side_effect=reports) as publication:
            with self.assertRaisesRegex(ValueError, 'ambiguous'):
                window.publication_at_write(lines, [s.split() for s in lines], 'C1.70', write)
            publication.assert_not_called()

    def test_publication_rejects_w8_register_or_bus_disagreement(self):
        write = dict(self.overwrite, bus=dict(turn=17, base='ed0eac00'))
        prefix = 'RS take 40 0 17 0 88000000 0 0 0'
        for register, take in [('edb82c00', 'ed0eac00'), ('edb82c00', 'edb82c00')]:
            lines = ['RS set 35 2204 4 88000000', f'RS set 36 2220 4 {register}', f'{prefix} {take}']
            with self.subTest(register=register, take=take), patch.object(window, 'publication') as publication:
                with self.assertRaisesRegex(ValueError, 'W8'):
                    window.publication_at_write(lines, [s.split() for s in lines], 'C1.70', write)
                publication.assert_not_called()

    def test_future_or_zero_register_time_is_not_preceding(self):
        write = dict(self.overwrite, bus=dict(turn=17, base='ed0eac00'))
        for y, w8 in ((35, 41), (0, 35), (36, 35), (35, 0)):
            lines = [f'RS set {y} 2204 4 88000000', f'RS set {w8} 2220 4 ed0eac00',
                     'RS take 40 0 17 0 88000000 0 0 0 ed0eac00']
            with self.subTest(y=y, w8=w8), self.assertRaisesRegex(ValueError, 'RS clock'):
                window.publication_at_write(lines, [s.split() for s in lines], 'C1.70', write)

    def test_publication_rejects_missing_or_interrupted_take(self):
        write = dict(self.overwrite, bus=dict(turn=17, base='ed0eac00'))
        for tail in ([], ['RS take 40 0 17 0 88000000']):
            lines = ['RS set 35 2204 4 88000000', 'RS set 36 2220 4 ed0eac00', *tail]
            with self.subTest(tail=tail), patch.object(window, 'publication') as publication:
                with self.assertRaisesRegex(ValueError, 'take'):
                    window.publication_at_write(lines, [s.split() for s in lines], 'C1.70', write)
                publication.assert_not_called()


if __name__ == '__main__':
    unittest.main()
