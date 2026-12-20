import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_lineage as lineage
import nikon_behavior as behavior

STORE, SEAL = lineage.STORE, lineage.SEAL


def events(*entries):
    return np.array(list(entries), dtype=lineage.EVENT)


class Lineage(unittest.TestCase):
    def test_only_exact_guest_prefix_once(self):
        journal = events((1, 200, 1, SEAL, 4, 1), (2, 300, 1, SEAL, 5, 2))
        seals = [(i+4, i+1, hashlib.sha256(journal[:i+1]).hexdigest()) for i in range(2)]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = journal.tobytes()
            a, b = root/'rows-99.bin', root/'rows-4.bin'
            a.write_bytes(data+b'unsealed')
            b.write_bytes(data[:-1])
            self.assertEqual(lineage.sealed(root, seals).tobytes(), data)
            for bad in (seals[1:], seals[::-1], [seals[0], seals[0]], [(5, 1, seals[0][2])]):
                with self.assertRaises(ValueError):
                    lineage.sealed(root, bad)
            b.write_bytes(data)
            with self.assertRaisesRegex(ValueError, 'ambiguous'):
                lineage.sealed(root, seals)
            a.write_bytes(b'wrong guest')
            b.write_bytes(b'x'+data[1:])
            with self.assertRaisesRegex(ValueError, 'changed'):
                lineage.sealed(root, seals)

    def test_last_write_splits_both_edges_and_equal_starts(self):
        data = events((1, 8, 8, STORE+3, 10, 7), (2, 12, 4, STORE+4, 11, 8),
                      (3, 12, 2, STORE+2, 12, 9), (4, 15, 5, STORE+3, 13, 10),
                      (5, 12, 2, STORE+2, 14, 11), (6, 11, 7, 3, 15, 12))
        self.assertEqual(lineage.last_rows(data, 10, 11).tolist(), [0, 0, 4, 4, 1, 3, 3, 3, 3, 3, -1])

    def test_repeated_reads_and_changed_bytes_are_not_fresh(self):
        prior = events((1, 100, 1695*4, STORE+139, 11, 0), (1, 100, 1, STORE+3, 8, 5))
        reads = events(*[(2, 100+4*r, 2, 3, 11, 8) for r in range(1695)],
                       (2, 100, 1, 3, 11, 8), (2, 101, 1, 3|lineage.CHANGED, 11, 8))
        rows = []
        proof = lineage.census(prior, reads, 100, 11, 4, ledger=rows)
        self.assertEqual((len(rows), proof['mixed_rows']), (1695, 1))
        self.assertEqual(proof['buckets'], [3389, 0, 2, 0, 0, 0, 1])
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            lineage.census(prior, reads[2:], 100, 11, 4)
        reads['addr'][-1] = 99
        with self.assertRaisesRegex(ValueError, 'out of plane'):
            lineage.census(prior, reads, 100, 11, 4)

    def test_cache_hit_is_not_a_completed_producer(self):
        run = 'JR run 147 144 3 ed9bec00 0 0 w3<2d<w8'
        self.assertEqual(lineage.producer_calls(['JR hit 147 144 3 ed9bec00']), {})
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            lineage.producer_calls([run, run])

    def test_completed_window_must_match_journal_destination_and_time(self):
        y = 0xed636c00
        data = events((8, y, 1024, STORE+3, 139, 136), (8, y+1024, 1024, STORE+3, 139, 136))
        writer = dict(develop=139, turn=136, window='W3', time_ns=8)
        job = dict(raw=136, time=7)
        call = (y, 0, 0, 'w3<2d<w8')
        lineage.bind_output(data, writer, call, job, 9)
        self.assertEqual(writer['destination'], hex(y))
        for bad in ((0xedb82c00, *call[1:]), (y, 1, *call[2:])):
            with self.assertRaisesRegex(ValueError, 'different prior output'):
                lineage.bind_output(data, writer, bad, job, 9)
        data['ns'][-1] += 1
        with self.assertRaisesRegex(ValueError, 'different prior output'):
            lineage.bind_output(data, writer, call, job, 9)

    def test_decoder_keeps_hidden_sample_and_binds_repeat_to_source(self):
        samples = [dict(source_read=i) for i in (1, 1, 3)]
        hashes = {1: 'a', 3: 'b'}
        with patch.object(lineage.subprocess, 'check_output') as ffmpeg:
            ffmpeg.return_value = '# header\n3110400,a\n3110400,a\n3110400,b'
            self.assertEqual(lineage.decoded('a.mov', samples, hashes), 3)
            for invalid in ('3110400,a\n3110400,b', '3110400,a\n3110400,b\n3110400,b'):
                ffmpeg.return_value = invalid
                with self.assertRaises(ValueError):
                    lineage.decoded('a.mov', samples, hashes)

    def test_prior_output_context_may_itself_have_no_current_store(self):
        source = dict(develop=91, turn=89, time_ns=8, pass_candidate=89)
        bus = dict(turn=89, base='ed636c00', cached=True, bytes=[0, 0, 43, 0, 0, 0, 0, 5, 0],
                   consumers=[0, 5, 0, 43, 0])
        w1 = dict(develop=91, time=8, raw_candidate=89, bus=bus, marker=None,
                  status='no_same_develop_store')
        w3 = (1000, 0, 0, 'w3<14<2d<w8')
        lineage.upstream_pass(source, w1, w3)
        self.assertEqual(source['pass_scope'], 'no_same_develop_store')
        self.assertIsNone(source['pass_marker'])
        for bad in (dict(w1, develop=92), dict(w1, time=9), dict(w1, bus=dict(bus, cached=False)),
                    dict(w1, bus=dict(bus, consumers=[0, 48, 0, 0, 0]))):
            with self.assertRaisesRegex(ValueError, 'prior IIP evaluation'):
                lineage.upstream_pass(source, bad, w3)

    def test_matrix_records_partial_provenance_without_granting_permission(self):
        for build in behavior.BUILDS:
            entries = [r for r in behavior.matrix(behavior.load(), build)
                       if 'claim.nikon-lineage-single' in r['model_compare_only']]
            self.assertEqual(len(entries), 1)
            row, = entries
            self.assertEqual([row[k] for k in ('size', 'fps', 'tone', 'depth', 'card_movie')],
                             ['1080', '30', 'off', '10', 'unknown'])
