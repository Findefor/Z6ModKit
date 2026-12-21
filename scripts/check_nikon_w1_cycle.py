"""Audit the fixed W1 phase on original DI bindings. Output contains no raw identifiers."""
import argparse
import json
from pathlib import Path

TRAIN = "C1.62 simultaneous"


def tick(sample):
    return sample + (2 if sample % 3 == 1 else -1)


def edges(rows):
    """Literal consecutive display ticks, including separately flagged partial triples."""
    n = len(rows)
    if not n or n % 3 or [r["sample"] for r in rows] != list(range(1, n + 1)):
        raise ValueError("incomplete or misordered coded prefix")
    order = sorted(rows, key=lambda row: tick(row["sample"]))
    complete = {i // 3 for i in range(0, n, 3)
                if all(row["dev"] is not None for row in rows[i:i + 3])}
    for t, (left, right) in enumerate(zip(order, order[1:]), 1):
        bound = left["dev"] is not None and right["dev"] is not None
        full = bound and (left["sample"] - 1) // 3 in complete and (right["sample"] - 1) // 3 in complete
        yield t, left, right, bound, full


def describe_readiness(frame, endpoint, earlier, residences, writes, histories):
    """Check the original footprint at the earlier chronological sync, not another pick."""
    import check_nikon_w1_order as w1

    at = earlier["ns"]
    pair = tuple(endpoint["pair"])
    state = w1.inputs.surface(pair, histories[pair], writes, at)
    footprint = state["state"]
    if footprint == "w1":
        footprint = "exact" if state["writer"] == endpoint["writer"] else "different_generation"
    active = [r for r in residences
              if r["group"] == endpoint["group"] and r["slot"] == endpoint["slot"]
              and r["start_ns"] < at < r["until_ns"]]
    w1.require(len(active) <= 1, "overlapping residence at earlier sync")
    resident = bool(active and active[0]["writer"] == endpoint["writer"])
    w1.require(not resident or footprint == "exact", "residence/footprint mismatch")
    return dict(footprint=footprint, same_programmed_writer=resident,
                completion_delta_ns=endpoint["last_overlap_ns"] - at,
                generation_lag_at_own_sync=frame["latest_w1_dev"] - endpoint["dev"],
                lead_at_earlier_sync=endpoint["dev"] - earlier["latest_w1_dev"])


def rollback(t, left, right, full, ledger, writes, histories):
    frames = [ledger["frames"][row["sample"] - 1] for row in (left, right)]
    endpoints = [f["positions"][(f["sample"] - 1) % 6] for f in frames]
    earlier = min(frames, key=lambda f: f["ns"])
    readiness = [describe_readiness(f, p, earlier, ledger["residences"], writes, histories)
                 for f, p in zip(frames, endpoints)]
    a, b = endpoints
    return dict(tick=t, samples=[left["sample"], right["sample"]], full=full,
                drop=left["dev"] - right["dev"], phase=t % 4,
                banks=[p["group"] % 2 for p in endpoints],
                ranks=[row["rank"] for row in (left, right)],
                slots=[p["slot"] for p in endpoints],
                same_pair=a["pair"] == b["pair"], writer_delta=a["writer"] - b["writer"],
                completion_delta_ns=a["last_overlap_ns"] - b["last_overlap_ns"],
                original_sync_delta_ns=frames[1]["ns"] - frames[0]["ns"],
                native_reads=[row["native_read"] for row in (left, right)],
                targets=[f["target"]["result"] for f in frames], readiness=readiness)


def score(rows, ledger, writes):
    import check_nikon_w1_order as w1

    histories = w1.inputs.histories(writes, {tuple(row["pair"]) for row in rows if row["dev"] is not None})
    phase = {str(p): dict(edges=0, reversals=0, drop_histogram={}) for p in range(4)}
    rollbacks, excluded = [], []
    for t, left, right, bound, full in edges(rows):
        if not full:
            excluded.append(dict(tick=t, samples=[left["sample"], right["sample"]], bound=bound))
        drop = left["dev"] - right["dev"] if bound else 0
        if drop > 0:
            rollbacks.append(rollback(t, left, right, full, ledger, writes, histories))
        if full:
            counts = phase[str(t % 4)]
            counts["edges"] += 1
            if drop > 0:
                counts["reversals"] += 1
                hist = counts["drop_histogram"]
                hist[str(drop)] = hist.get(str(drop), 0) + 1
    hit = phase["2"]["drop_histogram"].get("7", 0)
    return dict(phase=phase, fixed_prediction=dict(
        hits=hit, positive_misses=phase["2"]["edges"] - hit,
        rolls_outside_phase=sum(phase[str(p)]["reversals"] for p in (0, 1, 3))),
        rollbacks=rollbacks, excluded_edges=excluded,
        gaps=[r["sample"] for r in rows if r["dev"] is None])


def compare_control(original, candidate, capture, original_capture):
    """Compare a separately captured #83 control; freshness requires operator provenance."""
    import check_nikon_w1_order as w1

    cfg, _, lines = w1.fidelity.envelope(capture / "replay", capture.with_suffix(".log"))
    old, _, _ = w1.fidelity.envelope(original_capture / "replay", original_capture.with_suffix(".log"))
    w1.require(all(w1.same_record(cfg[k], old[k]) for k in (
        "build", "master", "binary", "pin", "schedule", "lane", "arm", "case", "medium",
        "observer", "settings", "sites", "initial", "end_at", "bars", "dump_w1", "quit_resets")),
        "control configuration differs")
    w1.require(all(cfg["final"][k] == old["final"][k] for k in ("DSC_0001.MOV", "events.jsonl", "ddc.jsonl")),
               "control stock projection differs")
    w1.require(w1.same_record({k: v for k, v in original.items() if k != "guest"},
                              {k: v for k, v in candidate.items() if k != "guest"}),
               "control #83 projection differs")
    _, writes, _, nals = w1.fidelity.traffic(lines, False, unbound=[], long_session=True)
    banks, end, _, reads, frames = w1.recorded_guest(capture, candidate)
    w1.inputs.verify_timers(lines)
    w1.inputs.diagnostic(capture, lines, nals, frames, writes, True)
    fields = ("sample", "ns", "positions", "target", "kind", "potential_slot", "actual_slot",
              "latest_w1_dev", "diagnostic_sha256", "diagnostic_binding")
    w1.require(len(frames) == len(candidate["frames"]) and all(
        w1.same_record([a[k] for k in fields], [b[k] for k in fields])
        for a, b in zip(frames, candidate["frames"])), "control guest DI/W1 differs from #83 report")
    w1.require(end == candidate["ending_ns"] and
               w1.same_record(w1.inputs.lifetime(banks, end, writes, reads), candidate["residences"]),
               "control guest residences differ")
    return "identical; independent process provenance is external"


def replay(pairs, private, reference, control=None):
    import check_nikon_presentation as presentation
    import check_nikon_w1_order as w1

    pins = presentation.pins()
    captures = {}
    for frame, inputs, capture in pairs:
        report, frame_hash = w1.records(frame)
        ledger, inputs_hash = w1.records(inputs)
        build, schedule = report["build"], report["schedule"]
        w1.require(pins.pop((build, w1.LEVER[schedule]), None) == (frame_hash, inputs_hash),
                   "unpinned or duplicate input")
        captures[f"{build} {schedule}"] = (report, ledger, capture)
    w1.require(not pins and captures.keys() == private.keys() == reference.keys(),
               "incomplete capture set")
    result = {}
    for key in sorted(captures, key=lambda name: (name == TRAIN, name)):
        report, ledger, capture = captures[key]
        guest = w1.recorded_guest(capture, report)
        _, rows = presentation.joined(report, ledger, guest)
        w1.require(w1.same_record(rows, private[key]), "private DI rows differ from original replay")
        run = score(rows, ledger, guest[2])
        by_tick = {str(r["tick"]): r["drop"] for r in run["rollbacks"] if r["full"]}
        w1.require(reference[key]["positions_and_drops"] == by_tick and reference[key]["phase"] == run["phase"],
                   "independent reconstruction differs")
        result[key] = run
    report = dict(runs=result, control="not supplied")
    if control:
        original, original_capture = captures[TRAIN][1:]
        path, capture = control
        w1.require(capture.resolve() != original_capture.resolve(), "control reuses original capture")
        candidate, _ = w1.records(path)
        report["control"] = compare_control(original, candidate, capture, original_capture)
    return report


def main():
    from check_nikon_w1_order import records

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pair", nargs=3, type=Path, action="append", required=True,
                        metavar=("FRAME85", "INPUT83", "CAPTURE"))
    parser.add_argument("--rows", type=Path, required=True)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--control", nargs=2, type=Path, metavar=("INPUT83", "CAPTURE"))
    args = parser.parse_args()
    try:
        private, _ = records(args.rows)
        reconstruction, _ = records(args.reference)
        report = replay(args.pair, private, reconstruction["di"], args.control)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OSError, StopIteration) as exc:
        parser.error(str(exc) or "incomplete capture envelope")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
