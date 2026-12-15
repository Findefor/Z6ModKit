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
    from check_w8_raw import BASE, BUILDS, PIN, TRACE, validate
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
