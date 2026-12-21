"""One guest at a time: timer dispatch, actual notice, two clients and delivery waits."""
import argparse
from collections import defaultdict, namedtuple
import json
from pathlib import Path

import check_nikon_stage_grid as grid
from check_nikon_cold import require
from check_nikon_exmcu_phase import Trace, ordered


K = dict(set_pre=0x101111BC, set_post=0x101111C8, wake=0x1011121C, ready=0x10111220,
         clear_pre=0x101113EC, clear_post=0x101113F8, test=0x10111608, instant=0x10111640,
         park=0x101116A4, result=0x101116A8, leave=0x1011E7A8, install=0x1011E80C)
T = dict(branch=(0x10489202, 0x10488332), send=(0x10489216, 0x10488346),
         jump=(0x10580B36, 0x1057B356), recipient=(0x104924F0, 0x10491620),
         delay=(0x10488E4C, 0x10487F7C), resume=(0x10488E50, 0x10487F80),
         request=(0x10390C62, 0x1038FF4E), exit=(0x1045C306, 0x1045B432),
         set=(0x1035D374, 0x1035C41C), clear=(0x1035D37A, 0x1035C422),
         wait=(0x1035D398, 0x1035C440), ret=(0x1035D39C, 0x1035C444), wrap=(0x1035D39E, 0x1035C446))
FIELDS = ("pc cpu task tid r0 r1 r2 r3 r4 r5 r6 r7 r8 ip sp lr base count full bits state "
          "waitid mask mode stack next_word movie_state").split()
Point = namedtuple("Point", ["line", "run", "kind", *FIELDS])
NESTED = 0x010001A6


def parse(lines, rr, b):
    names = {pc-0x34*b: name for name, pc in K.items()}
    names.update({pair[b]: name for name, pair in T.items()})
    rows, totals, current = [], [], {}
    active = None
    for i, line in enumerate(lines):
        if line.startswith("GR "):
            active = int(line.split()[1])
        elif line.startswith("GE "):
            active = None
        elif line.startswith("RT "):
            require(active is None and line == f"RT {len(rows)}", "wrong source count")
            totals.append(len(rows))
        elif line.startswith("RK "):
            _, n, run, *words = line.split()
            nums = [int(x, 16) for x in words]
            require(len(totals) == 1 and int(n) == len(rows) and active == int(run)
                    and len(nums) == len(FIELDS) and all(0 <= v < 2**32 for v in nums)
                    and nums[0] in names and rr[active][2] == nums[1], "unbound RK row")
            p = Point(i, active, names[nums[0]], *nums)
            c = p.cpu
            if p.kind == "install":
                require(current.get(c, (0, 0)) == (0, 0) and p.r4 == c and p.task == p.r5 != 0
                        and p.state == 1, "wrong task installation")
            else:
                require(current.get(c, (p.task, p.tid)) == (p.task, p.tid), "unobserved task switch")
            current[c] = (p.task, p.tid)
            if p.kind == "leave":
                require(p.r4 == c and p.r0 == 0, "wrong task removal")
                current[c] = (0, 0)
            rows.append(p)
    require(rows and totals == [0, len(rows)], "incomplete source coverage")
    return rows


def flag(point, full):
    slot = full & 65535
    require(0 < slot <= point.count and point.r4 == point.base + 32*(slot-1)
            and point.full == full, "wrong object slot or reused ID")


def same_flag(reference, *observations):
    # Only for sites where R4 is a flag object. A slot relative to a
    # different table base could otherwise pass flag() with the same ID.
    identity = (reference.base, reference.count, reference.r4, reference.full)
    require(all((p.base, p.count, p.r4, p.full) == identity for p in observations),
            "flag table or backing changed")


def allocation(start, end, intervals):
    """Only guaranteed interiors; never assign an uncertain RR edge twice."""
    cursor, sums = start, dict(wait=0, ready=0, run=0)
    for a, b, state in sorted(intervals):
        require(cursor <= a < b <= end, "overlap or clock reversal")
        sums[state] += b-a
        cursor = b
    return dict(**sums, residual=end-start-sum(sums.values()), window=end-start)


class Audit:
    def __init__(self, rows, rr):
        require(all(p.line < q.line for p, q in zip(rows, rows[1:])), "duplicate or unordered probes")
        self.rows, self.rr = rows, rr
        self.by = defaultdict(list)
        for p in rows:
            self.by[p.kind].append(p)

    def match(self, kind, lo=-1, hi=10**9, **attrs):
        return [p for p in self.by[kind] if lo < p.line < hi
                and all(getattr(p, k) == v for k, v in attrs.items())]

    def one(self, kind, *args, **attrs):
        return grid.only(self.match(kind, *args, **attrs), kind)

    def span(self, p):
        return grid.span(self.rr, p)

    def mark(self, p):
        return dict(line=p.line, ns=self.span(p), rr=p.run, cpu=p.cpu, task=p.task, tid=p.tid,
                    pc=p.pc, lr=p.lr)

    def write(self, obj, mask, lo, hi, clear=False):
        prefix = "clear" if clear else "set"
        operand = mask ^ (0xffffffff if clear else 0)
        x = self.one(prefix+"_pre", lo, hi, full=obj, r6=operand)
        y = self.one(prefix+"_post", x.line, hi, task=x.task, full=obj, r6=operand)
        # An interrupt can use a different setter on this same TCB (31825/200).
        call = self.one(prefix, lo, x.line, task=x.task, sp=x.sp+(0x3c if clear else 0x4c), r1=mask)
        same_flag(x, y)
        for p in (x, y):
            flag(p, obj)
            require((p.cpu, p.tid, p.r1) == (call.cpu, call.tid, obj), "setter task or object changed")
        require(x.base == y.base and x.count == y.count and x.sp == y.sp and x.r4 == y.r4 and y.bits == (x.bits & operand if clear else x.bits | mask),
                "incorrect flag mutation")
        return call, x, y

    def wake(self, obj, mask, task, store, hi, *, mode=None):
        w = self.one("wake", store.line, hi, full=obj, r0=task)
        y = self.one("ready", w.line, hi, full=obj, task=w.task)
        same_flag(store, w, y)
        for p in (w, y):
            flag(p, obj)
            require((p.task, p.tid, p.cpu, p.sp, p.bits) ==
                    (store.task, store.tid, store.cpu, store.sp, store.bits), "foreign wake")
        require(w.state == 2 and w.waitid == obj and w.r1 == w.bits and w.r1 & mask
                and w.mask & mask and (w.mode & 1 if mode is None else w.mode == mode), "wrong waiting task or wake pattern")
        installs = self.match("install", store.line, hi, task=task)
        require(installs and y.line < installs[0].line and installs[0].waitid == obj,
                "no bound first dispatch")
        return w, y, installs[0]

    def wait(self, start, lo, hi):
        task, obj, mask = start.task, start.r0, start.r1
        require(start.r2 == 1 and start.stack == 0xffffffff and start.state == 1,
                "not the OR/forever wrapper")
        def same(kind, a, b):
            p = self.one(kind, a, b, task=task)
            require(p.tid == start.tid, "task generation changed")
            return p
        ret = same("ret", start.line, hi)
        wrap = same("wrap", ret.line, hi)
        test = same("test", start.line, ret.line)
        result = same("result", test.line, ret.line)
        for p in (test, result):
            flag(p, obj)
            require(p.r6 == 1 and p.r7 == mask and p.r4 == test.r4, "wrong wait mode or mask")
        require(test.state == 1 and test.r1 == task and ret.sp == wrap.sp == start.sp
                and ret.lr == ret.pc+1 and ret.r0 == 0 and wrap.r0 == 1, "wrong wrapper return")
        immediate = bool(test.bits & mask)
        sender, pre, post = self.write(obj, mask, lo if immediate else result.line,
                                       test.line if immediate else ret.line)
        require(not pre.bits & mask and post.bits & mask, "not a rising edge")
        clearer, before, after = self.write(obj, mask, wrap.line, hi, clear=True)
        same_flag(test, result, pre, post, before, after)
        require(clearer.task == task and clearer.tid == start.tid and clearer.r0 == sender.r0
                and before.bits == post.bits and not after.bits & mask, "explicit clear not bound")
        chain = dict(enter=start, test=test, setter=sender, store=post, returned=ret,
                     wrapper=wrap, cleared=after)
        intervals = []
        if immediate:
            hit = same("instant", test.line, result.line)
            same_flag(test, hit)
            require(hit.r3 == post.bits == test.bits == result.bits and result.state == 1
                    and not self.match("park", test.line, result.line, task=task)
                    and not self.match("wake", test.line, ret.line, r0=task, full=obj),
                    "false instant success")
            chain.update(instant=hit)
        else:
            park = same("park", test.line, result.line)
            flag(park, obj)
            same_flag(test, park)
            w, y, run = self.wake(obj, mask, task, post, ret.line)
            ordered(result.line, pre.line, w.line, y.line, run.line, ret.line)
            require(park.r1 == start.stack and result.state == 2 and result.bits == test.bits == 0
                    and result.waitid == obj and result.mask == w.mask == mask
                    and w.mode == result.mode == 1 and w.r2 == start.r3 and run.tid == start.tid
                    and not self.match("instant", test.line, result.line, task=task)
                    and not self.match("install", result.line, w.line, task=task),
                    "false park, result slot or instance")
            chain.update(park=result, wake=w, ready=y, run=run)
            for x, z, kind in ((result, w, "wait"), (y, run, "ready")):
                a, b = self.span(x)[1], self.span(z)[0]
                if a < b:
                    intervals.append((a, b, kind))
        return dict(flag_id=obj, flag_address=test.r4, flag_tag=obj >> 16, mask=mask,
                    mode=start.r2, timeout=-1, kernel_rc=ret.r0, wrapper_rc=wrap.r0,
                    immediate=immediate, flags=[test.bits, result.bits, pre.bits, post.bits,
                                                before.bits, after.bits],
                    timeline={k: self.mark(p) for k, p in chain.items()}), intervals

    def service(self, task, first, last, intervals):
        """Whole vCPU slices inside a running context; not exclusive application cycles."""
        changes = sorted([p for kind in ("leave", "install")
                          for p in self.match(kind, first["line"], last["line"], task=task)],
                         key=lambda p: p.line)
        start = first["rr"]
        cpu = self.rr[start][2]
        for p in changes + [None]:
            if p is not None and p.kind == "install":
                require(start is None, "reinstall without removal")
                start, cpu = p.run, p.cpu
                continue
            stop = p.run if p else last["rr"]
            require(start is not None and start <= stop and self.rr[stop][2] == cpu,
                    "task left the CPU without dispatch")
            for row in self.rr[start+1:stop]:
                a, b = row[1], row[5]
                if row[2] == cpu and a < b and not any(x < b and a < y for x, y, _ in intervals):
                    yield a, b, "run"
            start = None

    def budget(self, delivery):
        tcb = delivery["tcb"]
        steps = delivery["steps"]
        left, right = steps["removed"], steps["deliver"]
        calls = self.match("wait", left["line"], right["line"], task=tcb)
        require(len(calls) == 6 and all(q.r0 == NESTED and q.tid == delivery["task_id"]
                                       for q in calls), "wrong 42 extraction window")
        intervals, details = [], []
        for i, q in enumerate(calls):
            hi = calls[i+1].line if i+1 < len(calls) else right["line"]
            d, periods = self.wait(q, q.line-1, hi)
            details.append(d)
            trace = d["timeline"]
            if delivery.get("waits"):
                ref = delivery["waits"][i]
                require((ref["caller"], ref["mask"]) == (q.lr, q.r1)
                        and [trace[k]["line"]+offset for k, offset in
                             (("enter", 1), ("wake", -1), ("ready", -1), ("returned", 1))]
                        == ref["lines"], "independent GP history disagrees")
            intervals.extend(periods)
            first, last = trace["enter"], trace["returned"]
            service = list(self.service(tcb, first, last, periods))
            d["budget_ns"] = allocation(first["ns"][0], last["ns"][1], periods+service)
        intervals.extend(list(self.service(tcb, left, right, intervals)))
        return allocation(left["ns"][0], right["ns"][1], intervals), details


def notice(a, trace, events):
    b = trace.b
    src = events["cpu1_source"]
    movie = src["task"]
    upper = events["helper"]["task"]
    send = a.one("send")
    receive = a.one("recipient", send.line, src["line"], r0=0x43040109, r1=3)
    jump = a.one("jump", send.line, receive.line)
    branch = a.one("branch", -1, send.line, r5=0x4000)
    require(send.r0 == 0 and send.r1 == send.r8 == 0x43040109 and send.r2 == 3
            and send.movie_state == 1 and jump.ip == receive.pc+1
            and receive.line+2 == src["line"] and src["rr"] == receive.run and upper != movie
            and all((p.task, p.tid, p.cpu, p.sp, p.r4, p.r5) ==
                    (movie, send.tid, 1, send.sp, send.r4, 0x4000) for p in (branch, send, jump, receive))
            and all((p.r0, p.r1, p.lr) == (send.r1, send.r2, send.pc+5) for p in (jump, receive)),
            "wrong sender, dispatch or recipient")
    stop = events["helper"]["line"]
    post = trace.one("set", src["line"], stop, r1=0x1000, lr=receive.lr)
    consume = trace.one("upper", post.line, stop, r0=0x1000)
    client, _, flag_store = a.write(0x01000114, 0x1000, post.line, consume.line)
    require(client.r0 == post.r0+32 and client.task == movie and client.lr == send.pc+5
            and client.sp == send.sp, "wrong upper notification")
    wake, _, run = a.wake(flag_store.full, 0x1000, upper, flag_store, consume.line)
    caller, _, movie_store = a.write(0x0100016E-2*b, 0x4000, -1, branch.line)
    outer = caller.task
    dispatch, _, movie_run = a.wake(movie_store.full, 0x4000, movie, movie_store, branch.line)
    tick_obj = 0x0100016F-2*b
    tick_wakes = a.match("wake", -1, caller.line, full=tick_obj, r0=outer)
    require(tick_wakes and tick_wakes[-1].r1 == 16 and caller.lr == (0x104888F1, 0x10487A21)[b],
            "not the outer task movie trigger")
    lo = tick_wakes[-2].line if len(tick_wakes) > 1 else -1
    tick, _, timer_store = a.write(tick_obj, 16, lo, tick_wakes[-1].line)
    trigger, _, outer_run = a.wake(tick_obj, 16, outer, timer_store, caller.line)
    require((tick.r2, tick.r4, tick.r5, tick.r6, tick.lr) ==
            ((0x1048841F, 0x1048754F)[b], 10, (0xC1D50150, 0xC1D4D6D0)[b],
             1, (0x1037383F, 0x10373043)[b])
            and trigger == tick_wakes[-1] and outer_run.tid == caller.tid
            and movie_run.tid == send.tid and run.task == upper
            and all(p.mode == 0x21 for p in (trigger, dispatch, wake)), "wrong timer/task handoff")
    points = dict(timer=tick, outer_wake=trigger, outer_run=outer_run, callback=caller,
                  movie_wake=dispatch, movie_run=movie_run, sender=send, tail=jump,
                  receiver=receive, bit1000=flag_store, upper_wake=wake, upper_run=run)
    result = {k: a.mark(p) for k, p in points.items()}
    require(not a.match("leave", run.line, consume.line, task=upper), "different upper context")
    result["consume"] = gp_entry(trace.lines, a.rr, consume, upper)
    return result


def gp_entry(lines, rr, xp, task):
    fields = lines[xp.line-1].split()
    require(fields[0] == "GP", "missing task at callback entry")
    rid = int(fields[2])
    require([int(v, 16) for v in fields[3:15]] == list(xp[1:13])
            and int(fields[15], 16) == task and rr[rid][2] == xp.cpu, "foreign callback")
    return dict(line=xp.line, task=task, rr=rid, ns=[rr[rid][1], rr[rid][5]], cpu=xp.cpu, pc=xp.pc)


def clocks_around(lines, first, last):
    clocks = defaultdict(list)
    for line in lines:
        if line.startswith("TP "):
            _, ns, kind, *data = line.split()
            if kind in ("sif", "iip", "sync"):
                clocks[kind].append((int(ns), *map(int, data)))
    require(set(clocks) == {"sif", "iip", "sync"}, "missing video clocks")
    return {k: dict(before=max(t for t in values if t[0] < first),
                    inside=[t for t in values if first <= t[0] <= last],
                    after=min(t for t in values if t[0] > last)) for k, values in clocks.items()}


def service40(lines, rr, b, delivery, sent, reply, *, window=False):
    """Observe the recipient of the bit-40 request, not just its eventual reply."""
    observations = []
    end = reply["timeline"]["setter"]["line"]
    for i in range(sent.line+1, end):
        if lines[i].startswith("GP "):
            data = lines[i].split()
            p = dict(zip(grid.FIELDS + grid.EXTRA, (int(x, 16) for x in data[3:])))
            observations.append(dict(p, line=i, rr=int(data[2])))
    require(observations and sent.bits & 64, "unobserved request")
    first = observations[0]
    loop = grid.only([p for p in observations if p["pc"] == grid.P["loop"][b] and p["r0"] & 64],
                     "delivery task bit 40")
    require(loop["current"] == delivery["tcb"] and loop["state"] == 1 and loop["cpu"] == 0
            and loop["r4"] == (0xC21DE254, 0xC21DB614)[b]
            and all(p["waiter"] == delivery["tcb"] and p["tid"] == delivery["task_id"]
                    and p["nested"] == p["nested_full"] == NESTED
                    and p["flag"] == sent.r4 and p["id"] == p["full"] == sent.full for p in observations),
            "different client or delivery generation")
    if window and first["state"] == 1:
        # A5.10 already woke delivery for the linked 42; its result
        # is fixed, even before the TCB is installed. No second wake.
        steps = delivery["steps"]
        ordered(steps["ready"]["line"], sent.line, first["line"], steps["wait_return"]["line"])
        require(first["waitid"] == sent.full and first["mask"] == delivery["wait_mask"]
                and first["mode"] == 0x21 and first["bits"] == 64 and delivery["wake_mask"] == 16,
                "not the pending 42 wake")
    else:
        require(first["state"] == 2 and first["waitid"] in (NESTED, sent.full), "unbound delivery wait")
    return dict(**({"observed_state": first["state"]} if window else {}), waitid=first["waitid"], mask=first["mask"], mode=first["mode"],
                first_line=first["line"], line=loop["line"], task=loop["current"],
                bits=loop["r0"], ns=[rr[loop["rr"]][1], rr[loop["rr"]][5]])


def analyze(report, lines, rr, *, window=False):
    build = report["inputs"]["build"]
    e, delivery = report["events"], report["delivery"]
    tr = Trace(build, lines)
    b = tr.b
    rows = parse(lines, rr, b)
    a = Audit(rows, rr)
    path = notice(a, tr, e)
    worker = e["stage6"]["task"]
    for key, site, low, high, arg in (("ready_call", "prepare", "ready_get", "stage4_put", None),
                                      ("callback12", "transition", "get42", "rom12", 12)):
        xp = tr.one(site, e[low]["line"], e[high]["line"], cpu=0, lr=tr.pc["get"]+3,
                    **({} if arg is None else {"r0": arg}))
        path[key] = gp_entry(lines, rr, xp, worker)
    movie, upper = e["cpu1_source"]["task"], e["helper"]["task"]
    lo, hi = e["cpu1_source"]["line"], e["cpu1_ready"]["line"]
    delay, resume = (a.one(k, lo, hi, task=movie) for k in ("delay", "resume"))
    ask = a.one("request", resume.line, hi, task=movie)
    leave = a.one("exit", e["helper"]["line"], hi, task=upper)
    require(delay.r0 == 100 and resume.lr == resume.pc+1, "wrong movie delay")
    after = a.one("recipient", resume.line, ask.line, task=movie, r0=0x43040108, r1=0)
    helper = a.one("wait", e["helper"]["line"], leave.line, task=upper, r0=0x010001A8, r1=2)
    reply = a.one("wait", ask.line, hi, task=movie, r0=NESTED, r1=16)
    next_call = a.one("wait", reply.line, hi, task=movie, r0=0x01000172-2*b, r1=2)
    command, _, sent = a.write(0x010001A5, 64, ask.line, reply.line)
    require(command.task == movie and command.lr == ask.pc+25 and reply.lr == ask.pc+37
            and helper.lr == (0x10492A99, 0x10491BC9)[b], "wrong helper/request context")
    barrier, _ = a.wait(reply, sent.line, next_call.line)
    reply10 = barrier["timeline"]["setter"]
    require(reply10["task"] == delivery["tcb"] and reply10["tid"] == delivery["task_id"]
            and reply10["lr"] == (0x103908DB, 0x1038FBC7)[b], "wrong delivery responder")
    follow, _ = a.wait(next_call, next_call.line-1, leave.line)
    helper_wait, _ = a.wait(helper, helper.line-1, leave.line)
    end = helper_wait["timeline"]["setter"]
    tail = a.one("recipient", follow["timeline"]["returned"]["line"], end["line"],
                 task=movie, r0=0x43040101, r1=0)
    require(end["task"] == movie and end["lr"] == tail.lr and leave.tid == helper.tid,
            "upper release not linked to movie task")
    path.update({k: a.mark(p) for k, p in dict(delay=delay, resumed=resume, bit40=sent,
                                               notice08=after, notice01=tail, helper_exit=leave).items()})
    ordered(lo, delay.line, resume.line, after.line, ask.line, sent.line,
            reply.line, next_call.line, tail.line, end["line"], leave.line, hi,
            e["ready_put"]["line"], e["ready_get"]["line"])
    clocks = clocks_around(lines, path["timer"]["ns"][0], path["consume"]["ns"][1])
    budget, waits = a.budget(delivery)
    response = service40(lines, rr, b, delivery, sent, barrier, window=window)
    require(not a.match("set_pre", sent.line, response["line"], full=sent.full, r6=64)
            and command.r0 == (0xC21DE274, 0xC21DB634)[b], "repeated bit-40 notification")
    if response.get("observed_state") == 1:
        d = delivery["steps"]
        _, _, raised = a.write(sent.full, 16, d["linked"]["line"], d["wake"]["line"])
        same_flag(raised, sent)
        w, y, installed = a.wake(sent.full, 16, delivery["tcb"], raised, d["wait_return"]["line"])
        require((w.line, y.line) == (d["wake"]["line"]+1, d["ready"]["line"]+1)
                and y.line < sent.line < installed.line and w.r1 == 16
                and not a.match("wake", sent.line, installed.line, r0=delivery["tcb"]),
                "unbound 42-ready interval")
    elif response["waitid"] == NESTED:
        active = grid.only([d for d in waits if d["timeline"]["park"]["line"] < sent.line
                            < d["timeline"]["wake"]["line"]], "nested overlap")
        require(response["mask"] == active["mask"] and response["mode"] == active["mode"],
                "inconsistent delivery state at request")
    else:
        require(response["mask"] & 64 and response["mode"] == 0x21, "wrong delivery mask")
        w, _, _ = a.wake(sent.full, 64, delivery["tcb"], sent, response["line"])
        require(w.mask == response["mask"], "wrong target task")
    return dict(build=build, service40=response, events=e, source=path, adjacent=clocks, budget=budget, waits=waits,
                reply=barrier, follow=follow, helper=helper_wait, states=report["states"],
                media=report["media"], legacy=report["legacy"], completion=report["completion"],
                extraction=delivery["steps"], findings=report["findings"], observations=len(rows))


def compare(control, measured):
    grid.paired(control, measured)
    a, b = control[0], measured[0]
    require(a["level"] == "waits" and b["level"] == "source"
            and a["inputs"]["timer_grid"] == b["inputs"]["timer_grid"]
            and a["rr_sha256"] == b["rr_sha256"], "different source schedule")

    def lineage(lines):
        return [s for s in lines if s.startswith(("GP ", "GT ", "XP ", "GR ", "GE "))]
    require(lineage(control[1]) == lineage(measured[1]), "changed parent task observations")


def replay(root, master, build):
    result = {}
    for arm in ("C", "D", "31825"):
        control = grid.observe(root/grid.key(arm, build, "waits"), master, arm, "waits")
        measured = grid.observe(root/grid.key(arm, build, "source"), master, arm, "source")
        compare(control, measured)
        report, lines, rr, _ = measured
        require(report["inputs"]["build"] == build, "wrong guest")
        r = analyze(report, lines, rr)
        r.update(parent_log=control[0]["log"], log=report["log"], rr_sha256=report["rr_sha256"],
                 arm=arm, grid=report["inputs"]["timer_grid"], paired="PASS")
        result[arm] = r
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", choices=["C1.70", "C1.62"])
    parser.add_argument("root", type=Path)
    parser.add_argument("master", type=Path)
    args = parser.parse_args()
    print(json.dumps(replay(args.root, args.master, args.build), indent=2))
