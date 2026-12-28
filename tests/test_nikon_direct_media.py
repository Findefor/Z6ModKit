from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_direct_media as media


class DirectMedia(unittest.TestCase):
    def setUp(self):
        self.frame = bytes(media.Y*3//2)
        digest = media.fidelity.digest(self.frame)
        self.reads = {0: dict(time=30, slot=4, pair=['aa', 'bb'], generation=12,
                              planes=[media.fidelity.digest(self.frame[:media.Y]),
                                      media.fidelity.digest(self.frame[media.Y:])])}
        self.lines = [f'DI 30 0 4 aa bb {digest}']
        self.source = dict(index=0, verified=True, raw=12, raw_ns=20, load=30, digest=digest,
                           mode=10, raw_sha='a', boot='b', instance=1, profile='off', exposure=7)
        self.timeline = [dict(kind='I_PCM', sample=1, source_read=1, presented=False, ns=30),
                         dict(kind='P_SKIP', sample=2, source_read=1, presented=True, ns=31),
                         dict(kind='P_SKIP', sample=3, source_read=1, presented=True, ns=32)]

    def bind(self, sources):
        with patch.object(Path, 'read_bytes', return_value=self.frame):
            return media.inputs(Path('aux'), self.lines, self.timeline, self.reads, sources,
                                dict(start=10, key=40))

    def test_hidden_idr_and_visible_skips(self):
        bound = self.bind([self.source])
        verdict = media.display.visible(self.timeline, bound)
        self.assertEqual(verdict['visible_pair'], 'FAIL')
        self.assertEqual(verdict['continuity']['status'], 'FAIL')
        self.assertFalse(bound[0]['idr_presented'])
        self.assertEqual(bound[0]['shown'], 2)
        counts = media.counts(self.timeline[1:], bound, ['x', 'x'])
        self.assertEqual((counts['confirmed_sources'], counts['repeated_sources']), (1, 1))
        unknown = media.counts(self.timeline[1:], self.bind([]), ['x', 'x'])
        self.assertEqual((unknown['confirmed_sources'], unknown['unknown']), (0, 2))

    def test_reject_foreign_or_interrupted_inputs(self):
        for change in (dict(raw_ns=10), dict(mode=21), dict(raw=13), dict(digest='bad'),
                       dict(load=31), dict(verified=1)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.bind([dict(self.source, **change)])
        with self.assertRaises(ValueError):
            self.bind([self.source, self.source])
        self.lines *= 2
        with self.assertRaises(ValueError):
            self.bind([])
        self.lines.pop()
        self.frame = self.frame[:-1]
        with self.assertRaises(ValueError):
            self.bind([])

    def test_same_raw_beats_same_ordinal_and_first_visible_skip_is_selected(self):
        left = dict(sources=[self.source], timeline=self.timeline)
        right = dict(sources=[dict(self.source, raw_sha='x'), dict(self.source, index=15, raw=13)],
                     timeline=self.timeline+[dict(sample=16, source_read=16, presented=True)])
        a, b = media.choose(left, right)
        self.assertEqual((a[1], b[1]), (2, 16))
        with self.assertRaises(ValueError):
            media.choose(left, dict(sources=[], timeline=[]))

    def test_signed_nv12_metrics(self):
        changed = bytearray(self.frame)
        changed[0] = 255
        changed[media.Y:media.Y+2] = b'\x11\x33'
        result = media.metrics(changed, self.frame)
        self.assertEqual([result[k]['max_abs'] for k in ('y', 'cb', 'cr')], [255, 17, 51])
        self.assertLess(result['y']['signed_mean'], 0)
        self.assertEqual(result['cr']['changed'], 1)

    def test_interrupted_host_cannot_pass_even_with_movie(self):
        cfg = dict(build='C1.70', quit_resets=[], qmp_barriers=[['defaults', 'paused'],
                                                               ['record', 'paused']])
        with patch.object(Path, 'glob', return_value=[Path('run')/media.MOVIE]):
            with self.assertRaisesRegex(ValueError, 'termination'):
                media.check('run', cfg, [], {}, {}, [], [])
            cfg['qemu_exit'] = [['defaults', 0], ['record', 1]]
            with self.assertRaisesRegex(ValueError, 'termination'):
                media.check('run', cfg, [], {}, {}, [], [])
