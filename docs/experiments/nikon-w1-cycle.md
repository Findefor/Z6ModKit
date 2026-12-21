<a id="nikon-w1-cycle"></a>
# Fixed W1 phase without selecting new buffers

**Original host replay: C1.70 PASS and C1.62 PASS.** The fixed phase
does not transfer to the other three existing guests. A same-condition
C1.62/22 cold repeat is **PASS**. Hardware NO-GO.

## Fixed prediction and masks

Keep the original DI pair, writer, generation, completion and native-read
flag. Only the hypothetical display index changes: for one-based sample
`i`, `t=i+2` if `i % 3 == 1`, otherwise `t=i-1`.
Test the frozen **left edge `t % 4 == 2`**: drop exactly 7 there, no
rollback elsewhere. The three historical holdouts are evaluated before the
C1.62/22 fitting run. No other phase is fitted. The main mask requires
both adjacent display ticks to belong to intact original triplets; no
gap bridging. Keep other adjacent bound rollbacks separately.

| Build / lever | Full edges | Exact −7 at phase 2 | Reversals off phase 2 / other full edges |
|---|---:|---:|---:|
| C1.70 / 20 | 56 | 0 / 13 | 3 / 43 |
| C1.70 / 22 | 55 | 0 / 14 | 4 / 41 |
| C1.62 / 20 | 65 | 0 / 16 | 1 / 49 |
| C1.62 / 22 (fitting run) | 73 | 18 / 18 | 0 / 55 |

The holdouts are also 0/43 for any rollback at phase 2. In C1.62/22,
display edge 30→31 (samples 28→32, −7) is bound but excluded from the
main mask because original sample 29 is unbound. The two uncoded tail
syncs are not part of either mask. These results reproduce the independent
reconstruction from the saved private DI rows, not a phase inferred from
the aggregate alone.

## All remaining bound rollbacks

Numbers below are original sample pairs. Writer Δ is the difference of
the original same-guest W1 completion-list indices (left minus right),
not the generation drop. Δ completion is also left minus right.
Test both unchanged selected endpoint footprints and exact programmed
residence at the **earlier original sync**, not at a hypothetical
guest sync. An exact write means last touching W1, covering both
planes; a partial overlap does not pass.

| Build / lever | Samples | Left tick / phase | Drop | Writer Δ | Δ completion (s) | Bank |
|---|---|---:|---:|---:|---:|---|
| C1.70 / 20 | **65→66** | 64 / 0 | 109 | 97 | 3.636964432 | 1→1 |
| C1.70 / 20 | 30→28 | 29 / 1 | 97 | 87 | 3.236576656 | 1→1 |
| C1.70 / 20 | 53→54 | 52 / 0 | 99 | 89 | 3.303303600 | 1→1 |
| C1.70 / 22 | 1→5 | 3 / 3 | 39 | 36 | 1.301430000 | 0→1 |
| C1.70 / 22 | 17→18 | 16 / 0 | 49 | 44 | 1.635130000 | 1→1 |
| C1.70 / 22 | 37→41 | 39 / 3 | 59 | 51 | 1.968830000 | 0→1 |
| C1.70 / 22 | 56→57 | 55 / 3 | 69 | 59 | 2.302530000 | 0→0 |
| C1.62 / 20 | 33→31 | 32 / 0 | 89 | 80 | 2.969642768 | 0→0 |

All eight lower endpoints are retained; all eight higher endpoints are
target writes. Both exact writers already occupy their own distinct pairs
at the earlier original sync in all eight. For 65→66, the pair buffers
are bank 1 slots 36→40, ranks 1→2, already complete 105.546456 ms and
3742.510888 ms before sync 65. Neither endpoint has an observed stock
native load. Retention and old content characterize these rollbacks but
do not establish the upstream cause.

In C1.62/22, both exact writers are likewise ready and resident on all
19 bound rollbacks; none touches a retained target. Among the 18
full-mask rollbacks, 13 stay within a bank and five cross banks.
Every bound rollback uses distinct pairs. For all 27, only five edges
have a native IDR endpoint (three in C1.62/22 and two in the holdouts).
P_SKIP supplies no evidence of a stock DI load.

## Reproduce locally

Use the four [pinned #85/#83 triples](nikon-w1-order.md), same stock
masters at runtime load base `0x10020000`, and the #73 scripts dependency
at `2111a449673a88c9dc2a81cafe7adbe759b1de2c`. No new module addresses or
offsets. The host checker independently rejoins all 320 syncs and checks
all residences with the original capture envelopes. Pass the original
saved `rows.json` and the kit's `crosscheck.py --private` output for
cross-comparison. No private input or raw identifier appears in the
report; it contains local sample/slot numbers and relative differences.

```sh
set --
for s in 170 22 162 22162; do
  set -- "$@" --pair "$F/result$s.json" "$I/result$s.json" "$I/tap$s"
done
PYTHONPATH="$PWD/scripts:$PR73/scripts" "$py" scripts/check_nikon_w1_cycle.py "$@" \
  --rows "$private_rows" --reference "$reconstructed"
"$py" -m unittest discover -s tests -p test_nikon_w1_cycle.py
```

Negative controls: fixed-phase miss with an exact −7 on a different
phase; missing sample, interrupted JSON, and incomplete triplet. The
existing parent join rejects wrong writers and ambiguous clocks.

### Same-condition cold repeat

For a fresh C1.62/22 #83 control, use a separate process and empty
output, the pinned #83 observer binary, unchanged fixture and state
observer, lane 162 / bars 1 / original W1 dumps, identical state settings
and lever/HPD 22, REC 35/38, clean end at 48 virtual seconds. First run
the [#83 analyzer](nikon-avc-inputs.md) against the original #78 row
baseline. Then append `--control "$new_report83" "$new_capture"` to the
host command above. It requires the complete #83 projection, same final
stock MOV, all 80 syncs / 78 coded samples, same DI bytes and bindings,
same W1 history and timer verification. It does not infer a fresh
process from a new path or require different deterministic log bytes;
record process provenance separately.

**Observed repeat: PASS.** Separate cold QEMU process in a fresh output,
offline container, original #78 row baseline. Its guest log hash differs
from the fitting run, but all validated #83 fields other than guest
identity agree; stock MOV, event and DDC ledgers match. The exact
projection reproduces 18/18 at phase 2 and 0/55 elsewhere. This checks
repeatability under unchanged inputs, not transfer to a different
trajectory or observer.

Evidence: **emulated** (recorded guest events plus host calculation).
The general fixed phase is **refuted**. C1.62/22 only measures this
specific host trajectory; it does not identify a general producer clock.
Generation differences are not lost physical frames. DI order, stored
CTTS, POC, decoder output and screen presentation remain distinct.
Parent PCM failures are unchanged. Next: isolate which unchanged
condition distinguishes the no-retained C1.62/22 trajectory.

<!-- research-graph -->
```json
{
  "id": "exp.nikon-w1-cycle",
  "label": "Fixed W1 rollback phase on original DI selections",
  "anchor": "nikon-w1-cycle",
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
  "scripts": ["scripts/check_nikon_w1_cycle.py", "scripts/check_nikon_presentation.py", "scripts/check_nikon_w1_order.py"],
  "conditions": "Four pinned read-only joins, fixed hypothetical DI clock, complete-triplet mask; independent saved reconstruction cross-check and a fresh same-condition C1.62/22 repeat.",
  "limits": "Scope is the modeled DI binding, not stock P_SKIP reads, MOV reorder or physical frames.",
  "nodes": [
    {
      "id": "claim.nikon-w1-cycle",
      "label": "The phase-2 exact seven-generation drop transfers to the three other existing guests.",
      "hypothesis": "refuted",
      "evidence": ["emulated"]
    },
    {
      "id": "claim.nikon-w1-cycle-retained",
      "label": "All eight larger holdout reversals end in a retained pair; both exact writers are resident at the earlier original sync.",
      "hypothesis": "supported",
      "evidence": ["emulated"]
    }
  ],
  "edges": [
    ["exp.nikon-w1-cycle", "depends_on", "exp.nikon-presentation"],
    ["exp.nikon-w1-cycle", "depends_on", "exp.nikon-w1-order"],
    ["exp.nikon-w1-cycle", "depends_on", "exp.nikon-avc-inputs"],
    ["claim.nikon-w1-cycle", "depends_on", "claim.nikon-presentation"],
    ["claim.nikon-w1-cycle-retained", "depends_on", "claim.nikon-w1-history"]
  ]
}
```
