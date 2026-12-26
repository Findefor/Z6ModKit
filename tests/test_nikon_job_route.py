"""Public controls for job identity, lifecycle, graph arguments and submit chronology."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_job_route as route


def row(tag, tick, cpu=0):
    return dict(tag=tag, t=tick, cpu=cpu, phase=3, regs=[0]*16)


class TestJobRoute(unittest.TestCase):
    def test_post_clear_recheck_preserves_pointer_not_contents(self):
        rows = []
        for n in range(17):
            cfg = 0x3000+0x100*(n % 3)
            flags = 5 if n < 16 else 1
            links = (0x10315731, 0x10321d2b, 0x103214d3)[:2 if n < 16 else 3]
            for j, link in enumerate(links):
                r = row('mode_input', len(rows))
                r['regs'][0] = r['regs'][7] = cfg
                r['regs'][14], r['regs'][5] = link, 0xc18685f0
                r['0x1688'] = 0
                r['config'] = [1, 0, 0, flags, int(not j), int(bool(j)), 0, 1]
                rows.append(r)
        route.overlap_pairs(rows)
        for i, key, j in ((1, 'config', 4), (0, 'config', 5), (3, 'regs', 0),
                          (-1, 'regs', 14), (-2, 'config', 3)):
            other = copy.deepcopy(rows)
            other[i][key][j] ^= 1
            with self.assertRaises(ValueError):
                route.overlap_pairs(other)
        for other in (rows[:-1], [dict(rows[0], phase=4)]+rows[1:]):
            with self.assertRaises(ValueError):
                route.overlap_pairs(other)

    def test_no_silent_removal_of_the_last_eligible_frame(self):
        for frames, sends in ((169, 19), (170, 20), (170, 18)):
            with self.assertRaisesRegex(ValueError, 'coverage'):
                route.overlap_frames([], [{}]*frames, [{}]*sends, 1, 2, 3, 4)

    def test_bad_image(self):
        for build in route.BUILDS:
            with self.assertRaisesRegex(ValueError, 'different EG'):
                route.rom(b'not firmware', build)

    def test_same_counts_different_frame_or_graph(self):
        for build in route.BUILDS:
            rows = [row(tag, i, int(i > 2)) for i, tag in enumerate(
                ('job_input', 'refresh', 'rgb_init', 'job_input', 'job_input'))]
            a, b, c, d, e = (r['regs'] for r in rows)
            a[4] = d[5] = e[6] = 0x3000
            a[5] = b[0] = d[6] = e[4] = 0x5000
            c[3], c[12] = 0x8c28, 0x521c
            a[14], d[14], e[14] = route.LINKS[build][:3]
            a[0] = d[0] = e[0] = 11
            b[14] = route.GRAPH_SITES[build].dispatch+3
            c[14] = 0x102d4921 if build == 'C1.70' else 0x102d456d
            b[1], d[1], e[1] = route.CALLBACKS[build][1:]
            b[2], d[2], e[2] = route.OPS[build][1]
            b[3], b[8] = 15, 8
            self.assertEqual(route.work_group(rows, build, 11, 3), (0x3000, 0x5000))
            for i, j in ((0, 4), (1, 0), (1, 3), (2, 3), (2, 12), (3, 5), (3, 2), (4, 1),
                         (4, 14), (4, 0)):
                other = copy.deepcopy(rows)
                other[i]['regs'][j] ^= 4
                with self.assertRaises(ValueError):
                    route.work_group(other, build, 11, 3)
            for key, value in (('t', 1), ('phase', 0), ('cpu', 1)):
                other = copy.deepcopy(rows)
                other[2][key] = value
                with self.assertRaises(ValueError):
                    route.work_group(other, build, 11, 3)

    def test_missing_registration_and_wrong_arguments(self):
        for build in route.BUILDS:
            rows = [row(tag, i) for i, tag in enumerate(
                ('refresh', 'job_input', 'stream_init', 'stream_builder', 'stream_publish'))]
            _, call, after, init, stream = route.STREAM[build]
            job = route.CALLER[build].input_job
            a, b, c, d, e = (r['regs'] for r in rows)
            rows[0]['frame34'] = [0x3000, 1, 10, 0, 0, 1, 0x9000, 1, 1, 1]
            a[0:3] = [0x5000, route.CALLBACKS[build][1], route.OPS[build][1][0]]
            b[14], b[0] = route.LINKS[build][3], 10
            b[4] = c[4] = e[4] = 0x3000
            b[9] = c[9] = a[0]
            c[14], c[8], c[:2] = after+1, 9, [9, job]
            d[:3] = [job, stream+0x88, stream+0x48]
            d[9], d[14], d[15] = 9, init+0xb3, route.BUILDER[build]
            e[:4], e[14] = [9, 0, 0, job], call+0x2d
            for i, value in enumerate((0, 0, 1), 2):
                rows[i]['registered9'] = value
            route.activation(rows, build, 10)
            for i in range(2, 5):
                other = copy.deepcopy(rows)
                del other[i]['registered9']
                with self.assertRaises(ValueError):
                    route.activation(other, build, 10)
            for i, j in ((0, 2), (1, 4), (1, 9), (2, 8), (3, 1), (3, 14), (4, 3)):
                other = copy.deepcopy(rows)
                other[i]['regs'][j] ^= 4
                with self.assertRaises(ValueError):
                    route.activation(other, build, 10)

    def test_rgb_requires_current_preparation_and_no_intervening_refresh(self):
        for build in route.BUILDS:
            prep, refresh, rgb = [row(tag, i) for i, tag in enumerate(
                ('job_input', 'refresh', 'rgb_init'))]
            prep['regs'][14] = route.LINKS[build][0]
            prep['regs'][0], prep['regs'][4:6] = 11, [0x3000, 0x5000]
            refresh['regs'][0], refresh['frame34'] = 0x5000, [0x3000, 1, 11]
            rgb['regs'][14] = 0x102d4921 if build == 'C1.70' else 0x102d456d
            rgb['regs'][3], rgb['regs'][12] = 0x8c28, 0x521c
            rows = [prep, refresh, rgb]
            self.assertEqual(route.first_rgb(rows, build, refresh), 2)
            stale = copy.deepcopy(prep)
            stale['regs'][4] += 4
            for other in (rows[1:], [prep, stale, refresh, rgb],
                          [prep, refresh, row('refresh', 2), dict(rgb, t=3)]):
                with self.assertRaises(ValueError):
                    route.first_rgb(other, build, refresh)

    def test_slot_ordinal_and_delayed_send(self):
        for build in route.BUILDS:
            frames, sends = [], []
            for n in (1, 2):
                # Same RAM can recur. It does not identify a generation.
                f, s = row('refresh', 2*n), row('submit34', 2*n+1, 1)
                f['frame34'] = [0x3000, 8+n, 10, 1, n, 1, 0x9000, 1, 1, 1]
                x = s['regs']
                x[4], x[2] = 0x3000, route.OPS[build][1][1]
                x[0] = x[13] = 0x2000
                x[14] = route.GRAPH_SITES[build].dispatch+3
                s['packet34'] = [0x4018, 1, 0, 0x4000, n]
                frames.append(f)
                sends.append(s)
            route.submissions(frames, sends, build, 10)
            for key, j in (('packet34', 0), ('packet34', 3), ('packet34', 4), ('regs', 4)):
                other = copy.deepcopy(sends)
                other[0][key][j] ^= 4
                with self.assertRaises(ValueError):
                    route.submissions(frames, other, build, 10)
            for other in (sends[:-1], sends[::-1], [dict(sends[0], t=4), sends[1]]):
                with self.assertRaises(ValueError):
                    route.submissions(frames, other, build, 10)

    def test_settled_continuity_is_not_an_address_match(self):
        for build in route.BUILDS:
            frames, sends = [], []
            for n in range(1, 7):
                r = row('refresh', n*2)
                r['regs'][2] = route.OPS[build][1][0]
                r['frame34'] = [0x1000, n, 11, int(n > 3), max(0, n-3), 1,
                                0x2000+(n % 3)*0x100, 5, 0, 1]
                frames.append(r)
                if n > 3:
                    sends.append(dict(row('submit34', 2*n+1, 1), phase=4 if n == 6 else 3))
            route.settled(frames, sends, build, 2, 14, 3, 12)
            for i, index in ((1, 3), (3, 1), (3, 4), (4, 6), (5, 8)):
                other = copy.deepcopy(frames)
                other[i]['frame34'][index] ^= 1
                with self.assertRaises(ValueError):
                    route.settled(other, sends, build, 2, 14, 3, 12)

    def test_comparison_requires_changed_path_only_for_request(self):
        for build, links, dispatcher in (
                ('C1.70', (0x103160a5, 0x1032269f, 0x10321e47), 0xc1868a70),
                ('C1.62', (0x10315731, 0x10321d2b, 0x103214d3), 0xc18685f0)):
            base = 39*10**9
            change = dict(row('phase', base+3), phase=0)
            rows = []
            for n, link in enumerate((links[0], links[1], *links)):
                r = row('mode_input', base+n+(2 if n >= 2 else 0))
                r['phase'] = int(n >= 2)
                r['config'] = [1, 0, 0, 1, 1, 0, 0, 1]
                r['regs'][14], r['regs'][5] = link, dispatcher
                r['regs'][0] = r['regs'][7] = 0x5000
                rows.append(r)
            rows.insert(2, change)
            self.assertEqual(route.recheck(rows, build, False), base+1)
            self.assertEqual(route.recheck(rows, build, True), base+5)
            for other in (rows[:-1], rows[:2]+rows[3:]):
                with self.assertRaises(ValueError):
                    route.recheck(other, build, True)
            rows[-1]['config'][3] = 5
            with self.assertRaises(ValueError):
                route.recheck(rows, build, True)

    def test_preview_requires_same_frame_and_companion_first(self):
        for build in route.BUILDS:
            r = row('refresh', 1)
            r['regs'][0], r['regs'][2] = 0x5000, route.OPS[build][0][0]
            r['frame34'] = [0x3000, 1, 29, 0, 0, 1, 0x9000, 1, 1, 1]
            events = []
            for n, job in enumerate((8, 6)):
                e = dict(row('stream_init', 2+n), phase=0, registered9=0)
                e['regs'][0], e['regs'][4], e['regs'][9] = job, 0x3000, 0x5000
                e['regs'][14] = route.STREAM[build][2]+(1 if n else -0x81)
                events.append(e)
            route.preview_restart([r], events, build, 0)
            for other in (events[::-1], events[:1]):
                with self.assertRaises(ValueError):
                    route.preview_restart([r], other, build, 0)
            events[1]['regs'][4] += 4
            with self.assertRaises(ValueError):
                route.preview_restart([r], events, build, 0)
