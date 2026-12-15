import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from scripts import imu_sidecar as imu


SCRIPT = Path(imu.__file__).resolve()


def clip_records(accel_period=10, gyro_phase=0):
    header = {
        'type': 'header', 'format': 'z6modkit-imu', 'version': 1,
        'session_id': 'session', 'clip_id': 'clip', 'segment': 2,
        'movie_sha256': 'c' * 64, 'duration_s': '3/25',
        'capture_fps': 25, 'file_fps': 25,
        'clock': {'id': 'clock', 'tick_hz': 1000, 'modulus': 128, 'reset_id': 'reset'},
        'sensor': 'датчик', 'calibration_source': 'test calibration',
        'bias_source': 'test bias', 'orientation': 'YxZ',
        'gyro': {'rate_hz': 100, 'scale_rad_s': '1/8', 'bias': [1, '-1/2', 0]},
        'accel': {'rate_hz': 1000 // accel_period, 'scale_g': '1/4', 'bias': [0, 0, 1]},
    }
    movie = imu.Movie('c' * 64, Fraction(3, 25), Fraction(25), Fraction(1, 1000),
                      [Fraction(index, 25) for index in range(3)])
    records = []
    for tick in range(100, 221):
        epoch, raw = divmod(tick, 128)
        stamp = {'tick': raw, 'epoch': epoch, 'reset_id': 'reset'}
        if tick % 10 == gyro_phase:
            records.append(dict(stamp, type='gyro', xyz=[tick - 120, 4, 10]))
        if tick % accel_period == 0:
            records.append(dict(stamp, type='accel', xyz=[0, 0, 5]))
        if tick in (120, 160, 200):
            frame = (tick - 120) // 40
            records.append(dict(stamp, type='anchor', frame=frame, pts_s=str(movie.pts[frame]),
                                readout_s='1/200', readout_direction=2))
    return header, records, movie


class ImuSidecarTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.journal = self.root / 'clip.imu.jsonl'
        self.gcsv = self.root / 'clip.gcsv'

    def seal(self, header, records, status='complete'):
        self.journal.unlink(missing_ok=True)
        imu.write_journal(self.journal, header, records, status)
        return imu.read_journal(self.journal)

    def run_export(self, header, records, movie):
        journal = self.seal(header, records)
        slope = imu.validate_segment(journal, movie)
        export = imu.export_gcsv(journal, slope, self.gcsv)
        with self.gcsv.open(newline='') as stream:
            rows = list(csv.reader(stream))
        column_index = next(i for i, row in enumerate(rows) if row[0] == 't')
        return journal, export, rows[:column_index], rows[column_index:]

    def test_roundtrip_wrap_scaling_and_video_time_window(self):
        journal, result, header, rows = self.run_export(*clip_records())
        self.assertIn('датчик'.encode(), self.journal.read_bytes())
        self.assertEqual([tick for tick, _ in journal.anchors], [120, 160, 200])
        self.assertEqual([tick for tick, _ in journal.gyro[:5]], [100, 110, 120, 130, 140])
        self.assertEqual(result, (9, True, False))
        self.assertEqual(header[0], ['GYROFLOW IMU LOG'])
        self.assertEqual(dict(header[1:]), {
            'version': '1.3', 'id': 'Z6ModKit_IMU', 'orientation': 'YxZ',
            'tscale': '1', 'gscale': '0.125', 'ascale': '0.25',
            'frame_readout_time': '5', 'frame_readout_direction': '2',
        })
        self.assertEqual(rows[0], ['t', 'gx', 'gy', 'gz', 'ax', 'ay', 'az'])
        self.assertEqual(list(map(float, rows[1])), [0, -1, 4.5, 10, 0, 0, 4])
        self.assertEqual(list(map(float, rows[2])), [0.01, 9, 4.5, 10, 0, 0, 4])
        self.assertEqual(float(rows[-1][0]), 0.08)
        self.assertTrue(all(float(left[0]) < float(right[0])
                            for left, right in zip(rows[1:], rows[2:])))

    def test_async_accel_and_bracketed_zero(self):
        journal, result, header, rows = self.run_export(*clip_records(accel_period=20, gyro_phase=5))
        self.assertEqual(result, (9, False, True))
        self.assertTrue(journal.accel)
        self.assertNotIn(120, [tick for tick, _ in journal.gyro])
        self.assertNotIn('ascale', dict(header[1:]))
        self.assertEqual(rows[0], ['t', 'gx', 'gy', 'gz'])
        self.assertEqual(list(map(float, rows[1])), [0, -1, 4.5, 10])
        self.assertEqual(float(rows[-1][0]), 0.075)

    def test_bad_metadata_and_discontinuities(self):
        cases = (
            ('slow-motion', lambda h, r: h.update(capture_fps=100)),
            ('MOV SHA-256', lambda h, r: h.update(movie_sha256='0' * 64)),
            ('MOV duration', lambda h, r: h.update(duration_s='1/10')),
            ('MOV frame rate', lambda h, r: h.update(capture_fps=30, file_fps=30)),
            ('anchor PTS', lambda h, r: next(x for x in r if x['type'] == 'anchor').update(pts_s='1/25')),
            ('clock rate differs', lambda h, r: h['clock'].update(tick_hz=1100)),
            ('anchors disagree', lambda h, r: next(x for x in r if x.get('frame') == 1).update(tick=35)),
            ('first and last', lambda h, r: r.remove(next(x for x in r if x.get('frame') == 2))),
            ('gyro timestamp gap', lambda h, r: r.remove(next(x for x in r if x['type'] == 'gyro' and x['tick'] == 2))),
            ('bracket both', lambda h, r: r.__setitem__(slice(None), [x for x in r if x['type'] != 'gyro' or x['epoch'] == 1])),
        )
        for detail, change in cases:
            with self.subTest(detail=detail):
                header, records, movie = clip_records()
                change(header, records)
                journal = self.seal(header, records)
                with self.assertRaisesRegex(ValueError, detail):
                    imu.validate_segment(journal, movie)

    def test_bracketing_without_clock_wrap_is_rejected_if_ticks_rewind(self):
        cases = (
            ('inconsistent wrap', lambda h, r: next(x for x in r if x['epoch'] == 1).update(epoch=0)),
            ('clock reset', lambda h, r: next(x for x in r if x['epoch'] == 1).update(reset_id='next')),
            ('nonmonotonic gyro', lambda h, r: r.insert(1, r[0].copy())),
            ('unexpected fields', lambda h, r: next(x for x in r if x['epoch'] == 1).update(tick_hz=999)),
            ('invalid signed', lambda h, r: h.update(orientation='xXz')),
            ('missing fields', lambda h, r: h['gyro'].pop('scale_rad_s')),
        )
        for detail, change in cases:
            with self.subTest(detail=detail):
                header, records, _ = clip_records()
                change(header, records)
                with self.assertRaisesRegex(ValueError, detail):
                    self.seal(header, records)

    def test_repeated_rows_cannot_validate_a_much_slower_declared_sensor(self):
        header, records, movie = clip_records()
        header['accel']['rate_hz'] = '25/2'
        journal = self.seal(header, records)
        with self.assertRaisesRegex(ValueError, 'accel observation rate'):
            imu.validate_segment(journal, movie)

    def test_explicit_capture_faults_and_failed_finalization(self):
        for fault in sorted(imu.FAULTS):
            with self.subTest(fault=fault):
                header, records, movie = clip_records()
                records.append({'type': 'event', 'kind': fault, 'detail': 'failed capture control'})
                journal = self.seal(header, records)
                self.assertEqual(journal.faults[-1]['kind'], fault)
                with self.assertRaisesRegex(ValueError, fault):
                    imu.validate_segment(journal, movie)
        header, records, movie = clip_records()
        with self.assertRaisesRegex(ValueError, 'finalization failed'):
            imu.validate_segment(self.seal(header, records, 'failed'), movie)

    def test_truncation_corruption_and_appended_bytes(self):
        header, records, _ = clip_records()
        self.seal(header, records)
        good = self.journal.read_bytes()
        body, tail, _ = good.rsplit(b'\n', 2)
        bad_counts = json.loads(tail)
        bad_counts['counts']['gyro'] += 1
        cases = (
            ('missing final', body + b'\n'),
            ('terminating LF', good[:-1]),
            ('counts do not match', body + b'\n' + json.dumps(bad_counts).encode() + b'\n'),
            ('checksum mismatch', good.replace(b'test bias', b'modified provenance')),
            ('data after final', good + b'{}\n'),
            ('duplicate JSON key', good.replace(b'"version":1', b'"version":1,"version":1')),
        )
        for detail, damaged in cases:
            with self.subTest(detail=detail):
                self.journal.write_bytes(damaged)
                with self.assertRaisesRegex(ValueError, detail):
                    imu.read_journal(self.journal)

    def test_no_overwrite_aliases_or_partial_output(self):
        header, records, movie = clip_records()
        journal = self.seal(header, records)
        slope = imu.validate_segment(journal, movie)
        payload = self.journal.read_bytes()
        os.link(self.journal, self.gcsv)
        with self.assertRaisesRegex(ValueError, 'output already exists'):
            imu.export_gcsv(journal, slope, self.gcsv)
        self.assertEqual(self.journal.read_bytes(), payload)
        self.assertEqual(self.gcsv.read_bytes(), payload)
        self.gcsv.unlink()
        self.gcsv.symlink_to(self.root / 'missing')
        with self.assertRaisesRegex(ValueError, 'output already exists'):
            imu.export_gcsv(journal, slope, self.gcsv)
        self.gcsv.unlink()
        with self.assertRaisesRegex(RuntimeError, 'simulated failure'):
            with imu.new_output(self.gcsv, 'w') as stream:
                stream.write('incomplete')
                raise RuntimeError('simulated failure')
        self.assertFalse(self.gcsv.exists())
        self.assertEqual(list(self.root.iterdir()), [self.journal])

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),
                         'FFmpeg binaries are required for an actual MOV')
    def test_fresh_process_export_bound_to_actual_mov(self):
        def cli(*arguments):
            return subprocess.run([sys.executable, str(SCRIPT), *map(str, arguments)],
                                  capture_output=True, text=True, check=True)

        demo = self.root / 'demo'
        cli('demo', demo)
        mov = demo / 'demo.mov'
        journal = demo / 'demo.imu.jsonl'
        digest = hashlib.sha256(mov.read_bytes()).hexdigest()
        self.assertEqual(imu.movie_data(mov).duration, Fraction(8, 25))
        self.assertIn('3 anchors, 59 gyro and 59 accel', cli('validate', journal, mov).stdout)
        self.assertIn('57 GCSV rows, accel included, t=0 gyro observed',
                      cli('export', journal, mov, self.gcsv).stdout)
        self.assertEqual(hashlib.sha256(mov.read_bytes()).hexdigest(), digest)
        with self.gcsv.open(newline='') as stream:
            self.assertEqual([float(field) for field in list(csv.reader(stream))[-1]],
                             [0.28, 56, 0, -56, 0, 56, 1000])
        altered = demo / 'altered.mov'
        altered.write_bytes(mov.read_bytes() + b'\x00\x00\x00\x08free')
        self.assertEqual(imu.movie_data(altered).duration, imu.movie_data(mov).duration)
        with self.assertRaises(subprocess.CalledProcessError) as error:
            cli('export', journal, altered, demo / 'altered.gcsv')
        self.assertIn('MOV SHA-256', error.exception.stderr)
        self.assertFalse((demo / 'altered.gcsv').exists())
