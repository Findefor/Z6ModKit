"""Public oracle controls, no FFmpeg, Nikon file or device required."""

from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch


with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    from check_safety_av_sequence import (
        AUDIO_COUNT, BLOCK, IDS, PULSE_AT, SHIFT_AUDIO, Track, expand_ticks, frame, label_id,
        DurationMismatch, NonIncreasingTime, movie_clock,
        marker_witness, packet_readback, phase_offsets, picture_id, require_mdat_coverage, waveform,
    )

    from verify_movie_file import Box


class AVSequenceTests(unittest.TestCase):
    def test_label_does_not_establish_picture_identity(self):
        actual = frame(2, 1)
        self.assertEqual(label_id(actual), 2)
        self.assertEqual(picture_id(actual), 1)
        self.assertNotEqual(actual, frame(2, 2))

    def test_audio_lag_moves_waveform_without_losing_markers_or_samples(self):
        nominal, lagged = waveform(), waveform(SHIFT_AUDIO)
        self.assertEqual(len(nominal), len(lagged))
        self.assertEqual(len(lagged) // 2, AUDIO_COUNT)
        expected = [(i, PULSE_AT + i * BLOCK) for i in IDS]
        self.assertEqual(marker_witness(nominal), expected)
        self.assertEqual(marker_witness(lagged), [(i, start + SHIFT_AUDIO) for i, start in expected])

        wrong = bytearray(lagged)
        first = 2 * (PULSE_AT + SHIFT_AUDIO)
        struct.pack_into('<h', wrong, first, 17)
        self.assertEqual(marker_witness(wrong)[0], (None, PULSE_AT + SHIFT_AUDIO))

    def test_sync_uses_packet_pts_and_rejects_ambiguous_generation(self):
        markers = marker_witness(waveform())
        self.assertEqual(phase_offsets(IDS, [0, 1000, 2250, 3000, 4000, 5000], markers),
                         [0, 0, -500, 0, 0, 0])
        self.assertEqual(phase_offsets([0, 1, 1, 3, 4, 5], [0, 1000, 2000, 3000, 4000, 5000], markers),
                         [0, None, None, 0, 0, 0])

    def test_mdat_coverage_rejects_overlap_hole_and_overrun(self):
        media = Box('mdat', 0, 8, 24)
        require_mdat_coverage(media, [(16, 8), (8, 8)])
        for spans in ([(8, 8), (15, 8)], [(8, 8), (17, 7)], [(8, 8), (16, 9)], [(8, 8)]):
            with self.subTest(spans=spans), self.assertRaises(AssertionError):
                require_mdat_coverage(media, spans)

    def test_track_rounding_and_corrupt_header_durations(self):
        def box(kind, body):
            return struct.pack('>I4s', len(body) + 8, kind) + body

        video = Track('vide', 'raw ', 24000, 5000, [], [], [])
        audio = Track('soun', 'sowt', 48000, 12000, [], [], [])

        def inspect(movie=250, v=209, a=250):
            mvhd = box(b'mvhd', bytes(12) + struct.pack('>II', 1000, movie))
            vbox, abox = [box(b'tkhd', bytes(20) + struct.pack('>I', d)) for d in (v, a)]
            moov = Box('moov', 0, 0, len(mvhd))
            start = len(mvhd)
            tracks = [Box('trak', start, start, start + len(vbox)),
                      Box('trak', start + len(vbox), start + len(vbox), start + len(vbox + abox))]
            return movie_clock(mvhd + vbox + abox, moov, tracks, [video, audio])

        self.assertEqual(inspect()['tracks'], {'vide': 209, 'soun': 250})
        for change in (dict(movie=1_000_000), dict(v=1_000_000), dict(a=1_000_000), dict(v=208)):
            with self.subTest(change=change), self.assertRaises(DurationMismatch):
                inspect(**change)

    def test_equal_times_do_not_pass_even_when_duration_is_correct(self):
        ticks = expand_ticks([(1, 1000), (1, 1250), (1, 750), (3, 1000)], 6)
        self.assertEqual(sum(ticks), 6000)
        with self.assertRaises(NonIncreasingTime):
            expand_ticks([(1, 1000), (1, 0), (1, 2000), (3, 1000)], 6)

    def test_grouped_pcm_packet_must_match_byte_ranges_and_durations(self):
        track = Track('soun', 'sowt', 48000, 3, [(8, 2), (10, 2), (26, 2)], [1, 1, 1], [0, 1, 2])
        rows = [dict(pts=0, dts=0, duration=2, pos=8, size=4),
                dict(pts=2, dts=2, duration=1, pos=26, size=2)]
        self.assertEqual(packet_readback(track, rows)['duration'], 3)
        for key, value in (('size', 6), ('duration', 1), ('dts', 1), ('pos', 10)):
            with self.subTest(key=key), self.assertRaises(AssertionError):
                packet_readback(track, [dict(rows[0], **{key: value}), rows[1]])
