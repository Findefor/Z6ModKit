<a id="nikon-stage-grid"></a>
# What actually overtakes delivery of 0x04190042?

**C1.70 PASS; C1.62 decisive regression PASS** for the measured
discriminator, not for every recording. **Hardware NO-GO.** No new
reply, forced OPEN or firmware change. This extends [#90](nikon-exmcu-phase.md)
at `7920e156e093c7cc957bf1c917bd55e26390eda2` via the dispatch checks at
`1c21ad46b3f95da488fa08462d3e143e1e76918a`. Evidence is **emulated**
with **static** call-site and ROM checks. The host gives execution
intervals; event order inside one interval is **log order**, not an
interpolated clock.

**First established mechanism.** The delivery task is signaled and
actually removes the node **before** the event-8 lookup even in the
non-closing cases. The later call is not a delayed dequeue. Between
removal and the indirect call this task runs a path with six waits on
another flag. Meanwhile a different task can drain the readiness and
stage jobs. The first state discriminator is which event reaches the
same ROM table in state 6: callback event 0C or stage event 08.
The input changes both the delivery timeline and CPU1 readiness.
The observations do not make a single wait, reply or vCPU switch the
sole cause of that change.

## Test one timer independently of the payload

All cold boots request FHD30 Off HDMI 10-bit, lever 20, HPD 22.5,
REC 25/38, end 48 s. A and B have only the real 09:03 timer at
31.8 or 31.9 respectively. C and D arm **both** in that order before
execution. C sends at 31.8, D at 31.9. The other callback logs its
deadline and returns before the packet/IRQ path. All actual fires equal
their scheduled times. Each input manifest normalizes back to the
pinned #90 digest by undoing just the target push and probe options.

The [pinned scheduler](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/icount-deterministic.patch#L31-L52)
uses deadline-dependent slicing. Actual icount `shift=3,sleep=off`;
`QEMU_ICOUNT_RR_QUANTUM` unset (manifest null), effective quantum 0
on every run. GR/GE bracket vCPU execution with budgets and exit codes
for starts in [31.4,32.4) s, not the whole boot. Same-core re-entry
is not a switch. Counts below are runs / switches.

| Build | A | B | C | D |
|---|---:|---:|---:|---:|
| C1.70 | 48476 / 48453 | 47677 / 47667 | 48468 / 48445 | 47667 / 47657 |
| C1.62 | 48537 / 48514 | 47702 / 47692 | 48566 / 48543 | 47687 / 47677 |

First differing vCPU budget (CPU0; zero-based run, ns):
C1.70 A/C 24757 at 31899986656 and B/D 20010 at 31799986656,
6250→834. C1.62 A/C 24551 at 31899984928 and B/D 19924 at
31799984928, 6250→942. **Before** the empty callback. First differences
after stripping grid probes are wire TX clocks: C1.70 XQ558
31903214152→31903334504 and XQ550 31827929488→31828029480;
C1.62 XQ554 31902405800→31902699120 and XQ550
31820924928→31821066464. On C1.70 even XP order changes
(A/C XP8587 and B/D XP8445). Neither contrast flips delivery vs 08
or file closure. Do not equate this with identical traces.

C/D differ first at the 31800000000 real vs empty fire (XQ550 due
only on C). RR first differs **afterwards**, at 31801286656
(20070, 2926 vs 2424) / 31801284928 (19984, 5019 vs 5022).
The difference persists with identical deadlines. The mere presence
of the timer does not explain the two outcomes.

## Queue, execution and state evidence

All PCs below are runtime, C1.70 / C1.62, master load base
`0x10020000`. Rechecked separately. One table row is one guest;
no event is borrowed from a sibling. Values are **ms after 31 s**,
rounded lower bounds of RR intervals except actual wire RX.
C/D here use the extended waits probe; F25 means the separate
five-deadline 31825 run.

| Build / arm | RX | resume | link | removed | CPU1 ready | ready post | get4 | stage5 | ROM8 | receive |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 170 C | 800.097 | 800.187 | 800.287 | 800.887 | 885.374 | 894.537 | 894.687 | 895.387 | 895.587 | 854.887 |
| 170 D | 900.097 | 900.187 | 900.287 | 900.887 | 833.337 | 833.737 | 900.787 | 901.162 | 901.322 | 954.887 |
| 170 F25 | 825.066 | 825.187 | 825.287 | 825.787 | 833.437 | 833.937 | 834.187 | 834.387 | 834.687 | 881.087 |
| 162 C | 800.096 | 800.185 | 800.285 | 800.585 | 884.235 | 894.335 | 894.385 | 895.085 | 895.285 | 854.085 |
| 162 D | 900.096 | 900.185 | 900.285 | 901.060 | 833.235 | 833.635 | 900.785 | 900.985 | 901.185 | 955.985 |
| 162 F25 | 825.096 | 825.185 | 825.285 | 825.685 | 833.235 | 833.735 | 833.885 | 834.053 | 834.685 | 881.085 |

- The post at 10390B66 / 1038FE52 passes the payload to the
  C21DE2C0 / C21DB680 linked queue. Four bytes later observe the
  returned node, head=tail, count 1, payload, code and receive target.
  Signal 10 on object C21DE254 / C21DB614. Full flag 010001A5,
  mask 1FF, mode 21 (hex), TCB C2C208D0 ID 010000DC. Check the
  216-byte TCB table and saved stack, not a low index alone. Kernel
  1011121C / 101111E8 and +4 show state 2→1. Execution is independently
  witnessed at wait return 1035C95A / 1035BA06 on the current TCB
  (system top−8), not inferred from ready. This is not an exact
  scheduler dispatch timestamp.
- Bind that node generation (guest, post ordinal, node and payload)
  through the observed queue snapshots, pop 10390712 / 1038F9FE,
  return +4 with the same payload and empty queue, BLX
  10390792 / 1038FA7E and receive 1031DF24 / 1031D5B0. In C/D
  link→removal is under 0.8 ms, removal→BLX is **53.45–54.98 ms**.
  No claim of continuous memory observation between probes.
- Same current task at 1035D398 / 1035C440: full ID **010001A6**,
  mode 1, masks **80, 20, 400, 100, 200, 40** (hex). All 72
  call/wake/ready/return sequences in 12 wait-probed boots agree.
  For C/D the 100 and 200 waits account for about 44–46 ms together.
  A sparse task poll alone missed the short 20 and 400 waits.
- CPU0 work ring C23D9F14 / C23D7274 has base +24, stride 92,
  capacity 60 and mutex 01000048. Check post, copy return,
  head/count, callback, argument and actual address at dispatch.
  Do not assume a post is already copied. On C1.62 fine 31800
  GP920–925 a CPU1 insertion becomes visible before its return
  across another CPU0 post. Pending tail jobs are not counted as gets.
  In C the readiness copy is depth 1, slot 15, with ≤0.172 ms
  post→dispatch; in D it is depth 13, slot 12, 66.8–67.1 ms.
  The subsequent 42 callback uses slot 13 in C and 21 in D, depth 1,
  dispatched within 0.09 ms. That callback was not waiting for 54 ms.
- The common CPU1 source 43040109 and helper enter around 31.705.
  Every 0208 TX/RX and packet ID in the window is retained separately.
  In C1.70 F25 reply 135 at 31.833325312 follows target RX; C1.62
  F25 reply 134 at 31.821265896 **precedes** it. Both reach the same
  non-closing result. In C1.62 C the next 0208 reply after target RX
  is only at 31.902894376, after readiness. These are timelines, not
  proof of an 0208 trigger. Next instrument returns inside the CPU1
  helper, keeping the timer grid and distinguishing concurrent work.

## Strong counterexample and file outcomes

C on both builds: 11:9→6, 0C:6→8, **10:8→9**, 08:9→14, then 41
and completion. D and F25: 11:9→6, **08:6→6**, only then 0C:6→8.
All observed transitions checked against the matching master's ROM.

**F25** disproves the extension of #90's readiness predictor.
Resume precedes the readiness post and the node is already out.
Yet the stage handler runs while the delivery task waits on 80.
ROM8 at 31834686656–31834736656 / 31834684928–31834734928 ns
precedes the corresponding wake at 31834986656–31835036656 /
31834784928–31834834928. The old classifier reports
`FAIL: changed readiness order` on both (also the paired minimal
observers); event-chain replay independently passes. Do **not**
generalize that wait overlap: in D on C1.62 and fine 31850 on
C1.70 ROM8 occurs **before** entry to wait 80. The common late
interval is after removal and before BLX.

| Arm | First close C1.70 / C1.62 (s) | MOV | PCM | counted AVC arm/sync; end |
|---|---|---|---|---|
| A | 32.014271488 / 32.013735936 | PASS | PASS | 6/650; absent |
| C | 32.014237512 / 32.013366176 | PASS | PASS | 6/650; absent |
| B, D | FAIL through 48 | BLOCKED | BLOCKED | 6/651; absent |
| fine 31800 | 32.013895048 / 32.013669936 | PASS | PASS | 6/650; absent |
| fine 31825, 31850 | FAIL through 48 | BLOCKED | BLOCKED | 6/651; absent |
| fine 31875, 31900 (C1.70 only) | FAIL through 48 | BLOCKED | BLOCKED | 6/651; absent |

MOV PASS = structure, 150 coded at 1001/30000, 149 presented;
PCM PASS = stereo 16-bit 48 kHz, 240240 samples (5.005 s coded).
Neither establishes fresh pixels. Both AVC channels have complete
counters but no end marker, **even when the file closes**. No interval
between tested times is classified by interpolation.

## Method provenance and reproduction

Two distinct GPL-2.0 repositories, methods only. On main
[new-Beginner/z62_qemu, observe_registry](https://github.com/new-Beginner/z62_qemu/blob/1a79b9dbdc7bef89f942baf0335b80cb6ba47e71/src/harness/expeed_task_observer.py#L195-L305)
separates wait state and context; its [C1.70 master](https://github.com/new-Beginner/z62_qemu/blob/1a79b9dbdc7bef89f942baf0335b80cb6ba47e71/docs/NATIVE-v0.0.2.md#L24-L29)
matches. On main [new-Beginner/z62-qemu, context](https://github.com/new-Beginner/z62-qemu/blob/33c4cb609e3c088f22e1feb2cbfa92cd937c79c9/tools/trace_z62_capture_queue.py#L15-L39)
suggests observing queue headers. No external binaries, addresses
or physical conclusions imported. See [registry](../nikon/external.json).

Follow the [parent mounts and build](nikon-exmcu-phase.md#reproduction-and-falsification),
network disabled, board pin 663416a2eebf9ea67c6e4fd3bfe5e05606525975.
Use the [incremental grid](../../patches/nikon-stage-grid.patch) and
[wait probes](../../patches/nikon-stage-waits.patch) under
[upstream terms](../../patches/COPYING). Both clean relinks matched
byte for byte. Grid SHA-256
`28fd90553f625c60c250cac3f4533e7cfb75d1c1692b202889d7377cfa3976b0`;
waits `ab85d9460a46cf0f4503b5e59db52d4c8a0229bb99e6ecf40ff2d6f93f2d9304`.

```sh
# Separate empty output subtrees, same /opt read-only Linux build.
python3 /tools/relink_nikon_exmcu.py grid
python3 /tools/relink_nikon_exmcu.py waits
# One fresh /out per cell. QEMU points at the matching ELF.
python3 /tools/run_nikon_stage_grid.py "$build" /master /vendor /out/replay /factory "$arm" "$level"
# On host, depth contains #90 d318-N and d319-N. Keep sibling <name>.log files.
"$py" scripts/check_nikon_stage_grid.py "$build" "$root" "$depth" "$master" --fine > "$report"
"$py" -m unittest discover -s tests -p 'test_nikon_stage_grid.py'
```

Name = prefix + arm + N (170 or 162). Grid ELF: tasks (empty prefix)
A–D, minimal (m) C/D and 31825. Waits ELF: waits (w) C/D, 31800,
31825, 31850 on both; also 31875, 31900 on C1.70. Every fine guest
arms all five deadlines. 26 accepted cold runs. Two first attempts
had host quit errors **FAIL** after the 48 s marker (C1.62 wC reset,
C1.70 w31900 malformed QMP reply). Kept separately, reran from cold;
no splicing or suppression of host failures.

No extra pauses. A/B reproduce strict original depth projections.
For C/D compare minimal, tasks and waits; for F25 compare minimal
and waits. Require identical RR intervals and exits, projected guest
trace, media, DDC and event files at the same schedule. Negative
controls cover a wrong deadline or core, duplicate timer, missing
totals, flag generation, contradictory wait state, changed setter,
slot, payload, observer drift and self-comparison. Host tests preserve
all 101 millisecond values and original schedules. Private JSON keeps
per-guest hashes, zero-based post-case lines, clocks, work jobs and
per-channel evidence. No hardware handoff.

<!-- research-graph -->
```json
{
  "id": "exp.nikon-stage-grid",
  "label": "Timer grid, delivery task and CPU0 queue at stage 6",
  "anchor": "nikon-stage-grid",
  "runs": {
    "C1.70": {
      "module": "eg1850_mas_01700",
      "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4",
      "status": "PASS"
    },
    "C1.62": {
      "module": "eg1850_mas_0162a",
      "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b",
      "status": "PASS"
    }
  },
  "scripts": [
    "scripts/check_nikon_stage_grid.py",
    "scripts/run_nikon_stage_grid.py",
    "scripts/run_nikon_hold_drain.py",
    "scripts/check_nikon_exmcu_phase.py",
    "scripts/nikon_exmcu_fifo.py",
    "scripts/relink_nikon_exmcu.py",
    "scripts/run_nikon_hold_origin.py",
    "scripts/check_nikon_hold_origin.py"
  ],
  "conditions": "Cold FHD30 Off 10-bit request, lever 20, HPD 22.5, REC 25/38, end 48; two-slot and separate five-slot timer grids.",
  "limits": "Scheduler intervals, measured task and queue sites only. No timing threshold, native camera inference, auto-reply or synchronization across guests.",
  "nodes": [
    {
      "id": "claim.nikon-stage-grid",
      "label": "The extra empty timer alone reverses the order of delivery and event 8 in either paired control.",
      "hypothesis": "refuted",
      "evidence": [
        "emulated"
      ]
    },
    {
      "id": "claim.nikon-delivery-waits",
      "label": "On C/D and 31825 the task removes 42 before event 8 and runs six other-flag waits before deliver.",
      "hypothesis": "supported",
      "evidence": [
        "static",
        "emulated"
      ]
    },
    {
      "id": "claim.nikon-stage-work",
      "label": "CPU1 readiness and the post-receive callback enter a distinct 60-slot CPU0 work ring, not the linked delivery queue.",
      "hypothesis": "supported",
      "evidence": [
        "emulated"
      ]
    },
    {
      "id": "claim.nikon-stage-predict",
      "label": "Resuming before the readiness copy suffices for file closure through 48 seconds.",
      "hypothesis": "refuted",
      "evidence": [
        "emulated"
      ]
    },
    {
      "id": "question.nikon-stage-source",
      "label": "What moves CPU1 readiness between the common helper entry and readiness value three? Separate each 0208 response from other concurrent work.",
      "hypothesis": "open",
      "evidence": [
        "unverified"
      ]
    }
  ],
  "edges": [
    [
      "exp.nikon-stage-grid",
      "depends_on",
      "exp.nikon-exmcu-phase"
    ],
    [
      "claim.nikon-stage-grid",
      "depends_on",
      "claim.nikon-exmcu-order"
    ],
    [
      "claim.nikon-delivery-waits",
      "depends_on",
      "claim.nikon-stage-bind"
    ],
    [
      "claim.nikon-delivery-waits",
      "depends_on",
      "question.nikon-exmcu-delivery"
    ],
    [
      "claim.nikon-stage-work",
      "depends_on",
      "claim.nikon-exmcu-stage4"
    ],
    [
      "claim.nikon-stage-predict",
      "depends_on",
      "claim.nikon-stage-work"
    ],
    [
      "claim.nikon-stage-predict",
      "depends_on",
      "claim.nikon-delivery-waits"
    ],
    [
      "question.nikon-stage-source",
      "depends_on",
      "claim.nikon-stage-predict"
    ]
  ]
}
```
