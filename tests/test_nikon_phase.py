"""Check sign, first arm, cadence and current-vs-pipeline freshness independently."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from check_nikon_phase import timing
from check_nikon_live import clock_evidence


def ledger(ms):
    t = 39_500_000_000
    d = t+33_370_000+ms*1_000_000
    return ['z6ii: EMU_PAUSE_AT: pausing at virtual 10000 ms',
            'TP 38900000000 tg 12288 30736853', 'TP 38900000024 tg 12292 5111',
            'expeed6.keys: movie-record up at 39.100 s',
            f'PX 39500 phase {ms}', f'TP {t} arm 1088 1 {d}',
            f'TP {t+1000} raw 1', f'TP {d} sync 0 0',
            f'TP {d+33370000} sync 1 0', f'TP {d+35000000} arm 3072 8192 {d+36000000}',
            f'TP {d+36000000} sync 2 1', 'z6ii: EMU_PAUSE_AT: pausing at virtual 48000 ms']


class Phase(unittest.TestCase):
    def test_only_first_arm_moves(self):
        for ms in (-2, 2):
            lines = ledger(ms)
            self.assertEqual(clock_evidence(lines, 48, phase_ms=ms)['syncs'], 3)
            for wrong in (0, -ms):
                with self.assertRaisesRegex(ValueError, 'start timer'):
                    clock_evidence(lines, 48, phase_ms=wrong)
            r = lines[8].split()
            r[1] = str(int(r[1])+ms*1_000_000)
            lines[8] = ' '.join(r)
            with self.assertRaisesRegex(ValueError, 'sync deadline'):
                clock_evidence(lines, 48, phase_ms=ms)

    def test_pipeline_age_is_not_an_actual_read(self):
        jobs = {k: dict(time=t) for k, t in enumerate((1000, 33371000, 66741000))}
        lines = ['PX 0 phase -2', 'TP 1 arm 1088 1 31370001', 'TP 2000 iip 1 0', 'TP 33372000 iip 2 0']
        frames = [dict(sync_ns=31370001, status='older'),
                  dict(sync_ns=64740001, status='current', raw_ns=33371000,
                       source_fe=2, w1_ns=33372000, newer_raw_at_sync=0)]
        result = timing(lines, jobs, frames, -2)
        self.assertEqual((result['pipeline_newest'], result['current_and_newest']), (2, 1))
        with self.assertRaisesRegex(ValueError, 'phase marker'):
            timing(lines[1:], jobs, frames, -2)
        altered = deepcopy(frames)
        altered[1]['sync_ns'] += 1
        with self.assertRaisesRegex(ValueError, 'changed cadence'):
            timing(lines, jobs, altered, -2)
