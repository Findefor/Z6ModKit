from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_mode10 as movie
import check_nikon_phase_entry as phase
from relink_nikon_mode10 import samples


class Candidate(unittest.TestCase):
    def test_selective_and_reverse_are_independent(self):
        class Blocks:
            def __init__(self, a, b):
                self.prior, self.candidate = a, b

        old = bytearray(phase.decision.LENGTH)
        old[0x46e] = 1
        new = bytearray(len(old))
        new[0xac], new[0xd4], new[0x2be8] = 1, 6, 8
        pre = Blocks(old, new)
        merged = phase.decision.transferred(old, new)
        post = Blocks(merged, new)
        effective = Blocks(merged, phase.decision.replace_byte(merged, 0x2be8, 8))
        phase.transfer(pre, post, effective, True)
        phase.transfer(pre, pre, pre, False)
        for q, r, flag in ((post, post, True), (post, Blocks(merged, merged), True),
                           (pre, effective, True), (post, effective, False)):
            with self.assertRaises(ValueError):
                phase.transfer(pre, q, r, flag)

    def test_factory_probe_is_build_specific(self):
        self.assertIn(b'0x103217f2', samples('source'))
        self.assertNotIn(b'0x103217f2', samples('source162'))
        self.assertIn(b'older && site == 0x10320e7e', samples('source162'))

    def test_inactive_bank_is_not_an_upload(self):
        movie.active_weights((256, 0))
        for weights in [(0, 256), (1, 255), (0, 0)]:
            with self.assertRaises(ValueError):
                movie.active_weights(weights)

    def test_missing_plane_and_partial_reuse(self):
        pair = ('1000000', '2000000')
        writer = dict(pair=pair, planes=['a', 'b'], time=1)
        bind = movie.fidelity.binding
        self.assertEqual(bind([writer], pair, ['a', 'b'], 4), writer)
        with self.assertRaises(ValueError):
            bind([writer], pair, ['a'], 4)
        later = dict(writer, pair=('3000000', '2001000'), time=2)
        with self.assertRaises(ValueError):
            bind([writer, later], pair, ['a', 'b'], 4)


class Publication(unittest.TestCase):
    def setUp(self):
        self.timeline = [dict(kind='I_PCM' if n % 15 == 0 else 'P_SKIP', presented=n != 0,
                              source_read=1+n//15*15, ns=n+100, sample=n+1) for n in range(30)]
        self.sources = [dict(index=n, verified=True, raw=n+5, raw_ns=n+1, load=100+n,
                             changes={'y': 10}, mode=10, profile='off', boot=phase.LOG['170T'], instance=1,
                             raw_sha=str(n), digest=str(100+n)) for n in (0, 15)]

    def test_hidden_first_idr_can_have_visible_references(self):
        result = movie.visible(self.timeline, self.sources, [5, 20], phase.LOG['170T'])
        self.assertEqual(result['visible_pair'], 'PASS')
        self.assertEqual([x['shown'] for x in self.sources], [14, 15])
        self.assertEqual(result['continuity']['status'], 'FAIL')
        for s in self.timeline[:15]:
            s['presented'] = False
        with self.assertRaises(ValueError):
            movie.visible(self.timeline, self.sources, [5, 20], phase.LOG['170T'])

    def test_source_boot_not_the_event_digest(self):
        # The real 170P and 170T event files and publish times coincide.
        for r in self.sources:
            r['boot'] = phase.PILOT
        with self.assertRaises(ValueError):
            movie.visible(self.timeline, self.sources, [5, 20], phase.LOG['170T'])

    def test_no_splicing_or_profile_by_word(self):
        for key, value in (('boot', phase.PILOT), ('instance', 2), ('mode', 21), ('verified', False),
                           ('digest', '115'), ('raw_sha', '15'), ('profile', 'nlog')):
            pair = deepcopy(self.sources)
            pair[0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                movie.visible(self.timeline, pair, [5, 20], phase.LOG['170T'])


if __name__ == '__main__':
    unittest.main()
