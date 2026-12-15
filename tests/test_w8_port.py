"""Falsify the public two-build IPCU record. No ROM or QEMU checkout required."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
try:
    from check_w8_port import COMPANION, TRACE, one, validate
    from w8_ipcu_model import library
finally:
    sys.path.pop(0)


class PortTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = json.loads(TRACE.read_text())
        cls.before = json.loads(COMPANION.read_text())

    def falsify(self, edit):
        for build, case in self.cases.items():
            copy = deepcopy(case)
            edit(copy)
            with self.subTest(build=build), self.assertRaises(AssertionError):
                validate(copy)

    def test_build_and_prior_wait(self):
        self.assertEqual(set(self.cases), {'C1.62', 'C1.70'})
        for build, case in self.cases.items():
            validate(case)
            self.assertEqual(case['build'], build)
            before = self.before[build]['normal']
            self.assertEqual(case['first'], {k: v for k, v in before['graph'].items() if k != 'turns'})
            self.assertEqual([o['ac'] for o in case['initial']['objects']],
                             [row['descriptor'] for row in before['assignments'][4:]])
            self.assertEqual(case['model']['patches'], self.before[build]['model']['patches'])

    def test_two_independent_irqs(self):
        self.falsify(lambda c: c['cases']['normal']['edges'][0].update(intid=228))
        self.falsify(lambda c: c['cases']['normal']['edges'][1]['words'].__setitem__(1, 1))
        self.falsify(lambda c: one(c['cases']['normal'], 'reply_wait')['wait'].update(handle=0x1000036))
        self.falsify(lambda c: c['cases']['early']['services'].reverse())
        self.falsify(lambda c: c['cases']['normal']['effects'].pop(4))

    def test_old_reply_requires_dispatch_not_just_level(self):
        self.falsify(lambda c: one(c['cases']['late'], 'rx12').update(ns=100000))
        self.falsify(lambda c: one(c['cases']['late'], 'next_send').update(owner=1))
        self.falsify(lambda c: one(c['cases']['held'], 'next_blocked')['state'].update(state=1))
        self.falsify(lambda c: one(c['cases']['prior'], 'next_send').update(bits=[0, 0]))
        self.falsify(lambda c: one(c['cases']['ack'], 'reply_wait').update(irq=[0, 1]))

    def test_expiry_is_not_a_completed_image(self):
        self.falsify(lambda c: one(c['cases']['normal'], 'check_sign').update(pattern=0))
        self.falsify(lambda c: c['graph']['changes'][0][1].update(owner=0))
        self.falsify(lambda c: c['graph']['heap_calls'].pop())
        self.falsify(lambda c: c['initial']['refs'][4].update(ac=0))
        self.falsify(lambda c: c['binding']['hits'].append(['callback', 1]))
        self.falsify(lambda c: c.update(pixels='PASS'))

    def test_pinned_input_and_signed_table(self):
        with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
            with library(TRACE):
                self.fail('unexpected compilation of unpinned input')
        self.falsify(lambda c: c['table_controls']['outside'].update(rows_sha256='wrong'))
        self.falsify(lambda c: c['table_controls']['inside']['changed'].pop())
        self.falsify(lambda c: c['payload']['program'].update(transfer_seen=True))
