"""Public checks of the row oracle and sanitized records, without private firmware."""

import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
try:
    import movie_iip_model
    from avc_pixel_planes import CHROMA, C_SIZE, POISON, Y_SIZE, digest, luma
    from avc_producer_stream import CARD, C_OFFSET, GAP, SIZE, SOURCE, fresh_output, source_bytes, transfers
    from check_avc_pixels import NEXT_TRACE
    from check_avc_producer import TRACE
finally:
    sys.path.pop(0)


class LiveRowTests(unittest.TestCase):
    def test_device_preserves_live_row_opt_in(self):
        trace = object()
        with patch.object(movie_iip_model, 'Device') as constructor:
            movie_iip_model.device(trace)
            constructor.assert_called_once_with(trace, phase_y=False, chroma=False, live_row=False)
            movie_iip_model.device(trace, phase_y=True, chroma=True, live_row=True)
            constructor.assert_called_with(trace, phase_y=True, chroma=True, live_row=True)

    def test_require_the_whole_transaction_as_well_as_fresh_bytes(self):
        pair = CARD, CARD + C_OFFSET
        io = list(transfers(pair))
        self.assertEqual(len(io), 3240)
        self.assertEqual(io[2], ('read', SOURCE + 2016, 1920))
        self.assertEqual(io[2159], ('write', CARD + Y_SIZE - 1920, 1920))
        self.assertEqual(io[2160:2162], [('read', SOURCE + GAP, 1920), ('write', pair[1], 1920)])
        self.assertEqual(io[-1], ('write', pair[1] + C_SIZE - 1920, 1920))
        y = luma('A')
        self.assertTrue(fresh_output(io, pair, y, y, CHROMA))
        for bad in ([], io[:-1], io + [io[-1]], io[:2] + io[:2] + io[4:]):
            self.assertFalse(fresh_output(bad, pair, y, y, CHROMA))
        self.assertFalse(fresh_output(io, pair, y, luma('B'), CHROMA))
        self.assertFalse(fresh_output(io, pair, y, y, POISON * C_SIZE))

    def test_native_buffers_not_the_earlier_supplied_pairs(self):
        old = json.loads(NEXT_TRACE.read_text())
        trace = json.loads(TRACE.read_text())
        self.assertEqual(set(trace), {'C1.62', 'C1.70'})
        for build, case in trace.items():
            with self.subTest(build=build):
                cfg, run = case['config'], case['continuous']
                self.assertEqual(cfg['sha256'], old[build]['master_sha256'])
                self.assertEqual((cfg['mode'], cfg['kind'], cfg['config_4d4_to_4d6']), (6, 9, [0, 1, 0]))
                self.assertEqual(cfg['avc']['preset'], [1, 5, 0])
                self.assertEqual(cfg['previous_raw_rate_avc']['rate'], [25000, 1000])
                self.assertEqual(run['setup']['duration_ms'], 2000)
                self.assertEqual(run['file'], old[build]['file'])
                self.assertEqual(run['writes_per_tick'], [1620] * 120)
                self.assertEqual(len(set(run['y_sha256'])), 120)
                slots = run['slot_indices']
                self.assertEqual((len(slots), len(set(slots)), slots.count(0)), (120, 80, 1))
                self.assertEqual([slots[i] for i in (0, 60)], [0, 45])
                self.assertLessEqual(CARD + SIZE * cfg['capacity'], 1 << 32)
                previous = {}
                for n, index in enumerate(slots):
                    self.assertGreaterEqual(run['frames_done_at_submit'][n], previous.get(index, 0))
                    previous[index] = n + 1
                for j, entry in enumerate(run['idrs']):
                    y = luma('AB'[j])
                    n = 60 * j
                    base = CARD + slots[n] * SIZE
                    stamp = entry['producer']
                    self.assertEqual(stamp['source_sha256'], digest(source_bytes(y)))
                    self.assertEqual(stamp['submit']['args'][0], hex(int(stamp['slot'], 16) + 0x18))
                    self.assertEqual(entry['ring_append'][2:], [hex(base), hex(base + C_OFFSET)])
                    reads = entry['avc']['reads']
                    self.assertEqual([r['address'] for r in reads], entry['ring_append'][2:])
                    self.assertEqual([r['sha256'] for r in reads], [digest(y), digest(CHROMA)])
                    self.assertEqual(entry['sample'], old[build]['idrs'][j]['sample'])
                    self.assertEqual(entry['sample']['pts'], 1001 * n)

    def test_accepted_descriptors_are_not_a_freshness_oracle(self):
        for case in json.loads(TRACE.read_text()).values():
            run, controls = case['continuous'], case['controls']
            self.assertEqual(set(controls), {'absent', 'repeat', 'pin'})
            self.assertEqual(controls['absent']['y_sha256'], digest(POISON * Y_SIZE))
            for key, negative in controls.items():
                reference = run['idrs'][0]['producer'] if key == 'absent' else run['first_reuse']
                for field in ('source_sha256', 'row', 'generation', 'slot', 'submit', 'status'):
                    self.assertEqual(negative[field], reference[field])
                self.assertEqual(negative['submit']['result'], 1)
                self.assertFalse(negative['fresh'])
                self.assertEqual(negative['transactions'], 0)
                self.assertNotEqual(negative['y_sha256'], reference['y_sha256'])
                if key != 'absent':
                    self.assertEqual((negative['generation'], negative['previous']), (31, 2))
                    self.assertEqual(negative['y_sha256'], run['y_sha256'][1])
