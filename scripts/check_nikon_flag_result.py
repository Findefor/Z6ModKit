"""Collect A5 writes, result-slot observations and returns in one source guest.

Masks are data, not acceptance criteria. RR spans bound each observation;
line order is only meaningful within this single log.
"""
import argparse
from bisect import bisect_left, bisect_right
from hashlib import sha256
import json
from pathlib import Path

import check_nikon_ready_source as source
from check_nikon_exmcu_phase import SITES
from check_nikon_stop_window import relation

grid, require = source.grid, source.require
A5, TCB, TID, FLAG = 0x010001A5, 0xC2C208D0, 0x010000DC, 0xC2C3AC88
RESULT_SLOT = 0xC53CC800
OBJECT = (0xC21DE274, 0xC21DB634)
SIGNAL_LR = (0x1032201B, 0x103216A7)


def timer_plan(lines):
    return [tuple(map(int, line.split()[2:])) for line in lines if line.startswith("GA ")]


def snapshots(lines, rows, probes):
    """Bind optional MK to the immediately preceding record, never another RR."""
    parents = {p.line: (kind, seq, p) for kind, stream in (("R", rows), ("G", probes))
               for seq, p in enumerate(stream)}
    result = {}
    for i, line in enumerate(lines):
        if not line.startswith("MK "):
            continue
        _, kind, seq, run, *words = line.split()
        owner = parents.get(i - 1)
        require(owner is not None, "orphan MK snapshot")
        expected, ordinal, p = owner
        require((kind, int(seq), int(run)) == (expected, ordinal, p.run)
                and len(words) == 9, "wrong MK parent or field count")
        values = [int(value, 16) for value in words]
        require(all(0 <= value <= 0xFFFFFFFF for value in values), "bad MK value")
        tcb, tid, flag, full, live, slot, word, outptr, r10 = values
        require((tcb, tid, flag, full, slot) == (TCB, TID, FLAG, A5, RESULT_SLOT),
                "changed MK task, flag or result slot")
        if kind == "G" or p.r4 == FLAG:
            require(live == p.bits, "MK live A5 disagrees with parent")
        result[p.line] = dict(line=i, live=live, word=word, outptr=outptr, r10=r10)
    return result


def setter_writes(rows, probes, b):
    """Pair a native A5 mutation with its own call frame, if observed."""
    before, calls, gates, writes = {}, {}, {}, []
    set_site = SITES["set"][b]
    stream = sorted([*rows, *(p for p in probes if p.pc == set_site)], key=lambda p: p.line)
    for p in stream:
        if not hasattr(p, "kind"):
            if p.r0 == OBJECT[b] - 32:
                gates[p.cpu, p.current, p.sp, p.lr] = p
            continue
        if p.kind in ("set", "clear") and p.r0 == OBJECT[b]:
            calls[p.kind, p.cpu, p.task, p.tid, p.sp] = (
                p, gates.get((p.cpu, p.task, p.sp, p.lr)) if p.kind == "set" else None)
        if p.kind not in ("set_pre", "set_post", "clear_pre", "clear_post") or p.full != A5:
            continue
        op, edge = p.kind.split("_")
        key = op, p.cpu, p.task, p.tid, p.sp
        if edge == "pre":
            call_key = (*key[:-1], p.sp + (0x4C if op == "set" else 0x3C))
            before[key] = (p, *calls.pop(call_key, (None, None)))
        else:
            pre, call, gate = before.pop(key, (None, None, None))
            if pre is not None:
                source.same_flag(pre, p)
                require(pre.r6 == p.r6, "A5 mutation operand changed")
            operand = p.r6 if op == "set" else p.r6 ^ 0xFFFFFFFF
            if call is not None:
                require(call.r1 == operand, "A5 call operand disagrees with store")
            if gate is not None:
                require(gate.r1 == operand and gate.line < call.line, "foreign A5 call gate")
            writes.append((op, operand, gate, call, pre, p))
    return writes


def first_mask(value):
    if value is None:
        return "UNKNOWN"
    bits = value & 0x50
    return {0: "OTHER", 0x10: "10_FIRST", 0x40: "40_FIRST", 0x50: "COMBINED"}[bits]


def collect(lines, build, rr):
    """Read a raw source log, without interpreting a changed mask as a failure."""
    try:
        return _collect(lines, build, rr)
    except (ValueError, KeyError, IndexError) as exc:
        return dict(build=build, status="FAIL", reason=str(exc))


def _collect(lines, build, rr):
    require(build in ("C1.70", "C1.62"), "unknown build")
    require(not any(line.startswith("LN fault ") for line in lines), "guest read fault")
    b = int(build == "C1.62")
    checked_rr, probes, _ = grid.clocks(lines, timer_plan(lines), "source")
    require(checked_rr == rr, "supplied RR does not match raw log")
    rows = source.parse(lines, rr, b)
    mk = snapshots(lines, rows, probes)

    backing = set()
    for p in probes:
        backing.add((p.tbase, p.count))
        require((p.flag, p.id, p.full) == (FLAG, A5, A5), "changed GP flag identity")
        if p.waiter or p.current == TCB:
            require(p.waiter == TCB and p.tid == TID and p.system_top == RESULT_SLOT + 8
                    and 0 <= TCB - p.tbase < p.count * 216 and (TCB - p.tbase) % 216 == 0,
                    "changed GP task identity")
    require(len(backing) == 1, "changed GP task table")
    a5_rows = [p for p in rows if p.full == A5 or p.r4 == FLAG]
    for p in a5_rows:
        require(p.r4 == FLAG, "changed RK flag backing")
        source.flag(p, A5)
        if p.kind in ("set_pre", "set_post"):
            require(p.r1 == A5, "wrong A5 setter id")
    if a5_rows:
        source.same_flag(a5_rows[0], *a5_rows)
    require(all(p.tid == TID for p in rows if p.task == TCB), "changed RK task identity")

    def mark(p):
        if p is None:
            return None
        record = dict(line=p.line, rr=p.run, ns=grid.span(rr, p), pc=p.pc, cpu=p.cpu)
        if not hasattr(p, "kind") or p.full == A5:
            record["live"] = p.bits
        if not hasattr(p, "kind") or p.task == TCB or p.kind == "wake":
            record.update(state=p.state, waitid=p.waitid, mask=p.mask, mode=p.mode)
        if p.line in mk:
            record["slot"] = mk[p.line]
            record["live"] = mk[p.line]["live"]
        return record

    sites = {k: v[b] for k, v in grid.P.items()}
    raw_writes = setter_writes(rows, probes, b)
    writes = [dict(op=op, mask=mask, gate=mark(gate), call=mark(call), before=mark(pre),
                   after=mark(post), setter=post.task, setter_id=post.tid,
                   caller=call.lr if call else None,
                   expected_live=(pre.bits | mask if op == "set" else pre.bits & ~mask)
                   if pre else None)
              for op, mask, gate, call, pre, post in raw_writes]

    # Link and its signal are independent of whether the TCB is waiting,
    # already ready, or has even started to handle a different result.
    links = [p for p in probes if p.pc == sites["post"] and p.code == p.r5 == 0x04190042]
    signals = [p for p in probes if p.pc == SITES["set"][b]
               and p.lr == SIGNAL_LR[b] and p.r0 == OBJECT[b] - 32]
    requests = [p for p in rows if p.kind == "request"]
    pushes = [post for _, _, _, call, _, post in raw_writes if call and any(
        call.task == p.task and call.tid == p.tid and call.lr == p.pc + 25 and p.line < call.line
        for p in requests)]
    anchors = [*links, *requests, *pushes]
    start = min((p.line for p in anchors), default=None)

    waits = []
    pending = None
    target = [p for p in rows
              if (p.full == A5 and (p.kind in ("ready", "wake") or p.task == TCB))
              or (p.task == TCB and p.kind in ("install", "leave"))]
    relevant = [p for p in probes if p.pc in (sites["wake"], sites["wake"] + 4)
                or (p.current == TCB and p.pc in (sites["run"] - 8, sites["run"], sites["loop"]))]
    gp_by_line = {p.line: p for p in probes}
    last_wake = None

    def waiter(p):
        return p.waitid, p.mask, p.mode

    for p in sorted([*target, *relevant], key=lambda p: p.line):
        if not hasattr(p, "kind"):
            if p.pc == sites["run"] - 8:
                require(p.r0 == OBJECT[b] and p.r2 == p.sp == RESULT_SLOT, "wrong A5 wait destination")
                pending = {"enter": p}
                waits.append(pending)
            elif p.pc == sites["run"]:
                require(p.sp == RESULT_SLOT, "wrong A5 result load address")
                if pending is None:
                    pending = {}
                    waits.append(pending)
                if "wake" in pending:
                    require(waiter(p) == waiter(pending["wake"]), "wrong returned waiter")
                pending["return"] = p
                pending = None
            continue

        kind = p.kind
        if kind == "wake":
            last_wake = p
            if p.r0 != TCB:
                continue
        # Both RK/GP observers use this instruction address. Compare only
        # adjacent prints (the optional MK G belongs to the GP).
        prev = p.line - (2 if p.line - 2 in mk else 1)
        gp = gp_by_line.get(prev)
        if gp is not None and (gp.pc, gp.run) != (p.pc, p.run):
            gp = None
        if kind == "wake":
            require(p.r2 == RESULT_SLOT and p.state == 2 and waiter(p) == (A5, 0x1ff, 0x21),
                    "wrong A5 wake destination or waiter")
            if gp is not None:
                require((gp.r0, gp.r1, gp.r2, gp.current, gp.state, gp.sp, waiter(gp))
                        == (p.r0, p.r1, p.r2, p.task, p.state, p.sp, waiter(p)), "conflicting GP/RK wake")
            snap = mk.get(p.line)
            require(snap is None or snap["outptr"] == p.r2, "wrong A5 waiter out pointer")
            if pending is None or "wake" in pending:
                pending = {}
                waits.append(pending)
            pending["wake"] = p
            if gp is not None:
                pending["wake_gp"] = gp
        elif kind == "ready" and pending is not None and last_wake is not None:
            w = pending.get("wake")
            if w == last_wake and "ready" not in pending and (p.cpu, p.task, p.tid, p.sp) == (
                    w.cpu, w.task, w.tid, w.sp):
                pending["ready"] = p
                if gp is not None:
                    # RK ready belongs to the setter, GP to the waiter.
                    require(gp.state == 1 and gp.current == p.task and gp.sp == p.sp
                            and waiter(gp) == waiter(w), "wrong A5 ready state")
                    pending["ready_gp"] = gp
        elif pending is not None and p.task == TCB:
            if kind in ("test", "instant", "park", "result"):
                if kind == "instant" and p.line in mk:
                    require(mk[p.line]["r10"] == RESULT_SLOT, "wrong immediate result destination")
                pending[kind] = p
            elif kind == "install" and "wake" in pending:
                require(waiter(p) == waiter(pending["wake"]), "wrong installed waiter")
                pending.setdefault("install", p)
            elif kind == "leave" and "park" in pending and "wake" not in pending:
                pending.setdefault("leave", p)

    probe_lines = sorted([*(p.line for p in rows), *gp_by_line])
    mk_lines = list(mk)
    write_lines = {w["after"]["line"]: i for i, w in enumerate(writes)}
    latch_lines = {p.line for w in waits for key, p in w.items() if key in ("wake", "instant")}
    origins, by_latch = {}, {}
    live_rows = {p.line: p.bits for p in [*probes, *a5_rows]}
    live_rows.update({i: sample["live"] for i, sample in mk.items()})
    for i, live in sorted(live_rows.items()):
        origins = {bit: j for bit, j in origins.items() if live & bit}
        if i in write_lines:
            w = writes[write_lines[i]]
            if w["op"] == "set" and w["before"] is not None and live == w["expected_live"]:
                raised = live & ~w["before"]["live"]
                for bit in (1 << n for n in range(32)):
                    if raised & bit:
                        origins[bit] = write_lines[i]
        if i in latch_lines:
            by_latch[i] = origins.copy()

    def wait_record(points):
        wake, hit, ret = (points.get(k) for k in ("wake", "instant", "return"))
        stored = points.get("result") if hit else wake
        candidate = wake.r1 if wake else hit.r3 if hit else None
        obs = {k: mark(p) for k, p in points.items()}
        if wake and "install" in points and "ready" in points:
            require(points["ready"].line < points["install"].line, "install before ready")
        # MK at instant runs before STR; at result it is after STR.
        first = mk.get(stored.line) if stored else None
        last = ret if ret else max(points.values(), key=lambda p: p.line)
        interval = ([mk[i] for i in mk_lines[
            bisect_left(mk_lines, stored.line):bisect_right(mk_lines, last.line)]] if stored else [])
        changes = [sample for j, sample in enumerate(interval)
                   if not j or sample["word"] != interval[j - 1]["word"]]
        fully_sampled = stored and len(interval) == (
            bisect_right(probe_lines, last.line) - bisect_left(probe_lines, stored.line))
        stability = ("CHANGED" if len(changes) > 1 else "UNCHANGED_AT_SAMPLES"
                     if ret and fully_sampled else "UNKNOWN")
        latch = wake or hit
        contributors = ({bit: writes[j]["after"]["line"]
                         for bit, j in by_latch[latch.line].items() if candidate & bit} if latch else {})
        return dict(path="WAKE" if wake else "INSTANT" if hit else "PARK" if "park" in points else "UNKNOWN",
                    selected=candidate, sampled_store=first["word"] if first else None,
                    returned=ret.r0 if ret else None, slot_stability=stability,
                    store_matches_register=(first["word"] == candidate) if first else None,
                    return_matches_store=(ret.r0 == first["word"]) if first and ret else None,
                    unknown_origin_bits=(candidate & ~sum(contributors)) if candidate is not None else None,
                    observed_origins={hex(bit): line for bit, line in contributors.items()},
                    slot_word_changes=changes, events=obs)

    records = [wait_record(w) for w in waits
               if any(p.line >= start for p in w.values())] if start is not None else []
    first = records[0] if records else {}
    basis = next((k for k in ("sampled_store", "selected", "returned") if first.get(k) is not None), None)
    first_value = first.get(basis)
    link = links[0] if len(links) == 1 else None
    linked_signals = [p for p in signals if link and p.line > link.line and p.current == link.current
                      and p.head == link.head and p.payload == link.payload]
    signal = linked_signals[0] if len(linked_signals) == 1 else None
    request = requests[0] if len(requests) == 1 else None
    push = pushes[0] if len(pushes) == 1 else None
    milestones = dict(link=mark(link), signal=mark(signal), request=mark(request), request_store=mark(push))
    order = {}
    for key in ("request", "request_store"):
        item = milestones[key]
        targets = {k: milestones[k] for k in ("link", "signal")} | first.get("events", {})
        deltas = {k: relation(item, target) if item and target else "UNKNOWN"
                  for k, target in targets.items()}
        pair = deltas["link"], deltas["signal"]
        deltas["between_link_and_signal"] = ("UNKNOWN" if "UNKNOWN" in pair
                                               else pair == ("AFTER", "BEFORE"))
        order[key] = deltas
    missing = [k for k, item in milestones.items() if item is None]
    if not first or first.get("selected") is None:
        missing.append("first_selection")
    if first.get("sampled_store") is None:
        missing.append("first_slot_word_after_store")
    if first.get("path") == "WAKE":
        missing.extend("first_" + k for k in ("wake_gp", "ready", "ready_gp", "install")
                       if k not in first["events"])
    if first.get("returned") is None:
        missing.append("first_return")
    if first.get("sampled_store") is not None:
        for key in ("ready", "install", "return"):
            item = first["events"].get(key)
            if item is not None and "slot" not in item:
                missing.append("first_slot_word_at_" + key)
    if len(mk) != len(probe_lines):
        missing.append("incomplete_slot_coverage")
    return dict(build=build, status="UNKNOWN" if missing else "PASS", first_missing=missing[0] if missing else None,
                missing=missing, mk_seen=len(mk), mk_expected=len(rows) + len(probes), observation_start=start,
                first_mask=first_mask(first_value), first_mask_basis=basis,
                milestones=milestones, order=order, waits=records,
                candidate_counts=dict(link=len(links), matched_signal=len(linked_signals),
                                      request=len(requests), request_store=len(pushes)),
                writes=[w for w in writes if start is None or w["after"]["line"] >= start])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", choices=["C1.70", "C1.62"])
    parser.add_argument("log", type=Path)
    parser.add_argument("--sha256", help="expected SHA-256 of the input log")
    args = parser.parse_args()
    raw = args.log.read_bytes()
    digest = sha256(raw).hexdigest()
    try:
        require(args.sha256 is None or args.sha256 == digest, "wrong log hash")
        lines = raw.decode().splitlines()
        rr, _, _ = grid.clocks(lines, timer_plan(lines), "source")
        report = collect(lines, args.build, rr)
    except (ValueError, KeyError, IndexError) as exc:
        print(json.dumps(dict(build=args.build, status="FAIL", reason=str(exc), sha256=digest)))
        return 1
    print(json.dumps(dict(report, sha256=digest), indent=2))
    return int(report["status"] == "FAIL")


if __name__ == "__main__":
    raise SystemExit(main())
