"""Synthetic ZRV provenance controls; optional comparison with the pinned CLI."""

import hashlib
import io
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
from zrv_export_manifest import READ_CHUNK, manifest, read_stream


CONVERTER_SHA256 = '9215026d3df67386abd732abe96657fd891dcf9b312e6facdde49a80dcfca4c9'
GAINS_A = (256, 256, 256, 256)
GAINS_B = (512, 256, 256, 128)
GAINS_MISSING = (1024, 256, 256, 256)
MARKERS = ((111, -112), (222, -223), (333, -334))
EDGE_PCM = (((17, -31), (0, 5), (9, 0)), ((-271, 311), (203, -199)))
EDGE_POSITIONS = ((959, 960, 961), (1923, 1924))


def fixture(boundary_missing=True, *, fps=(24, 1), all_missing=False, pcm_edges=False):
    # F0 category zero is 11110 (5 bits). Every decoded sample is the seed 512.
    payload = (int('11110' * 8, 2).to_bytes(5, 'big')) * (1920 * 1080 // 8)
    data = bytearray(struct.pack(
        '<4s15I', b'ZRS1', 13, 0x01700062, 64, 1920, 1080, 2880, 12,
        *fps, 0x02010100, 1920, 1080, 0, 0, 12).ljust(4096, b'\0'))

    def block(magic, words, body=b'', pad=True):
        header = struct.pack('<4s15I', magic, *words, *([0] * (15 - len(words))))
        chunk = header + body
        data.extend(chunk.ljust((len(chunk) + 4095) // 4096 * 4096, b'\0') if pad else chunk)

    def record(ordinal, gains=None, missing=False):
        missing = missing or all_missing
        body = b'' if missing else payload
        fields = [64, len(body), ordinal] + [0] * 11 + [3 if missing else 1]
        if gains is not None:
            fields[7:13] = [int.from_bytes(b'ZWB1', 'little'), 1, *gains]
        block(b'ZFR1', fields, body)

    def audio(start, lead, markers, count=1):
        timing = struct.pack('<3I', 0, 1, 1) * count
        pcm = b''.join(struct.pack('<hh', *marker) for marker in markers)
        block(b'ZAV1', [64, 4096, start, count, lead, len(markers), 3, 48000, 2, 16],
              timing + pcm)

    record(1, missing=boundary_missing)
    audio(0, 0 if pcm_edges else 4, () if pcm_edges else MARKERS[:1])
    record(2, GAINS_A)
    if not pcm_edges:
        audio(1, 7, MARKERS[1:2])
    record(3, GAINS_MISSING, missing=True)
    if pcm_edges:
        audio(1, 479, EDGE_PCM[0], count=2)
    record(4, GAINS_B)
    if pcm_edges:
        audio(3, 0, ())
    record(5, missing=boundary_missing)
    if pcm_edges:
        audio(4, 2, EDGE_PCM[1])
    else:
        audio(2, 0, MARKERS[2:], count=3)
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

    def test_optional_ei_is_not_a_payload_or_a_preview_transform(self):
        before = manifest(self.source)
        for tag, ei, base, step, gain, ok in (
                (b'ZEI1', 400, 100, 6, 16384, True), (b'ZEI1', 800, 800, 0, 4096, True),
                (b'ZEI1', 400, 100, 6, 0, False), (b'ZEI1', 400, 800, 6, 16384, False),
                (b'ZEI1', 800, 800, 7, 4096, False), (bytes(4), 0, 0, 0, 0, False)):
            changed = bytearray(self.data)
            struct.pack_into('<4s5I', changed, 112, tag, 1, ei, base, step, gain)
            self.source.write_bytes(changed)
            if ok:
                result = manifest(self.source)
                self.assertEqual(result['zrv'], before['zrv'])
                self.assertNotEqual(result['input_sha256'], before['input_sha256'])
            else:
                with self.assertRaisesRegex(ValueError, 'ZEI1'):
                    manifest(self.source)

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

    def test_digest_groups_and_adjacent_runs_are_source_only(self):
        for boundary_missing, expected in (
                (True, dict(distinct_payload_digests=1, repeated_payload_records=1,
                            repeated_payload_groups=[[2, 4]], contiguous_repeat_runs=[])),
                (False, dict(distinct_payload_digests=1, repeated_payload_records=3,
                             repeated_payload_groups=[[1, 2, 4, 5]],
                             contiguous_repeat_runs=[[1, 2], [4, 5]]))):
            self.source.write_bytes(fixture(boundary_missing))
            for mode, limit in (('duplicate-previous', 0), ('skip', 1)):
                with self.subTest(boundary_missing=boundary_missing, mode=mode):
                    result = manifest(self.source, mode, limit)
                    self.assertEqual(result['zrv']['payload_repetitions'], expected)

    def test_finalized_all_missing_stream_has_no_donor(self):
        self.source.write_bytes(fixture(all_missing=True))
        result = manifest(self.source)
        self.assertEqual(result['zrv']['missing'], dict(leading=[1, 2, 3, 4, 5],
                                                        interior=[], trailing=[]))
        self.assertEqual(result['zrv']['payload_repetitions']['repeated_payload_records'], 0)
        self.assertEqual(result['dng_export']['frames'], [])
        self.assertEqual(result['audio']['nominal_timeline_sample_frames'], 10000)

    def test_stream_reads_are_bounded_and_include_ignored_bytes_in_input_hash(self):
        class BoundedSource(io.BytesIO):
            def read(inner, size=-1):
                self.assertGreaterEqual(size, 0)
                self.assertLessEqual(size, READ_CHUNK)
                return super().read(size)

        # Change only a padding byte, which must affect the whole-file hash
        # but not any payload digest or ordinal.
        changed = bytearray(self.data)
        changed[4095] ^= 0x80
        source = BoundedSource(changed)
        payloads, _, _, _, _, _, _, digest, _, _ = read_stream(source, len(changed))
        self.assertEqual(source.tell(), len(changed))
        self.assertEqual(digest, hashlib.sha256(changed).hexdigest())
        self.assertNotEqual(digest, hashlib.sha256(self.data).hexdigest())
        self.assertEqual(payloads, manifest(self.source)['zrv']['written_payloads'])
        with self.assertRaisesRegex(ValueError, 'short read'):
            read_stream(BoundedSource(changed[:-1]), len(changed))

    def test_fractional_high_frame_rate_uses_absolute_sample_boundaries(self):
        for fps, starts, durations, projected in (
                ((100000, 1001), [4, 487, 960], [480, 480, 1442], [4, 484, 487]),
                ((120000, 1001), [4, 407, 800], [400, 400, 1202], [4, 404, 407])):
            with self.subTest(fps=fps):
                self.source.write_bytes(fixture(fps=fps))
                audio = manifest(self.source, mode='skip', limit=1)['audio']
                self.assertEqual(audio['nominal_timeline_sample_frames'], sum(durations))
                for field, expected in (
                        ('nominal_pcm_start_sample_frame', starts),
                        ('group_duration_sample_frames', durations),
                        ('v043_wav_pcm_start_sample_frame', projected)):
                    self.assertEqual([block[field] for block in audio['blocks']], expected)

    def test_rational_pcm_windows_do_not_follow_nonzero_dng_start_or_output_count(self):
        self.source.write_bytes(fixture(fps=(100000, 1001), pcm_edges=True))
        fill = manifest(self.source)
        audio = fill['audio']
        self.assertEqual(fill['dng_export']['frames'][0]['time_index'], 1)
        self.assertEqual(fill['dng_export']['artificial_copies'], 2)
        for args in (('skip', 0), ('skip', 1), ('duplicate-previous', 2)):
            self.assertEqual(manifest(self.source, *args)['audio'], audio)
        self.assertEqual([audio[key] for key in ('nominal_timeline_sample_frames',
                                                 'source_pcm_sample_frames',
                                                 'nominal_silence_fill_sample_frames')], [2402, 5, 2397])
        windows = [(row['nominal_group_start_sample_frame'],
                    row['nominal_group_end_sample_frame_exclusive'],
                    row['nominal_pcm_start_sample_frame'],
                    row['nominal_pcm_end_sample_frame_exclusive']) for row in audio['blocks']]
        self.assertEqual(windows, [(0, 480, None, None), (480, 1441, 959, 962),
                                   (1441, 1921, None, None), (1921, 2402, 1923, 1925)])

    def invalid_pcm_edges(self, data):
        audio_offsets = [offset for offset in range(4096, len(data), 4096)
                         if data[offset:offset + 4] == b'ZAV1']
        second_audio = audio_offsets[1]
        for field, value in ((12, 0), (12, 2), (12, 0xffffffff), (20, 959)):
            invalid = bytearray(data)
            struct.pack_into('<I', invalid, second_audio + field, value)
            yield bytes(invalid)
        yield data[:second_audio + 64 + 2 * 12 + 11]
        yield data[:-1]

    def test_rational_pcm_group_overlap_gap_bounds_and_truncation(self):
        data = fixture(fps=(100000, 1001), pcm_edges=True)
        for invalid in self.invalid_pcm_edges(data):
            self.source.write_bytes(invalid)
            with self.assertRaisesRegex(ValueError, 'invalid audio timing|without a valid footer'):
                manifest(self.source)

    @unittest.skipUnless(os.environ.get('XIOI_ZRV_STREAMING_PCM_FIXED_CONVERTER'),
                         'optional Dec 18 Rust CLI with the PCM timeline patch')
    def test_fixed_streaming_pcm_bytes_with_fill_skip_limit_and_only_wav(self):
        converter = Path(os.environ['XIOI_ZRV_STREAMING_PCM_FIXED_CONVERTER']).resolve()
        data = fixture(fps=(100000, 1001), pcm_edges=True)
        self.source.write_bytes(data)
        args = [str(converter), str(self.source)]
        expected = bytearray(2402 * 4)
        for positions, pcm in zip(EDGE_POSITIONS, EDGE_PCM):
            for position, pair in zip(positions, pcm):
                struct.pack_into('<hh', expected, position * 4, *pair)
        for name, mode, limit, ordinals in (
                ('fill', 'duplicate-previous', 0, [2, 3, 4, 5]),
                ('skip', 'skip', 0, [2, 4]),
                ('limit', 'duplicate-previous', 2, [2, 3]),
                ('only', 'skip', 1, None)):
            with self.subTest(name=name):
                wav = self.directory / f'{name}.wav'
                options = ['--dropped-frames', mode, '--limit', str(limit)]
                if ordinals is not None:
                    options += ['--no-profile', '--output', str(self.directory / f'{name}.dng')]
                run = subprocess.run([*args, '--wav', str(wav), *options],
                                     capture_output=True, check=True, timeout=30)
                report = json.loads(run.stdout)
                if ordinals is not None:
                    self.assertEqual(report['ordinals'], ordinals)
                    self.assertEqual(report['wav']['sample_frames'], 2402)
                else:
                    self.assertEqual(report['sample_frames'], 2402)
                raw = wav.read_bytes()
                self.assertEqual(len(raw), 44 + len(expected))
                self.assertEqual(struct.unpack_from('<I', raw, 4)[0], len(raw) - 8)
                with wave.open(str(wav), 'rb') as audio:
                    self.assertEqual((audio.getframerate(), audio.getnchannels(),
                                      audio.getsampwidth(), audio.getnframes()), (48000, 2, 2, 2402))
                    self.assertEqual(audio.readframes(2402), expected)

        before = set(self.directory.iterdir())
        for invalid in self.invalid_pcm_edges(data):
            self.source.write_bytes(invalid)
            options = ['--no-profile', '--output', str(self.directory / 'invalid.dng')]
            for dng_options in ([], options):
                failure = subprocess.run([*args, '--wav', str(self.directory / 'invalid.wav'),
                                          *dng_options], capture_output=True, timeout=30)
                self.assertNotEqual(failure.returncode, 0)
                self.assertRegex(failure.stderr, b'invalid audio timing|without a valid footer')
                self.assertEqual(failure.stdout, b'')
                self.assertEqual(set(self.directory.iterdir()), before)

        self.source.write_bytes(fixture(fps=(1, 10000), pcm_edges=True))
        failure = subprocess.run([*args, '--wav', str(self.directory / 'oversized.wav')],
                                 capture_output=True, timeout=30)
        self.assertNotEqual(failure.returncode, 0)
        self.assertIn(b'audio exceeds WAV size limit', failure.stderr)
        self.assertEqual(set(self.directory.iterdir()), before)

    @unittest.skipUnless(os.environ.get('XIOI_ZRV_STREAMING_CONVERTER'), 'optional pinned Dec 18 Rust CLI')
    def test_original_streaming_pcm_bytes_on_the_same_rational_fixture(self):
        converter = Path(os.environ['XIOI_ZRV_STREAMING_CONVERTER']).resolve()
        self.source.write_bytes(fixture(fps=(100000, 1001), pcm_edges=True))
        wav_path = self.directory / 'original.wav'
        subprocess.run([str(converter), str(self.source), '--wav', str(wav_path)],
                       capture_output=True, check=True, timeout=30)
        with wave.open(str(wav_path), 'rb') as wav:
            self.assertEqual(wav.getnframes(), 2402)
            observed = {idx: pair for idx, pair in
                        enumerate(struct.iter_unpack('<hh', wav.readframes(2402))) if any(pair)}
        self.assertEqual(observed, dict(zip((480, 481, 482, 1440, 1441), EDGE_PCM[0] + EDGE_PCM[1])))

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

    @unittest.skipUnless(os.environ.get('XIOI_ZRV_STREAMING_CONVERTER'), 'optional pinned Dec 18 Rust CLI')
    def test_streaming_converter_probe_output_scope_and_wav(self):
        converter = Path(os.environ['XIOI_ZRV_STREAMING_CONVERTER']).resolve()
        args = [str(converter), str(self.source)]
        probe_run = subprocess.run([*args, '--probe', '--limit', '1'], capture_output=True,
                                   check=True, timeout=30)
        probe = json.loads(probe_run.stdout)['probe']
        self.assertEqual(probe['missing_ordinals'], [1, 3, 5])
        self.assertEqual(probe['valid_frames'], 2)
        self.assertEqual(probe['repeated_payload_groups'], [[2, 4]])
        self.assertEqual(probe['repeated_runs'], [])

        wav_path = self.directory / 'stream.wav'
        run = subprocess.run([*args, '--no-profile', '--output', str(self.directory / 'stream.dng'),
                              '--wav', str(wav_path), '--limit', '2'],
                             capture_output=True, check=True, timeout=30)
        report = json.loads(run.stdout)
        self.assertEqual(report['probe'], probe)
        self.assertEqual(report['converted_probe']['records'], 3)
        self.assertEqual(report['converted_probe']['repeated_frames'], 0)
        self.assertEqual(donor_pairs(manifest(self.source, limit=2, report=report)), [(2, 2), (3, 2)])
        for path, digest in zip(report['outputs'], report['output_sha256']):
            self.assertEqual(hashlib.sha256(Path(path).read_bytes()).hexdigest(), digest)
        with wave.open(str(wav_path), 'rb') as wav:
            self.assertEqual(wav.getnframes(), 10000)
            self.assertEqual({idx: pair for idx, pair in
                              enumerate(struct.iter_unpack('<hh', wav.readframes(10000))) if any(pair)},
                             dict(zip([4, 2004, 2007], MARKERS)))

        before = set(self.directory.iterdir())
        self.source.write_bytes(self.data[:-1])
        for options in (['--probe'], ['--wav', str(self.directory / 'bad.wav')],
                        ['--output', str(self.directory / 'bad.dng')]):
            with self.subTest(options=options):
                failure = subprocess.run([*args, *options], capture_output=True, timeout=30)
                self.assertNotEqual(failure.returncode, 0)
                self.assertEqual(failure.stdout, b'')
                self.assertEqual(set(self.directory.iterdir()), before)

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
