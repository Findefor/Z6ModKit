"""No private inputs: mutation controls for the single-developer model."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_active as active
import run_nikon_active as run


def ledger():
    return [dict(sample=i+1, raw_ns=t, w1_ns=t+27000000, sync_ns=t+32000000, next_raw_period_ns=33356944,
                 age_ns=32000000, source_fe=i+45, develop=i+48, newer_raw_at_sync=0,
                 raw=str(i), diagnostic_sha256='w'+str(i), status='current')
            for i, t in enumerate([20, 33370020, 66726964])]


class Active(unittest.TestCase):
    def test_select_only_for_a_foreign_source(self):
        for mode in ('off', 'color', 'w8', 'route', 'handoff'):
            self.assertEqual(active.choose(mode, 'b', ['a', 'b']), 'b')
            self.assertEqual(active.choose(mode, '0', ['a', 'b']),
                             '0' if mode in ('off', 'color') else 'a')
        with self.assertRaises(ValueError):
            active.choose('route', 'c', ['a'])
        for bad in (None, '', 'other'):
            with self.assertRaises(ValueError):
                run.configure(bad)

    def test_cached_and_on_demand(self):
        bus = dict(cached=True, bytes=[5343106, 0, 0, 0, 0, 0, 0, 164696, 0],
                   consumers=[0, 256, 0, 5507546, 0])
        self.assertTrue(active.current_bus(bus))
        bus['cached'] = False
        self.assertFalse(active.current_bus(bus))
        bus['bytes'][7] = 164256
        bus['consumers'] = [0, 5507362, 0, 0, 0]
        self.assertTrue(active.current_bus(bus))
        bus['bytes'][0] -= 1
        self.assertFalse(active.current_bus(bus))

    def test_whole_stream_not_just_distinct_output(self):
        active.continuity(ledger())
        for change in (dict(status='foreign_w8'), dict(status='older'), dict(source_fe=49),
                       dict(develop=48), dict(raw='0'), dict(diagnostic_sha256='w0'),
                       dict(newer_raw_at_sync=2), dict(sync_ns=33370020), dict(w1_ns=33370020)):
            rows = ledger()
            rows[1].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                active.continuity(rows)
        rows = ledger()
        for k in ('raw_ns', 'w1_ns', 'sync_ns'):
            rows[-1][k] += 100000000
        with self.assertRaisesRegex(ValueError, 'discontinuous'):
            active.continuity(rows)

    def test_age_is_separate_from_pipeline_continuity(self):
        frames = ledger()
        self.assertEqual(active.fixed_age_gate(frames)['status'], 'PASS')
        self.assertEqual(active.age_gate(frames)['actual_period']['status'], 'PASS')
        self.assertEqual(active.age_gate(frames)['newest_raw_at_sync']['status'], 'PASS')
        for f in frames:
            f['sync_ns'] += 2500000
            f.update(age_ns=34500000, newer_raw_at_sync=1)
        active.continuity(frames)
        self.assertEqual(active.fixed_age_gate(frames), dict(status='FAIL', failed=[1, 2, 3], newer_raw=3))
        self.assertEqual(active.age_gate(frames)['actual_period']['failed'], [1, 2, 3])
        self.assertEqual(active.age_gate(frames)['newest_raw_at_sync']['failed'], [1, 2, 3])
        for f in frames:
            f['w1_ns'] += 6400000
        with self.assertRaises(ValueError):
            active.continuity(frames)

    def test_shorter_period_and_raw_order_are_not_fixed_age(self):
        frame = dict(sample=1, age_ns=33360000, next_raw_period_ns=33356944, newer_raw_at_sync=1)
        self.assertEqual(active.fixed_age_gate([frame])['status'], 'PASS')
        result = active.age_gate([frame])
        self.assertEqual(result['actual_period'], dict(status='FAIL', failed=[1], periods_ns=[33356944]))
        self.assertEqual(result['newest_raw_at_sync'], dict(status='FAIL', failed=[1]))
        # A same-nanosecond RAW emitted after sync isn't present at sync,
        # but the strict measured-period age boundary still fails.
        frame.update(age_ns=33356944, newer_raw_at_sync=0)
        result = active.age_gate([frame])
        self.assertEqual(result['actual_period']['status'], 'FAIL')
        self.assertEqual(result['newest_raw_at_sync']['status'], 'PASS')

    def test_register_hold_includes_drain(self):
        wide, narrow = active.PROFILES[3024], active.PROFILES[2016]
        jobs = {i: dict(pitch=2016 if i > 55 else 3024) for i in range(1, 58)}
        log = [f'AC job 55 3024 color {wide} {wide}',
               f'AC job 56 2016 color {narrow} {wide}', f'AC job 57 2016 color {narrow} {wide}']
        self.assertEqual(active.profile_history(log, jobs, 'color'), wide)
        for bad in (log[:-1], log + log[-1:], log[:2]+[log[2].replace(wide, narrow)],
                    [log[0].replace('color', 'off')]+log[1:]):
            with self.assertRaises(ValueError):
                active.profile_history(bad, jobs, 'color')

    def test_actual_target_and_both_stores(self):
        take = 'RS take 50 0 4 3 cc a a a a'
        row = 'AC row 50 7 4 a 100 cc'
        path = 'PX 0 path 4 1 cc dd 1920 1080 1920 1920'
        written = 'AC written 50 7 cc dd hash'
        planes = 'PX 0 w1 4 8 100 cc dd 0 0 2073600 1036800 y c'
        sync = 'TP 60 sync 0 0 0 15'
        load = 'AC load 60 0 0 cc dd 7 cc dd y c hash'
        lines = [take, row, path, written, planes, sync, load]
        stores = [dict(time=32, ring=i, rows=[1130, 565], y=y, c=f'{int(y, 16)+1130*2016:x}')
                  for i, y in enumerate(('100', '200'))]
        jobs = {7: dict(stores=stores, pitch=2016, time=32)}
        writes = [dict(develop=7, time=50, pair=['cc', 'dd'], bus=dict(turn=4, base='100'))]
        _, witness, reads = active.rows(lines, jobs, writes, 'route')
        self.assertEqual(witness, {7: 'hash'})
        self.assertEqual(reads, [(1, 0)])
        for bad in (lines[1:], lines[:3], [take, row.replace('100', '200'), *lines[2:]],
                    [take, row, written, path, planes, sync, load],
                    [take, row, path, planes, written, sync, load],
                    [take, row, path, written, sync, load, planes],
                    [*lines[:-1], 'TP 60 iip 4 0', load],
                    [take, row, path, written, planes, load, sync]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                active.rows(bad, jobs, writes, 'route')
        # Genuine color/off takes can fail to write; not every valid row is a W1.
        self.assertEqual(active.rows([take, row.replace('100', 'a')], jobs, [], 'off')[1], {})
        # The old scanner skipped the W8 mismatch because the row arrived late.
        writes[0]['bus']['base'] = '200'
        with self.assertRaises(ValueError):
            active.rows([take, path, written, planes, row, sync, load], jobs, writes, 'route')
        writes[0]['bus']['base'] = '100'
        stores[-1]['rows'][1] -= 1
        with self.assertRaises(ValueError):
            active.rows(lines, jobs, writes, 'route')

    def test_paired_mmio_mutation_is_not_a_valid_take(self):
        def stores(offset, y):
            return [f'RP 1 {offset} {y} 1000' + ' 0'*15, f'RS set 1 {offset} 4 {y}']
        take = ['TP 3 iip 0 0', 'RS take 3 0 1 0 10 0 0 0 20', 'TP 4 iip 1 0']
        rows = active.programmed_rows(stores('2204', '10')+stores('2220', '20')+take)
        self.assertEqual(rows[3]['W8']['value'], 32)
        for y, base in (('aa', '20'), ('10', 'bb')):
            lines = stores('2204', y)+stores('2220', base)+take
            active.avc.inputs.verify_timers(lines)
            with self.assertRaisesRegex(ValueError, 'programmed words'):
                active.programmed_rows(lines)

    def test_non_w1_chroma_overlap_on_actual_not_programmed_pair(self):
        load = 'AC load 6 0 0 1000 2000 7 800000 9ffe00 h i j'
        path = 'PX 0 path 4 3 1000 2000 1024 576 1024 1024'
        active.exclude_other_outputs([path, load])
        for base in ('800001', '9ffe01'):
            with self.assertRaisesRegex(ValueError, 'overlaps'):
                active.exclude_other_outputs([path.replace('2000', base), load])


class TransferOrder(unittest.TestCase):
    def test_receipt_must_follow_load_and_vcl_in_log_order(self):
        tick = 'TP 80 sync 2 0 0 15'
        load = 'AC load 80 2 8 a b 7 a b x y z'
        word = 'WB load 80 2 7 digest'
        nal = 'VF 80 nal 2 1 1 vcl'
        receipt = ['OW 81 status 3 65536', 'OW 82 ack 3 65536 65536']
        for span in ([tick, load, nal], [tick, load, word, nal]):
            active.transfer_order(span+receipt)
            for i in range(len(span)):
                with self.subTest(i=i), self.assertRaises(ValueError):
                    active.transfer_order(span[:i]+receipt+span[i:])
        with self.assertRaises(ValueError):
            active.transfer_order([tick, load, word.replace('80 2', '80 3'), nal])

    def test_w8_cannot_arrive_after_its_turn(self):
        dev = 'TP 40 dev 7 0'
        store = 'VF 40 store 7 0 100 200 2016 2014 1130 565'
        turn = 'TP 50 iip 3 0'
        active.transfer_order([dev, store, turn])
        for bad in ([store, dev, turn], [dev, turn, store],
                    [dev, store.replace('store 7', 'store 8'), turn]):
            with self.assertRaises(ValueError):
                active.transfer_order(bad)

    def test_written_cannot_follow_completion(self):
        written = 'AC written 50 7 cc dd hash'
        rest = ['VF taps 7', 'VF 50 eval 4 7 a 1', 'BY mem 4 7 a',
                'TP 50 w1 4 204 221', 'PX 0 w1 4 8 a cc dd']
        active.transfer_order([written]+rest)
        for i in range(1, len(rest)+1):
            with self.assertRaises(ValueError):
                active.transfer_order(rest[:i]+[written]+rest[i:])
