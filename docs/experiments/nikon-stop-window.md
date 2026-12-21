<a id="nikon-stop-window"></a>
# STOP: the response fork precedes extraction of 42

**C1.70 PASS; C1.62 PASS** for the paired experiment, **not** for
all closures. Emulated, master base 10020000. Hardware NO-GO.
Parent [sender and flag service](nikon-ready-source.md) ca7b9d50.
No forced OPEN, new reply or guest change.

## Clock floor regression

The prior clocks() allowed the next GR start or active GE end
500 µs **before** an observed GF. Both counterexamples reproduced
on d58ba6c. GR, GF actual time and GE must now be nondecreasing;
equal time is valid, GA deadlines are not observations. Two bad
orders rejected and both equality controls accepted. Original single,
paired and fine grids (14 / 12 captures), six C/D/F25 source pairs,
all ten window pairs and both historical D replays: identical reports,
C1.70 and C1.62 PASS. No timing or closure finding changed. Run the
parent stage-grid and ready-source replays plus the commands below
and test_nikon_stage_grid.py. No new guests needed for this correction.

## Matched intervention

Prediction: if a request must find delivery already extracting
04190042 or nested on A6.80 to defer service until delivery, moving
A5.40 ahead of extraction should advance the reply and prevent close.
**Refuted at 31801 on each build.** Moving it ahead of the earlier
wake instead separates the observed outcomes. This perturbs the
timed reply deadline, **not** a single internal flag in isolation.

First replayed the old C/D/31825 source pairs, then the original
stage grids; both builds PASS. Keep single, two-slot, 25 ms and new
grids separate. Millisecond input maps to ns; GA/GF verify **all**
deadlines and one active timer. Fixed slots 31800,31801,31802,31825,
31900 ms on every guest. Original early FHD30, HDMI 10-bit request,
HPD 22.5 s, REC 25/38 s, horizon 48 s. Compare the waits ELF to
source for each setting: RR digest, GP/GT/XP/GR/GE records, parent
projection, inputs and outputs. Across adjacent settings compare
each observer separately up to the earlier active timer, including
all actual pre-timer events, excluding only the checked GA plan.
Ten pairs PASS. Excluded attempts on C1.62: six host quit resets,
one truncated JSON, two pre-intervention drifts (waits 31801,
source 31825); replaced with fresh whole guests. Never splice runs.
A CPU1 snapshot can see the one-slot head change before CPU0 BLX;
require exact occupancy, an acknowledged slot and its actual dispatch.

## Result

Times in ms **after 31 s**, lower RR bounds rounded to 0.001 ms,
C1.70 / C1.62. A5.40 at 801.379–801.387 / 801.375–801.385 ms
(envelope including 800). Use non-overlapping RR intervals, then
ordered records within one guest, else UNKNOWN. The event ledger
records both bounds and original line indices. A5=010001A5,
A6=010001A6. Values in the event path are hex.

| Active | Wake for 42 | Extraction | Park A6.80 | Service 40 | A6.10 store | First close (s) |
|---|---|---|---|---|---|---|
| 800 | 800.345 / 800.285 | 800.887 / 800.585 | 800.887 / 800.685 | 854.962 / 854.285 | 854.962 / 854.285 | 32.014638 / 32.013474 |
| 801 | 801.325 / 801.285 | 801.687 / 801.860 | 801.787 / 801.885 | 854.987 / 856.660 | 854.987 / 856.685 | 32.014172 / 32.013666 |
| 802 | 802.287 / 802.385 | 802.762 / 802.685 | 802.887 / 802.785 | 801.387 / 801.460 | 801.387 / 801.485 | none |
| 825 | 825.287 / 825.285 | 825.687 / 825.685 | 825.787 / 825.685 | 801.387 / 801.460 | 801.387 / 801.485 | none |
| 900 | 900.328 / 900.324 | 900.687 / 900.860 | 900.787 / 900.885 | 801.387 / 801.460 | 801.387 / 801.485 | none |

- 800: **after** park. 801: 42 linked, A5.10 already woke delivery
  C2C208D0, ready (state 1), **before** its installation, return,
  extraction and park. Same flag, mask 1FF, mode 21, prior wake
  result 10; the pending 40 does not create another wake. In both:
  deliver → receive → callback12 → ROM0C → service **1C0** →
  A6.10 → follow return → helper exit → ready put/get → prepare →
  stage6 → ROM08. ROM 11:9→6, 0C:6→8, 10:8→9, 08:9→14 decimal
  state. Close/MOV/PCM PASS, 150 coded / 149 presented, 240240
  stereo samples at 48 kHz. No inference from MOV alone about pixels.
- 802/825/900: **40** serviced and answered before linking 42.
  Movie sees immediate success only on 170; real short park on 162.
  Follow return → helper exit → ready put/get → prepare → stage6 →
  ROM08 all before deliver → receive → callback12 → ROM0C.
  11:9→6, 08:6→6, 0C:6→8; no 10 through decision. No close by
  48 s (FAIL), MOV/PCM BLOCKED. Independent completion-order check
  PASS in all ten. #90 readiness predictor **FAIL** at 802 and
  825 on each build, PASS otherwise. No old-grid substitution.
- Resolution: 800→801 inverts extraction **and** park without flipping
  outcome. 801→802 flips reply order and outcome without flipping
  extraction. Linking, signal, wake and ready remain inseparable by
  this intervention. Do not assign causal necessity to one of them.

## Historical D: why does ready work wait?

Rechecked D on its own two-slot schedule. CPU0 worker C2C165F8
(0100001B) is off-CPU on 01000139, mask 4, mode 0, timeout 3000,
across the CPU1 copy. Same object, stack, wait return context,
post-RX signal, wake, ready and first installation; no intervening
installation. CPU1 posts the prepare callback into slot 12 at
depth 13. Only after resume do slots 0–11 dispatch ahead of it.
Put→get **66.800–66.900 / 67.025–67.100 ms**; copy→wake
66.375–66.437496 / 66.500–66.537496; resume→dispatch
0.350–0.450 / 0.450–0.550. Most of the time the worker is asleep,
not executing the twelve jobs. W31900 independently shows the
same wait and depth. Do not add concurrent task waits. Durations
of the later 100/200 setters are outside this experiment.

## Replay

Use the parent's two pinned ELFs and setup. For each build and
W31800/W31801/W31802/W31825/W31900 run run_nikon_stage_grid.py
BUILD MASTER UPSTREAM OUTPUT FACTORY ARM LEVEL once per level
(waits/source), using the stage-grid key and sibling log layout.
Keep the historical D directory separate.

    python3 scripts/check_nikon_stop_window.py C1.70 "$GRID" "$MASTER170" "$OLD"
    python3 scripts/check_nikon_stop_window.py C1.62 "$GRID" "$MASTER162" "$OLD"
    python3 -m unittest discover -s tests -p test_nikon_stop_window.py

Controls: ambiguous RR, wrong grid, pre-window drift, unpaired
dequeue, wrong slot/count/CPU and inconsistent pending wake rejected.

<!-- research-graph -->
```json
{
  "id": "exp.nikon-stop-window",
  "label": "STOP: the response fork precedes extraction of 42",
  "anchor": "nikon-stop-window",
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
    "scripts/check_nikon_stop_window.py",
    "scripts/check_nikon_ready_source.py",
    "scripts/check_nikon_stage_grid.py",
    "scripts/run_nikon_stage_grid.py",
    "scripts/check_nikon_hold_origin.py"
  ],
  "conditions": "48 s FHD30 cold guests, identical five timer slots; five pairs per build. Historical D rechecked separately.",
  "limits": "1 ms intervention; RR bounds and in-guest record order only. No duration attribution for 100/200 or physical timing.",
  "nodes": [
    {
      "id": "claim.nikon-stop-park",
      "label": "Extraction of 42 and parking on A6.80 before the bit-40 request are necessary for the delayed reply and closure.",
      "hypothesis": "refuted",
      "evidence": [
        "emulated"
      ]
    },
    {
      "id": "claim.nikon-stop-window",
      "label": "On both builds the inversion relative to the 42 wake, not extraction, separates the two outcomes at 31801/31802 ms on this grid.",
      "hypothesis": "supported",
      "evidence": [
        "emulated"
      ]
    },
    {
      "id": "claim.nikon-stop-worker",
      "label": "In historical D the posted readiness work is behind twelve jobs on a CPU0 worker asleep on 01000139 mask 4 until RX.",
      "hypothesis": "supported",
      "evidence": [
        "emulated"
      ]
    },
    {
      "id": "question.nikon-stop-subms",
      "label": "Can a matched schedule separate linking 42 from the A5 wake and ready insertion?",
      "hypothesis": "open",
      "evidence": [
        "unverified"
      ]
    },
    {
      "id": "claim.nikon-stop-clock",
      "label": "Actual GR/GF/GE time never decreases in the rechecked grids, including the ten window pairs.",
      "hypothesis": "supported",
      "evidence": [
        "emulated"
      ]
    }
  ],
  "edges": [
    [
      "exp.nikon-stop-window",
      "depends_on",
      "exp.nikon-ready-source"
    ],
    [
      "claim.nikon-stop-park",
      "depends_on",
      "claim.nikon-ready-identity"
    ],
    [
      "claim.nikon-stop-clock",
      "depends_on",
      "exp.nikon-stop-window"
    ]
  ]
}
```
