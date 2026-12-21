"""Join existing #85/#83 reports and measure W1 reversals without running a guest."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sys


SLOTS = (0, 4, 8, 32, 36, 40)
RANK = (3, 1, 2)
LEVER = {"after_wide": 20, "simultaneous": 22}
COUNTS = {
    ("C1.70", "after_wide"): (81, 81),
    ("C1.70", "simultaneous"): (78, 78),
    ("C1.62", "after_wide"): (81, 81),
    ("C1.62", "simultaneous"): (78, 80),
}
TARGETS = {"target_wrote", "retained", "no_prior_pair"}
EDGE_KINDS = ("1→2/rank3→1", "2→3/rank1→2", "3→1/rank2→3")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def integer(value, minimum=0):
    return type(value) is int and value >= minimum


def digest(value):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def plane_pair(value):
    return (isinstance(value, list) and len(value) == 2
            and all(isinstance(word, str) and re.fullmatch(r"[a-f0-9]{1,8}", word) for word in value)
            and int(value[1], 16) - int(value[0], 16) == 0x1ffe00)


def records(path):
    data = path.read_bytes()
    return json.loads(data), sha256(data).hexdigest()


def residence_index(ledger):
    by_slot = defaultdict(list)
    for row in ledger["residences"]:
        by_slot[row["group"], row["slot"]].append(row)
    for segments in by_slot.values():
        require(all(integer(s["start_ns"]) and integer(s["until_ns"], s["start_ns"] + 1)
                    for s in segments), "invalid residence interval")
        require(all(a["until_ns"] == b["start_ns"] and a["end"] == "overwritten"
                    for a, b in zip(segments, segments[1:])), "broken residence continuity")
        require(segments[-1]["end"] in {"reprogrammed", "end_bound"}, "truncated residence")
    return by_slot


def select_residence(segments, position, frame):
    at = frame["ns"]
    begin = position["program_ns"][1]
    require(segments and segments[0]["start_ns"] == begin < at, "missing or late residence")
    require(all(s["pair"] == position["pair"] for s in segments), "residence pair conflict")
    active = [i for i, s in enumerate(segments) if s["start_ns"] < at < s["until_ns"]]
    require(len(active) == 1, "sync outside unique residence")
    i = active[0]
    segment = segments[i]
    require((segment["writer"], segment["dev"], segment["next_overlap_ns"])
            == (position["writer"], position.get("dev"), position["next_overlap_ns"]),
            "residence W1 conflict")
    overlap = position["next_overlap_ns"]
    require(overlap is None or integer(overlap, at + 1), "invalid next-overlap clock")
    if i:
        require(segment["start_ns"] == position.get("last_overlap_ns"), "overwrite clock conflict")
    return segment, i > 0, i > 0 and segments[i - 1]["writer"] is not None


def matching_rows(report, ledger):
    """Fail closed: exactly one row in both parents for every expected sync."""
    key = report["build"], report["schedule"]
    require(key in COUNTS and key == (ledger["build"], ledger["schedule"]), "wrong build/schedule")
    require(digest(report["guest"]) and report["guest"] == ledger["guest"], "foreign guest")
    coded, total = COUNTS[key]
    timeline, frames = report["timeline"], ledger["frames"]
    stats = ledger["stats"]
    require(len(timeline) == len(frames) == stats["syncs"] == report["decoded"]
            == report["diagnostic_media"]["samples"] == total
            and stats["samples"] == report["stock_media"]["coded"] == coded
            and report["unpublished_tail"] == total - coded, "incomplete sync/publication coverage")
    by_slot = residence_index(ledger)
    residence_reads = []
    for segment in ledger["residences"]:
        reads = segment["actual_samples"]
        require(isinstance(reads, list) and all(integer(sample, 1) for sample in reads),
                "invalid residence native read list")
        residence_reads.extend(reads)
    joined = []
    previous_ns = 0
    for i, (row, frame) in enumerate(zip(timeline, frames)):
        sample = i + 1
        ns = frame["ns"]
        published = i < coded
        slot = SLOTS[i % 6]
        require(integer(ns, previous_ns + 1) and frame["sample"] == row["sample"] == sample
                and row["sync_ns"] == ns and row["pts_30000"] == i * 1001, f"sync mismatch at {sample}")
        previous_ns = ns
        require(frame["published"] is published and (row["stock"] is not None) == published
                and (not published or (digest(row["stock"]) and row["presented"] is (i != 0))),
                f"publication mismatch at {sample}")
        require([p["slot"] for p in frame["positions"]] == list(SLOTS), f"missing positions at {sample}")
        position = frame["positions"][i % 6]
        group = i // 3
        rank = RANK[i % 3]
        require(frame["potential_slot"] == row["slot"] == slot and position["group"] == group
                and position["enqueue"] == group * 3 + rank, f"rotation mismatch at {sample}")
        require(plane_pair(position["pair"]), f"invalid plane pair at {sample}")
        require(frame["kind"] == ("IDR" if i % 15 == 0 else "P_SKIP")
                and frame["actual_slot"] == (slot if i % 15 == 0 else None),
                f"native read mismatch at {sample}")
        latest = frame["latest_w1_dev"]
        binding = frame["diagnostic_binding"]
        dev = row["dev"]
        require(integer(latest, 1) and latest == row["latest_w1_dev"]
                and digest(row["diagnostic"]) and row["diagnostic"] == frame["diagnostic_sha256"]
                and row["binding"] == binding, f"W1/DI identity mismatch at {sample}")
        native_read = frame["actual_slot"] is not None
        if native_read:
            require(binding == "equal_w1" and (not published or row["stock"] == row["diagnostic"]),
                    f"native IDR binding mismatch at {sample}")
        target = frame["target"]
        outcome = target["result"]
        require(outcome in TARGETS and integer(target["ns"], 1) and target["ns"] < ns,
                f"invalid target observation at {sample}")
        if binding == "equal_w1":
            require(integer(dev, 1) and dev == position["dev"] <= latest
                    and integer(position["writer"]) and position["state"] == "w1"
                    and row["scoped_fe"] == position["scoped_fe"]
                    and row["age_ns"] == position["age_ns"] == ns - position["last_overlap_ns"] > 0,
                    f"bound W1 mismatch at {sample}")
            expected_clock = (position["last_overlap_ns"] == target["ns"] if outcome == "target_wrote"
                              else position["last_overlap_ns"] < target["ns"] and outcome == "retained")
            require(expected_clock, f"retained/target-write mismatch at {sample}")
            freshness = "latest" if dev == latest else "older"
        else:
            require(binding == "unbound_blank" and position["state"] == "no_observed_w1"
                    and position["writer"] is None and dev is None and row["age_ns"] is None
                    and row["scoped_fe"] is None and outcome == "no_prior_pair",
                    f"invalid unbound state at {sample}")
            freshness = "unbound"
        program = position["program_ns"]
        require(len(program) == 2 and integer(program[0], 1) and integer(program[1], program[0] + 1)
                and program[1] < ns, f"invalid pair program clock at {sample}")
        segment, after_program, replaced = select_residence(by_slot[group, slot], position, frame)
        require((sample in segment["actual_samples"]) == native_read,
                f"active residence native read mismatch at {sample}")
        joined.append(dict(sample=sample, ns=ns, dev=dev, latest=latest, freshness=freshness,
                           target=outcome, bank=group % 2, position=i % 3 + 1, rank=rank,
                           pair=position["pair"], next_overlap_ns=position["next_overlap_ns"],
                           after_program=after_program, replaced=replaced, residence_end=segment["end"],
                           native_read=native_read))
    require(integer(ledger["ending_ns"], previous_ns + 1), "missing terminal boundary")
    native_samples = [r["sample"] for r in joined if r["native_read"]]
    require(sorted(residence_reads) == native_samples, "residence native read coverage mismatch")
    require(len(native_samples) == stats["actual"]
            and total - stats["actual"] == stats["skip"]
            and Counter(r["target"] for r in joined) == stats["target"], "ledger summary mismatch")
    return joined, coded


def transitions(rows):
    """Count only literal adjacent syncs. Never bridge an unbound row or gap."""
    groups = {name: Counter() for name in EDGE_KINDS}
    for left, right in zip(rows, rows[1:]):
        if right["sample"] != left["sample"] + 1:
            continue
        counts = groups[EDGE_KINDS[left["position"] - 1]]
        counts["adjacent"] += 1
        bound = left["dev"] is not None and right["dev"] is not None
        backward = bound and right["dev"] < left["dev"]
        counts["bound"] += bound
        counts["reversals"] += backward
        next_overlap = left["next_overlap_ns"]
        dimensions = {
            "bank_switch": left["bank"] != right["bank"],
            "touch_retained": "retained" in (left["target"], right["target"]),
            "either_written_after_program": left["after_program"] or right["after_program"],
            "either_replaced_prior_writer": left["replaced"] or right["replaced"],
            "source_residence_ends_overwritten": left["residence_end"] == "overwritten",
            "source_overlap_between_syncs": next_overlap is not None and left["ns"] < next_overlap < right["ns"],
            "same_selected_pair": left["pair"] == right["pair"],
        }
        for label, applies in dimensions.items():
            counts[label] += applies
            counts[label + "_bound"] += applies and bound
            counts[label + "_reversals"] += applies and backward
    return groups


def summarize(report, ledger):
    rows, coded = matching_rows(report, ledger)
    prefix = rows[:coded]
    edges = transitions(prefix)
    freshness = Counter(r["freshness"] for r in prefix)
    reversals = sum(c["reversals"] for c in edges.values())
    require(reversals == report["diagnostic"]["dev_reversals"]
            and freshness["unbound"] == report["diagnostic"]["unknown"]
            and freshness["latest"] == report["readiness"]["dev"]["current"]
            and freshness["older"] == report["readiness"]["dev"]["older"], "#85 summary mismatch")
    return dict(status="PASS", build=report["build"], lever=LEVER[report["schedule"]], guest=report["guest"],
                coded=coded, freshness={k: freshness[k] for k in ("latest", "older", "unbound")},
                native_reads=sum(row["native_read"] for row in prefix), stock_status=report["stock_media"]["status"],
                retained=sum(row["target"] == "retained" for row in prefix),
                edges=edges, reversals=reversals,
                reversals_without_retained=reversals - sum(c["touch_retained_reversals"] for c in edges.values()),
                unpublished=[{k: row[k] for k in ("sample", "ns", "dev", "latest", "freshness", "target", "native_read")}
                             for row in rows[coded:]])


def combine(runs):
    require(len({(r["build"], r["lever"]) for r in runs}) == len(runs)
            and len({r["guest"] for r in runs}) == len(runs), "repeated run")
    return dict(status="PASS", runs=runs, totals=dict(
        coded=sum(r["coded"] for r in runs), retained=sum(r["retained"] for r in runs),
        native_reads=sum(r["native_reads"] for r in runs),
        reversals=sum(r["reversals"] for r in runs),
        reversals_without_retained=sum(r["reversals_without_retained"] for r in runs),
        freshness={k: sum(r["freshness"][k] for r in runs) for k in ("latest", "older", "unbound")},
        edges={k: {field: sum(r["edges"][k][field] for r in runs) for field in runs[0]["edges"][k]}
               for k in EDGE_KINDS},
        unpublished=sum(len(r["unpublished"]) for r in runs)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pair", nargs=2, action="append", required=True, type=Path,
                        metavar=("FRAME_REPORT", "INPUT_REPORT"), help="#85 then #83 (repeat by run)")
    args = parser.parse_args()
    try:
        runs = []
        for frame_path, input_path in args.pair:
            try:
                frame, frame_sha = records(frame_path)
                ledger, ledger_sha = records(input_path)
                runs.append(dict(summarize(frame, ledger), frame_report_sha256=frame_sha,
                                 input_report_sha256=ledger_sha))
            except (OSError, ValueError, KeyError, TypeError, IndexError) as error:
                raise ValueError(f"{frame_path.name} / {input_path.name}: {error}") from error
        output = combine(runs)
    except ValueError as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
    print(json.dumps(output, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
