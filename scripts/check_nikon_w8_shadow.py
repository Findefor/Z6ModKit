"""Bind packed W8 source and shadow stores to unchanged cold guest publications."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from check_nikon_avc_inputs import row_sources, verify_timers
from check_nikon_fidelity import envelope, traffic
from check_nikon_w1_order import require
from check_nikon_w8_families import address_class, job9_word
from check_nikon_w8_source import SITES, publication
from research_graph import ROOT, Graph


ELF = "f71d53cc78dea91e132f5a2928911177c25816ce8355f1ba5888bebcac48ba61"
PLUGIN = "6bd2af11ad0f70bc1e6e59765a82ebaa85665c2a03a2685af233d2b3b99b0126"
WIDE_PLUGIN = "763493755dbfe4d023d282f43793b1cf45e9ba74545974bc350c2d91fda289ea"
WRAPPER = "588df1d7c5e459359c3c0e6f0160308417ae293158a41d3abb86adef0729a7f4"
BOUNDED_162 = "18206d75165d890d16e3d236e568104e8d40070a381c33e6357ea43b062f3b43"
BASELINES = {
    "C1.70": "232a53436951337f58387384a6be43090a1857d3f4f010161430fd32ecdf940c",
    "C1.62": "7415bcf8bc193f14d1850dac3f1e76ed00e4eefffe0d95c0e03f46795606c308",
}
TARGETS = {
    "C1.70": ((36319634624, 133, 0x046A07DC), (37387370176, 165, 0),
              (37654304064, 173, 0xED2AEC00), (37787771008, 177, 0xC2D0D501)),
    "C1.62": ((36586568512, 141, 0xED9BEC00), (36720035456, 145, 0xC2D201B9)),
}
WATCHES = {"C1.70": (0xC237817C, 0xC235F378),
           "C1.62": (0xC23754FC, 0xC235C738, 0xC2D201D4)}
COPY_STORE = {"C1.70": 0x1035D200, "C1.62": 0x1035C2A8}
PROJECTION = ("TP ", "RP ", "RS ", "OW ", "DI ", "VF ", "JR ", "BY ", "LN ", "PX ", "LT ")


def watched_writes(lines):
    """Record CPU/id/address/width plus its place in the combined journal."""
    stores = []
    for i, line in enumerate(lines):
        require(not line.startswith("RU error"), "unreadable observer registers")
        if line.startswith("RW "):
            _, core, pc, addr, size = line.split()
            store = (i, int(core), int(pc, 16), int(addr, 16), int(size))
            require(store[1] in (0, 1) and store[4] in (1, 2, 4, 8, 16), "invalid store observation")
            stores.append(store)
    require(stores, "missing CPU watch")
    return stores


def last_write(stores, address, before):
    overlap = next((row for row in reversed(stores)
                    if row[0] < before and row[3] < address + 4 and address < row[3] + row[4]), None)
    require(overlap is not None, "watched word has no observed CPU writer")
    return overlap


def shadow_source(lines, stores, build, take_ns, take):
    store = take["W8"]
    shadow = job9_word(store, build)
    prefix = f'RP {store["ns"]} {store["offset"]:x} '
    rp, = (i for i, line in enumerate(lines) if line.startswith(prefix))
    at, core, pc, addr, width = last_write(stores, shadow, rp)
    require(at > 0 and (core, pc, addr, width) == (1, SITES[build][1], shadow, 4),
            "last shadow writer is not the CPU1 full pack store")
    fields = lines[at-1].split()
    require(fields[:2] == ["RU", f"{pc:08x}"] and len(fields) == 17, "missing pack store operands")
    window, source, count, base, next_row, dest, value, *_ = [int(x, 16) for x in fields[2:]]
    require(window == 8 and 0 < next_row <= count == 4 and dest == base + 0x40*(next_row-1)
            and dest+0x20 == shadow and source == store["cpu"][7]+0x18
            and base == store["cpu"][2] and next_row-1 == store["row"] % 4
            and value == store["value"], "pack operands do not match consumed W8")
    staged = source + (next_row-1)*0x68 + 0x2C
    before, prior_core, prior_pc, prior_addr, prior_width = last_write(stores, staged, at)
    require((prior_core, prior_pc, prior_addr, prior_width) == (1, COPY_STORE[build], staged, 4),
            "last staging writer is not the watched full copy store")
    result = dict(turn=take["turn"], row=store["row"], take_ns=take_ns, publication_ns=store["ns"],
                  word=f"{value:08x}", shadow=f"{shadow:08x}", shadow_store=f"{pc:08x}", shadow_cpu=core,
                  staging=f"{staged:08x}", staging_cpu=prior_core, staging_store=f"{prior_pc:08x}",
                  staging_write_address=f"{prior_addr:08x}", staging_write_width=prior_width,
                  staging_to_pack_records=at-before)
    return result, before


def verify_copy(lines, before, trace, build):
    _, _, copy, callback, *_ = SITES[build]
    # This observer logs exactly one callback followed immediately by
    # its watched staging write at all six sites. Never reuse an earlier RU.
    require(0 < before < len(lines), "missing copy callback")
    fields = lines[before-1].split()
    require(len(fields) == 17 and fields[:2] == ["RU", f"{copy:08x}"],
            "missing adjacent copy callback")
    r0, r1, r2 = (int(x, 16) for x in fields[2:5])
    require((r0, r1+0x2C, r2) == (trace["descriptor"], trace["staging_word"], callback),
            "last copy callback for the watched staging word differs")
    return before-1


def bounded_capture(capture, original, log):
    """Accept only the archived, failed C1.62 capture as a bounded prefix."""
    build = original["build"]
    require(build == "C1.62" and sha256(log).hexdigest() == BOUNDED_162, "unexpected bounded capture")
    lines = log.decode().splitlines()
    record = f"Case: {build} {original['case']}"
    require([s for s in lines if s.startswith("Case: ")] == [f"Case: {build} defaults", record],
            "wrong bounded capture cases")
    start = lines.index(record)
    require("  VTIME-END" in lines[:start] and "  VTIME-END" not in lines[start:]
            and any("OSError: [Errno 5] Input/output error:" in s for s in lines[start:]),
            "missing bounded capture failure or default closure")
    folder = capture/"replay"
    for file, key in (("scene.bin", "../scene.bin"), ("defaults/factory.bin", "../defaults/factory.bin")):
        require(sha256((folder/file).read_bytes()).hexdigest() == original["initial"][key],
                f"bounded capture input differs: {file}")
    size = Graph(ROOT).nodes["claim.nikon-ddc"]["runs"][build]["size"]
    with (folder/original["case"]/"flash.img").open("rb") as flash:
        flash.seek(0x20000)
        require(sha256(flash.read(size)).hexdigest() == original["master"], "wrong bounded embedded master")
    return lines[start:]


def verify(capture, baseline, elf, plugin, *, bounded=False):
    observer = sha256(plugin.read_bytes()).hexdigest()
    require(sha256(elf.read_bytes()).hexdigest() == ELF and observer in (PLUGIN, WIDE_PLUGIN),
            "unexpected model executable or observation plugin")
    original, _, unobserved = envelope(baseline/"replay", baseline.with_suffix(".log"))
    build = original["build"]
    require(observer == (PLUGIN if build == "C1.70" else WIDE_PLUGIN), "wrong probe variant for build")
    require(sha256(baseline.with_suffix(".log").read_bytes()).hexdigest() == BASELINES[build]
            and original["binary"] == ELF, "unexpected original #83 control")
    log_path = capture.with_suffix(".log")
    log = log_path.read_bytes()
    if bounded:
        lines = bounded_capture(capture, original, log)
    else:
        cfg, _, lines = envelope(capture/"replay", log_path)
        require(cfg["binary"] == WRAPPER and {k: v for k, v in original.items() if k != "binary"} ==
                {k: v for k, v in cfg.items() if k != "binary"},
                "guest envelope changed beyond the launcher")
    projected = [s for s in lines if s.startswith(PROJECTION)]
    reference = [s for s in unobserved if s.startswith(PROJECTION)]
    require(projected == (reference[:len(projected)] if bounded else reference), "guest projection changed")
    last_iip_ns = max(int(s.split()[1]) for s in projected if s.startswith("TP ") and s.split()[2] == "iip")
    require(last_iip_ns > max(ns for ns, _, _ in TARGETS[build]), "missing target interval closure")
    verify_timers(lines)
    takes = row_sources(lines)
    stores = watched_writes(lines)
    covered = {addr for addr in WATCHES[build] for _, _, _, start, size in stores
               if start < addr + 4 and addr < start + size}
    require(covered == set(WATCHES[build]), "watched address coverage mismatch")
    _, writes, _, _ = traffic(unobserved, False, unbound=[], long_session=True)
    # The actual W1 records in the scoped interval match this original exactly.
    write_ticks = {w["time"] for w in writes if w["time"] < last_iip_ns}
    rows = []
    for ns, turn, word in TARGETS[build]:
        take = takes[ns]
        require(take["turn"] == turn and take["W8"]["value"] == word, "selected target changed")
        result, before = shadow_source(lines, stores, build, ns, take)
        wrote = ns in write_ticks
        require(wrote == (address_class(word) == "eligible_dram"), "unexpected W1 control outcome")
        # Build and consume the existing copy→pack→publish witness in this boot.
        # A non-copy staging origin must be reported separately, not imputed.
        target = dict(row=take["row"], turn=turn, w8=word, w8_set=take["W8"]["ns"], wrote=wrote)
        allocator_control = build == "C1.62" and turn == 145
        traced = publication(lines, build, target, require_allocator=allocator_control)
        require(traced["staging_word"] == int(result["staging"], 16), "copy/pack staging conflict")
        copied_at = verify_copy(lines, before, traced, build)
        result.update(wrote_W1=wrote, descriptor=f'{traced["descriptor"]:08x}',
                      descriptor_word=f'{traced["descriptor_word"]:08x}', pool=f'{traced["pool"]:08x}')
        if allocator_control:
            field = traced["descriptor_word"]
            require(field == WATCHES[build][2], "wrong watched allocator field")
            require(last_write(stores, field, copied_at) == last_write(stores, field, before),
                    "descriptor word overwritten during the copy")
            result["allocator"] = {k: f"{v:08x}" for k, v in traced["allocator"].items()}
        rows.append(result)
    return {"build": build, "host": "FAIL" if bounded else "PASS", "shadow_witness": "PASS",
            "projection_count": len(projected), "last_iip_ns": last_iip_ns, "rows": rows,
            "plugin_sha256": observer, "log_sha256": sha256(log).hexdigest()}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("capture", type=Path)
    cli.add_argument("baseline", type=Path)
    cli.add_argument("--elf", type=Path, required=True)
    cli.add_argument("--plugin", type=Path, required=True)
    cli.add_argument("--bounded-162", action="store_true", help="verify only the archived C1.62 EIO prefix")
    args = cli.parse_args()
    try:
        result = verify(args.capture, args.baseline, args.elf, args.plugin, bounded=args.bounded_162)
    except (AssertionError, ValueError, OSError, KeyError, IndexError, TypeError) as exc:
        cli.exit(1, f"W8 shadow replay failed: {exc}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
