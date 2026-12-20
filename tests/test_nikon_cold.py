"""Public counterexamples to promotion of an unrelated cold recording."""
import copy
from hashlib import sha256
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_cold import FREE, contrast, verify_fhd, verify_flow, verify_live, verify_transport
from check_nikon_joint import SITES, edid
from check_nikon_profile import PRESETS
from run_nikon_ddc import PATH_SITES, request


def transport():
    rows = []
    for i, tag in enumerate(('base', 'cta')):
        rows += [['irq', 132, {}] for _ in range(16)]
        rows += [['completion', 0, {'r1': 0x800000}], ['after_wait', 1, {}],
                 [tag, 0, dict(block=sha256(edid(True)[128*i:128*i+128]).hexdigest())]]
    return rows + [['handler', 0, dict(sink=1, report=[1, 18])]]


def trace(build):
    state = {hex(k): v for k, v in request(1, 10, 'off')}
    state.update({'sink': 1, '0x161e': 1, '0x1620': 4, '0x16a5': 0, '0x1688': 0,
                  '0x16bf': 0, '0x1906': 0, 'snapshot168': 0})
    return transport() + [
        ['selector', 0, dict(state, value=0)], ['intent', 1, state], ['transition', 1, state],
        ['trigger', 0, dict(state, value=0)], ['before_request', 77, state],
        ['admit', 0, dict(state, inhibit=0)], ['accepted', 0, state],
        ['fields', 0, dict(state, record='a'*64, preset=[1, PRESETS[build]['STANDARD']],
                           converted=[140, 136, 132])], ['finished', 0, state]]


class ColdTests(unittest.TestCase):
    def test_parser_input_not_just_wait_or_checksum(self):
        for i, build in enumerate(('C1.70', 'C1.62')):
            self.assertEqual((PATH_SITES['base'][i], PATH_SITES['cta'][i]), SITES[build].parser)
            self.assertEqual(PATH_SITES['handler'][i], SITES[build].handler)
        verify_transport(transport())
        for index in (0, 15, 16, -3, -2, -1):
            rows = transport()
            del rows[index]
            with self.assertRaises(ValueError):
                verify_transport(rows)
        rows = transport()
        rows[-2][2]['block'] = sha256(edid(False)[128:]).hexdigest()
        with self.assertRaisesRegex(ValueError, 'parser'):
            verify_transport(rows)

    def test_live_requires_matching_control_and_in_record_conversion(self):
        for build in ('C1.70', 'C1.62'):
            def check(rows):
                return verify_live(rows, build, 'late', 'fields', request(1, 10, 'off'), 77)

            self.assertEqual(check(trace(build)), 1)
            for tag, key, wrong in [('trigger', 'value', 1), ('accepted', '0x16a5', 1),
                                    ('finished', '0x1688', 1), ('admit', 'inhibit', 1),
                                    ('fields', 'preset', [1, 0x119ee338]), ('fields', '0xc02', 5),
                                    ('fields', 'converted', [128, 128, 128])]:
                rows = trace(build)
                row = next(r for r in rows if r[0] == tag)
                row[2] = dict(row[2], **{key: wrong})
                with self.subTest(tag=tag, key=key), self.assertRaises(ValueError):
                    check(rows)
            rows = trace(build)
            rows.append(rows.pop(-2))
            with self.assertRaisesRegex(ValueError, 'missing or mixed'):
                check(rows)

    def test_early_close_cannot_substitute_for_stop_or_final_tail(self):
        rows = [['close', 0], ['slot', 0, 5, FREE], ['request', 77, 0x1045ab75],
                ['admit', 1, 0, 1, 1, 1, 1, 5, FREE], ['start', 77, 1],
                ['enqueue', 1], ['stop', 0], ['fs_close'], ['switch'], ['moov'],
                ['join'], ['joined', 0], ['close', 0]]
        self.assertEqual(verify_flow(rows, 'C1.70'), 77)
        for i in range(1, len(rows)):
            with self.assertRaises(ValueError):
                verify_flow(rows[:i]+rows[i+1:], 'C1.70')
        with self.assertRaises(ValueError):
            verify_flow(rows, 'C1.62')

    def test_no_request_is_not_denied_admission(self):
        rows = [['slot', 0, 5, FREE], ['gate', 1, 1, 1]]
        controls = transport() + [['ready', 0, trace('C1.70')[-1][2]]]
        args = (controls, request(1, 10, 'off'), 'record')
        self.assertEqual(contrast(rows, *args)['stop'], 'no_upper_request')
        for bad in ([['gate', 1, 1, 1]], rows + [['admit', 0]], rows + [['request', 0]]):
            with self.assertRaises(ValueError):
                contrast(bad, *args)

    def test_mismatch_needs_both_uhd_metadata_and_fhd_decoding(self):
        import json
        from unittest.mock import Mock, patch
        from test_w8_recorded_mov import miniature, pack
        from check_nikon_cold import uhd_mismatch

        source = miniature()
        label = source.index(b'avc1') + 28
        path = Mock()
        path.read_bytes.return_value = source
        with self.assertRaisesRegex(ValueError, 'unexpected UHD'):
            uhd_mismatch(path)
        path.read_bytes.return_value = source[:label] + pack('HH', 3840, 2160) + source[label+4:]
        observed = dict(codec_name='h264', width=1920, height=1080, pix_fmt='yuv420p',
                        nb_frames='2', nb_read_frames='2')
        with patch('check_nikon_cold.subprocess.check_output') as ffprobe:
            ffprobe.return_value = json.dumps(dict(streams=[observed]))
            self.assertEqual(uhd_mismatch(path)['geometry'], 'FAIL')
            ffprobe.return_value = json.dumps(dict(streams=[dict(observed, nb_read_frames='1')]))
            with self.assertRaisesRegex(ValueError, 'fixed-FHD'):
                uhd_mismatch(path)

    def test_edit_list_and_audio_units_are_separate(self):
        report = dict(bytes=10, sha256='a'*64, movie_duration=5005, movie_timescale=30000,
                      video=dict(width=1920, height=1080, timescale=30000, duration=5005,
                                 samples=[dict(duration=1001) for _ in range(5)], sample_count=5,
                                 presented_count=4, distinct_idr_pixels=1),
                      audio=dict(channels=2, depth=16, sample_rate=48000, timescale=48000,
                                 sample_count=8008, duration=8008),
                      untrimmed=dict(decoded=5), presentation=dict(decoded=4))
        self.assertEqual(verify_fhd(report)['presented'], 4)
        for track, field, invalid in [('audio', 'sample_count', 8007), ('video', 'timescale', 25000),
                                      ('presentation', 'decoded', 5), ('untrimmed', 'decoded', 4)]:
            obj = copy.deepcopy(report)
            obj[track][field] = invalid
            with self.assertRaises(ValueError):
                verify_fhd(obj)
