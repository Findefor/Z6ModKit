"""Replay slot choices at fixed syncs, not an encoder or a scheduler simulation."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import check_nikon_w1_order as w1


RANKS = {"observed_312": w1.RANK, "fixed_sync_123": (1, 2, 3)}
STATES = ("w1", "no_observed_w1", "partial_alias")
READINESS = ("same_generation_ready", "different_complete_generation",
             "no_observed_w1", "partial_alias", "unestablished")


def position(frame, group, rank):
    matches = [p for p in frame["positions"]
               if p["group"] == group and p["enqueue"] == group * 3 + rank]
    w1.require(len(matches) == 1, "missing or repeated programmed enqueue rank")
    return matches[0]


def selection(frame, group, rank):
    p = position(frame, group, rank)
    state = p["state"]
    w1.require(state in STATES, "unknown W1 footprint state")
    return dict(sample=frame["sample"], ns=frame["ns"], kind=frame["kind"], group=group, rank=rank,
                slot=p["slot"], pair=p["pair"], state=state, writer=p.get("writer"), dev=p.get("dev"),
                last_overlap_ns=p.get("last_overlap_ns"), last_overlap_dev=p.get("last_overlap_dev"),
                next_overlap_ns=p["next_overlap_ns"], age_ns=p.get("age_ns"),
                latest_w1_dev=frame["latest_w1_dev"])


def generation(row):
    return row["slot"], row["pair"], row["writer"], row["dev"], row["last_overlap_ns"]


def ready_at_first(left, right, group):
    left_first, right_first = (selection(left, group, rank) for rank in (3, 1))
    left_second, right_second = (selection(right, group, rank) for rank in (3, 1))
    if (left_first["state"] != "w1" or right_second["state"] != "w1"
            or right_first["pair"] != right_second["pair"] or right_first["slot"] != right_second["slot"]):
        readiness = "unestablished"
    elif right_first["state"] != "w1":
        readiness = right_first["state"]
    elif generation(right_first) == generation(right_second):
        readiness = "same_generation_ready"
    else:
        readiness = "different_complete_generation"
    return dict(samples=[left["sample"], right["sample"]], readiness=readiness,
                both_pairs_complete_at_first=left_first["state"] == right_first["state"] == "w1",
                rank3_unchanged_at_second=left_first["state"] == left_second["state"] == "w1"
                and generation(left_first) == generation(left_second),
                rank3_first=left_first, rank1_first=right_first,
                rank3_second=left_second, rank1_second=right_second)


def metrics(rows):
    states = Counter(row["state"] for row in rows)
    ages = [row["age_ns"] for row in rows if row["state"] == "w1"]
    counts = dict.fromkeys(("adjacent", "bound", "unbound_edges", "reversals", "cross_triple_edges",
                           "cross_triple_bound", "cross_triple_reversals", "forward_gap_edges",
                           "forward_ordinal_gap"), 0)
    for left, right in zip(rows, rows[1:]):
        if right["sample"] != left["sample"] + 1:
            continue
        cross = left["group"] != right["group"]
        counts["adjacent"] += 1
        counts["cross_triple_edges"] += cross
        if left["dev"] is None or right["dev"] is None:
            counts["unbound_edges"] += 1
            continue
        delta = right["dev"] - left["dev"]
        counts["bound"] += 1
        counts["reversals"] += delta < 0
        counts["cross_triple_bound"] += cross
        counts["cross_triple_reversals"] += cross and delta < 0
        if delta > 1:
            counts["forward_gap_edges"] += 1
            counts["forward_ordinal_gap"] += delta - 1
    return dict(counts, syncs=len(rows), full_pairs=states["w1"],
                no_observed_w1=states["no_observed_w1"], partial_alias=states["partial_alias"],
                unbound_positions=len(rows) - states["w1"],
                stock_p_skip=sum(row["kind"] == "P_SKIP" for row in rows),
                latest=sum(row["dev"] == row["latest_w1_dev"] for row in rows if row["state"] == "w1"),
                older=sum(row["dev"] != row["latest_w1_dev"] for row in rows if row["state"] == "w1"),
                age_ns=dict(count=len(ages), sum=sum(ages), min=min(ages, default=None), max=max(ages, default=None)))


def without_retained(joined):
    counts = {kind: Counter(adjacent=0, bound=0, reversals=0) for kind in w1.EDGE_KINDS}
    for left, right in zip(joined, joined[1:]):
        if right["sample"] != left["sample"] + 1 or "retained" in (left["target"], right["target"]):
            continue
        edge = counts[w1.EDGE_KINDS[left["position"] - 1]]
        edge["adjacent"] += 1
        if left["dev"] is not None and right["dev"] is not None:
            edge["bound"] += 1
            edge["reversals"] += left["dev"] > right["dev"]
    return counts


def summarize(report, ledger, guest):
    joined, coded = w1.matching_rows(report, ledger, guest)
    w1.require(coded % 3 == 0, "incomplete coded triple")
    frames = ledger["frames"][:coded]
    kept = joined[:coded]
    choices = {policy: [] for policy in RANKS}
    triples, cases = [], []
    for i in range(0, coded, 3):
        group = i // 3
        observed = kept[i:i+3]
        triple = frames[i:i+3]
        per_triple = {}
        for policy, ranks in RANKS.items():
            selected = [selection(frame, group, rank) for frame, rank in zip(triple, ranks)]
            choices[policy].extend(selected)
            per_triple[policy] = dict(metrics=metrics(selected), selections=selected)
        left, right = observed[:2]
        if (left["dev"] is not None and right["dev"] is not None and left["dev"] > right["dev"]
                and "retained" not in (left["target"], right["target"])):
            cases.append(ready_at_first(*triple[:2], group))
        triples.append(dict(group=group, **per_triple))
    baseline = choices["observed_312"]
    w1.require(all((b["sample"], b["dev"], b["pair"]) == (a["sample"], a["dev"], a["pair"])
                   for a, b in zip(kept, baseline)), "observed replay differs from joined baseline")
    counters = without_retained(kept)
    w1.require(len(cases) == counters[w1.EDGE_KINDS[0]]["reversals"], "incomplete readiness study")
    readiness = Counter(case["readiness"] for case in cases)
    available = {p["dev"] for i, frame in enumerate(frames) for p in frame["positions"]
                 if p["group"] == i // 3 and p["state"] == "w1"}
    seen = {key: {row["dev"] for row in rows if row["state"] == "w1"} for key, rows in choices.items()}
    difference = dict(available=len(available),
                      selected_312=len(seen["observed_312"]), selected_123=len(seen["fixed_sync_123"]),
                      only_312=len(seen["observed_312"] - seen["fixed_sync_123"]),
                      only_123=len(seen["fixed_sync_123"] - seen["observed_312"]),
                      not_selected_312=len(available - seen["observed_312"]),
                      not_selected_123=len(available - seen["fixed_sync_123"]))
    return dict(status="PASS", build=report["build"], lever=w1.LEVER[report["schedule"]],
                guest=report["guest"], complete_triples=len(triples), excluded_uncoded=len(joined)-coded,
                readiness={key: readiness[key] for key in READINESS},
                both_pairs_complete_at_first=sum(case["both_pairs_complete_at_first"] for case in cases),
                rank3_unchanged_at_second=sum(case["rank3_unchanged_at_second"] for case in cases),
                observed_without_retained=counters,
                distinct_generations=difference,
                policies={key: metrics(rows) for key, rows in choices.items()}, cases=cases, triples=triples)


def combine(runs):
    w1.require(len({(r["build"], r["lever"]) for r in runs}) == len(runs)
               and len({r["guest"] for r in runs}) == len(runs), "repeated run")
    policies = {}
    for key in RANKS:
        per_run = [run["policies"][key] for run in runs]
        ages = [row["age_ns"] for row in per_run if row["age_ns"]["count"]]
        policies[key] = {field: sum(row[field] for row in per_run) for field in per_run[0] if field != "age_ns"}
        policies[key]["age_ns"] = dict(count=sum(age["count"] for age in ages), sum=sum(age["sum"] for age in ages),
                                       min=min((age["min"] for age in ages), default=None),
                                       max=max((age["max"] for age in ages), default=None))
    totals = dict(complete_triples=sum(run["complete_triples"] for run in runs),
                  excluded_uncoded=sum(run["excluded_uncoded"] for run in runs),
                  readiness={key: sum(run["readiness"][key] for run in runs) for key in READINESS},
                  both_pairs_complete_at_first=sum(run["both_pairs_complete_at_first"] for run in runs),
                  rank3_unchanged_at_second=sum(run["rank3_unchanged_at_second"] for run in runs),
                  distinct_generations={key: sum(run["distinct_generations"][key] for run in runs)
                                        for key in runs[0]["distinct_generations"]},
                  observed_without_retained={
                      kind: {field: sum(run["observed_without_retained"][kind][field] for run in runs)
                             for field in ("adjacent", "bound", "reversals")} for kind in w1.EDGE_KINDS},
                  policies=policies)
    return dict(status="PASS", totals=totals, runs=runs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pair", nargs=3, action="append", required=True, type=Path,
                        metavar=("FRAME_REPORT", "INPUT_REPORT", "CAPTURE"))
    args = parser.parse_args()
    try:
        runs = []
        for frame_path, input_path, capture in args.pair:
            try:
                frame, frame_sha = w1.records(frame_path)
                ledger, ledger_sha = w1.records(input_path)
                guest = w1.recorded_guest(capture, frame)
                runs.append(dict(summarize(frame, ledger, guest), frame_report_sha256=frame_sha,
                                 input_report_sha256=ledger_sha))
            except (OSError, ValueError, KeyError, TypeError, IndexError, ImportError, StopIteration) as error:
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
