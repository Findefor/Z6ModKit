<a id="nikon-flag-result"></a>
# STOP: stored wait result versus the live A5 flag

**C1.70 PASS; C1.62 PASS for observation**, not for all closures.
Static + emulated; master runtime base 10020000. [Earlier matched
window](nikon-stop-window.md) retained unchanged. Hardware NO-GO.

## Where is the returned word selected?

[T-Kernel eventflag.c](https://github.com/tron-forum/tkernel_2/blob/5778f619bdb354443551888dc2e9aa191e684da8/kernel/tkernel/src/eventflag.c#L210-L238)
is a comparison method, not identification of the Nikon kernel. If
return rereads the live flag, changing A5 before install should change
the result. Instead, both builds store a separate word:

- TCB C2C208D0, ID 010000DC. The wait passes R2=SP=C53CC800,
  system top minus 8. At wake, TCB+4C points there. ARM LDR R2
  at 10111214 / 101111E0, STR R1,[R2] at 10111218 / 101111E4,
  then BL at 1011121C / 101111E8. The first direct result reading
  is **at BL, after STR**. Ready is observed at 10111220 / 101111EC,
  before the subsequent clearing path. The sampled GP waiter is not
  the RK setter. Bind both observations to their run and call frame.
- For immediate satisfaction, R10 points to the same slot. Observe
  before STR R3,[R10] at 10111640 / 1011160C and again at result.
  The return path loads [SP] at 1035C958 / 1035BA04. Check R0 and
  memory independently at the next BLX. Live A5 is C2C3AC88+14,
  object ID 010001A5. A5 wait mask 1FF, mode 21. Hex throughout.
- The **10 first** path shows 10 at wake, READY, install and return,
  while live A5 has become 40 at install and return. That 40 remains
  pending. The next immediate result is **1C0**: after the 40 setter
  (LR 10390C7B / 1038FF67), 100 and 80 from task C2C1F568
  (LR 1038D68F / 1038C97B and 10390D25 / 10390011) produce
  40→140→1C0. Before the immediate STR the old slot is 10.
- **40 first** has two observed continuations. If live=10 at return,
  the next wait takes 10 immediately. If live=0, the task waits
  again with the old 40 still present; a later wake supplies 10.
  Both then read 180, not 1C0. No continuous store watch or hardware
  timing claim; unchanged means unchanged at the sampled boundaries.

## Fixed deadline experiment

Repeat the old ten pairs strictly; old source alone can reconstruct
registers but has **UNKNOWN** direct slot evidence. On the old W
plan add only MK at existing RK and GP sites for 31801/31802 ms.
For U, schedule the five slots below in **every** guest, one real
09:03 push, four no-ops. Unchanged early FHD30, HDMI 10-bit request,
HPD 22.5 s, REC 25/38 s, horizon 48 s. Unit is the scheduled push,
not a timestamp of the flag operation. No automatic reply or forced
OPEN. Count each run separately.

| Active U (µs) | C1.70 | C1.62 |
|---:|:---:|:---:|
| 31801000 | A | A |
| 31801025 | B | C |
| 31801050 | B | C |
| 31801075 | C | C |
| 31802000 | D | D |

A: link → signal → wake 10 → ready → request 40 → set 40 → install.
B: request 40 → link → signal → wake 10 → ready → set 40 → install.
C: request 40 → set 40 → wake 40 → ready → link → signal → install.
D: request 40 → set 40 → wake 40 → ready → install → return → link.
A and B give 10 then 1C0. C is 40 then immediate 10; D is 40 then
blocked-wait 10. C1.70 U25/50 **refute request-before-link as a
sufficient predictor**. Even the 40-first outcome can coexist with
a later 10 before install. The event that actually sets the flag,
not the request site, separates the observed cases.

A/B: event 08 is 9→14; close by 48 s PASS, MOV 150 coded / 149
presented, cadence 1001/30000, PCM 240240 stereo samples at 48 kHz,
16-bit PASS. C/D: 08 is 6→6, close FAIL, MOV and PCM BLOCKED.
Keep this separate from other experiments' audio-duration failures.
At U2000 the flag can already be set *before* that arm's push; do
not infer that the eventual packet caused the earlier request.

The adjacent unlike pairs are U50/75 (C1.70) and U00/25 (C1.62),
25 µs apart. The checked prefixes before those first different GF
callbacks contain 61249 / 118424 and 60775 / 113526 lines
(waits / mask). Compare complete RR intervals (31.4–32.4 s observer
window), prior events including GP/GT in place, input and output
digests and ROM visits within each pair. The two observers differ
only by extra RK/RT/MK records in that comparison; exclude elapsed
host time. For adjacent arms omit the separately verified GA plan,
not earlier no-op callbacks. Check exact GA/GF/XQ nanoseconds, RX
identity and the absence of competing packets.

Do not pool W and U: even the same deadline changes RR interleaving
when no-op timers move. See the pinned [icount model](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/icount-deterministic.patch#L31-L40).
These are adjacent *interventions*, not a threshold or a duration of
the critical section. No measured first combined 50 or competing
set between link and signal. Their synthetic controls are accepted
by the collector. Separating link, signal, and the precise moment of
selection before the observed store is still open.

Both builds on W31801 follow A, W31802 follow D. The four W mask
guests also match their earlier source projections after removing MK.
In total 24 new whole guests (20 U, four W), four prior W waits
controls, **14/14 pairs** and ten adjacent prefix comparisons PASS.
No new guests excluded. Six closes PASS and eight FAIL at the horizon;
the latter have no completed MOV/PCM to validate. No inference from
the missing media about an eventual close beyond the observation.

## Reproduce

Use the [stage grid](nikon-stage-grid.md) pinned offline build,
relink_nikon_exmcu.py mask, and the existing waits ELF. For each
build and active U suffix above, run run_nikon_stage_grid.py BUILD
MASTER UPSTREAM OUTPUT FACTORY ARM LEVEL once for waits and once
for mask. For W31801/02 pair the prior waits run with mask.
Keep the sibling .log including terminal manifest. Commands:

    python3 scripts/check_nikon_stop_window.py C1.70 "$GRID" "$MASTER170" "$OLD"
    python3 scripts/check_nikon_flag_result.py C1.70 "$SOURCE_LOG" --sha256 "$PIN"
    python3 scripts/check_nikon_mask_grid.py C1.70 U31801050 "$W50" "$K50" "$MASTER170" \
      --next-arm U31801075 --next-waits "$W75" --next-mask "$K75"
    python3 -m unittest discover -s tests -p 'test_nikon_*grid.py'
    python3 -m unittest discover -s tests -p test_nikon_flag_result.py

Repeat for C1.62, including U31801000→U31801025. Collection PASS
describes complete first-result observations, **not agreement**;
inspect selected, sampled_store, slot_stability and returned. Missing
observations are UNKNOWN; malformed clocks and identities are FAIL.
Tail waits can be incomplete at the window boundary. Regression
controls include wrong ID/stack/mode/slot, substituted task table,
clock reversal, displaced GP, partial MK, changed slot, swapped grid,
self-pair, timer unit, and adjacent prefix change. No timestamps joined
across guests. Prior excluded attempts remain in the W audit.

<!-- research-graph -->
```json
{
  "id": "exp.nikon-flag-result",
  "label": "STOP: stored wait result versus the live A5 flag",
  "anchor": "nikon-flag-result",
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
    "scripts/check_nikon_flag_result.py",
    "scripts/check_nikon_mask_grid.py",
    "scripts/check_nikon_stage_grid.py",
    "scripts/check_nikon_hold_origin.py",
    "scripts/check_nikon_ready_source.py",
    "scripts/run_nikon_hold_origin.py",
    "scripts/run_nikon_stage_grid.py",
    "scripts/relink_nikon_exmcu.py"
  ],
  "conditions": "48 s FHD30 HPD 22.5. Independent W and U grids. Separate old wait/source replay.",
  "limits": "Result sampled after STR, not an instruction timestamp. No inference of physical timing or continuous stability.",
  "nodes": [
    {
      "id": "claim.nikon-flag-word",
      "label": "Both builds: the wake path stores the selected mask before releasing the waiter. The 10 survives later live 40 at every sampled boundary through return.",
      "hypothesis": "supported",
      "evidence": [
        "static",
        "emulated"
      ]
    },
    {
      "id": "claim.nikon-flag-late",
      "label": "The returning waiter always takes the current live A5 rather than the stored mask.",
      "hypothesis": "refuted",
      "evidence": [
        "emulated"
      ]
    },
    {
      "id": "question.nikon-flag-choice",
      "label": "Can an unmodified interleaving put the competing setter between linking 42 and the selected store?",
      "hypothesis": "open",
      "evidence": [
        "unverified"
      ]
    },
    {
      "id": "claim.nikon-flag-request",
      "label": "A competing 40 request site before link is sufficient for 40 first on the U grid. C1.70 U25 and U50 contradict it.",
      "hypothesis": "refuted",
      "evidence": [
        "emulated"
      ]
    }
  ],
  "edges": [
    [
      "exp.nikon-flag-result",
      "depends_on",
      "exp.nikon-stop-window"
    ],
    [
      "claim.nikon-flag-word",
      "depends_on",
      "claim.nikon-stop-window"
    ],
    [
      "claim.nikon-flag-late",
      "depends_on",
      "exp.nikon-flag-result"
    ],
    [
      "question.nikon-flag-choice",
      "depends_on",
      "exp.nikon-flag-result"
    ],
    [
      "claim.nikon-flag-request",
      "depends_on",
      "exp.nikon-flag-result"
    ]
  ]
}
```
