from pathlib import Path
import sys
import json
import struct
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_route47_direct as direct


class Witness(unittest.TestCase):
    def setUp(self):
        self.row = dict(y=0xeaa20000, c=0xead5b900, count=1033, full=True)
        self.r = (7, 1033, self.row['y'], 0x33b900, 2880, 2880, 0x4380780, 0x9010001,
                  1, 1033, self.row['y'], direct.PLANE, 0, 0, direct.PLANE, 0, direct.PLANE, 0)
        self.data = bytes(direct.PLANE) + b'\x81'*direct.PLANE
        self.hashes = [direct.sha256(p).hexdigest() for p in (self.data[:direct.PLANE], self.data[direct.PLANE:])]

    def test_hash_is_not_a_pixel_verdict(self):
        self.assertEqual(direct.verify_frame(self.data, self.r, self.row, self.hashes), self.hashes)
        for k in (0, 1, 2, 3, 5, 6, 9, 10, 11, 13, 14, 15, 16, 17):
            with self.subTest(k=k), self.assertRaises(ValueError):
                direct.verify_frame(self.data, self.r[:k]+(self.r[k]+1,)+self.r[k+1:], self.row, self.hashes)

    def test_wrong_plane_or_reused_slot(self):
        for row in (dict(self.row, full=False), dict(self.row, count=1034)):
            with self.assertRaises(ValueError):
                direct.verify_frame(self.data, self.r, row, self.hashes)
        with self.assertRaises(ValueError):
            direct.verify_frame(self.data[:-1], self.r, self.row, self.hashes)
        with self.assertRaises(ValueError):
            direct.verify_frame(self.data, self.r, self.row, self.hashes[::-1])

    def test_exact_old_payload_is_stale_not_fresh(self):
        rows = {1033: self.row}
        y = self.row['y']
        refused = {1044: 'window 8 outside DRAM'}
        self.assertEqual(direct.identify(rows, {}, 1033, y), (self.row, 'FRESH'))
        self.assertEqual(direct.identify(rows, refused, 1044, y), (self.row, 'STALE'))
        for tick, reason, address in [(1044, {}, y), (1044, refused, y+128),
                                      (1033, {1033: 'window 8'}, y), (1020, {1020: 'window 8'}, y)]:
            with self.subTest(tick=tick), self.assertRaises(ValueError):
                direct.identify(rows, reason, tick, address)
        with self.assertRaises(ValueError):
            direct.verify_frame(self.data, self.r, self.row, self.hashes, stale=True)

    def test_chart_bit_coverage_is_not_all_codes(self):
        for absent in (4, 13):
            self.assertTrue(direct.exercised([int(i != absent) for i in range(16)]))
        for bit in (1, 2, 4, 8):
            self.assertFalse(direct.exercised([int(i & bit) for i in range(16)]))
            self.assertFalse(direct.exercised([int(not i & bit) for i in range(16)]))

    def test_alignment_is_not_membership_or_coverage(self):
        for y in (0xc2d36f80, 0xef5a6a00, 0xed0eac00, 0xeaa20080):
            self.assertFalse(direct.side_slot(y))
        for y in (0xeaa20000, 0xeca73a00):
            self.assertTrue(direct.side_slot(y))
        picks = {1: (1, 0xeaa20000, 0xef5a6a00), 2: (2, 0xc2d36f80, 0xef5a6a00),
                 3: (3, 0xeaa20000, 0), 4: (4, 0xeca73a00, 0xef5a6a00)}
        holes = direct.gaps([1, 4], picks, {3: 'window 8'}, {2: {}})
        self.assertEqual([r['cause'] for r in holes.values()], ['destination', 'source'])
        with self.assertRaises(ValueError):
            direct.gaps([1, 4], picks, {}, {})
        del picks[2]
        with self.assertRaises(ValueError):
            direct.gaps([1, 4], picks, {3: 'window 8'}, {2: {}})

    def test_receipt_requires_complete_accounting(self):
        ticks = [123, 125]
        skipped = {124: {'cause': 'source'}}
        with TemporaryDirectory() as name:
            folder = Path(name)
            data = bytearray(128)
            struct.pack_into('<6I', data, 24, 0, 2, 125, 123, 1, 0)
            (folder/'receipt.bin').write_bytes(data)
            (folder/'boot.sha').write_text(direct.sha256(data).hexdigest()+'  x/receipt.bin')
            direct.receipt(folder, 2, ticks, skipped, False)
            for misses in ({}, {124: {'cause': 'other'}}, {124: {'cause': 'destination'}}):
                with self.assertRaises(ValueError):
                    direct.receipt(folder, 2, ticks, misses, False)
            (folder/'receipt.bin').write_bytes(bytes(128))
            with self.assertRaises(ValueError):
                direct.receipt(folder, 2, ticks, skipped, False)

    def test_run_keys_and_task_pin(self):
        with TemporaryDirectory() as name:
            folder = Path(name)
            cfg = dict(build='C1.70', pin='test', master='test', end_at=39)
            manifest = folder/'inputs.sha'
            manifest.write_text(direct.TASKS['pool'][0]+'  root/170-pool/frame.bin')
            for tail in ('', ',r@35'):
                raw = json.dumps(dict(cfg, case='record', keys=direct.KEYS+tail)).encode()
                (folder/'run.json').write_bytes(raw)
                cfg['final'] = {'run.json': direct.sha256(raw).hexdigest()}
                if tail:
                    with self.assertRaises(ValueError):
                        direct.recipe(folder, cfg, 25, False)
                else:
                    direct.recipe(folder, cfg, 25, False)
                    with self.assertRaises(ValueError):
                        direct.recipe(folder, cfg, 3, False)

    def test_directory_tail_is_allocated_even_after_end_of_names(self):
        base = 4194304
        buf = bytearray(base + 6*512)
        buf[510:512] = b'\x55\xaa'
        struct.pack_into('<I', buf, 454, base//512)
        struct.pack_into('<HBHB', buf, base+11, 512, 1, 1, 2)
        struct.pack_into('<I', buf, base+36, 1)
        struct.pack_into('<I', buf, base+44, 2)
        root = base+1536
        buf[root:root+11] = b'FIRST   NLC'
        struct.pack_into('<H', buf, root+26, 3)
        struct.pack_into('<I', buf, root+28, 1)
        buf[root+512] = 77
        eoc = 0xfffffff
        with TemporaryDirectory() as name:
            image = Path(name)/'card.img'
            for successor in (eoc, 4, 2, 3, 0):
                for offset in (512, 1024):
                    struct.pack_into('<III', buf, base+offset+8, successor, eoc, eoc)
                image.write_bytes(buf)
                with self.subTest(successor=successor):
                    if successor in (2, 3, 0):
                        with self.assertRaisesRegex(ValueError, 'invalid or shared'):
                            direct.root_files(image, nlc=True)
                    else:
                        self.assertEqual(direct.root_files(image, nlc=True), {b'FIRST   NLC': b'M'})
            # Deleted directory slack past 00 is not a second namespace.
            for offset in (512, 1024):
                struct.pack_into('<I', buf, base+offset+8, 4)
            buf[root+1024:root+1035] = b'IGNORED MOV'
            image.write_bytes(buf)
            self.assertEqual(direct.root_files(image, nlc=True), {b'FIRST   NLC': b'M'})

    def test_nested_movie_not_ignored(self):
        with TemporaryDirectory() as name:
            image = Path(name)/'card.img'
            base = 4194304
            buf = bytearray(base+6*512)
            buf[510:512] = b'\x55\xaa'
            struct.pack_into('<I', buf, 454, base//512)
            struct.pack_into('<HBHB', buf, base+11, 512, 1, 1, 2)
            struct.pack_into('<I', buf, base+36, 1)
            struct.pack_into('<I', buf, base+44, 2)
            for offset in (512, 1024):
                struct.pack_into('<II', buf, base+offset+8, 0xfffffff, 0xfffffff)
            root = base+1536
            buf[root:root+12] = b'DCIM       '+bytes([16])
            struct.pack_into('<H', buf, root+26, 3)
            image.write_bytes(buf)
            self.assertEqual(direct.root_files(image), {})
            buf[root+512:root+523] = b'DSC_0001MOV'
            image.write_bytes(buf)
            with self.assertRaisesRegex(ValueError, 'unexpected movie'):
                direct.root_files(image)
            for target in ('root', 'DCIM'):
                invalid = buf[:]
                if target == 'root':
                    struct.pack_into('<I', invalid, base+44, 0x0fffffff)
                else:
                    struct.pack_into('<H', invalid, root+20, 0xfff)
                    struct.pack_into('<H', invalid, root+26, 0xffff)
                image.write_bytes(invalid)
                with self.subTest(target=target), self.assertRaisesRegex(ValueError, 'initial FAT cluster'):
                    direct.root_files(image, nlc=True)

    def test_actual_w8_overlap_separate_from_diagnostic_source(self):
        lines = ['VF 12 store 4 0 edb82c00 edec5020 3024 2014 1130 565',
                 'VF 12 store 4 1 ef5a6a00 ef8e8e20 3024 2014 1130 565']
        turns = {2: dict(dev=4, t=13)}
        for w8, expected in ((0xedb82c00, True), (0xeca73a00, False)):
            selected = {2: (4, 0, w8)}
            self.assertIs(direct.residency(lines, turns, selected)[2], expected)
        with self.assertRaises(ValueError):
            direct.residency(lines[:1], turns, selected)
        with self.assertRaises(ValueError):
            direct.residency(lines, {2: dict(dev=4, t=11)}, selected)
