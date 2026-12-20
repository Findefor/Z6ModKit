import json
from fractions import Fraction
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_codec import fixture, uhd_negative
from nikon_codec import Geometry, encode_movie, verify_movie


class PlanesTest(unittest.TestCase):
    def test_planar_and_semiplanar_crops(self):
        y = b'123456xx' * 2 + b'ABCDEFxx' + b'abcdefxx'
        planar = (y, b'123+-ABC+-', b'456*-abc*-')
        semiplanar = (y, b'142536xxAaBbCcxx')
        for layout, pitches, planes in [('yuv420p', (8, 5, 5), planar),
                                        ('nv12', (8, 8), semiplanar)]:
            with self.subTest(layout=layout):
                g = Geometry(6, 4, (2, 2, 4, 2), layout, pitches)
                self.assertEqual(g.packed_planes(planes), (b'CDEFcdef', b'BC', b'bc'))
                with self.assertRaisesRegex(ValueError, 'truncated'):
                    g.packed_planes((planes[0][:-1], *planes[1:]))
                with self.assertRaisesRegex(ValueError, 'number'):
                    g.packed_planes(planes[:1])

    def test_reject_unbound_uhd(self):
        with TemporaryDirectory() as work:
            clip = Path(work)/'wrong.mov'
            clip.write_bytes(b'other guest')
            for build in ('C1.62', 'C1.70'):
                with self.assertRaisesRegex(ValueError, 'wrong UHD8'):
                    uhd_negative(clip, build)

    def test_bad_geometry(self):
        for crop, layout, pitches, error in [((1, 0, 4, 2), 'nv12', (8, 8), 'even'),
                                             ((2, 0, 8, 2), 'nv12', (8, 8), 'bounds'),
                                             ((0, 0, 4, 2), 'nv12', (8, 4), 'pitch'),
                                             ((0, 0, 4, 2), 'p010', (8, 8), 'layout')]:
            with self.subTest(crop=crop, layout=layout, pitches=pitches), self.assertRaisesRegex(ValueError, error):
                Geometry(6, 4, crop, layout, pitches)


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'needs offline FFmpeg and ffprobe')
class HostMovieTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if 'libx264 ' not in subprocess.check_output(['ffmpeg', '-hide_banner', '-encoders'], text=True):
            raise unittest.SkipTest('needs FFmpeg with libx264')

    def setUp(self):
        self.scratch = TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.movie = Path(self.scratch.name) / 'diagnostic.mov'
        self.geometry = Geometry(40, 28, (4, 6, 32, 16), 'nv12', (48, 56))
        self.frames, self.digests = zip(*(fixture(self.geometry, n) for n in range(3)))

    def test_external_manifest_and_ordered_decode(self):
        root = self.movie.parent
        paths = []
        for number, frame in enumerate(self.frames):
            names = [f'{number}-{p}.plane' for p in range(len(frame))]
            for name, plane in zip(names, frame):
                (root / name).write_bytes(plane)
            paths.append(names)
        manifest = root / 'manifest.json'
        manifest.write_text(json.dumps(dict(geometry=vars(self.geometry), frame_count=3,
                                            fps='30000/1001', sar='4/3', frames=paths)))
        output = subprocess.check_output([sys.executable, str(Path(__file__).resolve().parents[1] /
                                          'scripts/nikon_codec.py'), str(manifest), str(self.movie)])
        report = json.loads(output)
        self.assertEqual((report['samples'], report['sar'], report['dar']), (3, '4/3', '8/3'))
        with self.assertRaisesRegex(ValueError, 'decoded pixel mismatch at sample 2'):
            verify_movie(self.movie, width=32, height=16, fps=Fraction(30000, 1001), sar=Fraction(4, 3),
                         expected=(self.digests[0], self.digests[0], self.digests[2]))
        original = self.movie.read_bytes()
        with self.assertRaises(FileExistsError):
            encode_movie(self.frames, self.geometry, self.movie, frame_count=3)
        self.assertEqual(self.movie.read_bytes(), original)

    def test_interruption_and_length_controls_leave_no_movie(self):
        def interrupted():
            yield self.frames[0]
            raise KeyboardInterrupt

        for frames, count, error, message in [(self.frames[:1], 3, ValueError, 'input ended'),
                                               (self.frames, 1, ValueError, 'extra input'),
                                               ((self.frames[0], (b'', b'')), 2, ValueError, 'truncated'),
                                               (interrupted(), 3, KeyboardInterrupt, '')]:
            with self.subTest(error=error, message=message), self.assertRaisesRegex(error, message):
                encode_movie(frames, self.geometry, self.movie, frame_count=count)
            self.assertEqual(list(self.movie.parent.iterdir()), [])
        encode_movie(self.frames, self.geometry, self.movie, frame_count=3)
        self.assertTrue(self.movie.is_file())
