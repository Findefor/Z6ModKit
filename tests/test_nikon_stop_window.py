"""Public controls for pre-dispatch visibility and the one-ms service fork."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_stop_window as window
from check_nikon_stop_window import grid, source


class WindowTest(unittest.TestCase):
    def test_separate_intervals_or_same_guest_line_evidence(self):
        a = dict(ns=[10, 20])
        b = dict(ns=[15, 25])
        self.assertEqual(window.relation(a, b), 'UNKNOWN')
        self.assertEqual(window.relation(dict(a, line=7), dict(b, line=6)), 'AFTER')
        self.assertEqual(window.relation(a, dict(ns=[21, 22])), 'BEFORE')
        self.assertEqual(window.relation(a, dict(ns=[20, 25])), 'UNKNOWN')

    def test_exclude_plan_but_not_early_clock_drift(self):
        def stamp(armed, trace):
            return window.prefix([f'GA 0 31800000000 {armed}', trace,
                                  f'GF 31800000000 31800000000 {armed}'], 31800)
        self.assertEqual(stamp(0, 'TP 1'), stamp(1, 'TP 1'))
        self.assertNotEqual(stamp(0, 'TP 1'), stamp(1, 'TP 2'))
        self.assertNotEqual(stamp(0, 'RK 1'), stamp(1, 'RK 2'))
        with self.assertRaises(ValueError):
            window.prefix([], 31800)

    def test_timer_sets_are_not_interchangeable(self):
        for due in window.WINDOW:
            arm = f'W{due}'
            spec = dict(arm=arm, slots_ms=list(window.WINDOW), deadline_ms=due,
                        icount='shift=3,sleep=off', quantum=None, watch='1')
            plan = grid.schedule(spec, arm, 'waits')
            self.assertEqual([t for t, empty in plan if not empty], [due*1000000])
            for old in (grid.FINE, (31800, 31900)):
                with self.assertRaises(ValueError):
                    grid.schedule(dict(spec, slots_ms=list(old)), arm, 'source')

    def test_visible_dequeue_needs_the_actual_dispatch(self):
        pc = {k: v[0] for k, v in grid.phase.SITES.items()}
        base = 0xc23d9f14
        def replay(cpu=1, used=0, head=0, dispatch=True, address=base+24+59*92):
            rows, lines = [], []
            events = [('put', 0, 59, base, 0), ('ack', 1, 59, 1, 0), ('post', used, head, 0, cpu)]
            if dispatch:
                events.append(('get', 0, 0, address, 0))
            for i, (name, count, front, r0, c) in enumerate(events):
                p = SimpleNamespace(**dict.fromkeys(grid.FIELDS, 0))
                vars(p).update(line=len(lines), pc=pc[name], used=count, front=front, base=base+24,
                               capacity=60, stride=92, mutex=0x1000048, r0=r0, r1=123, r2=92,
                               r4=123, run=i, cpu=c)
                rows.append(p)
                lines += ['GP', f'XP {i} '+' '.join(f'{getattr(p, k):x}' for k in grid.FIELDS[:12])+' 7b 0']
            rr = [[i, i*10, r.cpu, 0, 0, i*10+5] for i, r in enumerate(rows)]
            return grid.work_queue(grid.phase.Trace('C1.70', lines), rr, rows)
        self.assertEqual(replay()['jobs'][0]['slot'], 59)
        for args in (dict(cpu=0), dict(used=1), dict(head=1), dict(dispatch=False), dict(address=base)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                replay(**args)

    def test_pending_delivery_is_not_a_parked_waiter(self):
        task = 0xc2c208d0
        sent = SimpleNamespace(line=3, bits=64, r4=0xc2c3ac88, full=0x10001a5)
        steps = dict(ready=dict(line=2), wait_return=dict(line=5))
        delivery = dict(tcb=task, task_id=0x10000dc, steps=steps, wake_mask=16, wait_mask=511)
        fields = grid.FIELDS+grid.EXTRA
        def gp(**kwargs):
            row = dict.fromkeys(fields, 0)
            row.update(waiter=task, tid=delivery['task_id'], state=1, waitid=sent.full, mode=33,
                       mask=511, bits=64, nested=source.NESTED, nested_full=source.NESTED,
                       flag=sent.r4, id=sent.full, full=sent.full)
            row.update(kwargs)
            return 'GP 0 0 '+' '.join(f'{row[k]:x}' for k in fields)
        def run(windowed=True, **kwargs):
            lines = ['']*4+[gp(**kwargs), '', gp(pc=grid.P['loop'][0], current=task, r4=0xc21de254, r0=448)]
            return source.service40(lines, [[0, 11, 0, 0, 0, 12]], 0, delivery, sent,
                                    dict(timeline=dict(setter=dict(line=7))), window=windowed)
        self.assertEqual(run()['observed_state'], 1)
        with self.assertRaises(ValueError):
            run(False)
        for change in (dict(bits=0), dict(waitid=source.NESTED), dict(mask=1), dict(mode=1)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                run(**change)
        steps['ready']['line'] = 4
        with self.assertRaises(ValueError):
            run()
