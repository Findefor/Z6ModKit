"""Public checks for the paired W6 sink evidence; no extracted master needed."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import check_safety_surface_lifetime as life


class SafetySurfaceLifetimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = json.loads(life.TRACE.read_text())

    def test_paired_builds(self):
        for result in self.records.values():
            life.validate(result)
        # Compare actual shared and separate output writes, geometry and
        # active-plane observations without assuming a shared firmware PC.
        p, q = (self.records[b] for b in ('C1.70', 'C1.62'))
        for kind in ('shared', 'separate'):
            self.assertEqual(p[kind]['output'], q[kind]['output'])
            self.assertEqual(p[kind]['turns'], q[kind]['turns'])
            for a, b in zip(p[kind]['gates'], q[kind]['gates']):
                self.assertEqual(a, dict(b, pc=a['pc']))

    def reject(self, action):
        result = deepcopy(self.records['C1.70'])
        action(result)
        with self.assertRaises((AssertionError, KeyError)):
            life.validate(result)

    def test_reject_changed_writer_or_missing_overlap(self):
        self.reject(lambda j: j['separate']['output'][7].update(write_sha256='0'*64))
        self.reject(lambda j: j['shared']['output'][9]['targets']['22']['w6'].__setitem__(0, None))
        self.reject(lambda j: j['separate']['output'][8]['targets'].pop('22'))
        self.reject(lambda j: j['shared']['turns'][8].__setitem__(8, [1620, 1620, 1020, 0]))
        self.reject(lambda j: j['separate']['turns'][9].__setitem__(12, [22, 0, False]))

    def test_reject_relabelled_snapshot_or_missing_read_boundary(self):
        self.reject(lambda j: j['shared']['gates'][1].update(view=j['separate']['gates'][1]['view']))
        self.reject(lambda j: j['shared']['output'][8]['targets']['21']['cuts'].pop(1))
        self.reject(lambda j: j['separate']['gates'][2]['view'].update(slate=None))
        self.reject(lambda j: j['shared'].update(pixel_cpu_accesses=1))
        self.reject(lambda j: j['separate']['output'][7].update(w8_crop=['0'*64, '0'*64]))

    def test_reject_false_slate_at_intermediate_cuts(self):
        for build, reference in self.records.items():
            for sink, tick, frame, ordinal, false_slate in (
                    ('shared', 11, '22', 5107, None), ('shared', 11, '22', 5108, 11),
                    ('shared', 12, '22', 4261, 11), ('shared', 10, '21', 4261, None),
                    ('separate', 11, '22', 5108, None)):
                with self.subTest(build=build, sink=sink, tick=tick, ordinal=ordinal):
                    result = deepcopy(reference)
                    cuts = result[sink]['output'][tick-3]['targets'][frame]['cuts']
                    shot = dict(cuts)[ordinal]
                    self.assertNotEqual(shot['slate'], false_slate)
                    shot['slate'] = false_slate
                    with self.assertRaises(AssertionError):
                        life.validate(result)

    def test_reject_same_structural_defect_in_both_sinks(self):
        def shorten(j):
            for mode in ('shared', 'separate'):
                j[mode]['output'][7]['targets']['21']['w6'].pop()

        def duplicate(j):
            for mode in ('shared', 'separate'):
                cuts = j[mode]['output'][7]['targets']['21']['cuts']
                cuts.insert(0, deepcopy(cuts[0]))

        def switch_reference(j):
            for mode in ('shared', 'separate'):
                target = j[mode]['output'][8]['targets']['21']
                target['expected'][1] = '0'*64
                for _, shot in target['cuts']:
                    if not shot['different'][1]:
                        shot['sha256'][1] = '0'*64

        for mutation in (shorten, duplicate, switch_reference):
            with self.subTest(mutation=mutation.__name__):
                self.reject(mutation)

    def test_reject_mismatched_hash_on_intact_plane(self):
        def alter(j):
            j['shared']['output'][8]['targets']['22']['cuts'][0][1]['sha256'][1] = '0'*64
        self.reject(alter)

    def test_clipped_foreign_write_and_reversed_order(self):
        # Synthetic last-writer control, no bus or firmware dependencies.
        adr = 0x30000000
        expected = tuple(bytes([40])*n for _, n in life.LAYOUT)
        w3 = [(3, adr, expected[0]), (3, adr+life.C_OFFSET, expected[1])]
        w6 = [(6, adr+len(expected[0])-2, b'\x11'*4),
              (6, adr+life.C_OFFSET-2, b'\x22'*4)]
        record, aliased = life.replay_cuts(adr, expected, expected, w3+w6)
        _, displaced = life.replay_cuts(adr, expected, expected, w3+w6, private=True)
        _, reversed_order = life.replay_cuts(adr, expected, expected, w6+w3)
        self.assertEqual(record['w3'], [1, 2, 2])
        self.assertEqual(record['w6'][0]['touched'], 2)
        self.assertEqual(record['w6'][1]['touched'], 2)
        self.assertEqual(record['cuts'][-1][1]['different'], [2, 2])
        self.assertNotEqual(aliased, expected)
        self.assertEqual(displaced, reversed_order)
        self.assertEqual(displaced, expected)

    def test_readable_slate_can_hide_w6_and_wrong_channel_is_rejected(self):
        adr = 0x30000000
        y = bytearray([40])*life.LAYOUT[0][1]
        for i in range(7):
            y[64*i+16], y[64*i+48] = (220, 32) if 10 & (1 << i) else (32, 220)
        expected = (bytes(y), bytes(life.LAYOUT[1][1]))
        start = adr+life.C_OFFSET
        record, image = life.replay_cuts(adr, expected, expected, [(6, start, b'abcd')])
        self.assertEqual(record['cuts'][-1][1]['slate'], 10)
        self.assertEqual(record['cuts'][-1][1]['different'], [0, 4])
        self.assertEqual(image[1][:4], b'abcd')
        with self.assertRaises(AssertionError):
            life.replay_cuts(adr, expected, expected, [(4, start, b'abcd')])
