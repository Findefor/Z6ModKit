"""Public live-color controls: synthetic data only."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_live_color as live


class LiveColor(unittest.TestCase):
    def test_same_request_is_not_a_six_window_match(self):
        image = b''.join(bytes([i])*410 for i in range(20))
        regs = bytearray(0x6000)
        for i, off in enumerate(live.RGB):
            regs[off:off+410] = bytes([i+2])*410
        with patch.dict(live.SITES, {'mock': (0, 0, live.BASE, live.BASE+820)}), \
                patch.dict(live.HLG, {'mock': live.BASE+8*410}):
            self.assertEqual(live.rom_match(image, 'mock', 'nlog', regs), hex(live.BASE+820))
            with self.assertRaisesRegex(ValueError, 'live RGB'):
                live.rom_match(image, 'mock', 'hlg', regs)
            regs[live.RGB[-1]+409] ^= 1
            with self.assertRaisesRegex(ValueError, 'live RGB'):
                live.rom_match(image, 'mock', 'nlog', regs)

    def test_missing_slot_and_adjacent_generation(self):
        data = ['LC fe 55 6064 1138 2022 1138 2 0 3040 0x1p+0 4096 4096 '+
                '0x1p+0 '*4+'digest 100 200 300 400', 'TP 123 raw 55', 'PX 0 raw 55 1 abc']
        job = dict(mirror=2, address='200', time=123, hashes=['abc'])
        self.assertEqual(live.render(data, job)['gains'], [1]*4)
        with self.assertRaisesRegex(ValueError, 'slot'):
            live.render(data, dict(job, mirror=4))
        with self.assertRaisesRegex(ValueError, 'unbound'):
            live.render([data[0], 'TP 123 raw 54', data[2]], job)
        with self.assertRaisesRegex(ValueError, 'gain'):
            live.render([data[0].replace('4096 4096', '2048 2048'), *data[1:]], job)

    def test_no_intent_must_have_witnessed_cache_and_silent_encoder(self):
        config = dict(build='C1.70', sites={k: v[0] for k, v in {**live.REC_SITES, **live.PATH_SITES}.items()})
        config['sites']['intent'] = 0x103ec07c
        report = dict(keys='v@20,r@35', observed_keys=1, slot=[(5, live.fidelity.cold.FREE)],
                      stage='no_intent_observed', decisions=[dict(
                          live=[0, 1, 0, 0, 0], gate=[1, 1, 0], cache=[34, 0, 512], inhibit=0, scalar=0)])
        trace = [[tag, 0, {'sink': 1, '0x168c': 1, 'snapshot_tone': [0, 1, 0]}]
                 for tag in ('commit', 'key', 'condition', 'result')]
        lines = [f'TP {t} stop 0 {config["sites"][tag]} 0' for (tag, _, _), t in zip(
            trace, [10, 35000000000, 35000000001, 35000000002])]

        def check(events, log, end=30):
            return live.state(report, events, config, log, 'nlog', 20, end, {}, {})

        self.assertEqual(check(trace, lines)['reads'], 0)
        with self.assertRaisesRegex(ValueError, 'encoder activity'):
            check(trace, lines+['TP 3456789 slot 1084 0 123'])
        with self.assertRaisesRegex(ValueError, 'order'):
            check(trace, lines, 36_000_000_000)
        changed = deepcopy(trace)
        changed[0][2]['snapshot_tone'] = [0, 0, 1]
        with self.assertRaisesRegex(ValueError, 'snapshot'):
            check(changed, lines)

    def test_same_raw_comparison_rejects_an_unmatched_matrix_or_raw(self):
        arms = {}
        for i, tone in enumerate(('nlog', 'hlg')):
            arms[tone] = dict(fixture={'knobs': dict.fromkeys(
                ('rggb_q8', 'pre_offset', 'post_offset', 'tone_offset',
                 'primary_q10', 'ycc_q9', 'gain_weights'), 1)},
                gain_ranges=[[4096, 4096]]*4, renders=dict(count=2, matches_fe55=2),
                bars=dict(w1=i, developed=i, stages=dict(tone_index=2, rgb_q15=i)))
        data = {'nlog': (b'input', b'y1', None, b'w1'), 'hlg': (b'input', b'y2', None, b'w2')}
        live.same_raw(arms, data)
        with self.assertRaisesRegex(ValueError, 'unmatched'):
            live.same_raw(arms, dict(data, hlg=(b'other', *data['hlg'][1:])))
        arms['hlg']['fixture']['knobs']['ycc_q9'] = 2
        with self.assertRaisesRegex(ValueError, 'ycc_q9'):
            live.same_raw(arms, data)

    def test_crossing_never_replaces_individual_fields_or_the_raw(self):
        n = 2014*525
        regs = dict(off=b'reg-A', nlog=b'reg-B')
        inputs = dict(off=(b'raw-A', bytes(n), b'c', None, None),
                      nlog=(b'raw-B', b'x'*n, b'd', None, None))

        def develop(command, *, input):
            self.assertEqual(command, ['test-model'])
            value = {b'reg-Araw-A': 0, b'reg-Araw-B': 1, b'reg-Braw-A': 2, b'reg-Braw-B': 120}[input]
            return bytes([value])*n+(b'c' if input.endswith(b'A') else b'd')

        with patch.object(live.subprocess, 'check_output', side_effect=develop):
            result = live.crossing('test-model', inputs, regs)
            self.assertEqual(result['nlog']['off']['bar_y'], [1, 1])
            self.assertEqual(result['off']['nlog']['changed_y'], n)
            with self.assertRaisesRegex(ValueError, 'diagonal'):
                live.crossing('test-model', inputs, dict(off=regs['nlog'], nlog=regs['off']))

    def test_no_unmatched_source_or_substitute_rgb(self):
        arms = {t: dict(build='C1.70', source='a', initial={'card.img': 'b', 'flash.img': t},
                        rec={'cache': [1]}, planes=[t], gain_ranges=[[4096, 4096]]*4,
                        fixture={'knobs': {'rgb_windows_sha256': [t]*6}}) for t in live.TONES}
        live.triplet(arms)
        for change in (dict(source='c'), dict(build='C1.62'), dict(gain_ranges=[[4096, 4095]]*4),
                       dict(fixture=arms['hlg']['fixture'])):
            with self.assertRaises(ValueError):
                live.triplet(dict(arms, nlog=dict(arms['nlog'], **change)))


if __name__ == '__main__':
    unittest.main()
