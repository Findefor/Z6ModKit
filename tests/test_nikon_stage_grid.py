"""Public timer, identity, queue and negative controls. No camera inputs."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_stage_grid as grid
from run_nikon_hold_origin import time_push


class StageGridTests(unittest.TestCase):
    def test_exact_milliseconds_and_no_packet_for_empty_timers(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/'block'
            data = bytearray(256)
            data[:3] = bytes([9, 2, 4])
            data[8] = 3
            data[-1] = 255-sum(data)
            path.write_bytes(data)
            spec = f'{path}@11.6+2'
            baseline = time_push(spec, 31600)[1]
            for t in range(31800, 31901):
                _, rows = time_push(spec, t)
                self.assertEqual([r[0] for r in rows if r not in baseline], [t*1_000_000])
            for t in (31600, 31800, 31900, 32100):
                self.assertEqual(time_push(spec, t)[1][10][0], t*1_000_000)
            for name, (due, plan) in grid.ARMS.items():
                text, rows = time_push(spec, due, timers=plan)
                self.assertEqual(rows, time_push(spec, due)[1])
                self.assertEqual(text.count('grid-empty@'), len(plan)-1)
                self.assertIn(f'{path}@{due//1000}.{due%1000:03d}', text)
            for bad in ((31900, 31800), (31800, 31800), (31900,)):
                with self.assertRaises(ValueError):
                    time_push(spec, 31800, timers=bad)

    def test_clock_manifest_and_due(self):
        fixture = dict(arm='C', slots_ms=[31800, 31900], deadline_ms=31800,
                       icount='shift=3,sleep=off', quantum=None, watch=None)
        plan = grid.schedule(fixture, 'C', 'minimal')
        for wrong in [dict(quantum='0'), dict(watch='1'), dict(icount='shift=4'),
                      dict(deadline_ms=318), dict(slots_ms=[31900, 31800])]:
            with self.assertRaises(ValueError):
                grid.schedule(dict(fixture, **wrong), 'C', 'minimal')
        lines = ['GA 21 31800000000 0', 'GA 22 31900000000 1', 'GT 0 0',
                 'GR 0 31400000000 0 6250 0', 'GE 0 31800000000 1',
                 'GF 31800000000 31800000000 0', 'XQ 0 31800000000 due 3 3 31800000000 -',
                 'GR 1 31900000000 1 1 0', 'GF 31900000000 31900000000 1',
                 'GE 1 32400000000 1', 'GT 2 0']
        rr, probes, fires = grid.clocks(lines, plan, 'minimal')
        grid.check_fire(lines, fires, dict(due_ns=31800000000, id=3, rx_line=7))
        self.assertEqual([r[2] for r in rr], [0, 1])
        for i, bad in [(0, lines[1]), (2, 'GT 0 1'), (3, 'GR 0 31400000000 0 6250 1'),
                       (4, 'GE 1 31800000000 1'), (5, 'GF 31800000000 31800000001 0'),
                       (8, 'GF 31900000000 31900000000 0'), (10, 'GT 3 0')]:
            with self.assertRaises(ValueError):
                grid.clocks(lines[:i]+[bad]+lines[i+1:], plan, 'minimal')
        with self.assertRaises(ValueError):
            grid.check_fire(lines[:9]+[lines[6]], fires, dict(due_ns=31800000000, id=3, rx_line=7))
        with self.assertRaises(ValueError):
            grid.clocks(lines, plan, 'tasks')

    def test_callback_time_is_a_floor_for_next_rr_start_or_end(self):
        plan = [(31800000000, 0), (31900000000, 1)]
        lead = ['GA 21 31800000000 0', 'GA 22 31900000000 1', 'GT 0 0',
                'GR 0 31400000000 0 6250 0']
        fire = ['GF 31800000000 31800000000 0', 'XQ 0 31800000000 due 3 3 31800000000 -']
        tail = ['GF 31900000000 31900000000 1', 'GE 1 32400000000 1', 'GT 2 0']
        def validate(lines):
            _, _, fires = grid.clocks(lines, plan, 'minimal')
            grid.check_fire(lines, fires, dict(due_ns=31800000000, id=3, rx_line=7))
        for t in (31799500000, 31800000000):
            variants = [
                lead + ['GE 0 31799000000 1'] + fire + [f'GR 1 {t} 1 1 0'] + tail,
                lead + fire + [f'GE 0 {t} 1', 'GR 1 31900000000 1 1 0'] + tail,
            ]
            for name, rows in zip(('GR', 'GE'), variants):
                with self.subTest(boundary=name, t=t):
                    if t == 31800000000:
                        validate(rows)
                    else:
                        with self.assertRaisesRegex(ValueError, 'clock moved backwards'):
                            validate(rows)

    def test_nested_flag_wait_is_not_an_index_or_a_sighting(self):
        rr = [[i, i*10, 0, 1, 0, i*10+5, 0] for i in range(4)]
        rows = [SimpleNamespace(seq=i, run=i, line=i, cpu=0, waiter=9, current=9 if i in (0, 3) else 4,
                                nested=0x10001a6, nested_full=0x10001a6, waitid=0x10001a6,
                                nested_bits=0 if not i else 128, sp=500, mode=1, state=2 if i == 1 else 1,
                                pc=pc, lr=105, r0=r0, r1=128, r2=1, r3=1, r4=1032, mask=128)
                for i, (pc, r0) in enumerate([(100, 0x10001a6), (200, 9), (204, 1), (104, 0)])]
        def check(data):
            return grid.nested_waits(data, dict(wait=100, wake=200), 9, 1000, rr)
        self.assertEqual(check(rows)[0]['duration_ns'], [25, 35])
        for i, field, value in [(0, 'r0', 0x20001a6), (1, 'state', 1), (1, 'r4', 1000),
                                (1, 'mask', 32), (1, 'r2', 17), (2, 'state', 2),
                                (2, 'waitid', 0x20001a6), (3, 'sp', 501), (3, 'current', 4)]:
            mutant = deepcopy(rows)
            setattr(mutant[i], field, value)
            with self.assertRaises(ValueError):
                check(mutant)
        with self.assertRaises(ValueError):
            check([rows[0], rows[3]])
        for field in ('cpu', 'current', 'sp'):
            changed = deepcopy(rows)
            setattr(changed[2], field, 17)
            with self.assertRaises(ValueError):
                check(changed)
        interrupted = deepcopy(rows[1])
        interrupted.seq = 0.5
        interrupted.pc = 300
        check(rows[:1]+[interrupted]+rows[1:])
        interrupted.state = 1
        with self.assertRaisesRegex(ValueError, 'contradictory'):
            check(rows[:1]+[interrupted]+rows[1:])

    def test_tcb_and_full_nested_object_must_survive_interruption(self):
        p = SimpleNamespace(tbase=1, count=2, waiter=3, tid=0x10000dc, user_top=0, system_top=500,
                            waitspec=4, flag=6, id=7, full=7, nested=0x10001a6,
                            nested_full=0x10001a6, saved_sp=400)
        for k in ('tid', 'waiter', 'nested', 'nested_full', 'tbase', 'system_top'):
            other = deepcopy(p)
            setattr(other, k, getattr(other, k) + 0x1000000)
            with self.assertRaises(ValueError):
                grid.task_identity([p, other, p], True)
        grid.task_identity([p, p], True)

    def test_work_fifo_wrap_and_slot(self):
        pc = {k: v[0] for k, v in grid.phase.SITES.items()}
        base = 0xc23d9f14
        rows, lines = [], []
        for i, (name, count, head, r0) in enumerate([('put', 0, 59, base), ('ack', 1, 59, 1),
                                                     ('get', 0, 0, base+24+59*92)]):
            p = SimpleNamespace(**dict.fromkeys(grid.FIELDS, 0))
            vars(p).update(line=len(lines), pc=pc[name], used=count, front=head, base=base+24,
                           capacity=60, stride=92, mutex=0x1000048, r0=r0, r1=123, r2=92, r4=123, run=i)
            rows.append(p)
            lines += ['GP', f'XP {i} '+' '.join(f'{getattr(p, k):x}' for k in grid.FIELDS[:12])+' 7b 0']
        def check():
            return grid.work_queue(grid.phase.Trace('C1.70', lines),
                                   [[i, i*10, 0, 0, 0, i*10+5] for i in range(3)], rows)
        self.assertEqual(check()['jobs'][0]['slot'], 59)
        rows[-1].front = 1
        with self.assertRaises(ValueError):
            check()
        rows[-1].front = 0
        lines[-1] = lines[-1][:-1]+'1'
        with self.assertRaises(ValueError):
            check()

    def test_paired_ignores_only_selected_observer(self):
        def guest(name, observation, rr='GR good'):
            row = dict(log=name, level=name, files={'ddc': 1})
            return row, ['TP ok', rr, observation], [], dict(log=name, inputs={'binary': name})
        plain, observed = guest('minimal', 'GT a'), guest('tasks', 'GP b')
        grid.paired(plain, observed)
        for peer in (plain, guest('tasks', 'XP foreign'), guest('tasks', 'GP b', 'GR changed')):
            with self.assertRaises(ValueError):
                grid.paired(plain, peer)

    def test_pcm_is_separate_from_close_and_avc_end(self):
        video = dict(samples=150, presented=149, stts=[[150, 1001]], timescale=30000, pcm=None)
        cap = dict(result=dict(stop_ns=100), hpd_phase=dict(close=dict(stages=[('close', 200)], mov=video),
                   avc=dict(sync=dict(coverage='INCOMPLETE', end='not_registered'))))
        result = grid.media(cap)
        self.assertEqual((result['close'], result['movie'], result['pcm']), ('PASS', 'PASS', 'FAIL'))
        self.assertEqual(result['avc_end']['sync'], 'not_registered')
        cap['hpd_phase']['close'] = dict(stages=[], mov=None)
        self.assertEqual(grid.media(cap)['pcm'], 'BLOCKED')


if __name__ == '__main__':
    unittest.main()
