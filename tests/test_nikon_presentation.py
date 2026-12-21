"""Public DI controls; no firmware or guest needed."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from test_nikon_w1_order import pair
import check_nikon_presentation as p


def fixture(sequence):
    return [dict(sample=i+1, rank=p.w1.RANK[i % 3], dev=x, latest=20,
                 sync_ns=10**9+i*1001*10**9//30000,
                 finish_ns=None if x is None else 10**9+i*1001*10**9//30000-50)
            for i, x in enumerate(sequence)]


class Presentation(unittest.TestCase):
    def test_fixed_di_and_common_clock(self):
        report, ledger, source = pair()
        before = deepcopy(report)
        result, rows = p.joined(report, ledger, source)
        self.assertEqual(report, before)
        self.assertEqual((result["linear"]["full"]["reversals"],
                          result["hypothetical_ctts"]["full"]["reversals"]), (27, 0))
        self.assertEqual((result["full_older"], result["full_younger"]), (27, 54))
        for i, (row, t) in enumerate(zip(rows, report["timeline"])):
            self.assertEqual((row["sample"], row["digest"], row["sync_ns"], row["finish_ns"]),
                             (i+1, t["diagnostic"], t["sync_ns"], t["sync_ns"]-t["age_ns"]))
            self.assertEqual(row["native_read"], i % 15 == 0)
        self.assertEqual([r["ticks_30000"][1] for r in rows[:3]], [2002, 0, 1001])

    def test_monotone_control_gets_worse(self):
        d, _ = p.measure(fixture(range(1, 7)))
        self.assertEqual(d["linear"]["reversals"], 0)
        self.assertEqual(d["hypothetical_ctts"]["reversals"], 2)
        self.assertAlmostEqual(d["shared_start_delay_ms"], 1001/30, places=5)
        self.assertGreater(d["hypothetical_ctts"]["full_age_ms"]["max"], d["linear"]["full_age_ms"]["max"])

    def test_no_bridge_or_start_reset(self):
        r = fixture([3, 1, 2, 5, None, 6, 3, 1, 2])
        r[-1]["sync_ns"] += 500000000
        d, _ = p.measure(r)
        self.assertEqual(d["full_triplets"], 2)
        self.assertGreater(d["shared_start_delay_ms"], 530)
        for axis in p.AXES:
            self.assertEqual(d[axis]["full"]["bound_edges"], 4)
            self.assertEqual(d[axis]["comparable"]["bound_edges"], 5)
        self.assertEqual(d["hypothetical_ctts"]["full"]["reversals"], 0)

    def test_empty_binding_and_incomplete_timing(self):
        d, _ = p.measure(fixture([None]*3))
        self.assertIsNone(d["linear"]["full_age_ms"]["max"])
        for rows in (fixture([2, 1]), fixture([1, 2, 3])*2):
            with self.assertRaises(ValueError):
                p.measure(rows)
        r = fixture([1, None, 3])
        r[1]["finish_ns"] = 100
        with self.assertRaises(ValueError):
            p.measure(r)

    def test_json_aggregation_and_document_agreement(self):
        rows = fixture([3, 1, 2, 5, None, 6, 3, 1, 2])
        result, _ = p.measure(rows)
        axes = json.loads(json.dumps({f"{b} {s}": result for b, s in p.w1.COUNTS}))
        totals = p.aggregate(axes)
        self.assertEqual(totals["full"], dict(bound_edges=16, linear=8, hypothetical_ctts=0))
        self.assertEqual(totals["within_triplets"], totals["full"])
        self.assertEqual(totals["between_triplets"]["bound_edges"], 0)
        self.assertEqual(totals["comparable"]["bound_edges"], 20)
        counts, clocks = p.summary_lines(totals)
        self.assertEqual(counts, "Intact DI groups: 8→0 reversals over 16 edges "
                         "(within triplets 8→0 /16; between intact triplets 0→0 /0); "
                         "comparable bound edges 12→4 /20.")
        self.assertIn("33.367 ms later", clocks)
        document = f"{counts}\n\n{clocks}"
        p.check_summary(document.replace("over 16", "over\n16"), totals)
        with self.assertRaisesRegex(ValueError, "missing computed"):
            p.check_summary(document.replace("8→0", "7→0", 1), totals)
        key = next(iter(axes))
        broken = deepcopy(axes)
        broken[key]["linear"]["full"]["bound_edges"] += 1
        with self.assertRaises(ValueError):
            p.aggregate(broken)
        axes.pop(key)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            p.aggregate(axes)

    def test_candidate_reversal_positions_are_sample_order_pairs(self):
        result, _ = p.measure(fixture([1, 3, 2, 3, 1, 2]))
        self.assertEqual(result["candidate_full_reversal_positions"], [
            dict(samples=[2, 3], ranks=[1, 2], crosses_triplets=False, generation_drop=1),
            dict(samples=[3, 1], ranks=[2, 3], crosses_triplets=False, generation_drop=1),
        ])
        result, _ = p.measure(fixture([6, 4, 5, 3, 1, 2]))
        self.assertEqual(result["candidate_full_reversal_positions"], [
            dict(samples=[1, 5], ranks=[3, 1], crosses_triplets=True, generation_drop=5),
        ])

    def test_input_set_and_clock(self):
        self.assertEqual(len(p.pins()), 4)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            p.replay([])
        with tempfile.TemporaryDirectory() as root:
            data = Path(root) / "edited"
            data.write_text('{"build":"C1.70","schedule":"after_wide"}')
            with self.assertRaisesRegex(ValueError, "unpinned"):
                p.replay([(data, data, None)])
        r, l, guest = pair()
        r["timeline"][5]["age_ns"] += 1
        with self.assertRaises(ValueError):
            p.joined(r, l, guest)
