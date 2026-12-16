# EX working views: binding, full copy and a stale readable snapshot

16 December 2026 · Nikon Z6 II · L0–L1 only · base `954a57f`.
[Decision](../safety/STATUS.md) · [Earlier scatter experiment](safety-restore-inventory.md#inventory-scatter).
**Hardware NO-GO unchanged.**

<a id="binding-question"></a>
## Question and predictions

Which later EX code fills the 8,192 working bytes that scatter left
alone? Pointer binding alone should preserve the whole prefill. Copying
only six children should leave [60 offsets](safety-restore-inventory.md#inventory-coverage)
unchanged. Three parent copies should replace **every** byte. If the
callback return or working-pointer getter guarantees freshness, it should
not succeed with old bytes over a different source.

## Inputs and replay

[Published provenance](../RESEARCH.md#inputs-provenance-and-reproducibility)
and [manifest](../../work/analysis/modules.json): C1.70 `Z6_2_0170.bin`,
SHA-256 `5a9640b4c07abe1ecbf5a52655cbec6b893bba045bb2a1a1d21055b9f8f9d06d`.
No extraction in this experiment. Match both local members before running
original Thumb code; package offsets below are decimal.

| Member / offset | SHA-256 | Scope |
| --- | --- | --- |
| `eg1850_mas_01700` / 581876 | `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` | Identity only, nominal base `10020000`. **No EG execution**; graph records the pair check. |
| `ex1850_012000.bi` / 240 | `9c65cad554ed02f83d37fbc825a8eb9efe79e3f32f98894dd5dd73edee416983` | EX 01.20.00, base `08000000`. Below: runtime hex, not file offsets. |

[Runner](../../scripts/check_safety_state_binding.py) and [public tests](../../tests/test_safety_state_binding.py)
pinned by the commit containing this card. macOS arm64, Python 3.9.6,
Unicorn 2.1.4, NumPy 2.0.2, Capstone distribution 5.0.9.

```sh
python3 -B -m unittest discover -s tests -p test_safety_state_binding.py
python3 -B scripts/check_safety_state_binding.py --master-170 "$master170" --ex-170 "$ex170"
```

C1.70 **PASS**, five cases. Sorted JSON stdout SHA-256 including LF:
`9570b2743fc7c1c6b8ebdc56d5716dd5dfc5b8a0e203a880246afcd59e26ba09`.
C1.62 EX confirmation **BLOCKED**: no separately verified extracted EX
pair available. A master or container alone does not establish EX identity.

<a id="binding-copy"></a>
## What executed and what changed

`static`, `emulated` · **Supported**: a post-scatter initializer copies
all three parents, including the 60 offsets outside the child views.

* Start with the [seven stock scatter entries](../../scripts/ex_inspect.py)
  and verify their full RAM digest against the [published report](../../work/analysis/ex_service.json).
  For subsequent slices, map original code and literals RX, RAM RW and
  independent synthetic input pages read-only, non-executable. No function
  replacements, hooks, peripherals or guest writes to code or input.
  A is the [Stage 5 synthetic fixture](../../scripts/check_safety_restore_inventory.py);
  B is A XOR `FF`, prefill W is A XOR `55`. All three differ at every
  offset. No edited image or camera data.
* The outer loop sets R6 to 1 at `080211D2`, then to 2 at `080213C2`
  before returning to its wait. These are **static** sites. In separate
  bounded executions from `0802138E` with R4=3, R5=1 and R6=1 or 2,
  group lookup reaches `08041EC8` with base `2000D018` and the supplied
  argument in R5. The second loop at `08041EDA` adds `10` hex to the base.
  No claim about earlier callbacks or first actual boot order.
* Execute **one** second-loop slot `08041EE0..08041EEC` (exclusive end),
  R4=1, R6=`2000D028`, R5=argument, SP=`2003FF00`. The table entry at
  `2000D02C` leads through `0802EA58` and `2000E854` to `0802EA60`.
  Both arguments return 1 and register `0802EAE5` at `20015DE8`.
  Only 1 takes the call at `0802F0D6` to `0802F84C`. No messages sent.
* If `20014060` is clear, `0802EDE0` binds source pointers at row +4
  and its caller sets that word. `0802F5F8` binds destinations at +8.
  All nine rows at `2000E79C` now match the [reported map](../RESEARCH.md#ex-receiver);
  no working byte has changed yet. The callback then calls the original
  `080204C8` three times. Compare arguments, descriptors, flags and
  **all** working bytes at each boundary. After the last copy, the
  store at `0802F88A` sets `2001405C`, the working-ready word.

| Call PC | Parent | Source → working address | Length | Cumulative bytes equal to input |
| --- | ---: | --- | ---: | ---: |
| `0802F86E` | 0 | `08004000 → 20038000` | 3,628 | 3,628 |
| `0802F878` | 2 | `08008000 → 20038E2C` | 4,540 | 8,168 |
| `0802F884` | 7 | `0800C000 → 20039FE8` | 24 | 8,192 |

Every interrupted-for-observation slot matches its uninterrupted twin
in all 256 KiB RAM and R0 at return. Both adjacent 32-byte guards hold.
For argument 2, the uninterrupted twin also protects both working pages
against same-value writes. As a positive instrumentation control,
argument 1 with those protections stops at `08020560` (write protection).

<a id="binding-readers"></a>
## A successful pointer is not a freshness test

`emulated` · **Refuted** in the fixture. The getter at `0802EEE8` returns
1 for parent IDs, 2 for children when not ready, 0 and the right pointer
for all six children when ready. Probe it on **clones** at each copy
boundary, not by inserting readers into a running dispatch. On a
first fill, even after 8,192 matching bytes and before the ready store,
zero children are accessible. On re-entry with ready already set, all
six are accessible at every checkpoint, including the mixed prefixes
3,628 and 8,168. This is not an observed concurrent read.

An independent original reader slice `080427E6..0804281A` takes child 1,
falls back to the source getter `0802EEA4` on status 2 and stores its
byte at child +`21D` (working offset 557 decimal) to `2000F5A0`.
Stop at that boundary. Only synthetic byte values appear here.

| Supplied RAM / source | Argument | Working bytes after return | Successful child getters | Reader pointer / decimal byte |
| --- | ---: | --- | ---: | --- |
| Scatter + W / A | 1 | all A | 6 | Not sampled |
| Scatter + W / A | 2 | all W | 0 | `08004010` / 175 (A); binds sources only |
| Previous row after reader / A | 1 | all A | 6 | `20038010` / 175 (A) |
| First row's RAM / B | 2 | **all A** | 6 | `20038010` / **175 (A)** |
| First row's RAM / B | 1 | all B | 6 | `20038010` / **80 (B)** |

The last two rows start independent guests from the same complete RAM
snapshot. A different read-only source is a **counterfactual**, not an
observed change to a medium. The contrast holds the reader, pointer,
callback return and number of successful getters fixed.

<a id="binding-limits"></a>
## Limits and next step

This extends, not reverses, the earlier scatter result. It identifies
a later full initializer and a source-only fallback, not the earliest
writer across every boot path. The earlier callbacks, trigger, actual
reset domains, persistence, independent backing identity and contents
of any factory or individual adjustments are **unverified**. No service
exchange or physical recovery. Next, bound the preceding group callbacks
and identify the first actual reader relative to publication in one
continuous offline path, retaining the nonuniform prefill control.

<details>
<summary>Evidence graph — EG pair identity only, EX findings below</summary>

<!-- research-graph -->
```json
{
  "id":"exp.safety-state-binding",
  "label":"Safety: C1.70 EX post-scatter binding, full copy and stale readable views",
  "anchor":"binding-question",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}},
  "scripts":["scripts/check_safety_state_binding.py","scripts/check_safety_restore_inventory.py","scripts/ex_inspect.py"],
  "conditions":"EG hash pairs the C1.70 input only. Paired EX: original dispatch slot and separate reader slices, distinct synthetic read-only sources and working prefills.",
  "limits":"Not EG execution, complete boot order, a scheduled race, a physical reset, known calibration content or proof of recovery.",
  "nodes":[
    {"id":"condition.safety-binding-scope","label":"Isolated EX slot and reader snapshots, not a continuous boot. Independent source fixtures, no physical backing transition.","anchor":"binding-limits"},
    {"id":"claim.safety-binding-init","label":"Argument 1 binds all nine EX views and copies the three parents including all 60 bytes outside child coverage. Argument 2 leaves both working pages unchanged.","anchor":"binding-copy","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.safety-binding-fresh","label":"A successful child pointer guarantees agreement with the input. All six can succeed over a fully old span or mixed prefixes in the retained-ready fixture.","anchor":"binding-readers","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.safety-binding-order","label":"Which earlier callback or reader first touches the working span in one continuous initialization path, and when is its source established?","anchor":"binding-limits","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.safety-binding-init","depends_on","claim.safety-inventory-scatter"],
    ["claim.safety-binding-init","limited_by","condition.safety-binding-scope"],
    ["claim.safety-binding-fresh","depends_on","claim.safety-binding-init"],
    ["claim.safety-binding-fresh","limited_by","condition.safety-binding-scope"],
    ["question.safety-binding-order","depends_on","claim.safety-binding-init"],
    ["question.safety-binding-order","limited_by","condition.safety-binding-scope"],
    ["question.safety-binding-order","depends_on","question.safety-inventory-closure"]
  ]
}
```

</details>
