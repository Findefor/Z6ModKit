<a id="nikon-w8-families"></a>
# Written zero W8, refused nonzero W8, and blank W1 planes

**Replay: C1.70 PASS and C1.62 PASS.** Both masters also pass the
isolated stock publisher control. Same-boot last shadow writer is still
**BLOCKED by trace coverage**, not disproved. Hardware NO-GO.

## Prediction

In the [four original #83 captures](nikon-avc-inputs.md#reproduce), a
missed W8 publication would leave its previous bank slot value in
place. An explicit zero should have a native store with zero data,
followed by a take of that same row. Independently, a refused W8 can
leave an old W1 pair intact or leave all-zero diagnostic planes when no
writer for the selected pair was observed. A W8 pointer value of zero
need not predict blank W1.

Use the [pinned #85/#83 parents](nikon-w1-order.md#inputs-and-join) and
their exact tap logs. Replay the W1 pair histories and stock AVC sync
rows, including the two unpublished C1.62/22 syncs. Bind every selected
refusal to its preceding W8 publication via the complete RP/RS row,
then compare the actual diagnostic bytes against the bound writer's
two plane hashes or all zeros. Use the previous native store to the
**same MMIO slot**, not a store to its companion bank. The channel-0
turn counter can reset: the key is the take clock and the exact
publication clock, not a bare turn number.

## Observed

The [#83 ledger](nikon-avc-inputs.md) already reported 28 refusals:
18 selected pairs had no observed W1 and all-zero diagnostic planes,
and 10 retained an exact older pair. These are **image outcomes**, not
counts of W8 values. The 28 split as follows:

| Build / lever | Literal zero: blank / retained | Unaligned DRAM-class: blank / retained | Nonzero below DRAM: blank / retained |
|---|---:|---:|---:|
| C1.70 / 20 | 1 / 1 | 5 / 2 | 1 / 0 |
| C1.70 / 22 | 0 / 1 | 6 / 5 | 0 / 0 |
| C1.62 / 20 | 0 / 0 | 4 / 1 | 0 / 0 |
| C1.62 / 22 | 0 / 0 | 1 / 0 | 0 / 0 |
| **Total** | **1 / 2** | **16 / 8** | **1 / 0** |

In C1.70/20, stock Thumb `103BF8D4` reads the same RAM word
`C237817C` on three different publications (T133, T165, T177).
The distinction is already present at the live load, before row
selection and before any W1 write or codec input. The three exact
values are not evidence of three different CPU writers.

| Build / lever | Sample / turn | MMIO | Prior word in slot | Published W8 | W1 result |
|---|---|---|---|---|---|
| C1.70 / 20 | 19 / 133 | `20102320` | `ED2AEC00` | `046A07DC` | Blank DI |
| C1.70 / 20 | 54 / 165 | `20102320` | `ED636C00` | `00000000` | Retained exact W1 |
| C1.70 / 20 | 59 / 170 | `20102260` | `ED472C00` | `00000000` | Blank DI |
| C1.70 / 20 | 66 / 177 | `20102220` | `ED636C00` | `C2D0D501` | Retained exact W1 |
| C1.70 / 22 | 57 / 109 | `20102320` | `D00D6600` | `00000000` | Retained exact W1 |
| C1.62 / 20 | 31 / 145 | `20102220` | `EF5A6A00` | `C2D201B9` | Retained exact W1 and actual IDR load |

The C1.62 T145 regression uses the independently observed
`103BEB38`, shadow `C23754FC`. Outside the targets selected at the
measured AVC syncs, both C1.62 journals also show explicit job-9 zero
stores followed by channel-0 takes (five in /20, one in /22).
Across the full four journals, the distinct job-9 W8 zero stores
that reach a take number **4 / 2 / 5 / 1**, in table order; only
**2 / 1 / 0 / 0** are the selected targets above. Take counts are
not counts of blank frames or native AVC plane reads.

An alignment-only explanation fails for `046A07DC`: even the
counterfactual aligned `046A0780` remains below the model's
DRAM floor. The exact unaltered word also reaches channel 0 outside
the selected AVC targets in C1.70/22 (T25 after the active capture)
and C1.62/20 (T73 before REC). This is a repeated **value**, not an
identified allocation or writer. The C1.62/22 sample 29 uses the
different unaligned word `C2CC6038`; no allocator interpretation
follows from any of these numeric patterns. Address classification
is from the local checkout of upstream
[`663416a2:iip_model.c:ev_window`](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/iip_model.c#L628-L658).
A word passing those address gates need not have valid geometry,
mapped backing or readable planes.

## Controls and replay

The publisher loads `[r4+r0*4]` and stores via `r3`; at W8
`r0=8`. The shared enable is at `[r2+0x120]`. The EG module
load base is `0x10020000`; the STR locations are module offsets
`+0x39F8D4` (C1.70) and `+0x39EB38` (C1.62). MMIO and
shadow addresses above are runtime addresses, not file offsets.

In Unicorn run the original function
`103BF8B4` / `103BEB18` on separate hash-checked masters.
Substitute RAM shadow data, the shared enable and bank argument,
sentinel-initialized MMIO RAM and an isolated stack; no device,
firmware task, scheduler or descriptor builder runs here. With
identical zero shadow data, the flag-clear arm records **no** write
to W8 and leaves prior `EF5A6A00`; the flag-set arm records the
original four-byte STR and changes bank 1's W8 to zero. Publishing
the low nonzero word to bank 0 then leaves bank 1’s W8 unchanged. This tests
zero vs no write at the publisher, not whether the guest's producer
intended zero. The synthetic journal tests delete a real zero
replacement from an otherwise matching take and substitute an
incorrect source register while preserving the value; both fail.
The same in-memory negatives reject deleting the RP/RS pair at
C1.70 T165's store clock (37227320928 ns), and setting only RP r4
to zero at C1.70 T177 and C1.62 T145. The original logs are untouched.

Use the original [input captures](nikon-avc-inputs.md#reproduce) and
the #73 scripts dependency at `2111a449673a88c9dc2a81cafe7adbe759b1de2c`.
The verifier checks both parent JSON digests, the guest log digest,
the embedded master, the relevant guest envelope outputs, the
selected DI input bytes and each supplied isolated master. No
capture is launched or modified.

```sh
set --
for s in 170 22 162 22162; do
  set -- "$@" --pair "$F/result$s.json" "$I/result$s.json" "$I/tap$s"
done
PYTHONPATH="$PR73/scripts" "$py" scripts/check_nikon_w8_families.py "$@" \
  --master-170 "$master170" --master-162 "$master162"
"$py" -m unittest discover -s tests -p test_nikon_w8_families.py
```

**Evidence:** `static, emulated`. Zero-as-missing-publication and
zero-as-blank-W1 are both **refuted** in this scope. The P_SKIP rows
have no stock AVC plane read; DI readback is a separate observer.
The first unobserved transition for T133/T165/T177 and the C1.62
controls remains the last same-guest writer of the selected job's
shadow word, before the native load. The earlier
[allocator watch](nikon-w8-source.md#nikon-w8-source) and #94
[retained-pair replay](nikon-w1-retained.md#nikon-w1-retained) do not
supply that write. A future exact-word observation should distinguish
zero copied from a populated staging entry, a zero-initialized entry
not populated, or another shadow writer, and bind the write to the
same publication and trajectory before inferring the source.

<details>
<summary>Evidence graph · W8 publisher families</summary>

<!-- research-graph -->
```json
{
  "id": "exp.nikon-w8-families",
  "label": "Written zero and two nonzero refusal families versus W1 outcome",
  "anchor": "nikon-w8-families",
  "runs": {
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"},
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"}
  },
  "scripts": [
    "scripts/check_nikon_w8_families.py",
    "scripts/check_nikon_w1_order.py",
    "scripts/check_nikon_avc_inputs.py",
    "scripts/check_nikon_w8_source.py"
  ],
  "conditions": "Four unchanged #83/#85 capture pairs and per-build isolated stock publisher controls with explicit shadow flags and MMIO sentinels.",
  "limits": "No same-guest shadow-word writer, fresh guest, P_SKIP plane read, or hardware inference.",
  "nodes": [
    {"id": "condition.nikon-w8-no-shadow-store-watch", "label": "The #83 captures record the row-store operands, not the last shadow RAM store."},
    {"id": "claim.nikon-w8-zero-unpublished", "label": "A selected W8 zero in these journals is an unwritten slot rather than an explicit native zero store.", "hypothesis": "refuted", "evidence": ["static", "emulated"]},
    {"id": "claim.nikon-w8-zero-blank", "label": "A selected literal W8 zero necessarily yields blank diagnostic planes.", "builds": ["C1.70"], "hypothesis": "refuted", "evidence": ["emulated"]},
    {"id": "claim.nikon-w8-low-family", "label": "C1.70/20 sample 19 receives 046A07DC below the model's DRAM floor; the exact nonzero value also recurs in C1.70/22 and C1.62/20 outside selected AVC targets.", "hypothesis": "supported", "evidence": ["static", "emulated"]}
  ],
  "edges": [
    ["exp.nikon-w8-families", "depends_on", "exp.nikon-w1-retained"],
    ["exp.nikon-w8-families", "depends_on", "exp.nikon-avc-inputs"],
    ["exp.nikon-w8-families", "limited_by", "condition.nikon-w8-no-shadow-store-watch"],
    ["exp.nikon-w8-families", "depends_on", "question.nikon-w1-retained-source"]
  ]
}
```

</details>
