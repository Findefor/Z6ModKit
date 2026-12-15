"""Falsify the public lane 3 evidence without loading private masters or device code."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
try:
    from check_w8_lane import PORT, TRACE, validate
finally:
    sys.path.pop(0)


class LaneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = json.loads(TRACE.read_text())
        cls.before = json.loads(PORT.read_text())

    def falsify(self, edit):
        for build, case in self.cases.items():
            copy = deepcopy(case)
            edit(copy)
            with self.subTest(build=build), self.assertRaises(AssertionError):
                validate(copy)

    def test_existing_request_and_registration(self):
        self.assertEqual(set(self.cases), {'C1.62', 'C1.70'})
        for build, c in self.cases.items():
            validate(c)
            old = self.before[build]
            self.assertEqual(c['build'], build)
            self.assertEqual(c['wait'], next(x for x in old['cases']['normal']['steps']
                                             if x['stage'] == 'other_wait'))
            self.assertEqual(c['binding'], old['binding']['hits'])
            self.assertEqual(c['counter'][:1], old['binding']['counter_writes'])
            self.assertEqual(c['timeout']['graph']['heap_calls'], old['graph']['heap_calls'])

    def test_start_replies_are_not_image_reports(self):
        self.falsify(lambda c: c['workers'][0].update(state=2))
        self.falsify(lambda c: c['setup']['jobs'][0].update(packet=c['setup']['jobs'][1]['packet']))
        self.falsify(lambda c: c['replies'][0].__setitem__(0, c['irqs'][1]['path'][8][0]))
        self.falsify(lambda c: c['irqs'][0].update(services=c['irqs'][2]['services']))

    def test_mask_bit_and_counter_are_distinct(self):
        self.falsify(lambda c: c['setup']['masks'].__setitem__(0, 0x40))
        self.falsify(lambda c: c['filter']['irq'].update(count=0))
        self.falsify(lambda c: c['counter'][1].__setitem__(1, 1))
        self.falsify(lambda c: c['irqs'][1]['path'][8].__setitem__(2, 4))
        self.falsify(lambda c: c['irqs'][2]['decisions'].pop())
        self.falsify(lambda c: c['irqs'][2]['services'].pop(0))

    def test_irq_level_is_not_delivery_or_wait_output(self):
        self.falsify(lambda c: c['timeline'][-2]['state'].update(state=1))
        self.falsify(lambda c: c['timeline'][-1].update(ticks=c['timeout']['expiry']['ticks']))
        self.falsify(lambda c: c['success']['resume'][1].update(pattern=0x1000000))
        self.falsify(lambda c: c['timeout']['expiry'].update(pattern=0x63800000))
        self.falsify(lambda c: c['success']['writes'].pop())

    def test_real_read_windows_and_unchanged_poison(self):
        self.falsify(lambda c: c['live'][0].update(reads=0))
        self.falsify(lambda c: c['live'][1].update(selected=c['live'][0]['selected']))
        self.falsify(lambda c: c['live'][0]['destinations'][0]['sha256'].reverse())
        self.falsify(lambda c: c['no_stream']['second'].update(sha256=c['live'][1]['sha256']))
        self.falsify(lambda c: c['no_stream']['second_irq'].update(status=[0, 0, 0]))
        self.falsify(lambda c: c['no_develop']['outputs'][0].update(generation=1))
        self.falsify(lambda c: c['no_develop']['outputs'][1].update(sha256=c['live'][1]['sha256']))
        self.falsify(lambda c: c['live'][1]['outputs'][4].__setitem__(2, 0))

    def test_two_different_late_signals(self):
        self.falsify(lambda c: c['payloads'][1].update(sha256=c['payloads'][0]['sha256']))
        self.falsify(lambda c: c['f13']['live'].update(state=1))
        self.falsify(lambda c: c['f13']['late'].update(output=0x81000000))
        self.falsify(lambda c: c['f13']['late_delivery'].update(ticks=104))
        self.falsify(lambda c: c['ack_only']['prior']['timer'].update(ack_only=False))
        self.falsify(lambda c: c['ack_only']['held']['last']['state'].update(state=1))

    def test_terminal_is_not_last_use_or_submit(self):
        self.falsify(lambda c: c['success']['changes'][0].update(w8=0))
        self.falsify(lambda c: c['success']['later_alias'].update(ac=0))
        self.falsify(lambda c: c['success']['frame_flags'][-1].__setitem__(5, 1))
        self.falsify(lambda c: c['success']['route'][-2].__setitem__(2, 1))
        self.falsify(lambda c: c['timeout']['graph']['heap_calls'].pop())
        self.falsify(lambda c: c.update(avc_submit='PASS'))
        self.falsify(lambda c: c.update(last_use='PASS'))
