"""Public checks on the W8 refill trace; no firmware or vendor checkout."""

from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
try:
    from avc_pixel_planes import CHROMA
    from avc_w8_mipu import RAW
    from avc_w8_refill import target, transactions
    from check_w8_refill import TRACE, check_fifo
finally:
    sys.path.pop(0)


class RefillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = json.loads(TRACE.read_text())
        cls.original = json.loads(TRACE.with_name('avc-w8-source.json').read_text())

    def test_fifo_rejects_replayed_or_missing_object(self):
        check_fifo([10, 11, 12], [10, 11, 12])
        for rows in ([10, 11, 10], [10, 12], [10, 12, 11]):
            with self.assertRaises(ValueError):
                check_fifo([10, 11, 12], rows)
        with self.assertRaises(ValueError):
            check_fifo([10, 10], [10, 10])

    def test_status_is_not_the_wake_or_crop(self):
        self.assertEqual(set(self.cases), {'C1.62', 'C1.70'})
        for build, case in self.cases.items():
            with self.subTest(build=build):
                controls = {r['name']: r for r in case['supplied_status']['controls']}
                for name, status, gate, flags in (
                    ('frame_done', 0x1000, False, [0x400000, 8]),
                    ('frame_done_counter_wrap', 0x1000, False, [0x400000, 8]),
                    ('bit10_alone', 0x400, True, []),
                    ('both_bits', 0x1400, True, [0x400000, 8]),
                ):
                    row = controls[name]
                    self.assertEqual([x[2:] for x in row['mmio']], [['0x20380024', status]]*2)
                    self.assertEqual(bool(row['gate_writes']), gate)
                    self.assertEqual([x[1] for x in row['event_wrapper_arguments']], flags)
                pin = case['scenarios']['pinned']
                self.assertEqual([pin['refills'], pin['bit10_at']], [0, []])
                self.assertEqual(pin['balance']['high_water_70_90'], [116, 4])
                self.assertEqual(pin['movie'], self.original[build]['continuous']['movie']['file'])
                self.assertEqual(case['scenarios']['zero98']['irqs'], [0x1000]*4)
                self.assertEqual(case['source'], 'OPEN')

    def test_thresholds_distinguishable_but_movies_identical(self):
        hashes = [sha256(target(label) + CHROMA).hexdigest() for label in 'AB']
        self.assertNotEqual(*hashes)
        for build, case in self.cases.items():
            with self.subTest(build=build):
                self.assertEqual(case['bank_model_sha256'],
                                 sha256((ROOT / 'scripts/avc_w8_bank.c').read_bytes()).hexdigest())
                s = case['scenarios']
                a, b = s['drain'], s['early']
                self.assertEqual(a['bit10_at'], list(range(4, 121, 4)))
                self.assertEqual(b['bit10_at'], list(range(3, 121, 4)))
                self.assertEqual(b['first_services'][2], [3, 1, 0, 0, 0, 1])
                self.assertEqual(a['commits'], [[4*i, 4*i+1, i % 2] for i in range(1, 30)])
                self.assertEqual(a['movie'], b['movie'])
                self.assertEqual(a['movie']['decoded_sha256'], hashes)
                self.assertEqual(a['movie']['sync'], [1, 61])
                self.assertEqual(a['movie']['stts'], [[120, 1001]])
                self.assertEqual(a['balance']['high_water_70_90'], [4, 4])
                rows = a['balance']['publications']
                self.assertEqual(len({r[1] for r in rows}), 120)
                self.assertEqual(len({r[2] for r in rows}), 120)
                self.assertEqual(len(a['transfers']), 120)
                for i, t in enumerate(a['transfers']):
                    self.assertEqual(t[:5], [i+1, (i//4) % 2, hex(RAW[i % 4]), i % 2, i//60 + 1])
                    self.assertEqual(rows[i][3], t[3])
                self.assertEqual(a['last_read'], [119, 120])
                self.assertEqual(a['final_gate'], 1)
                self.assertEqual(len(list(transactions(RAW[0], (0, 0x22c2c0), False))), 2825)

    def test_delay_missing_input_and_repeat(self):
        for case in self.cases.values():
            s = case['scenarios']
            self.assertEqual(s['delay']['status_wake_gate_depth'],
                             [[0x1400, 0, 0, 0], [0x1400, 0, 0, 4], [0, 0x400000, 1, 4]])
            self.assertEqual(s['delay']['commits'], s['drain']['commits'][:2])
            self.assertEqual(s['short']['last_service'], [4, 1, 3, 4, 4, 1])
            self.assertEqual(s['inactive']['last_service'], [4, 1, 4, 4, 0, 0])
            self.assertEqual(s['inactive']['banks'], [0])
            r = s['redelivery']
            self.assertEqual((r['at'], r['accepted'], r['upstream_io']), (61, 1, 0))
            self.assertEqual(r['actual_y'], sha256(target('A')).hexdigest())
            self.assertEqual(r['expected_y'], sha256(target('B')).hexdigest())
            self.assertEqual(r['copied_once_per_lane'], 64)

    def test_stop_is_not_frame_disposal(self):
        for case in self.cases.values():
            for kind in ('pinned', 'drain'):
                stop = case['scenarios'][kind]['balance']['stop']
                self.assertEqual(stop['queue_depths']['0x70'], 116 if kind == 'pinned' else 0)
                self.assertEqual(stop['queue_depths']['0x90'], 0)
                for r in stop['ranges']:
                    self.assertTrue(r['object_live'] and r['record_live'] and r['frame_ref'])
            for kind, d in case['separate_disposal'].items():
                self.assertEqual(d['queue_node_frees'], 108 if kind == 'pending' else 0)
                self.assertEqual(d['late_reads'], [])
                self.assertEqual(d['second_disposal_free_requests'], 0)
                for r in d['after_frames']['ranges']:
                    self.assertTrue(r['frame_clear'] and not r['object_live'] and not r['record_live'])
                self.assertEqual(d['after_pool']['handle'], 0)
