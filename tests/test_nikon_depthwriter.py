"""Word path, byte-control rejection and unchanged legacy avcC framing."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_depthwriter as writer
from nikon_codec import _sps_geometry


class DepthWriterTests(unittest.TestCase):
    def test_exact_parameter_sets_by_depth(self):
        for depth, prefix, suffix in [
                (8, '67f41028aeb80f0044fcb0800001f48000753002', '68ee01af2c'),
                (10, '67f41028a6eb80f0044fcb0800001f480007530020', '68ee009bcb')]:
            sps, pps = bytes.fromhex(prefix), bytes.fromhex(suffix)
            codec = bytes.fromhex('01f41028ffe100')+bytes([len(sps)])+sps+b'\1\0\5'+pps
            self.assertEqual(writer.avc.parameter_sets(codec, depth), (sps, pps))
            self.assertEqual(_sps_geometry(sps, depth=depth)['height'], 1080)
            with self.assertRaises(ValueError):
                writer.avc.parameter_sets(codec, 18-depth)
            with self.assertRaises(ValueError):
                _sps_geometry(sps, depth=18-depth)
            with self.assertRaises(ValueError):
                writer.avc.parameter_sets(codec[:-1], depth)

    def test_10bit_tap_must_match_raw_stage_not_byte_shadow(self):
        rows = ['VF 10 job 54', 'D10 stage 10 54 words', 'LV stage 10 54 0 raw y c byte',
                'TP 12 sync 0 0 42 8207', 'LV take 12 0 54 2 byte', 'D10 take 12 54 words',
                'VF 12 nal 0 1 1 hash']

        def check(lines):
            frames = [dict(source_fe=54, sync_ns=12, diagnostic_sha256='byte')]
            writer.join(lines, {54: (10, ['raw', 'y', 'c', 'byte'])}, frames)
            return frames[0]['diagnostic_sha256']

        self.assertEqual(check(rows), 'words')
        for wrong in [rows[:-1], rows[::-1], rows[:-2]+rows[-2:][::-1],
                      rows[:-2]+['D10 take 12 54 byte', rows[-1]],
                      rows[:-2]+['D10 take 11 54 words', rows[-1]],
                      rows[:-2]+['D10 take 12 53 words', rows[-1]],
                      [s.replace('words', 'byte') for s in rows]]:
            with self.assertRaises(ValueError):
                check(wrong)
