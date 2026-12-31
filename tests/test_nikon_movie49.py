"""Synthetic counterexamples; no archive or firmware needed."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_movie49 as movie
import nikon_movie49 as generator


def wait_trace():
    mem = bytearray(0x9000)
    struct.pack_into('<3I', mem, 0, 0x514c4142, 1, 2)
    for off in (256, 720):
        struct.pack_into('<4I', mem, off, 6, 3, 0, 0)
    output, selected, lines, generations = {}, {}, [], {}
    for i in range(2):
        tick = i+34
        y = 0xeaa20000+i*2*0x33b900
        work, frame, cfg = 0xc2340000, 0xc2350000, 0xc3c00000
        ns = 10000000+i*40002224
        seq = 309+i
        struct.pack_into('<16I', mem, 4096+64*i, i+1, tick, frame, seq, 0x20800000,
                         0x80800000, 1, ns*48//1000, y, 0xedb82c00, work, 0x22, 0x33, cfg, 65536, 5)
        lines.append(f'P49 {ns} resume49 {frame:x} {seq:x} 15 0 22 {cfg:x} 5 6 10000 0 0 0 1')
        lines.append(f'FC 0 resume49 1 0 0 0 {work:x} 0 {frame:x}')
        output[tick] = dict(t=ns-5000000, dev=99+i, full=True)
        selected[tick] = (99+i, y, 0xedb82c00)
        generations[99+i] = 77+i
    return mem, lines, (output, generations, {}, {}, [], selected, {})


def packet(number):
    data = bytearray(4096)
    struct.pack_into('<4s10I', data, 0, b'NLC8', 4096, number, 35000, 1920, 1080, 25, 1, 1, 1, 128)
    return data


class Movie49(unittest.TestCase):
    def test_native_wait_not_host_sequence(self):
        mem, lines, seen = wait_trace()
        waits, _ = movie.completions(mem, lines, seen)
        self.assertEqual([r[3] for r in waits], [309, 310])
        for offset, value in [(264, 1), (728, 1), (4096+4*4, 0x80000000),
                              (4096+4*4, 0x80800000), (4096+6*4, 0),
                              (4096+10*4, 11), (4096+12, 307), (4096+8*4, 0xcff54400)]:
            changed = mem[:]
            struct.pack_into('<I', changed, offset, value)
            with self.subTest(offset=offset, value=value), self.assertRaises(ValueError):
                movie.completions(changed, lines, seen)
        with self.assertRaises(ValueError):
            movie.completions(mem, lines[2:], seen)

    def test_first_raw_brackets_key_and_guest_not_just_consistent_phase(self):
        raw = {8: 975000000, 9: 1015002224, 10: 1055004448}
        self.assertEqual(movie.first_after_rec(raw, 1000, 48001000, 9), (9, 9))
        for clock, key, button, output in (
            (raw, 1000, 48001000, 10), (raw, 1000, 49000000, 9),
            (raw, 970, 48001000, 9), ({9: raw[9]}, 1000, 48001000, 9),
            ({**raw, 11: 1000000100}, 1000, 48001000, 9),
            ({**raw, 9: raw[9]+100000000}, 1000, 48001000, 9),
        ):
            with self.assertRaises(ValueError):
                movie.first_after_rec(clock, key, button, output)

    def test_successor_is_not_the_source(self):
        mem, lines, seen = wait_trace()
        a, b = waits = movie.completions(mem, lines, seen)[0]
        r = [0]*64
        r[1:5] = [b[1], b[8], b[9], b[7]]
        r[7], r[23] = b[7]+1, 2
        r[56:60] = b[3], a[3], a[8], a[7]//48000
        self.assertEqual(movie.source(tuple(r), waits, seen[0])[0]['dev'], 99)
        for i, value in [(23, 1), (58, b[8]), (57, b[3]), (59, 0), (3, b[9]+4)]:
            changed = r[:]
            changed[i] = value
            with self.subTest(index=i), self.assertRaises(ValueError):
                movie.source(tuple(changed), waits, seen[0])

    def test_cannot_infer_first_job_or_allow_whole_packet_loss(self):
        data = packet(309)+packet(310)
        with self.assertRaises(ValueError):
            list(movie.nlc.packets(data))
        for first in (0, 1, 310, 2**32):
            with self.assertRaises(ValueError):
                list(movie.nlc.packets(data, first_sequence=first))
        rows, calls = [], [('open47', (0xd1040000, 0x302, 0x20))]
        for i in range(2):
            r = [0]*64
            r[13], r[19], r[57], r[60] = 4096, 4096, 309+i, movie.nef.PACKET+0x700000*i
            calls.append(('write47', (7, r[60], 4096)))
            rows.append(r)
        calls.append(('close47', (7,)))
        self.assertEqual(len(movie.directory(calls, 1, rows, data)), 2)
        for bad in (data[:-1], data[:-4096], data+data, packet(309)*2):
            with self.assertRaises(ValueError):
                movie.directory(calls, 1, rows, bad)
        for i, value in ((18, 1), (19, 4095), (60, movie.nef.PACKET)):
            old = rows[1][i]
            rows[1][i] = value
            with self.assertRaises(ValueError):
                movie.directory(calls, 1, rows, data)
            rows[1][i] = old

    def test_changed_source_rejected_before_assembly(self):
        from unittest.mock import patch
        with patch.object(Path, 'read_bytes', return_value=b'untrusted'):
            with self.assertRaisesRegex(ValueError, 'wrong upstream capture'):
                generator.source(Path('.'))

    def test_controller_edges_and_inflight_stop(self):
        def event(k, t, state, reason, lamp, completed=0, issued=0, seen=0):
            return (k, t, state, 6 if k == 22 else 1, reason, lamp, 0,
                    8 if k in (10, 11) and t < 10 else 12, *([issued]*4), completed, seen, 0, 24)
        events = [event(10, 1, 0, 0, 1), event(11, 2, 1, 0, 3),
                  event(12, 3, 2, 0, 2, 1), event(13, 4, 2, 0, 2, 1),
                  event(10, 10, 2, 0, 2, 1), event(11, 11, 2, 1, 3, 1),
                  event(20, 12, 2, 1, 3, 1), event(14, 14, 2, 1, 3, 1, 1, 4),
                  event(21, 15, 3, 1, 3, 1, 1, 4), event(22, 16, 0, 1, 1, 1, 1, 4)]
        r = [0]*64
        r[4], r[5], r[20], r[22], r[23] = 5, 6, 13, 1, 12
        self.assertEqual(len(list(movie.sessions(events, [r], (1,)))), 1)
        for i, value in [(4, 10), (5, 11), (20, 15), (22, 2), (23, 13)]:
            bad = r[:]
            bad[i] = value
            with self.assertRaises(ValueError):
                list(movie.sessions(events, [bad], (1,)))
        with self.assertRaises(ValueError):
            list(movie.sessions(events, [r], (25,)))
        with self.assertRaises(ValueError):
            list(movie.sessions(events[:-1]+[events[-2], events[-1]], [r], (1,)))

    def test_require_endpoints_not_an_inferred_pixel_lease(self):
        frame = dict(count=37, fe=20, dev=36, w8=1234, wait=7, current_w8=False)
        row = dict(fe=20, dev=36, w8=hex(1234), wait=[7], vf_match=False, seq=12,
                   endpoint_match=True, r12_match=True, clear_before_copy=True)
        report = dict(queue=[10, 10, 0, 0], gaps=[], unmatched=[], waits=8,
                      endpoints={True: 10}, r12_match=10, ticks={37: row})
        movie.epochs.qualify(report, [frame], 8)
        for k, v in [('waits', 0), ('gaps', [[1, 3]]), ('unmatched', [5]),
                     ('endpoints', {True: 9, False: 1}), ('r12_match', 9)]:
            with self.assertRaises(ValueError):
                movie.epochs.qualify({**report, k: v}, [frame], 8)
        for k, v in [('wait', [6]), ('seq', None), ('endpoint_match', False),
                     ('vf_match', None), ('clear_before_copy', None), ('w8', hex(1238))]:
            with self.assertRaises(ValueError):
                movie.epochs.qualify(dict(report, ticks={37: {**row, k: v}}), [frame], 8)

    def test_terminal_uv_callback_after_last_request(self):
        row = [0]*64
        row[46] = 19198
        state = bytearray(256)
        struct.pack_into('<5I', state, 32, 2, movie.nef.OK, row[46], 0, 4)
        movie.terminal(state, [row])
        for offset in (0, 8, 9, 10, 11, 12, 13):
            bad = state[:]
            bad[offset*4] ^= 1
            with self.assertRaises(ValueError):
                movie.terminal(bad, [row])

    def test_schedule_has_no_direct_record_command(self):
        from unittest.mock import patch
        import run_nikon_movie49 as driver
        for flag, keys in [('0', movie.NORMAL), ('1', movie.LONG)]:
            with patch.dict('os.environ', LAB_LONG49=flag):
                self.assertEqual(driver.preview('On')[0], movie.direct.KEYS+keys+movie.OFF)
        with self.assertRaises(ValueError):
            driver.preview('Off')

    def test_explicit_rejected_warmup_is_not_a_captured_frame(self):
        mem, lines, seen = wait_trace()
        struct.pack_into('<I', mem, 4096+9*4, 0)
        seen[0].pop(34)
        seen[-2][34] = (99, 0xeaa20000, 0)
        seen[-1][34] = 'window 8 outside DRAM: test'
        with self.assertRaises(ValueError):
            movie.completions(mem, lines, seen)
        a, _ = movie.completions(mem, lines, seen, before_arm=1)
        self.assertEqual(a[0][9], 0)
        seen[-1].clear()
        with self.assertRaises(ValueError):
            movie.completions(mem, lines, seen, before_arm=1)

    def test_only_the_side_list_may_change(self):
        for lane, body, side in (('C1.70', 'c235e130', 'c235e300'), ('C1.62', 'c235b4f0', 'c235b6c0')):
            header = bytes(16)+struct.pack('<4I', 1, 0xa000, 0xc300, int(side, 16))
            lines = [f'FC 0 list49 5 2 6 {body}', f'FC 0 list49 5 5 6 {side}',
                     'FC 0 factor49 1 2'+' 0'*9+' 5', 'FC 0 factor49 1 5'+' 0'*9+' 5',
                     'P49 9 start49 a000 10 15 0 0 c300 5 6 10000']
            movie.cadence_list(header, lines, lane)
            for i, bad in [(0, lines[1]), (1, lines[1].replace('5 5', '5 6')),
                           (3, lines[3].replace('49 1', '49 18')), (4, lines[4].replace('10000', '0'))]:
                with self.assertRaises(ValueError):
                    movie.cadence_list(header, lines[:i]+[bad]+lines[i+1:], lane)
