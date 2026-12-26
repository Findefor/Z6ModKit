"""Public negative controls. No guest trace, tables or pixels."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_producer as p
from run_nikon_producer import source


class TestProducer(unittest.TestCase):
    def test_refresh_is_not_an_upload(self):
        key = 0x1500
        rows = [dict(t=1, tag='config34', cpu=1, regs=[7, key+28, 0]+[0]*11+[0x102e811b]),
                dict(t=2, tag='tables34', cpu=1, regs=[7, 0]+[0]*12+[0x102e77c5], r1=0)]
        self.assertEqual(p.table_calls(rows, key, 0, 0), 1)
        for bad in (rows[:1], rows[::-1], [rows[0], dict(rows[1], sources34=[0]*6)]):
            with self.assertRaises(ValueError):
                p.table_calls(bad, key, 0, 0)
        with self.assertRaises(ValueError):
            p.table_calls(rows, key+4, 0, 0)

    def test_open_guest_is_not_a_closed_recording(self):
        free = p.fidelity.cold.FREE
        valid = [['close', 0], ['slot', 0, 5, free], ['request', 2, 0x10459ca1],
                 ['admit', 1, 0, 1, 1, 1, 1, 5, free], ['start', 2, 1], ['enqueue', 1]]
        self.assertEqual(p.open_flow(valid, 'C1.62'), 2)
        with self.assertRaises(ValueError):
            p.verify_flow(valid, 'C1.62')
        for bad in (valid[:-1], valid+[['stop', 0]], valid+[['fs_close']], valid+[['close', 0]],
                    valid[:4]+[['start', 3, 1]]+valid[5:], valid[:1]+valid[2:]):
            with self.assertRaises(ValueError):
                p.open_flow(bad, 'C1.62')

    def test_preview_not_an_fhd_job_or_a_single_plane(self):
        rows = [s.split() for s in ('VF 51 store 7 0 81000000 81200000 1520 1508 846 423',
                                    'VF 51 store 7 1 82000000 82200000 1520 1508 846 423')]
        self.assertEqual(p.preview(rows, 7), 51)
        with self.assertRaises(ValueError):
            p.preview(rows[:1], 7)
        for k, v in [(1, '52'), (3, '6'), (4, '0'), (6, '81000000'), (7, '2016'), (9, '0'), (10, '422')]:
            bad = deepcopy(rows)
            bad[1][k] = v
            with self.assertRaises(ValueError):
                p.preview(bad, 7)

    def test_actual_first_work_and_all_sources(self):
        work = 0x4000
        frame = dict(t=1, cpu=0, frame34=[0x1234, 1, 21], regs=[work])
        init = dict(t=2, cpu=0, regs=[0]*16)
        init['regs'][3], init['regs'][12], init['regs'][14] = work+0x3c28, work+0x21c, 0x102d4921
        table = dict(t=3, cpu=1, sources34=[work+0x9b4+412*k for k in range(6)])
        p.source_link(frame, init, table, 0, 21)
        for bad in (dict(table, t=1), dict(table, cpu=0),
                    dict(table, sources34=table['sources34'][:5]+[work])):
            with self.assertRaises(ValueError):
                p.source_link(frame, init, bad, 0, 21)
        with self.assertRaises(ValueError):
            p.source_link(frame, init, table, 0, 10)

    def test_table_only_is_insufficient(self):
        expected = dict(primary_q10=[1, 2], cfa_q8=[256], tone_offset=8)
        digest = p.color.digest(p.json.dumps(expected, sort_keys=True).encode())
        sample = dict(exposure=2.095, green=[4103]*2)
        with patch.object(p.color, 'rom_match'), patch.dict(p.FINGERPRINT, nlog=digest), \
                patch.object(p, 'profile_fingerprint', return_value=expected) as fingerprint:
            p.profile(None, None, 'C1.70', 'nlog', sample)
            for changed in (dict(sample, exposure=16.765), dict(sample, green=[4102]*2)):
                with self.assertRaises(ValueError):
                    p.profile(None, None, 'C1.70', 'nlog', changed)
            for k in expected:
                fingerprint.return_value = dict(expected, **{k: 0})
                with self.assertRaises(ValueError):
                    p.profile(None, None, 'C1.70', 'nlog', sample)

    def test_register_path_requires_cpu_pc_and_lr(self):
        def io(t, offset, value, pc, lr):
            return f'IO34 expeed6.mipu 1 {t} {offset} {value} {pc} '+'0 '*14+lr

        a = 32*p.NS
        lines = [io(a, '0', 3, '1036bf3c', '1036bf37'),
                 io(a+10, '84', 1, '1036c44e', '102e8343'),
                 io(a+20, '3900', 0, '1036ebd2', '102e824f'),
                 io(a+1000, '8', 1, '1036c108', '102e7295'),
                 f'MP34 {a+1001000} run 0 1 0']
        loads = [(a+40, a+300, 'nlog')]
        self.assertEqual(p.cycles(lines, 0, loads)[0]['name'], 'nlog')
        for k, v in ((2, '0'), (4, 'c'), (6, '1036c124'), (-1, '0')):
            row = lines[3].split()
            row[k] = v
            with self.assertRaises(ValueError):
                p.cycles(lines[:3]+[' '.join(row), lines[4]], 0, loads)

    def test_observer_generation(self):
        code = source()
        self.assertEqual(code.count('observe34(state, reg, mem, cpu, snapshot, cells, self.tag)'), 1)
        compile('def observe():\n'+''.join('    '+s for s in code.splitlines(True)), '<probe>', 'exec')


if __name__ == '__main__':
    unittest.main()
