"""Public checks: no firmware, local recording or FFmpeg required."""

from hashlib import sha256
import json
from pathlib import Path
import struct
import sys
import unittest

from scripts.verify_movie_file import boxes, idr_pic_id, offsets

ROOT = Path(__file__).resolve().parents[1]


class MovieFileTests(unittest.TestCase):
    def test_atom_cannot_cross_parent(self):
        atom = struct.pack('>I4sQ', 1, b'free', 16)
        self.assertEqual(list(boxes(atom))[0].body, 16)
        with self.assertRaises(AssertionError):
            list(boxes(atom + b'padding', end=15))

    def test_chunk_changes_and_invalid_mapping(self):
        self.assertEqual(offsets([4, 5, 6], [12, 40], [(1, 2, 1), (2, 1, 1)]), [12, 16, 40])
        for mapping in ([], [(0, 1, 1)], [(1, 1, 1)], [(1, 2, 1)], [(1, 2, 1), (1, 1, 1)]):
            with self.subTest(mapping=mapping), self.assertRaises(AssertionError):
                offsets([4, 5, 6], [12, 40], mapping)

    def test_saved_sample_hashes_and_order_from_public_fixture(self):
        sys.path.insert(0, str(ROOT / 'scripts'))
        try:
            from check_avc_output import vectors
        finally:
            sys.path.pop(0)
        stream = vectors()
        packed = []
        ids = []
        for unit in stream:
            nals = unit.split(b'\0\0\0\1')[1:]
            ids.append(idr_pic_id(nals[-1]))
            packed.append(b''.join(struct.pack('>I', len(nal)) + nal for nal in nals
                                   if nal[0] & 31 not in (7, 8)))
        self.assertEqual(ids, list(range(15)))
        self.assertEqual(len(set(packed)), 15)
        trace = json.loads((ROOT / 'docs/experiments/movie-file-trace.json').read_text())
        self.assertEqual(set(trace), {'C1.62', 'C1.70'})
        for build, record in trace.items():
            with self.subTest(build=build):
                self.assertEqual(record['annex_b_sha256'], sha256(b''.join(stream)).hexdigest())
                info = record['runs']['main']['verified_file']
                samples = info['samples']
                self.assertEqual([s['sha256'] for s in samples], [sha256(p).hexdigest() for p in packed])
                self.assertEqual([s['idr_pic_id'] for s in samples], ids)
                self.assertEqual([s['size'] for s in samples], list(map(len, packed)))
                self.assertEqual([s['pos'] for s in samples], offsets(
                    list(map(len, packed)), info['chunks'], info['stsc']))
                self.assertEqual((info['timescale'], info['duration']), (30000, 15015))
                self.assertEqual([(s['pts'], s['dts'], s['duration']) for s in samples],
                                 [(i * 1001, i * 1001, 1001) for i in ids])
