"""Public checks on recorded evidence. These do not run the private masters."""

import copy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
try:
    from avc_w8_lifetime import GRAPH_RETURN, SITES
    from avc_w8_wake import CAPTURE_DISPATCH, CAPTURE_SAMPLE, FRAME_REQUEST
    from check_w8_admission import BUILDS, TRACE, compare_barrier
finally:
    sys.path.pop(0)


class AdmissionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = json.loads(TRACE.read_text())

    def test_owner_is_not_list_membership(self):
        self.assertEqual(self.cases.keys(), {'C1.62', 'C1.70'})
        for build, case in self.cases.items():
            self.assertEqual(case['sha256'], BUILDS[build][0])
            c, result = case['common_admission'], case['resume']
            self.assertFalse(case['inactive']['capture_list'])
            self.assertEqual(case['inactive']['owner'], 5)
            frame, graph, arg = c['identity']
            self.assertEqual(c['capture_list'], [graph])
            writes = c['writes'] + result['writes']

            def transitions(ptr, offset, width):
                addr = hex(int(ptr, 16)+offset)
                return [r[3:] for r in writes if r[1:3] == [addr, width]]

            self.assertEqual(transitions(frame, 12, 1), [[0, 1], [1, 3], [3, 7], [7, 5]])
            self.assertEqual(transitions(arg, 0x6c, 4), [[0, 1], [1, 0], [0, 4], [4, 0]])
            self.assertEqual(result['end']['selected'], [frame])
            self.assertEqual(result['end']['held'], frame)
            self.assertEqual(result['end']['pool'], c['w8_pool'])
            self.assertEqual((result['end']['w8'], result['end']['card']), (0, 0))

    def test_pause_is_before_both_posts_not_before_frame_selection(self):
        for case in self.cases.values():
            c, held, resumed = case['common_admission'], case['delay'], case['resume']
            compare_barrier(c, held, resumed)
            frame = c['identity'][0]
            self.assertEqual([r[2] for r in held['wake']['sender'] if r[1] == FRAME_REQUEST],
                             [frame, frame])
            self.assertEqual(held['wake']['participant'], [31, 15])
            self.assertEqual(held['end']['lanes'][:6], [1, 1, 1, 1, 0, 0])
            self.assertEqual(resumed['end']['lanes'], [3]*11)
            mid = resumed['wake']['between_posts'][0]
            self.assertEqual([(w['state'], w['bits']) for w in mid], [(1, 2), (2, 0)])
            for key, field, value in (('delay', 'posts', resumed['wake']['posts']),
                                      ('resume', 'between_posts', [mid[::-1]]),
                                      ('resume', 'posts', resumed['wake']['posts'][::-1]),
                                      ('resume', 'frame', '0x30005000'),
                                      ('resume', 'complete', [])):
                pair = copy.deepcopy(case)
                pair[key]['wake'][field] = value
                with self.assertRaises(AssertionError):
                    compare_barrier(c, pair['delay'], pair['resume'])

    def test_capture_callback_is_not_the_supplier(self):
        for case in self.cases.values():
            trial = case['source']
            self.assertEqual(trial['frame'], case['common_admission']['frame'])
            self.assertEqual(trial['pending'], [trial['frame']])
            self.assertEqual([trial['send'][1], trial['dispatch'][1]], [CAPTURE_SAMPLE, CAPTURE_DISPATCH])
            self.assertNotEqual(trial['dispatch'][1], FRAME_REQUEST)
            self.assertEqual(trial['gate'][2], 3)
            self.assertFalse(any(trial[k] for k in ('work', 'selected', 'participant', 'ready')))

    def test_graph_return_on_bypass_not_video_submit(self):
        for build, case in self.cases.items():
            result, s = case['resume'], SITES[build]
            frame = case['common_admission']['frame']
            visits = {row[0]: row[1:] for row in result['pc_r0_r1_r2_r4']}
            row = case['metadata']['buffers'][0]
            self.assertEqual(case['cold']['test_base_04_14'], [[row['object'], 0, 0]])
            self.assertEqual(case['cold']['tested_14'], [])
            self.assertEqual(result['test_base_04_14'], [[row['object'], row['backing'], 0]])
            self.assertEqual(result['tested_14'], [row['object']])
            self.assertEqual(len(result['subsequent']), 8)
            self.assertEqual(result['writes'][0][3:], [0, 1])
            self.assertEqual(visits[hex(s.graph_notice)][:2], [GRAPH_RETURN, frame])
            self.assertEqual(visits[hex(s.clear_owner)][:2], [frame, 2])
            self.assertNotIn(hex(s.submit_notice), visits)
            self.assertNotIn(hex(s.release_call), visits)
            self.assertEqual(case['productive_graph'], 'BLOCKED')

    def test_publication_is_not_the_next_wait_post(self):
        for case in self.cases.values():
            frame, graph, _ = case['common_admission']['identity']
            pair, bundle = case['published'], case['bundle']
            _, field, handle, group = case['metadata']['next_group']
            self.assertNotIn(handle, [w['handle'] for w in pair['wake']['waits']])
            self.assertNotEqual(int(case['common_admission']['config'], 16)+0x1580, int(group, 16))
            for run in (pair, bundle):
                self.assertEqual([row[-1] for row in run['inputs']['publication']], [1, 1])
                self.assertEqual(run['test_base_04_14'],
                                 [[r['object'], r['backing'], 1] for r in case['metadata']['buffers']])
                self.assertEqual(run['writes'], [])
                self.assertEqual(run['end']['active'], [graph])
                self.assertEqual((run['end']['membership'], run['end']['owner']), (4, 7))
                self.assertEqual([r[0] for r in run['peers']], [2, 3])
                col = run['column_one']
                self.assertEqual(col['packet'], run['wake']['next_mail']['packet'])
                self.assertEqual(col['visits'][1][1:3], [0x041b0042, frame])
                self.assertEqual(col['visits'][5][1:5], [field, 2, 0, 1000])
            self.assertEqual(pair['inputs']['group_24_posts'], [])
            self.assertEqual(pair['column_one']['parked']['handle'], handle)
            self.assertEqual(pair['column_one']['state']['state'], 2)
            self.assertEqual(bundle['inputs']['group_24_posts'], [[handle, 2]])
            self.assertEqual(bundle['inputs']['prefix'][3][1], 0x041a0006)
            self.assertEqual(bundle['column_one']['visits'][6][1], 1)
            self.assertEqual(bundle['column_one']['raw'], case['common_admission']['raw_list'])
            self.assertEqual(bundle['column_one']['count'], 1)
            self.assertEqual(bundle['column_one']['delay'][1], 1)

    def test_key_1b0c_is_not_the_shared_pending_bit(self):
        for case in self.cases.values():
            for name, mask, result in (('three', 7, 0), ('all', 15, 1)):
                row = case['property'][name]
                self.assertEqual(row['sampled_pointer_and_masks'][0][1:], [mask, mask])
                self.assertEqual(row['higher_pending'], 0x20000)
                self.assertEqual([r[1:] for r in row['poll_checks']], [[0, 0], [0, 0]])
                self.assertEqual(row['command_bits'], [2, 1, 0])
                self.assertEqual([r[1:] for r in row['waits']], [[0x1733, 1]]*2)
                self.assertEqual(row['queued_key'], row['drained_key'])
                self.assertEqual(len(row['drained_key']), result)
                self.assertEqual(row['before_dispatch'], 0)
                self.assertEqual(row['after_first_wait'], 0)
                self.assertEqual(row['readiness'], result)
                self.assertEqual([w[-1] for w in row['snapshot_writes']], [1] if result else [])
                self.assertEqual([r[2] for r in row['sender_calls'] if r[1] == 0x1b0c],
                                 [0, 1] if result else [0])
