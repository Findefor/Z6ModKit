"""Original AVC slot versus the resolved IIP destination."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_handoff as handoff


class Binding(unittest.TestCase):
    def setUp(self):
        self.program = ['TP 12 slot 1084 0 5', 'TP 21 slot 1084 1 6']
        self.lines = ['AC row 30 9 12 0 3 4', 'AC bind 30 9 0 0 4 5 6']
        self.banks = [[dict(pair=('5', '6'), slot=0, program_ns=[12, 21])]]
        self.nals = [(32, 'nal')]

    def test_consumed_what_was_programmed(self):
        by_gen = handoff.bindings(self.program+self.lines, self.banks, self.nals)
        f = dict(develop=9, w1_ns=30, pair=['5', '6'], programmed=['5', '6'])
        handoff.check_pairs(by_gen, [f])
        self.assertEqual(f['original_y'], '4')
        for change in (dict(develop=8), dict(w1_ns=31), dict(pair=['4', '6']),
                       dict(programmed=['5', '7'])):
            with self.assertRaises(ValueError):
                handoff.check_pairs(by_gen, [{**f, **change}])

    def test_missing_late_wrong_or_extra_binding(self):
        for bad in (self.lines[-1:], self.lines*2, self.lines[:1],
                    [self.lines[0], self.lines[1].replace('5 6', '5 7')],
                    [s.replace('30', '32') for s in self.lines],
                    [s.replace('30', '21') for s in self.lines]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                handoff.bindings(self.program+bad, self.banks, self.nals)
        with self.assertRaisesRegex(ValueError, 'programmed bank'):
            handoff.bindings(self.lines+self.program, self.banks, self.nals)
        with self.assertRaisesRegex(ValueError, 'programmed bank'):
            handoff.bindings(self.program+['TP 28 slot 1084 1 7']+self.lines, self.banks, self.nals)
        with self.assertRaisesRegex(ValueError, 'out-of-order bind'):
            handoff.bindings(self.program+['AC load 32 0 0 5 6 9 5 6 y c h']+self.lines,
                             self.banks, self.nals)

    def test_lag_sweep_uses_common_support_and_excludes_foreign_sources(self):
        rows = [dict(original_y=str(i), pair=[str(i-3)], programmed=[str(i-3)],
                     original_w8='0' if i == 5 else '8', w8='8') for i in range(10)]
        a = handoff.alignment(rows)
        self.assertEqual(a['unchanged'], 0)
        self.assertEqual(a['eligible'], 3)
        self.assertEqual(a['hits'][3], dict(lag=3, y=3, both=2))
        self.assertEqual(sum(r['y'] for r in a['hits']), 3)
        with self.assertRaises(ValueError):
            handoff.alignment(rows[:7])
