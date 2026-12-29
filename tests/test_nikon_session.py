"""Adversarial controls with synthetic addresses; no Nikon code in fixtures."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_session as session


def sample(i, ordinal, enabled=True, selection=1, mode=10, modified=True):
    sites = session.mod.sites(i)
    steps = [0] + ([1]+([2] if enabled else [])+[3] if modified else [])
    seq = []
    word = 0x10001 if enabled else 1
    for j in steps:
        seq.append(f'FW43 {j} {sites[j]:x} 0 c0010000 {ordinal:x} c0020000 '
                   f'{word if j == 3 else 1:x} 1 1 4380780 {selection if j == 1 else 1} 0 0 0 0')
    pc = sites[0]+8
    return seq+[f'DC36 {pc:x} 0 0 0 0 0 c0010000 0 c0020000 0 {mode:x}',
                f'DH36 {pc:x} 0',
                f'MC40 factory c0010000 {ordinal:x} {mode:x} c0020000 1 {word:x} 0']


class Session(unittest.TestCase):
    def test_defaults_require_positive_sham_context(self):
        base = ['MC40 factory c0 1 2', 'MC40 refresh c0 1 2']
        session.defaults(base)
        for lines in (base[:1], base+['MC40 factory c1 2 15'], base+['LAB-HPD 1 36000'],
                      base+['PR 1'], base+['IN43 M1']):
            with self.assertRaises(ValueError):
                session.defaults(lines)

    def test_transfer_cannot_cross_the_next_setup(self):
        before = [dict(tag='rgb_init', t=1), dict(tag='finished', t=2)]
        self.assertEqual(session.transfer_limit(before, 2), 2)
        for tag in ('rgb_init', 'refresh', 'stream_end'):
            rows = before+[dict(tag='phase', t=3), dict(tag=tag, t=4), dict(tag='refresh', t=7)]
            self.assertEqual(session.transfer_limit(rows, 2), 4)

    def test_guest_vs_signal(self):
        for i in (0, 1):
            for arm, modified, on, expected in [('A', False, False, 0), ('K', False, True, 0),
                                                ('M0', True, False, 0), ('M1', True, True, 2)]:
                lines = [s for n in (1, 2) for s in sample(i, n, bool(expected), int(on), 10, modified)]
                _, check = session.execution(lines, i, arm, on)
                self.assertEqual((check['stores'], check['choice_reads']), (expected, 2*modified))
                self.assertIsNone(check['external_cfg'])
                self.assertEqual(check['legacy_dr42_events'], 0)
                with self.assertRaises(ValueError):
                    session.execution(lines+['DR42 A'], i, arm, on)
                if modified:
                    for k in (0, 1, 2):
                        with self.assertRaises(ValueError):
                            session.execution(lines[:k]+lines[k+1:], i, arm, on)

    def test_foreign_context_or_unexecuted_second_call(self):
        lines = sample(0, 1)
        for bad in [sample(0, 2, mode=21), sample(0, 2, selection=0), sample(0, 2, enabled=False),
                    sample(0, 2, modified=False), sample(0, 1)]:
            with self.assertRaises(ValueError):
                session.execution(lines+bad, 0, 'M1', True)
        for field in ('c0020000', 'c0010000', '1001f064'):
            bad = sample(0, 2)
            bad[2] = bad[2].replace(field, 'c0030000')
            with self.assertRaises(ValueError):
                session.execution(lines+bad, 0, 'M1', True)

    def test_unexpected_host_change(self):
        log = ['IN43 expected', 'SW43 0 0 1', 'FW43 0 before', 'SW43 41000000000 1 0']
        self.assertEqual(session.settings(log, 'M2', log[0]), 3)
        for bad in [log+['DR42 A'], log[1:], log[:3], log+log[3:], log[:1]+log[2:3]+log[1:]]:
            with self.assertRaises(ValueError):
                session.settings(bad, 'M2', log[0])

    def test_no_partial_profile_or_second_clip_leak(self):
        values = dict(weights=(256, 0), digest=session.prod.FINGERPRINT['nlog'])
        session.full('nlog', 'nlog', values)
        for status, expected, p in [('partial', 'nlog', values), ('nlog', 'off', values),
                                    ('off', 'off', values), ('nlog', 'nlog', dict(values, weights=(0, 256)))]:
            with self.assertRaises(ValueError):
                session.full(status, expected, p)
        with self.assertRaises(ValueError):
            session.execution(sample(1, 1)+sample(1, 2), 1, 'M2', False)

    def test_no_mixed_or_reused_pair(self):
        pair = ['10000000', '101ffe00']
        old = dict(pair=pair, planes=['a', 'b'], time=10)
        good = dict(pair=pair, planes=['c', 'd'], time=20)
        bind = session.fidelity.binding
        self.assertIs(bind([old, good], pair, ['c', 'd'], 30), good)
        for later, planes in [(good, ['a', 'b']), (good, ['c', 'b']),
                              (dict(good, pair=[pair[1], '40000000']), ['a', 'b'])]:
            with self.assertRaises(ValueError):
                bind([old, later], pair, planes, 30)

    def test_no_dr42_in_volatile_observer(self):
        self.assertNotIn(b'DR42', session.mod.observation())
        self.assertNotIn(b'rw_debug', session.mod.observation())
        for i in (0, 1):
            block, points = session.mod.extension(i)
            self.assertEqual((len(block), points[-1]), (132, session.mod.EXT+104))
            self.assertEqual(block[104:108], bytes(4))
        for bad in (1, 1 << 26):
            with self.assertRaises(ValueError):
                session.mod.jump(0, bad)

    def test_return_to_off_requires_the_second_owner(self):
        src = dict(index=15, dev=9, shown=15, load=120, verified=True, raw_ns=106, w1=110, profile='off')
        last = dict(color=dict(profile='off'), times=dict(start=100), registration=dict(f1=90),
                    media=dict(status='PASS'), sources=[src])
        self.assertEqual(session.switch_result(last)['switch'], 'PASS')
        src.update(w1=40, verified=False, raw=None)
        result = session.switch_result(last)
        self.assertEqual((result['switch_profile'], result['switch']), ('PASS', 'FAIL'))
        self.assertEqual(result['old_w1'][0]['shown'], 15)
        src['w1'] = None
        self.assertEqual(session.switch_result(last)['switch'], 'BLOCKED')
        last.update(sources=[], media=dict(status='BLOCKED'))
        self.assertEqual(session.switch_result(last)['switch'], 'BLOCKED')

    def test_orphan_guest_block(self):
        for pc in (0x1001f004, 0x1001f064, 0x1001f068):
            with self.assertRaises(ValueError):
                list(session.origin.probes([f'DC36 {pc:x} 0 '+'0 '*15], 'C1.70'))
