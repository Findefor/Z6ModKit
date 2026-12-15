"""Public controls for the offline short-write evidence; no firmware or FFmpeg."""

from hashlib import sha256
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
try:
    from check_movie_short_write import CUTS, TRACE, ShortWrite, movie, prefix_evidence
finally:
    sys.path.pop(0)


class MovieShortWriteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(movie.TRACE.read_text())
        cls.trace = json.loads(TRACE.read_text())
        cls.units = movie.vectors()
        cls.samples = [
            b''.join(struct.pack('>I', len(nal)) + nal for nal in unit.split(b'\0\0\0\1')[1:]
                     if nal[0] & 31 not in (7, 8))
            for unit in cls.units
        ]
        payload = b''.join(cls.samples)
        cls.media = struct.pack('>I4s', len(payload) + 8, b'mdat') + payload

    def test_one_short_write_does_not_affect_subsequent_writes(self):
        adapter = ShortWrite((2, 8, 4))
        with tempfile.TemporaryFile() as output:
            self.assertEqual(adapter.write(output.fileno(), b'\0' * 4 + b'mdat'), 8)
            output.seek(0)
            self.assertEqual(adapter.write(output.fileno(), self.media[:8]), 4)
            self.assertEqual(output.tell(), 4)
            output.seek(8)
            self.assertEqual(adapter.write(output.fileno(), self.media[8:]), len(self.media) - 8)
            output.seek(0)
            self.assertEqual(output.read(), self.media)

    def test_prefix_stops_at_first_changed_sample(self):
        reference = self.baseline['C1.70']['runs']['main']['verified_file']['samples']
        swapped = self.samples.copy()
        swapped[2], swapped[9] = swapped[9], swapped[2]
        result = prefix_evidence(self.media[:8] + b''.join(swapped), reference)
        self.assertEqual(result['exact_prefix'], 2)
        self.assertEqual(result['unmatched_bytes'], sum(len(b) for b in swapped[2:]))

    def test_expected_survivors_and_error_stages(self):
        self.assertEqual(set(self.trace), {'C1.70', 'C1.62'})
        for build, record in self.trace.items():
            original = self.baseline[build]
            self.assertEqual(record['master_sha256'], original['master_sha256'])
            self.assertEqual(record['annex_b_sha256'], sha256(b''.join(self.units)).hexdigest())
            reference = original['runs']['main']['verified_file']
            self.assertEqual(set(record['cases']), set(CUTS))
            for case, cut in CUTS.items():
                with self.subTest(build=build, case=case):
                    result = record['cases'][case]
                    self.assertEqual((result['admitted'], result['initial_error'], result['close']), (15, 0, 0))
                    self.assertEqual((result['phase10'], result['writer_error']), (int(bool(cut)),) * 2)
                    failed = [(i, request, actual) for i, (_, request, actual, status)
                              in enumerate(result['writes'], 1) if status == -1]
                    self.assertEqual(failed, [cut] if cut else [])
                    surviving = self.media
                    if cut and cut[0] == 1:
                        surviving = bytes(4) + self.media[4:cut[2]]
                        self.assertEqual((result['drain'], result['finalizer'], result['final_fs']), (4, 0, 1))
                    elif cut:
                        self.assertEqual((result['drain'], result['finalizer'], result['final_fs']), (0, 5, 4))
                        self.assertEqual(result['sha256'], sha256(self.media).hexdigest())
                    else:
                        self.assertEqual(result['sha256'], reference['sha256'])
                    for key, value in prefix_evidence(surviving, reference['samples']).items():
                        self.assertEqual(result[key], value)
                    size = len(surviving) + (movie.ALIGNMENT if not cut or cut[0] == 1 else 0)
                    self.assertEqual(result['bytes'], size)
            cases = record['cases']
            short = cases['last_sample']['readback']
            self.assertEqual((short['declared'], short['packets'], short['decoded']), (15, 14, 14))
            tail = cases['last_byte']['readback']
            self.assertEqual((tail['packets'], tail['decode']), (15, 'rejected'))
