import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_reroute as audit


class RerouteTests(unittest.TestCase):
    def test_tail_and_call_differ(self):
        # BL +0 and B.W +0 point one instruction beyond their respective PC.
        code = bytes.fromhex('00f000f800f000b8')
        self.assertEqual(audit.thumb_links(code, audit.BASE+4, True), [audit.BASE])
        self.assertEqual(audit.thumb_links(code, audit.BASE+8, False), [audit.BASE+4])
        self.assertFalse(audit.thumb_links(code, audit.BASE+8, True))

    def test_same_descriptor_different_offer(self):
        sends = [dict(t=t, regs=[42], packet34=[81]) for t in (1, 5)]
        packet = dict(ns=7, caller=42, descriptor=81)
        self.assertEqual(audit.accept(sends, [3, 1], [2, 6], [packet]), sends[1:])
        with self.assertRaisesRegex(ValueError, 'wrong queue owner'):
            audit.accept(sends, [1, 3], [2, 6], [packet])
        with self.assertRaisesRegex(ValueError, 'no successful copy'):
            audit.accept(sends, [1, 1], [2, 6], [dict(packet, ns=3)])
        with self.assertRaisesRegex(ValueError, 'foreign enqueue'):
            audit.accept(sends, [3, 3], [2, 6], [packet])

    def test_same_cfg_requires_new_conversion(self):
        pc = audit.route.CALLBACKS['C1.70'][1]-1
        lines = ['LT profile 0 14f0 1 119ee338 808080', f'TP 1 stop 0 {pc} 0']
        rows = [dict(t=t, tag='refresh', frame34=[1, t, 21, 0, 0, 1, 0x1000, 5, 0x10000, 1])
                for t in (1, 2)]
        self.assertEqual(audit.profiles(lines, rows[:1], 'C1.70'), rows[:1])
        with self.assertRaisesRegex(ValueError, 'missing conversion'):
            audit.profiles(lines+[f'TP 2 stop 0 {pc} 0'], rows, 'C1.70')
        with self.assertRaisesRegex(ValueError, 'different profile'):
            audit.profiles([lines[0].replace('808080', '84888c'), lines[1]], rows[:1], 'C1.70')

    def test_intervening_chroma_writer(self):
        pair = ['1000000', '2000000']
        first = dict(time=1, pair=pair, develop=1, raw_candidate=7, status='matched_scope')
        later = dict(first, time=2, pair=['3000000', pair[1]], develop=2, raw_candidate=8)
        self.assertEqual(audit.frames.snapshot([first, later], pair, 2-0.5)['fe'], 7)
        with self.assertRaisesRegex(ValueError, 'partial'):
            audit.frames.snapshot([first, later], pair, 3)
