"""Public synthetic negatives. No camera, binary, snapshots or measurements needed."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_menu as m


class GuestControl(unittest.TestCase):
    def parent(self, i=0):
        child = [2, 0x3000+44]
        return [[0, 0, 0x3000], [4, 40, 2], [0xfd0002], [0]*5+[0x8001e], [0],
                [1, 7], sum(m.expected_events(i)[:7], []), child, [14, 0x101], [0, 0]]

    def test_only_guest_ok(self):
        for lane in (0, 1):
            words = self.parent(lane)
            self.assertEqual(m.verify_screen(words, 30900, lane, m.PANEL[30900])['live'], 1)
            for index in (0, 2, 3, 5, 6):
                bad = deepcopy(words)
                bad[6][-7+index] ^= 1
                with self.assertRaises(ValueError):
                    m.verify_screen(bad, 30900, lane, m.PANEL[30900])
            with self.assertRaises(ValueError):
                m.verify_screen(words, 30900, 1-lane, m.PANEL[30900])
            with self.assertRaises(ValueError):
                m.verify_screen(words, 30900, lane, m.PANEL[27300])

    def test_boot_copy_and_live_are_not_interchangeable(self):
        for idx in (4, 5):
            words = self.parent()
            words[idx][0] ^= 1
            with self.assertRaises(ValueError):
                m.verify_screen(words, 30900, 0, m.PANEL[30900])

    def test_no_commit_on_left(self):
        words = self.parent()
        words[5] = [0, 4]
        words[6] = words[6][:28]
        self.assertEqual(m.verify_screen(words, 29100, 0, m.PANEL[27300])['live'], 0)
        words[6][-4] = 1
        with self.assertRaises(ValueError):
            m.verify_screen(words, 29100, 0, m.PANEL[27300])

    def test_no_hidden_second_ok(self):
        sequence = ['expeed6.keys: OK down at 30.400 s', 'expeed6.keys: OK up at 30.500 s']
        m.keys(sequence, 'ret@30.4')
        with self.assertRaises(ValueError):
            m.keys(sequence*2, 'ret@30.4')
        with self.assertRaises(ValueError):
            m.keys(sequence[:1], 'ret@30.4')

    def test_observer_not_selector(self):
        code = m.menu.runtime()
        for token in (b'session_off', b'*choice = enabled', b'timer_mod', b'"M1"'):
            self.assertNotIn(token, code)
        for i in range(2):
            data, sites = m.session.mod.extension(i)
            with patch.object(m.session.mod, 'CHOICE', m.menu.CHOICE):
                updated, points = m.session.mod.extension(i)
            self.assertEqual(sites, points)
            self.assertEqual(data.replace((0x1001f100).to_bytes(4, 'little'),
                                          m.menu.CHOICE.to_bytes(4, 'little')), updated)
            self.assertNotEqual(data, updated)

    def test_old_release_or_unverified_descriptor_is_not_credit(self):
        clip = dict(media=dict(idrs=[1, 16]), old_w1=[], purity='PASS')
        p = dict(sample=1, raw=3, shown=14, verified=True, same=True, latest=False, copy='PASS',
                 live='PASS', w1_rotation='PASS')
        q = dict(p, sample=16, raw=28, shown=15, copy='FAIL')
        obs = dict(packets=[p, q])
        result = m.assess(clip, obs)
        self.assertEqual((result['visible'], result['purity']), ([3], 'BLOCKED'))
        p['same'] = False
        self.assertEqual(m.assess(clip, obs)['status'], 'BLOCKED')
        p['same'] = True
        p['shown'] = 0
        self.assertEqual(m.assess(clip, obs)['status'], 'BLOCKED')
        clip['old_w1'] = [16]
        self.assertEqual(m.assess(clip, obs)['purity'], 'FAIL')
        with self.assertRaises(ValueError):
            m.assess(clip, dict(packets=[p]))

    def test_cpu1_gaps_do_not_cover_partial_calls(self):
        scope = [dict(t=t, tag='rgb_init') for t in (10, 20, 30, 40)]
        pair = lambda t: [('config34', t+1, {}), ('tables34', t+2, {'upper': t+3})]
        calls = pair(10)+pair(20)+pair(40)
        with patch.object(m.session.cc.mc, 'refresh_order', return_value=([], [1, 3, 5, 6])):
            projection, absent = m.session.cpu1_windows(scope, calls, 'C1.70', 50)
            self.assertEqual((projection, absent), (scope[:2]+scope[3:], [5]))
            for wrong in (calls[2:], calls[:2]+calls[4:], calls[:-1], calls+pair(30)[:1],
                          calls[:4]+pair(38)+calls[4:]):
                with self.assertRaises(ValueError):
                    m.session.cpu1_windows(scope, wrong, 'C1.70', 50)

    def test_distinguish_older_writer_from_another_movie(self):
        older = dict(times=dict(start=10), closing=dict(close=30),
                     sources=[dict(index=0, digest='a')])
        writers = [dict(time_ns=t, reads=1, window='W3') for t in (0, 20, 38, 42)]
        mixed = dict(index=0, w1=45, digest='b', census=dict(buckets=[4], writers=writers))
        newer = dict(times=dict(start=40), closing=dict(close=50),
                     sources=[mixed, dict(index=15, digest='a')])
        _, unknown, repeat = m.carry([older, newer])
        self.assertEqual([unknown[k] for k in ('unknown', 'previous_recording',
                                                 'current', 'other_before_start')], [1]*4)
        self.assertIsNone(unknown['previous_identical'])
        self.assertEqual(repeat['previous_identical'], 1)
        writers.pop()
        with self.assertRaises(ValueError):
            m.carry([older, newer])

    def test_guard_after_release_is_not_an_enqueue(self):
        # The final rejected offer can fall after 48 s on long sessions.
        audit = m.session.audit
        sends = [dict(t=62_000_000_001)]
        stamps = [sends[0]['t']+1]
        end = m.media.guard_limit([dict(tag='phase', phase=6, t=62_100_000_000)])
        self.assertEqual(audit.accept(sends, [3], stamps, [], end_ns=end), [])
        for code, limit in [(3, 48_000_000_000), (1, end), (3, stamps[0])]:
            with self.assertRaises(ValueError):
                audit.accept(sends, [code], stamps, [], end_ns=limit)

    def test_three_distinct_phase_cycles(self):
        rows = [dict(tag='phase', phase=j, t=10**9*at) for at in (38, 45, 59) for j in range(8)]
        events = [['joined'], ['close', 0]]*3
        marks = {41500: 4, 47800: 6}
        with self.assertRaises(ValueError):
            list(m.partitions(rows, events, marks, 8))
        with self.assertRaises(ValueError):
            list(m.partitions(rows, events[:-2], marks, 8))
