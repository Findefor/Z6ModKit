"""Public falsification tests for the connected F12 recording guest."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
try:
    from check_w8_frame import TRACE, validate
finally:
    sys.path.pop(0)


class FrameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = json.loads(TRACE.read_text())

    def falsify(self, *changes):
        for build, case in self.cases.items():
            for change in changes:
                with self.subTest(build=build, edit=change):
                    item = deepcopy(case)
                    change(item['stream'], item['controls'])
                    with self.assertRaises(AssertionError):
                        validate(item)

    def test_trace(self):
        self.assertEqual(set(self.cases), {'C1.62', 'C1.70'})
        for case in self.cases.values():
            validate(case)

    def test_actual_writer_not_just_values(self):
        self.falsify(lambda c, k: c['stores'][46].__setitem__(0, c['stores'][44][0]),
                     lambda c, k: c['cadence'][4].__setitem__(3, 1),
                     lambda c, k: c['fields'][11].__setitem__(9, 12),
                     lambda c, k: k['hold_start']['submissions'][0].update(accepted=1))

    def test_reuse_is_not_freshness(self):
        self.falsify(lambda c, k: c['submissions'][0].update(bytes=c['pictures'][1]['crop']),
                     lambda c, k: c['pictures'][4].update(w8=c['pictures'][0]['w8']),
                     lambda c, k: k['cached']['pictures'][4].update(matches_scene=True),
                     lambda c, k: k['no_develop']['pictures'][0].update(matches_scene=True))

    def test_late_f13_does_not_restore_f12(self):
        self.falsify(lambda c, k: k['late']['submissions'][0].update(accepted=1),
                     lambda c, k: k['late']['submissions'][1].update(row=0),
                     lambda c, k: k['late']['image_irqs'][2].__setitem__(0, 'second'))

    def test_slot_map_and_idr_content(self):
        self.falsify(lambda c, k: c['submissions'][5]['indexed'].reverse(),
                     lambda c, k: c['codec']['results'][0]['result']['dma'][0].update(address=0),
                     lambda c, k: k['first_b']['codec']['results'][0]['result'].update(
                         decoded=c['pictures'][0]['crop']),
                     lambda c, k: c['codec']['results'][1]['result'].update(reads=[1]))

    def test_end_flush_not_full_gop(self):
        self.falsify(lambda c, k: c['codec']['results'][-1]['compare'].__setitem__(2, 6),
                     lambda c, k: c['codec']['transfer'][2]['spans'][0].__setitem__(1, 0),
                     lambda c, k: next(r for r in c['codec']['transfer']
                                       if r['event'] == 'sample result').update(result=3))

    def test_owner_enqueue_is_not_dispatch(self):
        self.falsify(lambda c, k: c['codec']['end']['continuation']['owner'][-1][1].clear(),
                     lambda c, k: c['codec']['end']['continuation']['owner'][2].__setitem__(2, 0x0416001b),
                     lambda c, k: k['unbound']['codec']['end']['continuation']['owner'][-1][1].append(3))

    def test_ack_is_not_close_or_last_owner(self):
        self.falsify(lambda c, k: c['codec']['end']['continuation']['posts'].append(4),
                     lambda c, k: c['codec']['end']['continuation']['route'][1].__setitem__(3, 1),
                     lambda c, k: c['final'][0].update(owner=0),
                     lambda c, k: c['codec'].update(file_size=1))
