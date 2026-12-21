<a id="nikon-w1-order"></a>
# W1 order at the selected positions in four existing late guests

**Host report join: C1.70 PASS; C1.62 PASS (decisive regression).**
Retained older pairs do not explain all reversals. The concentration is
at **enqueue rank** 3→1 inside a bank, not at **physical position** 3→1
across banks. Hardware NO-GO.

## Question and prediction

Do the reversals in [every-sync diagnostic AVC](nikon-frame-avc.md)
require an invalid target that retained an older pair? If so, a
reversal cannot have two non-retained endpoints, and the C1.62 lever
22 guest with zero retained pairs cannot have a reversal. Which edge
has the largest reversal rate after excluding unbound endpoints?

## Inputs and join

Read the existing private reports and their same-run capture envelopes: [#85](https://github.com/Findefor/Z6ModKit/pull/85)
at `ff04cc3a4320aa88c241b368e1273da872d5700d` and
[#83](https://github.com/Findefor/Z6ModKit/pull/83) at
`a4d91e9e6876250bd395c2d583b346234c2947d4`. Each pair must agree on
the relinked guest log SHA-256, build, lever schedule, one-based sample,
nanosecond sync clock, scheduled slot, DI hash and binding, ordinal,
latest ready ordinal, age and availability in the original MOV.
Require the original and extended coverage from those cards and a
unique selected residence spanning each sync. Require exact agreement
between the frame's native IDR read and its active residence's
`actual_samples`, and reject any extra or duplicated reads anywhere
in the residence ledger. No matching by ordinal alone, no filling from another run, no MOV rewrite, and no
new guest execution. Input identities are the following byte hashes:

| Build / lever | #85 SHA-256 | #83 SHA-256 |
|---|---|---|
| C1.70 / 20 | `ca66bf7039fedac7923849d5a311c0663a3c585e22abeefc6bc10771347b6005` | `9c4b17669d939d8db3cb24aa3712ef82c79d0dd16d59f4060d85b844c64fe318` |
| C1.70 / 22 | `bce069c5a21248eca6ad457e83ebb7b99e16b617986aec3c78f4af484ce13736` | `e4af3ad2c91af871c03a20461e1994344bc5d51856b0ad3e551e452c2747d01e` |
| C1.62 / 20 | `d6a958dd43a5da5dc8b5b7a6b8d5ed1470f1b89065e9cf31b80202340977861a` | `b0468d49c0372f7502468c43c5423380d68438a46e94ff88d7d0b1d3c06e2cba` |
| C1.62 / 22 | `166870d8be5f22a6ede600666225f220b3d0623707931974a5417b2d62f5bc9c` | `3f3fcb18b0074e3ca4c587b06db976b517fb1a0eb20d41c6ce75a9bda8f2e978` |

Both parents use the named ARM modules below at runtime load base
`0x10020000`. This step introduces no firmware offsets or runtime
addresses. Bank slots are the model's offsets 0,4,8 and 32,36,40,
not module offsets. Upstream conditions: cold FHD30, 10-bit request
Off, HPD 22, REC 35/38, synthetic inputs and model encoder.

The [z62-qemu video profile](https://github.com/new-Beginner/z62-qemu/blob/33c4cb609e3c088f22e1feb2cbfa92cd937c79c9/docs/profiles/README-Z62-VIDEO.md#L39-L46)
on `main` at `33c4cb609e3c088f22e1feb2cbfa92cd937c79c9` separates source-side
publication (C source, VM epoch, frame and content hashes) from
repeated consumption and leaves gaps unfilled. Apply that distinction,
not its code: here publication is the original coded sample, content
is the same-guest DI/W1 binding, and a native load is PX, not DI. The
external profile's RGB is already DMA-consumed; it does not attest a
Z6 II W1 or AVC read. The tested transfer is the distinction between
these identities, not an external confirmation or imported schedule.

## Acceptance correction to #89 (8ce902540a200b897d6a52fbc3fd82a56c152cff)

A writer of 123456 on the unbound first residence used to change
replacement reversals from zero to one without failing the join.
Report agreement alone cannot verify all segment boundaries. Supply
the #83 capture directory (and sibling log) as the third field of
each pair. Use the same #73 dependency at
2111a449673a88c9dc2a81cafe7adbe759b1de2c as in
[the input replay](nikon-avc-inputs.md). Reconstruct every slot,
program, overlap, writer/dev, ACK, native load and terminal boundary
against that guest. A partial overlap is not a new fully bound writer.
Wrong writers on unbound segments and malformed histories now fail.
Reconstruct each complete target record with #83 target_rows as well:
exchanging retained and target_wrote on C1.70/20 syncs 1 and 28 with
consistent counts used to remove one non-retained 3→1 case. The replay
now rejects this at sync 1.

All four original results match the previous JSON: 1,920 positions
over 320 syncs, 617 intervals (275 overwrite, 318 reprogram and 24
terminal). The publication and reversal counts below are unchanged.
C1.70 and C1.62 PASS for this host recheck, no new guest or PCM claim.

## Results

A current selection has the developer ordinal of the latest observed W1
completion before that sync. Older selections include deliveries with a
valid target, not just retained pairs. No ordinal is assigned to an
unbound zero snapshot.

| Build / lever | Common coded | Latest | Older | Unbound | Retained | Reversals | Without retained |
|---|---:|---:|---:|---:|---:|---:|---:|
| C1.70 / 20 | 81 | 25 | 49 | 7 | 3 | 24 | 22 |
| C1.70 / 22 | 78 | 25 | 47 | 6 | 6 | 26 | 20 |
| C1.62 / 20 | 81 | 26 | 51 | 4 | 1 | 23 | 22 |
| C1.62 / 22 | 78 | 19 | 58 | 1 | 0 | 24 | 24 |
| **Total** | **318** | **95** | **205** | **18** | **10** | **97** | **88** |

The two additional C1.62/22 syncs are 79 (DI dev 136, latest 136) and
80 (DI dev 126, latest 137). Both are target writes and neither has a
native read or coded sample. They contribute no edge to this comparison,
including across the boundary from sync 78. The first, edit-hidden
coded picture stays in the common prefix. Of 318 coded positions, only
24 have a native read; the remaining DI observations are not stock
reads. The parent PCM clock remains **FAIL** on both builds.

Only successive syncs in the same common coded prefix form candidate
edges. If either ordinal is unbound, exclude that edge from the
reversal denominator; never reconnect across the gap. A reversal is
a strict drop in ordinal. Counts below are **reversals / bound edges /
all candidate edges**.

| Physical position | Enqueue rank | Bank change | All runs | C1.62 / 22 |
|---|---|---|---:|---:|
| 1→2 | 3→1 | No | 85 / 95 / 106 | 18 / 25 / 26 |
| 2→3 | 1→2 | No | 10 / 89 / 106 | 6 / 25 / 26 |
| 3→1 | 2→3 | Yes | 2 / 94 / 102 | 0 / 25 / 25 |
| **Total** | | | **97 / 278 / 314** | **24 / 75 / 77** |

Track retained targets separately from overwrite: a retained target is
#83's invalid W8 target leaving the old pair in place. A writer after
pair programming can be a first observed write, not a replacement.
A replacement here requires one endpoint's selected residence to
have advanced past an interval with a bound writer, while that slot's
Y/C program remained unchanged. Counts are again reversals / bound /
all, conditioned on the named feature. The features can overlap.

| Physical position | Touches retained | Either endpoint written after programming | Either endpoint replaces prior bound writer |
|---|---:|---:|---:|
| 1→2 | 3 / 6 / 6 | 85 / 94 / 105 | 42 / 46 / 48 |
| 2→3 | 4 / 7 / 7 | 10 / 86 / 102 | 4 / 44 / 46 |
| 3→1 | 2 / 6 / 7 | 2 / 88 / 95 | 2 / 56 / 57 |
| **Total** | **9 / 19 / 20** | **97 / 268 / 302** | **48 / 146 / 151** |

No adjacent selections used the same Y/C pair. No previous selected
pair had a reported W1 overlap between the two adjacent syncs, or a
selected residence ending overwritten. This does not erase #83's
overwrites of other resident entries. A replacement is observed on
an endpoint, not established as the cause of the reversal.

## Reproduce and controls

Use the original JSONs and pinned analysis environment; the analyzer
itself only needs Python's standard library (verified on Python 3.9.6).
Run from the repository root:

```sh
PYTHONPATH="$pr73/scripts" "$py" scripts/check_nikon_w1_order.py \
  --pair "$frame85/result170.json" "$inputs83/result170.json" "$inputs83/tap170" \
  --pair "$frame85/result22.json" "$inputs83/result22.json" "$inputs83/tap22" \
  --pair "$frame85/result162.json" "$inputs83/result162.json" "$inputs83/tap162" \
  --pair "$frame85/result22162.json" "$inputs83/result22162.json" "$inputs83/tap22162"
"$py" -m unittest discover -s tests -p test_nikon_w1_order.py
```

The analyzer prints the input SHA-256 for comparison to the table.
Foreign guest, shifted or duplicate sync, lost tail (including in both
reports), altered coded coverage, changed DI hash, invented native read,
wrong residence writer and interrupted JSON fail closed. Erasing all
residence reads while preserving frame slots and counters, moving a
read to an inactive residence, or adding duplicate or non-IDR
residence reads also fails closed. Unbound and
missing-row edge controls do not manufacture a reversal. C1.62/22 is
the no-retained control with 24 observed reversals.

Evidence: **emulated** (host calculation on parent model runs).
The all-retained explanation is **refuted**; observed ordering
concentrates inside a triple, not on the bank switch. The result
refines #85's aggregate count, not the earlier finding that sampling
each position does not restore fresh ordered frames. It does not show
stock per-sync pixel loads, physical behavior, fresh sensor exposure
or why the producer orders these transactions. Next compare enqueue
publication order with writer completion/overwrite chronology at the
within-bank 3→1 enqueue-rank edge, keeping invalid targets separate.

<!-- research-graph -->
```json
{
  "id": "exp.nikon-w1-order",
  "label": "Same-guest W1 order by enqueue rank, bank transition and overwrite",
  "anchor": "nikon-w1-order",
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
    "scripts/check_nikon_w1_order.py",
    "scripts/check_nikon_frame_avc.py",
    "scripts/check_nikon_avc_inputs.py"
  ],
  "conditions": "Read-only #85/#83 join on guest log digest and every sync in four separate cold FHD30 model runs.",
  "limits": "Common coded prefix with no bridging unbound inputs; diagnostic binding not a native load; no causal or hardware inference.",
  "nodes": [
    {"id":"claim.nikon-w1-history","label":"The four original W1 histories reproduce all 617 residence intervals, including unbound and terminal segments, and all 320 target records.","anchor":"nikon-w1-order","evidence":["emulated"],"hypothesis":"supported"},
    {
      "id": "claim.nikon-w1-order-retained",
      "label": "Every common-prefix W1 reversal touches a retained pair.",
      "hypothesis": "refuted",
      "evidence": ["emulated"]
    },
    {
      "id": "claim.nikon-w1-order-rank",
      "label": "85 of 97 reversals occur at enqueue rank 3 to 1 within a bank; only two occur at the bank switch.",
      "hypothesis": "supported",
      "evidence": ["emulated"]
    }
  ],
  "edges": [
    ["claim.nikon-w1-history","depends_on","claim.nikon-w1-order-rank"],
    ["exp.nikon-w1-order", "depends_on", "exp.nikon-frame-avc"],
    ["exp.nikon-w1-order", "depends_on", "exp.nikon-avc-inputs"],
    ["claim.nikon-w1-order-retained", "depends_on", "claim.nikon-frame-avc-order"],
    ["claim.nikon-w1-order-rank", "depends_on", "claim.nikon-input-positions"]
  ]
}
```
