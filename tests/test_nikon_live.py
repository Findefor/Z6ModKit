"""Small adversarial ledgers for the depth-one live path; no camera data."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_live as live
import run_nikon_live as run


def ledger():
    h = ['%064x' % n for n in range(10)]
    return [f'LV stage 11 8 0 {h[0]} {h[1]} {h[2]} {h[3]}',
            f'LV stage 12 9 1 {h[4]} {h[1]} {h[2]} {h[5]}',
            'TP 13 sync 0 0 42 8207', f'LV take 13 0 9 1 {h[5]}', f'VF 13 nal 0 1 1 {h[6]}',
            f'LV stage 14 10 1 {h[7]} {h[1]} {h[2]} {h[8]}',
            'TP 16 sync 1 0 42 8207', f'LV take 16 1 10 2 {h[8]}', f'VF 16 nal 1 1 1 {h[9]}',
            'TP 17 sync 2 1 0 8207']


class LiveTests(unittest.TestCase):
    def test_latest_only(self):
        stages, reads, nals = live.queue(ledger(), 10, 2)
        self.assertEqual(list(stages), [8, 9, 10])
        self.assertEqual([(r['source_fe'], r['age_ns']) for r in reads], [(9, 1), (10, 2)])
        self.assertEqual([t for t, _ in nals], [13, 16])

    def test_no_hidden_or_foreign_input(self):
        rows = ledger()
        for bad in (rows[1:], rows[:-1], rows[:5]+rows[6:], rows[:5]+[rows[4]]+rows[5:],
                    ['PR load 0']+rows, ['PX 0 read 1']+rows, ['DI 0 0']+rows,
                    rows[:3]+[rows[5]]+rows[3:5]+rows[6:]):
            with self.assertRaises(ValueError):
                live.queue(bad, 10, 2)
        with self.assertRaises(ValueError):
            live.queue(rows, 11, 2)

    def test_no_future_stale_reordered_or_repeated_frames(self):
        for old, new in [('take 13 0 9', 'take 13 0 8'), ('10 2 ', '10 1 '),
                         ('stage 14', 'stage 17'), ('14 10 1', '14 10 2'),
                         ('nal 1', 'nal 0'), ('16 sync 1', '16 sync 2'),
                         ('%064x' % 8, '%064x' % 5), ('%064x' % 7, '%064x' % 4)]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                live.queue([s.replace(old, new) for s in ledger()], 10, 2)

    def test_expired_even_when_age_is_honest(self):
        lines = [s.replace('16 ', '33370014 ').replace('10 2 ', '10 33370000 ')
                 .replace('17 sync', '33370015 sync') for s in ledger()]
        with self.assertRaisesRegex(ValueError, 'old, future'):
            live.queue(lines, 10, 2)

    def test_extension_is_opt_in(self):
        self.assertNotIn('live300', run.ddc.SCHEDULES)
        with patch.dict(run.ddc.EXTENDED_ENDS, run.ENDS), patch.dict(run.ddc.LONG_KEYS, run.KEYS):
            with self.assertRaisesRegex(ValueError, 'registered'):
                run.ddc.launch('C1.70', None, None, None, 'late', 'record', [],
                               observer='rec', schedule='live300', end_at=48)

class RestartTests(unittest.TestCase):
    def test_each_admission_needs_the_live_off_cache(self):
        from check_nikon_restart import admissions
        trace = [['admit', 5, dict(inhibit=0)], ['admit', 5, dict(inhibit=0)]]
        decisions = [dict(live=[0, 1, 0, 0, 0])] + [
            dict(live=[1, 0, 0, 0, 0], cache=[5]) for _ in range(2)]
        admissions(trace, decisions)
        for i in (0, 1):
            trace[i][2]['inhibit'] = 1
            with self.assertRaises(ValueError):
                admissions(trace, decisions)
            trace[i][2]['inhibit'] = 0
        decisions[2]['live'][0] = 0
        with self.assertRaises(ValueError):
            admissions(trace, decisions)

class HostTests(unittest.TestCase):
    def test_guest_exit_is_not_a_subprocess_or_launcher_status(self):
        from types import SimpleNamespace
        guest = SimpleNamespace(returncode=None)
        probe = run.ddc.ProcessWitness(SimpleNamespace(Popen=lambda cmd: guest))
        probe.Popen(['utility'])
        with self.assertRaises(ValueError):
            probe.exit_code()
        probe.Popen(['qemu', '-qmp', 'unix:tmp'])
        with self.assertRaises(ValueError):
            probe.exit_code()
        guest.returncode = -9
        self.assertEqual(probe.exit_code(), -9)
        guest.returncode = 0
        self.assertEqual(probe.exit_code(), 0)

    def test_guest_output_cannot_erase_a_host_failure(self):
        cfg = dict(quit_resets=['record'])
        self.assertEqual(live.host_status(cfg), 'FAIL')
        cfg.update(quit_resets=[], qmp_barriers=[['defaults', 'paused'], ['record', 'paused']],
                   qemu_exit=[['defaults', 0], ['record', -9]])
        with self.assertRaises(ValueError):
            live.host_status(cfg)
        cfg['qemu_exit'][1][1] = 0
        self.assertEqual(live.host_status(cfg), 'PASS')

    def test_drain_and_unselected_active_frames_are_not_hidden(self):
        rows = [f'TP {n} raw {n}' for n in range(1, 7)]
        frames = [dict(raw_ns=n, sync_ns=n+1, source_fe=n) for n in (3, 4, 5)]
        times = dict(accepted=1, finished=4)
        self.assertEqual(live.coverage(rows, times, frames),
                         dict(active=3, active_not_selected=[2], drain=[5], first_sync_delay_ns=3))
        with self.assertRaises(ValueError):
            live.coverage(rows, times, frames[::2])
        with self.assertRaises(ValueError):
            live.coverage(rows, dict(accepted=3, finished=4), frames)
