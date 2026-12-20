from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_pcm_simultaneous as check


def reports(build='C1.70'):
    rows = {}
    for schedule, coded, jobs, table, frames, delta in (
        ('simultaneous_short', 72, 74, [[1, 24024, 1], [5, 19216, 1]], 115312, '-16/5'),
        ('simultaneous', 78, 80, [[1, 24024, 1], [6, 4800, 1]], 124920, '-24/5'),
        ('late_short', 75, 74, [[1, 24024, 1]], 120120, '0'),
    ):
        extra_sync = 2 if build == 'C1.62' and schedule != 'late_short' else 0
        rows[schedule] = dict(
            build=build, schedule=schedule, depth=10, host='PASS', stage='closed',
            outcome='retained_3024', log_sha256=schedule,
            independent_ring_jobs=jobs, record_stores={3024: 2 * jobs},
            standard_records={'0xc3c5a530': 2 * jobs},
            edges_ns=dict(intent=1, before_request=2, admit=3, accepted=4, finished=5),
            movie=dict(coded=coded, presented=coded - 1, pcm_frames=frames,
                       pcm_delta_frames=delta, status='PASS' if delta == '0' else 'FAIL',
                       sha256=schedule),
            pcm=dict(stsc=table, matches_15_picture_groups=True),
            sync=dict(non_end_sync=coded + extra_sync),
        )
    return rows


class TestSimultaneousPcm(unittest.TestCase):
    def test_build_pass_does_not_override_strict_clock(self):
        for build in ('C1.70', 'C1.62'):
            with self.subTest(build=build):
                result = check.compare(reports(build))
                self.assertEqual(result['status'], 'PASS')
                self.assertEqual([row['strict_clock'] for row in result['controls'].values()],
                                 ['FAIL', 'FAIL', 'PASS'])

    def test_unconditional_1600_per_picture_rejected(self):
        rows = reports()
        short = rows['simultaneous_short']
        short['movie'].update(pcm_frames=115296, pcm_delta_frames='-96/5')
        short['pcm']['stsc'][1][1] = 19200
        with self.assertRaisesRegex(ValueError, 'PCM chunks differ'):
            check.compare(rows)

    def test_sync_count_cannot_replace_published_count(self):
        rows = reports('C1.62')
        row = rows['simultaneous_short']
        row['movie']['coded'] = row['sync']['non_end_sync']
        with self.assertRaisesRegex(ValueError, 'file picture counts'):
            check.compare(rows)

    def test_reused_log_and_open_guest_rejected(self):
        rows = reports()
        rows['late_short']['log_sha256'] = rows['simultaneous_short']['log_sha256']
        with self.assertRaisesRegex(ValueError, 'reused guest log'):
            check.compare(rows)
        rows = reports()
        rows['simultaneous_short'].update(stage='started', movie=None)
        with self.assertRaisesRegex(ValueError, 'incomplete or non-matching guest'):
            check.compare(rows)

    def test_stop_control_cannot_change_start_path(self):
        rows = reports()
        rows['simultaneous']['edges_ns']['accepted'] += 1
        with self.assertRaisesRegex(ValueError, 'altered the observed START path'):
            check.compare(rows)

    def test_interruption_does_not_emit_pass_or_partial_json(self):
        argv = ['checker', '--master', 'master', '--simultaneous-short', 'short',
                '--simultaneous', 'long', '--late-short', 'lever20']
        for failure, code, message in (
            (KeyboardInterrupt(), 130, 'BLOCKED: interrupted'),
            (FileNotFoundError('missing ledger'), 1, 'BLOCKED: incomplete capture'),
            (ValueError('incomplete run'), 1, 'FAIL: incomplete run'),
        ):
            with self.subTest(message=message), patch.object(sys, 'argv', argv), \
                    patch.object(check, 'capture', side_effect=failure), \
                    redirect_stderr(StringIO()) as stderr, redirect_stdout(StringIO()) as stdout:
                with self.assertRaises(SystemExit) as caught:
                    check.main()
                self.assertEqual(caught.exception.code, code)
                self.assertIn(message, stderr.getvalue())
                self.assertEqual(stdout.getvalue(), '')


if __name__ == '__main__':
    unittest.main()
