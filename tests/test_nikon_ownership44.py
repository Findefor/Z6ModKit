from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))

import check_nikon_ownership44 as owner


class OwnershipTests(unittest.TestCase):
    def test_overlap_does_not_move_the_coded_phase(self):
        def run(name, offset):
            return dict(build='C1.70', name=name, boot=name,
                        packets=[dict(active=n <= 51, n=n, target_turn=n+offset,
                                      verified=n+offset not in (4, 8), status='no_writer')
                                 for n in range(1, 61)])
        stock, log = run('170VA', 0), run('170V1R', 1)
        stock['packets'][3]['status'] = 'no_same_develop_store'
        overlap = owner.stock_overlap(stock, log)
        self.assertEqual(overlap['coded'], [])
        self.assertEqual(overlap['turn'], [4, 8])
        self.assertEqual(overlap['turn_kind'], [(8, 'no_writer')])
        self.assertEqual(len(overlap['turns']), 50)
        for patch in (dict(boot=log['boot']), dict(name='170V0'), dict(build='C1.62')):
            with self.assertRaises(ValueError):
                owner.stock_overlap(dict(stock, **patch), log)
        stock['packets'][51]['active'] = True
        with self.assertRaises(ValueError):
            owner.stock_overlap(stock, log)

    def test_active_prefix_does_not_borrow_drain(self):
        rows = [dict(n=n, presented=(n > 1), active=(n <= 60), raw=n, verified=(n <= 60))
                for n in range(1, 76)]
        metrics = owner.intervals(rows)
        self.assertEqual(metrics['common']['coded']['longest'], 51)
        self.assertEqual(metrics['common']['shown']['longest'], 50)
        self.assertEqual(metrics['active']['coded']['first_60'], 'PASS')
        self.assertEqual(metrics['active']['shown']['first_60'], 'INSUFFICIENT')
        rows[64]['active'] = True
        with self.assertRaises(ValueError):
            owner.intervals(rows)

    def test_shape_is_not_an_address_match(self):
        ledger = owner.quartet.ledger
        build = 'C1.70'
        r = [0x81000000, 0, 0, 0, 0xc2c12300]
        shape = ledger.Event(20, 7, 0, 5, 0x10308a2a, r)
        src = ledger.Event(45, 50, 0, 12, 0x102ce544, r)
        tag = dict(seq=8, cpu=0, pc=shape.pc, address=r[4]+44, width=4)
        w8 = dict(stamp=tag, src=src, obj=r[4], value=r[0])
        check = owner.quartet.source_kind
        self.assertEqual(check({7: shape}, shape, w8, build), ('stream', True))
        tag.update(pc=0x101170c4)
        with self.assertRaises(ValueError):
            check({7: shape}, shape, w8, build)
        tag.update(seq=22)
        self.assertEqual(check({7: shape}, shape, w8, build), ('unlink_pc_only', False))
        tag.update(pc=0x10370c42)
        self.assertEqual(check({7: shape}, shape, w8, build), ('overlap_pc_only', False))
        tag.update(width=2)
        with self.assertRaises(ValueError):
            check({7: shape}, shape, w8, build)

    def test_intervening_heap_store_is_unknown_not_repaired(self):
        ledger = owner.quartet.ledger
        before = ledger.Event(0, 60, 1, 13, 0x102bf7ce, [1, 0, 4, 0, 1, 0, 64])
        now = ledger.Event(3, 88, 1, 15, 0x103bf8d4, [1, 1, 0, 0x20102344, 64, 77, 9, 0, 1])
        def watch(seq, value=77):
            lines = ['', 'RU 102bf7d0 '+' '.join(['0']*5+[f'{value:x}']+['0']*9),
                     f'LS 88 44 {seq} 1 102bf7d0 44 4', '',
                     'RP 10 2344 4d 103bf8d4 1 1 0 20102344 40 4d 9 0 1']
            return list(owner.quartet.consecutive([before, now], lines))
        self.assertEqual(watch(61), [before, now])
        self.assertEqual(watch(87), [before])
        with self.assertRaises(ValueError):
            watch(60)
        with self.assertRaises(ValueError):
            watch(87, 78)

    def test_consumed_placement_is_not_queue_position(self):
        p = dict(n=1, q=3, load=20, di='H', slice='S', pair=['a', 'b'], program=[10, 11])
        s = dict(sample=1, source_read=1, slice='S', ns=20, presented=False)
        src = dict(index=0, verified=True, digest='H', load=20, writer=0, packet=3)
        rd = dict(time=20, pair=['a', 'b'], writer=0, programmed=[[10, 10], [11, 11]])
        times = dict(start=5, key=21)
        args = [p, s, src, times, rd]
        self.assertTrue(owner.link(*args))
        for i, patch in [(0, dict(q=1)), (0, dict(pair=['a', 'c'])), (0, dict(program=[9, 11])),
                         (1, dict(source_read=2)), (1, dict(slice='other')), (2, dict(writer=1)),
                         (2, dict(digest='')), (3, dict(key=20)), (4, dict(time=21))]:
            bad = args.copy()
            bad[i] = dict(args[i], **patch)
            with self.assertRaises(ValueError):
                owner.link(*bad)
        self.assertFalse(owner.link(p, s, dict(src, verified=False), dict(times, key=20), rd))

    def test_turn_is_not_evidence_of_a_completed_write(self):
        lines = ['TP 10 raw 1']
        for win, val in ((1, '8d000000'), (8, 'c2d11e09')):
            mmio = 0x2200+4*win
            args = [win, 0, 0, 0x20100000+mmio, 0, int(val, 16), 9, 0x100]+[0]*7
            lines += [f'RP {10+win} {mmio:x} {val} 103bf8d4 '+' '.join(f'{v:x}' for v in args),
                      f'RS set {10+win} {mmio:x} 4 {val}']
        lines.append('RS take 20 0 1 0 8d000000 0 0 0 c2d11e09')
        args = [dict(publish=8, release=25, job='0x100'), 'C1.70', {3: dict(raw=1, stores=[])}, []]
        record, = owner.rows_for_job(lines, *args)
        self.assertFalse(record['completed'])
        for bad in [lines[:-1]+[lines[-1].replace('c2d11e09', 'edb82c00')],
                    [s.replace('c2d11e09', 'edb82c00') for s in lines],
                    [s.replace('103bf8d4', '103beb38') for s in lines],
                    lines+lines[-1:]]:
            with self.assertRaises(ValueError):
                owner.rows_for_job(bad, *args)
