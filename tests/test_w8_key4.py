"""Public trace controls; require no local master or recording hardware."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
try:
    from check_w8_key4 import TRACE, validate
finally:
    sys.path.pop(0)


class Key4Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = json.loads(TRACE.read_text())

    def falsify(self, *changes):
        for build, reference in self.records.items():
            for mutate in changes:
                with self.subTest(build=build, edit=mutate):
                    record = deepcopy(reference)
                    mutate(record)
                    with self.assertRaises((AssertionError, KeyError)):
                        validate(record)

    def test_scoped_replays(self):
        self.assertEqual(self.records.keys(), {'C1.70', 'C1.62'})
        for build, reference in self.records.items():
            self.assertEqual(reference['build'], build)
            validate(reference)
        self.assertEqual(len(self.records['C1.70']['rules']), 17)
        self.assertEqual(len(self.records['C1.62']['rules']), 8)

    def test_main_import_is_not_mirror(self):
        self.falsify(lambda r: r['boot']['lists'][0].__setitem__(1, 0x16),
                     lambda r: r['controls']['reset_persistent']['values'].__setitem__(1, 0),
                     lambda r: r['controls']['check_group16']['values'].__setitem__(1, 0),
                     lambda r: r['mirror']['observations'][0]['cells'].__setitem__(0, 0x1234),
                     lambda r: r['mirror']['observations'][0]['stores'][0].__setitem__(2, 4))

    def test_reject_conflated_rule_and_snapshot(self):
        self.falsify(lambda r: r['rules']['override_one'][0].__setitem__(1, 0),
                     lambda r: r['rules']['latched_zero'][0].__setitem__(1, 1),
                     lambda r: r['rules']['bit_7'][0].__setitem__(1, 1),
                     lambda r: r['snapshot']['not_ready'].update(eligible=1),
                     lambda r: r['snapshot']['wrong_enum'].update(eligible=1),
                     lambda r: r['snapshot']['notify_key4'].update(snapshot=1),
                     lambda r: r['snapshot']['notify_168c'].update(update=[]))

    def test_batch_needs_a_changed_live_word_and_matching_queue_item(self):
        self.falsify(lambda r: r['batch']['on'].update(writes=[]),
                     lambda r: r['batch']['on']['queue'][0].update(requested=[4, 0]),
                     lambda r: r['batch']['on']['after'].__setitem__(1, 1),
                     lambda r: r['batch']['unchanged'].update(queue=[[4, 1]]),
                     lambda r: r['batch']['off'].update(scalar=[4]),
                     lambda r: r['batch']['other_key'].update(typed=[[0, 0]]))

    def test_append_readback_and_full_packet_control(self):
        self.falsify(lambda r: r['batch']['on'].update(queue=r['batch']['full']['queue']),
                     lambda r: r['batch']['on']['queue'][0].update(count_after=0),
                     lambda r: r['batch']['on']['queue'][0].update(pair_after=[4, 0]),
                     lambda r: r['batch']['off']['queue'][0]['stores'].pop(1),
                     lambda r: r['batch']['full']['queue'][0].update(count_after=513),
                     lambda r: r['batch']['full']['queue'][0].update(pair_after=[4, 1]))

    def test_key3_batch_expansion_uses_native_defaults_and_boolean_key4(self):
        def trial(reference, case):
            return reference['key3']['cases'][case]

        self.falsify(
            lambda r: trial(r, 'on')['dispatch'][0].update(keys=[3, 4], values=[1, 1]),
            lambda r: trial(r, 'on').update(getter_values=[0x1234, 0x5678]),
            lambda r: trial(r, 'on').update(flag=1),
            lambda r: trial(r, 'on')['queue'][3].update(count_after=3),
            lambda r: trial(r, 'nonboolean')['after'].__setitem__(0, 2),
            lambda r: trial(r, 'nonboolean')['dispatch'][1]['values'].__setitem__(-1, 2),
            lambda r: trial(r, 'zero')['after'].__setitem__(3, 0),
            lambda r: trial(r, 'off')['dispatch'][1]['keys'].remove(4))
