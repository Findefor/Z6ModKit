"""Fixed #85 DI inputs at two display clocks. Never decode, recapture or retime a guest."""
import argparse
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import re

import check_nikon_w1_order as w1
from verify_movie_file import FHD30_RATE as RATE, FHD30_TICK as TICK

NS = 10**9
AXES = ("linear", "hypothetical_ctts")


def pins():
    card = Path(__file__).resolve().parents[1] / "docs/experiments/nikon-w1-order.md"
    rows = re.findall(r"^\| (C1\.\d+) / (\d+) \| `([a-f0-9]{64})` \| `([a-f0-9]{64})` \|$",
                      card.read_text(), re.M)
    expected = {(b, w1.LEVER[s]) for b, s in w1.COUNTS}
    w1.require(len(rows) == len(expected) and {(b, int(l)) for b, l, *_ in rows} == expected,
               "missing or conflicting #89 pins")
    return {(b, int(l)): (a, c) for b, l, a, c in rows}


def millis(scaled_ns):
    return round(scaled_ns / (RATE * 10**6), 6)


def aggregate(axes):
    """Sum the four per-run results, with no cross-run edges or rebasing."""
    expected = {f"{build} {schedule}" for build, schedule in w1.COUNTS}
    w1.require(isinstance(axes, dict) and axes.keys() == expected, "incomplete or unexpected run set")
    totals = {mask: dict(bound_edges=0, linear=0, hypothetical_ctts=0)
              for mask in ("full", "within_triplets", "between_triplets", "comparable")}
    delays = {}
    for key, run in axes.items():
        triplets = run["full_triplets"]
        w1.require(w1.integer(triplets, 0) and run["full_older"] == triplets and
                   run["full_younger"] == 2*triplets, f"{key}: inconsistent intact triplets")
        inside = 2*triplets
        for axis in AXES:
            full = run[axis]["full"]
            comparable = run[axis]["comparable"]
            for score in (full, comparable):
                w1.require(w1.integer(score["bound_edges"], 0) and
                           w1.integer(score["reversals"], 0) and
                           score["reversals"] <= score["bound_edges"], f"{key}: invalid edge counts")
            between = full["bound_edges"] - inside
            across = full["reversed_across_triplets"]
            w1.require(w1.integer(across, 0), f"{key}: invalid cross-triplet count")
            within = full["reversals"] - across
            w1.require(across <= between <= max(0, triplets - 1) and
                       0 <= within <= inside and full["bound_edges"] <= comparable["bound_edges"] and
                       full["reversals"] <= comparable["reversals"], f"{key}: inconsistent masks")
            if axis == AXES[1]:
                w1.require(all(run[axis][mask]["bound_edges"] == run[AXES[0]][mask]["bound_edges"]
                               for mask in ("full", "comparable")), f"{key}: unequal mask coverage")
            for mask, edges, reversals in (("full", full["bound_edges"], full["reversals"]),
                                           ("within_triplets", inside, within),
                                           ("between_triplets", between, across),
                                           ("comparable", comparable["bound_edges"], comparable["reversals"])):
                if axis == AXES[0]:
                    totals[mask]["bound_edges"] += edges
                totals[mask][axis] += reversals
        ends = [run[axis]["min_start_delay_ms"] for axis in AXES]
        w1.require(all(type(delay) in (float, int) and isfinite(delay) and delay >= 0 for delay in ends)
                   and run["shared_start_delay_ms"] == max(ends), f"{key}: inconsistent start clocks")
        # Older JSON reports carry rounded milliseconds, not raw scaled nanoseconds.
        delays[key] = round(ends[1] - ends[0], 6)
    return dict(**totals, min_start_shift_ms=delays)


def summary_lines(totals):
    """Canonical rejoin text for the card, STATUS and review README."""
    def counts(mask):
        score = totals[mask]
        return f'{score["linear"]}→{score["hypothetical_ctts"]}', score["bound_edges"]

    full, full_edges = counts("full")
    within, within_edges = counts("within_triplets")
    between, between_edges = counts("between_triplets")
    comparable, comparable_edges = counts("comparable")
    shifts = sorted({f"{x:.3f}" for x in totals["min_start_shift_ms"].values()}, key=float)
    shift = f"{shifts[0]}–{shifts[-1]}" if len(shifts) > 1 else shifts[0]
    if all(delay > 0 for delay in totals["min_start_shift_ms"].values()):
        start = f"starts about {shift} ms later in each run"
    else:
        start = f"changes start by about {shift} ms (candidate minus linear)"
    return (
        f"Intact DI groups: {full} reversals over {full_edges} edges "
        f"(within triplets {within} /{within_edges}; between intact triplets {between} /{between_edges}); "
        f"comparable bound edges {comparable} /{comparable_edges}.",
        "At a common start, intact groups have unchanged mean age; at each clock's own minimum, "
        f"the candidate {start} (zero-decode lower bound).",
    )


def check_summary(document, totals):
    content = " ".join(document.split())
    for line in summary_lines(totals):
        w1.require(line in content, f"missing computed DI summary: {line}")


def measure(rows):
    """Integer ns × timescale. Never bridge missing positions or rebase a subset."""
    n = len(rows)
    w1.require(n and n % 3 == 0, "incomplete triplet")
    for i, row in enumerate(rows):
        w1.require(row["sample"] == i+1 and row["rank"] == w1.RANK[i % 3] and
                   row["sync_ns"] > (rows[i-1]["sync_ns"] if i else 0), "wrong sync sequence")
        end = row["finish_ns"]
        w1.require((row["dev"] is None and end is None) or
                   (w1.integer(row["dev"], 1) and row["dev"] <= row["latest"] and
                    w1.integer(end, 1) and end < row["sync_ns"]), "wrong W1 binding")
    first = rows[0]["sync_ns"]
    ticks = [[i*TICK for i in range(n)], [(i + (2 if i % 3 == 0 else -1))*TICK for i in range(n)]]
    orders = [sorted(range(n), key=t.__getitem__) for t in ticks]
    w1.require(all([t[i] for i in order] == ticks[0] for t, order in zip(ticks, orders)),
               "missing or duplicated tick")
    starts = [max(0, max((r["sync_ns"]-first)*RATE - t[i]*NS for i, r in enumerate(rows))) for t in ticks]
    start = max(starts)
    valid = {i for i, r in enumerate(rows) if r["dev"] is not None}
    complete = {i for i in valid if all(i//3*3+j in valid for j in range(3))}
    def edges(order, indices):
        return {k for k in range(n-1) if order[k] in indices and order[k+1] in indices}
    same = set.intersection(*(edges(order, valid) for order in orders))
    whole = edges(orders[0], complete)
    w1.require(whole == edges(orders[1], complete), "broken triplet projection")
    def pairs_at(order, positions):
        return [(order[k], order[k+1]) for k in sorted(positions)]
    def score(order, positions):
        pairs = pairs_at(order, positions)
        backwards = [(i, j) for i, j in pairs if rows[i]["dev"] > rows[j]["dev"]]
        return dict(bound_edges=len(pairs), reversals=len(backwards),
                    reversed_across_triplets=sum(i//3 != j//3 for i, j in backwards),
                    repeats=sum(rows[i]["dev"] == rows[j]["dev"] for i, j in pairs))
    def quantiles(ages, indices):
        data = sorted(ages[i] for i in indices)
        return {k: millis(data[(len(data)*pct+99)//100-1]) if data else None
                for k, pct in (("p50", 50), ("p95", 95), ("max", 100))}
    latest = {r["latest"] for r in rows}
    picked = {rows[i]["dev"] for i in valid}
    fresh = [r["dev"] for r in rows if r["dev"] == r["latest"]]
    result = dict(coded=n, unbound=n-len(valid), full_triplets=len(complete)//3,
                  shared_start_delay_ms=millis(start), ready=len(latest), picked=len(picked),
                  selected_from_ready=len(picked & latest), latest_at_original_sync=len(fresh),
                  selected_but_never_current=len((picked & latest)-set(fresh)))
    ages = []
    for axis, t, order, delay in zip(AXES, ticks, orders, starts):
        age = {i: (first-rows[i]["finish_ns"])*RATE + start + t[i]*NS for i in valid}
        ages.append(age)
        result[axis] = dict(min_start_delay_ms=millis(delay), age_at_shared_start_ms=quantiles(age, valid),
                            comparable=score(order, same), full=score(order, whole),
                            full_age_ms=quantiles(age, complete),
                            without_first_triplet=score(order, edges(order, valid-set(range(3)))),
                            **score(order, edges(order, valid)))
    w1.require(sum(ages[0][i]-ages[1][i] for i in complete) == 0, "full-group mean changed")
    result["full_older"] = sum(ages[1][i] > ages[0][i] for i in complete)
    result["full_younger"] = sum(ages[1][i] < ages[0][i] for i in complete)
    result["candidate_full_reversal_positions"] = [
        dict(samples=[i+1, j+1], ranks=[rows[i]["rank"], rows[j]["rank"]],
             crosses_triplets=i//3 != j//3, generation_drop=rows[i]["dev"]-rows[j]["dev"])
        for i, j in pairs_at(orders[1], whole) if rows[i]["dev"] > rows[j]["dev"]
    ]
    result["linear_with_stock_edit_mask"] = score(orders[0], edges(orders[0], valid-{0}))
    return result, [dict(r, ticks_30000=[t[i] for t in ticks]) for i, r in enumerate(rows)]


def joined(report, ledger, guest):
    matched, coded = w1.matching_rows(report, ledger, guest)
    rows = []
    for i, m in enumerate(matched[:coded]):
        di = report["timeline"][i]
        p = ledger["frames"][i]["positions"][i % 6]
        rows.append(dict(guest=report["guest"], sample=m["sample"], rank=m["rank"], pair=m["pair"],
                         digest=di["diagnostic"], sync_ns=m["ns"], dev=m["dev"], latest=m["latest"],
                         native_read=m["native_read"], writer=p["writer"],
                         finish_ns=m["ns"]-di["age_ns"] if m["dev"] is not None else None))
    result, samples = measure(rows)
    result.update(excluded_syncs=len(matched)-coded, guest=report["guest"],
                  rows_sha256=sha256(json.dumps(samples, sort_keys=True).encode()).hexdigest())
    return result, samples


def replay(pairs):
    expected = pins()
    results, private = {}, {}
    for frame, inputs, capture in pairs:
        report, h = w1.records(frame)
        ledger, g = w1.records(inputs)
        b, s = report["build"], report["schedule"]
        w1.require(expected.pop((b, w1.LEVER[s]), None) == (h, g), "unpinned or duplicate input")
        key = b+" "+s
        results[key], private[key] = joined(report, ledger, w1.recorded_guest(capture, report))
        results[key].update(report85=h, report83=g, stock_mov=report["stock_media"]["sha256"])
    w1.require(not expected, "incomplete capture set")
    return results, private


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--pair", nargs=3, type=Path, action="append",
                        metavar=("FRAME85", "INPUT83", "CAPTURE"))
    parser.add_argument("--private", type=Path, help="new local sample file (never publish)")
    source.add_argument("--aggregate", type=Path, metavar="AXES_JSON",
                        help="sum a complete read-only replay report")
    parser.add_argument("--check-text", type=Path, action="append", default=[],
                        help="check the computed wording in each document (with --aggregate)")
    options = parser.parse_args()
    if options.aggregate:
        if options.private:
            parser.error("--private requires --pair")
        try:
            totals = aggregate(json.loads(options.aggregate.read_text()))
            for path in options.check_text:
                check_summary(path.read_text(), totals)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            parser.error(str(exc))
        print(json.dumps(totals, indent=2))
        raise SystemExit(0)
    if options.check_text:
        parser.error("--check-text requires --aggregate")
    summary, snapshots = replay(options.pair)
    if options.private:
        with options.private.open("x") as f:
            json.dump(snapshots, f, sort_keys=True)
    print(json.dumps(summary, indent=2))
