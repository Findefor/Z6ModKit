"""One getter serves unrelated callers. One slot serves unrelated streams."""
import copy
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_display as d


class Display(unittest.TestCase):
    def test_exact_getter_context(self):
        for build, (_, test, gate, *_) in d.rom.SITES.items():
            sp = 0xc5020100
            lr = test+5
            calls = []
            for n, pc in enumerate((test, gate, gate+6, gate+10, test+4)):
                regs = [0]*15
                regs[13:] = [sp-8 if n in (2, 3) else sp, lr]
                if n == 2:
                    regs[0] = 0x3300
                calls.append(dict(index=n, cpu=0, phase=3, pc=pc, regs=regs, stack=[0, lr]))
            d.check_getter(*calls, test, gate, 0)
            for n, tag, j, v in [(1, 'regs', 14, d.graph.RATE[build][-1][-1][0]+5),
                                 (2, 'regs', 0, 0x3301), (2, 'stack', 1, lr-2),
                                 (3, 'stack', 1, lr-2), (3, 'regs', 0, 1),
                                 (4, 'regs', 13, sp-8), (4, 'regs', 0, 1)]:
                bad = copy.deepcopy(calls)
                bad[n][tag][j] = v
                with self.assertRaises(ValueError):
                    d.check_getter(*bad, test, gate, 0)
            for key, v in [('index', 0), ('cpu', 1), ('phase', 0)]:
                bad = copy.deepcopy(calls)
                bad[3][key] = v
                with self.assertRaises(ValueError):
                    d.check_getter(*bad, test, gate, 0)

    def test_one_input_difference_only(self):
        a = dict(arm='late', final={'out': 'a'}, initial={'scene': 's'})
        b = dict(a, arm='drop', final={'out': 'b'})
        first = (a, None, ['start', 'LAB-HPD 1 36000'], [])
        second = (b, None, ['start', 'LAB-HPD 0 36000'], [])
        self.assertEqual(d.paired_inputs(first, second), 1)
        for cfg in [a, dict(b, initial={}), dict(b, observer='other')]:
            with self.assertRaises(ValueError):
                d.paired_inputs(first, (cfg, *second[1:]))
        with self.assertRaises(ValueError):
            d.paired_inputs(first, (b, None, ['different', 'LAB-HPD 0 36000'], []))

    def test_no_missing_or_duplicate_common_record(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name)
        for name in ('run.json', 'ddc.jsonl', 'events.jsonl'):
            (path/name).write_text('record')
        cfg = dict(binary=d.prod.EXPECTED, final={'movie': 'y'})
        changed = dict(cfg, binary=d.EXPECTED)
        control = (cfg, path, ['init', 'publish', 'gate'], [])
        new = ['init', 'EV37 x', 'publish', 'gate']
        self.assertEqual(d.parity(control, (changed, path, new, [])), 3)
        for records in [new[:-1], new+['gate'], new[::-1], ['init', 'publish', 'publish', 'gate']]:
            with self.assertRaises(ValueError):
                d.parity(control, (changed, path, records, []))
        with self.assertRaises(ValueError):
            d.parity(control, (dict(changed, final={}), path, new, []))
        # A newly executed PC inside the original observer is a difference.
        original = dict(cfg, binary=d.graph.CADENCE, build='C1.62')
        test = dict(original, binary=d.EXPECTED)
        with self.assertRaises(ValueError):
            d.parity((original, *control[1:]), (test, path, new+['DC36 10639bf4 0'], []))

    def test_direction_not_arguments(self):
        s = d.lane.SITES['C1.70']
        lr = d.cfg35.LINK['C1.70'][0]
        def point(pc, cpu, regs, text, mask=5):
            dc = 'DC36 '+' '.join(format(v, 'x') for v in [pc, cpu, *regs, *([0]*(40-len(regs)))])
            return [dc, 'DH36 %x ' % pc+'0 '*10+str(mask), text]
        lines = (point(s.disable_api, 0, [0, 1, 0]+[0]*10+[132, lr], 'LN api 0 0 %x 0 1 0' % lr)
                 +point(s.disable_api+0x38, 0, [108, 0x10636203]+[0]*11+[100]+[0]*4+[2], '')
                 +point(s.disable_callback, 1, [10, s.disable_callback+1], 'LN callback 1 0 a 2')
                 +point(s.disable, 0, [11, s.disable+1], 'LN packet 0 0 b %x 2' % (s.disable+1))
                 +['LN update 0 %x 2 0' % (s.disable+0x53)]
                 +point(s.clear_bit, 0, [1, 0, 0, 0, s.template],
                        'LN template 0 a %x 2 0 5 1' % s.template)
                 +point(s.clear_bit+2, 0, [1], 'LN stored 0 %x 1' % s.template, 1))
        self.assertEqual(d.direction(lines, 'C1.70', False, lr)[1]['transition'], [5, 1])
        for old, new in [(s.disable_api, s.enable_api), (s.disable_callback, s.enable_callback),
                         (s.disable, s.enable), (s.clear_bit, s.set_bit), (lr, d.lane.CALLERS['C1.70'][1])]:
            with self.assertRaises(ValueError):
                d.direction([line.replace(hex(old)[2:], hex(new)[2:]) for line in lines],
                            'C1.70', False, lr)
        with self.assertRaises(ValueError):
            d.direction(lines*2, 'C1.70', False, lr)

    def test_original_30_input_unaffected(self):
        base = d.ddc.request(1, 10, 'nlog')
        changed = d.fhd.request(1, 10, 'nlog')
        self.assertEqual(set(base)-set(changed), {(0xc02, 4)})
        self.assertEqual(set(changed)-set(base), {(0xc02, 6)})
        with self.assertRaises(ValueError):
            d.fhd.request(1, 10, 'off')
        self.assertEqual(d.ddc.request(1, 10, 'nlog'), base)
