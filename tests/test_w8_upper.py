"""Public checks for the two different starting states of the upper replay."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
try:
    from check_w8_upper import COLD, TRACE, WARM, expand, validate
finally:
    sys.path.pop(0)


class UpperTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = json.loads(TRACE.read_text())

    def falsify(self, *changes):
        for build, record in self.records.items():
            for change in changes:
                with self.subTest(build=build, edit=change):
                    item = deepcopy(record)
                    change(item['cold'], item['stream'], item['controls'])
                    with self.assertRaises(AssertionError):
                        validate(item)

    def test_trace_and_control_families(self):
        self.assertEqual(set(self.records), {'C1.62', 'C1.70'})
        for record in self.records.values():
            validate(record)
            cases = expand(record)
            self.assertEqual(set(cases), set(COLD + WARM))
            for key in COLD:
                self.assertNotIn('decode', cases[key])
            for key in ('media', 'late', 'no_develop'):
                self.assertNotIn('end', cases[key])

    def test_default_copy_cache_and_publication_are_separate(self):
        self.falsify(lambda c, w, k: c['defaults'][1].__setitem__(3, 1),
                     lambda c, w, k: c['batch'][-1].__setitem__(3, 0),
                     lambda c, w, k: c['path'][-1][-1].pop(),
                     lambda c, w, k: k['no_cache']['replace'].pop('batch'),
                     lambda c, w, k: k['omit']['replace'].pop('snapshot'))

    def test_both_admission_bits(self):
        self.falsify(lambda c, w, k: c['flags'][0].__setitem__(-1, 1),
                     lambda c, w, k: c['decisions'][3].__setitem__(2, 1),
                     lambda c, w, k: c['decisions'][6].__setitem__(-1, 1),
                     lambda c, w, k: k['latch']['replace'].pop('inputs'),
                     lambda c, w, k: k['media']['replace']['blocked'].__setitem__(2, 0),
                     lambda c, w, k: k['no_storage']['replace'].update(query=k['storage']['replace']['query']))

    def test_notification_does_not_prove_acceptance(self):
        self.falsify(lambda c, w, k: c['submissions'][0].update(accepted=1),
                     lambda c, w, k: c['guards'][0].__setitem__(-1, 1),
                     lambda c, w, k: c.update(checkpoint=w['checkpoint']),
                     lambda c, w, k: c.update(decode=w['decode']))

    def test_pixel_identity_at_guard_and_after_decode(self):
        self.falsify(lambda c, w, k: c['at_submit'][0].__setitem__(-1, c['at_submit'][1][-1]),
                     lambda c, w, k: w['decode'].update(unique=6),
                     lambda c, w, k: k['first_b']['replace'].pop('decode'),
                     lambda c, w, k: k['late']['replace'].pop('at_submit'),
                     lambda c, w, k: k['no_develop']['replace'].pop('submissions'))

    def test_fifo_order_and_real_descriptor(self):
        self.falsify(lambda c, w, k: c['phase'][0].__setitem__(-1, 1),
                     lambda c, w, k: c['immediate'].update(fifo=w['end']['before']),
                     lambda c, w, k: w['ui'][-1].__setitem__(-1, 1),
                     lambda c, w, k: w['pins'][-1].__setitem__(3, 0),
                     lambda c, w, k: k['no_gpio']['replace']['end']['remaining'].clear())

    def test_no_invented_release_or_close(self):
        self.falsify(lambda c, w, k: c['owners'][-1].__setitem__(-1, 0),
                     lambda c, w, k: w['end']['io'].append({'event': 'close'}),
                     lambda c, w, k: c['terminal'][0].update(owner=0),
                     lambda c, w, k: w['end']['backlog'].pop())
