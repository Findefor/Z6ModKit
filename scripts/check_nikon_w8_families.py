"""Separate a written zero W8, a refused nonzero W8 and blank diagnostic planes."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from check_nikon_avc_inputs import SIZE, row_sources, verify_timers
from check_nikon_fidelity import envelope
from check_nikon_presentation import pins
import check_nikon_w1_order as w1
from check_nikon_w8_source import EG_LOAD, MASTERS, SITES
from trace_mipu_wait import WaitTrace, word
from unicorn import UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_PC


JOB9 = {"C1.70": 0xC237815C, "C1.62": 0xC23754DC}
SENTINEL = 0xEF5A6A00


def address_class(value):
    if value == 0:
        return "zero"
    if value < 0x80000000:
        return "below_dram"
    if value & 0xFFF00000 == 0x80000000:
        return "stream"
    return "unaligned_dram" if value % 128 else "eligible_dram"


def job9_word(store, build):
    """Bind every source operand to the selected W8 store, including zero."""
    index, local, base, dest, shadow, value, caller_job = store["cpu"][:7]
    w1.require(0 <= store["row"] < 8 and store["offset"] == 0x2220 + 0x40 * store["row"]
               and store["pc"] == SITES[build][-1] and (index, local, base, caller_job) ==
               (8, store["row"] % 4, JOB9[build], 9) and dest == 0x20100000 + store["offset"]
               and shadow == base + 0x40 * local and value == store["value"],
               "wrong job-9 W8 publisher operands")
    return shadow + 0x20


def publications(lines, build):
    """Keep the preceding store to the actual bank row, not to its shared shadow."""
    prior, found = {}, {}
    for line in lines:
        if not line.startswith("RP "):
            continue
        _, ns, offset, value, pc, *cpu = line.split()
        offset = int(offset, 16)
        if offset % 0x40 != 0x20:
            continue
        ns, value, pc = int(ns), int(value, 16), int(pc, 16)
        cpu = [int(field, 16) for field in cpu]
        if cpu[6] == 9:
            row = (offset - 0x2220) // 0x40
            src = job9_word(dict(cpu=cpu, pc=pc, offset=offset, value=value, row=row), build)
            w1.require(ns not in found and offset in prior and prior[offset][0] < ns,
                       "ambiguous or missing previous row publication")
            previous_ns, previous = prior[offset]
            found[ns] = dict(row=row, word=f"{value:08x}", rom_pc=f"{pc:08x}",
                             shadow=f"{src:08x}", mmio=f"{0x20100000+offset:08x}",
                             previous_ns=previous_ns, previous_word=f"{previous:08x}",
                             family=address_class(value))
        prior[offset] = ns, value
    return found


def stock_control(build, image):
    """Zero is data when enabled; disabling the same row leaves the old word."""
    w1.require(sha256(image).hexdigest() == MASTERS[build], "unexpected stock master")
    publisher, store = SITES[build][-2:]
    start = store - 4 - EG_LOAD
    w1.require(image[start:start+6] == bytes.fromhex("54f820501d60"), "unexpected load/store signature")
    trace = WaitTrace(image, None)
    base, page = JOB9[build], 0x20102000
    trace.cpu.mem_map(base & ~0xFFF, 0x1000)
    trace.cpu.mem_map(page, 0x1000)
    bank0, bank1 = page+0x220, page+0x320
    for dest in (bank0, bank1):
        trace.put(dest, "I", SENTINEL)
    observed = []

    def observe(cpu, _access, addr, size, value, _data):
        if addr in (bank0, bank1):
            observed.append((cpu.reg_read(UC_ARM_REG_PC), addr, size, value))

    trace.cpu.hook_add(UC_HOOK_MEM_WRITE, observe, begin=page, end=page+0xFFF)
    experiments = ((1, 0, 0, (SENTINEL, SENTINEL), []),
                   (1, 0, 1, (SENTINEL, 0), [(store, bank1, 4, 0)]),
                   (0, 0x046A07DC, 1, (0x046A07DC, 0), [(store, bank0, 4, 0x046A07DC)]))
    for bank, source, enable, expected, writes in experiments:
        trace.put(base+0x20, "I", source)
        trace.put(base+0x120, "I", enable)
        observed.clear()
        trace.run(publisher, 0, bank, base)
        w1.require((word(trace, bank0), word(trace, bank1)) == expected and observed == writes,
                   "bank, flag or exact native store did not match control")
    return {"disabled_zero": "no_store", "enabled_zero": "stored", "other_bank_low_word": "stored"}


def families(capture, lines, frames, writes, build):
    verify_timers(lines)
    takes = row_sources(lines)
    stores = publications(lines, build)
    targets = Counter()
    selected = []
    for i, frame in enumerate(frames):
        t = frame["target"]
        if t["result"] == "target_wrote":
            continue
        ns = t["ns"]
        take = takes[ns]
        store = take["W8"]
        w1.require(store is not None and store["ns"] in stores, "missing selected W8 store")
        witness = stores[store["ns"]]
        pos = frame["positions"][i % 6]
        pair = tuple(pos["pair"])
        w1.require(take["turn"] == t["turn"] and take["row"] == t["row"] == witness["row"]
                   and store["ns"] == t["programmed"] < ns < frame["ns"]
                   and store["value"] == int(t["w8"], 16)
                   and take["W1"]["value"] == int(pair[0], 16)
                   and witness["family"] in ("zero", "below_dram", "unaligned_dram"),
                   "refused target not bound to its observed native W8 publication")
        data = (capture/f"input-{i}.bin").read_bytes()
        w1.require(len(data) == SIZE*3//2 and sha256(data).hexdigest() == frame["diagnostic_sha256"],
                   "wrong diagnostic Y/C input")
        if t["result"] == "retained":
            writer = writes[pos["writer"]]
            w1.require(tuple(writer["pair"]) == pair and writer["time"] < ns
                       and (sha256(data[:SIZE]).hexdigest(), sha256(data[SIZE:]).hexdigest()) ==
                       tuple(writer["planes"]) and any(data), "wrong retained W1 planes")
            outcome = "retained"
        else:
            w1.require(t["result"] == "no_prior_pair" and pos["writer"] is None and not any(data),
                       "wrong blank diagnostic planes")
            outcome = "blank"
        targets[witness["family"], outcome] += 1
        selected.append(dict(witness, sample=i+1, turn=t["turn"], take_ns=ns,
                             store_ns=store["ns"], outcome=outcome, published=frame["published"],
                             native_read=frame["actual_slot"] is not None))
    unusual = {}
    for ns, take in takes.items():
        store = take["W8"]
        if store is None or store["value"] >= 0x80000000 or store["ns"] not in stores:
            continue
        witness = stores[store["ns"]]
        unusual.setdefault(store["ns"], dict(witness, turn=take["turn"], take_ns=ns, store_ns=store["ns"]))
    return dict(counts={"/".join(k): n for k, n in sorted(targets.items())},
                selected=selected, all_job9_low_takes=list(unusual.values()))


def replay(pairs, masters):
    pending, results, controls = pins(), {}, {}
    for build, master in masters.items():
        controls[build] = stock_control(build, master.read_bytes())
    for path85, path83, capture in pairs:
        report, pin85 = w1.records(path85)
        ledger, pin83 = w1.records(path83)
        key = report["build"], w1.LEVER[report["schedule"]]
        w1.require(pending.pop(key, None) == (pin85, pin83), "unpinned or duplicate parent")
        guest = w1.recorded_guest(capture, report)
        w1.matching_rows(report, ledger, guest)
        _, _, lines = envelope(capture/"replay", capture.with_suffix(".log"))
        label = f"{key[0]}/{key[1]}"
        results[label] = families(capture, lines, ledger["frames"], guest[2], key[0])
    w1.require(not pending, "missing capture")
    return {"runs": results, "native_controls": controls}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--pair", nargs=3, type=Path, action="append", required=True,
                     metavar=("FRAME85", "INPUT83", "CAPTURE"))
    cli.add_argument("--master-170", type=Path, required=True)
    cli.add_argument("--master-162", type=Path, required=True)
    args = cli.parse_args()
    try:
        report = replay(args.pair, {"C1.70": args.master_170, "C1.62": args.master_162})
    except (AssertionError, ValueError, OSError, KeyError, TypeError, IndexError) as exc:
        cli.exit(1, f"W8 family replay failed: {exc}\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
