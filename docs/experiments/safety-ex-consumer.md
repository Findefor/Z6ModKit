# EX: who consumes the working copy after publication?

17 December 2026 · Nikon Z6 II · base `fecdbb9` · L0–L1 only.
[Safety decision](../safety/STATUS.md): **hardware NO-GO unchanged**.

<a id="consumer-question"></a>
## Question and predictions

The [earlier slot and reader](safety-state-binding.md#binding-readers)
were separate executions. Does a stock caller itself consume working
bytes, and does it check their freshness? A pre-publication read would
precede the ready store. A freshness check should reject a retained copy
over a different source. A reader sampling only the first two parents
could miss a stale third parent entirely.

## Inputs and replay

[Published provenance](../RESEARCH.md#inputs-provenance-and-reproducibility)
and [manifest](../../work/analysis/modules.json): C1.70 `Z6_2_0170.bin`,
SHA-256 `5a9640b4c07abe1ecbf5a52655cbec6b893bba045bb2a1a1d21055b9f8f9d06d`.
No extraction. The runner matches both local members before executing code.

| Member / decimal package offset | SHA-256 | Scope |
| --- | --- | --- |
| `eg1850_mas_01700` / 581876 | `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` | EG identity for the graph only; nominal base `10020000`. **No EG execution**. |
| `ex1850_012000.bi` / 240 | `9c65cad554ed02f83d37fbc825a8eb9efe79e3f32f98894dd5dd73edee416983` | EX 01.20.00, Thumb, base `08000000`. Addresses are runtime hex, not file offsets. Working offsets and data below are decimal. |

[Runner](../../scripts/check_safety_ex_consumer.py), [tests](../../tests/test_safety_ex_consumer.py)
and [sanitized JSON](safety-ex-consumer.json) at the card commit.
macOS arm64, Python 3.9.6, Unicorn 2.1.4, NumPy 2.0.2, Capstone distribution 5.0.9.

```sh
python3 -B -m unittest discover -s tests -p test_safety_ex_consumer.py
python3 -B scripts/check_safety_ex_consumer.py --master-170 "$master170" --ex-170 "$ex170" > work/consumer.json
cmp work/consumer.json docs/experiments/safety-ex-consumer.json
```

C1.70 **PASS** for eight cases and scoped controls. C1.62 EX confirmation
**BLOCKED**: no independently verified extracted module pair. Neither an
EG match nor the C1.70 EX identifies a C1.62 EX.

<a id="consumer-first"></a>
## First real load within a continuous dispatch

`static`, `emulated` · **Supported** within this window. Start from the
[verified scatter](safety-restore-inventory.md#inventory-scatter) RAM,
working span `20038000..20039FFF` prefilled with W. A is the earlier
nonuniform synthetic fixture, B = A XOR FF, W = A XOR 55 (hex).
Input pages are independently supplied read-only, non-executable; code
and literals RX, RAM RW. No stubs or modeled peripherals.

1. Prepare lookup tables with **two separate** original slices
   `08021222..0802122A` and `0802123C..08021282` (exclusive ends,
   R6=1, SP=`2003FF00`), working and input pages inaccessible.
   These establish, among other entries, `2000F330 → 0804DE78`
   and `2000F324 → 0804D9A0`. This is not a trace from reset.
2. On that RAM, run **one uninterrupted** `0802138E..080213BA`
   (exclusive end), SP as above, R4=2, R5=1 and R6=argument.
   The original outer loop runs all 5 then 15 slots of groups 2
   and 3. Group 3's second loop, zero-based slot 1, calls `0802EA60`.
   Argument 1 runs the [three parent copies](safety-state-binding.md#binding-copy).
   Check each call's registers and all 8,192 bytes at the two intermediate
   boundaries and at `0802F88A`, which stores 1 to `2001405C`.
   No earlier working-data read occurs. Argument 2 skips the copies.
3. After slot 2, slot 3 calls `08036088 → 08036548 → 0803616C`.
   If getter `0802EEE8` succeeds, the **first load** is `0804B994`
   from `20038010` (+16). It compares up to four bytes to zero, stopping
   on a mismatch. A mismatch leads to loads at `08036190/98/A0` of
   +300, +302, +930 and stores to `200135A6..A8`. Zeroing **only** the
   four comparison bytes suppresses all three payload loads and stores
   zeros instead. Without ready, getter status 2 skips these stores.
4. The same callback samples child 6: +4508 is stored at `2001387C`.
   The two groups together perform 69 working loads covering 75 distinct
   bytes in every ready case here (largest offset 4932). This is not
   the isolated +557 reader from the previous experiment.

<a id="consumer-freshness"></a>
## What a successful return misses

`emulated` · **Refuted**: success implies a new or fully current copy.
Slot 1, slot 3 and the final group all return 1 in every row. The three
child-1 outputs and first child-6 field below are checked at the store
instructions and in final RAM. A dash means no observed store, not zero.

| Initial working state / input | Argument | Bytes matching input | Child 1 | Child 6 |
| --- | ---: | ---: | --- | ---: |
| W, not ready / A | 1 | 8192 | 219, 187, 127 | 98 |
| W, not ready / A | 2 | 0 | — | — |
| A, ready / A | 1 | 8192 | 219, 187, 127 | 98 |
| A, ready / B | 1 | 8192 | 36, 68, 128 | 157 |
| A, ready / B | 2 | 0 | 219, 187, 127 | 98 |
| B prefix 3628, rest A / B | 2 | 3628 | 36, 68, 128 | 98 |
| B prefix 8168, rest A / B | 2 | 8168 | 36, 68, 128 | 157 |
| W, not ready / A with four zeros | 1 | 8192 | 0, 0, 0 | 98 |

The A-ready cases reuse the entire first row's RAM. The two mixed cases
start new executions from RAM captured **before** the next parent call
during the A→B recopy. They test what a reader can see, not whether a
restart or concurrent read can occur there. With 3,628 current bytes,
child 1 sees B and child 6 still sees A. With 8,168 current bytes **all
69 loads** (PC, offset, width and value) match the full B run despite
24 old bytes. The paired A/B source change is counterfactual, not an
observed media transition.

<a id="consumer-observer"></a>
## Observer controls

`emulated` · All eight primary traces (selected instruction hooks and
**working reads only**) match their no-hook twins across 256 KiB RAM and
R0 at return. Argument 2 also matches with read-only working pages and
inaccessible input pages. Independently prohibiting all working access in
each ready argument-2 case traps at `0804B994` with R0=`20038010`.

An empty memory hook is **not** generally neutral in this Unicorn setup.
On the first row, change only the hook below. All three still copy the
same 8,192 bytes and return 1:

| Empty hook | RAM bytes differing from no-hook run | Ready | Child 1 final RAM |
| --- | ---: | ---: | --- |
| Working reads | 0 | 1 | 219, 187, 127 |
| Working writes | 1, immediately beyond the span at `2003A000` | 1 | 219, 187, 127 |
| Last input reads (`0800C000`, 24 bytes) | 169 | 0 | 0, 0, 0 |

Neither divergent run supplies a snapshot or a consumer result above.
This is a tool-specific counterexample, **not** an EX overrun or a result
about QEMU timing. The emulator mechanism remains unverified.

<a id="consumer-limit"></a>
## Earlier boundary and next test

`emulated` · Starting instead at `0802138A` (group 0) on the same
prepared cold RAM stops in group 1 before the studied groups. With
argument 1, `0804C9F0` receives zero (`2000F948`), returns `FFFFFFEE`
and the wrapper returns 1 at `0803EB14`; stop after three identical
retries. With argument 2, the unmapped store at `08044BC4` targets
`E000E100`. Neither case reads the working span. These are limits of
the supplied startup state, not observed boot failures.

`unverified` · Next locate the earlier stock producer of the missing
handle and its scheduler prerequisites. Do not equate this window with
first access across every task, reset, or peripheral initialization.
Backing identity, physical retention, per-body contents and emergency
recovery remain unknown.

<details>
<summary>Evidence graph — EG pair identity only</summary>

<!-- research-graph -->
```json
{
  "id":"exp.safety-ex-consumer",
  "label":"Safety: C1.70 EX first working load in continuous groups 2 and 3",
  "anchor":"consumer-question",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}},
  "scripts":["scripts/check_safety_ex_consumer.py","scripts/check_safety_state_binding.py","scripts/check_safety_restore_inventory.py","scripts/ex_inspect.py"],
  "conditions":"EG hash pairs the C1.70 input only. Paired EX: separate lookup setup, continuous groups 2 and 3, synthetic inputs and detached RAM clones.",
  "limits":"Not reset or scheduler order, a live race, a physical source transition, QEMU timing or recovery.",
  "nodes":[
    {"id":"condition.safety-consumer-window","label":"Groups 2 and 3 only. Group 1 retries with zero handle or reaches an unmapped peripheral in the earlier controls.","anchor":"consumer-limit"},
    {"id":"claim.safety-consumer-first","label":"After group 3 loop 2 slot 1, slot 3 first reads working offset 16 when ready and selects three fields or zeros.","anchor":"consumer-first","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.safety-consumer-fresh","label":"Return 1 proves fresh data. All 69 loads can match a fresh run while 24 working bytes remain old.","anchor":"consumer-freshness","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.safety-consumer-hooks","label":"All empty memory hooks are neutral. A last-input read hook changes ready in this Unicorn fixture.","anchor":"consumer-observer","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.safety-consumer-earlier","label":"Which stock code establishes the earlier group-1 handle and scheduler state before the dispatch?","anchor":"consumer-limit","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.safety-consumer-first","depends_on","claim.safety-binding-init"],
    ["claim.safety-consumer-first","limited_by","condition.safety-consumer-window"],
    ["claim.safety-consumer-fresh","depends_on","claim.safety-consumer-first"],
    ["claim.safety-consumer-hooks","limited_by","condition.safety-consumer-window"],
    ["question.safety-consumer-earlier","depends_on","question.safety-binding-order"],
    ["question.safety-consumer-earlier","depends_on","claim.safety-consumer-first"]
  ]
}
```
</details>
