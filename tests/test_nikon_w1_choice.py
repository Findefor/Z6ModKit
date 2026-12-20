"""Public controls for fixed-clock W1 slot choice; no guest artifacts required."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_nikon_w1_order import pair
import check_nikon_w1_choice as choice


class TestW1Choice(unittest.TestCase):
    def test_fixed_sync_does_not_borrow_future_writes(self):
        report, ledger, guest = pair()
        result = choice.summarize(report, ledger, guest)
        left = result["policies"]["observed_312"]
        right = result["policies"]["fixed_sync_123"]
        self.assertEqual((left["reversals"], right["reversals"]), (27, 0))
        self.assertEqual((left["bound"], right["bound"]), (80, 0))
        self.assertEqual((left["full_pairs"], right["full_pairs"]), (81, 27))
        self.assertEqual((right["unbound_positions"], right["stock_p_skip"]), (54, 75))
        self.assertEqual(result["readiness"]["no_observed_w1"], 27)
        first = result["triples"][0]
        for policy in choice.RANKS:
            self.assertEqual([r["ns"] for r in first[policy]["selections"]], [100, 200, 300])
        self.assertEqual([r["dev"] for r in first["fixed_sync_123"]["selections"]], [None, None, 3])
        self.assertEqual(result["policies"]["fixed_sync_123"]["cross_triple_edges"], 26)

    def test_readiness_distinguishes_generation_and_plane_conflicts(self):
        _, ledger, _ = pair()
        left, right = ledger["frames"][:2]
        rank1_at_right = choice.position(right, 0, 1)
        rank3_at_right = choice.position(right, 0, 3)
        for tag, state, dev, overlap in (
            ("same_generation_ready", "w1", rank1_at_right["dev"], 90),
            ("different_complete_generation", "w1", 102, 80),
            ("partial_alias", "partial_alias", None, 80),
            ("unestablished", "w1", rank1_at_right["dev"], 90),
        ):
            with self.subTest(tag=tag):
                first, second = deepcopy((left, right))
                rank1_at_first = choice.position(first, 0, 1)
                rank1_at_first.update(state=state, dev=dev, last_overlap_ns=overlap)
                if state == "w1":
                    rank1_at_first["writer"] = rank1_at_right["writer"]
                second_rank1 = choice.position(second, 0, 1)
                if tag in {"same_generation_ready", "unestablished"}:
                    second_rank1["last_overlap_ns"] = overlap
                if tag == "unestablished":
                    second_rank1["pair"] = rank3_at_right["pair"]
                result = choice.ready_at_first(first, second, 0)
                self.assertEqual(result["readiness"], tag)
                self.assertEqual(result["both_pairs_complete_at_first"], state == "w1")
                self.assertTrue(result["rank3_unchanged_at_second"])
                choice.position(second, 0, 3)["last_overlap_ns"] += 1
                self.assertFalse(choice.ready_at_first(first, second, 0)["rank3_unchanged_at_second"])

    def test_unbound_and_missing_sync_do_not_form_generation_edges(self):
        base = dict(kind="P_SKIP", age_ns=1, latest_w1_dev=6, group=0)
        first = dict(base, sample=1, dev=6, state="w1")
        gap = dict(base, sample=2, dev=None, state="partial_alias")
        last = dict(base, sample=3, dev=1, state="w1")
        self.assertEqual(choice.metrics([first, gap, last])["unbound_edges"], 2)
        self.assertEqual(choice.metrics([first, gap, last])["reversals"], 0)
        self.assertEqual(choice.metrics([first, last])["adjacent"], 0)
        forward = dict(base, sample=4, dev=6, state="w1", group=1)
        metrics = choice.metrics([last, forward])
        self.assertEqual((metrics["cross_triple_bound"], metrics["forward_gap_edges"],
                          metrics["forward_ordinal_gap"]), (1, 1, 4))

    def test_provider_conflict_and_repeated_run_fail_closed(self):
        report, ledger, guest = pair()
        choice.position(ledger["frames"][0], 0, 1)["next_overlap_ns"] += 1
        with self.assertRaisesRegex(ValueError, "position W1 history mismatch"):
            choice.summarize(report, ledger, guest)
        result = choice.summarize(*pair())
        with self.assertRaisesRegex(ValueError, "repeated run"):
            choice.combine([result, result])

    def test_interrupted_json_fails_without_result(self):
        report, ledger, _ = pair()
        with tempfile.TemporaryDirectory() as tmp:
            left, right, capture = (Path(tmp) / name for name in ("frame.json", "input.json", "tap"))
            left.write_text(json.dumps(report))
            right.write_text(json.dumps(ledger)[:-40])
            proc = subprocess.run([sys.executable, "-B", choice.__file__, "--pair", left, right, capture],
                                  capture_output=True, text=True)
        self.assertEqual((proc.returncode, proc.stdout), (2, ""))
        self.assertIn("FAIL:", proc.stderr)


if __name__ == "__main__":
    unittest.main()
