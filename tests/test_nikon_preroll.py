"""Adversarial small single-boot ledgers; no firmware required."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_preroll as pre


def journal():
    rows = [dict(fe=g, dev=g+3, marker=g, time=g, status='matched_scope',
                 sha256=pre.digest(bytes([g]))) for g in range(43, 124)]
    rows[1] = dict(fe=44, dev=47, status='no_w1')
    saves = [f'PR save {r["time"]} {r["dev"]}' for r in rows if 'time' in r]
    lines = saves.copy()
    for i, r in enumerate(pre.series.schedule(rows)[:3]):
        lines += [f'TP {200+i} sync {i} 0 1024 8207',
                  f'PR load {200+i} {i} {r["dev"]} {r["sha256"]}',
                  f'VF {200+i} nal {i} 1 1 '+('ab'*32)]
    return lines+['TP 205 sync 3 1 0 8207'], rows


class PreRoll(unittest.TestCase):
    def test_in_memory_only(self):
        lines, rows = journal()
        nals, frames = pre.replay(lines, rows)
        self.assertEqual([r['source_fe'] for r in frames], [43, 43, 45])
        self.assertEqual([r['hold'] for r in frames], [False, True, False])
        self.assertEqual([t for t, _ in nals], [200, 201, 202])

    def test_missing_save_future_load_different_clock_and_fallback(self):
        lines, rows = journal()
        for i, replacement in [(0, []), (1, lines[:1]), (-6, [lines[-6].replace(' 46 ', ' 48 ')]),
                               (-3, [lines[-3][:-1]+'x']), (-4, [lines[-4].replace('202', '201')]),
                               (-5, [lines[-5].replace('201', '202')]), (-1, []),
                               (-1, ['DI 202 2 8 rejected', lines[-1]]),
                               (-1, ['BR 202 2 ff 46 aa', lines[-1]])]:
            j = i % len(lines)
            with self.subTest(index=i), self.assertRaises(ValueError):
                pre.replay(lines[:j]+replacement+lines[j+1:], rows)

    def test_save_is_between_its_own_seal_and_taps(self):
        events = ['JR seal 46 1 aa', 'PR save 10 46', 'VF taps 46 1 0', 'VF 10 eval 43 46 ab 1']
        pre.save_sites(events)
        for i in [0, 2, 3]:
            corrupted = events.copy()
            corrupted[i] = corrupted[i].replace('46', '47')
            with self.assertRaises(ValueError):
                pre.save_sites(corrupted)
        with self.assertRaises(ValueError):
            pre.save_sites([events[1], events[0], *events[2:]])

    def test_handler_belongs_to_specific_press(self):
        times = [35000, 39000, 41960]
        edges = [f'expeed6.keys: movie-record {edge} at {ms/1000:.3f} s'
                 for t in times for edge, ms in (('down', t), ('up', t+100))]
        keys = [t*10**6+1 for t in times]
        pre.key_windows('preroll_early', edges, keys)
        for t in [41100, 42060]:
            with self.assertRaises(ValueError):
                pre.key_windows('preroll_early', edges, keys[:2]+[t*10**6])
        with self.assertRaises(ValueError):
            pre.key_windows('preroll_early', edges[:-1], keys)

    def test_early_cache_is_same_output_and_mode(self):
        commits = [dict(dest=12, source=20, mode=0, pair=[1, 0], words=[0]*11+gate+[0]*29)
                   for gate in ([1, 1, 0], [0, 0, 0])]
        decisions = [dict(cache=[12, 0, 512]), dict(cache=[12, 1, 0])]
        pre.cache_commits(commits, decisions)
        for i in range(2):
            for change in [dict(dest=28), dict(mode=16), dict(source=24),
                           dict(words=commits[1-i]['words']), dict(pair=[0, 512])]:
                bad = commits.copy()
                bad[i] = dict(commits[i], **change)
                with self.subTest(i=i, change=change), self.assertRaises(ValueError):
                    pre.cache_commits(bad, decisions)

    def test_audited_missing_triple_never_passes(self):
        self.assertEqual(pre.publication(60, 60, False), 'PASS')
        self.assertEqual(pre.publication(60, 63, True), 'FAIL')
        for args in ((60, 63, False), (63, 60, True), (59, 63, True), (0, 3, True)):
            with self.assertRaises(ValueError):
                pre.publication(*args)
