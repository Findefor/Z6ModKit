"""Small discriminants for row publication and read/write attribution."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_iip_mix as mix
from check_nikon_lineage import CHANGED, EVENT, STORE


def store(ns, offset, value, *, build='C1.70', r5=None):
    registers = [0]*15
    registers[0] = (offset % 64)//4
    registers[1] = ((offset-0x2200)//64) % 4
    registers[2] = mix.SHADOW_BASE[build]
    registers[4] = registers[2]+64*registers[1]
    registers[3] = 0x20100000+offset
    registers[5] = value if r5 is None else r5
    return [' '.join(['RP', str(ns), f'{offset:x}', f'{value:x}', f'{mix.PUBLISH_PC[build]:x}',
                      *[f'{r:x}' for r in registers]]),
            f'RS set {ns} {offset:x} 4 {value:x}']


class TestIipMix(unittest.TestCase):
    def test_selected_row_not_latest_word(self):
        own, recent = 0xED0EAC00, 0xEDB82C00
        last = 'RS take 6 0 9 0 90000000 0 0 0 ed0eac00'
        lines = [*store(1, 0x2204, 0x90000000), *store(2, 0x2220, own),
                 *store(3, 0x2260, recent), last]
        w = dict(time=6, bus=dict(turn=9, base=f'{own:x}'), pair=['90000000', '901ffe00'])
        out = mix.chosen_row(mix.row_sources(lines), w, 'C1.70')
        self.assertEqual(out['W8']['value'], own)
        self.assertEqual(out['latest_w8']['value'], recent)
        self.assertEqual(out['peers'][1], recent)
        with self.assertRaisesRegex(ValueError, 'programmed words'):
            mix.row_sources([*lines[:-1], last.replace('ed0eac00', 'edb82c00')])
        with self.assertRaisesRegex(ValueError, 'unpaired MMIO'):
            mix.row_sources([*lines[:3], *lines[4:]])
        with self.assertRaisesRegex(ValueError, 'publisher'):
            mix.chosen_row(mix.row_sources([*lines[:2], *store(2, 0x2220, own, r5=recent),
                                           *lines[4:]]), w, 'C1.70')

    def test_shadow_row_requires_actual_source_operands(self):
        lines = [*store(1, 0x2244, 0x90000000), *store(2, 0x2260, 0xed0eac00),
                 'RS take 6 0 2 1 90000000 0 0 0 ed0eac00']
        mix.check_publication(mix.row_sources(lines)[6], 'C1.70')
        for index in (1, 2, 4):
            altered = lines[2].split()
            altered[5+index] = '00000000'
            take = mix.row_sources([*lines[:2], ' '.join(altered), *lines[3:]])[6]
            with self.subTest(register=index), self.assertRaisesRegex(ValueError, 'publisher'):
                mix.check_publication(take, 'C1.70')

    def test_changed_is_not_unknown_or_the_writer_that_changed_it(self):
        base, pitch = 0xD00D6600, 3024
        chroma = base+pitch*1130
        prior = np.array([(1, chroma, 8, STORE+3, 0, 0)], dtype=EVENT)
        reads = np.array([(2, chroma, 4, CHANGED+3, 9, 1),
                          (2, chroma+2, 4, CHANGED+3, 9, 1)], dtype=EVENT)
        out = mix.changed_support(prior, reads, base, pitch)
        self.assertEqual(out['planes'], [dict(unique=0, reads=0), dict(unique=6, reads=8)])
        self.assertEqual(out['last_observed_unique'], [[3, 0, 0, 1, 6]])
        with self.assertRaisesRegex(ValueError, 'prior store'):
            mix.changed_support(prior[:0], reads, base, pitch)

    def test_move_read_offsets_only_and_reject_wrong_pitch_origin(self):
        pitch = 3024
        rows = np.arange(1695)*pitch
        old, ring = 0xED0EAC00, 0xEDB82C00
        reads = np.array([(2, old+offset, 2014, 3, 1, 1) for offset in rows], dtype=EVENT)
        prior = np.array([(1, ring+offset, 2014, STORE+129, 1, 0) for offset in rows], dtype=EVENT)
        counts = mix.substituted_ring(prior, reads, old, ring, 1, pitch)
        self.assertEqual(counts, [1695*2014]+[0]*6)
        adjacent = mix.substituted_ring(prior, reads, old, ring+128, 1, pitch)
        self.assertEqual(adjacent[0], 1695*(2014-128))
        self.assertEqual(adjacent[5], 1695*128)

    def test_completed_rotation_is_distinct_from_a_missing_refresh(self):
        old = dict(time=10, raw_candidate=48, pair=['90000000', '901ffe00'], status='matched_scope',
                   bus=dict(turn=48, base='ef5a6a00'))
        new = dict(time=18, raw_candidate=56, pair=['94000000', '941ffe00'], status='matched_scope',
                   bus=dict(turn=56, base='ef5a6a00'))
        read = dict(writer=0, write_index=1, pair=old['pair'], time=19, age_ns=9,
                    programmed=[(16, 0x90000000), (17, 0x901FFE00)])
        timer = {10: 48, 18: 56}
        out = mix.switch([old, new], read, timer, None, 'C1.62')
        self.assertTrue(out['same_row'])
        self.assertTrue(out['last_tick_wrote'])
        with self.assertRaisesRegex(ValueError, 'eight-row'):
            mix.switch([old, new], read, timer | {19: 57}, None, 'C1.62')

    def test_t145_needs_the_exact_misaligned_dram_word(self):
        build = 'C1.62'
        old = dict(time=10, raw_candidate=55, pair=['8e359000', '8e558e00'], status='matched_scope',
                   bus=dict(turn=55, base='ef5a6a00'))
        new = dict(time=18, raw_candidate=144, pair=['94000000', '941ffe00'], status='matched_scope',
                   bus=dict(turn=144, base='ef5a6a00'))
        read = dict(writer=0, write_index=1, pair=old['pair'], time=20, age_ns=10, programmed=[])
        timer = {10: 55, 18: 144, 19: 145}
        before_t145 = [
            *store(15, 0x23c4, 0x94000000, build=build),
            *store(16, 0x23e0, 0xef5a6a00, build=build),
            'RS take 18 0 144 7 94000000 0 0 0 ef5a6a00',
        ]

        def replay(word):
            lines = [
                *before_t145,
                *store(18, 0x2204, 0x8e359000, build=build),
                *store(18, 0x2220, word, build=build),
                f'RS take 19 0 145 0 8e359000 0 0 0 {word:x}',
            ]
            return mix.switch([old, new], read, timer, mix.row_sources(lines), build)

        mix.check_t145_witness(replay(0xC2D201B9))
        for word in (0, 0x40000000, 0xC2D201BA):
            with self.subTest(word=hex(word)):
                # All are invalid in the generic gate; none is the T145 witness.
                refused = replay(word)
                self.assertFalse(refused['last_tick_wrote'])
                with self.assertRaisesRegex(ValueError, 'expected T145 W8'):
                    mix.check_t145_witness(refused)
        with self.assertRaisesRegex(ValueError, 'valid W8'):
            replay(0xC2D20180)
        with self.assertRaisesRegex(ValueError, 'failed turn not traced'):
            mix.switch([old, new], read, timer, mix.row_sources(before_t145), build)


if __name__ == '__main__':
    unittest.main()
