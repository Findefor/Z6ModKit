from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_nef48 as audit
import check_nikon_nlc48 as nlc
from check_nikon_route47_direct import cadence


def packet(seq, y=b'Y', uv=b'UV'):
    offset = (64+len(y)+63)//64*64
    span = (offset+len(uv)+4095)//4096*4096
    head = struct.pack('<4s15I', b'NLC8', span, seq, 0, 1920, 1080, 25, 1,
                       len(y), len(uv), offset, 0, 0, 0, 0, 0)
    return ((head+y).ljust(offset, b'\0')+uv).ljust(span, b'\0')


class Reader(unittest.TestCase):
    def test_exact_or_reject(self):
        clip = packet(1)+packet(2)
        self.assertEqual(len(list(nlc.packets(clip))), 2)
        with self.assertRaisesRegex(ValueError, 'lost entire'):
            nlc.check_stream(packet(1), [None, None], None)
        for data in (b'', clip[:-1], clip+b'\0', packet(2), packet(1)+packet(3),
                     packet(1)+packet(1), packet(1, b''), packet(1, uv=b'0'*nlc.CAP)):
            with self.assertRaises(ValueError):
                list(nlc.packets(data))
        for index in (0, 4, 8, 16, 20, 24, 28, 40, 67, 4000):
            bad = bytearray(clip)
            bad[index] ^= 1
            with self.subTest(index=index), self.assertRaises(ValueError):
                list(nlc.packets(bad))

    def test_lossless_and_trailing(self):
        # Constant 512: no residual, code 11110 per sample.
        stream = int('11110'*8, 2).to_bytes(5, 'big')*(1920*1080//8)
        decode = nlc.decoder()
        self.assertEqual(decode(stream), bytes.fromhex('000220')*(1920*1080//2))
        for s in (b'', stream[:-1], stream+b'\0', b'\xff'*4):
            with self.assertRaises(ValueError):
                decode(s)

    def test_sparse_signature_is_not_identity(self):
        raw = bytes(nlc.PLANE)
        other = raw[:5000]+b'\1'+raw[5001:]
        self.assertEqual(nlc.signature(raw), nlc.signature(other))
        sig = nlc.signature(raw)
        pair = ((0,)*14+(sig, sig), [raw, other])
        hashes = [nlc.digest(raw)]*2
        with self.assertRaisesRegex(ValueError, 'full plane'):
            nlc.decode_pair(pair, hashes, lambda data: data)

    def test_partial_crossing(self):
        self.assertEqual(audit.overlap(99, 2, 100, 8), 1)
        self.assertEqual(audit.overlap(99, 1, 100, 8), 0)
        self.assertEqual(audit.overlap(0, 120, 100, 8), 8)
        self.assertEqual(audit.overlap(107, 100, 100, 8), 1)
        self.assertEqual(audit.overlap(108, 100, 100, 8), 0)

    def test_cadence_uses_both_clocks(self):
        ts = [40000000, 80002224, 119991392]
        rows = [dict(t=t+34803328, count=i+1034, fe=i+11, hashes=[str(i), str(i+4)])
                for i, t in enumerate(ts)]

        def check(sample):
            lines = [f'TP {t} raw {i+11}' for i, t in enumerate(ts)]
            return cadence(sample, lines, 'C1.70')

        self.assertTrue(all(check(rows).values()))
        self.assertFalse(check(rows[::2])['generation'])
        self.assertFalse(check(rows[::2])['capture'])
        self.assertFalse(check([rows[0], dict(rows[1], count=1036)])['capture'])
        self.assertFalse(check([rows[0], dict(rows[1], hashes=['new', '4'])])['distinct'])
        ts[2] += 100000000
        shifted = rows[:2]+[dict(rows[2], t=rows[2]['t']+100000000)]
        self.assertTrue(check(shifted)['phase'])
        self.assertFalse(check(shifted)['interval'])
        self.assertFalse(check(rows)['phase'])

    def test_partial_overwrite_before_run(self):
        y = 0xeaa20000
        c = y + 0x33b900
        row = dict(t=1000, y=y, c=c)
        r = (1, 31, y, 0, 49, 50, 51, 52, 31, y)
        events = [f'N48 range 1000 {a} 3110400 0 1080' for a in (y, c)]
        events += [f'R47 run 1000 54 2 0 {y:x} {c:x} ok']
        events += [f'N48 cpu 0 d1004100 {a:x} 4' for a in (0xd1007114, 0xd1007118, 0xd100711c)]
        audit.lifetime(events, 1, row, r)
        for extra in (f'N48 range 1000 {y} 1 0 1', f'N48 cpu 0 103a0000 {c-2:x} 4'):
            for idx in (1, 2, 4):
                with self.assertRaisesRegex(ValueError, 'overlapping'):
                    audit.lifetime(events[:idx]+[extra]+events[idx:], 1, row, r)

    def test_failed_delivery_still_requires_exact_device_transfer(self):
        for cap in (True, False):
            size = 4096 if cap else 1307028
            q = [0]*16
            q[7], q[12], q[14] = audit.OK if cap else 0, size, 1
            job = {'job': ['N48', 'job', '45'],
                   'done': ['N48', 'done', '45', str(size), '1080', '1', '0', 'input'],
                   'out': ['N48', 'out', '45', '0', str(size), 'output']}
            kwargs = dict(capped=cap, timeout=not cap)
            self.assertEqual(audit.transferred(job, q, 'input', **kwargs), 'output')
            with self.assertRaises(ValueError):
                audit.transferred(job, q, 'input')
            with self.assertRaises(ValueError):
                audit.transferred(job, q, 'old', **kwargs)
            with self.assertRaises(ValueError):
                audit.transferred(job, q[:14]+[0, 0], 'input', **kwargs)
            job['done'][4:7] = ['0', '0', '66']
            with self.assertRaises(ValueError):
                audit.transferred(job, q, 'input', **kwargs)

    def test_no_interleaved_copy_or_write(self):
        prev, r = [0]*22, [0]*22
        prev[20] = 100
        r[4], r[7], r[12], r[20] = 101, 102, 103, 105
        audit.order(r, prev)
        with self.assertRaises(ValueError):
            audit.order(r, prev[:20]+[106, 0])
        r[12] = 0
        with self.assertRaises(ValueError):
            audit.order(r, prev)

    def test_require_the_returned_object_before_assignment(self):
        import check_nikon_nef48_owner as owner
        build, fe, cpu = 'C1.70', 13, 1
        _, _, _, pool, job, _ = owner.side.SERIES[build]
        source, record, y = 0xc2d11038, job+0x3f8, 0xcff54400
        registers = [
            ('side47', [0, pool, record]),
            ('pop48', [pool+0x70, 0, 0, 0, pool, record]),
            ('got48', [source, 0, 0, 0, pool, record]),
            ('copy48', [source, record, 0x102cd759, 0, pool, record]),
            ('mem48', [source, record, 0x102cd759]),
            ('slotout48', [2, record, 0, 0, 1, 13, y]),
            ('item48', [2, 0, 0, 0x20102308, 13, y]),
        ]
        lines = [f'FC {cpu} {tag} ' + ' '.join(f'{v:x}' for v in reg)
                 for tag, reg in registers]
        dst = dict(call_line=1, line=len(lines)+1, cpu=cpu, y=y, ns=1000)
        views = {1036: dict(turn=fe, base=0x2300, dst=dst, stamp=1100)}
        self.assertEqual(owner.provenance(lines, build, views, fe)['source'], hex(source))
        for i in range(1, 6):
            with self.assertRaises(ValueError):
                owner.provenance(lines[:i]+[lines[i].replace('FC 1 ', 'FC 0 ')]+lines[i+1:],
                                 build, views, fe)
        for i in (2, 3, 4):
            wrong = lines.copy()
            wrong[i] = wrong[i].replace('c2d11038', 'c2d110c0')
            with self.assertRaises(ValueError):
                owner.provenance(wrong, build, views, fe)

    def test_no_inferred_job(self):
        for records in (['FC 0 post48 d100e100'], ['N48 done 0'], ['N48 job 0', 'N48 signal 0']):
            with self.assertRaises(ValueError):
                audit.transactions(records)


if __name__ == '__main__':
    unittest.main()
