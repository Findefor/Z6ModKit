"""Small discriminants for the hold comparison; no Nikon inputs are bundled."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_hold_drain import check_recording, compare_inputs, gates, sink_payload  # noqa: E402
from check_nikon_joint import edid  # noqa: E402
from run_nikon_hold_drain import BINARY, CTA_BINARIES  # noqa: E402
from check_nikon_lane import Event  # noqa: E402


class HoldDrainTest(unittest.TestCase):
    def setUp(self):
        self.input = dict(build='C1.62', master='stock', binary='base', pin='fork',
                          keys='v@20,r@25,r@38', end_at=48, hpd_ms=22000,
                          settings=[[0xc02, 4], [0x126d, 0]],
                          files={'flash.img': 'initial', 'card.img': 'blank'})

    def test_only_declared_hpd_offset(self):
        shifted = deepcopy(self.input)
        shifted['hpd_ms'] += 16
        compare_inputs(self.input, shifted, 'hpd')
        shifted['files']['card.img'] = 'another initial card'
        with self.assertRaisesRegex(ValueError, 'different capture input bytes'):
            compare_inputs(self.input, shifted, 'hpd')

    def test_return_pc_cannot_replace_the_actual_start(self):
        events = [['request', 91], ['admit', 1], ['start', 91, 1], ['stop', 0]]
        ddc = [['intent'], ['before_request'], ['accepted'], ['finished']]
        check_recording(events, ddc, [])
        for start in ([], [['start', 0, 0]], [['start', 92, 1]], [['start', 91, 0]], [events[2]]*2):
            with self.subTest(start=start), self.assertRaises(ValueError):
                check_recording(events[:2]+start+events[3:], ddc, [])
        with self.assertRaises(ValueError):
            check_recording(events, ddc, ['file.MOV'])

    def test_rate_substitutes_saved_flash_not_depth(self):
        changed = deepcopy(self.input)
        changed['settings'][0][1] = 5
        changed['files']['flash.img'] = 'same journal with rate 5'
        compare_inputs(self.input, changed, 'rate')
        changed['settings'][1][1] = 1
        with self.assertRaisesRegex(ValueError, 'unexpected substituted saved setting'):
            compare_inputs(self.input, changed, 'rate')

    def test_gate_requires_exact_register_write_and_counter(self):
        lines = [
            'HD write 1 2000 1',
            'HD write 2 2608 1',
            'HD gate 3 0 1 1',
            'HD write 4 2000 0',
            'HD gate 5 1 0 1',
            'HD gate 6 0 0 1',
        ]
        iip = [(3, 0, 0), (5, 1, 0), (6, 0, 0)]
        stored = Event('stored', (0x1234, 5), 3, 4)
        findings = gates(lines, iip, stored, 7)
        self.assertEqual(findings['cutoffs'][0]['last_ch_start'], (4, 0x2000, 0))
        self.assertEqual(findings['cutoffs'][0]['last_in_mode'], (2, 0x2608, 1))
        lines[3] = 'HD write 4 2608 0'
        with self.assertRaisesRegex(ValueError, 'last MMIO write'):
            gates(lines, iip, stored, 7)

    def test_equal_tick_order_and_terminal_gate(self):
        stored = Event('stored', (0x1234, 5), 1, 2)
        lines = ['HD write 1 2000 1', 'HD write 2 2608 3',
                 'HD gate 2 0 1 3', 'HD write 2 2000 0', 'HD gate 3 1 0 3']
        iip = [(2, 0, 1), (3, 1, 0)]
        terminal, = gates(lines, iip, stored, 4)['cutoffs']
        self.assertEqual(terminal['last_ch_start'], (2, 0x2000, 0))
        self.assertIsNone(terminal['next_counter'])
        for bad in (lines[:1]+[lines[2], lines[1]]+lines[3:],
                    lines[:2]+[lines[3], lines[2], lines[4]],
                    lines[:-1]+['HD gate 3 1 1 3'],
                    lines[:-1]+['HD gate 3 1 0 0']):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, 'last MMIO write'):
                gates(bad, iip, stored, 4)
        with self.assertRaisesRegex(ValueError, 'next counter'):
            gates(lines[:-1]+['HD gate 3 2 0 3'], [iip[0], (3, 2, 0)], stored, 4)

    def test_cta_relink_is_a_separate_control(self):
        baseline = dict(self.input, build='C1.70', binary=BINARY, settings=[[0xc02, 5], [0x126d, 0]])
        reference = dict(baseline, binary=CTA_BINARIES[34])
        changed = dict(baseline, binary=CTA_BINARIES[33])
        compare_inputs(baseline, reference, 'relink')
        compare_inputs(changed, reference, 'cta')
        for mode in ('cta', 'observer', 'relink'):
            with self.assertRaisesRegex(ValueError, 'different matched ELF pair'):
                compare_inputs(changed, baseline, mode)

    def test_cta_changes_only_vic_and_checksum(self):
        old, new = sink_payload(34), sink_payload(33)
        self.assertEqual(old, edid(True))
        self.assertEqual([i for i in range(256) if old[i] != new[i]], [133, 255])
        self.assertEqual((new[133], sum(new[128:]) % 256), (33, 0))
        with self.assertRaisesRegex(ValueError, 'unexpected sink control'):
            sink_payload(32)


if __name__ == '__main__':
    unittest.main()
