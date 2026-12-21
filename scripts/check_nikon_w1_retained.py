"""Trace retained W1 reversals to original enqueue, row take and stock sync journals."""
import argparse
from collections import Counter
import json
from pathlib import Path

import check_nikon_presentation as presentation
import check_nikon_rec as rec
import check_nikon_w1_cycle as cycle
import check_nikon_w1_order as w1
from check_nikon_owner import queues
from run_w8_full_movie import PC


PHASE = "simultaneous_rec_plus_033"
KEYS = "v@22,r@35.033,r@38.033"
SHIFTED_PICTURES = 81
STORE_PC = {"C1.70": 0x103BF8D4, "C1.62": 0x103BEB38}


def journal(capture):
    config, folder, lines = w1.fidelity.envelope(capture / "replay", capture.with_suffix(".log"))
    events = [json.loads(line) for line in (folder / "events.jsonl").read_text().splitlines()]
    pc = str(PC["enqueue"][int(config["build"] == "C1.62")])
    stamps = []
    for line in lines:
        if line.startswith("TP "):
            fields = line.split()
            if fields[2] == "stop" and fields[4:] == [pc, "0"]:
                stamps.append(int(fields[1]))
    w1.inputs.verify_timers(lines)
    return config, folder, lines, events, queues(events, stamps), w1.inputs.row_sources(lines)


def model_word(value):
    if value & 0xFFF00000 == 0x80000000:
        raise ValueError("stream-page word is not a DRAM target")
    if value == 0:
        return "zero"
    if value < 0x80000000:
        return "outside_dram"
    return "misaligned" if value % 128 else "address_eligible"


def classify(left, right):
    """Distinguish a missed refresh from a reversal in successful completion order."""
    if left["result"] != "target_wrote" or right["enqueue"] != left["enqueue"] + 1:
        return None
    if right["result"] == "retained" and right["turn"] > left["turn"]:
        w1.require(right["word_class"] != "address_eligible" and right["writer_before_enqueue"]
                   and not right["earlier_avc_programs"] and right["writer_turn"] < right["turn"]
                   and right["program_to_take_ns"] > 0,
                   "missing pre-enqueue retention witness")
        return "missed_refresh"
    if right["result"] == "target_wrote" and right["turn"] == left["turn"] + 1:
        return "consecutive_refresh"
    if right["result"] == "target_wrote" and right["turn"] < left["turn"]:
        return "successful_completion_reversal"
    return None


def endpoint(frame, banks, entries, takes, writes, build):
    sample = frame["sample"]
    pos = frame["positions"][(sample - 1) % 6]
    target = frame["target"]
    take = takes[target["ns"]]
    store = take["W8"]
    enqueue = entries[pos["enqueue"] - 1]
    pair = tuple(pos["pair"])
    writer = writes[pos["writer"]]
    writer_take = takes[writer["time"]]
    word_class = model_word(store["value"])
    w1.require(store["pc"] == STORE_PC[build] and store["ns"] == target["programmed"]
               and store["ns"] < target["ns"] and store["value"] == int(target["w8"], 16)
               and take["turn"] == target["turn"] and take["row"] == target["row"]
               and enqueue["pair"] == [int(v, 16) for v in pair]
               and take["W1"]["value"] == enqueue["pair"][0] == writer_take["W1"]["value"]
               and writer_take["turn"] == writer["bus"]["turn"]
               and writer_take["W8"]["value"] == int(writer["bus"]["base"], 16)
               and model_word(writer_take["W8"]["value"]) == "address_eligible"
               and tuple(writer["pair"]) == pair and writer["develop"] == pos["dev"]
               and enqueue["ns"] < pos["program_ns"][1] < frame["ns"]
               and target["ns"] < frame["ns"],
               f"row/queue/write lineage mismatch at sample {sample}")
    w1.require((word_class == "address_eligible") == (writer["time"] == target["ns"])
               == (target["result"] == "target_wrote"), "missed refresh classification mismatch")
    prior = sum(tuple(p["pair"]) == pair and p["program_ns"][1] < pos["program_ns"][1]
                for bank in banks for p in bank)
    return dict(sample=sample, generation=pos["dev"], enqueue=enqueue["ordinal"],
                rank=enqueue["ordinal"] - pos["group"] * 3, group=pos["group"], slot=pos["slot"],
                turn=take["turn"], row=take["row"], word=target["w8"], word_class=word_class,
                writer_turn=writer_take["turn"], writer_before_enqueue=writer["time"] < enqueue["ns"],
                earlier_avc_programs=prior, result=target["result"], native_read=frame["actual_slot"] is not None,
                writer_to_enqueue_ns=enqueue["ns"] - writer["time"],
                enqueue_to_program_ns=pos["program_ns"][1] - enqueue["ns"],
                program_to_take_ns=target["ns"] - pos["program_ns"][1],
                take_to_sync_ns=frame["ns"] - target["ns"])


def analyze(cfg, rows, guest, entries, takes):
    banks, _, writes, _, frames = guest
    resolved = {r["sample"]: endpoint(frames[r["sample"] - 1], banks, entries, takes, writes, cfg["build"])
                for r in rows if r["dev"] is not None}
    rollbacks, controls = [], []
    retained_samples = sorted(a for a, ep in resolved.items() if ep["result"] == "retained")
    phase = Counter()
    for tick, a, b, bound, full in cycle.edges(rows):
        if not bound:
            continue
        left, right = resolved[a["sample"]], resolved[b["sample"]]
        kind = classify(left, right)
        drop = a["dev"] - b["dev"]
        if full:
            phase[str(tick % 4), str(drop)] += 1
        if full and drop > 0:
            row = dict(tick=tick, drop=drop, sync_index_delta=b["sample"] - a["sample"],
                       sync_delta_ns=frames[b["sample"] - 1]["ns"] - frames[a["sample"] - 1]["ns"],
                       mechanism=kind, left=left, right=right)
            rollbacks.append(row)
        if full and kind == "consecutive_refresh":
            w1.require(drop < 0, "forward-refresh control did not advance W1")
            controls.append(dict(samples=[a["sample"], b["sample"]], drop=drop,
                                 rank=[left["rank"], right["rank"]], bank_switch=(left["group"] != right["group"])))
    return dict(rollbacks=rollbacks, forward_controls=controls, retained_samples=retained_samples,
                phase={str(i): {d: n for (p, d), n in phase.items() if p == str(i)} for i in range(4)})


def before_rec(lines):
    """Compare only the original observed pipeline, before either REC press."""
    prefix = []
    for line in lines:
        fields = line.split()
        if line.startswith(("TP ", "RP ")):
            time = int(fields[1])
        elif line.startswith(("RS set ", "RS take ")):
            time = int(fields[2])
        else:
            continue
        if time < 35_000_000_000:
            prefix.append(line)
    return prefix


def shifted_publication(media, data, reads, nals):
    """Unlike the four originals, the shifted control publishes every sync."""
    video = media["video"]
    samples = video["samples"]
    w1.require(len(samples) == video["sample_count"] == media["untrimmed"]["decoded"]
               == len(nals) == SHIFTED_PICTURES, "incomplete shifted AVC publication")
    return w1.fidelity.publication(samples, data, reads, nals)


def phase_guest(capture, original, original_lines):
    """Witness the changed key times and maintain the protected stock publication boundary."""
    cfg, folder, lines, events, entries, takes = journal(capture)
    ignored = {"schedule", "final"}
    w1.require(cfg["build"] == "C1.62" and cfg["schedule"] == PHASE and not cfg["quit_resets"]
               and w1.same_record({k: v for k, v in cfg.items() if k not in ignored},
                                  {k: v for k, v in original.items() if k not in ignored}),
               "REC phase changed the fixture or observer")
    prefix = before_rec(lines)
    w1.require(prefix and prefix == before_rec(original_lines), "pipeline changed before either REC press")
    run = json.loads((folder / "run.json").read_text())
    w1.require(run["keys"] == KEYS and lines.count("LAB-HPD 1 22000") == 1
               and [line for line in lines if "movie-record down at" in line] ==
               [f"expeed6.keys: movie-record down at {t} s" for t in ("35.033", "38.033")]
               and [line for line in lines if "movie-record up at" in line] ==
               [f"expeed6.keys: movie-record up at {t} s" for t in ("35.133", "38.133")]
               and [line for line in lines if "photo/movie selector -> " in line] ==
               ["expeed6.keys: photo/movie selector -> 1"], "missing phase or unchanged lever witness")
    _, writes, reads, nals = w1.fidelity.traffic(lines, False, unbound=[], long_session=True)
    banks, end = w1.inputs.batches(lines, cfg["build"], events, nals, monitored=True)
    frames = w1.inputs.reconstruct(banks, writes, reads, nals)
    w1.inputs.lifetime(banks, end, writes, reads)
    w1.inputs.diagnostic(capture, lines, nals, frames, writes, True)
    targets = w1.inputs.target_rows(lines, frames, writes)
    movie, = folder.glob("*.MOV")
    ddc = [json.loads(line) for line in (folder / "ddc.jsonl").read_text().splitlines()]
    w1.require(rec.classification(events, ddc) == "closed", "incomplete phase recording")
    w1.fidelity.cold.check_card(folder / "card.img", movie)
    media = w1.fidelity.inspect_movie(movie)
    clock = rec.media_result(media)
    timeline = shifted_publication(media, movie.read_bytes(), reads, nals)
    rows = []
    for f in frames:
        w1.require(f["diagnostic_binding"] in {"equal_w1", "unbound_blank"}, "unexpected DI binding")
        p = f["positions"][(f["sample"] - 1) % 6]
        rows.append(dict(sample=f["sample"], dev=p.get("dev")))
    result = analyze(cfg, rows, (banks, end, writes, reads, frames), entries, takes)
    result.update(coded=len(timeline), syncs=len(frames), targets=targets, first_sync_ns=frames[0]["ns"],
                  first_turn=frames[0]["target"]["turn"], movie_clock=clock["status"],
                  pcm_delta_frames=clock.get("pcm_delta_frames", "0"), pre_rec_records=len(prefix))
    return result


def replay(pairs, shifted=None):
    pins, results, original = presentation.pins(), {}, None
    for path85, path83, capture in pairs:
        report, pin85 = w1.records(path85)
        ledger, pin83 = w1.records(path83)
        key = report["build"], w1.LEVER[report["schedule"]]
        w1.require(pins.pop(key, None) == (pin85, pin83), "unpinned or duplicate parent input")
        guest = w1.recorded_guest(capture, report)
        _, rows = presentation.joined(report, ledger, guest)
        cfg, _, lines, _, entries, takes = journal(capture)
        results[f"{key[0]}/{key[1]}"] = analyze(cfg, rows, guest, entries, takes)
        if key == ("C1.62", 22):
            original = cfg, lines
            results["C1.62/22"].update(first_sync_ns=rows[0]["sync_ns"],
                                       first_turn=guest[-1][0]["target"]["turn"])
    w1.require(not pins, "missing parent inputs")
    if shifted is not None:
        results["C1.62/22 shifted"] = phase_guest(shifted, *original)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pair", nargs=3, type=Path, action="append", required=True,
                        metavar=("FRAME85", "INPUT83", "CAPTURE"))
    parser.add_argument("--shifted", type=Path)
    args = parser.parse_args()
    try:
        result = replay(args.pair, args.shifted)
    except (AssertionError, ValueError, OSError, KeyError, IndexError, TypeError, StopIteration) as exc:
        parser.exit(1, f"retained replay failed: {exc or type(exc).__name__}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
