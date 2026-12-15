"""Run the locally patched xioi v0.4.3 Rust CLI on synthetic v13 streams."""

import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
import wave

from test_zrv_export_manifest import MARKERS, donor_pairs, fixture, manifest


def stereo_bytes(samples):
    return b''.join(struct.pack('<hh', *sample) for sample in samples)


def fractional_rate_fixture():
    # 30000/1001 fps. Boundaries in stereo frames: 0, 1601, 3203, 4804,
    # 6406, 8008, 9609, 11211. The two-record group spans 4804..8008.
    page = 4096
    data = bytearray(fixture()[:page])
    struct.pack_into('<2I', data, 32, 30000, 1001)
    first = [(i + 1, -(2 * i + 2)) for i in range(1601)]
    second = [(3001, -3201), (0, 0), (3003, -3203)]
    fourth = [(4001, -4201), (4002, -4202)]
    fifth = [(5001, -5201)] * 1600 + [(5002, -5202)]
    last = [(6001, -6201), (6002, -6202)]
    groups = (
        (1, 0, first, 0),
        (1, 3, second, 3),
        (1, 0, [], 1),
        (2, 2, fourth, 3),
        (1, 0, fifth, 0),
        (1, 0, last, 3),
    )
    start = 0
    for count, lead, samples, status in groups:
        for index in range(start, start + count):
            record = struct.pack('<4s15I', b'ZFR1', 64, 0, index + 1, *([0] * 11), 3)
            data.extend(record.ljust(page, b'\0'))
        body = struct.pack('<3I', 0, 1, 1) * count + stereo_bytes(samples)
        size = (64 + len(body) + page - 1) // page * page
        header = struct.pack('<4s15I', b'ZAV1', 64, size, start, count, lead, len(samples),
                             status, 48000, 2, 16, *([0] * 5))
        data.extend((header + body).ljust(size, b'\0'))
        start += count
    data.extend(struct.pack('<4s15I', b'ZEND', 64, 2, 7, 7, *([0] * 6), 7, 1, 0, 0, 0))
    return bytes(data), [(0, first), (1604, second), (4806, fourth), (8008, fifth), (9609, last)]


@unittest.skipUnless(os.environ.get('XIOI_ZRV_PCM_FIXED_CONVERTER'), 'optional locally patched Rust CLI')
class ZrvPcmFixTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.source = self.directory / 'input.ZRV'
        self.wav = self.directory / 'audio.wav'
        self.output = self.directory / 'frame.dng'
        self.converter = Path(os.environ['XIOI_ZRV_PCM_FIXED_CONVERTER']).resolve()

    def convert(self, *args, check=True):
        return subprocess.run([str(self.converter), str(self.source), '--wav', str(self.wav), *args],
                              capture_output=True, text=True, timeout=30, check=check)

    def wav_data(self, duration):
        self.assertEqual(self.wav.stat().st_size, 44 + 4 * duration)
        with wave.open(str(self.wav), 'rb') as wav:
            self.assertEqual((wav.getframerate(), wav.getnchannels(), wav.getsampwidth()),
                             (48000, 2, 2))
            self.assertEqual(wav.getnframes(), duration)
            pcm = wav.readframes(duration)
            self.assertEqual(len(pcm), 4 * duration)
            self.assertEqual(wav.readframes(1), b'')
        return pcm

    def test_pinned_counterexample_and_dng_policies(self):
        self.source.write_bytes(fixture())
        expected_stereo = dict(zip((4, 2007, 4000), MARKERS))
        donor_neutral = {2: ((512, 512), (1, 1), (512, 512)),
                         4: ((512, 1024), (1, 1), (512, 256))}
        expected_pixels = struct.pack('<H', 512) * (1920 * 1080)
        expected_pixel_hash = hashlib.sha256(expected_pixels).hexdigest()
        first_wav = None
        for mode, limit, donors in (
                ('duplicate-previous', 0, [(2, 2), (3, 2), (4, 4), (5, 4)]),
                ('skip', 0, [(2, 2), (4, 4)]),
                ('duplicate-previous', 2, [(2, 2), (3, 2)]),
                ('skip', 1, [(2, 2)])):
            with self.subTest(mode=mode, limit=limit):
                folder = self.directory / f'{mode}-{limit}'
                folder.mkdir()
                self.wav = folder / 'audio.wav'
                run = self.convert('--no-profile', '--output', str(folder / self.output.name),
                                   '--dropped-frames', mode, '--limit', str(limit))
                report = json.loads(run.stdout)
                self.assertEqual(report['wav']['sample_frames'], 10000)
                self.assertEqual(report['ordinals'], [ordinal for ordinal, _ in donors])
                self.assertEqual(report['duplicated_frames'], sum(a != b for a, b in donors))
                result = manifest(self.source, mode, limit, report)
                self.assertEqual(result['zrv']['written_payload_count'], 2)
                self.assertEqual(result['zrv']['missing'], dict(leading=[1], interior=[3], trailing=[5]))
                self.assertEqual(donor_pairs(result), donors)
                self.assertEqual(sorted(path.name for path in folder.glob('*.dng')),
                                 [f'frame-{ordinal:04}.dng' for ordinal, _ in donors])
                for row in result['dng_export']['frames']:
                    dng = Path(row['reported_output']).read_bytes()
                    self.assertEqual(hashlib.sha256(dng).hexdigest(), row['reported_sha256'])
                    ifd = struct.unpack_from('<I', dng, 4)[0]
                    count = struct.unpack_from('<H', dng, ifd)[0]
                    tags = {tag: value for tag, _, _, value in
                            struct.iter_unpack('<HHII', dng[ifd + 2:ifd + 2 + count * 12])}
                    neutral = tuple(struct.iter_unpack('<II', dng[tags[50728]:tags[50728] + 24]))
                    self.assertEqual(neutral, donor_neutral[row['donor_record_ordinal']])
                    self.assertEqual(hashlib.sha256(dng[tags[273]:]).hexdigest(), expected_pixel_hash)
                observed = {idx: pair for idx, pair in
                            enumerate(struct.iter_unpack('<hh', self.wav_data(10000))) if any(pair)}
                self.assertEqual(observed, expected_stereo)
                wav_bytes = self.wav.read_bytes()
                if first_wav is None:
                    first_wav = wav_bytes
                self.assertEqual(wav_bytes, first_wav)
                self.assertEqual(list(observed), [
                    row['nominal_pcm_start_sample_frame'] for row in result['audio']['blocks']])

    def test_fractional_clock_payload_and_silence(self):
        data, segments = fractional_rate_fixture()
        self.source.write_bytes(data)
        self.assertEqual(json.loads(self.convert().stdout)['sample_frames'], 11211)
        expected = bytearray(4 * 11211)
        for start, samples in segments:
            expected[4 * start:4 * (start + len(samples))] = stereo_bytes(samples)
        # Compare every stereo sample, including each segment boundary, the
        # empty group, silence inside a payload, and the final padded tail.
        self.assertEqual(self.wav_data(11211), expected)

    def test_invalid_or_interrupted_stream_creates_no_outputs(self):
        normal = fixture()
        tests = []
        # First timing block follows the leading missing frame and its header page.
        for offset, value, wav_error, dng_error in (
                (32, 0, 'frame rate', 'unsupported Z62 v13 header'),
                (8192 + 12, 1, 'invalid audio timing block', 'invalid audio timing block'),
                (8192 + 20, 2000, 'invalid audio timing block', 'invalid audio timing block')):
            invalid = bytearray(normal)
            struct.pack_into('<I', invalid, offset, value)
            tests.append((f'{offset}={value}', invalid, wav_error, dng_error))
        fractional, _ = fractional_rate_fixture()
        for label, truncated in (('inside PCM', fractional[:8192 + 64 + 12 + 5000]),
                                 ('incomplete footer', fractional[:-1])):
            message = 'without a valid footer'
            tests.append((label, truncated, message, message))
        for label, data, wav_error, dng_error in tests:
            self.source.write_bytes(data)
            for args, message in (((), wav_error),
                                  (('--no-profile', '--output', str(self.output)), dng_error)):
                with self.subTest(label=label, mode='dng + wav' if args else 'wav'):
                    result = self.convert(*args, check=False)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(result.stdout, '')
                    self.assertIn(message, result.stderr)
                    self.assertFalse(self.wav.exists())
                    self.assertEqual(list(self.directory.glob('*.dng')), [])


if __name__ == '__main__':
    unittest.main()
