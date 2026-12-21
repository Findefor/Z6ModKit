"""No ROM, capture, codec or external device needed."""
from copy import deepcopy
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_movie_bridge as movie
import check_nikon_w1_series as series


def source():
    rows = [dict(fe=i, dev=i+3, marker=i, time=100*i, status='matched_scope',
                 sha256=series.digest(bytes([i])), bus=dict(reader=3, pixel_bytes=5343106))
            for i in range(series.FIRST, series.END)]
    rows[2] = dict(fe=45, dev=48, status='no_w1')
    rows[3]['status'] = 'no_same_develop_store'
    return rows


def guest():
    rows = source()
    selected = series.schedule(rows)
    trace = 'a9'*32
    plan = series.digest(series.index_bytes(trace, selected))
    lines, nals, local = [], [], []
    for i, r in enumerate(selected):
        ns, vcl = i+100, 'aa'*32
        di = 'cc'*32
        lines.extend([f'DI {ns} {i} 0 0 0 {di}',
                      f'BR {ns} {i} {plan} {r["dev"]} {r["sha256"]}',
                      f'VF {ns} nal {i} 1 1 {vcl}'])
        nals.append((ns, vcl))
        local.append(dict(diagnostic_sha256=di))
    return lines, nals, local, dict(source_log=trace, plan=plan, rows=rows)


class Bridge(unittest.TestCase):
    def test_hold_only_previous_certified_w1(self):
        result = movie.bridge(*guest())
        self.assertEqual([f['source_fe'] for f in result[:5]], [43, 44, 44, 44, 47])
        self.assertEqual([r['sample'] for r in result if r['hold']], [3, 4])
        self.assertTrue(all(r['local_sha256'] != r['diagnostic_sha256'] for r in result))

    def test_no_unconfirmed_generation_or_future_fill(self):
        for i, change in [(0, dict(status='no_w1')), (5, dict(marker=12)), (8, dict(time=1)),
                          (9, dict(status='unknown')), (10, dict(dev=9)), (11, dict(fe=84))]:
            rows = source()
            rows[i].update(change)
            with self.subTest(i=i), self.assertRaises(ValueError):
                series.schedule(rows)
        with self.assertRaises(ValueError):
            series.schedule(source()[:-1])

    def test_selected_job9_and_missing_output_are_not_interchangeable(self):
        row = dict(ns=11, fe=45, status='no_w1')
        take = dict(turn=45, row=4, W1=dict(value=56), W8=dict(ns=9, value=0xc2d11b21))
        source = dict(word='c2d11b21', row=4, family='unaligned_dram')
        self.assertEqual(series.selected_row(row, 14, {12: take}, {9: source})['w8'], 'c2d11b21')
        for t, p in (({}, {9: source}), ({12: take, 13: take}, {9: source}),
                     ({12: take}, {8: source}), ({12: take}, {9: dict(source, row=0)}),
                     ({12: take}, {9: dict(source, word='c2d11b01')}),
                     ({12: dict(take, turn=37)}, {9: source})):
            with self.assertRaises(ValueError):
                series.selected_row(row, 14, t, p)
        output = dict(row, status='matched_scope', time=12, w8='ed636c00', pair=['38','48'], turn=45)
        selected = {12: dict(take, W8=dict(ns=9, value=0xed636c00))}
        published = {9: dict(source, word='ed636c00', family='eligible_dram')}
        self.assertEqual(series.selected_row(output, 14, selected, published)['take'], 12)
        for bad in (row, dict(output, time=11), dict(output, w8='ed2aec00'), dict(output, pair=['40', '50'])):
            with self.assertRaises(ValueError):
                series.selected_row(bad, 14, selected, published)

    def test_wrong_source_or_different_clock(self):
        lines, nals, local, report = guest()
        for index, token, value in [(1, 1, '111'), (4, 2, '0'), (1, 3, 'b1'*32),
                                    (7, 4, '48'), (1, 5, 'cc'*32), (2, 6, 'ff'*32)]:
            altered = lines.copy()
            fields = altered[index].split()
            fields[token] = value
            altered[index] = ' '.join(fields)
            with self.subTest(index=index, token=token), self.assertRaises(ValueError):
                movie.bridge(altered, nals, local, report)
        for altered in (lines[:-1], lines[:1]+lines, [lines[1], lines[0], *lines[2:]]):
            with self.assertRaises(ValueError):
                movie.bridge(altered, nals, local, report)

    def test_wrong_proof_or_changed_log(self):
        lines, nals, local, report = guest()
        changes = (dict(reader=1), dict(pixel_bytes=5343105))
        for change in changes:
            bad = deepcopy(report)
            bad['rows'][0]['bus'].update(change)
            with self.assertRaises(ValueError):
                movie.bridge(lines, nals, local, bad)
        with self.assertRaises(ValueError):
            movie.bridge(lines, nals, local, dict(report, source_log='b2'*32))
        for calls, packets, inputs in ((lines[:-9], nals, local), (lines[:-9], nals[:-3], local[:-3])):
            with self.assertRaises(ValueError):
                movie.bridge(calls, packets, inputs, report)
