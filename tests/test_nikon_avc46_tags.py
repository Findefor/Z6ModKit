import hashlib
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_avc46_tags as audit


class Tags(unittest.TestCase):
    def test_header_and_color(self):
        params = audit.parameters(audit.mov.AVCC)
        self.assertFalse(params['vui'])
        self.assertIsNone(params['full_range'])
        colr = b'nclc\0\1\0\1\0\1'
        self.assertIsNone(audit.color(colr)['full_range'])
        self.assertTrue(audit.color(b'nclx'+colr[4:]+b'\x80')['full_range'])
        self.assertFalse(audit.color(b'nclx'+colr[4:]+b'\0')['full_range'])
        for bad in (colr+b'\0', colr[:-1], b'nclx'+colr[4:]+b'\x01'):
            with self.assertRaises(ValueError):
                audit.color(bad)
        for bad in (audit.mov.AVCC[:-1], audit.mov.AVCC+b'\0',
                    audit.mov.AVCC.replace(b'\xff\xe1', b'\xfe\xe1')):
            with self.assertRaises(ValueError):
                audit.parameters(bad)

    def test_private_field_bounds(self):
        field = struct.pack('>IHHII', 0x16, 5, 1, 30000, 1001)
        self.assertEqual(audit.tags(field)['00000016'], [5, 1, field[8:].hex()])
        for bad in (field[:-1], field+field, field+b'\0'):
            with self.assertRaises((ValueError, struct.error)):
                audit.tags(bad)

    def test_missing_and_changed_fields(self):
        def report(fields):
            return dict(metadata=dict(avcC={}, colr={}, fields=fields))
        result = audit.compare([report({'a': 1, 'b': 2}), report({'a': 2, 'c': 3})])
        self.assertEqual(result['changed_nctg'], ['a', 'b', 'c'])


class Source(unittest.TestCase):
    def setUp(self):
        self.frame = b'\x21'*audit.Y + b'\x41\x81'*(audit.Y//4)
        sha = lambda data: hashlib.sha256(data).hexdigest()
        self.sample = dict(index=1, presented=False, sha256=sha(
            b'\x21'*audit.Y + b'\x41'*(audit.Y//4) + b'\x81'*(audit.Y//4)),
            nv12_chroma_sha256=sha(self.frame[audit.Y:]))
        self.proof = dict(index=0, boot='boot', load=4, idr_presented=False,
                          digest=sha(self.frame), shown=14, verified=True, mode=10,
                          instance=1, profile='nlog', raw_ns=3, raw_sha='raw', raw=7)
        self.clip = dict(timeline=[dict(sample=1, ns=4, kind='I_PCM', presented=False)],
                         times=dict(start=2, key=5), closing=dict(fs_close=6),
                         registration=dict(publish=1), color=dict(profile='nlog'))

    def check(self, **changes):
        return audit.source(self.sample, dict(self.proof, **changes), self.clip, 'boot', self.frame)

    def test_hidden_reference(self):
        row = self.check()
        self.assertEqual(row['ranges'], [[33, 33], [65, 65], [129, 129]])
        self.assertEqual(row['shown'], 14)
        with self.assertRaises(ValueError):
            self.check(idr_presented=True)
        self.sample['sha256'] = 'wrong'
        with self.assertRaises(ValueError):
            self.check()

    def test_foreign_session(self):
        for changes in (dict(boot='other'), dict(instance=2), dict(load=5),
                        dict(profile='off'), dict(raw_ns=2), dict(index=1)):
            with self.assertRaises((ValueError, IndexError)):
                self.check(**changes)

    def test_swapped_chroma_and_truncation(self):
        self.frame = self.frame[:audit.Y] + b'\x81\x41'*(audit.Y//4)
        with self.assertRaisesRegex(ValueError, 'Y/Cb/Cr'):
            self.check(digest=hashlib.sha256(self.frame).hexdigest())
        self.frame = self.frame[:-1]
        with self.assertRaises(ValueError):
            self.check()


if __name__ == '__main__':
    unittest.main()
