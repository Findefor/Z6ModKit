"""Public synthetic queue and UI controls. No guest captures or private images."""
from copy import deepcopy
from pathlib import Path
from struct import pack
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_exmcu_phase as prior
import check_nikon_stream_stop as stop
import nikon_stream_stop_probe as observer
import run_nikon_producer as producer


def row(t, tag, cpu=0, **regs):
    r = [0]*16
    for k, v in regs.items():
        r[int(k[1:])] = v
    return dict(t=t, tag=tag, cpu=cpu, tasks35=[[0x1010, 7], [0x1000, 6]], regs=r)


class TestStreamStop(unittest.TestCase):
    def test_injected_source_and_pinned_phase_sites(self):
        for name in ('source', 'helper', 'ready', 'movie', 'wrap', 'post', 'put', 'ack',
                     'get', 'prepare', 'choose', 'call', 'number', 'four', 'notify'):
            self.assertEqual(observer.SITES['s35_'+name], prior.SITES[name])
        with patch.object(producer, 'EXTRA', producer.EXTRA.copy()), patch.object(producer, 'source', producer.source):
            observer.install(producer)
            code = producer.source()
            compile(code, 'observer', 'exec')
            self.assertIn("self.tag == 'accepted' and stop_sites", code)
            with self.assertRaisesRegex(ValueError, 'duplicate'):
                observer.install(producer)

    def test_full_queue_copy_and_wraparound(self):
        for i in (0, 1):
            cb = prior.SITES['stage'][i]+1
            q = (0xc23d9f14, 0xc23d7274)[i]
            lr = prior.SITES['call'][i]+5
            common = dict(r4=cb, r5=2, r6=0x100, r13=0x90)
            rows = [
                dict(row(1, 's35_post', r0=cb, r1=0x100, r2=2, r13=0x100, r14=lr), data35='0004'),
                row(2, 's35_put', r0=q, r1=0x90, r2=0x5c, **common),
                row(3, 's35_ack', r0=1, **common),
                row(4, 's35_signal', r0=q-44, r1=1, **common),
                row(5, 's35_receive', r0=q),
                row(6, 's35_get', r0=q+24, r1=cb),
                row(7, 'phase', r0=q+24, r1=cb, r14=prior.SITES['get'][i]+3, r15=cb-1),
            ]
            for r, (n, head) in zip(rows[1:], [(1, 59), (2, 59), (2, 59), (1, 0), (0, 1), (0, 1)]):
                r['queue35'] = [q+24, 0x5c, 60, n, head]
                r['job35'] = pack('<IIH82x', cb, 0, 0x400).hex()

            def run(trace):
                return stop.stage_job(trace, i, trace[-1], b'\0\4', lr, 0)

            self.assertEqual(run(rows)[2]['t'], 3)
            for index, field, value in [(0, 'data35', '0400'), (2, 'cpu', 1), (2, 't', 0),
                                        (3, 'tasks35', [[0x1010, 8], [0x1000, 6]]),
                                        (4, 'queue35', [q+24, 0x5c, 60, 1, 3]),
                                        (5, 'job35', rows[5]['job35'][:-2]+'ff')]:
                bad = deepcopy(rows)
                bad[index][field] = value
                with self.assertRaises(ValueError):
                    run(bad)
            with self.assertRaises(ValueError):
                run([rows[0]]+rows)

    def test_reject_earlier_request_or_dispatch(self):
        cb = prior.SITES['stage'][1]+1
        for tag in ('s35_put', 's35_ack', 's35_get', 'phase'):
            r = row(1, tag)
            r['job35'] = pack('<IIH82x', cb, 0, 0x300).hex()
            stop.reject_early([r], cb)
            r['job35'] = pack('<IIH82x', cb, 0, 0x400).hex()
            with self.assertRaisesRegex(ValueError, 'already'):
                stop.reject_early([r], cb)
        with self.assertRaisesRegex(ValueError, 'already'):
            stop.reject_early([dict(row(1, 's35_post', r0=cb), data35='0004')], cb)

    def test_owner_ring(self):
        cb = observer.SITES['s35_work'][1]+1
        slot = 0xc23e06a0
        start = row(1, 's35_send', r0=cb, r1=0x100, r2=1)
        put = dict(row(2, 's35_ring', r0=2, r4=slot, r5=cb, r9=0x100, r10=1),
                   ring35=[1, 79, cb, slot, cb, 0])
        get = dict(row(3, 's35_pop', 1, r0=slot+4, r1=cb), ring35=[0, 1, 0, slot, cb, 0])
        dest = row(4, 's35_work', 1, r0=slot+4, r1=cb, r14=observer.SITES['s35_pop'][1]+3)
        rows = [start, put, get, dest]
        self.assertIs(stop.owner_ring(rows, start, 's35_work', 1, 0), dest)
        for k in (1, 3, 4, 5):
            bad = deepcopy(rows)
            bad[2]['ring35'][k] ^= 1
            with self.assertRaises(ValueError):
                stop.owner_ring(bad, start, 's35_work', 1, 0)

    def test_ui_record_not_just_identical_lr(self):
        raw = [0]*17
        raw[4], raw[7] = 0x05000000, 0x502
        sent = raw.copy()
        sent[1:3] = [2, 0x400]
        rows = [dict(row(1, 's35_copy', 1), record35=raw),
                dict(row(2, 's35_copied', 1, r0=0x400), record35=raw.copy()),
                dict(row(3, 's35_device', r0=0x60, r1=0x400), record35=sent),
                dict(row(4, 'key', r1=0x41c, r5=0x60, r7=0x400), msg35=sent[:10], args=[2, 5])]
        stop.key_copy(*rows)
        for idx in (0, 1, 2):
            bad = deepcopy(rows)
            bad[idx]['record35'][7] = 0x100
            with self.assertRaises(ValueError):
                stop.key_copy(*bad)

        short = deepcopy(rows)
        for event in short[:3]:
            event['record35'] = event['record35'][:11]  # 44 decimal, not 0x44
        with self.assertRaisesRegex(ValueError, 'different UI record'):
            stop.key_copy(*short)

    def test_bind_only_observed_caller_callee_and_cpu(self):
        sites = {'s35_get': 0x10, 'phase': 0x20, 's35_copy': 0x30}
        src = ['TP 100 stop 0 16 0', 'TP 108 stop 0 32 7']
        def normalize(lines):
            return stop.bind(lines, [], sites, None, [], base=lambda joined, *args: joined)
        self.assertEqual(normalize(src), [src[0], 'TP 108 stop 0 32 0'])
        self.assertEqual(src[-1], 'TP 108 stop 0 32 7')
        self.assertEqual(normalize(src[1:]), src[1:])
        foreign = ['TP 100 stop 0 48 0', src[-1]]
        self.assertEqual(normalize(foreign), foreign)
        with self.assertRaisesRegex(ValueError, 'foreign'):
            normalize([src[0], 'TP 108 stop 1 32 7'])

    def test_translated_probe_does_not_consume_bad_pointer(self):
        regs = [0x100, 0x05000000] + [0]*13
        prefix = 'SC35 1020d342 1 0 0 4 3 '+' '.join(f'{v:x}' for v in regs)
        copy = prefix+' 5000000 3LN fault 5000000'
        test = 'SC35 10247296 0 0 0 4 3 1'+' 0'*14+' 0abc 1 1'
        def parse(lines):
            return stop.samples(lines, -1, len(lines), 0x100)
        seen = parse([copy, ' 0LN fault 5000004', test])
        self.assertEqual(seen['copy'].regs, regs)
        self.assertIsNone(seen['copy'].ptr)
        self.assertEqual(seen['copy'].words, [])
        self.assertEqual(seen['test'].words, [1])
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            parse([copy, copy])
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            parse([test[:-2]])

    def test_wire_fifo_full_copy_failure_and_wrap(self):
        def probe(tag, **fields):
            fields.update(line=len(records), pc=prior.SITES[tag][1])
            records.append(prior.Probe(*(fields.get(name, 0) for name in prior.Probe._fields)))

        records = []
        cb = 0x10321ad5
        for n in range(61):
            probe('put', r0=0xc23d7274, r1=0x40, r2=92, sp=0x40, r4=cb, cb=cb, arg=n)
            probe('ack', r0=int(n < 60), r4=cb, sp=0x40)
        for n in range(60):
            probe('get', r0=0xc23d728c+92*n, r1=cb, cb=cb, arg=n)
        probe('put', r0=0xc23d7274, r2=92, r4=cb, cb=cb, arg=61)
        probe('ack', r0=1, r4=cb)
        probe('get', r0=0xc23d728c, r1=cb, cb=cb, arg=61)

        def replay(events):
            lines = ['XP %d ' % n+' '.join(f'{v:x}' for v in r[1:]) for n, r in enumerate(events)]
            return stop.work_ring(prior.Trace('C1.62', lines), len(lines))

        jobs, failed = replay(records)
        self.assertEqual(len(failed), 1)
        self.assertEqual(len(jobs), 61)
        self.assertEqual(jobs[0]['behind'], 59)
        self.assertEqual(jobs[118]['ahead'], 59)
        self.assertEqual(jobs[182]['ahead'], 0)
        for index, fields in [(0, dict(cb=1)), (1, dict(cpu=1)), (1, dict(r0=0)),
                              (121, dict(r0=1)), (122, dict(arg=1)), (-1, dict(r0=0xc23d72e8))]:
            bad = records.copy()
            bad[index] = bad[index]._replace(**fields)
            with self.assertRaises(ValueError):
                replay(bad)
        for bad in (records[1:], records[:-1], [records[0]]+records):
            with self.assertRaises(ValueError):
                replay(bad)

    def test_manual_sender_and_unchanged_key_fields(self):
        for i, lr in enumerate((0x1020eea9, 0x1020ee63)):
            raw = [0]*17
            raw[4], raw[7] = 0x05000000, 0x100
            sent = raw.copy()
            sent[1:3] = [2, 0x400]
            t = 40_000_000_000
            rows = [
                dict(row(t, 's35_copy', r0=0x70, r1=raw[4], r4=0x60, r7=1, r13=0x64, r14=lr),
                     record35=raw),
                dict(row(t+1, 's35_copied', r0=0x400, r13=0x64), record35=raw.copy()),
                dict(row(t+2, 's35_device_send', r0=0x60, r1=0x400, r13=0x6c, r14=lr),
                     record35=raw.copy()),
                dict(row(t+3, 's35_device', r0=0x60, r1=0x400), record35=sent),
                dict(row(t+4, 'key', r1=0x41c, r5=0x60, r7=0x400), msg35=sent[:10],
                     args=[0, 1], movie35=3)]
            for r in rows[:3]:
                r['tasks35'][0][1] = 0x100001f
            self.assertEqual(stop.manual(rows, rows[-1], i)['message'], '0x400')
            for n, field, index in [(0, 'regs', 14), (0, 'regs', 0), (1, 'regs', 13),
                                    (2, 'record35', 16), (2, 'regs', 0), (3, 'record35', 7)]:
                bad = deepcopy(rows)
                bad[n][field][index] ^= 1
                with self.assertRaises(ValueError):
                    stop.manual(bad, bad[-1], i)
            with self.assertRaisesRegex(ValueError, 'prior automatic'):
                stop.manual(rows+[row(t+5, 'movie_store', r4=4)], rows[-1], i)
            with self.assertRaisesRegex(ValueError, 'sender'):
                stop.manual(rows, dict(rows[-1], movie35=4), i)
