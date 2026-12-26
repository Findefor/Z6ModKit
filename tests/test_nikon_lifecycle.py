"""Public counterexamples for the profile lifecycle joins."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_lifecycle as life
from run_nikon_lifecycle import source


class TestLifecycle(unittest.TestCase):
    def test_rgb_after_link_not_just_after_chooser(self):
        rows = [dict(tag=k, t=t) for k, t in [('profile', 10), ('0x3300', 20), ('selector', 25)]]
        def verify(lo, hi, off_end=5):
            life.check_loads([(1, off_end, 'off'), (lo, hi, 'nlog')], 'nlog', rows, 'Q', [])
        verify(30, 40)
        for times in [(12, 15), (19, 21), (21, 24), (25, 30), (30, 40, 11)]:
            with self.assertRaises(ValueError):
                verify(*times)

    def test_early_log_must_be_complete_before_key_and_job(self):
        rows = [dict(tag=k, t=t) for k, t in [('0x3300', 6), ('selector', 7), ('profile', 8), ('key', 12)]]
        loads = [(1, 5, 'off'), (9, 11, 'nlog')]
        life.check_loads(loads, 'nlog', rows, 'E', [['VF', '13']])
        with self.assertRaisesRegex(ValueError, 'first job'):
            life.check_loads(loads, 'nlog', rows, 'B', [['VF', '10']])
        rows[-1]['t'] = 10
        with self.assertRaisesRegex(ValueError, 'first key'):
            life.check_loads(loads, 'nlog', rows, 'E', [['VF', '13']])

    def test_matched_inputs(self):
        base = {str(n): str(n) for n in range(8)}
        base['card.img'] = 'card'
        arms = {a: dict(base, **{'flash.img': 'off' if a in 'WX' else 'hlg' if a == 'H' else 'nlog'})
                for a in life.ARMS}
        life.compare(arms)
        for key in ('A', 'D', 'H', 'X'):
            changed = deepcopy(arms)
            changed[key]['3'] = 'another-scene'
            with self.assertRaises(ValueError):
                life.compare(changed)
        arms['X']['flash.img'] = 'hlg'
        with self.assertRaises(ValueError):
            life.compare(arms)

    def test_write_needs_same_cpu_step_and_matching_cell(self):
        cfg = life.markers(0, 'D')
        cell = 0xc253db24
        regs = [cell, 1, 0, 0, 1]+[0]*10+[life.CELL+2]
        state = dict.fromkeys(life.WATCH, 0)
        state.update({'regs': regs, 'r1': 1, '0x16a5': 1})
        trace = [['0x16a5', cell, state]]
        lines = [f'TP {t} stop {cpu} {life.CELL+2*step} {step*7}'
                 for t, cpu, step in [(100, 1, 0), (108, 1, 1), (20*life.NS, 0, 0), (20*life.NS+8, 0, 1)]]

        def check(data):
            return life.bind(data, trace, cfg, {'0x16a5': cell}, [['key4', 1, life.CELL+2, 0, 1]])

        self.assertEqual(check(lines)[0]['t'], 100)
        bad = lines.copy()
        bad[1] = bad[1].replace('stop 1', 'stop 0')
        with self.assertRaises(ValueError):
            check(bad)
        state['0x3300'] = 1
        with self.assertRaises(ValueError):
            check(lines)
        state['0x3300'] = 0
        regs[2] = 1
        with self.assertRaises(ValueError):
            check(lines)

    def test_pending_prefix_and_actual_copy(self):
        pool, buf = 0xc1866cd4, 0xc23b761c
        prefix = [0x11906fa0]+list(range(18))
        full = prefix+list(range(18, 215))
        shared = dict(pending=full, n=216)
        schedule = dict(shared, regs=[0]*14+[0x103e8efd])
        transfer = dict(shared, regs=[buf+0x80c, buf, 864])
        copied = dict(shared, regs=[216, 0, 0, 0, 0, pool, 0], copylist=full)
        work = dict(regs=[0]*5+[pool], list=full, n=0, pending=[])
        args = [shared, schedule, transfer, copied, work]
        life.copy_list(0, True, prefix, *args)
        for n, k, v in [(2, 'regs', [buf+0x80c, buf, 860]), (3, 'copylist', full[::-1]),
                        (4, 'list', full[:-1]), (4, 'n', 216)]:
            changed = deepcopy(args)
            changed[n][k] = v
            with self.assertRaises(ValueError):
                life.copy_list(0, True, prefix, *changed)
        with self.assertRaises(ValueError):
            life.copy_list(0, True, prefix[::-1], *args)

    def test_pending_fields_follow_observer(self):
        tags = ('resolved', 'resolve', 'scheduler_in', 'scheduler_gate', 'phase',
                'schedule', 'transfer', 'transferred', 'worklist', 'dirty_notify',
                'gate_skip', 'mask_clear', 'profile')
        cpu = SimpleNamespace(read_memory=lambda address, size: bytes(size))
        for mode in ('', '1', '2', '3', '4', '5'):
            namespace = {}
            exec(source(mode), namespace)
            for tag in tags:
                row = dict(tag=tag)
                namespace['observe33'](SimpleNamespace(tag=tag), row, lambda n: 0,
                                       lambda address, size=4: 0, cpu, 0, {})
                life.check_pending([row], bool(mode))
                if mode and tag in tags[:10]:
                    for missing in (('n',), ('pending',), ('n', 'pending')):
                        damaged = dict(row, pending=[1])
                        for key in missing:
                            del damaged[key]
                        with self.assertRaises(ValueError):
                            life.check_pending([damaged], True)
                else:
                    with self.assertRaises(ValueError):
                        life.check_pending([dict(row, n=0, pending=[])], bool(mode))

    def test_pending_capacity_is_not_an_empty_queue(self):
        for count in (0, 19, 210, 216, 515, 516, 0xffffffff):
            pending = [0]*count if count <= 515 else []
            row = dict(tag='phase', n=count, pending=pending)
            life.check_pending([row], True)
            with self.assertRaises(ValueError):
                life.check_pending([dict(row, pending=pending+[1])], True)
        for count in (-1, True, 0x100000000, '0'):
            with self.assertRaises(ValueError):
                life.check_pending([dict(tag='phase', n=count, pending=[])], True)

    def test_observer_variants(self):
        for mode in ('', '2', '3', '4', '5'):
            script = source(mode)
            compile(script, 'observer', 'exec')
            self.assertEqual('if tag in deferred' in script, mode == '5')
        self.assertNotEqual(life.markers(0, 'R'), life.markers(1, 'R'))

    def test_worker_must_read_the_produced_slot(self):
        names = ('dirty_notify', 'dirty_test', 'dirty_push', 'ring_store', 'ring_count',
                 'ring_get', 'ring_call', 'dirty_worker', 'scheduler_in')
        base, worker = 0xc23e3344, 0x103ee303
        slot = base+36*79
        rows = [dict(tag=name, t=i, regs=[0]*16, cpu=int(i >= 5), phase=6)
                for i, name in enumerate(names)]
        dirty, test, push, store, count, get, call, work, enter = rows
        dirty['regs'][13] = 0x58
        test['regs'][0] = 15
        push['regs'][0] = worker
        push['ring'] = store['ring'] = [base, 0, 79, 0, 0]
        store['regs'][0] = 79*9
        store['regs'][4:6] = [base, worker]
        store['regs'][8] = 1
        count['regs'][0] = 1
        count['ring'] = [base, 0, 79, worker, worker]
        get.update(entry=worker, ring=[base, 0, 0, 0, 0])
        get['regs'][0] = slot
        call['regs'][:2] = work['regs'][:2] = [slot+4, worker]
        self.assertEqual(life.ring(rows, 0), 79)
        for index, key, value in [(5, 'entry', worker-4), (7, 'cpu', 0), (6, 't', 1),
                                  (4, 'ring', [base, 0, 79, worker, 0])]:
            changed = deepcopy(rows)
            changed[index][key] = value
            with self.assertRaises(ValueError):
                life.ring(changed, 0)
        get['regs'][0] -= 36
        with self.assertRaises(ValueError):
            life.ring(rows, 0)
