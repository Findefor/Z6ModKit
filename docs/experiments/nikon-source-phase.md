<a id="nikon-source-phase"></a>
# Where the diagnostic N-Log source first stops being current

**C1.70 PASS; C1.62 verification PASS.** The 16-position C1.70 mask
reproduces; its restriction to one phase **does not transfer** to C1.62.
Evidence: `emulated`, with the W8 address rejection rule checked in model
source (`static`). This is diagnostic pre-recorded W1, not internal live
N-Log or a sensor/firmware fault claim. No new guest or hardware execution.

## Fixed discriminator

Freeze one-based source indices 3, 11, 15, 19, 23, 27, 31, 35, 39,
43, 47, 55, 59, 67, 71, 79 of the [two-guest movie](nikon-movie-bridge.md).
The other phase-3 indices 7, 51, 63, 75 are positive freshness controls;
all other phases are checked, not searched for a better fit. Index `i`
is FE `42+i`, develop `45+i`, channel-0 IIP turn `42+i`. The first 60
must also produce the same held generations, W1 input hashes and VCLs
in the [single-guest pre-roll](nikon-preroll.md), not just the same count.

A missing FE or develop would precede any W8 choice. If the selected
W8 matches the current develop and the complete read footprint, a
later W1 or AVC explanation is still possible. If it does not, check
whether the model rejected the W8 or completed W1 using a foreign
footprint. The discriminator is the **actual last job-9 MMIO write to
that row** and its consumption, not the global latest value, alignment
in isolation or the decoded frame's appearance.

## C1.70: per-position witness

All 81 FE callbacks have distinct RAW hashes, use the same observed
FE mirror 2 / RAW address `8448DC00`, and have a paired develop and two
complete, disjoint current stores. Bases are Y/C `EDB82C00/ EDEC5020`
and `EF5A6A00/ EF8E8E20`, pitch 3024, width 2014, 1130+565 rows. They
are both written for every tick, including all 16 holds. Partial or
missing stores and rotation of the observed FE RAW mirror cannot
explain the mask. No physical independence is inferred from this.

Reconcile each `RP` PC and operands with adjacent `RS set`, all five
registered words at `RS take`, and the `TP iip` count and FE interval.
The IIP selector takes row `(turn−1) mod 8`. The two phase-3 rows 0 and
4 share **relative row 0**, but are different MMIO offsets `2220/2320`.
The other six rows always select a current store in this run. For each
hold the last selected W8 publication is already foreign **163.769 to
167.078 ms before FE**, and the take is **27.062 to 27.075 ms after FE**.
The first observed break is thus in the **W8 row → develop binding**;
W1 absence or a mixed read is downstream. All 20 phase-3 targets have
distinct, aligned programmed W1 Y destinations, not one failing W1 slot.

| Sample | FE / develop | IIP row | Selected W8 | Low 7 bits | Outcome | Mixed read rows | Replayed FE |
| ---: | --- | ---: | --- | --- | --- | ---: | ---: |
| 3 | 45 / 48 | 4 | `C2D11B21` | `21` | `no_w1` | — | 44 |
| 11 | 53 / 56 | 4 | `D00D6600` | `00` | `no_same_develop_store` | 699 | 52 |
| 15 | 57 / 60 | 0 | `C2D06549` | `49` | `no_w1` | — | 56 |
| 19 | 61 / 64 | 4 | `C2D14131` | `31` | `no_w1` | — | 60 |
| 23 | 65 / 68 | 0 | `C2D10061` | `61` | `no_w1` | — | 64 |
| 27 | 69 / 72 | 4 | `C2D13D79` | `79` | `no_w1` | — | 68 |
| 31 | 73 / 76 | 0 | `C2CC5B58` | `58` | `no_w1` | — | 72 |
| 35 | 77 / 80 | 4 | `ED2AEC00` | `00` | `no_same_develop_store` | 854 | 76 |
| 39 | 81 / 84 | 0 | `C2D16539` | `39` | `no_w1` | — | 80 |
| 43 | 85 / 88 | 4 | `ED636C00` | `00` | `no_same_develop_store` | 222 | 84 |
| 47 | 89 / 92 | 0 | `D00D6600` | `00` | `no_same_develop_store` | 1334 | 88 |
| 55 | 97 / 100 | 0 | `ED636C00` | `00` | `no_same_develop_store` | 222 | 96 |
| 59 | 101 / 104 | 4 | `ED2AEC00` | `00` | `no_same_develop_store` | 854 | 100 |
| 67 | 109 / 112 | 4 | `ED636C00` | `00` | `no_same_develop_store` | 222 | 108 |
| 71 | 113 / 116 | 0 | `ED2AEC00` | `00` | `no_same_develop_store` | 854 | 112 |
| 79 | 121 / 124 | 0 | `C2D0D251` | `51` | `no_w1` | — | 120 |

- **No W1:** all eight turns run and take the row; they have no W3/W1
  completion. `iip_model.c` in the pinned model rejects a DRAM image
  with `base & 0x7f` before the output callback. The selected bases
  fail that rule. The journals do not print the private dry-path
  refusal reason (`RR`), so the scope is their observed no-W1 and
  the model's sufficient condition, not a physical alignment fault.
- **No matching current store:** all eight aligned foreign inputs run
  W3 and reuse its 0x2D evaluation for W1. The sealed journal and the
  online counters agree: **0 of 5,343,106 pixel read bytes** per turn
  come from current develop. The `164,696` control bytes are separate.
  The row audit retains mixed prior W2/W3/W4 writers, unseen bytes and
  changed bytes independently. For example #11 credits 828,727 reads
  to a prior W4 from FE50 and has 1,060,965 unseen reads; it is not one
  earlier RAW frame. The original model's W1 planes are independently
  hash-checked even when they are not selected for replay.
- **Exceptions:** #7 and #63 take row 0; #51 and #75 take row 4. Each
  selects a newly published `EF5A6A00` and all 5,343,106 current
  pixel read bytes. The preceding *same-offset* word was foreign in
  all four. Matching words at other times or in the other bank do not
  establish selection. The C1.70 cold repeat and the separately
  instrumented same-tone reference agree on the measured trace.

## What the row does and does not prove

Both stock masters are ARM/Thumb modules loaded at `0x10020000`.
The observed job-9 publisher is C1.70 `0x103BF8D4`, shadow base
`0xC237815C`, or C1.62 `0x103BEB38`, base `0xC23754DC`. Their
file offsets are respectively `+0x39F8D4` and `+0x39EB38`. The
trace shows the shadow pointer, slot, MMIO destination and stored
word. It does **not** show the last CPU write to the shadow or to an
original descriptor's `+0x2C`. See [the distinct Off copy/pack witness](nikon-w8-shadow.md)
for that joined chain. Here there are no `RU`/`RW` watches for those
words. Seven odd values are compatible with a flagged link; the even
`C2CC5B58` excludes treating **every** refusal as the same observed
odd allocator link. Neither numeric similarity nor a constructor
snapshot establishes descriptor reuse, deallocation, the last actual
writer or a preview-queue ownership transition. The two W8 row banks
are not the two AVC banks, and the [DI rollback phase](nikon-w1-cycle.md)
is not this source schedule.

The N-Log and HLG source boots show zero recording enqueue, native AVC
reads, VCLs or bank receipts. Off has 18 enqueues on each build; C1.70
has one stock AVC read, nine VCLs and three bank receipts, C1.62 one,
eight and two. Thus neither the native record queue nor an AVC ACK is
necessary for the upstream mismatch. This does not exclude activity
in other queues. W1 production and final encoded presentation are
separate evidence. The separate Off writer uses the read-only measured
W1 plan, never the concurrent local DI; it decodes all 81/81 verified
input hashes on each build. Early pre-roll independently binds the
same source trajectory before HPD removal, confirms the two cache
commits and admitted Off START, and decodes all 60/60. Its first 60
W1 selection hashes and VCLs equal the separate writer's first 60.

## Holdouts and verification

C1.70 Off and HLG both have these W8 mismatches only at phase 3, but
change the exceptions and class counts. Relative row 0 is a **location
of risk in the measured C1.70 traces**, not a deterministic every-fourth
miss or an N-Log-only cause. HLG has the same 81 modeled RAW hashes as
N-Log; Off has 0/81. C1.70 Off #11 even reaches W1 directly, without
W3 cache reuse, after selecting the same foreign W8 `D00D6600`. Some
foreign bases overlap current rows in the holdouts; partial coverage
is neither a matching base nor an all-current footprint.

| Build / profile | Current / no W1 / no same store | Holds by phase 0,1,2,3 | Phase-3 current controls |
| --- | --- | --- | --- |
| C1.70 N-Log + repeat | 65 / 8 / 8 | 0,0,0,16 | 7,51,63,75 |
| C1.70 Off | 62 / 3 / 16 | 0,0,0,19 | 3 |
| C1.70 HLG | 65 / 4 / 12 | 0,0,0,16 | 7,15,67,75 |
| C1.62 N-Log | 56 / 5 / 20 | 6,0,0,19 | 7 |
| C1.62 Off | 63 / 6 / 12 | 0,0,0,18 | 23,47 |
| C1.62 HLG | 46 / 10 / 25 | 18,0,0,17 | 15,67,71 |

On C1.62 the original 16 indices still hold, but individual families
change. #51, #63, #75 are extra phase-3 holds; #60, #64, #68, #72,
#76, #80 are phase-0 holds on rows 1/5. The same two current store
addresses and first W8-binding break are observed. All five absent-W1
turns choose unaligned DRAM-class words. Of 20 foreign-input W1 writes,
15 have no current pixel contribution, four have 2,342,224 current
pixel read bytes, and #68 has 878,146; none is fully current. This
verifies the classifier, not a build-independent cadence.

First 60: C1.70 holds #3,11,15,19,23,27,31,35,39,43,47,55,59
(47 distinct); C1.62 adds #51 and #60 (45 distinct). Diagnostic
output is 8-bit 4:2:0 and CTTS remains partial. No conclusion
about the 42 s unpublished tail from this 41.96 s comparison.

## Reproduce from private saved captures

Baseline `2e71a16`, model `663416a2eebf9ea67c6e4fd3bfe5e05606525975`,
original [bridge and reference fixtures](nikon-movie-bridge.md#private-reproduction),
[pre-roll](nikon-preroll.md#private-reproduction). FHD30, 10-bit HDMI
request, synthetic marked scene, HPD 22 s, REC 35 s; source ends at
36 s. Replay capture envelopes, embedded masters, and per-boot SHA
and journals before comparing any clocks; never use another boot's
writer to fill a missing generation. Use the existing pinned Python
environment and FFmpeg. No guest launch.

```sh
"$py" scripts/check_nikon_source_phase.py "$data/s170nlog" "$reference/live170nlog" \
  --build C1.70 --repeat "$data/s170rep" \
  --off "$data/s170off" "$reference/live170off" --hlg "$data/s170hlg" "$reference/live170hlg" \
  --bridge "$data/w170nlog" --preroll "$data/e170" --master "$master170"
"$py" scripts/check_nikon_source_phase.py "$data/s162nlog" "$reference/live162nlog" \
  --build C1.62 \
  --off "$data/s162off" "$reference/live162off" --hlg "$data/s162hlg" "$reference/live162hlg" \
  --bridge "$data/w162nlog" --preroll "$data/e162" --master "$master162"
"$py" -m unittest discover -s tests -p test_nikon_source_phase.py
```

`$data` is the saved bridge/pre-roll capture directory; `$reference`
is the original #96 control directory. Each argument includes `replay/`
and the sibling `.log`. Expected principal log SHA-256 values:

| Log | C1.70 | C1.62 |
| --- | --- | --- |
| N-Log source | `1ef3a8462882d3ff6df969b337a7b75b3d3e5e10b7b5d613acc42f3ba771774b` | `775e860a9715cdb3bda5081e0342fcdf9d8294f42955e61989ca10955b41ba8a` |
| #96 N-Log reference | `3fb00703554f5239c1c9443205e1a6b48f2bdde9352a785f6eeabafd6eec77a7` | `507d5e7bfde345101e580b55026774c728eababdd46757c8ac128dc940d42b03` |
| Separate writer | `d4ede89a6f1d5e3f9eb9058753265f7abb8aaa265229b8fd0b41856d04a38071` | `2f673454d7f1d2fb020ce8ba59ecb8f6a3dae02f6702011b98898955f9510bf9` |
| Early pre-roll | `9df1504e565c13dde34aef5efa6467c9d7169017c597bf5eb399b3a96e9980c1` | `999e18b44bd5308a4874034ddea1c205131ac21adaacef5d0d7a25f74e6cd4fc` |

C1.70 repeat log SHA-256:
`42510cda06f08dd9ec7f06815ee132d3d4a888ed61c1c85b9795dce9e73ccf6b`.
All control digests are also emitted by the analyzer. A jointly altered
original #3 `RP` operand/value, `RS set` and `RS take` substituted the
eligible `EF5A6A00` but left the missing W1 and exact hold mask intact.
The structural join rejected it before reference comparison. Another
negative swaps an exception and a hold without changing either phase
histogram; the fixed-membership test rejects it. A foreign W1 with a
partial current contribution cannot be relabeled fresh.

**Next question:** In the *same* N-Log capture, which last CPU stores and
list selection supply job-9 relative row 0's copied `+0x2C`? A scoped
publication and ownership watch would need both failed families and a
fresh same-row control, without perturbing the FE/W1 trace. No current
claim is made about that writer, DMA, hardware or a proposed repair.

<details>
<summary>Evidence graph · first source-phase break</summary>

<!-- research-graph -->
```json
{
  "id": "exp.nikon-source-phase",
  "label": "First observed W8 source-phase break behind diagnostic N-Log holds",
  "anchor": "nikon-source-phase",
  "runs": {
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"},
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"}
  },
  "scripts": ["scripts/check_nikon_source_phase.py", "scripts/check_nikon_w1_series.py", "scripts/check_nikon_movie_bridge.py", "scripts/check_nikon_preroll.py", "scripts/check_nikon_w8_families.py", "scripts/check_nikon_avc_inputs.py", "scripts/check_nikon_lineage.py"],
  "conditions": "Read-only completed #96 and #99 traces, frozen FE43–123 mask, both control tones, C1.70 repeat, early pre-roll/bridge exact 60-picture join; no new guest.",
  "limits": "No same-run original descriptor +2C writer or preview pool lease. W8 address class is a model condition; no physical rejection, internal N-Log REC or hardware inference.",
  "nodes": [
    {"id": "claim.nikon-source-phase-w8", "label": "Every measured N-Log hold has a complete current developer and a mismatched native W8 row; unaligned W8 has no W1, aligned foreign W8 has a non-current completion.", "evidence": ["static", "emulated"], "hypothesis": "supported"},
    {"id": "claim.nikon-source-phase-transfer", "label": "The fixed C1.70 N-Log hold mask and phase-3-only restriction transfer to C1.62 under matched schedules.", "builds": ["C1.62"], "evidence": ["emulated"], "hypothesis": "refuted"},
    {"id": "claim.nikon-source-phase-prefix", "label": "The first 60 bridge and early pre-roll emitted and decoded pictures use identical measured input hashes and hold positions per build.", "evidence": ["emulated"], "hypothesis": "supported"},
    {"id": "question.nikon-source-phase-writer", "label": "Which last CPU writes and descriptor selection supply job-9 relative row zero in the same N-Log source guest?", "evidence": ["unverified"], "hypothesis": "open"}
  ],
  "edges": [
    ["exp.nikon-source-phase", "depends_on", "exp.nikon-movie-bridge"],
    ["exp.nikon-source-phase", "depends_on", "exp.nikon-preroll"],
    ["exp.nikon-source-phase", "depends_on", "exp.nikon-w8-families"],
    ["exp.nikon-source-phase", "depends_on", "exp.nikon-w8-shadow"],
    ["exp.nikon-source-phase", "depends_on", "exp.nikon-w1-cycle"],
    ["claim.nikon-source-phase-prefix", "depends_on", "claim.nikon-preroll-closed"],
    ["claim.nikon-source-phase-prefix", "depends_on", "claim.nikon-movie-bridge"],
    ["question.nikon-source-phase-writer", "depends_on", "claim.nikon-source-phase-w8"]
  ]
}
```
</details>
