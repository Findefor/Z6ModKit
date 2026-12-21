"""Do not promote a missing REC handler, cached flag, START or closed file."""
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_rec import (chunk_timing, classification, sync_counts, tripod, decisions, media_result,
                             pcm_series, producer_only)
from run_nikon_ddc import request


class RecordTest(unittest.TestCase):
    def test_outcomes_are_distinct(self):
        rows = [['request', 3], ['admit', 1], ['start', 3, 1], ['stop', 0],
                ['moov'], ['join'], ['joined', 0], ['close', 0]]
        trace = [['intent'], ['before_request']]
        self.assertEqual(classification([], []), 'no_intent_observed')
        self.assertEqual(classification([], trace[:1]), 'no_upper_request')
        for n, result in [(2, 'no_start_observed'), (3, 'no_stop_observed'), (4, 'completion_unobserved'),
                          (7, 'completion_unobserved'), (8, 'closed')]:
            self.assertEqual(classification(rows[:n], trace), result)
        for tail, result in [(['admit', 0], 'admission_denied'), (['start', 3, 0], 'start_failed'),
                             (['stop', 1], 'completion_error'), (['joined', 5], 'completion_error')]:
            n = next(i for i, r in enumerate(rows) if r[0] == tail[0])
            self.assertEqual(classification(rows[:n]+[tail], trace), result)
        for bad in [rows[:1], rows+rows, rows[:1]+[['admit', 7]], rows[:2]+[['start', 4, 1]]]:
            with self.assertRaises(ValueError):
                classification(bad, trace)

    def test_missing_handler_is_only_a_producer(self):
        state = dict(snapshot_tone=[0, 1, 0], words=[0]*11+[1, 1, 0], pair=[0, 512], mode=0)
        trace = [['handler', 0, {}], ['depth_message', 0, dict(message=[5, 6, 0x16a5, 0])],
                 ['log_message', 0, dict(message=[5, 6, 0x1688, 1])], ['commit', 0, state]]
        config = dict(settings=list(map(list, request(1, 10, 'nlog'))), medium='record')
        self.assertEqual(producer_only(config, trace, 'no_intent_observed')['scope'], 'producer_only')
        with self.assertRaises(ValueError):
            producer_only(config, trace+[['key', 1, {}]], 'no_intent_observed')

    def test_return_requires_same_row_before_and_after_mask(self):
        words = [0]*43
        words[11:14] = [1, 1, 0]
        row = dict(source=5, dest=7, words=words, mode=0, pair=[0, 512])
        live = {'0x16a5': 0, '0x1688': 1, '0x16bf': 0, '0x1906': 0, 'snapshot168': 0, 'snapshot_tone': [0, 1, 0]}
        trace = [['tone_check', 0, dict(row, pair=[1, 0])], ['log_mask', 0, {}]]
        trace += [[k, 0, row.copy()] for k in ('masked', 'inhibit', 'tested', 'commit')]
        trace += [['key', 0, {'args':[0, 1]}], ['check', 0, {}], ['busy', 0, {}],
                  ['derived', 1, {}], ['permission', 1, {}], ['allowed', 1, {}], ['precheck', 0, {}],
                  ['cached', 0, dict(cache=[7, 0, 512])], ['condition', 0, live], ['result', 0, {}]]
        self.assertEqual(decisions(trace, True)[0]['masks'], ['log_mask'])
        for idx, col, value in [(1, 0, 'hlg_mask'), (2, 2, dict(row, source=8)), (-1, 1, 1),
                                (-3, 2, dict(cache=[8, 0, 512])), (8, 1, 1)]:
            bad = deepcopy(trace)
            bad[idx][col] = value
            with self.assertRaises(ValueError):
                decisions(bad, True)

        press = trace[6:]
        stop = press[:1]
        unrelated = [['key', 0, {'args': [2, 5]}]]
        for full in (True, False):
            with self.subTest(full=full):
                expected = decisions(trace, full)
                self.assertEqual(decisions(trace + press, full), expected * 2)
                self.assertEqual(decisions(trace + stop + unrelated, full), expected)
                self.assertEqual(decisions(stop + unrelated, full), [])
            for name, bad in {
                'next key in place of result': trace[:-1] + press,
                'stop in place of result': trace[:-1] + stop,
                'missing final result': trace[:-1],
                'missing second result': trace + press[:-1],
                'duplicate result': trace + trace[-1:],
                'duplicate condition': trace[:-1] + trace[-2:],
                'second pair for same key': trace + trace[-2:],
                'orphan condition': trace[-2:],
                'orphan result': trace[-1:] + trace,
                'result after unrelated key': trace[:-1] + unrelated + trace[-1:],
                'result before condition': trace[:-2] + trace[-2:][::-1],
                'wrong result scalar': trace[:-1] + [['result', 1, {}]],
                'wrong result type': trace[:-1] + [['result', False, {}]],
                'wrong condition type': trace[:-2] + [['condition', False, live], trace[-1]],
            }.items():
                with self.subTest(full=full, case=name), self.assertRaises(ValueError):
                    decisions(bad, full)

    def test_pcm_error_is_not_rounded_away(self):
        video = dict(width=1920, height=1080, timescale=30000, samples=[dict(duration=1001)]*63,
                     duration=63063, sample_count=63, presented_count=62)
        audio = dict(channels=2, depth=16, sample_rate=48000, sample_count=100896, duration=100896, timescale=48000)
        report = dict(audio=audio, video=video, movie_duration=2102, movie_timescale=1000, sha256='x',
                      untrimmed=dict(decoded=63), presentation=dict(decoded=62))
        result = media_result(report)
        self.assertEqual((result['status'], result['pcm_delta_frames']), ('FAIL', '-24/5'))
        video['width'] = 3840
        with self.assertRaises(ValueError):
            media_result(report)

    def test_tail_signature_needs_chunk_boundary_and_sample_count(self):
        for count, full, tail in [(60, 4, 0), (63, 4, 3), (78, 5, 3), (93, 6, 3)]:
            pcm = full*24024 + tail*1600
            stsc = [(1, 24024, 1)] + ([(full+1, 4800, 1)] if tail else [])
            audio = dict(stsc=stsc, timescale=48000, duration=pcm, sample_count=pcm)
            video = dict(timescale=30000, duration=count*1001, sample_count=count)
            result = chunk_timing(dict(video=video, audio=audio))
            self.assertEqual(result['stored_tail'], tail*1600)
            self.assertEqual(result['ideal_tail'], '24024/5' if tail else '0')
            audio['stsc'] = [(1, 12, 1)]
            self.assertIsNone(chunk_timing(dict(video=video, audio=audio))['stored_tail'])

    def test_partial_chunks_discriminate_flat_and_round_up(self):
        for count, pcm, tail, ideal in [(69, 110504, 14408, '72072/5'),
                                        (72, 115312, 19216, '96096/5'),
                                        (66, 105704, 9608, '48048/5')]:
            with self.subTest(count=count):
                track = dict(stsc=[(1, 24024, 1), (5, tail, 1)], timescale=48000,
                             duration=pcm, sample_count=pcm)
                video = dict(timescale=30000, duration=count*1001, sample_count=count)
                timing = chunk_timing(dict(video=video, audio=track))
                self.assertTrue(timing['matches_floor_eight'])
                self.assertFalse(timing['matches_1600_per_remainder_picture'])
                self.assertEqual(timing['ideal_tail'], ideal)
                track.update(stsc=[(1, 24024, 1), (5, tail+8, 1)], duration=pcm+8, sample_count=pcm+8)
                alternative = chunk_timing(dict(video=video, audio=track))
                self.assertFalse(alternative['matches_floor_eight'])

    def test_pcm_candidates_come_from_tail_counts_not_syncs(self):
        def capture(count, actual):
            full, tail = divmod(count, 15)
            samples = full*24024 + actual
            ticks = count*1001
            delta = samples-Fraction(ticks*48000, 30000)
            stsc = [(1, 24024, 1)] + ([(full+1, actual, 1)] if tail else [])
            chunks = chunk_timing(dict(
                video=dict(timescale=30000, duration=ticks, sample_count=count),
                audio=dict(timescale=48000, duration=samples, sample_count=samples, stsc=stsc)))
            return dict(build='C1.70', binary='a', initial={'card.img': 'abc'}, observer='rec',
                        host='PASS', stage='closed', input=list(map(list, request(1, 10, 'off'))),
                        movie=dict(coded=count, pcm_frames=samples, status='FAIL' if delta else 'PASS',
                                   pcm_delta_frames=str(delta), movie_time=str(Fraction(ticks, 30000))),
                        pcm_chunks=chunks, sync_counts=dict(non_end_sync=count+6), keys='fixture')
        a, b, c = capture(63, 4800), capture(66, 9608), capture(69, 14408)
        result = pcm_series([c, b, a, capture(75, 0)])
        self.assertEqual(result['floor'], [8])
        self.assertFalse(result['nearest_half_up'] or result['ceiling'] or result['flat_1600'])
        self.assertEqual([s['delta'] for s in result['samples']], ['-24/5', '-8/5', '-32/5', '0'])
        # A different valid table can favor a different model; no expected-answer filter.
        rounded = pcm_series([capture(63, 4808), b, capture(69, 14416)])
        self.assertIn(8, rounded['nearest_half_up'])
        self.assertFalse(rounded['floor'])
        self.assertTrue(pcm_series([a, capture(66, 9600)])['flat_1600'])
        for bad in ([a, b, a], [a, capture(78, 4800)], [a, dict(b, build='C1.62')],
                    [a, dict(b, initial={})], [a, dict(b, stage='completion_error')],
                    [a, dict(b, movie=dict(b['movie'], status='PASS'))],
                    [a, dict(b, pcm_chunks=dict(b['pcm_chunks'], stored_tail=9600))]):
            with self.assertRaises(ValueError):
                pcm_series(bad)

    def test_tripod_requires_complete_matched_arms(self):
        def arm(tone, reason, log, hlg):
            return dict(build='C1.70', observer='decision', keys='v@20,r@25,r@28', binary='a',
                        initial={'card.img': 'digest', 'flash.img': tone}, host='PASS', observed_keys=2,
                        input=list(map(list, request(1, 10, tone))), movie=dict(status='PASS'),
                        stage='no_intent_observed' if reason else 'closed',
                        decisions=[dict(cache=[7, int(not reason), reason], scalar=int(not reason),
                                        gate=[1, log, hlg], inhibit=0, live=[0, log, hlg, 0, 0])]
                                  * (2 if reason else 1))
        off, log, hlg = arm('off', 0, 0, 0), arm('nlog', 512, 1, 0), arm('hlg', 1024, 0, 1)
        self.assertEqual(tripod(off, log, hlg)['cache']['nlog'], [0, 512])
        for bad in [dict(observer='rec'), dict(binary='b'), dict(observed_keys=0), dict(decisions=[]),
                    dict(build='C1.62'), dict(initial={'card.img': 'different'})]:
            with self.assertRaises(ValueError):
                tripod(off, dict(log, **bad), hlg)

    def test_sync_count_never_substitutes_for_stsz(self):
        rows = [f'TP {i*10} sync {i} {int(i == 81)} 0 8207' for i in range(82)]
        self.assertIsNone(sync_counts([], 75))
        self.assertEqual(sync_counts(rows, 75)['difference'], 6)
        for malformed in (rows[:-1], rows[1:], rows + rows[-1:]):
            with self.assertRaises(ValueError):
                sync_counts(malformed, 75)
