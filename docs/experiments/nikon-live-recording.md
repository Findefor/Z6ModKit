<a id="nikon-live-recording"></a>
# Current RAW at every diagnostic sync, not a pre-recorded W1 sequence

**Guest publication, pixel continuity and coded PCM PASS** for 60 and
300 pictures on C1.70 and C1.62, 360 on C1.70, and two cycles (60 then
30) in one boot on each build. **Stock internal N-Log not demonstrated.**
The tested Nikon code authorizes Off. The diagnostic model supplies
color and AVC, not the camera. Hardware NO-GO. Host exit is scored
separately below. [External comparison](../nikon/live-comparison.md).

## Discriminator

Can we discard all preview pictures before START and still identify each
subsequent MOV picture with the newest complete RAW at the corresponding
encoder callback? Unlike [#99](nikon-preroll.md), a previous generation,
a held buffer or a non-causal read must fail, even if the coded file is
playable. A profile label is not a color control.

* **Original guest**: same offline master, mode, HDMI classification,
  denied key at 35 s under N-Log, modeled HPD fall at 36 s, cache and
  snapshot change, actual Off path before accepted START (key at 39 s).
  Preserve Nikon's intents, allocator, queues, bank service, STOP,
  MOV writer, edit and FAT. The programmed Off surfaces are **not**
  the inputs to this diagnostic backend. No changes to guest decisions.
* **Calibration**: on FE55 / develop 58 in that same boot, match all six
  RGB windows to the build's N-Log ROM, and verify a current, fully
  scoped W8 → W1 transfer. Run the pinned developer in separate
  memory against the same RAW and actual 0x6000-byte register image;
  compare all 2014×1130 Y and half-height C bytes. Record IIP configuration
  and ordered non-pixel command reads (164,696 bytes; 198,928 with tags).
  Render W3 then W1 with an isolated evaluator. Require 5,343,106 pixel
  bytes from the current input, all command addresses and extents, and
  byte equality of the complete 3,110,400-byte W1. Clear the scratch.
  No calibration pixels feed recording. The route file is an **output**
  for verification, never an input to the guest.
* **Model**: [separate memory callbacks](../../scripts/nikon_live_planes.h)
  replay that fixed profile and route on the current 3040×1138-byte
  packed FE RAW12, not an earlier W1 or later frame. Virtual pitch 3024
  maps only active bytes; no claim about physical padding. Require both
  planes together to differ from the actual Off develop on that same
  RAW. This bypasses the unreliable live W8 selection rather than
  repairing it. The model runs synchronously, not at proven wall-clock
  throughput. Depth-one latest-only buffer, no wait or reuse. A sync
  with no fresh input or age ≥33,370,000 virtual ns aborts.
* **Witnesses**: replay the full synthetic scene with each observed FE
  gain, slot, exposure and ordinal; the low eight bars are extended by
  four high bits in a second region from FE256. Compare RAW, Y, C and
  output SHA-256 per stage, not just taps. The common host and QEMU
  model implement the same math; the host rerender is not an independent
  physical color reference. Hash the bytes at the synchronous #95 AVC
  call and each emitted IDR payload. Require the exact length-delimited
  NAL in each guest FAT sample, both FATs and full mdat accounting.
  Independent FFmpeg decode with edits disabled must yield each input
  NV12 hash exactly, in order. The #95 odd-IDR encoder helper discards
  its first internal encoding of that **same** picture; only one VCL
  per sync enters the writer. No feed, host remux or post-grade.

## Measurements

1920×1080, 30000/1001, 8-bit 4:2:0. All rows have **zero** missing,
held, reordered or duplicate selected pictures. FE and timestamps are
one-based generations and virtual time, not codec ordinals. Age is
FE completion to diagnostic read; **not** START latency.

| Build / cycle | Unique = emitted = decoded | FE inclusive | Age ms (min–max) | Active FE before first selected | Selected FE after STOP notification | PCM frames |
|---|---:|---|---|---:|---:|---:|
| C1.70 short | 60 | 146–205 | 31.946488–31.959544 | 10 | 8 | 96096 |
| C1.62 short | 60 | 152–211 | 0.261608 | 11 | 9 | 96096 |
| C1.70 long | 300 | 146–445 | 31.933432–31.959544 | 10 | 9 | 480480 |
| C1.62 long | 300 | 152–451 | 0.261608–0.300776 | 11 | 9 | 480480 |
| C1.70 extension | 360 | 146–505 | 31.920376–31.959544 | 10 | 8 | 576576 |
| C1.70 restart, second file | 30 | 224–253 | 32.962440 | 10 | 9 | 48048 |
| C1.62 restart, second file | 30 | 229–258 | 0.781528 | 11 | 10 | 48048 |

These are **not all FE ticks from key-down**. First accepted START to
first sync: 380.868 / 381.457 ms (C1.70 / C1.62). FE136–138 / 141–143
are before the 40 s staging guard; the next 7 / 8 are overwritten
before sync 1. Five / four further staged frames follow the last
selected one. The final input may follow the STOP notification while
the guest drains. No hidden tail IDRs. The early and late #99 controls
illustrate why [publication must be checked separately](nikon-preroll-tail.md).

Both restarts retain one clock, calibration and card. File one matches
the short MOV byte-for-byte; each boot has **90 distinct** decoded
inputs. The second buffer starts staging at FE211 / 216, **before**
its accepted START. Those early stages are discarded: 13 staged but
unused at the front on each, 5 / 4 at the back. First selected RAW
is 351.911 / 385.014 ms after the second acceptance. No FE continuity
is claimed across the stopped interval. Restart does not assume that
the card has its original free space.

C1.70 observed exposure multiplier **2.095 → 16.765**; C1.62 **1 → 1**.
No compensation. These are current Off-exposed RAW samples with the
measured N-Log model transform, not native N-Log autoexposure. The
[C1.62 sensor-address caveat](nikon-live-color.md#live-color-exposure)
still applies. Do not equate this with the Nikon reference curve.

The edit hides picture one in each MOV (59, 299, 359 or 29 presented).
CTTS assigns only the first third of each file, not one picture in
each triple. The remaining timestamps reported by ffprobe
are not stored offsets. Sync marks every 15 even though all samples
are IDR. Strict coded duration delta is zero at 48 kHz on each clip;
no source-scene synchronization claim. Negative controls: reject
wrong order, future/stale read, unrecorded overwrite, omitted tick,
foreign pre-roll, reused picture, wrong admission and missing reset.

## Host and scope

The C1.70 cold short repeat is byte-identical. Two C1.70 300-frame
boots also have identical MOV bytes. Both long C1.70 launches, the
C1.70 360-frame launch and C1.62 300-frame launch without a barrier
record **host FAIL**: QMP connection reset at quit after VTIME-END.
The verifier returns nonzero but retains the independent guest proof.
The original short/restart hosts show no recorded quit reset, **not** a
captured process exit code. This is separate from the #99 failure to publish
an acknowledged final triple.

A C1.70 300-frame A/B with a QMP query-status round trip just
before quit returned paused on both boots, no quit reset, and the
**identical** MOV SHA-256
`56c6ff0cbd328d0293e149cffb010ebba2221a7dcd711b38a76ae426f8dd09d1`.
Guest proof passes; **host BLOCKED** under the complete
[host witness rule](nikon-live-verifier-gates.md) because that
first barrier run did not capture process status. This probe is after
VTIME-END; the comparison does not identify a socket-level cause.
The C1.70 360-frame and C1.62 300-frame barrier repeats **both PASS**:
paused at both checkpoints, no reset, both QEMU processes exit 0.
The per-frame ledgers, guest event times, banks and MOV bytes match
their non-barrier controls. C1.70 360 SHA-256
`afaec05ff38c69cffbf9df2e74432218eb2dbb46d099136cb04f5f2f94424610`.
The historical short/restart hosts are also **BLOCKED** under that rule.
An incomplete or failed host check does not erase the media result.

The verifier now also anchors RAW and sync timestamps to the ordered
virtual controls and separately observed AVC timer programming. A common
shift could preserve every decoded hash, age and ledger ordering while
changing the absolute times. See the [clock controls](nikon-live-verifier-gates.md).

## Private reproduction

Follow the [same isolated Linux mounts](nikon-movie-bridge.md#private-reproduction)
without /feed. Pin qemu-expeed 663416a2, QEMU 9.1.0, the same private
line18 build and FFmpeg stack. No firmware, logs, route tapes or pictures
in Git. Master load base 0x10020000; subtract only for master code file
offsets. No new firmware addresses. Use fresh output directories.
Model is the pinned upstream qemu directory; IIP is hw/arm of the
**linked** model (three pinned IIP files, not pristine upstream).
ELF SHA-256: `04eb865aebd4297a6ffbb6f08259e0aef9b893fd8b69bae50fd4b01ab75c77b6`.

```sh
python3 /tools/relink_nikon_live.py
# schedule / end-at: preroll_early 48, live300 56, live360 58, live_twice 56
# STOP 41.96 / 49.968 / 51.97 / 41.96 then second REC 46 and 48.96 s.
# Capture enables and requires the complete host barrier automatically.
python3 /tools/run_nikon_live.py capture "$build" /master /vendor /out/replay \
  --arm late --observer rec --tone nlog --schedule "$schedule" --end-at "$end"
# Host, sibling combined log. Use check_nikon_restart.py for live_twice.
"$py" scripts/check_nikon_live.py "$capture" --model "$model" --iip "$iip"
"$py" -m unittest discover -s tests -p test_nikon_live.py
```

Next: what selects the stale descriptor before an otherwise current
develop, and can the native active-record route retain verified color
without this private queue?

<details>
<summary>Evidence graph · Live diagnostic RAW to guest MOV without pre-roll</summary>

<!-- research-graph -->
```json
{
  "id": "exp.nikon-live-recording",
  "label": "Live diagnostic RAW to guest MOV without pre-roll",
  "anchor": "nikon-live-recording",
  "runs": {"C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"}, "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"}},
  "scripts": ["scripts/check_nikon_live.py", "scripts/check_nikon_restart.py", "scripts/relink_nikon_live.py", "scripts/run_nikon_live.py", "scripts/run_nikon_ddc.py", "scripts/check_nikon_preroll.py", "scripts/check_nikon_fidelity.py", "scripts/check_nikon_live_color.py", "scripts/check_nikon_native_avc.py", "scripts/check_nikon_lineage.py", "scripts/check_w8_full_movie.py", "scripts/check_nikon_cold.py"],
  "conditions": "Original Off admission after HPD disconnect. Single-slot model, FE55 N-Log calibration, fresh RAW at every synchronous IDR. 60, 300, two START/STOP cycles; 360 on C1.70.",
  "limits": "Not stock N-Log. Off exposure, synthetic scene, 8-bit model, partial CTTS. Measure host quit independently from MOV closure; older runs without exit codes remain host BLOCKED.",
  "nodes": [
    {"id": "claim.nikon-live-calibration", "label": "Separate developer and IIP match the complete selected N-Log FE55 Y/C and W1 before disconnection.", "builds": ["C1.70", "C1.62"], "evidence": ["emulated"], "hypothesis": "supported"},
    {"id": "claim.nikon-live-continuity", "label": "The original MOV writer publishes 60 and 300 consecutive unique current-RAW diagnostic samples, with all decoded frames matching and exact coded PCM duration.", "builds": ["C1.70", "C1.62"], "evidence": ["emulated"], "hypothesis": "supported"},
    {"id": "claim.nikon-live-extended", "label": "The same current-RAW path also sustains 360 consecutive pictures in one MOV.", "builds": ["C1.70"], "evidence": ["emulated"], "hypothesis": "supported"},
    {"id": "claim.nikon-live-restart", "label": "Two record cycles in one cold guest yield two files with 60 and 30 distinct fresh inputs and no cross-cycle reuse.", "builds": ["C1.70", "C1.62"], "evidence": ["emulated"], "hypothesis": "supported"},
    {"id": "question.nikon-live-native", "label": "Can the active stock route retain verified N-Log pixel processing without a separate developer and queue?", "builds": ["C1.70", "C1.62"], "evidence": ["unverified"], "hypothesis": "open"}
  ],
  "edges": [
    ["claim.nikon-live-calibration", "depends_on", "claim.nikon-live-color-raw"],
    ["claim.nikon-live-continuity", "depends_on", "claim.nikon-live-calibration"],
    ["claim.nikon-live-continuity", "depends_on", "claim.nikon-preroll-transition"],
    ["claim.nikon-live-continuity", "depends_on", "claim.nikon-native-avc-payload"],
    ["claim.nikon-live-continuity", "depends_on", "claim.nikon-live-verifier-clock"],
    ["claim.nikon-live-extended", "depends_on", "claim.nikon-live-continuity"],
    ["claim.nikon-live-restart", "depends_on", "claim.nikon-live-continuity"],
    ["question.nikon-live-native", "depends_on", "claim.nikon-live-continuity"]
  ]
}
```
</details>
