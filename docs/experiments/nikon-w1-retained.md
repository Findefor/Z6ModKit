<a id="nikon-w1-retained"></a>
# Missed W1 refresh versus successful completion order

**Original journal replay: C1.70 PASS and C1.62 PASS.** This explains
the immediate source of the eight large retained-pair DI reversals from
[fixed W1 phase](nikon-w1-cycle.md); it does not establish why stock
published the bad W8 word. **Shifted C1.62/22 replay: PASS** for image
provenance and **FAIL** for strict PCM clock. Hardware NO-GO.

## Question and controls

After sorting the unchanged DI selections by the fixed hypothetical
display index, is the large generation drop already present in the
order of enqueued pairs and intended IIP turns, or does it appear when
a later turn fails to refresh its pair? Did AVC reprogram an older
bank entry, or did a new packet point to old bytes? A missed refresh
predicts forward enqueue and take ordinals, a refused W8 at the later
turn and a matching writer predating that pair's enqueue. If rotation
alone causes the drop, it should persist with consecutive successful
writes under the same enqueue-to-bank ranks.

Use the same four [pinned #85/#83 triples](nikon-w1-order.md#inputs-and-join).
Replay the queue packets, grouped snapshots, AVC slot programs, ACKs,
timer count and each take's words from the preceding RP/RS stores.
For each bound original selection, join the slot to its exact enqueued
Y/C addresses and join its W1 writer to the original channel-0 take.
Keep the sync index, enqueue ordinal, IIP turn and W1 generation
separate. Recompute intact-triplet edges; do not fill gaps or append
the uncoded C1.62/22 tail. Verify the exact master embedded at flash
file offset `0x20000`; the original stock module load base is
`0x10020000`. The observed Thumb publisher instruction PCs are
`0x103BF8D4` (C1.70; module offset `0x39F8D4`) and `0x103BEB38`
(C1.62; module offset `0x39EB38`). Bank slots and ring row numbers
are model indices, not module addresses.

## The eight retained reversals

Every displayed edge below advances one accepted enqueue and one
channel-0 target turn. In all eight, the right target already has a
programmed AVC pair when it takes a refused W8. No identical pair had
an earlier AVC program in the observed journal. The right pair retains
a W1 write **1.108–3.443 s before its enqueue**. There is no new W1
at the refused target, and both exact writers are resident at the
earlier original sync ([previous residence control](nikon-w1-cycle.md#all-remaining-bound-rollbacks)).
No ACK here proves an owner return.

| Build / lever | Display edge (sample numbers) | Drop | Enqueue | Target turns | Right W8 | Right writer turn |
|---|---:|---:|---:|---:|---:|---:|
| C1.70 / 20 | **65→66** | 109 | 64→65 | 176→177 | `C2D0D501` | 67 |
| C1.70 / 20 | 30→28 | 97 | 29→30 | 141→142 | `C2D2AE21` | 44 |
| C1.70 / 20 | 53→54 | 99 | 52→53 | 164→165 | `0` | 65 |
| C1.70 / 22 | 1→5 | 39 | 3→4 | 56→57 | `C2D06231` | 17 |
| C1.70 / 22 | 17→18 | 49 | 16→17 | 69→70 | `C2D2BE50` | 20 |
| C1.70 / 22 | 37→41 | 59 | 39→40 | 92→93 | `C2D2B521` | 33 |
| C1.70 / 22 | 56→57 | 69 | 55→56 | 108→109 | `0` | 39 |
| C1.62 / 20 | 33→31 | 89 | 32→33 | 144→145 | `C2D201B9` | 55 |

The pinned model's `iip_model.c:ev_window` rejects the six misaligned
DRAM-class words and the two zeros under its non-stream address
checks. An aligned word is only address-eligible; the positive
control also requires an actual full matching W1. For 65→66, bank 1
slots 36→40 are ranks 1→2. T176 row 7 selects aligned `EF5A6A00`
and writes developer generation 179. T177 row 0 selects
`C2D0D501` (modulo 128 = 1) and keeps generation 70 from T67.
The failed take occurs **93.660408 ms after** that pair's program and
**105.546456 ms before** sync 66; both samples are P_SKIP, without an
observed native plane read. No pair is replaced to assemble the edge.

**Discriminating control:** on C1.70/20 the neighboring 62→63 and
68→69 have identical within-bank rank 1→2 and consecutive successful
takes; both advance by one W1 generation. All 195 intact-triplet
edges with consecutive enqueues and consecutive successful turns in
the four original guests advance, rather than roll back. C1.62/20
65→66 is independently a successful rank 1→2 control, not the C1.70
failure. An aligned word offered as a missed-refresh explanation,
an invented earlier AVC program, a writer after enqueue, and a
stream-page word substituted for DRAM are rejected by the checker
tests. These are synthetic analyzer negatives, not guest interventions.

Sync order is a separate axis: four of eight edges are literal
adjacent forward syncs, two run backward by two syncs after the
hypothetical ordering, and two advance by four. The bad target is
already observed before DI at the right sample, but the displayed
neighbor is not necessarily its stock sync neighbor. C1.70/22 also
has retained samples 2 and 55, outside these eight intact-triplet
edges; retaining a pair does not alone establish a measured reversal.

## C1.62/22: successful writes in the opposite order

In the original lever-22 guest all 18 intact phase-2 rollbacks have
consecutive increasing enqueue ordinals but **two successful target
writes** and a right target seven turns earlier. The next row index
still advances by one modulo eight: the right target was taken on
an earlier ring revolution. For 4→8, enqueue 6→7 uses T59→T52
(generations 61→54), not T59→T60 with a refused W8. This reproduces
the earlier -7 result and gives a different immediate mechanism:
successful W1 completion order versus enqueue/display order, not
a skipped refresh. It does not identify the guest producer's
scheduling decision that selected those addresses.

### Shift both REC keys by +33 ms

Use a fresh cold C1.62/22 run with the same #83 ELF, Off FHD30 at the
10-bit request setting, lever/HPD at 22 s and the same 3 s key interval.
Change only `r@35,r@38` to `r@35.033,r@38.033`. Both down and up times
are witnessed. Initial fixture hashes agree, as do all 9,099 TP/RP/RS
records before either REC press. The [unchanged cold repeat](nikon-w1-cycle.md#same-condition-cold-repeat)
had already reproduced the original 18/18, 0/55 pattern. Substituting
the original capture for the shifted one is rejected.

| C1.62/22 | Coded / syncs | Exact −7 on phase 2 | Off-phase reversals | Retained selections |
|---|---:|---:|---|---:|
| Original | 78 / 80 | 18 / 18 | 0 / 55 | 0 |
| Both keys +33 ms | 81 / 81 | 13 / 18 | 3 / 55 (all phase 3) | 3 |

All 13 remaining −7 edges use two successful writes with the right
target seven turns earlier. All three new drops (1→5: 31; 24→22:
41; 72→70: 79) have a refused W8 and an older exact W1. Their
enqueue steps are +1 and take steps +9, +9 and +1. The first sync
is **1.188664 ms earlier**, not 33 ms later; the first selected target
remains T48. This is a schedule contrast, not a translation of the
entire AVC clock or proof that only one internal phase moved. The
shifted movie closes, its 81 logged NALs match the stored payloads,
and decoded frames match with and without the edit list. Strict
PCM timing still fails by −1.6 frames. No new C1.70 phase run was made.

## Reproduce

Use the [#83 pinned observer and fixture](nikon-avc-inputs.md#reproduce)
and the #73 scripts dependency at
`2111a449673a88c9dc2a81cafe7adbe759b1de2c`.
Use the original captures read-only. All reported guest bytes remain
local. The CLI reports small ordinal/timing witnesses, not frame data.

```sh
set --
for s in 170 22 162 22162; do
  set -- "$@" --pair "$F/result$s.json" "$I/result$s.json" "$I/tap$s"
done
PYTHONPATH="$PR73/scripts" "$py" scripts/check_nikon_w1_retained.py "$@"
PYTHONPATH="$PR73/scripts" "$py" -m unittest discover -s tests -p test_nikon_w1_retained.py
```

For the shifted guest, use the original #83 capture launcher with the
same dedicated offline volume at `/opt:ro`, same ELF, observer flags
and #73 runner. In that isolated container run the following with a
fresh owned `/out`:

```sh
python3 /wrapper.py capture C1.62 /master /vendor /out/replay \
  --arm late --observer state --schedule simultaneous_rec_plus_033 --end-at 48
```

The only launcher overlay (`/wrapper.py`, read-only) is:

```python
import run_nikon_ddc as ddc

key = "simultaneous_rec_plus_033"
keys = "v@22,r@35.033,r@38.033"
ddc.LONG_KEYS[key] = ddc.SCHEDULES[key] = keys
ddc.main()
```

Use `--network=none --pull=never`, read-only stock inputs and model,
and keep the capture log as the sibling `<capture>.log`. The fixture
and resulting MOV SHA-256 are respectively
`458392313d8f5f803690e62c3d2ebf3dd399f1d416365f531e3cc008bd332b40` and
`91db27d1f96daa40f8a7b697bbd85857cb61c4ca4432cc0772659625851f1857`;
the run used image ID
`sha256:9139f87c8734f72d697bbc37503d32ddb73496a4680dd0bb58f8533a491747ce`.
Add `--shifted "$capture"` to the four-pair command to verify the
observed fixture, keys, closure, DI plane bytes and actual media.
Whitespace appended to a parent report is rejected as an unpinned input.

**Replay acceptance correction:** the generic payload matcher allows a
published prefix, which is needed for other captures. In the shifted
control, masking the last complete triplet at the MOV-inspection
boundary previously yielded 78 coded / 81 syncs without failing.
This control now requires 81 sample rows, 81 stored samples,
81 decoded frames without edits and 81 picture NALs before matching
every payload. A partial triplet or shortened NAL sequence also fails.
The four original sessions and the shifted control replay unchanged;
the shifted PCM clock remains FAIL (−8/5 frames).

**Evidence:** emulated journal plus host calculation. The immediate
missed-refresh mechanism is **supported** for these eight edges.
The hypotheses that the eight require a backward enqueue, a backward
intended target turn, or an earlier program of the exact retained AVC
pair are **refuted** in these captures. This is not an exact global
renderer error census, a physical AVC read or an exposure count.

**First missing transition:** the same-guest last write into the
job's source W8 word before the observed CPU publish instruction.
[The W8 source experiment](nikon-w8-source.md) traces allocator
links on other selected turns and other guests; neither a similarly
shaped word nor the same publisher PC transfers those provenance
results to this run. Trace T177's specific source word and the zero
controls without changing the model's schedule.

<details>
<summary>Evidence graph · W1 missed-refresh replay</summary>

<!-- research-graph -->
```json
{
  "id": "exp.nikon-w1-retained",
  "label": "W1 missed refresh versus successful completion reversal",
  "anchor": "nikon-w1-retained",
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
    "scripts/check_nikon_w1_retained.py",
    "scripts/check_nikon_w1_cycle.py",
    "scripts/check_nikon_w1_order.py",
    "scripts/check_nikon_avc_inputs.py",
    "scripts/check_nikon_owner.py",
    "scripts/check_nikon_rec.py"
  ],
  "conditions": "Four pinned #85/#83 original cold runs with exact row/queue witnesses and a fresh same-observer C1.62/22 guest with both REC keys shifted +33 ms and complete 81/81 AVC publication.",
  "limits": "Image provenance PASS; new shifted MOV strict PCM timing FAIL. No upstream last-writer trace, stock P_SKIP read, display or physical capture claim.",
  "nodes": [
    {
      "id": "claim.nikon-w1-missed-refresh",
      "label": "All eight large original drops advance enqueue and target by one but retain exact pre-enqueue W1 after refused W8; no earlier program of the same AVC pair.",
      "hypothesis": "supported",
      "evidence": ["emulated"]
    },
    {
      "id": "claim.nikon-w1-rec-phase-invariant",
      "label": "The C1.62/22 phase-2 exact-seven and no-off-phase result survives shifting both REC keys +33 ms.",
      "builds": ["C1.62"],
      "hypothesis": "refuted",
      "evidence": ["emulated"]
    },
    {
      "id": "question.nikon-w1-retained-source",
      "label": "Which last source-word write fed the observed W8 row publisher for late T177 and the zero cases?",
      "hypothesis": "open",
      "evidence": ["unverified"]
    }
  ],
  "edges": [
    ["exp.nikon-w1-retained", "depends_on", "exp.nikon-w1-cycle"],
    ["exp.nikon-w1-retained", "depends_on", "exp.nikon-avc-inputs"],
    ["exp.nikon-w1-retained", "depends_on", "exp.nikon-w1-order"],
    ["claim.nikon-w1-missed-refresh", "depends_on", "claim.nikon-w1-cycle-retained"]
  ]
}
```

</details>
