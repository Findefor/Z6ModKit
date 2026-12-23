import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_preroll_tail as tail


class PrerollTailTests(unittest.TestCase):
    def test_exact_coded_pcm_does_not_cover_emitted_tail(self):
        coded = tail.pcm_clock(96096, 48000, 30000, 60*1001)
        emitted = tail.pcm_clock(96096, 48000, 30000, 63*1001)
        self.assertEqual(coded, {'status': 'PASS', 'delta_stereo_frames': '0'})
        self.assertEqual(emitted, {'status': 'FAIL', 'delta_stereo_frames': '-24024/5'})
        self.assertEqual(tail.pcm_clock(96095, 48000, 30000, 60*1001)['status'], 'FAIL')

    def test_end_command_must_follow_ack_and_arm_matching_one_shot(self):
        arm = 'TP 80 arm 3072 8192 1000080'
        self.assertEqual(tail.end_command([arm], 79, 1000080), 80)
        for lines, ack, terminal in (([], 79, 1000080), ([arm, arm], 79, 1000080),
                                     ([arm], 81, 1000080), ([arm], 79, 1000081),
                                     (['TP 80 arm 3072 4096 1000080'], 79, 1000080)):
            with self.subTest(lines=lines, ack=ack, terminal=terminal), self.assertRaises(ValueError):
                tail.end_command(lines, ack, terminal)

    def test_close_requires_timed_post_stop_witness(self):
        names = tail.CLOSE_PATH
        stamps = {tag: [10*(i+1)] for i, tag in enumerate(names)}
        stamps['close'] = [1, 80]
        events = [['close'], *[[tag] for tag in names]]
        times = {'accepted': 10, 'finished': 20}
        self.assertEqual(tail.flow(events, stamps, times, 25)['close'], 80)
        for changed in ({'close': [1]}, {'fs_close': [23]}, {'joined': [73], 'join': [74]},
                        {'enqueue': [15]}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                tail.flow(events, dict(stamps, **changed), times, 25)

    def test_equal_movie_and_exact_pcm_cannot_override_publication(self):
        keys = ('build', 'master', 'pin', 'binary', 'initial', 'sites', 'lane', 'settings')
        cfg = dict.fromkeys(keys, 'pinned')
        frame = dict(source_fe=43, source_fe_ns=1, source_w1_ns=2, hold=False,
                     diagnostic_sha256='w1', vcl_sha256='vcl')
        media = dict(coded=60, clock='PASS', decoded=60)
        early = dict(movie=media, publication='PASS', emitted=60, frames=[frame]*60)
        late = dict(movie=media, publication='FAIL', emitted=63, frames=[frame]*63)
        self.assertEqual(tail.differential((cfg, b'mov', early), (cfg, b'mov', late))['late']['publication'], 'FAIL')
        for changed in (dict(late, publication='PASS'), dict(late, emitted=60), dict(late, frames=[]),
                        dict(late, frames=[dict(frame, vcl_sha256='other'), *late['frames'][1:]])):
            with self.subTest(emitted=changed['emitted'], publication=changed['publication']), self.assertRaises(ValueError):
                tail.differential((cfg, b'mov', early), (cfg, b'mov', changed))
        with self.assertRaisesRegex(ValueError, 'different closed media'):
            tail.differential((cfg, b'mov', early), (cfg, b'alt', late))
