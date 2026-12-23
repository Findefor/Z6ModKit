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


def clocked_ledger():
    start = 40_000_000_000
    period = 33_370_000
    first, second = start+period, start+2*period
    end = second+4_000_000
    stamps = {11: start+1, 12: first-1, 13: first, 14: second-2, 16: second, 17: end}
    rows = []
    for line in ledger():
        row = line.split()
        index = 2 if row[0] == 'LV' else 1
        row[index] = str(stamps[int(row[index])])
        if row[:2] == ['LV', 'stage']:
            rows.append(f'TP {row[2]} raw {row[3]}')
        if row[:5] == ['TP', str(end), 'sync', '2', '1']:
            rows.append(f'TP {end-1_000_000} arm 3072 8192 {end}')
        rows.append(' '.join(row))
    return ['z6ii: EMU_PAUSE_AT: pausing at virtual 10000 ms',
            'TP 38900000000 tg 12288 30736853',
            'TP 38900000024 tg 12292 5111',
            'expeed6.keys: movie-record up at 39.100 s',
            f'TP {start} arm 1088 33566723 {first}', *rows,
            'expeed6.keys: movie-record down at 40.100 s',
            'z6ii: EMU_PAUSE_AT: pausing at virtual 48000 ms']


def offset_ledger(rows, start, delay, *, offset_deadlines=False):
    for line in rows:
        row = line.split()
        if row[0] in ('TP', 'VF', 'LV'):
            index = 2 if row[0] == 'LV' else 1
            if int(row[index]) >= start:
                row[index] = str(int(row[index])+delay)
                if offset_deadlines and row[0] == 'TP' and row[2] == 'arm':
                    row[-1] = str(int(row[-1])+delay)
        yield ' '.join(row)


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

    def test_clock_is_not_derived_from_the_queue_under_test(self):
        rows = clocked_ledger()
        start = 39_999_000_000
        times = dict(accepted=start, finished=40_175_000_000)
        original = live.queue(rows, start, 2)[1]
        self.assertEqual(live.clock_evidence(rows, 48),
                         dict(raw=3, syncs=3, key_edges=2, terminal=1, pause_ns=48_000_000_000))
        shifted = list(offset_ledger(rows, start, 100_000_000, offset_deadlines=True))
        moved = live.queue(shifted, start, 2)[1]
        self.assertEqual([x['age_ns'] for x in original], [x['age_ns'] for x in moved])
        self.assertEqual([x['source_fe'] for x in original], [x['source_fe'] for x in moved])
        before = live.coverage(rows, times, original)['first_sync_delay_ns']
        after = live.coverage(shifted, times, moved)['first_sync_delay_ns']
        self.assertEqual(after-before, 100_000_000)
        with self.assertRaisesRegex(ValueError, 'REC anchor'):
            live.clock_evidence(shifted, 48)

    def test_sync_must_fire_at_the_independent_timer_deadline(self):
        rows = clocked_ledger()
        for bad in ([line for line in rows if ' arm 1088 ' not in line],
                    [line.replace('40070740000 sync', '40070740001 sync') for line in rows],
                    [line.replace('40070740000', '40070740001') for line in rows]):
            with self.assertRaisesRegex(ValueError, 'AVC (sync deadline|ending timer)'):
                live.clock_evidence(bad, 48)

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
        cfg = dict(quit_resets=[], qmp_barriers=[['defaults', 'paused'], ['record', 'paused']],
                   qemu_exit=[['defaults', 0], ['record', 0]])
        self.assertEqual(live.host_status(cfg), 'PASS')
        self.assertEqual(live.host_status(dict(cfg, quit_resets=['record'])), 'FAIL')
        for state in ('running', 'internal-error', 'shutdown', 'prelaunch', None):
            with self.subTest(state=state):
                witness = [['defaults', 'paused'], ['record', state]]
                self.assertEqual(live.host_status(dict(cfg, qmp_barriers=witness)), 'FAIL')
        for exit_code in (-9, 1, None, False, 0.0):
            with self.subTest(exit_code=exit_code):
                witness = [['defaults', 0], ['record', exit_code]]
                self.assertEqual(live.host_status(dict(cfg, qemu_exit=witness)), 'FAIL')
        self.assertEqual(live.host_status(dict(cfg, qemu_exit=cfg['qemu_exit'][::-1])), 'FAIL')

    def test_legacy_missing_process_witness_is_not_a_pass(self):
        self.assertEqual(live.host_status(dict(quit_resets=[])), 'BLOCKED')
        self.assertEqual(live.host_status(dict(quit_resets=['record'])), 'FAIL')
        self.assertEqual(live.host_status(dict(
            quit_resets=[], qmp_barriers=[['defaults', 'paused'], ['record', 'paused']])), 'BLOCKED')
        self.assertEqual(live.host_status(dict(
            quit_resets=[], qemu_exit=[['defaults', 0], ['record', 0]])), 'FAIL')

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
