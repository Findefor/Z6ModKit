"""Small counterexamples do not require a board or #62 private inputs."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_avc_inputs as inputs  # noqa: E402


def pair(i):
    y = 0x90000000+i*0x400000
    return (f'{y:x}', f'{y+0x1ffe00:x}')


def writer(t, i):
    return dict(time=t, pair=list(pair(i)), develop=t, raw_candidate=t-1,
                status='ambiguous_marker', marker=0)


class Inputs(unittest.TestCase):
    def setUp(self):
        self.nals = [(15, 'a'), (20, 'b'), (25, 'c')]
        self.lines = []
        for g, base in enumerate((1, 7, 26)):
            for pos, index in enumerate(inputs.ORDER):
                for plane, address in enumerate(pair(3*g+index)):
                    self.lines.append(f'TP {base+2*pos+plane} slot 1084 {32*(g%2)+4*pos+plane} {int(address, 16)}')
            if g == 1:
                self.lines.extend(f'TP {t} sync {i} 0 {int(pair(3)[0], 16)} 8207'
                                  for i, (t, _) in enumerate(self.nals))
        self.lines.append('TP 35 sync 3 1 0 8207')
        self.read = dict(time=15, slot=0, pair=list(pair(3)), writer=0, programmed=[[1], [2]])
        self.writes = [writer(13, 3), writer(16, 1), writer(17, 1), writer(18, 3)]

    def batches(self):
        return inputs.batches(self.lines, 'C1.70', [], self.nals, False)

    def test_skip_is_not_a_read_and_intersync_overwrite_is_not_lost(self):
        banks, end = self.batches()
        fs = inputs.reconstruct(banks, self.writes, {0: self.read}, self.nals)
        self.assertEqual([f['actual_slot'] for f in fs], [0, None, None])
        self.assertEqual([f['potential_slot'] for f in fs], [0, 4, 8])
        self.assertEqual(fs[1]['positions'][1]['age_ns'], 3)
        self.assertIsNone(fs[1]['positions'][1]['scoped_fe'])
        self.assertEqual(fs[2]['positions'][2]['state'], 'no_observed_w1')
        lives = inputs.lifetime(banks, end, self.writes, {0: self.read})
        first, = [v for v in lives if v['dev'] == 16]
        self.assertEqual((first['actual_samples'], first['end'], first['until_ns']), ([], 'overwritten', 17))
        with self.assertRaisesRegex(ValueError, 'IDR read coverage'):
            inputs.reconstruct(banks, self.writes, {0: self.read, 1: self.read}, self.nals)

    def test_partial_overwrite_and_ambiguous_clock(self):
        p = pair(3)
        changed = writer(14, 4)
        changed['pair'][1] = p[0]
        self.writes.insert(1, changed)
        history = inputs.histories(self.writes, [p])[p]
        self.assertEqual(inputs.surface(p, history, self.writes, 15)['state'], 'partial_alias')
        with self.assertRaisesRegex(ValueError, 'ambiguous sync'):
            inputs.surface(p, history, self.writes, 14)
        with self.assertRaisesRegex(ValueError, 'not bound'):
            inputs.reconstruct(self.batches()[0], self.writes, {0: self.read}, self.nals)

    def test_slot_clock_and_terminal_controls(self):
        for index, row in ((0, self.lines[1]), (2, self.lines[3]), (11, self.lines[11].replace('12 ', '16 ')),
                           (13, 'TP 20 sync 1 0 0 8207'), (-1, 'TP 35 sync 3 0 0 8207')):
            old = self.lines[index]
            self.lines[index] = row
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.batches()
            self.lines[index] = old

    def test_deleted_take_cannot_fall_back_to_an_old_target(self):
        lines = ['TP 1 iip 0 0', 'RS take 1 0 1 0 0 0 0 0 0', 'TP 2 iip 1 0',
                 'TP 3 iip 0 0', 'RS take 3 0 1 0 0 0 0 0 0']
        inputs.verify_timers(lines)
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            inputs.verify_timers(lines[:1]+lines[2:])
        with self.assertRaisesRegex(ValueError, 'misbound'):
            inputs.verify_timers(lines[:-1]+[lines[1]])

    def test_invalid_last_target_is_not_a_current_write(self):
        regs = ' 0'*15
        lines = ['RP 2 2204 90000000 103bf8d4'+regs, 'RS set 2 2204 4 90000000',
                 'RP 3 2220 c2d201b9 103bf8d4'+regs, 'RS set 3 2220 4 c2d201b9',
                 'RS take 4 0 17 0 90000000 0 0 0 c2d201b9', 'TP 5 sync 0 0 0 8207']
        position = dict(pair=pair(0), writer=None)
        frame = dict(ns=5, positions=[position])
        self.assertEqual(inputs.target_rows(lines, [frame], []), {'no_prior_pair': 1})
        position.update(writer=0, last_overlap_ns=1)
        self.assertEqual(inputs.target_rows(lines, [frame], []), {'retained': 1})
        with self.assertRaisesRegex(ValueError, 'repeated take'):
            inputs.target_rows(lines[:4]+[lines[4]]+lines[4:], [frame], [])
        with self.assertRaisesRegex(ValueError, 'programmed words'):
            inputs.target_rows(lines[:4]+[lines[4].replace('90000000', '80abc000')]+lines[5:], [frame], [])
        with self.assertRaisesRegex(ValueError, 'wrong row'):
            inputs.target_rows([s.replace('17 0 ', '17 7 ') for s in lines], [frame], [])
        with self.assertRaisesRegex(ValueError, 'eligible target'):
            inputs.target_rows([s.replace('c2d201b9', 'edb82c00') for s in lines], [frame], [])

    def test_missing_diagnostic_cannot_be_filled_from_a_stored_w1(self):
        with tempfile.TemporaryDirectory() as name, self.assertRaisesRegex(ValueError, 'incomplete diagnostic'):
            inputs.diagnostic(Path(name), [], self.nals, [], self.writes, True)


if __name__ == '__main__':
    unittest.main()
