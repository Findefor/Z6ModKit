"""Public controls for phase, literal adjacency and interruption."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_nikon_w1_cycle as cycle


def rows(devs):
    return [dict(sample=i, dev=dev) for i, dev in enumerate(devs, 1)]


class W1Cycle(unittest.TestCase):
    def test_literal_ticks_and_full_groups(self):
        result = list(cycle.edges(rows([1, 2, 3, 4, None, 6, 7, 8, 9])))
        self.assertEqual([(t, a["sample"], b["sample"]) for t, a, b, _, _ in result],
                         [(1, 2, 3), (2, 3, 1), (3, 1, 5), (4, 5, 6),
                          (5, 6, 4), (6, 4, 8), (7, 8, 9), (8, 9, 7)])
        self.assertEqual([t for t, _, _, bound, _ in result if bound], [1, 2, 5, 6, 7, 8])
        self.assertEqual([t for t, _, _, _, full in result if full], [1, 2, 7, 8])

    def test_phase_not_adjusted_to_other_seven_drop(self):
        from test_nikon_w1_order import pair
        import check_nikon_presentation as presentation

        report, ledger, guest = pair()
        _, samples = presentation.joined(report, ledger, guest)
        # 2→3 rolls at phase 1; 3→1 does not roll at phase 2.
        samples = deepcopy(samples[:3])
        for r, dev in zip(samples, (10, 9, 2)):
            r["dev"] = dev
        with patch.object(cycle, "rollback", return_value={"phase": 1}) as detail:
            result = cycle.score(samples, ledger, guest[2])
        self.assertEqual(result["fixed_prediction"], dict(hits=0, positive_misses=1, rolls_outside_phase=1))
        self.assertEqual(result["phase"]["1"]["drop_histogram"], {"7": 1})
        self.assertEqual(detail.call_count, 1)

    def test_footprint_and_programmed_writer_are_separate(self):
        pair = ("10000000", "10200000")
        frame = {"latest_w1_dev": 5}
        earlier = {"ns": 20, "latest_w1_dev": 4}
        endpoint = dict(pair=pair, writer=0, group=0, slot=0, dev=4, last_overlap_ns=10)
        before = dict(time=10, pair=pair, develop=4, raw_candidate=None, status="test")
        residence = dict(group=0, slot=0, writer=0, start_ns=15, until_ns=25)
        for active in ([], [residence]):
            with self.subTest(residences=len(active)):
                result = cycle.describe_readiness(
                    frame, endpoint, earlier, active, [before], {pair: ([10], [0])})
                self.assertEqual(result["footprint"], "exact")
                self.assertEqual(result["same_programmed_writer"], bool(active))

        alias = dict(before, time=16, pair=("10000001", pair[1]))
        result = cycle.describe_readiness(
            frame, endpoint, earlier, [], [before, alias], {pair: ([10, 16], [0, 1])})
        self.assertEqual(result["footprint"], "partial_alias")
        self.assertFalse(result["same_programmed_writer"])

    def test_interrupted_rows_no_report(self):
        with TemporaryDirectory() as root:
            partial = Path(root) / "rows.json"
            partial.write_text('{"C1.62 simultaneous": [')
            err, out = io.StringIO(), io.StringIO()
            args = ["cycle", "--pair", "frame", "input", "guest",
                    "--rows", str(partial), "--reference", "reference"]
            with patch("sys.argv", args), redirect_stderr(err), redirect_stdout(out):
                with self.assertRaises(SystemExit) as failure:
                    cycle.main()
            self.assertEqual(failure.exception.code, 2)
            self.assertIn("Expecting value", err.getvalue())
            self.assertFalse(out.getvalue())

    def test_incomplete_or_duplicate_coded_prefix_fails(self):
        broken = rows([1, 2, 3])
        broken[1]["sample"] = 1
        for data in ([], rows([1, 2]), broken):
            with self.assertRaisesRegex(ValueError, "coded prefix"):
                list(cycle.edges(data))
