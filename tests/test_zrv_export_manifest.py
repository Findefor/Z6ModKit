"""Synthetic ZRV provenance controls; optional comparison with the pinned CLI."""

import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from zrv_export_manifest import manifest


CONVERTER_SHA256 = '9215026d3df67386abd732abe96657fd891dcf9b312e6facdde49a80dcfca4c9'
GAINS_A = (256, 256, 256, 256)
GAINS_B = (512, 256, 256, 128)
GAINS_MISSING = (1024, 256, 256, 256)
MARKERS = ((111, -112), (222, -223), (333, -334))


def fixture(boundary_missing=True):
    # F0 category zero is 11110 (5 bits). Every decoded sample is the seed 512.
    payload = (int('11110' * 8, 2).to_bytes(5, 'big')) * (1920 * 1080 // 8)
    data = bytearray(struct.pack(
        '<4s15I', b'ZRS1', 13, 0x01700062, 64, 1920, 1080, 2880, 12,
        24, 1, 0x02010100, 1920, 1080, 0, 0, 12).ljust(4096, b'\0'))

    def block(magic, words, body=b'', pad=True):
        header = struct.pack('<4s15I', magic, *words, *([0] * (15 - len(words))))
        chunk = header + body
        data.extend(chunk.ljust((len(chunk) + 4095) // 4096 * 4096, b'\0') if pad else chunk)

    def record(ordinal, gains=None, missing=False):
        body = b'' if missing else payload
        fields = [64, len(body), ordinal] + [0] * 11 + [3 if missing else 1]
        if gains is not None:
            fields[7:13] = [int.from_bytes(b'ZWB1', 'little'), 1, *gains]
        block(b'ZFR1', fields, body)

    def audio(start, lead, marker, count=1):
        timing = struct.pack('<3I', 0, 1, 1) * count
        block(b'ZAV1', [64, 4096, start, count, lead, 1, 3, 48000, 2, 16],
              timing + struct.pack('<hh', *marker))

    record(1, missing=boundary_missing)
    audio(0, 4, MARKERS[0])
    record(2, GAINS_A)
    audio(1, 7, MARKERS[1])
    record(3, GAINS_MISSING, missing=True)
    record(4, GAINS_B)
    record(5, missing=boundary_missing)
    audio(2, 0, MARKERS[2], count=3)
    block(b'ZEND', [64, 2, 5, 5, 0, 0, 0, 0, 0, 0, 5, 1], pad=False)
    return bytes(data)


def donor_pairs(result):
    return [(row['record_ordinal'], row['donor_record_ordinal'])
            for row in result['dng_export']['frames']]


class ZrvManifestTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.source = self.directory / 'input.ZRV'
        self.data = fixture()
        self.source.write_bytes(self.data)

    def test_provenance(self):
        result = manifest(self.source)
        self.assertEqual(donor_pairs(result), [(2, 2), (3, 2), (4, 4), (5, 4)])
        self.assertEqual(result['zrv']['missing'], dict(leading=[1], interior=[3], trailing=[5]))
        self.assertEqual(result['zrv']['written_payload_count'], 2)
        self.assertEqual(result['dng_export']['artificial_copies'], 2)
        self.assertEqual(result['dng_export']['evidence'], 'projected')
        self.assertEqual([row['wb_gains'] for row in result['dng_export']['frames']],
                         [list(GAINS_A)] * 2 + [list(GAINS_B)] * 2)
        payloads = result['zrv']['written_payloads']
        self.assertEqual([row['time_index'] for row in payloads], [1, 3])
        self.assertEqual(payloads[0]['payload_sha256'], payloads[1]['payload_sha256'])
        self.assertEqual([row['artificial_copy'] for row in result['dng_export']['frames']],
                         [False, True, False, True])
        self.assertTrue(all(result['capture'][key] is None for key in
                            ('notification_count', 'capture_attempt_count', 'first_written_capture_ordinal',
                             'notifications_before_zrv', 'notifications_after_zrv')))

    def test_paired_rst_origin_and_unrepresented_bounds(self):
        source = self.directory / 'Z62V023.ZRV'
        source.write_bytes(fixture(boundary_missing=False))
        rst = source.with_suffix('.RST')
        # The hook counter wraps from 0xffffffff to 0; its relative ordinals do not.
        header = struct.pack('<4s15I', b'RST1', 9, 268, 2, 1, 48000000, 0xFFFFFFFE,
                             4, 5, 5, 1, 0, 23, 0, 0, 9)
        bench = struct.pack('<4s5I', b'WBEN', 1, 16, 2, 0, 23).ljust(192, b'\0')
        trace = header.ljust(3 * 268, b'\0') + bench
        rst.write_bytes(trace)
        result = manifest(source, rst_path=rst)
        capture = result['capture']
        self.assertEqual([capture[key] for key in
                          ('notification_count', 'diagnostic_rows', 'diagnostic_row_overflow',
                           'encoder_submissions', 'first_written_capture_ordinal',
                           'first_zrv_notification_counter', 'notifications_before_zrv',
                           'notifications_after_zrv')], [11, 2, 1, 5, 4, 2, 3, 3])
        self.assertIsNone(capture['capture_attempt_count'])
        self.assertEqual(result['zrv']['missing'], dict(leading=[], interior=[3], trailing=[]))
        wrong_name = source.with_name('Z62V024.ZRV')
        wrong_name.write_bytes(source.read_bytes())
        with self.assertRaisesRegex(ValueError, 'clip names'):
            manifest(wrong_name, rst_path=rst)
        for offset, value, message in ((28, 8, 'writer origin or bounds'),
                                       (32, 4, 'written-record count'),
                                       (48, 24, 'benchmark trailer')):
            with self.subTest(offset=offset):
                invalid = bytearray(trace)
                struct.pack_into('<I', invalid, offset, value)
                rst.write_bytes(invalid)
                with self.assertRaisesRegex(ValueError, message):
                    manifest(source, rst_path=rst)
        rst.write_bytes(trace[:-1])
        with self.assertRaisesRegex(ValueError, 'interrupted RST'):
            manifest(source, rst_path=rst)

    def test_skip_and_output_limit(self):
        self.assertEqual(donor_pairs(manifest(self.source, mode='skip')), [(2, 2), (4, 4)])
        self.assertEqual(donor_pairs(manifest(self.source, limit=2)), [(2, 2), (3, 2)])
        self.assertEqual(donor_pairs(manifest(self.source, mode='skip', limit=1)), [(2, 2)])
        with self.assertRaisesRegex(ValueError, 'limit'):
            manifest(self.source, limit=-1)

    def test_pcm_group_coordinates(self):
        audio = manifest(self.source)['audio']
        self.assertEqual(audio['v043_wav_declared_sample_frames'], 10000)
        self.assertEqual(audio['v043_wav_projected_written_sample_frames'], 10000)
        self.assertEqual([row['first_time_index'] for row in audio['blocks']], [0, 1, 2])
        for block, marker, nominal, projected in zip(audio['blocks'], MARKERS,
                                                    [4, 2007, 4000], [4, 2004, 2007]):
            self.assertEqual(struct.unpack_from('<hh', self.data, block['pcm_file_offset']), marker)
            self.assertEqual(block['nominal_pcm_start_sample_frame'], nominal)
            self.assertEqual(block['v043_wav_pcm_start_sample_frame'], projected)

    def test_interrupted_and_invalid_inputs(self):
        for size in (0, 4095, 4096 + 13, 4096 + 102, len(self.data) - 65,
                     len(self.data) - 64, len(self.data) - 1):
            with self.subTest(size=size):
                self.source.write_bytes(self.data[:size])
                with self.assertRaisesRegex(ValueError, 'truncated ZRV header|without a valid footer'):
                    manifest(self.source)
        for offset, value, message in ((4, 1, 'expected Z62'), (32, 0, 'frame rate'),
                                       (4096 + 12, 3, 'frame record'),
                                       (8192 + 20, 2000, 'audio timing'),
                                       (len(self.data) - 64 + 12, 4, 'invalid ZRV footer')):
            with self.subTest(offset=offset):
                invalid = bytearray(self.data)
                struct.pack_into('<I', invalid, offset, value)
                self.source.write_bytes(invalid)
                with self.assertRaisesRegex(ValueError, message):
                    manifest(self.source)
        self.source.write_bytes(self.data[:-1])
        cli = Path(__file__).resolve().parents[1] / 'scripts/zrv_export_manifest.py'
        run = subprocess.run([sys.executable, str(cli), str(self.source)], capture_output=True)
        self.assertEqual(run.returncode, 2)
        self.assertEqual(run.stdout, b'')

    def test_report_is_bound_to_source_options_and_order(self):
        result = manifest(self.source, limit=2)
        report = dict(input_sha256=result['input_sha256'], zrv_version=13, fps_numerator=24,
                      frame_step=1, dropped_frames='duplicate-previous', frames=2,
                      duplicated_frames=1, leading_missing_frames=1, ordinals=[2, 3],
                      stream=dict(records=5, missing_frames=3, end_reason=2),
                      outputs=['image-0002.dng', 'image-0003.dng'], output_sha256=['a' * 64] * 2)
        checked = manifest(self.source, limit=2, report=report)
        self.assertEqual(checked['dng_export']['evidence'], 'matched-converter-report')
        self.assertEqual(checked['dng_export']['frames'][1]['reported_output'], 'image-0003.dng')
        for change in (dict(input_sha256='0' * 64), dict(ordinals=[3, 2]), dict(outputs=[])):
            with self.subTest(change=change):
                with self.assertRaises(ValueError):
                    manifest(self.source, limit=2, report=dict(report, **change))
        with self.assertRaises(ValueError):
            manifest(self.source, mode='skip', limit=2, report=report)

    @unittest.skipUnless(os.environ.get('XIOI_ZRV_CONVERTER'), 'optional pinned v0.4.3 macOS arm64 CLI')
    def test_pinned_converter_dng_tags_and_wav_sample_positions(self):
        converter = Path(os.environ['XIOI_ZRV_CONVERTER']).resolve()
        self.assertEqual(hashlib.sha256(converter.read_bytes()).hexdigest(), CONVERTER_SHA256)
        for name, mode, limit, expected in (
                ('fill', 'duplicate-previous', 0, [(2, 2), (3, 2), (4, 4), (5, 4)]),
                ('skip', 'skip', 0, [(2, 2), (4, 4)]),
                ('limit', 'duplicate-previous', 2, [(2, 2), (3, 2)])):
            wav_path = self.directory / f'{name}.wav'
            run = subprocess.run([str(converter), str(self.source), '--no-profile',
                                  '--output', str(self.directory / f'{name}.dng'), '--wav', str(wav_path),
                                  '--dropped-frames', mode, '--limit', str(limit)],
                                 capture_output=True, text=True, timeout=30, check=True)
            result = manifest(self.source, mode, limit, json.loads(run.stdout))
            self.assertEqual(donor_pairs(result), expected)
            gains_to_neutral = {2: ((512, 512), (1, 1), (512, 512)),
                                4: ((512, 1024), (1, 1), (512, 256))}
            pixel_hashes = set()
            for row in result['dng_export']['frames']:
                dng = Path(row['reported_output']).read_bytes()
                self.assertEqual(hashlib.sha256(dng).hexdigest(), row['reported_sha256'])
                ifd = struct.unpack_from('<I', dng, 4)[0]
                count = struct.unpack_from('<H', dng, ifd)[0]
                tags = {tag: value for tag, _, _, value in
                        struct.iter_unpack('<HHII', dng[ifd + 2:ifd + 2 + count * 12])}
                neutral = tuple(struct.iter_unpack('<II', dng[tags[50728]:tags[50728] + 24]))
                self.assertEqual(neutral, gains_to_neutral[row['donor_record_ordinal']])
                pixel_hashes.add(hashlib.sha256(dng[tags[273]:]).hexdigest())
            self.assertEqual(len(pixel_hashes), 1)
            with wave.open(str(wav_path), 'rb') as wav:
                self.assertEqual((wav.getframerate(), wav.getnchannels(), wav.getsampwidth()),
                                 (48000, 2, 2))
                self.assertEqual(wav.getnframes(), 10000)
                observed = {idx: pair for idx, pair in
                            enumerate(struct.iter_unpack('<hh', wav.readframes(10000))) if any(pair)}
            self.assertEqual(observed, dict(zip([4, 2004, 2007], MARKERS)))
            self.assertEqual(list(observed), [
                row['v043_wav_pcm_start_sample_frame'] for row in result['audio']['blocks']])
            self.assertNotEqual(list(observed), [
                row['nominal_pcm_start_sample_frame'] for row in result['audio']['blocks']])

    def test_empty_finalized_stream(self):
        end = struct.pack('<4s15I', b'ZEND', 64, 2, *([0] * 13))
        self.source.write_bytes(self.data[:4096] + end)
        result = manifest(self.source)
        self.assertEqual(result['zrv']['record_count'], 0)
        self.assertIsNone(result['zrv']['first_payload_record_ordinal'])
        self.assertIsNone(result['audio']['v043_wav_declared_sample_frames'])
        self.assertEqual(result['dng_export']['frames'], [])


if __name__ == '__main__':
    unittest.main()
