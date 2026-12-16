"""Public trace regressions. These are not a fresh execution of either master."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import check_safety_frame_chain as chain
    from check_safety_model import MemoryMedia, PRIOR, Session, fixture


class FrameChainTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = json.loads(chain.TRACE.read_text())

    def test_both_pinned_schedules(self):
        self.assertEqual(set(self.records), set(chain.SCHEDULES))
        for build, record in self.records.items():
            self.assertEqual(build, record['build'])
            chain.validate(record)
        self.assertLess(set(chain.CONFIRM), set(chain.SCHEDULES['C1.70']))

    def test_matched_schedules_differ_only_at_the_reviewed_pcs(self):
        # C1.62 -> C1.70. Remap instruction fields only, never descriptor
        # addresses, sampled payloads, counters, masks or comparison data.
        sites = {
            '0x1024467a': '0x102447b6', '0x10263bf4': '0x10263d30',
            '0x10263ca2': '0x10263dde', '0x1026935e': '0x1026949a',
            '0x1026938c': '0x102694c8', '0x10269390': '0x102694cc',
            '0x10269da4': '0x10269ee0', '0x1026a20a': '0x1026a346',
            '0x1026a268': '0x1026a3a4', '0x1026a286': '0x1026a3c2',
            '0x1026a28a': '0x1026a3c6',
        }
        seen = set()

        def remap(pc):
            seen.add(pc)
            return sites[pc]

        for name, result in deepcopy(self.records['C1.62']['cases']).items():
            for turn in result['turns']:
                for wait in turn['down']:
                    if wait[1] is not None:
                        wait[1] = remap(wait[1])
                if 'ipcu' in turn:
                    port = turn['ipcu']
                    port['stores'] = [remap(pc) for pc in port['stores']]
                else:
                    for write in turn['stores90'] + turn['lane4'][1]:
                        write[0] = remap(write[0])
            self.assertEqual(result, self.records['C1.70']['cases'][name], name)
        self.assertEqual(seen, set(sites))

    def reject(self, name, n, field, value):
        record = deepcopy(self.records['C1.70'])
        row = record['cases'][name]['turns'][n-13]
        self.assertEqual(row['n'], n)
        self.assertNotEqual(row[field], value)
        row[field] = value
        with self.assertRaises(AssertionError):
            chain.validate(record)

    def test_delayed_wake_is_not_terminal_success(self):
        self.reject('after_clear', 14, 'pending', 1)
        self.reject('after_store', 14, 'parked', True)
        self.reject('after_clear', 14, 'terminal_skip', 0)
        self.reject('long18', 18, 'old_level', [0, 0, 0])
        self.reject('gap', 15, 'down', [])

    def test_shift_cannot_be_inferred_from_owner_or_counter(self):
        self.reject('overlap', 16, 'parked', False)
        self.reject('overlap17', 18, 'pending', 0)
        self.reject('shift', 17, 'owners', [3, 1])
        self.reject('shift', 22, 'mipu', 2)
        turn = deepcopy(self.records['C1.70']['cases']['shift']['turns'][-1]['lv'])
        turn[0][6] += 1
        self.reject('shift', 22, 'lv', turn)

    def test_signed_comparison_and_omitted_wait(self):
        self.reject('resume18', 18, 'compare', [[0, 4]])
        self.reject('resume18', 22, 'final_count', 0)
        self.reject('four', 18, 'parked', None)
        self.reject('five', 18, 'returned', 1)
        self.reject('six', 19, 'stores90', [])

    def test_lane4_uses_an_independent_word_and_earlier_threshold(self):
        five = self.records['C1.70']['cases']['five']['turns']
        self.assertEqual(five[4]['lane4'][2:], [[5, 4], 4])
        self.assertEqual(five[4]['compare'], [[1, 4]])
        self.reject('five', 18, 'lane4', five[4]['lane4'])
        self.reject('five', 17, 'down', five[5]['down'])
        self.reject('timeout_first', 17, 'lane4', [0, [], None, 0])

    def test_reply_source_isolated_and_drained(self):
        for name, n, key in [('pipeline', 22, 'outgoing'), ('delay16', 16, 'delivered'),
                             ('drain', 15, 'reply_generated'), ('silent', 14, 'builder')]:
            peer = self.records['C1.70']['cases'][name]['turns'][n-13]['ipcu']
            self.reject(name, n, 'ipcu', dict(peer, **{key: not peer[key]}))
        self.reject('normal', 13, 'terminal_skip', 0)


class ModelLifetimeTests(unittest.TestCase):
    """No guest restart is available. Replace only explicitly named host objects."""

    def test_interrupted_stage_outlives_session_even_with_no_reply_in_flight(self):
        for action in ('same_session', 'local_only', 'fresh_volatile'):
            with self.subTest(action=action):
                media = MemoryMedia()
                s = Session(media)
                self.assertEqual(s.start(fixture()), 'EXPERIMENT')
                self.assertEqual(s.request(), 'REQUESTED')
                self.assertEqual(s.reply((1, 1), b'\x02'), 'STAGED')
                self.assertEqual(s.interrupt(), 'INTERRUPTED')
                self.assertEqual((s.pending, media.staged, media.committed), (None, b'\x04', PRIOR))
                if action == 'same_session':
                    self.assertEqual(s.reinitialize(), 'READY')
                else:
                    if action == 'fresh_volatile':
                        # Deliberately retain only the last committed bytes.
                        media = MemoryMedia(committed=media.committed)
                    s = Session(media)
                self.assertEqual(s.start(fixture()), 'EXPERIMENT')
                self.assertEqual(s.request(), 'REQUESTED')
                self.assertEqual(s.pending.token, (2 if action == 'same_session' else 1, 1))
                self.assertEqual(s.reply(s.pending.token, b'\x05'), 'STAGED')
                if action == 'local_only':
                    self.assertEqual((media.staged, s.written), (b'\x04\x0a', 1))
                    self.assertEqual(s.stop(), 'READBACK_MISMATCH')
                    self.assertEqual(media.committed, PRIOR)
                else:
                    self.assertEqual(media.staged, b'\x0a')
                    self.assertEqual(s.stop(), 'COMMITTED')
                    self.assertEqual(media.committed, b'\x0a')
                self.assertFalse(media.staged)

    def test_orderly_second_take_and_timeout_do_not_rewind_local_history(self):
        media = MemoryMedia()
        s = Session(media)
        self.assertEqual(s.start(), 'STOCK')
        self.assertEqual(s.request('peer'), 'REQUESTED')
        self.assertEqual(s.reply((1, 1), b'A'), 'STAGED')
        self.assertEqual(s.stop(), 'COMMITTED')
        self.assertEqual(s.start(), 'STOCK')
        self.assertEqual(s.request('peer'), 'REQUESTED')
        self.assertEqual(s.pending.token, (2, 1))
        self.assertEqual(s.reply((1, 1), b'X'), 'STALE_REPLY')
        self.assertEqual(s.advance(5), 'IPC_TIMEOUT')
        self.assertEqual((s.tick, s.epoch, s.pending, media.committed), (5, 2, None, b'A'))
        self.assertEqual(s.reinitialize(), 'READY')
        self.assertEqual(s.start(), 'STOCK')
        self.assertEqual(s.request('peer'), 'REQUESTED')
        self.assertEqual((s.pending.token, s.pending.deadline), ((3, 1), 10))
        self.assertEqual(s.reply((3, 1), b'B'), 'STAGED')
        self.assertEqual(s.stop(), 'COMMITTED')
        self.assertEqual(media.committed, b'B')
