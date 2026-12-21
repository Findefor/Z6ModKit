"""Non-guest controls for the Ex MCU queue observer."""
from hashlib import sha256
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from nikon_exmcu_fifo import ledger


A, B = (sha256(bytes([value])*256).hexdigest() for value in (1, 2))


def capture():
    return [
        'XQ 0 1 tx 0 0 128 ' + A,
        'XT 0 0109 02',
        'XQ 1 1 reply 0 0 265 ' + B,
        'XQ 2 2 take 0 1 0 ' + B,
        'XQ 3 3 abort 1 1 7 -',
        'XQ 4 4 reuse 1 1 1 ' + B,
        'XQ 5 5 rx 1 1 4 ' + B,
        'XQ total 6 0',
        'HC total 0 0 0 0',
        'z6ii: EMU_PAUSE_AT: pausing at virtual 10000 ms',
        'XQ 6 10000000000 due 1 1 10000000000 -',
        'XQ 7 10000000000 push 1 1 0 ' + A,
        'XQ 8 10000000001 take 1 2 0 ' + A,
        'XQ 9 10000000002 rx 2 2 4 ' + A,
        'XQ total 10 0',
        'HC total 0 0 0 0',
        'z6ii: EMU_PAUSE_AT: pausing at virtual 48000 ms',
    ]


SCHEDULE = [[10_000_000_000, [9, 2, 3], A]]


class TestExMcuFifo(unittest.TestCase):
    def test_abort_reuse_and_new_rx_are_separate(self):
        out = ledger(capture(), SCHEDULE)
        self.assertEqual(out['requests'], [dict(ns=1, line=0, op=0x0109, subtype=2, reply=0)])
        original, scheduled = out['packets']
        self.assertEqual(original['abort_ns'], 3)
        self.assertIsNone(original['rx_ns'])
        self.assertEqual(out['reuse'], original['reuse'])
        self.assertEqual(out['reuse'][0]['rx_ns'], 5)
        self.assertEqual(scheduled['id'], 1)
        self.assertEqual(scheduled['due_ns'], 10_000_000_000)
        self.assertEqual(scheduled['rx_ns'], 10_000_000_002)
        self.assertEqual(scheduled['rx_line'], 13)

    def test_full_fifo_drops_head_before_push(self):
        original = capture()
        body = [f'XQ {i} {i} push 0 {i} 0 {A}' for i in range(8)]
        body.extend([f'XQ 8 8 drop 0 8 0 {A}', f'XQ 9 8 push 1 8 0 {B}'])
        out = ledger([*body, 'XQ total 10 0', original[9], 'XQ total 10 0', original[-1]], [])
        self.assertEqual(len(out['packets']), 9)
        self.assertEqual(out['packets'][0]['drop_ns'], 8)
        self.assertEqual(out['packets'][-1]['id'], 8)
        self.assertIsNone(out['packets'][-1]['due_ns'])
        body[8] = f'XQ 8 8 drop 0 8 0 {B}'
        with self.assertRaisesRegex(ValueError, 'FIFO head or SHA'):
            ledger([*body, 'XQ total 10 0', original[9], 'XQ total 10 0', original[-1]], [])

    def test_rejects_duplicate_gap_missing_request_and_interrupted_input(self):
        lines = capture()
        for malformed, error in (
            (lines[:5] + [lines[4]] + lines[5:], 'duplicate XQ'),
            (lines[:5] + lines[6:], 'missing, malformed or duplicate XQ'),
            (lines[:1] + lines[2:], 'missing XT'),
            (lines[:-3], 'missing 48 s terminal XQ checkpoint'),
        ):
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                ledger(malformed, SCHEDULE)

    def test_rejects_wrong_last_buffer_and_manifest(self):
        lines = capture()
        lines[5] = lines[5].replace(B, A)
        with self.assertRaisesRegex(ValueError, 'invalid rlast reuse'):
            ledger(lines, SCHEDULE)
        with self.assertRaisesRegex(ValueError, 'scheduled push SHA'):
            ledger(capture(), [[10_000_000_000, [9, 2, 3], B]])

    def test_total_cannot_cover_a_missing_tail_row(self):
        lines = capture()
        with self.assertRaisesRegex(ValueError, 'wrong or incomplete XQ totals'):
            ledger(lines[:13] + lines[14:], SCHEDULE)

    def test_terminal_total_covers_the_independent_xp_stream(self):
        lines = capture()
        xp = 'XP 0 ' + ' '.join(['0'] * 14)
        lines[14:15] = [xp, 'XQ total 10 1']
        self.assertEqual(ledger(lines, SCHEDULE)['checkpoints'][-1]['xp'], 1)
        with self.assertRaisesRegex(ValueError, 'wrong or incomplete XQ totals'):
            ledger(lines[:14] + lines[15:], SCHEDULE)
