"""Public pixel and provenance checks. These do not execute the private masters."""

import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
try:
    from avc_pixel_model import MODEL_SHA256, ModelError, library
    from avc_pixel_planes import CHROMA, Planes, addresses, check_slice, digest, luma
    from avc_pixel_request import descriptor_bytes
    from check_avc_pixels import COUNT, NEXT_TRACE, TRACE, delta
    from verify_movie_file import PixelMismatch, decode_pixels, offsets
finally:
    sys.path.pop(0)


class PixelMovieTests(unittest.TestCase):
    def test_bad_model_is_rejected_before_compilation(self):
        with self.assertRaises(ModelError), library(Path(__file__)):
            self.fail('unexpected compilation')

    def test_guard_does_not_accept_padding_wrong_slot_or_overrun(self):
        planes = Planes(None, type('Device', (), {})(), 'C1.62', 'A')
        planes.bank, planes.ring, planes.ring_size = 0x80000000, 0x908f7000, 0x4000
        y, c = addresses(1)
        self.assertEqual(struct.unpack('<8H3I', descriptor_bytes(y, c)),
                         (2, 1920, 1920, 1920, 1088, 1920, 1080, 0, 0, y, c))
        planes.guard('read', y, len(planes.y))
        planes.guard('read', c, len(CHROMA))
        planes.guard('write', planes.ring + 0x3ff8, 8)
        for args in (('read', y, len(planes.y) + 1), ('read', c, len(CHROMA) + 1),
                     ('read', addresses(2)[0], len(planes.y)), ('write', planes.ring + 0x3ff9, 8),
                     ('write', planes.bank - 1, 8), ('write', planes.bank + 0x3fffff, 2)):
            with self.subTest(args=args), self.assertRaises(AssertionError):
                planes.guard(*args)

    def test_skip_is_not_an_idr_or_a_reorderable_placeholder(self):
        # Slice only, no supplied codec payload in the firmware runner.
        nal = bytes.fromhex('019a20450007f860')
        self.assertEqual(check_slice(nal, 1, None), 2)
        for index in (0, 2):
            with self.assertRaises(AssertionError):
                check_slice(nal, index, None)
        with self.assertRaises(AssertionError):
            check_slice(nal[:-1] + b'\x40', 1, None)
        self.assertEqual(check_slice(nal, 61, None), 2)
        with self.assertRaises(AssertionError):
            check_slice(nal, 60, None)

    def test_second_idr_guard(self):
        planes = Planes(None, type('Device', (), {})(), 'C1.70', 'AB')
        planes.bank, planes.ring, planes.ring_size = 0x80000000, 0x908f7000, 0x4000
        self.assertEqual(len({addresses(i)[0] for i in range(1, 121)}), 120)
        planes.units = [None] * 59
        y, c = addresses(61)
        with self.assertRaises(AssertionError):
            planes.guard('read', y, len(planes.y))
        planes.units.append(None)
        planes.guard('read', y, len(planes.y))
        planes.guard('read', c, len(CHROMA))
        planes.guard('write', planes.bank + 0x7fffff, 1)
        for args in (('read', addresses(1)[0], len(planes.y)), ('read', c, len(CHROMA) + 1),
                     ('write', planes.bank + 0x7fffff, 2), ('write', 0x88000000, 1)):
            with self.subTest(args=args), self.assertRaises(AssertionError):
                planes.guard(*args)

    @patch('verify_movie_file.subprocess.Popen')
    def test_pixel_oracle_rejects_stale_and_off_by_one(self, popen):
        # Exercise only the comparator here, not a decoder or either master.
        a, b = [luma(variant) + CHROMA for variant in 'AB']
        decoder = popen.return_value.__enter__.return_value
        decoder.wait.return_value = 0
        for boundary in (59, 60, 61, 120):
            decoder.stdout.read.side_effect = [a] * boundary + [b] * (120 - boundary) + [b'']
            if boundary == 60:
                self.assertEqual(decode_pixels('test', (a, b)), [digest(a), digest(b)])
            else:
                with self.assertRaises(PixelMismatch) as error:
                    decode_pixels('test', (a, b))
                self.assertEqual(error.exception.index, min(boundary, 60))

    def test_continuous_trace(self):
        trace = json.loads(NEXT_TRACE.read_text())
        self.assertEqual(set(trace), {'C1.62', 'C1.70'})
        images = [digest(luma(v) + CHROMA) for v in 'AB']
        for build, run in trace.items():
            with self.subTest(build=build):
                self.assertEqual(run['model_sha256'], MODEL_SHA256)
                self.assertEqual(run['file'], trace['C1.62']['file'])
                self.assertEqual(run['file']['decoded_sha256'], images)
                self.assertEqual(run['AA']['decoded_sha256'], images[:1] * 2)
                self.assertEqual(run['AA']['rejected_at_index'], 60)
                self.assertEqual(run['AA']['stop'], run['stop'])
                self.assertEqual(run['file']['sync'], [1, 61])
                self.assertEqual(run['file']['stts'], [[120, 1001]])
                self.assertEqual(run['irq_count'], 362)
                packets = [dict(zip(run['columns'], row)) for row in run['packets']]
                self.assertEqual(len(packets), 120)
                bank, ring, pos = 0x80000000, 0x908f7000, 131080
                for i, p in enumerate(packets):
                    self.assertEqual((p['index'], p['poc'], p['pts'], p['dts']),
                                     (i, 2 * (i % 60), i * 1001, i * 1001))
                    self.assertEqual((int(p['bank'], 16), int(p['ring'], 16), p['pos']), (bank, ring, pos))
                    if not i % 60:
                        au = run['idrs'][i // 60]['au']
                        self.assertEqual(au['input_pair'], [0, 1])
                        self.assertEqual((au['generation'], au['idr_pic_id']), (i + 1, i // 60))
                        self.assertEqual([int(x['address'], 16) for x in au['reads']], list(addresses(i + 1)))
                        self.assertEqual(au['reads'][0]['sha256'], digest(luma('AB'[i // 60])))
                        self.assertEqual(au['sha256'], p['au_sha256'])
                        self.assertEqual(run['idrs'][i // 60]['sample']['sha256'], p['sample_sha256'])
                    pos += p['size']
                    bank += p['size'] + (0 if i % 60 else 24)
                    ring += 16 if i % 60 else 32
                self.assertEqual(pos, run['file']['bytes'])
                self.assertEqual(bank - 0x80000000, run['bounds']['bank_bytes'])
                self.assertEqual(ring - 0x908f7000, run['bounds']['stock_ring_bytes_read'])
                for case, flags in ((run, [0, 0]), (run['zero_duration'], [0, 1])):
                    self.assertEqual([r['flag'] for r in case['timeline'] if r['event'] == 'writer gate'], flags)

    def test_public_trace(self):
        trace = json.loads(TRACE.read_text())
        self.assertEqual(set(trace), {'C1.62', 'C1.70'})
        a, b = luma('A'), luma('B')
        self.assertEqual(delta(a, b)['different'], 220800)
        with self.assertRaises(AssertionError):
            delta(a, b'\0' + b[1:])
        for build, record in trace.items():
            self.assertEqual(record['model_sha256'], MODEL_SHA256)
            self.assertEqual(record['pin']['frames'], 0)
            self.assertFalse(record['pin']['timer_armed'])
            self.assertEqual(record['without_command_gate']['command'], 0x1000)
            self.assertEqual(record['changed_y'], delta(a, b))
            self.assertNotEqual(record['A']['file']['sha256'], record['B']['file']['sha256'])
            self.assertEqual(record['A']['results'][1:], record['B']['results'][1:])
            for marker, y in (('A', a), ('B', b)):
                with self.subTest(build=build, marker=marker):
                    run = record[marker]
                    aus, file = run['results'], run['file']
                    self.assertEqual(file, trace['C1.62'][marker]['file'])
                    self.assertEqual(file['decoded_sha256'], digest(y + CHROMA))
                    self.assertEqual([au['poc'] for au in aus], list(range(0, 2 * COUNT, 2)))
                    self.assertEqual([au['generation'] for au in aus], [1] + [None] * (COUNT - 1))
                    self.assertEqual([(int(r['address'], 16), r['size'], r['sha256'])
                                      for au in aus for r in au['reads']],
                                     [(addr, len(data), digest(data))
                                      for addr, data in zip(addresses(1), (y, CHROMA))])
                    bank, ring = 0x80000000, 0x908f7000
                    samples = file['samples']
                    self.assertEqual(len(samples), COUNT)
                    self.assertEqual(len({s['sha256'] for s in samples}), COUNT)
                    self.assertEqual([s['pos'] for s in samples], offsets(
                        [s['size'] for s in samples], file['chunks'], file['stsc']))
                    for i, (au, sample) in enumerate(zip(aus, samples)):
                        self.assertEqual((int(au['bank'], 16), int(au['ring'], 16)), (bank, ring))
                        self.assertEqual([n[0] for n in au['nals']], [9, 1] if i else [9, 7, 8, 5])
                        self.assertEqual(au['size'], sum(n[1] for n in au['nals']))
                        self.assertEqual(sample['size'], au['size'] - (0 if i else 24))
                        self.assertEqual((sample['pts'], sample['dts'], sample['duration']),
                                         (1001 * i, 1001 * i, 1001))
                        bank += au['size']
                        ring += len(au['nals']) * 8
                    self.assertEqual(run['bounds']['bank_bytes'], bank - 0x80000000)
                    self.assertEqual(run['bounds']['stock_ring_bytes_read'], ring - 0x908f7000)
                    self.assertEqual((file['timescale'], file['duration']), (120000, 60060))
                    self.assertEqual(samples[-1]['pos'] + samples[-1]['size'], file['bytes'])
