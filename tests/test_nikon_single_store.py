"""The chosen slot must actually be written at each new development."""
import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from check_nikon_active import choose
from check_nikon_single_store import phase


class OutputPhase(unittest.TestCase):
    def test_complementary_arms_and_no_alias(self):
        pair = ['88000000', '89000000']
        for bit in (0, 1):
            lines = []
            jobs = {5: dict(pitch=2016, stores=[])}
            for i in range(4):
                slot = bit ^ (i % 2)
                y = pair[slot]
                jobs[i+6] = dict(time=i, pitch=2016, stores=[dict(ring=slot, y=y)])
                lines.extend([f'OS {i+6} {slot} '+' '.join(pair),
                              f'VF {i} store {i+6} {slot} {y} {int(y, 16)+2016*1130:x} 2016 2014 1130 565'])
            self.assertEqual(phase(lines, jobs, bit), pair)
            with self.assertRaises(ValueError):
                phase(lines, jobs, 1-bit)
            for stores in ([], jobs[6]['stores'], jobs[7]['stores']*2):
                bad = deepcopy(jobs)
                bad[7]['stores'] = stores
                with self.assertRaises(ValueError):
                    phase(lines, bad, bit)
            with self.assertRaises(ValueError):
                phase(lines[:-1], jobs, bit)
            with self.assertRaises(ValueError):
                phase(lines[:-2], jobs | {9: dict(pitch=2016, stores=[])}, bit)
            with self.assertRaises(ValueError):
                phase([lines[1], lines[0], *lines[2:]], jobs, bit)

    def test_never_fix_w8(self):
        self.assertEqual(choose('single', 'other', ['written']), 'other')
        with self.assertRaises(ValueError):
            choose('color', 'other', ['written'])
