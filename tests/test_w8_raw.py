"""Falsify the public RAW record without access to Nikon modules or QEMU."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
try:
    from avc_w8_holder import ROUTES
    from avc_w8_raw import SITES_RAW
    from check_w8_raw import BASE, BUILDS, COMPANION, PIN, TRACE, validate, validate_companion
finally:
    sys.path.pop(0)


class RawAdmissionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = json.loads(TRACE.read_text())

    def test_build_and_scope(self):
        self.assertEqual(self.cases.keys(), {'C1.62', 'C1.70'})
        for build, case in self.cases.items():
            validate(case)
            for record in (case, case['display']):
                self.assertEqual(record['build'], build)
                self.assertEqual(record['load_base'], hex(BASE))
                self.assertEqual(record['sha256'], BUILDS[build][0])
            self.assertEqual(case['model']['pin'], PIN)
            self.assertEqual(case['run'], 'PASS')
            self.assertEqual((case['productive_graph'], case['second_clip'], case['bit10']),
                             ('BLOCKED', 'BLOCKED', 'OPEN'))
            self.assertIsNone(case['bench']['image_generation'])
            row = case['main']
            self.assertEqual(row['command']['selector'], hex(SITES_RAW[build].selector))
            self.assertEqual(row['command']['wait_error'], 1)
            self.assertEqual(row['controller']['aux']['command'], 4)

    def test_same_frame_not_just_any_ready_record(self):
        for case in self.cases.values():
            bad = deepcopy(case)
            row = bad['main']
            member, = [e for e in row['events'] if e[0] == 'member']
            member[3] = row['issues'][1]['identity'][0]
            with self.assertRaises(AssertionError):
                validate(bad)
            row['events'].remove(member)
            with self.assertRaises(AssertionError):
                validate(bad)

    def test_wake_not_publication_and_not_image_completion(self):
        for case in self.cases.values():
            for section, key, value in (('awake', 'state', 2),
                                        ('after_blx', 'records', [1, 1]),
                                        ('done', 'slot', case['main']['setup']['identity'][0])):
                bad = deepcopy(case)
                obj = bad['main']['source'][section]
                (obj[0] if section == 'awake' else obj)[key] = value
                with self.assertRaises(AssertionError):
                    validate(bad)
            bad = deepcopy(case)
            bad['main']['controller']['lane_after']['state'] = 1
            with self.assertRaises(AssertionError):
                validate(bad)

    def test_aliased_raw_is_not_a_fifth_allocation(self):
        for case in self.cases.values():
            row = case['main']
            issues = row['issues']
            self.assertEqual(len({i['identity'][0] for i in issues}), 7)
            self.assertEqual([i['index'] for i in issues], [0, 1, 2, 3, 0, 1, 2])
            self.assertEqual(len({i['record'] for i in issues}), 4)
            self.assertEqual([i['held'] for i in issues],
                             [issues[0]['identity'][0]]*3 + [0] + [issues[4]['identity'][0]]*3)
            for field in ('base', 'record', 'descriptor'):
                bad = deepcopy(case)
                bad['main']['issues'][4][field] = issues[1][field]
                with self.assertRaises(AssertionError):
                    validate(bad)

    def test_retry_limit_not_raw_readiness(self):
        for case in self.cases.values():
            row, short = case['main'], case['controls']['3']
            self.assertEqual(short['repeated'], row['events'][short['shared_events']:][:2])
            self.assertEqual(short['events'][0][1:], row['lane']['notify'][:3])
            self.assertEqual(len(short['controller']['remaining']), 3)
            self.assertEqual(short['controller']['shift'], '0xffffffff')
            self.assertFalse(short['end']['iip_writes'])
            bad = deepcopy(case)
            bad['controls']['3']['iterations'] -= 1
            with self.assertRaises(AssertionError):
                validate(bad)

    def test_auxiliary_pool_is_not_raw_or_w8(self):
        for case in self.cases.values():
            row = case['main']
            guard = row['controller']['builder']['guard']
            self.assertNotIn(guard['header'], (row['setup']['raw'], row['issues'][0]['companion'][0]))
            self.assertFalse(set(guard['available']) & set(guard['raw'] + row['end']['pool'][0]))
            bad = deepcopy(case)
            bad['main']['controller']['builder']['guard']['pending'] = guard['raw']
            with self.assertRaises(AssertionError):
                validate(bad)

    def test_empty_display_turn_rotates_but_has_no_new_sample(self):
        for build, case in self.cases.items():
            display = case['display']
            base = ROUTES[build].root
            slots = [hex(base+0xf8+0x88*i) for i in range(4)]
            self.assertEqual(display['root'], hex(base))
            self.assertEqual(display['empty'], [0, 0, 0])
            self.assertEqual(display['slots'], slots)
            self.assertEqual(display['holds'][-1], slots[:0:-1])
            self.assertEqual(display['after_retire'], [slots[3], slots[2], 0])
            self.assertEqual(display['without_new_packet'], [0, slots[3], slots[2]])
            self.assertEqual([e[0] for e in display['events']],
                             ['0x430f0005']*3 + ['0x430f0009', '0x430f0005', '0x430f0009'])
            self.assertEqual(len(display['display']), 4)


class PreparedCompanionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = json.loads(COMPANION.read_text())

    def falsify(self, *changes):
        for build, case in self.cases.items():
            for path, replacement in changes:
                with self.subTest(build=build, path=path):
                    bad = deepcopy(case)
                    obj = bad
                    for key in path[:-1]:
                        obj = obj[key]
                    obj[path[-1]] = replacement
                    with self.assertRaises(AssertionError):
                        validate_companion(bad)

    def test_build_and_input_contract(self):
        self.assertEqual(self.cases.keys(), {'C1.62', 'C1.70'})
        for build, case in self.cases.items():
            self.assertEqual(case['build'], build)
            self.assertEqual(case['sha256'], BUILDS[build][0])
            self.assertEqual(case['load_base'], hex(BASE))
            self.assertEqual(case['model']['pin'], PIN)
            validate_companion(case)

    def test_staged_not_published_or_consumed(self):
        self.falsify(
            (('delay', 'before', 'queues', 'pending'), []),
            (('delay', 'after', 'queues', 'pending', 3), 0),
            (('early', 'result'), 1),
            (('early', 'predicate', -1, 'regs', 0), 4),
            (('omit', 'ctrl', 'builder', 'result'), 1),
            (('profile2', 'selection', 'registry1f'), '0xf0fca800'),
            (('normal', 'ctrl', 'builder', 'copies_checked'), 4))

    def test_threshold_and_assignment_are_per_frame(self):
        self.falsify(
            (('normal', 'control', 1, 'threshold'), 7),
            (('normal', 'gate', 10, 3), 0),
            (('defer', 'f13', 'route'), 0),
            (('defer', 'f13', 'w8'), '0x31430d70'),
            (('normal', 'assignments', 4, 'identity', 0), 0),
            (('normal', 'assignments', 4, 'w8'), 0),
            (('normal', 'assignments', 8, 'ac'), 0))

    def test_rotation_does_not_release_a_live_reference(self):
        self.falsify(
            (('normal', 'assignments', 8, 'prior'), []),
            (('normal', 'final', 'frames', 11, 5), 0),
            (('normal', 'assignments', 8, 'planes', 0), 0),
            (('isolated', 'remaining', 0, 4), 0),
            (('bench', 'generation'), 2))

    def test_controller_replies_belong_to_the_configured_jobs(self):
        self.falsify(
            (('normal', 'messages', 1, 'header', 4), 0),
            (('normal', 'messages', 3, 'job'), 0),
            (('normal', 'control', 1, 'lane', 'bits'), 0),
            (('normal', 'graph', 'turns', -1, 'graph'), 0))

    def test_command_is_not_a_completed_image(self):
        self.falsify(
            (('normal', 'graph', 'writes', -1, 3), 0),
            (('normal', 'graph', 'state', 'bits'), 1),
            (('normal', 'final', 'frames', 11, 3), 1),
            (('image_completion',), 'PASS'),
            (('avc_submit',), 'PASS'))
