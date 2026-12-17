from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1]/'scripts'), *sys.path]):
    import check_avc_observer as check
    from run_avc_observer import observers


class ClockTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(check.TRACE.read_text())

    def test_registered_witnesses(self):
        check.validate(self.data)
        self.assertEqual(check.period(30736853, 6127), 40002222)
        self.assertEqual(check.period(30736853, 2555)-check.period(30736853, 2553), 13056)

    def test_isolate_status_watch_and_no_value_probes(self):
        for build, address in (('C1.70', 0xc181c9c4), ('C1.62', 0xc181c764)):
            def sites(arm):
                return observers(arm, build)[0]
            self.assertEqual(sites('A'), {})
            self.assertEqual(sites('status'), {'status_write': address})
            self.assertEqual(sites('B'), sites('Bpc'))
            self.assertEqual(sites('B0'), {**sites('Bpc'), **sites('status')})
            self.assertEqual(sites('D'), {**sites('C'), **sites('watch')})
            self.assertIs(observers('A', build)[1], observers('D', build)[1])
            self.assertIsNot(observers('B', build)[1], observers('B0', build)[1])
            for bad in ('missing', 'slot,slot'):
                with self.assertRaises(ValueError):
                    observers(bad, build)

    def test_reject_dropped_or_out_of_order_record(self):
        self.assertEqual(check.delta({k: [[1], [2]] for k in check.FIELDS},
                                     {k: [[1]] for k in check.FIELDS})['stop'], [1, [2]])
        with self.assertRaises(AssertionError):
            check.clocks(['TP 45 sync 0 0 0'])

    def test_false_freshness_or_ending(self):
        for key, path, value in [
            ('A', ('timing', 'ending'), 0), ('A', ('timing', 'due'), 26434716768),
            ('C', ('timing', 'last'), 0), ('C', ('bus', 'fe'), 2),
            ('B', ('reads', 0, 'zero'), False), ('B', ('reads', 0, 'following'), [13, 1, False]),
            ('Bpc', ('reads', 0, 'iip'), 12), ('A62', ('reads', 0, 'code'), 4),
            ('C62', ('reads', 0, 'previous'), [11, 3497480, True]),
            ('D', ('clocks',), 'a'*64), ('B0', ('traffic',), 'b'*64)]:
            data = deepcopy(self.data)
            obj = data['runs'][key]
            for part in path[:-1]:
                obj = obj[part]
            obj[path[-1]] = value
            with self.subTest(key=key, path=path), self.assertRaises(AssertionError):
                check.validate(data)

    def test_sham_tags_and_first_difference(self):
        for key in ('status', 'status62'):
            self.assertEqual(check.check_events(key, [['status_write']]*2), [2, 0, 0])
            for bad in ([], [['changed']]*2, [['status_write', 0]]):
                with self.assertRaises(AssertionError):
                    check.check_events(key, bad)
        for k, value in (('events', 0), ('debug', 2), ('watches', [0, 2, 0])):
            data = deepcopy(self.data)
            data['runs']['status'][k] = value
            with self.assertRaises(AssertionError):
                check.validate(data)
        self.data['first']['Bpc vs B0']['tg'] = None
        with self.assertRaises(AssertionError):
            check.validate(self.data)

    def test_seed_drift_and_late_enable(self):
        data = deepcopy(self.data)
        data['initial']['C1.62']['sha256']['../scene.bin'] = 'f'*64
        with self.assertRaises(AssertionError):
            check.validate(data)
        data = deepcopy(self.data)
        r = data['activation']['Bpc'][2]
        r[1] = r[2]+1
        with self.assertRaises(AssertionError):
            check.validate(data)

    def test_replay_checks_each_control_independently(self):
        mutate = False

        def read(name):
            key = name[1:] if name.startswith(('T', 'E')) else name
            build = 'C1.62' if key.endswith('62') else 'C1.70'
            obs = deepcopy(self.data['runs'][key])
            tag = name[0] if name.startswith(('T', 'E')) else 'base'
            if tag == 'E':
                obs['activation'] = self.data['activation'][key]
            if mutate and name == 'EA':
                obs['media'] = '0'*64
            return self.data['initial'][build], tag, obs, {k: [] for k in check.FIELDS}

        check.collect(read)
        mutate = True
        with self.assertRaises(AssertionError):
            check.collect(read)
