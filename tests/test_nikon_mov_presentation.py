import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_mov_presentation as mov


def ctts_box(rows, *, version=0, declared=None):
    if declared is None:
        declared = len(rows)
    fmt = '>Ii' if version == 1 else '>II'
    payload = struct.pack('>II', version << 24, declared)
    payload += b''.join(struct.pack(fmt, *row) for row in rows)
    return struct.pack('>I4s', len(payload) + 8, b'ctts') + payload


class CompositionTest(unittest.TestCase):
    def test_absence_and_partial_zeros_are_separate(self):
        absent, offsets = mov.composition(b'', [], 3)
        self.assertEqual((absent['coverage'], offsets), ('absent', [None] * 3))
        self.assertEqual(mov.tick_fields(2, None, True, 1, 4)['pts'], 2)
        data = ctts_box([(0, 3), (1, 0)])
        partial, offsets = mov.composition(data, list(mov.boxes(data)), 3)
        self.assertEqual((partial['coverage'], offsets), ('partial', [0, None, None]))
        self.assertEqual((partial['explicit_zero'], partial['nonzero'], partial['unassigned']), (1, 0, 2))
        unknown = mov.tick_fields(2, None, False, 1, 4)
        self.assertIsNone(unknown['pts'])
        self.assertIsNone(unknown['presented'])
        self.assertEqual(unknown['zero_extended_edited_pts'], 1)

    def test_complete_zero_is_not_absent(self):
        data = ctts_box([(3, 0)])
        table, offsets = mov.composition(data, list(mov.boxes(data)), 3)
        self.assertEqual((table['coverage'], table['explicit_zero'], offsets), ('complete', 3, [0] * 3))

    def test_signed_ctts_and_nonzero_reorder(self):
        data = ctts_box([(1, 3), (1, -1), (1, 0)], version=1)
        table, offsets = mov.composition(data, list(mov.boxes(data)), 3)
        self.assertEqual((table['coverage'], offsets), ('complete', [3, -1, 0]))
        samples = [dict(index=i + 1, idr_index=1, poc=2 * i,
                        **mov.tick_fields(i, offset, False, 0, 4))
                   for i, offset in enumerate(offsets)]
        order = mov.orders(samples, pts='pts')
        self.assertEqual(order['container'], [2, 3, 1])
        self.assertEqual(order['poc'], [1, 2, 3])
        self.assertFalse(order['same_order'])

    def test_invalid_tables(self):
        bad = [ctts_box([(4, 0)]), ctts_box([(1, 0)], declared=2), ctts_box([], version=2)]
        for data in bad:
            with self.subTest(data=data), self.assertRaises(AssertionError):
                mov.composition(data, list(mov.boxes(data)), 3)
        data = ctts_box([]) * 2
        with self.assertRaisesRegex(AssertionError, 'duplicate ctts'):
            mov.composition(data, list(mov.boxes(data)), 3)

    def test_interrupted_box(self):
        with self.assertRaises(AssertionError):
            list(mov.boxes(ctts_box([(1, 0)])[:-1]))
        with self.assertRaises(AssertionError):
            mov.inspect(b'')


class CrosscheckTest(unittest.TestCase):
    def setUp(self):
        digest = '0' * 64
        sample = dict(index=1, pos=12, size=6, sha256=digest, idr=True, duration=1,
                      **mov.tick_fields(0, None, True, 0, 1))
        self.video = dict(timescale=30000, samples=[sample], elst={'end': '1'},
                          zero_extended_order={'poc': [1], 'container': [1], 'equal_pts': []})
        self.packet = dict(type='packet', pts=0, dts=0, duration=1, pos='12', size='6',
                           flags='K_', data_hash='SHA256:' + digest)
        self.frame = dict(type='frame', pkt_pts=0, pkt_pos='12', pict_type='I', key_frame=1)
        self.report = dict(streams=[dict(codec_name='h264', time_base='1/30000')],
                           packets_and_frames=[self.packet, self.frame])

    def test_same_sample_and_frame(self):
        result = mov.crosscheck(self.report, self.video, True)
        self.assertTrue(result['frame_order_matches_poc'])
        self.assertTrue(result['frame_order_matches_container'])

    def test_missing_discarded_packet_is_not_complete(self):
        self.report['packets_and_frames'] = []
        self.video['zero_extended_edited_order'] = dict(container=[], poc=[], equal_pts=[])
        with self.assertRaisesRegex(AssertionError, 'packet coverage'):
            mov.crosscheck(self.report, self.video, False)

    def test_packet_cannot_be_joined_by_index_alone(self):
        self.packet['data_hash'] = 'SHA256:' + '1' * 64
        with self.assertRaises(AssertionError):
            mov.crosscheck(self.report, self.video, True)

    def test_missing_frame_and_wrong_pts_rejected(self):
        self.report['packets_and_frames'] = [self.packet]
        with self.assertRaisesRegex(AssertionError, 'decoded sample coverage'):
            mov.crosscheck(self.report, self.video, True)
        self.packet['pts'] = 1
        with self.assertRaisesRegex(AssertionError, 'packet timestamps'):
            mov.crosscheck(self.report, self.video, True)


class IntegrityTest(unittest.TestCase):
    def test_wrong_hash_rejected(self):
        with self.assertRaisesRegex(AssertionError, 'SHA-256 mismatch'):
            mov.check_digest(b'truncated MOV', '0' * 64)

    def test_interrupted_report_does_not_replace_existing_report(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'result.json'
            mov.write_report(target, {'complete': True})
            with patch.object(mov.json, 'dump', side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    mov.write_report(target, {'complete': False})
            self.assertEqual(json.loads(target.read_text()), {'complete': True})
            self.assertEqual(list(target.parent.iterdir()), [target])
