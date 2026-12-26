"""Published sources, measured bus rows, and counterexamples not requiring private captures."""
from pathlib import Path
from copy import deepcopy
import sys
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_stream as stream
import check_nikon_stream_boundary as boundary
from check_nikon_overlap import recorded_pair
import run_nikon_stream as capture


class TestStream(unittest.TestCase):
    def test_pair_is_not_a_count(self):
        a = dict(index=0, verified=True, raw=3, raw_ns=70, load=90, digest='a')
        b = dict(index=15, verified=True, raw=17, raw_ns=101, load=111, digest='b', changes={'cb': 2})
        self.assertEqual(stream.pair_verdict([a, b])[0], 'PASS')
        for invalid in ([], [a], [dict(a, verified=False), b], [a, dict(b, verified=False), b]):
            self.assertEqual(stream.pair_verdict(invalid)[0], 'FAIL')
        for key, value in (('index', 30), ('raw', 3), ('raw_ns', 65), ('load', 89), ('digest', 'a'),
                           ('changes', {'cb': 0}), ('verified', False)):
            self.assertEqual(stream.pair_verdict([a, dict(b, **{key: value})])[0], 'FAIL')

    def test_nv12_samples(self):
        n = stream.color.W1_Y
        x = bytes(3*n//2)
        y = bytearray(x)
        y[0] = y[n] = y[n+2] = y[-1] = 100
        self.assertEqual(stream.contrast(x, y), dict(y=1, cb=2, cr=1))
        self.assertEqual(stream.extent(x, y), dict(y=[0]*4, cb=[0, 0, 1, 0], cr=[959, 539, 959, 539]))
        self.assertIsNone(stream.extent(x, x)['y'])
        with self.assertRaises(ValueError):
            stream.contrast(x, x[:-1])

    def test_nonselected_ring_also_needs_real_stores(self):
        dev = 14
        starts = [0x81000000, 0x83000000]
        job = dict(time=22, pitch=3024, stores=[
            dict(time=22, ring=i, rows=[1130, 565], y=hex(p), c=hex(p+1130*3024))
            for i, p in enumerate(starts)])
        lineage = stream.color.lineage
        data = np.zeros(3390, dtype=lineage.EVENT)
        data['addr'] = np.concatenate([p+np.arange(1695)*3024 for p in starts])
        data['kind'] = lineage.STORE+128+dev
        data['ns'], data['dev'], data['size'] = 22, dev, 2014
        recorded_pair(data, dev, job, 3390)
        with self.assertRaises(ValueError):
            recorded_pair(data, dev, job, 3389)
        for field in ('addr', 'ns', 'kind', 'size', 'dev'):
            bad = data.copy()
            bad[field][-1] = 0
            with self.assertRaises(ValueError):
                recorded_pair(bad, dev, job, 3390)

    def test_single_push_and_no_period_drift(self):
        spec = 'other@5.5;target@11.6+2'
        with patch.object(capture, 'block_id', lambda p: (capture.PUSH_ID if p == 'target' else (1, 2, 0), p)):
            base, p = capture.schedule(spec, 37600)
            changed, q = capture.schedule(spec, 38100)
            self.assertEqual(base, spec)
            self.assertNotEqual(base, changed)
            self.assertEqual([a for a, b in zip(p, q) if a != b], [[37600000000, [9, 2, 3], 'target']])
            self.assertEqual([b for a, b in zip(p, q) if a != b], [[38100000000, [9, 2, 3], 'target']])
            self.assertEqual(len(p), len(q))
            with self.assertRaises(ValueError):
                capture.schedule(spec.replace('11.6', '11.5'), 38100)

    def test_order_only_and_retained_tail(self):
        lines = ['TP 500 sync 0', 'VF 500 nal 0', 'TP 550 sync 1']
        self.assertEqual(boundary.unchanged(lines, ['XP 1']+lines), 3)
        for changed in (lines[:-1], lines[::-1], ['TP 501 sync 0']+lines[1:]):
            with self.assertRaises(ValueError):
                boundary.unchanged(lines, changed)
        with self.assertRaises(ValueError):
            list(boundary.witnesses(['SC35 104a3d74 1 1 1 1 1 '+'0 '*16+'3 1 2']))

    def test_fifo_to_device_is_not_linear(self):
        owners = [[p, p+16] for p in range(32, 640, 32)]
        rows = []
        for i in range(7):
            sp = 0x1000+i*8
            group = []
            for j in range(3):
                n = i*3+j
                y, c = owners[min(n, 18)]
                group.append([3110400, y, c])
                regs = [0]*15
                regs[4], regs[7], regs[13:] = int(n < 19), j, [sp, 0x103ddc8d]
                rows.append(dict(tag='pop', pos=len(rows), cpu=1, ptr=sp+0x30, regs=regs,
                                 data=[0x04380780, y, 1920, c, 1920]))
            regs = [3110400, 1920, 3, sp+4]+[0]*9+[sp, 0]
            rows.append(dict(tag='encode', pos=len(rows), cpu=1, ptr=sp+4, regs=regs,
                             data=group[2]+group[0]+group[1]))
        boundary.refill(rows, owners)
        for key, index, value in (('cpu', 2, 0), ('pos', 22, 23), ('ptr', 24, 4)):
            bad = deepcopy(rows)
            bad[index][key] = value
            with self.assertRaises(ValueError):
                boundary.refill(bad, owners)
        for row, key, index in ((25, 'regs', 4), (22, 'data', 1), (23, 'data', 2),
                                (27, 'data', 4), (26, 'regs', 7)):
            bad = deepcopy(rows)
            bad[row][key][index] ^= 1
            with self.assertRaises(ValueError):
                boundary.refill(bad, owners)
        with self.assertRaises(ValueError):
            boundary.refill(rows[1:], owners)
