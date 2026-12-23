"""Synthetic controls: current register words, unavailable next bank and cycle recurrence."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_bank_phase as phase


def slot(index, y, stamp):
    return dict(slot=index, program_ns=[stamp, stamp+1], pair=(f'{y:x}', f'{y+0x1ffe00:x}'))


class BankPhase(unittest.TestCase):
    def test_previous_publication_and_neighbor_are_not_the_selected_row(self):
        takes = {4: {'W1': {'value': 0x900000}}, 8: {'W1': {'value': 0x800000}}}
        lines = ['RS set 1 2204 4 800000', 'RS set 2 2244 4 a00000',
                 'RS set 3 2204 4 900000', 'RS take 4 0 1 0 900000 0 0 0 0',
                 'RS set 5 2204 4 b00000', 'RS set 7 2204 4 800000', 'RS take 8 0 9 0 800000 0 0 0 0']
        state = phase.snapshots(lines, takes)
        self.assertEqual(state[8]['iip'], {0: 0x800000, 1: 0xa00000})
        self.assertEqual(state[8]['previous_set'], 0xb00000)
        self.assertEqual(state[8]['previous_take'], 0x900000)

    def test_live_opposite_bank_differs_from_future_refill(self):
        current = [slot(0, 0x800000, 1), slot(4, 0xa00000, 3), slot(8, 0xc00000, 5)]
        following = [slot(32, 0x200000, 10), slot(36, 0x500000, 12), slot(40, 0x700000, 14)]
        slots = {32: (7, 0x200000), 33: (8, 0x3ffe00)}
        state = dict(iip={0: 0x200000, 1: 0x800000}, slots=slots, previous_set=0x800000, previous_take=None)
        result = phase.compare_candidates({'row': 0}, state, current, following, 0)
        self.assertTrue(result['opposite_live'])
        self.assertIsNone(result['next_group_live'])
        self.assertIsNone(result['active_next_slot'])
        self.assertTrue(result['prev_same_row_set'])
        self.assertIsNone(result['prev_same_row_take'])
        self.assertTrue(result['next_iip_row'])
        slots.update({32: (10, 0x200000), 33: (11, 0x3ffe00)})
        self.assertTrue(phase.compare_candidates({'row': 0}, state, current, following, 0)['next_group_live'])
        del slots[33]
        self.assertIsNone(phase.compare_candidates({'row': 0}, state, current, following, 0)['opposite_live'])

    def test_joint_cycle_retains_partial_tail_and_separate_outcomes(self):
        frames = [dict(phase=str(i % phase.CYCLE), w1_match=True, **{'class': 'both_ok'}) for i in range(60)]
        frames[28].update(w1_match=False, **{'class': 'w1_only'})
        frames[31]['class'] = 'w8_only'
        report = phase.phase_report(frames)
        self.assertEqual([(r['samples'], r['phases']) for r in report['cycles']], [(24, 24), (24, 24), (12, 12)])
        self.assertEqual(report['mixed_w1'], ['4'])
        self.assertEqual(report['mixed_joint'], ['4', '7'])
        for i, frame in enumerate(frames, 1):
            frame['sample'] = i
        self.assertEqual(phase.predict_phase(frames, frames[24:]),
                         dict(eligible=36, w1_errors=[29], joint_errors=[29, 32]))
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            phase.predict_phase(frames[:23], frames[24:])
