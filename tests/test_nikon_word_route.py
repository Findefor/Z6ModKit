"""Software extensions are scoped to this frame, component and address."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_word_writer as writer
import check_nikon_word_route as words
import nikon_word_path as wp


class Word(unittest.TestCase):
    def setUp(self):
        self.lines = ['PX 0 dev 2 0 a', 'WB develop 2 568955 a',
                      'WB written 2 5343106 3110400 b', 'AC written 3 2 0 1 c',
                      'AC load 4 0 0 0', 'WB load 4 0 2 d', 'VF 4 nal 0 1 1 v']
        self.frames = [dict(develop=2, sync_ns=4)]

    def test_extensions_require_current_storage(self):
        self.assertEqual(writer.suffixes(self.lines, self.frames)[0],
                         dict(develop=2, sync_ns=4, planar='d', low_w8='a', low_w1='b'))
        newer = [s.replace(' 2 ', ' 3 ') for s in self.lines[:4]]
        for bad in (self.lines[:2]+newer[:2]+self.lines[2:],
                    self.lines[:4]+newer+self.lines[4:], self.lines[:-1], self.lines[1:],
                    [s.replace('3110400', '3110399') for s in self.lines],
                    [s.replace('5343106', '5343105') for s in self.lines],
                    [s.replace('568955', '568954') for s in self.lines]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                writer.suffixes(bad, self.frames)

    def test_pins_precede_generation(self):
        for generate in (wp.widen_mipu, wp.widen_iip):
            with self.assertRaisesRegex(ValueError, 'different upstream'):
                generate(b'different release')

    def test_actual_high_bytes_and_all_suffixes(self):
        y = np.arange(1920*1080, dtype=np.uint16) % 1024
        u = np.resize(y+1, 960*540) % 1024
        v = (u+7) % 1024
        planar = np.concatenate((y, u, v)).astype('<u2').tobytes()
        high = (np.concatenate((y, np.column_stack((u, v)).ravel())) >> 2).astype('u1').tobytes()
        self.assertEqual(words.validate_words(high, planar), [15, 15, 15])
        with self.assertRaises(ValueError):
            words.validate_words(high[:-1]+bytes([high[-1]^1]), planar)
        shifted = (np.frombuffer(planar, '<u2') & 1020).tobytes()
        self.assertEqual(words.validate_words(high, shifted), [1, 1, 1])

    def test_isolate_each_w8_suffix(self):
        with patch.object(words, 'run', return_value=(b'new', None, b'', b'\x02')):
            with self.assertRaisesRegex(ValueError, 'W8 mask'):
                words.ablate(None, None, None, b'old', b'\x03', b'')
        zero = bytes(words.precision.FRAME_BYTES)
        with patch.object(words, 'run', return_value=(b'hi', None, zero, b'\x02')):
            with self.assertRaisesRegex(ValueError, 'suffix did not affect'):
                words.ablate(None, None, None, b'hi', b'\x03', zero)

    def test_only_confirmed_guest_preview_before_w1(self):
        frames = [dict(develop=2, consumer='W3', w1_ns=3000000, pair=['50', '60'])]
        lines = ['AC row 3000000 2 4 0 1 50',
                 'PX 3 path 4 3 1000 12e400 1024 576 1024 1024',
                 'JR run 2 4 3 1000 0 0 w3<31<2a<(10000000)14<3d<2d<(10000000)w8',
                 'PX 3 path 4 1 50 60 1920 1080 1920 1920', 'WB written 2 5343106 3110400 b']
        writer.windows(lines, frames)
        short = lines[:1]+lines[3:]
        for bad in (short, lines[:3]+lines[1:], [r.replace('12e400', '12e401') for r in lines]):
            with self.assertRaises(ValueError):
                writer.windows(bad, frames)
        frames[0]['consumer'] = 'W1'
        writer.windows(short, frames)
