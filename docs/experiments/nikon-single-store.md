<a id="nikon-single-store"></a>
# Does one alternating MIPU store supply the scheduled W8?

**C1.70 and C1.62 measurement PASS; continuous recording FAIL.**
Neither polarity delivers an unbroken sequence. This is a producer
test, not a way to repair a bad consumer address.

## Prediction and controls

The [color-only arm](nikon-active.md) writes both registered FHD
surfaces for one development. A hit therefore cannot discriminate
which surface was owned. Before the new runs, predict a large
same-word subset for the polarity starting at output 1, but only
exceptions for its complement. A foreign address is still foreign.
Keep both polarities, including the worse one. Do not compare the
counts as if switching the producer left every guest event unchanged.

Use one toggle per new two-output FHD development. No clock phase,
desired output, camera build, row order or AVC address is an input
to the toggle. Do not copy pixels to the other output or substitute
a different address on a miss. Leave the first development without
a store visible. Check 77 consecutive toggle records against actual
complete stores (Y/C rows 1130/565, pitch 2016, addresses EDB82C00
and EF5A6A00 for Y). The guest has the [same software color hold](nikon-active.md);
W8 resolution, W1 redirect and AVC read override are compiled out.
The IIP looks at its ordinary live row, not a latched command.
The full programmed input is read even on a miss. A hit at one
earlier development is not credited to the present turn.

## Measurements

| Build / first | Scheduled W8 updated / other slot / foreign | Actual read current / older / foreign to that job / pre-START | Distinct decoded / 60 | Current and newest |
|---|---:|---:|---:|---:|
| C1.70 / 1 | 40 / 3 / 17 | 13 / 30 / 15 / 2 | 56 | 13 |
| C1.70 / 0 | 4 / 38 / 18 | 1 / 3 / 54 / 2 | 55 | 1 |
| C1.62 / 1 | 45 / 0 / 15 | 10 / 37 / 12 / 1 | 59 | 0 |
| C1.62 / 0 | 1 / 31 / 28 | 1 / 0 / 52 / 7 | 58 | 0 |

All four guests closed through FAT; hosts paused and exited 0.
The read column concerns the job that actually last wrote that AVC
pair: its W8 can be outside that job's single store despite being
inside the two-address pool. Older pixels are not freshness. The
original two-store control produced 13 / 10 current pictures, the
same **counts** as starting at 1, not proof of the same ownership
or execution. The number of foreign scheduled words differs across
cold arms. A slot change can also perturb later scheduling. Neither
this difference nor parity proves physical EXPEED output selection.

## Private reproduction

Follow [active capture](nikon-active.md#reproduce-privately) with
scripts/relink_nikon_single_store.py instead of the active relinker
(two rebuilds agree on the embedded SHA-256). Keep LAB_ACTIVE=color,
preroll_early (the name of the key schedule only), end at 48.
Leave LAB_SWAP **absent** for first 1; set LAB_SWAP=1 for first 0.
No playlist or saved frame input. For each boot:

```sh
"$py" scripts/check_nikon_single_store.py "$guest" --first "$bit" \
  --model "$qemu" --iip "$iip" --tape "$tape"
"$py" -m unittest discover -s tests -p test_nikon_single_store.py
```

Reject an inverted initial phase, alias, missing or repeated store,
truncated endpoint or a toggle applied after its store. Host replay
is a separate pixel check. Next: which producer-ready event, if any,
can keep the source lease valid through the end of the consumer group?

<details>
<summary>Evidence graph · Complementary one-output MIPU phases before ordinary IIP takes</summary>

<!-- research-graph -->
```json
{
  "id": "exp.nikon-single-store",
  "label": "Complementary one-output MIPU phases before ordinary IIP takes",
  "anchor": "nikon-single-store",
  "runs": {"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts": ["scripts/relink_nikon_single_store.py","scripts/check_nikon_single_store.py","scripts/check_nikon_active.py","scripts/run_nikon_active.py"],
  "conditions": "Opposite first slots, no selection changes at IIP or AVC. 60 FHD pictures per arm.",
  "limits": "Model-only alternation; the physical store protocol remains unknown.",
  "nodes": [
    {"id":"claim.nikon-single-store","label":"A single alternating producer suffices to restore continuous programmed reads.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-single-ready","label":"Which producer readiness event spans the whole consumer interval?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["claim.nikon-single-store","depends_on","claim.nikon-ledger-release"],
    ["claim.nikon-single-store","depends_on","claim.nikon-active-color"],
    ["question.nikon-single-ready","depends_on","claim.nikon-single-store"]
  ]
}
```
</details>
