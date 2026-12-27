import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import trace_nikon_mode_color as color


def refresh(t, n, work=0x1000):
    return dict(t=t, tag='refresh', frame34=[0x400, n, 10], regs=[work], cpu=0)


def initialize(t, work=0x1000):
    regs = [0]*15
    regs[3], regs[12], regs[14] = work+0x3c28, work+0x21c, 0x102d4921
    return dict(t=t, tag='rgb_init', cpu=0, regs=regs)


class ModeColorTests(unittest.TestCase):
    def test_selected_or_skipped_is_not_f1(self):
        for rows in ([], [refresh(1, 1)], [refresh(1, 1), refresh(2, 2), initialize(3)]):
            with self.assertRaisesRegex(ValueError, 'no F1'):
                color.refresh_order(rows, 'C1.70')

    def test_work_reuse_and_missing_init(self):
        rows = [refresh(1, 1), initialize(2), refresh(3, 2), refresh(4, 3), initialize(5)]
        self.assertEqual(color.refresh_order(rows, 'C1.70')[1], [1, 3])
        for extra in (initialize(6), refresh(6, 1), refresh(6, 5)):
            with self.assertRaises(ValueError):
                color.refresh_order(rows+[extra], 'C1.70')
        with self.assertRaisesRegex(ValueError, 'foreign'):
            color.refresh_order([rows[0], initialize(2, 0x2000)], 'C1.70')

    def test_preview_after_stop_cannot_supply_recording(self):
        start = dict(t=2, tag='accepted')
        end = dict(t=4, tag='finished')
        recording = [refresh(1, 1), start, refresh(3, 2)]
        scope, _, _ = color.mode_interval(recording+[end, refresh(5, 1)])
        self.assertEqual(scope, recording)
        with self.assertRaises(ValueError):
            color.mode_interval([start, end, refresh(5, 1)])


    def test_selected_pointer_and_caller_profile_must_agree(self):
        job = [0x1000, 0x2100, 0x1300, 1, 0x4500, 0x2100]
        profile = bytearray(20)
        profile[6], profile[14:17] = 1, bytes([24, 28, 24])
        source = b'STANDARD'+bytes(19)+bytes([140, 136, 132, 0, 0])
        color.check_cache(10, 0x3000, job, profile, source)
        for field in (1, 3, 4, 5):
            bad = job.copy()
            bad[field] += 1
            with self.assertRaises(ValueError):
                color.check_cache(10, 0x3000, bad, profile, source)
        profile[14:17] = bytes([12, 20, 20])
        with self.assertRaises(ValueError):
            color.check_cache(10, 0x3000, job, profile, source)

    def test_fresh_record_is_not_the_mode10_cache(self):
        job = [0x1000, 0x1024, 0x0f00, 0, 0x4500, 0]
        profile = bytearray(20)
        profile[6], profile[14:17] = 2, bytes([24, 20, 24])
        source = b'STANDARD'+bytes(19)+bytes([140, 136, 132, 0, 0])
        color.check_cache(29, 0x3000, job, profile, source)
        with self.assertRaises(ValueError):
            color.check_cache(10, 0x3000, job, profile, source)

    def test_clear_requires_call_work_and_all_64_bytes(self):
        frame = refresh(1, 1)
        frame['frame34'].extend([0, 0, 0, 0x4000])
        ctx, init = 0x8000, initialize(2)
        init['regs'][0] = ctx
        args = [ctx+0x3da0, 64, 0, 0, ctx]
        post = [ctx+0x3de0, 0, 0, 0, ctx]+[0]*9+[0x103628ad]
        fields = [ctx, 0x5500, 0, 0, 1, 0x121c, 0]
        image = bytes(0x342928)

        def verify(tag='clear', data=fields, raw=bytes(64)):
            call = tag, 3, dict(regs=args, cpu=0), None, None
            after = 'rgb', 4, dict(regs=post, cpu=0), data, raw
            color.check_rgb('C1.70', image, 10, frame, init, call, after)

        verify()
        for field in (1, 2, 3, 4, 5, 6):
            bad = fields.copy()
            bad[field] += 1
            with self.assertRaises(ValueError):
                verify(data=bad)
        with self.assertRaises(ValueError):
            verify(raw=bytes(63)+b'x')
        with self.assertRaises(ValueError):
            verify(tag='copy')
        frame['frame34'][1] = 2
        with self.assertRaises(ValueError):
            verify()

    def test_cpu1_later_null_is_not_a_second_upload(self):
        scope = [refresh(1, 1), initialize(2), refresh(10, 2), initialize(11)]

        def call(t, pointer):
            regs = [0]*15
            regs[1], regs[5], regs[14] = pointer, 0xc2376904, 0x102e74b9
            return ('cpu1', t, dict(regs=regs, upper=t+1), None, None)

        first, later = call(3, 0xc2376f1c), call(12, 0)
        self.assertEqual(color.cpu1([first, later], scope, 15, [5, 6]), 1)
        for calls in ([first], [first, call(12, 0xc2376f1c)], [call(3, 0), later]):
            with self.assertRaises(ValueError):
                color.cpu1(calls, scope, 15, [5, 6])
        with self.assertRaises(ValueError):
            color.cpu1([first, later], scope, 15, [12, 13])

    def test_factory_reuse_does_not_authorize_an_intervening_job(self):
        regs = [0]*15
        regs[4], regs[6], regs[8] = 0x9000, 0x5000, 10
        candidate = ('factory', 2, dict(regs=regs, upper=3, phase=3),
                     [0x9000, 1, 10, 0x5000, 1, 0x10000, 0, 0], bytes([128]*32))
        preview = ('factory', 5, None, [0x9000, 1, 29, 0x5000, 1, 1],
                   bytes(27)+bytes([140, 136, 132]))
        self.assertEqual(color.pending_ten([candidate, preview], 1, 4)['reused_lower'], 5)
        for tag in ('profile', 'job', 'refresh'):
            with self.assertRaises(ValueError):
                color.pending_ten([candidate, (tag, 3, None, None, None), preview], 1, 4)

    def test_archive_second_conversion_does_not_replace_first(self):
        first = refresh(9, 1)
        first['frame34'].extend([0, 0, 0, 0x4000])
        old = refresh(1, 25)
        record = 'LT profile 0 44f0 1 119ef678 84888c'
        lines = ['TP 2', record, 'TP 4', 'TP 5', record, 'TP 6', 'TP 9']
        self.assertEqual(color.entry_conversions(lines, [old, first], first, 'C1.70'),
                         [(2, 4), (5, 6)])
        with self.assertRaises(ValueError):
            color.entry_conversions(lines[2:], [old, first], first, 'C1.70')
