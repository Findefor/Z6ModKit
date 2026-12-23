import sys
import unittest
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_drain as drain


def access_unit(frame):
    sizes = (6, 24, 9, 1024) if frame == 0 else (6, 1024)
    return drain.AccessUnit(b'a'*sum(sizes), sizes)


def frame_writes(frame, ns):
    nals = [(9, 6), (7, 24), (8, 9), (5, 1024)] if frame == 0 else [(9, 6), (5, 1024)]
    total = sum(size for _, size in nals)
    bank_base = 0x90000000 + 0x10000*frame
    au = access_unit(frame).data
    entries = [drain.Write('W', ns, frame, 0, 'B', bank_base, 8, 0, 0, True, drain.fidelity.digest(au[:8])),
               drain.Write('W', ns, frame, 1, 'B', bank_base+0x1000, total-8, 0, 0, True,
                           drain.fidelity.digest(au[8:]))]
    cursor = 0
    for i, (kind, size) in enumerate(nals):
        start = bank_base + (cursor if cursor < 8 else 0x1000+cursor-8)
        signature = f'{start:08x}{kind << 27 | size:08x}'
        entries.append(drain.Write('W', ns, frame, i+2, 'D', 0x93000000+0x100*frame+8*i,
                                   8, 0, 0, True, signature))
        cursor += size
    return entries


def event(w):
    return (f'DR {w.phase} {w.ns} {w.frame} {w.index} {w.kind} {w.addr:08x} {w.size} '
            f'{w.write_result} {w.read_result} {int(w.equal)} {w.signature}')


class DrainTests(unittest.TestCase):
    def test_records_span_two_parts_with_correct_descriptors(self):
        writes = frame_writes(0, 10)
        result = drain.descriptor_coverage(writes, 0, access_unit(0))
        self.assertEqual((result['bank_writes'], result['descriptors'], result['bytes']), (2, 4, 1063))
        corrupt = [writes[:-1], [*writes[:-1], replace(writes[-1], index=0)],
                   [*writes[:-1], replace(writes[-1], signature='90000000'+writes[-1].signature[8:])],
                   [*writes[:-1], replace(writes[-1], addr=writes[0].addr)],
                   [*writes[:-1], replace(writes[-1], signature=writes[-1].signature[:8]+'28000001')]]
        shifted = frame_writes(1, 10)
        shifted[-2] = replace(shifted[-2], signature=shifted[-2].signature[:8]+'48000007')
        shifted[-1] = replace(shifted[-1], signature=f'{int(shifted[-1].signature[:8], 16)+1:08x}280003ff')
        with self.assertRaisesRegex(ValueError, 'wrong NAL descriptor length'):
            drain.descriptor_coverage(shifted, 1, access_unit(1))
        for rows in corrupt:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                drain.descriptor_coverage(rows, 0, access_unit(0))

    def test_readback_requires_same_bytes_successful_transactions_and_phase(self):
        writes = frame_writes(0, 10)
        observed = [replace(w, phase='A', ns=20) for w in writes]
        self.assertTrue(all(w.verified() for w in drain.resample(list(map(event, observed)), writes, 'A', 20)))
        for changed in (dict(write_result=1), dict(read_result=1), dict(equal=False)):
            self.assertFalse(replace(observed[-1], **changed).verified())
        for changed in (dict(phase='T'), dict(ns=21), dict(addr=observed[-1].addr+8), dict(signature='0'*16)):
            altered = [*observed[:-1], replace(observed[-1], **changed)]
            with self.subTest(**changed), self.assertRaises(ValueError):
                drain.resample(list(map(event, altered)), writes, 'A', 20)

    def test_terminal_readback_missing_or_before_sync_rejected(self):
        frames = [dict(sync_ns=100+100*i, vcl_sha256='0'*64) for i in range(3)]
        lines, group = [], []
        for i, frame in enumerate(frames):
            ns = frame['sync_ns']
            written = frame_writes(i, ns)
            group.extend(written)
            lines.extend([f'TP {ns} sync {i} 0 1 8207', f'VF {ns} nal {i} 1 1 '+frame['vcl_sha256']])
            lines.extend(map(event, written))
        lines.extend(event(replace(w, phase='A', ns=350)) for w in group)
        lines.extend(['OW 350 ack 3 69760 69760', 'TP 400 sync 3 1 0 8207'])
        ending = [event(replace(w, phase='T', ns=400)) for w in group]
        expected = [access_unit(i) for i in range(3)]
        self.assertTrue(drain.ledger(lines+ending, frames, 400, expected)['terminal_ok'])
        result = drain.ledger(lines+ending[:-1]+[ending[-1].replace(' 0 0 1 ', ' 0 0 0 ')], frames, 400, expected)
        self.assertFalse(result['terminal_ok'])
        self.assertEqual(result['measurement'], 'FAIL')
        for altered in (lines+ending[:-1], lines[:-1]+ending+lines[-1:]):
            with self.assertRaises(ValueError):
                drain.ledger(altered, frames, 400, expected)

        needle = group[0].signature
        forged = [line.replace(needle, 'f'*64) for line in lines+ending]
        with self.assertRaisesRegex(ValueError, 'independently reconstructed AU'):
            drain.ledger(forged, frames, 400, expected)
