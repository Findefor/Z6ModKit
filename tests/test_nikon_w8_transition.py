import sys
import unittest
from pathlib import Path
from struct import pack

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_w8_transition import (compare_stop, correlate_stops, native_layout, pitch_witness,
                                       summarize, verify_plane_coverage, verify_post_stop)
from run_nikon_ddc import SCHEDULES, launch, request


def job(ns, raw, dev, pitch):
    return [f'TP {ns} raw {raw}', f'BY fe {raw} {dev} 15 2 3435200 0',
            f'VF {ns} job {raw} 0 3040 12 4 4 2014 1130 {pitch} ' + 'c'*64 + ' ' + 'd'*64,
            f'TP {ns} dev {dev} 123']


def live_track(start, stop):
    live = {'sink': 1, '0x161e': 1, '0x1620': 4, '0x1624': 4, '0x126d': 0,
            '0x16a5': 0, '0x1688': 0, '0x16bf': 0}
    return [{'tag': 'handler', 'time_ns': 1, 'state': {'report': [1, 18]}},
            {'tag': 'selector', 'time_ns': 2, 'state': {'value': 0}},
            {'tag': 'accepted', 'time_ns': start, 'state': live},
            {'tag': 'finished', 'time_ns': stop, 'state': live}]


class W8TransitionTest(unittest.TestCase):
    def test_return_requires_same_constructor_and_prior_plane_pair(self):
        desc = pack('<BB9H2I', 1, 2, 3024, 3024, 2014, 1130, 2014, 1130,
                    4, 4, 0, 0x1000, 0x343420).hex()
        pool = dict(tag='pool', time_ns=10, state=dict(mode=11, video=[4, 1, 4]))
        inputs = dict(mode=26, slot=123, video=[4, 1, 4], path=0, flags=5, depth=0)
        inputs['0x16a5'] = 0
        gate = dict(tag='w8_gate', time_ns=20, cpu=1, state=inputs)
        returned = dict(tag='w8', time_ns=30, cpu=1,
                        state={'mode': 26, 'slot': 123, '0x16a5': 0, 'descriptor': desc})
        job_row = dict(time_ns=40, pitch=3024)
        store = dict(job_row, y='1000', c='343420', rows=[1130, 565])
        good = [pool, gate, returned]
        observed = native_layout(good, [job_row], [store], True)
        self.assertEqual(observed['epochs'][0]['inputs'], [[0, 5, 0]])
        self.assertEqual(observed['epochs'][0]['stores'], 1)
        for bad in ([pool, returned], [dict(gate, time_ns=5), pool, returned],
                    [pool, dict(gate, cpu=0), returned],
                    [pool, dict(gate, state=dict(inputs, slot=124)), returned],
                    [pool, dict(gate, state=dict(inputs, flags=1)), returned],
                    good+[dict(pool, time_ns=35)]):
            with self.assertRaises(ValueError):
                native_layout(bad, [job_row], [store], True)
        for bad_store in (dict(store, time_ns=29), dict(store, c='343421'), dict(store, pitch=2016)):
            with self.assertRaises(ValueError):
                native_layout(good, [job_row], [bad_store], True)
        second = dict(returned, time_ns=35, state=dict(returned['state'], slot=124, descriptor=pack(
            '<BB9H2I', 1, 2, 3024, 3024, 2014, 1130, 2014, 1130, 4, 4, 0, 0x2000, 0x344420).hex()))
        pair = [pool, returned, second]
        other = dict(store, y='2000', c='344420')
        for stores in ([store], [other, other], [store, dict(other, rows=[0, 0])]):
            with self.assertRaisesRegex(ValueError, 'incomplete native FHD pair'):
                verify_plane_coverage(native_layout(pair, [job_row], stores, False)['epochs'])
        verify_plane_coverage(native_layout(pair, [job_row], [other, store], False)['epochs'])

    def test_only_hold_schedule_opens_state_probe_runner(self):
        absent_master = Path(__file__).with_suffix('.nonexistent')
        args = ('C1.70', absent_master, None, None, 'late', 'record', request(1, 10, 'off'))
        with self.assertRaises(FileNotFoundError):
            launch(*args, observer='state', schedule='stop_32')
        with self.assertRaises(FileNotFoundError):
            launch(*args, observer='state', schedule='half')
        with self.assertRaisesRegex(ValueError, 'schedule requires REC observer'):
            launch(*args, observer='state', schedule='stop_63')

    def test_timing_join_requires_all_typed_stops_in_order(self):
        sites = {'fields': 100, 'selector': 200}
        log = ['TP 10 stop 0 200 0', 'TP 12 stop 0 100 7', 'TP 20 stop 1 100 0']
        rows = [['selector', 0, {'value': 0}], ['fields', 1, {'preset': [1, 123]}]]
        timed = correlate_stops(log, rows, sites)
        self.assertEqual([(r['tag'], r['time_ns'], r['cpu']) for r in timed],
                         [('selector', 10, 0), ('fields', 20, 1)])
        with self.assertRaisesRegex(ValueError, 'coverage/order'):
            correlate_stops(log, list(reversed(rows)), sites)
        with self.assertRaisesRegex(ValueError, 'coverage/order'):
            correlate_stops(log[:-1], rows, sites)

    def test_a_wide_job_is_not_a_wide_store(self):
        lines = job(50, 1, 5, 2016) + ['VF 50 store 5 0 1000 22d2c0 2016 2014 1130 565']
        lines += ['TP 75 sync 0 0 0 8207', 'TP 125 sync 1 1 0 8207']
        lines += job(130, 2, 6, 2016) + job(160, 3, 7, 3024)
        timeline = live_track(30, 110)
        decoded = pitch_witness(lines, False)
        result = dict(movie=True, timeline=timeline, **summarize(*decoded, timeline))
        self.assertEqual(result['first_wide_job']['develop'], 7)
        self.assertIsNone(result['first_wide_store'])
        with self.assertRaisesRegex(ValueError, 'missing or misplaced widening'):
            verify_post_stop(result)
        lines.append('VF 161 store 7 0 1000 343420 3024 2014 1130 565')
        tracked = dict(movie=True, timeline=timeline, **summarize(*pitch_witness(lines, False), timeline))
        verify_post_stop(tracked)
        timeline[1]['state']['value'] = 1
        with self.assertRaisesRegex(ValueError, 'not the live class-1'):
            verify_post_stop(tracked)
        lines[-1] = 'VF 161 store 6 0 1000 343420 3024 2014 1130 565'
        with self.assertRaisesRegex(ValueError, 'unbound FHD W8 store'):
            pitch_witness(lines, False)

    def test_a_delayed_button_does_not_prove_a_held_recording(self):
        setup = dict(build='C1.70', binary='same', observer='state', medium='record',
                     settings=[], initial={}, bars='1', dump_w1=True, movie=True,
                     phase_counts={'record': {2016: 1}}, record_stores={2016: 2})
        timeline = live_track(10, 20)
        normal = dict(setup, keys=SCHEDULES['normal'], start=timeline[2], stop=timeline[3], timeline=timeline,
                      avc_end={'time_ns': 30}, last_narrow_job={'time_ns': 40},
                      last_narrow_record_write_job={'time_ns': 15},
                      first_wide_job={'time_ns': 50}, first_wide_store={'time_ns': 60}, pivots=[3024])
        delayed = dict(normal, keys=SCHEDULES['stop_32'], stop=dict(timeline[3], time_ns=45),
                       movie=False, avc_end=None,
                       first_wide_job=None, first_wide_store=None, pivots=[])
        result = compare_stop(normal, delayed)
        self.assertFalse(result['narrow_active_at_baseline_widening'])
        self.assertFalse(result['closed_with_widening'])
        with self.assertRaisesRegex(ValueError, 'changed observer'):
            compare_stop(normal, dict(delayed, observer='fields'))
        for job_time, store_time, spans in ((71, 72, False), (55, 70, False), (55, 56, True)):
            track = live_track(10, 70)
            lines = job(15, 1, 5, 2016) + ['VF 15 store 5 0 1000 22d2c0 2016 2014 1130 565']
            lines += job(job_time, 2, 6, 2016) + [f'VF {store_time} store 6 0 1000 22d2c0 2016 2014 1130 565']
            test = dict(delayed, timeline=track, **summarize(*pitch_witness(lines, False), track))
            self.assertEqual(compare_stop(normal, test)['narrow_active_at_baseline_widening'], spans)
