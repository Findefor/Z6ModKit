"""Small timer and adjacent-cell controls without camera or QEMU inputs."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_nikon_mask_grid as mask_grid
from run_nikon_hold_origin import time_push
from run_nikon_stage_grid import MICRO


def cell(arm):
    micro, due, target, plan = mask_grid.arm_plan(arm)
    unit = "us" if micro else "ms"
    scale = 1000 if micro else 1_000_000
    timer_grid = {"arm": arm, f"slots_{unit}": [n // scale for n, _ in plan],
                  f"deadline_{unit}": due, "icount": "shift=3,sleep=off", "quantum": None, "watch": "1"}
    first = plan[0][0]
    waits_lines = [f"GA 21 {first} {int(first != target)}", "GK unchanged",
                   f"GF {first} {first} {int(first != target)}"]
    mask_lines = waits_lines[:2] + ["MK same pre-callback observation"] + waits_lines[2:]
    base = dict(binary="waits", master="master", timer_grid=timer_grid,
                timed_exmcu=[[target, [67, 4, 3], mask_grid.phase.origin.PUSH_SHA]])
    report = dict(arm=arm, status="PASS", build="C1.70", due_ns=target,
                  waits=dict(log="waits " + arm, inputs=base),
                  mask=dict(log="mask " + arm, inputs=dict(base, binary="mask"),
                            mask=dict(first_mask="COMBINED"), states=[],
                            media=dict(close="FAIL", movie="BLOCKED", pcm="BLOCKED")))
    return report, (waits_lines, mask_lines)


class MaskGridTest(unittest.TestCase):
    def test_micro_push_does_not_move_the_other_packets(self):
        with tempfile.TemporaryDirectory() as root:
            block = Path(root)/'push'
            data = bytearray(256)
            data[0], data[1], data[8] = 9, 2, 3
            data[-1] = 255-sum(data)
            block.write_bytes(data)
            spec = f'{block}@11.6+2'
            baseline = time_push(spec, 31600)[1]
            for us in MICRO:
                tokens, actual = time_push(spec, deadline_us=us, timers=MICRO)
                expected = [([us*1000]+r[1:] if r[0] == 31600000000 else r) for r in baseline]
                self.assertEqual(expected, actual)
                self.assertEqual(tokens.count("grid-empty@"), 4)
                for t in MICRO:
                    name = str(block) if t == us else 'grid-empty'
                    self.assertIn(f'{name}@{t//1000000}.{t%1000000:06}', tokens.split(';'))
            for kw in ({}, dict(deadline_ms=31801, deadline_us=MICRO[0]),
                       dict(deadline_us=31801000.0), dict(deadline_us=31801001)):
                with self.assertRaises(ValueError):
                    time_push(spec, timers=MICRO, **kw)

    def test_micro_arm_and_noop_slots_are_exact(self):
        report, _ = cell("U31801025")
        manifest = report["mask"]["inputs"]["timer_grid"]
        self.assertEqual(mask_grid.arm_plan("U31801025", manifest), (
            True, 31801025, 31801025000,
            [(31801000000, 1), (31801025000, 0), (31801050000, 1),
             (31801075000, 1), (31802000000, 1)]))
        with self.assertRaisesRegex(ValueError, "wrong STOP grid manifest"):
            mask_grid.arm_plan("U31801025", dict(manifest, deadline_us=31801000))
        with self.assertRaisesRegex(ValueError, "wrong STOP grid manifest"):
            mask_grid.arm_plan("U31801025", dict(manifest, slots_us=[31801000, 31802000]))

    def test_adjacent_ga_diff_and_callback_are_not_prefix(self):
        a, b = cell("U31801000"), cell("U31801025")
        result = mask_grid.compare_adjacent(a, b)
        self.assertEqual((result["status"], result["until_ns"]), ("PASS", 31801000000))
        b[0]["status"] = "UNKNOWN"
        self.assertEqual(mask_grid.compare_adjacent(a, b)["status"], "UNKNOWN")
        self.assertEqual(result["prefixes"]["waits"]["lines"], 1)
        self.assertEqual(result["prefixes"]["mask"]["lines"], 2)
        self.assertEqual([c["first_mask"] for c in result["cells"]], ["COMBINED"] * 2)

    def test_adjacent_mask_drift_cannot_be_projected_away(self):
        a, b = cell("U31801000"), cell("U31801025")
        b[1][1][2] = "MK different pre-callback observation"
        with self.assertRaisesRegex(ValueError, "mask drift before timer"):
            mask_grid.compare_adjacent(a, b)

    def test_no_crossed_grids_skipped_arms_or_input_substitution(self):
        a = cell("U31801000")
        for arm in ("W31801", "U31801050"):
            with self.subTest(arm=arm), self.assertRaisesRegex(ValueError, "not adjacent"):
                mask_grid.compare_adjacent(a, cell(arm))
        b = cell("U31801025")
        b[0]["mask"]["inputs"]["master"] = "different master"
        with self.assertRaisesRegex(ValueError, "changed a non-timer input"):
            mask_grid.compare_adjacent(a, b)


if __name__ == "__main__":
    unittest.main()
