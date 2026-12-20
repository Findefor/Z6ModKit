"""Public synthetic controls; no private guest reports or firmware."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_nikon_w1_order as w1


def pair():
    timeline, frames, residences = [], [], []
    for i in range(81):
        ns = 100 + i * 10
        sample = i + 1
        slot = w1.SLOTS[i % 6]
        group = i // 3
        dev = group * 3 + w1.RANK[i % 3]
        addresses = ["%x" % (sample << 24), "%x" % ((sample << 24) + 0x1ffe00)]
        position = dict(slot=slot, group=group, enqueue=dev, pair=addresses, dev=dev, writer=i,
                        program_ns=[ns - 5, ns - 4], last_overlap_ns=ns - 1, age_ns=1,
                        next_overlap_ns=None, scoped_fe=None, state="w1")
        positions = [position if j == slot else {"slot": j} for j in w1.SLOTS]
        is_idr = i % 15 == 0
        frames.append(dict(ns=ns, sample=sample, published=True, potential_slot=slot,
                           positions=positions, kind="IDR" if is_idr else "P_SKIP",
                           actual_slot=slot if is_idr else None, latest_w1_dev=dev,
                           diagnostic_binding="equal_w1", diagnostic_sha256="b" * 64,
                           target=dict(result="target_wrote", ns=ns-1)))
        timeline.append(dict(sample=sample, sync_ns=ns, pts_30000=i * 1001, presented=i != 0,
                             stock="b" * 64, diagnostic="b" * 64, slot=slot, latest_w1_dev=dev,
                             binding="equal_w1", dev=dev, age_ns=1, scoped_fe=None))
        residences.extend([
            dict(group=group, slot=slot, start_ns=ns-4, until_ns=ns-1, pair=addresses,
                 writer=None, dev=None, next_overlap_ns=ns-1, end="overwritten", actual_samples=[]),
            dict(group=group, slot=slot, start_ns=ns-1, until_ns=ns+1, pair=addresses,
                 writer=i, dev=dev, next_overlap_ns=None, end="reprogrammed",
                 actual_samples=[sample] if is_idr else []),
        ])
    identity = dict(build="C1.70", schedule="after_wide", guest="a" * 64)
    report = dict(identity, timeline=timeline, decoded=81, diagnostic_media=dict(samples=81),
                  stock_media=dict(coded=81, status="FAIL"), unpublished_tail=0,
                  readiness={"dev": {"current": 81, "older": 0}},
                  diagnostic=dict(dev_reversals=27, unknown=0))
    ledger = dict(identity, frames=frames, residences=residences, ending_ns=911,
                  stats=dict(samples=81, syncs=81, actual=6, skip=75, target={"target_wrote": 81}))
    return report, ledger


class TestW1Order(unittest.TestCase):
    def test_rotation_labels_and_zero_retained(self):
        report, ledger = pair()
        result = w1.summarize(report, ledger)
        self.assertEqual(result["reversals_without_retained"], 27)
        self.assertEqual(result["stock_status"], "FAIL")
        within, _, across = (result["edges"][label] for label in w1.EDGE_KINDS)
        self.assertEqual((within["bound"], within["reversals"]), (27, 27))
        self.assertEqual((across["bank_switch"], across["reversals"]), (26, 0))
        self.assertEqual(within["either_written_after_program_reversals"], 27)
        self.assertEqual(within["either_replaced_prior_writer_reversals"], 0)

    def test_missing_and_unbound_rows_are_not_bridged(self):
        rows, _ = w1.matching_rows(*pair())
        rows[1]["dev"] = None
        self.assertEqual(w1.transitions(rows[:3])[w1.EDGE_KINDS[0]]["bound"], 0)
        self.assertEqual(sum(c["adjacent"] for c in w1.transitions([rows[0], rows[2]]).values()), 0)

    def test_join_controls(self):
        report, ledger = pair()
        cases = [
            ("foreign guest", lambda r, l: l.update(guest="c" * 64)),
            ("coverage", lambda r, l: (r["timeline"].pop(), l["frames"].pop())),
            ("sync mismatch", lambda r, l: l["frames"][1].update(ns=111)),
            ("sync mismatch", lambda r, l: l["frames"][1].update(sample=1)),
            ("publication mismatch", lambda r, l: l["frames"][-1].update(published=False)),
            ("W1/DI identity mismatch", lambda r, l: r["timeline"][1].update(diagnostic="c" * 64)),
            ("native read mismatch", lambda r, l: l["frames"][1].update(actual_slot=4)),
            ("residence W1 conflict", lambda r, l: l["residences"][1].update(writer=2)),
            ("missing terminal", lambda r, l: l.update(ending_ns=900)),
        ]
        for error, mutate in cases:
            with self.subTest(error=error):
                r, l = deepcopy((report, ledger))
                mutate(r, l)
                with self.assertRaisesRegex(ValueError, error):
                    w1.summarize(r, l)

    def test_residence_native_read_controls(self):
        def remove_reads(ledger):
            for segment in ledger["residences"]:
                segment["actual_samples"].clear()

        def move_read(ledger):
            ledger["residences"][1]["actual_samples"].remove(1)
            ledger["residences"][0]["actual_samples"].append(1)

        report, ledger = pair()
        cases = [
            ("active residence native read mismatch", remove_reads),
            ("active residence native read mismatch", move_read),
            ("active residence native read mismatch",
             lambda l: l["residences"][3]["actual_samples"].append(2)),
            ("residence native read coverage mismatch",
             lambda l: l["residences"][0]["actual_samples"].append(1)),
            ("residence native read coverage mismatch",
             lambda l: l["residences"][1]["actual_samples"].append(1)),
        ]
        for error, mutate in cases:
            with self.subTest(error=error, mutate=mutate.__name__):
                changed = deepcopy(ledger)
                mutate(changed)
                with self.assertRaisesRegex(ValueError, error):
                    w1.summarize(report, changed)

    def test_interrupted_json_fails_without_result(self):
        report, ledger = pair()
        with tempfile.TemporaryDirectory() as tmp:
            left, right = Path(tmp) / "frame.json", Path(tmp) / "input.json"
            left.write_text(json.dumps(report))
            right.write_text(json.dumps(ledger)[:-40])
            result = subprocess.run([sys.executable, w1.__file__, "--pair", left, right],
                                    capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("FAIL:", result.stderr)


if __name__ == "__main__":
    unittest.main()
