"""Public consistency and counterexample checks, without local masters or a device."""

import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
try:
    from avc_w8_graph import check_chain
    from check_w8_lifetime import REFILL, TRACE
finally:
    sys.path.pop(0)


class LifetimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = json.loads(TRACE.read_text())
        cls.previous = json.loads(REFILL.read_text())

    def test_mailbox_identity_not_depth(self):
        check_chain(1, [1, 2], {1: 2, 2: 0}.__getitem__)
        check_chain(0, [], {}.__getitem__)
        for rows, links in (([1, 2], {1: 3, 3: 0}), ([1, 2], {1: 0}),
                            ([1, 2], {1: 2, 2: 1}), ([1, 1], {1: 1})):
            with self.assertRaises(ValueError):
                check_chain(1, rows, links.__getitem__)

    def test_mail_and_frame_owners_survive_stop(self):
        self.assertEqual(set(self.cases), {'C1.62', 'C1.70'})
        for build, case in self.cases.items():
            with self.subTest(build=build):
                s = case['scenarios']
                r = s['drain']
                self.assertEqual(case['sha256'], self.previous[build]['sha256'])
                self.assertEqual((case['run'], case['continuous_release']), ('PASS', 'BLOCKED'))
                self.assertEqual(r['notices']['counts'], {
                    'submit notice': 120, 'submit gateway': 120, 'submit receiver': 120})
                self.assertEqual(r['notices']['first'][0]['event'], 0x041b0080)
                g = r['graph']
                self.assertEqual(g['comparisons'], [[0, 3], [1, 0]])
                self.assertEqual(g['first'], [3] + [0]*4 + [3]*6)
                self.assertEqual(g['later'], [1] + [0]*4 + [3]*6)
                self.assertEqual(g['sleep_argument'], 10)
                self.assertEqual([g['lane0_mail'], g['lane5_mail'], g['callback_visits']], [119, 0, 0])
                self.assertEqual(g['pending'], g['capture']['capacity'] + g['heap_nodes'])
                self.assertEqual(g['pending'], 120)
                self.assertEqual(g['column0_sets'], [])
                self.assertEqual(s['uninitialized']['pending'], 1)
                self.assertEqual(s['column0']['pending'], 0)
                waits = s['column0']['waits']
                self.assertEqual([w['handle'] for w in waits], g['column0_groups'])
                self.assertEqual([(w['mask'], w['timeout']) for w in waits], [(2, 1000)]*2)
                b = r['balance']
                self.assertEqual(len(b['publications']), 120)
                for k in range(3):
                    self.assertEqual(len({row[k] for row in b['publications']}), 120)
                self.assertEqual([row[3] for row in b['publications']], [0, 1]*60)
                self.assertEqual(b['stop'], r['restart']['before']['w8'])
                self.assertEqual([b['stop']['queue_depths'][k] for k in ('0x10', '0x70', '0x90')], [2, 0, 0])
                self.assertEqual(b['stop']['tracked_free_return_pcs'], [])

    def test_terminal_is_a_separate_conditional_return(self):
        for build, case in self.cases.items():
            for mask, test in case['separate_terminal'].items():
                with self.subTest(build=build, mask=mask):
                    self.assertEqual(test['supplied']['command'], '0x43080001')
                    events = test['after']['events']
                    self.assertEqual([e['event'] for e in events[:5]], [0x041b0080]*3 + [0x041b0040]*2)
                    result = next(e for e in events if e['kind'] == 'graph mask return')
                    self.assertEqual(result['value'], int(mask) & ~2)
                    released = mask == '2'
                    self.assertEqual([size for _, size in test['frees']], [8, 104] if released else [])
                    self.assertEqual([x[-2:] for x in test['capture_backlog_writes']], [[2, 1]] if released else [])
                    self.assertEqual(test['after']['retirement']['ranges'][0]['frame_clear'], released)

    def test_second_start_is_not_a_second_clip(self):
        for build, case in self.cases.items():
            with self.subTest(build=build):
                s = case['scenarios']
                self.assertEqual(case['second_clip'], 'BLOCKED')
                prop = case['parameter_control']
                self.assertEqual([p['key'] for p in prop['trials'] if p['value']], ['0x1b0c'])
                for name in ('pending', 'drain'):
                    r = s[name]['restart']
                    self.assertEqual(r['previous_dispatch'] is None, name == 'pending')
                    self.assertEqual(r['first_missing']['address'], prop['field'])
                    self.assertEqual(r['first_missing']['value'], 0)
                    self.assertIn([0, '0x80000000'], r['visits'].values())
                    self.assertEqual(r['lower_openers'], [])
                    self.assertEqual(r['second_stop'], 'not reached')
                    for key in ('file', 'w8', 'mipu', 'model_frames', 'clock'):
                        self.assertEqual(r['before'][key], r['after'][key])
                extra = s['pending']['additional_acquisition']
                self.assertEqual(extra['objects'][:2], extra['readiness_before'])
                old = [row[1] for row in s['drain']['balance']['publications']]
                self.assertEqual(len(set(old + extra['objects'])), 124)
                self.assertEqual(extra['spans'][:2], extra['spans'][2:])
                self.assertEqual([extra['queue_depths_after'][k] for k in ('0x10', '0x70', '0x90')], [2, 4, 4])

    def test_pre_ack_and_stale_control(self):
        for build, case in self.cases.items():
            with self.subTest(build=build):
                s = case['scenarios']
                self.assertEqual(case['bit10'], 'OPEN')
                for name, pos in (('early', 2), ('drain', 3)):
                    r = s[name]
                    self.assertEqual(r['movie'], self.previous[build]['scenarios']['drain']['movie'])
                    self.assertEqual(r['refills'], 29)
                    self.assertEqual(len(r['irq']), 120)
                    for i, row in enumerate(r['irq']):
                        status = 0x1400 if i % 4 == pos else 0x1000
                        self.assertEqual(row, [(i//4) % 2, i % 4, ((i+1)//4) % 2, (i+1) % 4, status, status])
                self.assertEqual(s['delay']['status_wake_gate_depth'],
                                 [[0x1400, 0, 0, 0], [0x1400, 0, 0, 4], [0, 0x400000, 1, 4]])
                stale = s['redelivery']
                self.assertEqual(stale['last_irqs'][-1], [1, 0, 1, 0, 0, 0x1400])
                self.assertEqual([stale[k] for k in ('at', 'upstream_io', 'accepted')], [61, 0, 1])
                self.assertNotEqual(stale['actual_y'], stale['expected_y'])
