from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_direct as direct


class Direct(unittest.TestCase):
    def setUp(self):
        self.base = bytearray(0x2f90)
        self.base[0x46c] = self.base[0x2ce5] = 1
        self.base[0x50a:0x50e] = bytes.fromhex('808c8884')
        self.preset = b'\x80'*8+b'\xff'*10
        self.b = bytearray(self.base)
        self.b[0x46e] = 1

    def test_exact_input_deltas(self):
        self.assertEqual(direct.delta(self.base, self.base, 'A', self.preset), {})
        self.assertEqual(direct.delta(self.base, self.b, 'B', self.preset), {'0x46e': [0, 1]})
        c = bytearray(self.b)
        c[0x50b:0x50e] = bytes([128]*3)
        self.assertEqual(len(direct.delta(self.base, c, 'C', self.preset)), 4)
        for tag, block in [('B', self.base), ('A', self.b), ('B', c), ('C', self.b)]:
            with self.assertRaises(ValueError):
                direct.delta(self.base, block, tag, self.preset)

    def test_forbid_collateral_write_or_failed_gate(self):
        for offset in (0x46c, 0x46f, 0x544, 0xac, 0xd4, 0x2f8f):
            corrupted = bytearray(self.b)
            corrupted[offset] ^= 1
            with self.assertRaises(ValueError):
                direct.delta(self.base, corrupted, 'B', self.preset)
        self.base[0x2ce5] = self.b[0x2ce5] = 0
        with self.assertRaises(ValueError):
            direct.delta(self.base, self.b, 'B', self.preset)

    def test_exclude_attached_and_prior_graph(self):
        low = ['LAB-HPD 0 36000']
        direct.no_link(low, [{'tag': 'controller', '0x3300': 0, 'sink': 0}])
        for extra in ({}, {'sink': 1}, {'sink': 0, '0x3300': 1}):
            with self.assertRaises(ValueError):
                direct.no_link(low, [dict({'tag': 'controller', '0x3300': 0}, **extra)])
        for extra in ('LAB-HPD 1 22000', 'MC40 factory 100 1 15', 'MC40 refresh 200 1 15'):
            with self.assertRaises(ValueError):
                direct.no_link([extra]+low, [])
        for tag in ('handler', '0x3300', 'callback', 'refresh', 'job_input'):
            with self.assertRaises(ValueError):
                direct.no_link(low, [{'tag': tag, '0x3300': 0, 'sink': 0, 'regs': [21], 'frame34': [0, 1, 21]}])

    @patch.object(direct.media, 'compare', return_value=True)
    def test_paired_boot_controls(self, compare):
        a = dict(build='C1.70', name='170A', boot='first', initial={'flash': 'a'},
                 registration={'before': 'same'})
        b = dict(a, name='170B', boot='second')
        self.assertTrue(direct.compare(None, a, None, b))
        for change in (dict(build='C1.62'), dict(boot='first'), dict(initial={'flash': 'b'}),
                       dict(registration={'before': 'other'}), dict(name='170A')):
            with self.assertRaises(ValueError):
                direct.compare(None, a, None, dict(b, **change))
        compare.assert_called_once()

    def test_graph_epoch_and_partial_color_are_not_credit(self):
        reg = dict(publish=15, release=50)
        item = dict(shown=14, verified=True, raw=3, boot='one', instance=15,
                    mode=10, raw_ns=20, load=45, newest=4, profile='partial', digest='x')
        a = direct.credit([item], reg, 'one')
        self.assertEqual((a['newest'], a['full_raws'], a['raws']), (0, [], [3]))
        b = direct.credit([dict(item, profile='nlog')], reg, 'one')
        self.assertEqual((b['full_pixels'], b['full_presentations']), (1, 14))
        for change in (dict(instance=16), dict(boot='two'), dict(load=50), dict(mode=21)):
            with self.assertRaises(ValueError):
                direct.credit([dict(item, **change)], reg, 'one')

    def test_repeated_treatment_does_not_change_preset(self):
        self.assertEqual(direct.delta(self.base, self.b, 'D', self.preset), {'0x46e': [0, 1]})
        self.b[0x50c] = 128
        with self.assertRaises(ValueError):
            direct.delta(self.base, self.b, 'D', self.preset)

    def test_repeat_is_not_two_paths_to_the_same_log(self):
        a = dict(name='170D', build='C1.70', initial='x', boot='first',
                 registration=dict(writes=2, changes={'x': [0, 1]}),
                 media={'sha256': 'same'}, sources=[dict(raw=4)], times={})
        with self.assertRaises(ValueError):
            direct.repeat(a, a)
        b = dict(a, name='170D2', boot='second', sources=[dict(raw=5)])
        result = direct.repeat(a, b)
        self.assertTrue(result['same_movie'])
        self.assertFalse(result['same_sources'])
