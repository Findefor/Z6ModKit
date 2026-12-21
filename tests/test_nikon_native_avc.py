from pathlib import Path
from struct import pack
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_native_avc as avc  # noqa: E402


class SynchronousWriter(unittest.TestCase):
    def setUp(self):
        self.rows = ['TP 10 sync 0 0 100 8207', 'DI 10 0 0 a b '+64*'a',
                     'VF 10 nal 0 1 1 '+64*'b', 'TP 20 sync 1 0 100 8207',
                     'DI 20 1 4 c d '+64*'c', 'VF 20 nal 1 1 1 '+64*'d',
                     'TP 30 sync 2 1 0 8207']

    def test_each_sync_needs_its_own_read_and_idr(self):
        self.assertEqual(avc.coding(self.rows), [(10, 'b'*64), (20, 'd'*64)])
        for i, bad in ((1, self.rows[4]), (2, self.rows[5]), (3, 'TP 20 sync 1 0 100 1'),
                       (4, 'DI 20 1 0 c d '+64*'c'), (5, 'VF 20 nal 1 15 0 '+64*'d'),
                       (6, 'TP 30 sync 2 0 100 8207')):
            with self.subTest(i=i), self.assertRaises(ValueError):
                avc.coding(self.rows[:i]+[bad]+self.rows[i+1:])
        with self.assertRaises(ValueError):
            avc.coding(self.rows[:-1])
        with self.assertRaises(ValueError):
            avc.coding(self.rows[:2]+['PX 0 read 0']+self.rows[2:])

    def test_decoder_tolerance_is_not_valid_avcc_framing(self):
        nal = bytes.fromhex('65888280')
        prefix = bytes.fromhex('670100000001680100000001')
        body = prefix + nal
        sample = b'\0\0\0\2\x09\xf0' + len(body).to_bytes(4, 'big') + body
        digest = avc.fidelity.digest(nal)
        with self.assertRaisesRegex(ValueError, 'emitted'):
            avc.verify_packet(sample, digest, 1)
        avc.verify_packet(sample, digest, 1, malformed_prefix=prefix)
        with self.assertRaisesRegex(ValueError, 'counterexample'):
            avc.verify_packet(sample, digest, 1, malformed_prefix=prefix+b'\0')

    def test_no_age_or_reversal_across_missing_pair(self):
        rows = []
        for i, writer in enumerate([3, None, 1, 0]):
            positions = [None]*6
            positions[i] = dict(writer=writer, age_ns=9-i if writer is not None else None)
            rows.append(dict(positions=positions, latest=3, target=dict(result='retained' if i == 2 else 'other')))
        self.assertEqual(avc.freshness(rows), dict(current=1, older=2, unbound=[2], retained=[3],
                                                   reversals=1, max_age_ns=9))

    def test_ctts_prefix_is_not_a_complete_pts_clock(self):
        for coded in (78, 81):
            groups = coded // 3
            payload = pack('>II', 0, 2*groups) + pack('>IIII', 0, 3003, 1, 0)*groups
            data = pack('>I4s', len(payload)+8, b'ctts') + payload
            tables = list(avc.mov.boxes(data))
            self.assertEqual(avc.ctts_coverage(data, tables, coded),
                             dict(coverage='partial', assigned=groups, explicit_zero=groups,
                                  unassigned=2*groups, zero_count_rows=groups,
                                  pts_basis='ffprobe_zero_extension'))
            for changed in (data[:-4]+pack('>I', 1), data[:-8]+pack('>II', 0, 0),
                            data[:20]+pack('>I', 0)+data[24:]):
                with self.assertRaisesRegex(ValueError, 'partial CTTS'):
                    avc.ctts_coverage(changed, tables, coded)
        with self.assertRaisesRegex(ValueError, 'missing'):
            avc.ctts_coverage(b'', [], 78)

    def test_payload_and_idr_identity(self):
        # Synthetic slice headers with pic_id 0 then 1, not guest payloads.
        for i, nal in enumerate((bytes.fromhex('65888480'), bytes.fromhex('65888280'))):
            sample = b'\0\0\0\2\x09\xf0' + len(nal).to_bytes(4, 'big') + nal
            digest = avc.fidelity.digest(nal)
            avc.verify_packet(sample, digest, i)
            with self.assertRaisesRegex(ValueError, 'alternation'):
                avc.verify_packet(sample, digest, i+1)
            with self.assertRaisesRegex(ValueError, 'emitted'):
                avc.verify_packet(sample[:-1]+b'\x81', digest, i)


if __name__ == '__main__':
    unittest.main()
