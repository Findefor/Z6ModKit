from io import BytesIO
from pathlib import Path
from struct import pack
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_decision_frames as frames
import check_nikon_session_media as media


class SessionMedia(unittest.TestCase):
    def setUp(self):
        self.frame = bytes(media.Y*3//2)
        digest = media.fidelity.digest(self.frame)
        pair = ['80000000', '801ffe00']
        planes = [media.fidelity.digest(self.frame[:media.Y]), media.fidelity.digest(self.frame[media.Y:])]
        self.writes = [dict(pair=pair, planes=planes, time=10, raw_candidate=1, marker=1,
                            status='matched_scope')]
        self.lines = ['TP 1 raw 1', 'PX 0 path 1 1', 'PX 0 w1', 'TP 11 slot 1084 0 2147483648',
                      f'TP 12 slot 1084 1 {int(pair[1], 16)}', 'TP 20 sync 0 0 2147483648 8207',
                      f'DI 20 0 0 {" ".join(pair)} {digest}', 'VF 20 nal 0 1 1 '+64*'a',
                      'TP 30 sync 1 1 0 8207']

    def native(self, lines):
        with patch.object(Path, 'read_bytes', return_value=self.frame):
            return media.native_reads('aux', lines, self.writes)

    def test_native_reads_use_only_the_previous_writer(self):
        self.writes.append(dict(self.writes[0], time=21, marker=2, raw_candidate=2))
        lines = self.lines[:-1]+['PX 0 path 2 1', 'PX 0 w1']+self.lines[-1:]
        reads, nals = self.native(lines)
        self.assertEqual(nals, [(20, 64*'a')])
        self.assertEqual((reads[0]['writer'], reads[0]['generation'], reads[0]['age_ns']), (0, 1, 10))
        self.writes[0]['status'] = 'mixed'
        reads, _ = self.native(lines)
        self.assertIsNone(reads[0]['generation'])

    def test_missing_or_changed_native_observations(self):
        for lines in (self.lines[:-1], self.lines[:6]+self.lines[7:], self.lines[:4]+self.lines[5:],
                      self.lines[:7]+['PX 0 read 0']+self.lines[7:],
                      self.lines[:3]+['VF 13 store 2 0 80000000 801ffe00 2016 2014 1130 565']+self.lines[3:]):
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                self.native(lines)
        self.frame = self.frame[:-1]
        with self.assertRaisesRegex(ValueError, 'DI bytes'):
            self.native(self.lines)

    def test_another_window_reaches_either_input_plane(self):
        for address in ('80000000', '801ffe00'):
            path = f'PX 0 path 2 3 {address} 91000000 1920 1080 1920 1920'
            with self.assertRaisesRegex(ValueError, 'other window'):
                self.native(self.lines[:3]+[path]+self.lines[3:])

    def test_stock_tap_not_a_read(self):
        rows = self.lines[:7]+['PX 0 read 0', 'VF 20 nal 0 15 1 '+64*'a',
                              'TP 21 sync 1 0 2147483648 8207', 'DI 21 1 4 a b '+64*'b',
                              'VF 21 nal 1 15 0 '+64*'c', 'TP 30 sync 2 1 0 8207']
        nals = [(20, 64*'a'), (21, 64*'c')]
        taps, loads = media.trace(rows, nals, False)
        self.assertEqual((list(taps), list(loads)), ([0, 1], [0]))
        with self.assertRaises(ValueError):
            media.trace(rows[:7]+rows[8:], nals, False)
        with self.assertRaises(ValueError):
            media.trace(rows[:10]+['PX 0 read 1']+rows[10:], nals, False)

    def test_partial_ctts_not_stored_zero(self):
        payload = pack('>IIIIII', 0, 2, 0, 3003, 1, 0)
        data = pack('>I4s', len(payload)+8, b'ctts')+payload
        tables = list(media.mov.boxes(data))
        video = dict(sample_count=3, edit_start_ticks='1001', edit_end_ticks='4004',
                     samples=[dict(pts=i*1001, dts=i*1001, duration=1001, presented=bool(i))
                              for i in range(3)])
        with patch.object(media.avc, 'video_tables', return_value=(tables, None)):
            info = media.timing(data, video)
        self.assertEqual(info['assigned'], 1)
        self.assertEqual([s['pts'] for s in video['samples']], [0, None, None])
        self.assertEqual([s['zero_extended_presented'] for s in video['samples']], [False, True, True])

    def test_independent_continuity_goals(self):
        for size in (0, 1, 59, 60, 61):
            with self.subTest(size=size):
                timeline = [dict(sample=i+2, source_read=i+2, kind='I_PCM') for i in range(size)]
                sources = [dict(index=i+1, raw=i+1, verified=True) for i in range(size)]
                result = media.continuity(timeline, sources)
                self.assertEqual(result['status'], 'PASS' if size else 'FAIL')
                self.assertEqual(result['strict_60'], 'PASS' if size == 60 else 'FAIL')
                self.assertEqual(result['longest'], size)
                self.assertEqual(result['breaks'], [])
                for key in ('first_60', 'window_60'):
                    self.assertEqual(result[key], 'PASS' if size >= 60 else 'INSUFFICIENT')
        for index, first, window in ((0, 'FAIL', 'PASS'), (1, 'FAIL', 'FAIL'), (60, 'PASS', 'PASS')):
            with self.subTest(index=index):
                sources[index]['verified'] = False
                result = media.continuity(timeline, sources)
                self.assertEqual(result['status'], 'FAIL')
                self.assertEqual((result['first_60'], result['window_60']), (first, window))
                sources[index]['verified'] = True

    def test_presentation_pair_and_adjacent_reversal(self):
        sources = [dict(index=i, raw=raw, raw_ns=raw, digest=str(raw), verified=True)
                   for i, raw in enumerate((14, 4, 13, 3, 2))]
        timeline = [dict(sample=i+1, source_read=i+1, presented=bool(i), kind='I_PCM')
                    for i in range(len(sources))]
        result = media.shown_pairs(timeline, sources)
        self.assertEqual(result['first_shown_pair'],
                         dict(status='PASS', samples=[2, 3], source_reads=[2, 3], raws=[4, 13]))
        self.assertEqual(result['first_shown_reversal'],
                         dict(samples=[3, 4], source_reads=[3, 4], raws=[13, 3]))
        sources[2]['verified'] = False
        result = media.shown_pairs(timeline, sources)
        self.assertEqual(result['first_shown_pair']['raws'], [4, None])
        self.assertEqual(result['first_shown_pair']['status'], 'FAIL')
        self.assertEqual(result['first_shown_reversal']['samples'], [4, 5])
        self.assertIsNone(media.shown_pairs(timeline[:4], sources)['first_shown_reversal'])
        self.assertEqual(media.shown_pairs([], [])['first_shown_pair']['status'], 'FAIL')

    def test_hidden_idr_can_supply_repeated_shows(self):
        sources = [dict(index=0, raw=14, verified=True, raw_ns=1, digest='a')]
        timeline = [dict(sample=i+1, source_read=1, presented=bool(i), kind='P_SKIP' if i else 'I_PCM')
                    for i in range(3)]
        result = media.shown_pairs(timeline, sources)
        self.assertEqual(result['first_shown_pair'],
                         dict(status='FAIL', samples=[2, 3], source_reads=[1, 1], raws=[14, 14]))
        self.assertIsNone(result['first_shown_reversal'])
        self.assertEqual(media.continuity(timeline[1:], sources)['longest'], 0)

    def test_w1_reuse_partial_plane_and_stop(self):
        old = dict(self.writes[0], develop=1)
        new = dict(old, time=15, develop=2, marker=2, raw_candidate=2)
        packet = dict(ordinal=1, descriptor=1, ns=11)
        jobs = {1: dict(raw=1, time=1), 2: dict(raw=2, time=13)}
        read = dict(pair=old['pair'], planes=old['planes'], time=20, writer=1, generation=2,
                    latest_raw=2, latest_w1=2, programmed=[[12, 0], [14, 0]])
        for stop in (19, 20, 21):
            result = frames.load(0, read, packet, jobs, [old, new], 0, stop)
            self.assertEqual(result['before_stop'], stop > 20)
            self.assertEqual(result['consumed']['dev'], 2)
        with self.assertRaisesRegex(ValueError, 'inconsistent'):
            frames.load(0, dict(read, writer=0, generation=1), packet, jobs, [old, new], 0, 21)
        with self.assertRaisesRegex(ValueError, 'partial'):
            frames.load(0, read, packet, jobs, [old, dict(new, pair=['91000000', old['pair'][1]])], 0, 21)
        with self.assertRaisesRegex(ValueError, 'inconsistent'):
            frames.load(0, read, packet, jobs, [old, dict(new, planes=[old['planes'][0], 'other'])], 0, 21)

    def test_recycled_bank_and_split_programming(self):
        packet = dict(pair=[200, 202])
        groups = [[packet]]
        slots = [(100+i, i, 200+2*i) for i in range(13)]
        read = dict(time=110, slot=0, pair=['c8', 'ca'], programmed=[[100, 200], [101, 202]])
        self.assertEqual(frames.selected(groups, slots, 0, read), (0, packet))
        for bad in (dict(read, time=113), dict(read, programmed=[[100, 200], [107, 202]])):
            with self.assertRaisesRegex(ValueError, 'recycled slot'):
                frames.selected(groups, slots, 0, bad)

    def test_incomplete_row_and_blank_source(self):
        with self.assertRaisesRegex(ValueError, 'incomplete store'):
            media.avc.inputs.row_sources(['RP 1 2244 90000000'])
        bus = dict(base='aa', time=4, bytes=[media.fidelity.STEADY]+[0]*6+[164696, 0])
        job = dict(raw=1, stores=[dict(y='aa', time=3, rows=[1130, 564])])
        self.assertEqual(media.fidelity.source_status(job, bus, 1), 'no_same_develop_store')
        self.assertIsNone(media.fidelity.binding([], self.writes[0]['pair'], self.writes[0]['planes'],
                                                 20, blank_control=True))
        with self.assertRaisesRegex(ValueError, 'nonblank'):
            media.fidelity.binding([], self.writes[0]['pair'], ['other', self.writes[0]['planes'][1]],
                                   20, blank_control=True)

    def test_strict_sequence_and_edit(self):
        sources = [dict(index=i, raw=i+1, verified=True, shown=int(i != 0), profile='nlog',
                        digest=str(i), load=100+i, raw_ns=1+i) for i in range(60)]
        timeline = [dict(sample=i+1, source_read=i+1, presented=bool(i), kind='I_PCM') for i in range(60)]
        reads = {i: dict(latest_raw=i+1, writer=i) for i in range(60)}
        result = media.movement(timeline, sources, reads)
        self.assertEqual((result['coded']['status'], result['shown']['longest']), ('PASS', 59))
        self.assertEqual(result['shown']['first_60'], 'INSUFFICIENT')
        self.assertEqual(result['shown']['status'], 'PASS')
        self.assertEqual(result['latest_fraction'], '1')
        sources[2].update(verified=False, status='mixed')
        result = media.movement(timeline, sources, reads)
        self.assertEqual(result['unknown'], [3])
        self.assertEqual(result['coded']['longest'], 57)
        self.assertEqual(result['latest_fraction'], '59/60')
        self.assertEqual(result['latest_verified_fraction'], '1')
        self.assertNotIn(3, result['full_raws'])
        for value, reason in ((1, 'repeat'), (8, 'gap')):
            sources[2].update(verified=True, status='matched_scope', raw=value)
            verdict = media.continuity(timeline, sources)
            self.assertEqual(verdict['first_break']['reason'], reason)
            self.assertEqual(verdict['status'], 'FAIL')
        timeline[1].update(kind='P_SKIP', source_read=1)
        self.assertEqual(media.continuity(timeline, sources)['first_break']['reason'], 'P_SKIP')

    def test_second_clip_cannot_read_first_input(self):
        folder = Path('run')
        timeline = [dict(kind='I_PCM', sample=1, source_read=1, presented=True, ns=20)]
        reads = {0: dict(time=20, slot=0, pair=self.writes[0]['pair'], planes=self.writes[0]['planes'])}

        def read(path):
            if path == folder/'second'/'input-0.bin':
                return self.frame
            raise FileNotFoundError(path)

        with patch.object(Path, 'read_bytes', read):
            result = media.clip_inputs(folder, 2, self.lines, timeline, reads, [], {})
            self.assertEqual(result[0]['digest'], media.fidelity.digest(self.frame))
            with self.assertRaises(FileNotFoundError):
                media.clip_inputs(folder, 1, self.lines, timeline, reads, [], {})
            with self.assertRaisesRegex(ValueError, 'AVC input'):
                media.clip_inputs(folder, 2, self.lines+[self.lines[6]], timeline, reads, [], {})

    def test_two_fat_files_and_corrupt_second_chain(self):
        # Minimal in-memory FAT fixture, with two distinct 8.3 file entries.
        base = 4194304
        card = bytearray(base+8*512)
        card[454:458] = (base//512).to_bytes(4, 'little')
        card[510:512] = bytes.fromhex('55aa')
        card[base+11:base+13] = (512).to_bytes(2, 'little')
        card[base+13:base+17] = bytes([1, 1, 0, 2])
        card[base+36] = 1
        card[base+44] = 2
        for offset in (base+512, base+1024):
            card[offset+8:offset+28] = (0x0fffffff).to_bytes(4, 'little')*5

        def entry(cluster, row, name, target, length=0):
            pos = base+(cluster+1)*512+row*32
            card[pos:pos+11] = name
            card[pos+11] = 32 if length else 16
            card[pos+26] = target
            card[pos+28] = length

        entry(2, 0, b'DCIM       ', 3)
        entry(3, 0, b'100NZ6_2   ', 4)
        entry(4, 0, b'DSC_0001MOV', 5, 3)
        entry(4, 1, b'DSC_0002MOV', 6, 3)
        card[base+6*512:base+6*512+3] = b'one'
        card[base+7*512:base+7*512+3] = b'two'
        movies = {Path('DSC_0001.MOV'): b'one', Path('DSC_0002.MOV'): b'two'}
        with patch.object(Path, 'open', side_effect=lambda *args: BytesIO(card)), \
                patch.object(Path, 'read_bytes', lambda path: movies[path]):
            for i, movie in enumerate(movies, 1):
                media.check_card('card.img', movie, ordinal=i)
            entry(4, 1, b'DSC_0002MOV', 5, 3)
            with self.assertRaises(AssertionError):
                media.check_card('card.img', 'DSC_0002.MOV', ordinal=2)
            media.check_card('card.img', 'DSC_0001.MOV', ordinal=1)

    def test_interrupted_host_and_wrong_card_name(self):
        cfg = dict(build='C1.70', quit_resets=[], qmp_barriers=[['defaults', 'paused'],
                                                                ['record', 'paused']])
        with patch.object(Path, 'is_file', return_value=True), patch.object(
                Path, 'glob', return_value=[Path('run/DSC_0001.MOV')]):
            with self.assertRaisesRegex(ValueError, 'termination'):
                media.check('run', cfg, [], {}, {}, [], [])
        with self.assertRaisesRegex(ValueError, 'ordinal'):
            media.check_card('card.img', 'DSC_0001.MOV', ordinal=2)


if __name__ == '__main__':
    unittest.main()
