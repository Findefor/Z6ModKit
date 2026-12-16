"""A row, a refused attempt, a return and a transfer are separate witnesses."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import check_safety_post_roll as post


class PostRoll(unittest.TestCase):
    def test_reference(self):
        post.validate(json.loads(post.TRACE.read_text()))

    def test_same_return_distinct_output(self):
        valid = 'RS out 30391211744 1 37 0 4 0 eca73a00 ecbe8e00 884736 0'.split()
        empty = 'RS out 30471216192 1 39 0 4 0 0 0 0 0'.split()
        t = (30471216192, 39, 0xc2d2db80)
        note = (1024, t[2], '30.471')
        self.assertEqual(post.output(valid, (30391211744, 37, 0xeca73a00), None), 884736)
        self.assertEqual(post.output(empty, t, note), 0)
        for i in range(2, 12):
            altered = empty.copy()
            altered[i] = str(int(altered[i])+1)
            with self.subTest(field=i), self.assertRaises(AssertionError):
                post.output(altered, t, note)
        for witness in (None, (1024, t[2]+1, '30.471'), (1024, t[2], '30.472')):
            with self.assertRaises(AssertionError):
                post.output(empty, t, witness)

    def test_wrong_window_or_missing_attempt(self):
        ref = json.loads(post.TRACE.read_text())
        for field, value in [('refused', []), ('completed', [39]), ('last_nal_ns', 30471216192),
                             ('turns', 126), ('programmed', [])]:
            altered = deepcopy(ref)
            altered['mixed'][field] = value
            with self.subTest(field=field), self.assertRaises(AssertionError):
                post.validate(altered)
        for name in ('good', 'base162', 'check162'):
            altered = deepcopy(ref)
            altered[name]['refused'] = ref['mixed']['refused']
            with self.assertRaises(AssertionError):
                post.validate(altered)

    def test_reject_unbound_warning_and_false_credit(self):
        text = """RS nal 1000000 50 0 digest
PX 2 raw 66
RS set 2000001 2210 4 c2d2db80
RS take 30471216192 1 1 0 0 0 c2d2db80 0 0
rows: warning: z6ii: the IIP model writes 1024 bytes at 0xc2d2db80 at 30.471 s, inside the RTOS's own memory (range): refused (first)
RS out 30471216192 1 1 0 4 0 0 0 0 0
VTIME-AT 10
VTIME-AT 34
VTIME-END"""
        self.assertEqual(post.analyze(text)['refused'], [[1, 1024, 0, 0, 0, 0, 0]])
        before, tail = text.split('VTIME-AT 10')
        with self.assertRaises(AssertionError):
            post.analyze('VTIME-AT 10'+tail+'\n'+before)
        for original, wrong in [('2210', '2250'), ('0xc2d2db80', '0xc2d2db00'),
                                ('RS out', 'RS take'), (' 1 1 0 4 0', ' 0 1 0 4 0'),
                                ('raw 66', 'raw 66\nTraceback')]:
            with self.subTest(original=original), self.assertRaises((AssertionError, KeyError)):
                post.analyze(text.replace(original, wrong))

    def test_unreported_last_turn_must_still_belong_to_guest_interval(self):
        text = """RS nal 1000000 50 0 digest
PX 2 raw 66
RS develop 2000500 0 68 0
PX 2 dev 68
RS set 2000501 2210 4 eca73a00
RS take 33991216064 1 1 0 0 0 eca73a00 0 0
VTIME-AT 10
VTIME-AT 34
VTIME-END"""
        # Same-ms PX truncation cannot erase the preceding finer bound.
        self.assertEqual(post.analyze(text)['turns'], 1)
        self.assertEqual(post.analyze(text.replace('33991216064', '34000000000')),
                         post.analyze(text))
        for token, changed in [('33991216064', '35000000000'), ('33991216064', '34000000001'),
                               ('2000501', '2000499'), ('2000500', '1999999'),
                               ('PX 2 dev', 'PX 1 dev'), ('PX 2 dev', 'PX 34001 dev')]:
            with self.subTest(changed=changed), self.assertRaisesRegex(AssertionError, 'clock'):
                post.analyze(text.replace(token, changed))
