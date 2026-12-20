"""Synthetic deletions and substitutions at the native membership boundaries."""

import unittest

from test_nikon_w8_source import log
import check_nikon_w8_lifetime as lifetime
import check_nikon_w8_source as source


BUILD = 'C1.70'
DESCRIPTOR = 0xc2d06920
TURN = dict(w8_set=123, row=0, turn=41, w8=DESCRIPTOR+0x11, wrote=False)
RELEASE = 6
COPY = 12
PUBLICATION = 15


def trace():
    arm = log()
    copy = arm[3].split()
    copy[-2:] = ['c5414780', '1034c0b3']
    return [
        'PB 0 shape 10308a2a 00000000 c2d06920 00000000 edb82c00 c51c1e48 103086dd',
        'RW 0 10308a2a c2d0694c 4',
        'PB 0 in-tail 1034bf6e c235ead0 c2d06920 00000000 00000000 c51c1ea8 102ce429',
        'PB 0 tail 1034bf9c c235ead0 c2d06920 c2cc60dc 00000001 c51c1e98 1034bf83',
        'PB 0 pop 1034c0b2 c235ea90 c2d06920 c2cc600c 00000000 c51c1eb0 1034c0b3',
        'PB 0 frame94 1026454e 00000000 c2d06920 00000000 c2d25340 c51c1ed8 102ce4fd',
        'PB 1 free 1034c23e 00000000 c2d06920 00000000 00000000 c5321f38 10266ee1',
        *arm[:3],
        'PB 1 drop 1034c05c c235ead0 00000000 c2cc60dc 00000003 c5414760 1034c059',
        'PB 1 pop 1034c0b2 c235ead0 c2d06920 c2cc60dc 00000000 c5414770 1034c0b3',
        ' '.join(copy),
        *arm[4:],
    ]


def check(lines):
    row = source.publication(lines, BUILD, TURN, require_allocator=True)
    return lifetime.lifetime(lines, lifetime.events(lines, BUILD), BUILD, row)


class LifetimeTest(unittest.TestCase):
    def test_exact_episode_and_publication(self):
        result = check(trace())
        self.assertEqual(result['node'], 0xc2cc60dc)
        self.assertEqual(result['frame'], 0xc2d25340)
        self.assertEqual(result['release_call']['cpu'], 1)
        self.assertEqual(result['frame_pop']['header'], 0xc235ea90)
        self.assertEqual(result['publication_index'], PUBLICATION)

    def test_each_boundary_is_required(self):
        lines = trace()
        for index, event in enumerate(lines):
            with self.subTest(event=event), self.assertRaises((ValueError, KeyError)):
                check(lines[:index] + lines[index+1:])
        for stop in (5, RELEASE, 9, COPY, PUBLICATION):
            with self.subTest(stop=stop), self.assertRaises(ValueError):
                check(lines[:stop])

    def test_mismatched_caller_node_cpu_and_stack(self):
        lines = trace()
        for index, old, bad in (
                (2, '102ce429', '102ce41b'), (3, 'c2cc60dc', 'c2cc60e8'),
                (5, '1026454e', '10264412'), (RELEASE, '10266ee1', '10235d6f'),
                (RELEASE, 'c2d06920', 'c2d06928'), (COPY-2, 'PB 1', 'PB 0'),
                (COPY-1, 'c5414770', 'c5414774'), (COPY, '1034c0b3', '1034c0b1')):
            with self.subTest(index=index), self.assertRaises(ValueError):
                check(lines[:index] + [lines[index].replace(old, bad)] + lines[index+1:])

    def test_retention_rejects_reuse_and_interrupted_trace(self):
        lines = trace()
        for event in (lines[3].replace('c235ead0', 'c235ea50'), lines[COPY-2],
                      'PB error register', 'PB 1 drop'):
            with self.subTest(event=event), self.assertRaises(ValueError):
                check(lines[:RELEASE+1] + [event] + lines[RELEASE+1:])
        with self.assertRaisesRegex(ValueError, 'release call'):
            check(lines[:RELEASE] + lines[RELEASE+1:RELEASE+3] +
                  [lines[RELEASE]] + lines[RELEASE+3:])

    def test_exact_shape_word_and_frame_call_chain(self):
        lines = trace()
        for index, old, bad, error in (
                (0, 'edb82c00', 'badabc00', 'matching image field store'),
                (0, 'c51c1e48', 'dead6100', 'matching image field store'),
                (4, 'c235ea90', 'c235ea50', 'matching pool'),
                (4, 'c2d06920', 'c2d06928', 'matching pool'),
                (4, 'c51c1eb0', 'c51c1eb4', 'matching pool'),
                (4, 'PB 0', 'PB 1', 'matching pool'),
                (5, 'c51c1ed8', 'dead6100', 'different enrollment stack')):
            with self.subTest(index=index, old=old), self.assertRaisesRegex(ValueError, error):
                check(lines[:index] + [lines[index].replace(old, bad)] + lines[index+1:])
        with self.assertRaisesRegex(ValueError, 'matching pool'):
            check(lines[:5] + ['unrelated event'] + lines[5:])

    def test_later_equal_copy_cannot_replace_the_consumed_copy(self):
        lines = trace()
        with self.assertRaisesRegex(ValueError, 'no unique copy'):
            check(lines[:COPY+1] + [lines[COPY]] + lines[COPY+1:])
        # After the shadow consumed the valid copy, this second dispatch is unused.
        self.assertEqual(check(lines[:PUBLICATION] + [lines[COPY]] +
                               lines[PUBLICATION:])['copy_index'], COPY)
