"""An admitted live setting, an active register set and a published picture are different."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_overlap as probe


class TestOverlap(unittest.TestCase):
    def test_require_after_start_and_both_planes(self):
        stores = [dict(ring=k, time=30, y=hex(y), c=hex(y+3024*1130), rows=[1130, 565])
                  for k, y in enumerate((0x82000000, 0x83000000))]
        job = dict(raw=155, pitch=3024, time=30, stores=stores)
        w = dict(time=40, raw_candidate=155, marker=155, status='matched_scope',
                 pair=['9000', 'a000'], planes=['Y', 'C'])
        read = dict(time=50, generation=155, slot=0, pair=w['pair'], planes=w['planes'],
                    programmed=[[35, 0x9000], [36, 0xa000]])
        probe.picture(job, w, read, 10, 20, 60)
        for obj, key, value in [(job, 'time', 9), (job, 'pitch', 2016), (w, 'marker', 154),
                                (w, 'status', 'no_same_develop_store'), (read, 'slot', 4),
                                (read, 'generation', None), (read, 'time', 60), (read, 'pair', ['9000', 'b000']),
                                (read, 'planes', ['Y', 'wrong']), (read, 'programmed', [[35, 0x9000]]),
                                (stores[1], 'c', '0'), (stores[0], 'rows', [1130, 564])]:
            old = obj[key]
            obj[key] = value
            with self.assertRaises(ValueError):
                probe.picture(job, w, read, 10, 20, 60)
            obj[key] = old

    def test_skip_is_not_a_second_source(self):
        sample = dict(index=1, pos=0, size=1, kind='I_PCM', reference_idr=1, pts=0,
                      presented=False, planes={'y': {'sha256': 'Y'}}, nv12_chroma_sha256='C')
        skip = dict(sample, index=2, pos=1, kind='P_SKIP', pts=1, presented=True)
        from unittest.mock import patch
        reads = {0: dict(planes=['Y', 'C'], generation=155)}
        slices = [(1, probe.color.digest(b'x')), (2, probe.color.digest(b'y'))]
        with patch.object(probe.fidelity, '_nal_parts', side_effect=lambda s: (b'\x09\xf0', s)):
            timeline = probe.fidelity.publication([sample, skip], b'xy', reads, slices)
            self.assertEqual([s['generation'] for s in timeline], [155, 155])
            for bad in (dict(skip, reference_idr=2), dict(skip, kind='I_PCM')):
                with self.assertRaises(ValueError):
                    probe.fidelity.publication([sample, bad], b'xy', reads, slices)
            with self.assertRaises(ValueError):
                probe.fidelity.publication([sample, skip], b'xz', reads, slices)


if __name__ == '__main__':
    unittest.main()
