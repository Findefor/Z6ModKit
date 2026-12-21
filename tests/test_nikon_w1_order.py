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


def pair(*, partial=False, retained_control=False):
    timeline, banks, writes, reads, nals = [], [], [], {}, []
    age = 2 if retained_control else 1
    for group in range(29):
        bank = []
        for j, rank in enumerate(w1.RANK):
            i = group * 3 + j
            y = (i + 1) << 24
            first = (40 if group == 0 else (60 if group == 1 else 300 * (group - 1) + 10)) + j * 2
            bank.append(dict(group=group, slot=w1.SLOTS[i % 6], enqueue=group * 3 + rank,
                             pair=(f"{y:x}", f"{y + 0x1ffe00:x}"), program_ns=[first, first + 1],
                             bank_ack_ns=None))
        banks.append(bank)
    if partial:
        # Touch only the end of C; this must not become a complete generation.
        y = 0x1000000 + 0x1ffe00 + 1036800 - 128
        writes.append(dict(time=80, develop=100, pair=[f"{y:x}", f"{y + 0x1ffe00:x}"]))
    for i in range(81):
        ns = 100 + i * 100
        sample = i + 1
        entry = banks[i // 3][i % 3]
        dev = entry["enqueue"]
        writes.append(dict(time=ns - age, develop=dev, pair=entry["pair"],
                           raw_candidate=dev, status="synthetic"))
        nals.append((ns, None))
        if i % 15 == 0:
            reads[i] = dict(time=ns, slot=entry["slot"], writer=len(writes) - 1, pair=entry["pair"],
                            programmed=[(t, int(a, 16)) for t, a in zip(entry["program_ns"], entry["pair"])])
        timeline.append(dict(sample=sample, sync_ns=ns, pts_30000=i * 1001, presented=i != 0,
                             stock="b" * 64, diagnostic="b" * 64, slot=entry["slot"], latest_w1_dev=dev,
                             binding="equal_w1", dev=dev, age_ns=age, scoped_fe=None))
    ending = 8210
    frames = w1.inputs.reconstruct(banks, writes, reads, nals)
    for frame in frames:
        retained = retained_control and frame["sample"] == 28
        target_ns = frame["ns"] - (1 if retained else age)
        frame.update(published=True, diagnostic_binding="equal_w1", diagnostic_sha256="b" * 64,
                     target=dict(result="retained" if retained else "target_wrote", ns=target_ns,
                                 turn=frame["sample"], row=(frame["sample"] - 1) % 8,
                                 w8="80000001" if retained else "91000000", programmed=target_ns - 1))
    residences = w1.inputs.lifetime(banks, ending, writes, reads)
    identity = dict(build="C1.70", schedule="after_wide", guest="a" * 64)
    report = dict(identity, timeline=timeline, decoded=81, diagnostic_media=dict(samples=81),
                  stock_media=dict(coded=81, status="FAIL"), unpublished_tail=0,
                  readiness={"dev": {"current": 81, "older": 0}},
                  diagnostic=dict(dev_reversals=27, unknown=0))
    targets = {"target_wrote": 80, "retained": 1} if retained_control else {"target_wrote": 81}
    ledger = dict(identity, frames=frames, residences=residences, ending_ns=ending,
                  last_programs=banks[-2:],
                  stats=dict(samples=81, syncs=81, actual=6, skip=75, target=targets))
    # Round-trip the reports, as the real CLI does.
    return json.loads(json.dumps(report)), json.loads(json.dumps(ledger)), (banks, ending, writes, reads, frames)


class TestW1Order(unittest.TestCase):
    def test_rotation_labels_and_zero_retained(self):
        report, ledger, guest = pair()
        result = w1.summarize(report, ledger, guest)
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
        report, ledger, guest = pair()
        cases = [
            ("foreign guest", lambda r, l: l.update(guest="c" * 64)),
            ("coverage", lambda r, l: (r["timeline"].pop(), l["frames"].pop())),
            ("sync mismatch", lambda r, l: l["frames"][1].update(ns=111)),
            ("sync mismatch", lambda r, l: l["frames"][1].update(sample=1)),
            ("publication mismatch", lambda r, l: l["frames"][-1].update(published=False)),
            ("W1/DI identity mismatch", lambda r, l: r["timeline"][1].update(diagnostic="c" * 64)),
            ("native read mismatch", lambda r, l: l["frames"][1].update(actual_slot=4)),
            ("residence W1 conflict", lambda r, l: l["residences"][1].update(writer=2)),
            ("terminal boundary", lambda r, l: l.update(ending_ns=900)),
        ]
        for error, mutate in cases:
            with self.subTest(error=error):
                r, l = deepcopy((report, ledger))
                mutate(r, l)
                with self.assertRaisesRegex(ValueError, error):
                    w1.summarize(r, l, guest)

    def test_residence_native_read_controls(self):
        def remove_reads(ledger):
            for segment in ledger["residences"]:
                segment["actual_samples"].clear()

        def move_read(ledger):
            ledger["residences"][1]["actual_samples"].remove(1)
            ledger["residences"][0]["actual_samples"].append(1)

        report, ledger, guest = pair()
        cases = [
            ("residence native read history mismatch", remove_reads),
            ("residence native read history mismatch", move_read),
            ("residence native read history mismatch",
             lambda l: l["residences"][3]["actual_samples"].append(2)),
            ("residence native read history mismatch",
             lambda l: l["residences"][0]["actual_samples"].append(1)),
            ("residence native read history mismatch",
             lambda l: l["residences"][1]["actual_samples"].append(1)),
        ]
        for error, mutate in cases:
            with self.subTest(error=error, mutate=mutate.__name__):
                changed = deepcopy(ledger)
                mutate(changed)
                with self.assertRaisesRegex(ValueError, error):
                    w1.summarize(report, changed, guest)

    def test_retained_target_swap_keeps_counts_but_conflicts_with_guest(self):
        report, ledger, guest = pair(retained_control=True)
        self.assertEqual(w1.summarize(report, ledger, guest)["retained"], 1)
        first, later = ledger["frames"][0], ledger["frames"][27]
        first["target"].update(result="retained", ns=first["ns"] - 1)
        later["target"].update(result="target_wrote", ns=later["ns"] - 2)
        self.assertEqual(later["positions"][3]["last_overlap_ns"], later["target"]["ns"])
        self.assertEqual(ledger["stats"]["target"], {"target_wrote": 80, "retained": 1})
        with self.assertRaisesRegex(ValueError, "target history mismatch at 1"):
            w1.summarize(report, ledger, guest)

    def test_target_provenance_fields_must_match_guest(self):
        report, ledger, guest = pair()
        ledger["frames"][0]["target"]["row"] = 2
        with self.assertRaisesRegex(ValueError, "target history mismatch at 1"):
            w1.summarize(report, ledger, guest)

    def test_partial_overlap_and_all_residence_boundaries(self):
        report, ledger, guest = pair(partial=True)
        first, partial, first_bound = ledger["residences"][:3]
        self.assertEqual((first["until_ns"], partial["start_ns"], partial["until_ns"]), (80, 80, 99))
        self.assertEqual((partial["writer"], partial["dev"], partial["next_overlap_ns"]), (None, None, 99))
        self.assertIsNotNone(first_bound["writer"])
        self.assertEqual(w1.summarize(report, ledger, guest)["status"], "PASS")
        cases = [
            ("invented writer", "W1 conflict", lambda r: r[0].update(writer=123456)),
            ("invented pair", "W1 conflict", lambda r: r[1].update(writer=0, dev=100)),
            ("writer out of range", "W1 conflict", lambda r: r[2].update(writer=123456, dev=3)),
            ("fake generation", "W1 conflict", lambda r: r[2].update(dev=4)),
            ("program gap", "boundary", lambda r: r[0].update(until_ns=79)),
            ("false next overlap", "W1 conflict", lambda r: r[0].update(next_overlap_ns=81)),
            ("missing partial split", "missing residence boundary",
             lambda r: r.pop(1)),
            ("extra residence", "unexpected or repeated", lambda r: r.append(dict(r[-1]))),
            ("retimed terminal", "boundary", lambda r: r[-1].update(until_ns=8209)),
            ("fake terminal cause", "boundary", lambda r: r[-1].update(end="reprogrammed")),
            ("wrong future Y/C", "boundary", lambda r: r[-1].update(pair=r[0]["pair"])),
            ("missing future program", "missing residence boundary", lambda r: r.pop()),
        ]
        for label, error, mutate in cases:
            with self.subTest(label=label):
                changed = deepcopy(ledger)
                mutate(changed["residences"])
                with self.assertRaisesRegex(ValueError, error):
                    w1.summarize(report, changed, guest)

    def test_nonselected_position_conflicts_with_history(self):
        report, ledger, guest = pair()
        ledger["frames"][0]["positions"][1]["next_overlap_ns"] += 1
        with self.assertRaisesRegex(ValueError, "position W1 history mismatch"):
            w1.summarize(report, ledger, guest)

    def test_foreign_or_interrupted_guest_fails_without_result(self):
        report, ledger, _ = pair()
        with tempfile.TemporaryDirectory() as tmp:
            left, right, capture = (Path(tmp) / name for name in ("frame.json", "input.json", "tap"))
            right.write_text(json.dumps(ledger))
            log = capture.with_suffix(".log")
            log.write_text("partial TP event")
            for expected, guest in (("foreign guest log", report["guest"]),
                                    ("fixture.json", w1.sha256(log.read_bytes()).hexdigest())):
                report["guest"] = guest
                left.write_text(json.dumps(report))
                result = subprocess.run([sys.executable, "-B", w1.__file__, "--pair", left, right, capture],
                                        capture_output=True, text=True)
                self.assertEqual((result.returncode, result.stdout), (2, ""))
                self.assertIn(expected, result.stderr)

    def test_interrupted_json_fails_without_result(self):
        report, ledger, guest = pair()
        with tempfile.TemporaryDirectory() as tmp:
            left, right = Path(tmp) / "frame.json", Path(tmp) / "input.json"
            left.write_text(json.dumps(report))
            right.write_text(json.dumps(ledger)[:-40])
            result = subprocess.run([sys.executable, w1.__file__, "--pair", left, right, Path(tmp) / "tap"],
                                    capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("FAIL:", result.stderr)


if __name__ == "__main__":
    unittest.main()
