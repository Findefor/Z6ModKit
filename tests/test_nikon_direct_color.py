import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_direct_color as direct


class DirectColor(unittest.TestCase):
    def test_preset_and_wide_selector_are_distinct(self):
        def check(triple, narrow, wrong=False, enum=0):
            source = b'STANDARD'+bytes(19)+bytes(triple)+bytes(2)
            profile = bytearray(20)
            profile[6], profile[14:17] = 3 if enum else 1, bytes(narrow)
            job = ('job', 3, dict(regs=[0]*4+[0x3000]),
                   [0x3000, 0x107c, 0x5000, 1, 0x3500, 0x107c], profile)
            data = [0x24f0, 1, 0x119ef678, int.from_bytes(bytes(triple), 'little')]
            pair = [('profile', t, None, list(data), None) for t in (1, 2)]
            if wrong:
                pair[0][3][0] -= 4
            return direct.inputs('C1.70', 0x2000, source, pair, job, 0x1000, enum)

        self.assertEqual(check([140, 136, 132], [24, 28, 24])['cache6'], 1)
        self.assertEqual(check([140, 136, 132], [24, 28, 24], enum=1)['cache6'], 3)
        self.assertEqual(check([128]*3, [12, 20, 20], enum=1)['conversions'], [1, 2])
        with self.assertRaisesRegex(ValueError, 'cache'):
            check([128]*3, [24, 28, 24])
        with self.assertRaisesRegex(ValueError, 'conversion'):
            check([140, 136, 132], [24, 28, 24], True)

    def test_all_windows_coefficients_and_weights(self):
        # Synthetic independent banks, no firmware data or real golden replacement.
        c = direct.color
        image = b''.join(bytes([k])*410 for k in range(1, 9))
        regs = bytearray(c.color.COLD_REGS)
        for k, off in enumerate(c.RGB):
            regs[off:off+410] = image[410*k:410*(k+1)]
        struct.pack_into('<2H', regs, 0xbac, 256, 0)
        ref = c.digest(json.dumps(direct.prod.profile_fingerprint(regs), sort_keys=True).encode())
        sites = (0, 0, c.BASE+6*410, c.BASE)
        with patch.dict(c.SITES, {'C1.70': sites}), patch.dict(direct.prod.FINGERPRINT, nlog=ref):
            def classify(r):
                return direct.fingerprint(r, image, 'C1.70', 'nlog')[0]
            self.assertEqual(classify(regs), 'nlog')
            for offset in (0x708, 0x710, 0x718, 0x724, 0xb00, 0xb64, 0xbac, 0xbae, *c.Y_GAINS):
                bad = bytearray(regs)
                bad[offset] ^= 1
                self.assertEqual(classify(bad), 'partial', hex(offset))
            for offset in c.RGB:
                bad = bytearray(regs)
                bad[offset+411] ^= 1
                with self.assertRaisesRegex(ValueError, 'RGB'):
                    classify(bad)

    def test_no_upload_without_bound_f1(self):
        report = dict(first=dict(init=10, settings=[1, 0]), next=dict(init=20))
        for load in ((9, 15, 'nlog'), (12, 21, 'nlog'), (12, 15, 'off')):
            with self.assertRaisesRegex(ValueError, 'F1 upload'):
                direct.transfer([], [], 'C1.70', report, load, 30)

    def test_cpu1_first_list_does_not_authorize_another(self):
        scope = [dict(t=t, tag='rgb_init') for t in (10, 20)]
        report = dict(first=dict(init=10, settings=[1, 0]), next=dict(init=20))
        for build, req, delta in [('C1.70', 0xc2379568, 0), ('C1.62', 0xc23768e8, 0x30c)]:
            calls = []
            for t, setup in ((11, 1), (21, 0)):
                cfg, table = [0]*15, [0]*15
                cfg[1], cfg[2] = req+28, setup
                cfg[14] = (0x102e7d4f if setup else 0x102e811b)-delta
                table[1], table[5], table[14] = (req+0x634)*setup, cfg[1], 0x102e77c5-delta
                calls.extend([('config34', t, dict(regs=cfg)), ('tables34', t+1, dict(regs=table, upper=t+2))])
            args = scope, calls, build, report, (13, 17, 'nlog'), 30
            self.assertEqual(direct.transfer(*args)['regular_null'], 1)
            calls[-1][2]['regs'][1] = req+0x634
            with self.assertRaisesRegex(ValueError, 'CPU1'):
                direct.transfer(*args)

    def test_shadow_then_rebuild_and_repeated_selection(self):
        for arm in 'ABCD':
            initial = [int(arm != 'A'), 0]
            word, triple, settings = direct.selection(arm, 1, True, None)
            self.assertEqual(word, 1 if arm == 'A' else 0x10001)
            self.assertEqual(list(triple), [128]*3 if arm == 'C' else [140, 136, 132])
            self.assertEqual(settings, initial)
            word, triple, restored = direct.selection(arm, 2, False, settings)
            self.assertEqual(restored, initial)
            self.assertEqual(word, 0x10001 if arm == 'D' else 1)
            self.assertEqual(list(triple), [140, 136, 132])
            self.assertEqual(direct.selection(arm, 8, True, restored)[2], [int(arm == 'D'), 0])

    def test_matrix_write_identity_and_effective_generation(self):
        rows = []
        regs = bytearray(0x6000)
        frame = [0x1000, 8, 10, 0, 0, 0, 0x3000-0xbf4]
        config = ('config34', 90, dict(regs=[0x1234]))
        tables = ('tables34', 110, dict(upper=115))
        for k, off in enumerate(direct.MATRIX_WORDS):
            word = 100+k
            struct.pack_into('<I', regs, off, word)
            values = [0x1234, 0x3000+0x14*(k//5), word, word]+[0]*10
            values.append(0x102e82c3 if k < 5 else 0x102e82cd)
            rows.append('IO34 expeed6.mipu 1 %d ' % (100+k) +
                        ' '.join('%x' % x for x in [off, word, direct.WRITERS[k], *values]))
        updates = [direct.matrix_batch(rows, 'C1.70', config, tables, frame)]
        with self.assertRaisesRegex(ValueError, 'misbound'):
            direct.matrix_batch(rows, 'C1.70', config, tables, frame[:6]+[0x3500])
        self.assertEqual(direct.check_matrix(regs, 111, updates), 100)
        with self.assertRaisesRegex(ValueError, 'mixed'):
            direct.check_matrix(regs, 104, updates)
        regs[0xb74] ^= 1
        with self.assertRaisesRegex(ValueError, 'stale'):
            direct.check_matrix(regs, 111, updates)
        for k, column in ((0, 6), (4, -1), (5, 8), (9, 5)):
            bad = rows.copy()
            tokens = bad[k].split()
            tokens[column] = 'f'
            bad[k] = ' '.join(tokens)
            with self.assertRaises(ValueError):
                direct.matrix_batch(bad, 'C1.70', config, tables, frame)

    def test_cpu0_matrix_serialization_order(self):
        class Fixture:
            def unpack(self, addr, fmt):
                return direct.COEFFICIENTS[1][int(addr == direct.mc.CFG+0xc08)]

        dest = [0xc06, *range(0xbf4, 0xc06, 2), *range(0xc08, 0xc1a, 2), 0x1508, 0x1552]
        stores = [(0, a, 2 if a < 0x1500 else 1, 2) for a in dest]
        stores[1], stores[10] = (0x1038217c, 0xbf4, 2, 2), (0x103821f8, 0xc08, 2, 2)
        args = Fixture(), 'C1.70', 1, [1, 2], stores
        self.assertEqual(direct.construction(*args)['first_stores'], ['0x1038217c', '0x103821f8'])
        stores[1] = (0x1038217c, 0xbf4, 2, 1)
        with self.assertRaisesRegex(ValueError, 'before input'):
            direct.construction(*args)

    def test_sensor_change_includes_pre_start_without_repeated_plateau(self):
        changes = []
        sample = dict(exposure=2.0, green=[4103]*2, gains=[4103/4096]*4)
        values = dict(cfa_q8=[884, 512, 512, 684], site_pre=[-1008]*4,
                      site_post=[300]*4, tone_offset=270)
        for g in (1, 2):
            direct.sensor_change(changes, g, 10*g, 15, sample, values)
        direct.sensor_change(changes, 3, 30, 15, dict(sample, exposure=4.0), values)
        direct.sensor_change(changes, 4, 40, 15, dict(sample, exposure=4.0),
                             dict(values, tone_offset=271))
        self.assertEqual([(v['raw'], v['delta_start_ns']) for v in changes], [(1, -5), (3, 15), (4, 25)])
        self.assertEqual(changes[0]['mipu']['tone_offset'], 270)
        self.assertEqual(changes[-1]['mipu']['tone_offset'], 271)
