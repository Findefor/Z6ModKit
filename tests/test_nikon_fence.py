"""Synthetic mutation controls for notification/ownership joins."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_fence as fence


def hit(i, name, sp=1000, lr=1, **regs):
    values = [0]*13+[sp, lr]
    for key, value in regs.items():
        values[int(key[1:])] = value
    return fence.Hit(i, i, 0, name, values)


class Fence(unittest.TestCase):
    def test_irq_edge_is_not_a_wake(self):
        for build in fence.LINKS:
            pc = {k: a if build == 'C1.70' else b for k, a, b in fence.SITES}
            for grouped in (False, True):
                status, mask = (0x7fc, 0x7af) if grouped else (0x7bc, 0x7ab)
                tag = mask & 0x3f
                rows = [hit(0, 'irq', r0=0x20100000),
                        hit(1, 'ack', r0=0x20100000, r4=status, r6=0x71),
                        hit(2, 'acked', r0=0x20100000, r4=status, r6=0x71),
                        hit(3, 'dispatch', r0=0x41051003, r1=mask, r2=fence.LINKS[build][0]),
                        hit(4, 'bridge', 976, pc['dispatch']+3, r0=tag, r6=mask),
                        hit(5, 'listen', 976, pc['bridge']+3, r0=0x42193081, r1=tag, r2=pc['listen'] | 1),
                        hit(6, 'count_add', 960, r0=1, r4=0x164, r5=tag, r6=1),
                        hit(7, 'wake', 960, r0=0x100, r1=0x800000, r4=0x164, r5=tag, r6=1)]
                if grouped:
                    rows.extend([hit(8, 'unit', 960, r4=0x164, r5=tag, r6=1), hit(9, 'gate')])
                self.assertEqual(fence.interrupt(rows, pc, build, grouped), rows[7])
                with self.assertRaises(ValueError):
                    fence.interrupt(rows, pc, build, not grouped)
                for i, register in [(1, 4), (2, 6), (3, 1), (4, 14), (5, 2), (6, 0), (7, 1)]:
                    missing = deepcopy(rows)
                    missing[i].r[register] ^= 1
                    with self.assertRaises(ValueError):
                        fence.interrupt(missing, pc, build, grouped)

    def test_first_owner_can_return_after_the_other_cpu(self):
        pc = dict(callback=10, decode=20, one=30)
        rows = [hit(1, 'callback', r0=0x41a0008, r1=1000, r2=21),
                hit(2, 'decode', lr=13, r0=0x41a0008, r1=1000, r2=21),
                hit(3, 'one', 856, 13, r0=99, r1=1),
                hit(4, 'owner', 856, 35, r0=99, r1=1),
                hit(5, 'before', 840, r4=3, r5=99, r6=1),
                hit(6, 'after', 840, r4=2, r5=99, r6=1)]
        back = hit(9, 'back1', 856, r0=2, r5=99)
        self.assertEqual(fence.owner(rows, pc, rows[0], 99, 1, [back])[-1], back)
        for i, reg in [(1, 14), (2, 13), (3, 0), (4, 4), (5, 6)]:
            changed = deepcopy(rows)
            changed[i].r[reg] ^= 1
            with self.assertRaises(ValueError):
                fence.owner(changed, pc, rows[0], 99, 1, [back])
        back.cpu = 1
        with self.assertRaises(ValueError):
            fence.owner(rows, pc, rows[0], 99, 1, [back])

    def test_timing_control_requires_first_difference_at_ack(self):
        tick = 'TP 123 iip 15 0'
        first = 'FC 1 ack 0 0 0 0 7fc'+' 0'*10
        second = first.replace('7fc', '7bc')
        control = [tick, first]
        ref = ('', fence.digest('\n'.join(control).encode()), fence.digest(b'movie'))
        with patch.dict(fence.REFERENCE, {'C1.70': ref}):
            def compare(raw, baseline=control, movie=b'movie'):
                return fence.compare_control('run', raw, baseline, False, 'C1.70', movie)

            treatment = [tick, second]
            self.assertEqual(compare(treatment)['matched'], 1)
            for alt in (control, [tick, second.replace('ack', 'irq')], [tick+'0', second]):
                with self.assertRaises(ValueError):
                    compare(alt)
            with self.assertRaises(ValueError):
                compare(treatment, control+['TP 456 iip 16 0'])
            with self.assertRaises(ValueError):
                compare(treatment, movie=b'different')

    def test_no_partial_or_cross_build_store(self):
        tag = dict(pc=0x10308bb4, address=144, width=4, seq=12, cpu=1)
        e = hit(100, 'copy')
        fn = fence.ledger.source_writer
        self.assertEqual(fn({}, e, tag, 100, 0, 'C1.70'), 'overlap_pc_only')
        for change, build in (({'width': 2}, 'C1.70'), ({'address': 145}, 'C1.70'), ({}, 'C1.62')):
            with self.assertRaises(ValueError):
                fn({}, e, {**tag, **change}, 100, 0, build)

    def test_terminal_tail_proves_same_activation(self):
        lanes = [hit(i, 'lane', r1=3, r4=80, r5=k, r10=80+8*k)
                 for i, k in zip((1, 2, 3, 5, 6, 7), (2, 3, 1, 4, 5, 0))]
        scan = hit(8, 'all_done', r0=11, r4=80)
        tail = hit(9, 'tail', 1040, 77, r0=0x43080001, r1=80, r2=91)
        terminal = hit(10, 'terminal', 1040, 77, r0=0x43080001, r1=80, r2=91)
        member = hit(11, 'member', 1016, r4=55, r7=80, r8=99)
        gate = hit(4, 'gate', 952, r4=55)
        notify = hit(12, 'notify', 1016, r5=55, r7=80, r8=99)
        rows = [*lanes, scan, tail, terminal, member, notify]
        pc = dict(terminal=90)
        fence.graph(rows, gate, notify, 99, pc)
        for key in ('cpu', 'stack', 'lr', 'job', 'frame'):
            changed = deepcopy(rows)
            if key in ('cpu', 'stack'):
                for e in changed[5:7]:
                    if key == 'cpu':
                        e.cpu ^= 1
                    else:
                        e.r[13] += 8
            elif key == 'lr':
                changed[7].r[14] ^= 4
            else:
                changed[-1].r[7 if key == 'job' else 8] += 8
            with self.assertRaises(ValueError):
                fence.graph(changed, gate, changed[-1], 99, pc)

    def test_count_requires_exact_queue_not_just_success_branch(self):
        for pos, expected, wrong in ((4, 3, 1), (5, 4, 99)):
            e = hit(pos, 'depth', r0=expected, r1=123)
            fence.verify_depth(e, 123, [2, 4], [3, 4])
            with self.assertRaises(ValueError):
                fence.verify_depth(e, 456, [2, 4], [3, 4])
            e.r[0] = wrong
            with self.assertRaises(ValueError):
                fence.verify_depth(e, 123, [2, 4], [3, 4])

    def test_projection_preserves_ledger_positions(self):
        lines, hits = fence.project(['a', 'FC 1 gate'+' 0'*15, 'b'])
        self.assertEqual((lines, hits[0].pos, hits[0].cpu), (['a', 'b'], 1, 1))
        for bad in ['FC error', 'FC 1 copy', 'FC 2 copy'+' 0'*15, 'FC 0 unknown'+' 0'*15]:
            with self.assertRaises(ValueError):
                fence.project([bad])
