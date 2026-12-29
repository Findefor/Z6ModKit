from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_menu_media as media


class MenuMedia(unittest.TestCase):
    def setUp(self):
        self.times = dict(start=10, key=40, stop=41)
        self.reg = dict(f1=5, publish=8, release=50)
        self.source = dict(index=0, shown=14, idr_presented=False, verified=True, raw=3,
                           raw_ns=12, w1=16, dev=7, load=20, profile='off')

    def test_hidden_reference_and_repeats(self):
        result = media.provenance([self.source], self.times, self.reg, False)
        self.assertEqual(result['visible_sources'], [3])
        self.assertEqual((result['source'], result['purity']), ('PASS', 'PASS'))
        hidden = dict(self.source, shown=0)
        self.assertEqual(media.provenance([hidden], self.times, self.reg, False)['source'], 'BLOCKED')

    def test_mixed_and_old_w1(self):
        mixed = dict(self.source, index=15, verified=False, raw=None, status='no_same_develop_store')
        old = dict(mixed, index=30, w1=4)
        result = media.provenance([self.source, mixed], self.times, self.reg, False)
        self.assertEqual((result['source'], result['purity'], result['unresolved']), ('PASS', 'BLOCKED', [16]))
        result = media.provenance([self.source, mixed, old], self.times, self.reg, False)
        self.assertEqual((result['source'], result['purity']), ('PASS', 'FAIL'))
        self.assertEqual(result['old_w1'][0]['sample'], 31)
        self.assertEqual(media.provenance([old], self.times, self.reg, False)['source'], 'BLOCKED')

    def test_foreign_profile_and_recording_edges(self):
        for changed in (dict(profile='nlog'), dict(raw_ns=10), dict(load=40), dict(w1=21)):
            with self.assertRaises(ValueError):
                media.provenance([dict(self.source, **changed)], self.times, self.reg, False)

    def test_equal_interval_counts_visible_loads_not_skips(self):
        samples = [dict(presented=False, source_read=1),
                   dict(presented=True, source_read=1), dict(presented=True, source_read=1),
                   dict(presented=True, source_read=16)]
        first = dict(self.source, shown=2, profile='nlog')
        second = dict(first, index=15, raw=4, shown=1, load=30)
        clip = dict(build='C1.70', times=self.times, sources=[first, second], timeline=samples,
                    color=dict(profile='nlog'), media=dict(status='PASS', idrs=[1, 16],
                                                           presented=3, sha256='movie'))
        control = dict(clip, times=dict(start=10, key=30))
        baseline = dict(build='C1.70', host='PASS', name='170M1', clips=[control])
        result = media.compare_m1(clip, baseline)
        self.assertEqual(result['interval_ns'], 20)
        self.assertEqual(result['clip']['raws'], [3])
        self.assertEqual(result['clip']['presentations'], 2)
        self.assertEqual(result['difference'], 0)
        with self.assertRaisesRegex(ValueError, 'foreign M1'):
            media.compare_m1(clip, dict(baseline, build='C1.62'))
        with self.assertRaisesRegex(ValueError, 'presentations'):
            media.compare_m1(dict(clip, sources=[dict(first, shown=3), second]), baseline)

    def test_old_plane_bytes_and_no_credit(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            aux, inputs = root/'aux', root/'third'
            aux.mkdir()
            inputs.mkdir()
            frame = b'YC'
            (aux/'w1-7.bin').write_bytes(frame)
            (inputs/'input-0.bin').write_bytes(frame)
            records = {0: dict(consumed=dict(ns=4, dev=7, fe=1), packet=3)}
            traffic = ({}, [], {0: dict(time=20)}, [])
            args = (root, {}, None, None, [], [], traffic, records, self.reg, 'seal', {}, inputs)
            source, = media.pictures(*args)
            self.assertFalse(source['verified'])
            self.assertEqual(source['previous_fe'], 1)
            (inputs/'input-0.bin').write_bytes(b'Yx')
            with self.assertRaisesRegex(ValueError, 'stale W1'):
                media.pictures(*args)

    def test_interrupted_and_missing_final(self):
        with TemporaryDirectory() as tmp:
            cfg = dict(build='C1.70', final={}, qmp_barriers=[['defaults', 'paused'], ['record', 'paused']],
                       qemu_exit=[['defaults', 0], ['record', 0]], quit_resets=[])
            traffic = ({1: dict(time=12, raw=1, stores=[1])}, [], {}, [])
            args = (Path(tmp), cfg, [], [], [], self.times, None, None, None, 'seal', 1, [], traffic, 0)
            with patch.object(media.session.audit, 'stable_inputs'), patch.object(
                    media.session, 'color_proof', return_value=dict(profile='off')), patch.object(
                    media.media, 'trace', return_value=({}, {})):
                result = media.analyze_clip(*args, reg=self.reg, enabled=False)
                self.assertEqual((result['media']['status'], result['source'], result['purity']),
                                 ('BLOCKED', 'BLOCKED', 'BLOCKED'))
                cfg['qemu_exit'] = []
                with self.assertRaisesRegex(ValueError, 'termination'):
                    media.analyze_clip(*args, reg=self.reg, enabled=False)


class FatMovies(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root/'card.img'
        self.base = 4194304
        self.fat = bytearray(512)
        self.fat[8:32] = b'\xff'*24
        self.cfg = dict(final={})
        with self.path.open('wb') as card:
            card.seek(454)
            card.write((self.base//512).to_bytes(4, 'little'))
            card.seek(510)
            card.write(b'\x55\xaa')
            card.seek(self.base)
            boot = bytearray(512)
            boot[11:17] = bytes([0, 2, 1, 1, 0, 2])
            boot[36] = 1
            boot[44] = 2
            card.write(boot)
            card.write(self.fat*2)
            for name, cluster in ((b'DCIM       ', 3), (b'100NZ6_2   ', 4)):
                card.write(self.entry(name, cluster, 0, 16).ljust(512, b'\0'))
            for i in range(1, 4):
                name = f'DSC_{i:04d}.MOV'
                payload = bytes([i])*40
                (self.root/name).write_bytes(payload)
                self.cfg['final'][name] = media.session.digest(payload)
                card.write(self.entry(name.replace('.', '').encode(), i+4, len(payload), 0))
            card.write(bytes(512-96))
            for i in range(1, 4):
                card.write((self.root/f'DSC_{i:04d}.MOV').read_bytes().ljust(512, b'\0'))

    @staticmethod
    def entry(name, cluster, size, flags):
        row = bytearray(32)
        row[:11] = name
        row[11] = flags
        row[26] = cluster
        row[28] = size
        return row

    def verify(self):
        media.check_card(self.root, self.cfg, 3)

    def test_three_files_and_wrong_bytes(self):
        self.verify()
        with self.path.open('r+b') as card:
            card.seek(self.base+8*512)
            card.write(b'x')
        with self.assertRaisesRegex(ValueError, 'FAT movie bytes'):
            self.verify()

    def test_shared_cluster(self):
        with self.path.open('r+b') as card:
            card.seek(self.base+5*512+64+26)
            card.write(b'\x05')
        with self.assertRaisesRegex(ValueError, 'shared FAT'):
            self.verify()

    def test_missing_ordinal_and_bad_fat(self):
        with self.assertRaisesRegex(ValueError, 'MOV set'):
            media.check_card(self.root, self.cfg, 2)
        with self.path.open('r+b') as card:
            card.seek(self.base+512)
            card.write(b'x')
        with self.assertRaisesRegex(ValueError, 'FAT copies'):
            self.verify()


if __name__ == '__main__':
    unittest.main()
