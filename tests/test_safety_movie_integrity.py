"""Public checks for the MOV integrity oracles, with no firmware or media tools."""

from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch


with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    from check_safety_movie_integrity import (
        TICK, container, marker_reference, marker_unit, movie, packet_evidence, pack_sample,
        sample_identity,
    )


def atom(name, body):
    return struct.pack('>I4s', len(body) + 8, name) + body


def sample_tables(start):
    stsz = atom(b'stsz', struct.pack('>3I', 0, 4, 2))
    stco = atom(b'stco', struct.pack('>3I', 0, 1, start))
    stsc = atom(b'stsc', struct.pack('>5I', 0, 1, 1, 2, 1))
    hierarchy = stsz + stco + stsc
    for name in (b'stbl', b'minf', b'mdia', b'trak', b'moov'):
        hierarchy = atom(name, hierarchy)
    return hierarchy


class MovieIntegrityTests(unittest.TestCase):
    def test_declared_sample_ranges_cannot_leave_actual_or_declared_mdat(self):
        ftyp, free = atom(b'ftyp', b'qt  '), atom(b'free', b'')
        offset = len(ftyp + sample_tables(0) + free) + 8
        header = ftyp + sample_tables(offset) + free
        good = header + atom(b'mdat', b'12345678')
        positive = container(good, 2)
        self.assertEqual(positive['status'], 'PASS')
        self.assertEqual(positive['table_last_sample'], [offset + 4, 4])

        too_large = good[:offset - 8] + struct.pack('>I', 17) + good[offset - 4:]
        missing = header + struct.pack('>I4s', 0, b'mdat') + b'1234567'
        off_by_one = ftyp + sample_tables(offset + 1) + free + good[offset - 8:]
        for blob in (too_large, missing, off_by_one):
            with self.subTest(blob=blob):
                result = container(blob, 2)
                self.assertEqual(result['status'], 'FAIL')
                self.assertEqual(result['sample_extents'], 'FAIL')

    def test_identity_checks_sample_bytes_separately_from_timing(self):
        first, second = [pack_sample(unit) for unit in movie.vectors()[:2]]
        expected = {sample_identity(sample)['sha256']: i for i, sample in enumerate((first, second))}
        rows = [dict(pts=i * TICK, dts=i * TICK, duration=TICK, pos=sum(map(len, [first][:i])),
                     size=len(sample)) for i, sample in enumerate((first, second))]
        timing, identity = packet_evidence(rows, first + second, expected)
        self.assertEqual((timing['timing'], identity['ids']), ('PASS', [0, 1]))
        self.assertEqual(identity['last_seen']['idr_id'], 1)

        # Both packets still present at the same time and size.
        self.assertEqual(len(first), len(second))
        timing, identity = packet_evidence(rows, first + first, expected)
        self.assertEqual((timing['timing'], identity['status'], identity['ids']), ('PASS', 'FAIL', [0, 0]))
        self.assertEqual(sample_identity(second[:-1])['status'], 'FAIL')
        self.assertEqual(sample_identity(None)['status'], 'UNAVAILABLE')

        rows[1]['duration'] += 1
        timing, identity = packet_evidence(rows, first + second, expected)
        self.assertEqual((timing['first_timing_mismatch'], identity['status']), (2, 'PASS'))
        timing, identity = packet_evidence(None, first + second, expected)
        self.assertIsNone(timing['count'])
        self.assertEqual(identity['status'], 'UNAVAILABLE')

    def test_marker_retains_picture_id_but_changes_coded_payload(self):
        unit = movie.vectors()[-1]
        a, b = [sample_identity(pack_sample(data)) for data in (unit, marker_unit(unit))]
        self.assertEqual((a['idr_id'], b['idr_id']), (14, 14))
        self.assertNotEqual(a['sha256'], b['sha256'])
        self.assertEqual(len(marker_reference()), 64)
