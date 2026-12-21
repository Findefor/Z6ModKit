"""Verify one waits/MK pair and optionally compare adjacent cells on the same grid."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import check_nikon_exmcu_phase as phase
import check_nikon_flag_result as study
import check_nikon_stage_grid as grid
from run_nikon_stage_grid import ARMS, ELF, US_ARMS

require = grid.require
DECISION_EVENTS = (0x11, 0x08, 0x0C, 0x10)


def arm_plan(arm, timer_grid=None):
    micro = arm in US_ARMS
    require(micro or arm.startswith("W") and arm in ARMS, "not a STOP grid arm")
    due, slots = (US_ARMS if micro else ARMS)[arm]
    unit, scale = ("us", 1000) if micro else ("ms", 1_000_000)
    if timer_grid is not None:
        expected = {"arm": arm, f"slots_{unit}": list(slots), f"deadline_{unit}": due,
                    "icount": "shift=3,sleep=off", "quantum": None, "watch": "1"}
        require(timer_grid == expected, "wrong STOP grid manifest")
    return micro, due, due * scale, [(slot * scale, int(slot != due)) for slot in slots]


def terminal(lines, manifest, cap, image, rr, request_line):
    """Report stock ROM visits and outputs independently of the expected branch."""
    trace = phase.Trace(manifest["build"], lines)
    count = phase.stock_transitions(trace, image)
    visits = {p.line: p for p in trace.rows[trace.pc["table"]]
              if p.line > request_line and p.r1 in DECISION_EVENTS}
    active = None
    states = []
    for i, line in enumerate(lines):
        if line.startswith("GR "):
            active = int(line.split()[1])
        elif line.startswith("GE "):
            active = None
        elif i in visits:
            p = visits[i]
            if active is not None:
                row = rr[active]
                require(row[2] == p.cpu, "ROM observation on wrong RR CPU")
                ns = [row[1], row[5]]
            else:
                try:
                    ns = list(phase.bracket(lines, i))
                except StopIteration:
                    ns = None
            states.append(dict(line=i, rr=active, ns=ns, event=p.r1, old=p.r7, new=p.r0))
    return dict(rom_visits=count, states=states, media=grid.media(cap))


def observe(directory, master, build, arm, level):
    micro, due, ns, plan = arm_plan(arm)
    binary = ELF[level]
    cap = phase.origin.capture(directory, master, "hpd-late", binary=binary,
                               grid_deadline=due, micro=micro)
    require(cap["inputs"]["build"] == build and cap["host"] == "PASS" and "result" in cap
            and "hpd_phase" in cap, "unmatched STOP capture")
    manifest = cap["inputs"]
    arm_plan(arm, manifest["timer_grid"])
    grid.pinned_setup(manifest, due, micro=micro)
    raw = directory.with_suffix(".log").read_bytes()
    require(sha256(raw).hexdigest() == cap["log"], "log changed during read")
    lines = raw.decode().splitlines()
    require(lines.count(f"Case: {build} record") == 1, "ambiguous recording process")
    lines = lines[lines.index(f"Case: {build} record") + 1:]
    require(not any(line.startswith("LN fault ") for line in lines), "guest read fault")
    no_mk = [line for line in lines if not line.startswith("MK ")]
    require(level == "mask" or not any(line.startswith(("RK ", "RT ", "MK ")) for line in lines),
            "source or MK probe in waits control")
    rr, probes, fires = grid.clocks(lines, plan, "source" if level == "mask" else "waits")
    data = phase.ledger(lines, manifest["timed_exmcu"])
    packet = grid.only([p for p in data["packets"] if p["due_ns"] == ns
                        and p["sha"] == phase.origin.PUSH_SHA], "scheduled STOP packet")
    require(packet["rx_line"] is not None and not packet["reuse"] and packet["drop_ns"] is None
            and packet["abort_ns"] is None and packet["push_ns"] == ns <= packet["take_ns"]
            <= packet["rx_ns"] < cap["result"]["stop_ns"], "wrong STOP transfer")
    grid.check_fire(lines, fires, packet)
    request = grid.only([p for p in data["requests"] if (p["op"], p["subtype"]) == (0x109, 2)
                         and cap["result"]["start_ns"] < p["ns"] < ns], "STOP request")
    require(request["reply"] is None and request["line"] < packet["rx_line"],
            "auto-reply or unmatched STOP request")

    image = master.read_bytes()
    require(sha256(image).hexdigest() == manifest["master"], "master changed during read")
    result = terminal(lines, manifest, cap, image, rr, request["line"])
    result.update(log=cap["log"], level=level, inputs=manifest, due_ns=ns, packet=packet,
                  request=request, rr_runs=len(rr), gp_count=len(probes),
                  timers=[dict(ns=t, empty=bool(e)) for t, e, _ in fires],
                  rr_sha256=sha256(json.dumps(rr).encode()).hexdigest(),
                  files={f: sha256((directory / "replay/record" / f).read_bytes()).hexdigest()
                         for f in ("ddc.jsonl", "events.jsonl")})
    if level == "mask":
        result["mask"] = study.collect(lines, build, rr)
        require(result["mask"]["status"] != "FAIL", result["mask"].get("reason", "MK analysis failed"))
    return result, no_mk, rr, cap, lines


def observe_pair(waits_dir, mask_dir, master, build, arm):
    """Return a JSON report and the traces needed for an adjacent-cell control."""
    left = observe(waits_dir, master, build, arm, "waits")
    right = observe(mask_dir, master, build, arm, "mask")
    grid.paired(left[:4], right[:4])
    # The legacy projection drops GP/GT for mixed probe levels. Here both
    # sides have these taps: require them in their original positions.
    def shared(lines):
        return [s for s in lines if not s.startswith(("RK ", "RT ", '{"arm"'))
                and " of wall time for " not in s]
    require(shared(left[1]) == shared(right[1]), "changed waits projection including GP/GT")
    waits, mask = left[0], right[0]
    require(left[2] == right[2], "observer changed RR intervals or exit reasons")
    require(waits["inputs"]["timer_grid"] == mask["inputs"]["timer_grid"], "observer changed timer grid")
    def outcomes(row):
        return [(s["event"], s["old"], s["new"], s["rr"], s["ns"]) for s in row["states"]]
    require(outcomes(waits) == outcomes(mask) and waits["media"] == mask["media"],
            "observer changed native visits or media output")
    analysis = mask["mask"]
    status = analysis["status"] if analysis["mk_seen"] == analysis["mk_expected"] else "UNKNOWN"
    report = dict(arm=arm, build=build, status=status, due_ns=mask["due_ns"], waits=waits, mask=mask)
    return report, (left[4], right[4])


def pair(waits_dir, mask_dir, master, build, arm):
    return observe_pair(waits_dir, mask_dir, master, build, arm)[0]


def prefix(lines, ns):
    boundary = f"GF {ns} "
    index = grid.only([i for i, line in enumerate(lines) if line.startswith(boundary)],
                      "first differing timer callback")
    return [line for line in lines[:index] if not line.startswith("GA ")]


def compare_adjacent(left, right):
    """Do not pool the millisecond W grid with the microsecond U grid."""
    a, la = left
    b, lb = right
    x, _, na, pa = arm_plan(a["arm"])
    y, _, nb, pb = arm_plan(b["arm"])
    slots = [ns for ns, _ in pa]
    require(x == y and slots == [ns for ns, _ in pb] and a["build"] == b["build"]
            and slots.index(nb) == slots.index(na) + 1, "not adjacent cells on one clock grid")
    require(a["due_ns"] == na and b["due_ns"] == nb, "mismatched active timer")
    controls = {}
    for kind, a_lines, b_lines in zip(("waits", "mask"), la, lb):
        def common(row, ns):
            settings = row[kind]["inputs"].copy()
            settings.pop("timer_grid")
            settings["timed_exmcu"] = sorted([
                [0 if at == ns and digest == phase.origin.PUSH_SHA else at, tag, digest]
                for at, tag, digest in settings["timed_exmcu"]])
            return settings
        require(a[kind]["log"] != b[kind]["log"] and common(a, na) == common(b, nb),
                f"{kind} changed a non-timer input")
        one, two = prefix(a_lines, na), prefix(b_lines, na)
        diff = grid.first_difference(one, two)
        require(diff is None, f"{kind} drift before timer at prefix line {diff[0] if diff else '-'}")
        controls[kind] = dict(lines=len(one), sha256=sha256(("\n".join(one) + "\n").encode()).hexdigest())
    findings = []
    for cell in (a, b):
        measured = cell["mask"]
        findings.append(dict(arm=cell["arm"], first_mask=measured["mask"]["first_mask"],
                             states=[[s[k] for k in ("event", "old", "new")] for s in measured["states"]],
                             media={k: measured["media"][k] for k in ("close", "movie", "pcm")}))
    status = "PASS" if a["status"] == b["status"] == "PASS" else "UNKNOWN"
    return dict(status=status, prefix_match=True, build=a["build"], arms=[a["arm"], b["arm"]],
                until_ns=na, prefixes=controls, cells=findings)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", choices=["C1.70", "C1.62"])
    parser.add_argument("arm", choices=[*(arm for arm in ARMS if arm.startswith("W")), *US_ARMS])
    for name in ("waits", "mask", "master"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--next-arm")
    parser.add_argument("--next-waits", type=Path)
    parser.add_argument("--next-mask", type=Path)
    args = parser.parse_args()
    following = (args.next_arm, args.next_waits, args.next_mask)
    if any(following) and not all(following):
        parser.error("--next-arm, --next-waits and --next-mask must be specified together")
    try:
        measured = observe_pair(args.waits, args.mask, args.master, args.build, args.arm)
        report = measured[0]
        if all(following):
            other = observe_pair(args.next_waits, args.next_mask, args.master, args.build, args.next_arm)
            report = dict(primary=report, next=other[0], adjacent=compare_adjacent(measured, other))
        print(json.dumps(report, indent=2))
    except OSError as exc:
        print(json.dumps(dict(status="FAIL", reason=exc.strerror or type(exc).__name__)))
        return 1
    except (ValueError, KeyError, IndexError) as exc:
        print(json.dumps(dict(status="FAIL", reason=str(exc))))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
