from hashlib import sha256
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_ddc import Controller, Input, edid, responder, verify_request
from check_nikon_joint import Replay, SITES
from run_nikon_ddc import SINK, observer_case, merge_settings, request, preflight_grid
from test_nikon_admission import delivered


class DdcTest(unittest.TestCase):
    def test_byte_lanes_latched_until_next_response(self):
        with responder() as lib:
            bus = Controller(lib, bytes(range(256)), Input(maximum_bytes=120))
            for device, offset, command in [(0x51, 0, 4), (0x50, 1, 4), (0x50, 120, 4), (0x50, 112, 3)]:
                bus.write(0x2017f800, device)
                bus.write(0x2017f804, offset)
                bus.write(0x2017f810, command)
                self.assertEqual(bus.read(0x201605c0), 0)
            bus.write(0x2017f810, 4)
            self.assertEqual(bus.read(0x201605c0), 4)
            bus.write(0x2017f804, 0)
            bus.write(0x2017f810, 4)
            bus.write(0x20160414, 1)
            self.assertEqual(bus.read(0x20160414), 2)
            bus.write(0x20160414, 2)
            self.assertEqual(bus.read(0x201605c0), 0)
            self.assertEqual([bus.read(0x2017f880+4*i) for i in range(8)], list(range(112, 120)))
            self.assertEqual(bus.counts(), [4, 1, 1, 8])

    def test_request_requires_both_blocks_and_class(self):
        row = dict(delivered(), request=[1, 0, 'off'], traffic=[32, 32, 32, 256],
                   parsed=[sha256(edid(True)[i:i+128]).hexdigest() for i in (0, 128)],
                   sink=1, report=[[0x4206101e, 1, 18]], saved=[0, 0, 0])
        verify_request('C1.70', row)
        for override in [dict(sink=2), dict(parsed=row['parsed'][:1]), dict(traffic=[32, 32, 31, 256]),
                         dict(report=[]), dict(saved=[1, 0, 0]), dict(output_job=[17, 10])]:
            with self.subTest(override=override), self.assertRaises(ValueError):
                verify_request('C1.70', dict(row, **override))

    def test_runner_observes_same_sink_cells_without_unicorn_dependency(self):
        self.assertEqual(SINK, tuple(SITES[b].sink_class for b in ('C1.70', 'C1.62')))

    def test_observer_controls_do_not_silently_change_media(self):
        self.assertEqual(observer_case('record', 'plain'), 'plain')
        self.assertEqual(observer_case('record', 'stock'), 'record')
        for medium in ('absent', 'unformatted', 'full'):
            self.assertEqual(observer_case(medium, 'ddc'), medium)
            with self.assertRaises(ValueError):
                observer_case(medium, 'plain')

    def test_preflight_grid_distinguishes_saved_requests_from_boot(self):
        def fake(build, master, upstream, output, arm, medium, inputs, **options):
            self.assertTrue(options['preflight'])
            self.assertIsNone(output)
            return dict(settings=inputs, journal=dict(records=94, sha256=sha256(repr(inputs).encode()).hexdigest()))

        with patch('run_nikon_ddc.launch', side_effect=fake):
            result = preflight_grid('C1.70', None, None, Path(__file__))
        self.assertEqual(result['cold_run'], 'not_attempted')
        self.assertEqual(len(result['journals']), 12)
        for row in result['journals']:
            size, depth, tone = row['request']
            cells = dict(row['settings'])
            self.assertEqual([cells[k] for k in (0xc01, 0xc02, 0x126d, 0x126e, 0x12a4)],
                             [size, 4, depth, int(tone == 'nlog'), int(tone == 'hlg')])
            self.assertEqual(row['menu_negative'], bool(depth and tone != 'off'))
        alias = dict(settings=[], journal=dict(records=94, sha256='same'))
        with patch('run_nikon_ddc.launch', return_value=alias), self.assertRaisesRegex(ValueError, 'aliased'):
            preflight_grid('C1.62', None, None, Path(__file__))

    def test_replace_not_append(self):
        inputs = request(2, 8, 'hlg')
        self.assertEqual(merge_settings([(5, 6), (0xc02, 5)], inputs), [(5, 6)] + inputs)
        self.assertEqual(dict(inputs)[0x12a4], 1)
        for wrong in [[], [(0xc02, 4)], [(0xc02, 5)]*2]:
            with self.assertRaises(ValueError):
                merge_settings(wrong, inputs)
        for batch in [[], [(1, 2)]*2, list(enumerate(range(9)))]:
            with self.assertRaises(ValueError):
                Replay.apply_format_request(None, batch)
