"""Synthetic publication and counterfactual controls, not additional guests."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from test_nikon_lane import fixture
import check_nikon_late_rec as late
import nikon_behavior as behavior


def observation(pitch=3024):
    edges = [dict(tag=k, time_ns=t) for k, t in zip(late.EDGES, (36, 37, 38, 39, 43))]
    commit = dict(bus_ns=25, pitch=3024, store=dict(time_ns=26))
    job = dict(develop=1, pitch=pitch, time_ns=40)
    written = dict(job, rows=[1130, 565], time_ns=41)
    return dict(schedule='after_wide', depth=0, classification='closed', keys=[35, 42], edges=edges,
                commits=[commit], jobs=[job], stores=[written])


class LateRec(unittest.TestCase):
    def test_w1_window_is_not_the_developer_window(self):
        jobs = {1: dict(time=90), 2: dict(time=120), 3: dict(time=190)}
        writes = [dict(develop=i, time=t, status=s) for i, t, s in
                  ((1, 100, 'matched_scope'), (2, 130, 'no_same_develop_store'), (3, 200, 'matched_scope'))]
        self.assertEqual(late.active_w1(writes, jobs, 100, 200),
                         dict(count=2, before_start=1, sources={'matched_scope': 1, 'no_same_develop_store': 1}))
        self.assertEqual(late.active_w1(writes, jobs, None, 200)['count'], 0)

    def test_outcome_not_a_requirement_on_active_pitch(self):
        for pitch, expected in ((3024, 'retained_3024'), (2016, 'fell_to_2016')):
            self.assertEqual(late.outcome(**observation(pitch)), expected)
        case = observation()
        case['jobs'].append(dict(develop=2, pitch=2016, time_ns=41))
        case['stores'].append(dict(case['jobs'][-1], rows=[1130, 565], time_ns=42))
        self.assertEqual(late.outcome(**case), 'changed_during_rec')
        case['stores'].pop()
        with self.assertRaises(ValueError):
            late.outcome(**case)

    def test_late_requires_latest_commit_and_real_store_before_key(self):
        for bus, pitch, store in ((34, 3024, 35), (32, 2016, 33), (28, 3024, 27)):
            case = observation()
            case['commits'].append(dict(bus_ns=bus, pitch=pitch, store=dict(time_ns=store)))
            with self.assertRaises(ValueError):
                late.outcome(**case)
        for field in ('develop', 'pitch', 'rows', 'time_ns'):
            case = observation()
            case['stores'][0][field] = 100
            with self.assertRaises(ValueError):
                late.outcome(**case)

    def test_bus_and_constructor_fallback_requires_real_clear(self):
        for build in late.lane.CALLERS:
            wide = fixture(build, recording=False)
            early = fixture(build)
            start = next(i for i, s in enumerate(early) if s.startswith('LN api 0 0 '))
            clear = early[start:start+6]
            clear[-2] = clear[-2].removesuffix(' 1 1')+' 5 1'
            j = next(i for i, s in enumerate(early) if s.startswith('LN copy'))
            k = next(i for i, s in enumerate(early) if s.startswith('LN bus'))
            narrow = early[j:k]+['LN bus 300 '+early[k].split(' ', 3)[-1]]
            stores = [dict(y='100000', c=hex(0x100000+1130*p), pitch=p, time_ns=t, rows=[1130, 565])
                      for p, t in ((3024, 190), (2016, 310))]
            _, ch = late.channels(late.lane.events(wide+clear+narrow), build, 0, stores)
            self.assertEqual([x['pitch'] for x in ch], [3024, 2016])
            case = observation(2016)
            case.update(commits=ch, keys=[220, 400], stores=[dict(stores[-1], develop=1)],
                        jobs=[dict(case['jobs'][0], time_ns=305)])
            for edge, t in zip(case['edges'], (230, 240, 250, 301, 410)):
                edge['time_ns'] = t
            self.assertEqual(late.outcome(**case), 'fell_to_2016')
            for i in range(len(clear)):
                with self.assertRaises(ValueError):
                    late.channels(late.lane.events(wide+clear[:i]+clear[i+1:]+narrow), build, 0, stores)

    def test_start_failures_are_not_hold_or_closure(self):
        case = observation()
        for stage, count in (('no_intent_observed', 0), ('no_upper_request', 1),
                             ('admission_denied', 3), ('start_failed', 3)):
            arm = dict(case, classification=stage, edges=case['edges'][:count], jobs=[], stores=[])
            self.assertEqual(late.outcome(**arm), stage)
        with self.assertRaises(ValueError):
            late.outcome(**dict(case, edges=case['edges'][:4]))
        with self.assertRaises(ValueError):
            late.outcome(**dict(case, edges=case['edges'][::-1]))
        start2 = dict(case, schedule='simultaneous_hold', keys=[25, 35],
                      classification='no_stop_observed', edges=case['edges'][:-1])
        self.assertEqual(late.outcome(**start2), 'first_intent_after_second_key')
        with self.assertRaises(ValueError):
            late.outcome(**dict(start2, schedule='after_wide'))

    def test_same_commit_reused_pool_requires_new_store(self):
        for build in late.lane.CALLERS:
            first = fixture(build, recording=False)
            k = next(i for i, s in enumerate(first) if s.startswith('LN issue'))
            j = next(i for i in range(k, len(first)) if first[i].startswith('LN copy'))
            second = [s for s in first[j:] if not s.startswith('LN pool')]
            second[-1] = 'LN bus 300 '+second[-1].split(' ', 3)[-1]
            rows = late.lane.events(first+second)
            store = dict(y='100000', c=hex(0x100000+1130*3024), pitch=3024, rows=[1130, 565])
            stores = [dict(store, time_ns=t) for t in (190, 310)]
            _, ch = late.channels(rows, build, 0, stores)
            self.assertEqual([x['reused_pool'] for x in ch], [False, True])
            # A third-key trace rotates the snapshot slot on STOP, not the
            # pool. The previous pool binding and current source must both hold.
            rotated = [s.replace(' 1000 ', ' 3000 ').replace(' 10ac ', ' 30ac ') for s in second]
            alt = late.lane.events(first+rotated)
            _, ch = late.channels(alt, build, 0, stores)
            self.assertNotEqual(ch[0]['trail'][-1], ch[1]['trail'][-1])
            for prefix in ('LN bridge', 'LN snapshot', 'LN gate', 'LN transfer'):
                with self.assertRaises(ValueError):
                    late.channels(late.lane.events(first+[s for s in rotated if not s.startswith(prefix)]),
                                  build, 0, stores)
            mutated = [s.replace(' b 1000 ', ' b 3000 ') if s.startswith('LN pool') else s for s in first]
            with self.assertRaises(ValueError):
                late.channels(late.lane.events(mutated+rotated), build, 0, stores)
            for bad in (stores[:1], stores[1:], [stores[0], dict(stores[1], rows=[1130, 0])],
                        [stores[0], dict(stores[1], c='100000')]):
                with self.assertRaises(ValueError):
                    late.channels(rows, build, 0, bad)

    def test_movie_profile_not_still_record_or_after_stop(self):
        for i, build in enumerate(late.lane.CALLERS):
            start = f"TP 100 stop 1 {late.PATH_SITES['accepted'][i]} 0"
            stop = f"TP 200 stop 0 {late.PATH_SITES['finished'][i]} 0"
            site = f"LT profile 0 c1234560 1 {late.cold.PRESETS[build]['STANDARD']:x} 84888c"
            self.assertEqual(late.profiles([start, site, stop], build, 100, 200), {'0xc1234560': 1})
            for bad in (site.replace('profile 0', 'profile 1'), site[:-1]+'d',
                        site.replace(' 1 ', ' 2 '), ''):
                with self.assertRaises(ValueError):
                    late.profiles([site, start, bad, stop, site], build, 100, 200)
            with self.assertRaises(ValueError):
                late.profiles([start, site], build, 100, 200)
            job = 'VF 151 job 105'
            late.profiles([start, site, site, job, stop], build, 100, 200, expected_jobs=1)
            for middle in ([site, job], [site, job, site], [site, site], [site, site, job, site],
                           [site, site.replace('c1234560', 'c1234570'), job]):
                with self.assertRaises(ValueError):
                    late.profiles([start, *middle, stop], build, 100, 200, expected_jobs=1)

    def test_second_ring_cannot_borrow_equal_descriptor_from_before_copy(self):
        for build in late.lane.CALLERS:
            rows = late.lane.events(fixture(build, recording=False))
            k = next(i for i, r in enumerate(rows) if r.tag == 'transfer')
            gate, desc, transfer = rows[k-2:k+1]
            pairs, transfers = [], []
            for i in range(4):
                obj = gate.args[0]+i*0x100
                y, c = [a+(i%2)*0x700000 for a in desc.args[-2:]]
                pairs += [gate._replace(args=(obj, *gate.args[1:])),
                          desc._replace(args=(17, obj+24, *desc.args[2:-2], y, c))]
                transfers.append(transfer._replace(args=(21, obj, 0x7000+i*0x68,
                                                         *transfer.args[3:-2], y, c)))
            full = rows[:k-2]+pairs+transfers+rows[k+1:]
            store = dict(y='100000', c=hex(0x100000+1130*3024), pitch=3024, rows=[1130, 565], time_ns=190)
            _, (commit,) = late.channels(full, build, 0, [store])
            self.assertEqual(len(late.staged_rings(full, build, commit)), 2)
            cut = commit['copy']
            stale = full[:cut]+pairs[2:4]+full[cut:k]+full[k+2:]
            _, (commit,) = late.channels(stale, build, 0, [store])
            with self.assertRaises(ValueError):
                late.staged_rings(stale, build, commit)

    def test_closed_late_requires_both_rings_on_every_developer(self):
        jobs = [dict(develop=i, time_ns=120+i, pitch=3024) for i in range(2)]
        planes = [(y, y+3024*1130) for y in (0x100000, 0x800000)]
        stores = [dict(j, ring=i, rows=[1130, 565], y=hex(y), c=hex(c))
                  for j in jobs for i, (y, c) in enumerate(planes)]
        self.assertEqual(late.paired_stores(jobs, stores, 100, 200), 2)
        desc = dict(bus_ns=90, pitch=3024, rings=planes)
        self.assertEqual(late.paired_stores(jobs, stores, 100, 200, [desc]), 2)
        with self.assertRaises(ValueError):
            late.paired_stores(jobs[:1], [dict(stores[0], time_ns=135), dict(stores[1], time_ns=125)],
                               100, 200, [desc, dict(desc, bus_ns=130)])
        for bad in (dict(desc, bus_ns=121), dict(desc, rings=planes[::-1]), dict(desc, pitch=2016)):
            with self.assertRaises(ValueError):
                late.paired_stores(jobs, stores, 100, 200, [bad])
        end = planes[0][1]+564*3024+2014
        for y in (0x100200, planes[0][1]+32, end-1, 0xfffff000):
            with self.assertRaises(ValueError):
                late.paired_stores(jobs, stores[:-1]+[dict(stores[-1], y=hex(y), c=hex(y+3024*1130))],
                                   100, 200)
        late.independent_rows([planes[0], (end, end+3024*1130)], 3024)
        for i in range(4):
            with self.assertRaises(ValueError):
                late.paired_stores(jobs, stores[:i]+stores[i+1:], 100, 200)
        for mutation in (dict(ring=0), dict(y='0'), dict(develop=0), dict(time_ns=200)):
            with self.assertRaises(ValueError):
                late.paired_stores(jobs, stores[:-1]+[dict(stores[-1], **mutation)], 100, 200)

    def test_not_promoted_to_documented_permission(self):
        rules = behavior.load()
        for build in behavior.BUILDS:
            entries = [r for r in behavior.matrix(rules, build) if r['model_compare_only']]
            self.assertEqual(len(entries), 2)
            for r in entries:
                self.assertEqual((r['size'], r['fps'], r['tone'], r['pc_applied'], r['card_movie']),
                                 ('1080', '30', 'off', 'unknown', 'unknown'))
                self.assertIn('claim.nikon-late-simultaneous', r['model_compare_only'])
                self.assertEqual('claim.nikon-late-retain' in r['model_compare_only'], r['depth'] == '10')
                self.assertEqual('claim.nikon-late-eight' in r['model_compare_only'],
                                 build == 'C1.70' and r['depth'] == '8')
