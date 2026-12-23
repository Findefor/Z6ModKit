import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_reverse as reverse


def commit(snapshot, pair, gate):
    words = [0]*43
    words[11:14] = gate
    return dict(dest=1, source=2, mode=0, words=words, snapshot_tone=snapshot, pair=pair)


class ReverseHpdTests(unittest.TestCase):
    def test_snapshot_is_not_caching_and_mutations_reject(self):
        off = commit([1, 0, 0], [1, 0], [0, 0, 0])
        for tone, mask, snapshot in (('nlog', 512, [0, 1, 0]), ('hlg', 1024, [0, 0, 1])):
            with self.subTest(tone=tone):
                waiting = commit(snapshot, [1, 0], [1, *snapshot[1:]])
                applied = commit(snapshot, [0, mask], [1, *snapshot[1:]])
                self.assertEqual(reverse.cache_path([off], [off, waiting, applied], 1, tone), (2, 1))
                for active, post in (([waiting], [off, waiting, applied]), ([off], [off, applied]),
                                     ([off], [off, applied, waiting]), ([off], [off, waiting]),
                                     ([off], [off, waiting, dict(applied, dest=3)]),
                                     ([off], [off, waiting, dict(applied, source=3)]),
                                     ([off], [off, waiting, dict(applied, mode=1)])):
                    with self.assertRaises(ValueError):
                        reverse.cache_path(active, post, 1, tone)

    def test_dumps_not_borrowed_by_avc_input(self):
        pair = ['8e01f800', '8e21f600']
        planes = ['a'*64, 'b'*64]
        writer = dict(time=10, pair=pair, planes=planes, status='matched_scope', marker=14, develop=16)
        fact = reverse.bind_input([writer], pair, planes, 20)
        self.assertEqual((fact['scope'], fact['generation'], fact['rgb_windows']), ('matched_scope', 14, 'off'))
        unscoped = reverse.bind_input([dict(writer, status='no_same_develop_store')], pair, planes, 20)
        self.assertIsNone(unscoped['rgb_windows'])
        self.assertIsNone(unscoped['generation'])
        self.assertEqual(reverse.bind_input([], pair, reverse.ZERO_PLANES, 20)['scope'], 'blank_no_observed_w1')
        self.assertEqual(reverse.bind_input([], pair, planes, 20)['scope'], 'nonzero_no_observed_w1')
        shifted = dict(writer, pair=['8e01f880', '8e21f680'], time=15)
        for writes, read_planes in (([writer, shifted], planes), ([writer], ['a'*64, 'c'*64]),
                                    ([writer, dict(writer, time=20)], planes)):
            with self.subTest(writes=writes, planes=read_planes), self.assertRaises(ValueError):
                reverse.bind_input(writes, pair, read_planes, 20)

    def test_same_time_since_plug_cannot_explain_long_control(self):
        keys = ('master', 'binary', 'lane', 'sites', 'observer', 'arm', 'medium')
        cfg = dict.fromkeys(keys, 'pinned')
        cfg['build'] = 'C1.70'
        cfg['initial'] = {'flash.img': 'same'}
        timing = dict(accepted=1, handler=2, first_sync=3, finished=4, post_stop_cache=5)
        report = dict(times=timing, idr=[42])
        arms = [(cfg, report)]*3
        hold = (cfg, dict(times=dict(timing, finished=7, post_stop_cache=8), idr=[42, 43]))
        self.assertEqual(reverse.compare(arms, hold)['measurement'], 'PASS')
        for wrong in ((cfg, dict(hold[1], times=dict(timing, finished=7))),
                      (cfg, dict(hold[1], idr=[43, 42])),
                      (dict(cfg, initial={'flash.img': 'other'}), hold[1])):
            with self.assertRaises(ValueError):
                reverse.compare(arms, wrong)
