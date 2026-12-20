"""Fixed #85 DI inputs at two display clocks. Never decode, recapture or retime a guest."""
import argparse
from hashlib import sha256
import json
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
    def score(order, positions):
        pairs = [(order[k], order[k+1]) for k in sorted(positions)]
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
    parser.add_argument("--pair", nargs=3, type=Path, action="append", required=True,
                        metavar=("FRAME85", "INPUT83", "CAPTURE"))
    parser.add_argument("--private", type=Path, help="new local sample file (never publish)")
    options = parser.parse_args()
    summary, snapshots = replay(options.pair)
    if options.private:
        with options.private.open("x") as f:
            json.dump(snapshots, f, sort_keys=True)
    print(json.dumps(summary, indent=2))
