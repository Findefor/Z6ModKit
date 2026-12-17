"""Public, firmware-free checks for the L1 FAT32 media oracle."""
from io import BytesIO
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1]/'scripts'), *sys.path]):
    import check_safety_media_faults as media


def fixture():
    # The file chain goes backwards: cluster 6, then cluster 5.
    image, fat = bytearray(5*128), bytearray(7*4)
    for n in range(2, 7):
        struct.pack_into('<I', fat, 4*n, 5 if n == 6 else 0xfffffff)
    for n, name in enumerate((b'DCIM       ', b'100NZ6_2   ', b'DSC_0001MOV')):
        pos = n*128
        image[pos:pos+11] = name
        image[pos+11] = 0x10 if n < 2 else 0x20
        struct.pack_into('<H', image, pos+26, (3, 4, 6)[n])
    struct.pack_into('<I', image, 2*128+28, 196)
    image[3*128:] = b'b'*128+b'a'*128
    return image, fat


class MediaFaultTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(media.TRACE.read_text())

    def test_fragmented_chain_and_slack(self):
        raw, fat = fixture()
        pos, size, blocks, data = media.walk(BytesIO(raw), fat, 0, 128, 2)
        self.assertEqual((pos, size, blocks), (284, 196, [(6, 512), (5, 384)]))
        self.assertEqual(data[:size], b'a'*128+b'b'*68)
        self.assertEqual(data[size:], b'b'*60)

    def test_bad_chain_or_size(self):
        for fault in ('cycle', 'free', 'eof'):
            with self.subTest(fault=fault), self.assertRaises(AssertionError):
                image, fat = fixture()
                if fault == 'eof':
                    struct.pack_into('<I', image, 284, 257)
                else:
                    struct.pack_into('<I', fat, 5*4, 6 if fault == 'cycle' else 0)
                media.walk(BytesIO(image), fat, 0, 128, 2)

    @patch.object(media, 'OFFSET', 512)
    @patch.object(media, 'LENGTH', 2048)
    def test_classify_without_status(self):
        old, goal = b'A'*2048, b'B'*2048
        self.assertEqual(media.classify(old, goal, old, 2048, True), 'direct')
        self.assertEqual(media.classify(old, goal, goal, 2048, True), 'inverse')
        self.assertEqual(media.classify(old, goal, goal, 2048, False), 'split_fat')
        self.assertEqual(media.classify(old, goal, goal, 1024, True), 'short_eof')
        for n, expected in ((512, 'stale'), (1024, 'mixed')):
            data = goal[:n]+old[n:1536]+goal[1536:]
            self.assertEqual(media.classify(old, goal, data, 2048, True), expected)
            with self.assertRaises(AssertionError):
                media.classify(old, goal, data[:-1]+b'!', 2048, True)
            with self.assertRaises(AssertionError):
                media.classify(old, goal, data, 1024, True)

    def test_documented_witness(self):
        media.validate(self.report)

    def test_wrong_retry(self):
        self.report['trials'][7]['observed'] = 'inverse'
        with self.assertRaises(AssertionError):
            media.validate(self.report)

    def test_fat_conflict_hidden_by_correct_payload(self):
        obs = self.report['states']['split_fat']
        obs['fat'][1] = obs['fat'][0]
        with self.assertRaises(AssertionError):
            media.validate(self.report)

    def test_audio_cut_hidden_by_video(self):
        self.report['states']['short_eof']['pcm_bytes'] = 391680
        with self.assertRaises(AssertionError):
            media.validate(self.report)

    def test_skips_repeat_the_error(self):
        self.report['states']['mixed']['changed_pictures'] = [49]
        with self.assertRaises(AssertionError):
            media.validate(self.report)


if __name__ == '__main__':
    unittest.main()
