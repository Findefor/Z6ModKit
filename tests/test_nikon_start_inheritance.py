"""Synthetic negative controls for bounded, previously captured phase windows."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_start_inheritance as start
from check_nikon_lane import Event, SITES


class StartInheritance(unittest.TestCase):
    def setUp(self):
        self.build = 'C1.70'
        cfg = 0x20000000
        sig = (5, 0, 0, 0x4040104, 1080)
        self.rows = [
            Event('copy', (cfg+0xac, SITES[self.build].template, 0x428, 5), 1, 2),
            Event('copied', (cfg+0xac, 5), 1, 2),
            Event('snapshot', (13, cfg, *sig), 1, 2),
            Event('snapshot', (14, cfg, *sig), 1, 2),
            Event('gate', (1, 26, cfg, 0, 5, 0, 0x4040104), 3, 4),
            Event('gate', (2, 26, cfg, 0, 5, 0, 0x4040104), 3, 4),
        ]
        self.jobs = [dict(pitch=3024, time_ns=5)]

    def check(self):
        return start.window(self.rows, self.jobs, 1, 6, 0, self.build)

    def test_snapshot_and_gate_scope(self):
        self.assertEqual(self.check(), 1)
        for tag in ('pool', 'bridge', 'bus'):
            self.rows.append(Event(tag, (), 4, 5))
            with self.assertRaisesRegex(ValueError, 'new setup'):
                self.check()
            self.rows.pop()
        self.rows[-1] = self.rows[-1]._replace(high=6)
        with self.assertRaisesRegex(ValueError, 'partial interval'):
            self.check()

    def test_equal_pitch_is_not_equal_configuration(self):
        self.rows[3] = self.rows[3]._replace(args=self.rows[2].args)
        with self.assertRaisesRegex(ValueError, 'changed frame configuration'):
            self.check()

    def test_reject_unknown_master(self):
        with self.assertRaisesRegex(ValueError, 'unknown EG master'):
            start.rom_checks(b'not firmware', self.build)

    def test_format_read_window(self):
        pointers = (0x1000, 0x2000, 0x3000)
        reads = {0x1004, 0x2005}
        start.check_format_reads(reads, *pointers)
        for missing in (set(), {0x1004}, {0x2005}):
            with self.assertRaisesRegex(ValueError, 'witness'):
                start.check_format_reads(missing, *pointers)
        for offset in (0xac, 0x46c, 0x46e, 0x46f, 0x4d8):
            with self.assertRaisesRegex(ValueError, 'probe bytes'):
                start.check_format_reads(reads | {0x3000+offset}, *pointers)

    def test_metadata_copy_mismatch(self):
        tags = ('admit', 'copy_src', 'copy_dst', 'lower', 'opener', 'accepted', 'finished')
        sequence = [dict(tag=tag, time_ns=i, state=dict(regs=[0]*16, copy='0'*64,
                         config=[2, 0, 0, 0, 0, 0, 0, 0], preset=[1, 2, 0]))
                    for i, tag in enumerate(tags)]
        src, dst = (r['state'] for r in sequence[1:3])
        src['regs'][:3] = [start.DEST[self.build], 0x20000000, start.SIZE]
        dst['regs'][1] = 0x20000000 + start.SIZE
        dst['regs'][8] = start.DEST[self.build]
        self.assertEqual(start.copy_record(sequence, self.build)['source'], '0x20000000')
        dst['copy'] = '1'*64
        with self.assertRaisesRegex(ValueError, 'context or opener'):
            start.copy_record(sequence, self.build)
        dst['copy'] = src['copy']
        sequence[5]['time_ns'] = 1
        with self.assertRaisesRegex(ValueError, 'missing or repeated'):
            start.copy_record(sequence, self.build)

    def test_initializer_requires_callback_and_matching_argument(self):
        def row(tag, lr, *values):
            registers = list(values) + [0] * (14-len(values)) + [lr]
            state = dict(regs=registers, config=[1, 0, 0, 5, 0, 0, 0, 1])
            return dict(tag=tag, time_ns=3, cpu=0, state=state)

        calls = [row('refresh', 0x1029a77f, 0x20000000, 0x102686b7),
                 row('rgb_init', 0x102d4921, 0, 0, 0, 0x20003c28),
                 row('mode_input', 0x103160a5), row('job_input', 0x1026a325, 11)]
        check = lambda: start.probe_window(calls, self.jobs, 1, 6, self.build)
        self.assertEqual(check()['init'], 1)
        calls[1]['cpu'] = 1
        with self.assertRaisesRegex(ValueError, 'different RGB caller'):
            check()
        calls[1]['cpu'] = 0
        calls[1]['state']['regs'][3] += 4
        with self.assertRaisesRegex(ValueError, 'different RGB caller'):
            check()
        calls.pop(0)
        with self.assertRaisesRegex(ValueError, 'unpaired RGB initializer'):
            check()
