"""Public safety regressions. No guest, media tools, local reports or camera required."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import check_safety_external as external
    import check_safety_late_event as late
    import check_safety_movie_integrity as mov
    import check_safety_restart as restart


class ExternalEvidenceTests(unittest.TestCase):
    def test_scoring_independent_of_label_and_hud(self):
        base = dict(pass_=False, guest=2.4, uploads=250, rendered=200,
                    nonblack=37, cpu0='10107090')
        rows = [base, dict(base, guest=1.99, pass_=True), dict(pass_=False, error='machine exited')]
        self.assertEqual(external.rescore(rows), dict(total=3, reported=1, gt30=1,
                         disagreements=2, gt50=0, early_exits=1, hud37=2, hud37_rejected=1))
        for change in (dict(guest=2.39), dict(uploads=249), dict(rendered=199),
                       dict(nonblack=30), dict(cpu0='101034FC')):
            self.assertFalse(external.qualify(dict(base, **change), 30))
        self.assertFalse(external.qualify(dict(base, nonblack=50), 50))
        self.assertTrue(external.qualify(dict(base, nonblack=51), 50))
        with self.assertRaises(ValueError):
            external.qualify(dict(base, cpu0=None), 30)

    def test_input_pins_fail_closed(self):
        for name in external.REPORTS:
            with self.assertRaises(ValueError):
                external.pinned_report(name, b'{"runs":[]}')
        self.assertEqual(external.MASTER, late.BUILDS['C1.70'][0])
        with self.assertRaises(ValueError):
            external.match_source(b'not a master')


class RestartTests(unittest.TestCase):
    def test_lost_epoch_and_queues(self):
        cases = list(restart.restart_cases())
        self.assertEqual(len(cases), 96)
        for row in cases:
            self.assertEqual(row['before']['error'], 'IPC_TIMEOUT')
            self.assertEqual(row['after']['phase'], 'idle')
            self.assertEqual(row['outcome'], 'COMMITTED')
            self.assertEqual(sum(r[2] == 'STAGED' for r in row['replies']), 1)
            if row['old'] != row['requested'] or row['location'] in row['cleared']:
                self.assertEqual(row['after']['committed_hex'], '0a')
        for location in restart.LOCATIONS:
            rows = [r for r in cases if r['location'] == location and r['verdict'] == 'stale']
            self.assertEqual(len(rows), 4)
            for r in rows:
                self.assertEqual(r['after']['committed_hex'], '04')
                self.assertEqual(r['replies'], [((1, 1), '02', 'STAGED'), ((1, 1), '05', 'STALE_REPLY')])

    def test_inbox_only_silence_and_fresh_token_are_different(self):
        late_link = restart.exchange('link', True, True, False, True, True)
        self.assertEqual(late_link['verdict'], 'stale')
        self.assertEqual(restart.exchange('inbox', True, True, False, True, True)['verdict'], 'current')
        quiet = restart.exchange('link', True, True, True, True, True, send_fresh=False)
        self.assertEqual(quiet['outcome'], 'IPC_TIMEOUT')
        self.assertEqual(quiet['after']['committed_hex'], restart.PRIOR.hex())
        bad = restart.exchange('peer', False, True, True, True, True, reuse_payload=True)
        self.assertEqual(bad['replies'], [((2, 1), '02', 'STAGED')])
        self.assertEqual(bad['verdict'], 'stale')

    def test_mutable_bytes_and_guard(self):
        report = restart.run()
        self.assertEqual(len(report['durable']), 64)
        self.assertEqual(report['summary']['durable'], {
            status: dict(data={'old': 2, 'mixed': 28, 'new': 2}, exact=1)
            for status in ('success', 'error')})
        self.assertEqual(bytes.fromhex(restart.durability(5, True, False)['reopened']), b'WbYdunit')
        self.assertFalse(restart.durability(15, True, True)['exact'])
        self.assertTrue(restart.durability(15, False, False)['exact'])


class TraceTests(unittest.TestCase):
    def test_late_event_and_counter_falsifiers(self):
        records = json.loads(late.TRACE.read_text())
        self.assertEqual(set(records), {'C1.70', 'C1.62'})
        for build, record in records.items():
            self.assertEqual(record['build'], build)
            late.validate(record)
            for field, value in (('irq_first', {'skip': 1}), ('timeout_first', {'returned': 1}),
                                 ('after_clear', {'pending': 1}), ('after_store', {'pending': 0})):
                mutant = deepcopy(record)
                mutant['cases'][field].update(value)
                with self.subTest(build=build, case=field), self.assertRaises(AssertionError):
                    late.validate(mutant)
            mutant = deepcopy(record)
            mutant['cases']['timeout_first']['history'][3]['result'] = 0
            with self.assertRaises(AssertionError):
                late.validate(mutant)

    def test_movie_trace_vs_accepted_cuts_and_marked_tail(self):
        records = json.loads(mov.TRACE.read_text())
        old = json.loads(mov.short.TRACE.read_text())
        self.assertEqual(set(records), {'C1.70', 'C1.62'})
        for build, record in records.items():
            self.assertEqual(record['build'], build)
            self.assertEqual(record['master_sha256'], old[build]['master_sha256'])
            self.assertEqual(record['annex_b_sha256'], old[build]['annex_b_sha256'])
            cases = record['cases']
            mov.check_cases(cases)
            for name in mov.short.CUTS:
                self.assertEqual(cases[name]['sha256'], old[build]['cases'][name]['sha256'])
                for key, value in cases[name]['guest'].items():
                    self.assertEqual(value, old[build]['cases'][name][key])
            pixels = record['host_pixel_control']['results']
            for name, row in pixels.items():
                self.assertEqual(row['container'], 'PASS')
                self.assertEqual(row['timing'], 'PASS')
                self.assertEqual(row['decoded_count'], 15)
                self.assertEqual(row['ids'], list(range(15)))
                self.assertEqual(row['last_sample']['idr_id'], 14)
                self.assertEqual(row['last_packet'], pixels['marked_last']['last_packet'])
                marked = name == 'marked_last'
                self.assertEqual(row['last_frame_sha256'], mov.marker_reference() if marked else mov.GRAY)
                self.assertEqual(row['matches'], 'PASS' if marked else 'FAIL')
            mutant = deepcopy(cases)
            mutant['tail_replaced']['compressed']['ids'][-1] = 14
            with self.assertRaises(AssertionError):
                mov.check_cases(mutant)
