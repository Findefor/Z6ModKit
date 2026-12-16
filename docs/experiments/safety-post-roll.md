# A zero return with zero bytes after the last codec tick

16 December 2026 · Z6 II · L1 only · [Reduced records](safety-post-roll.json)
· [Safety decision](../safety/STATUS.md#safety-post-roll)

<a id="post-question"></a>
## Question and prediction

Does an IIP return of zero together with zero reported failed transfer
bytes establish an output? If so, every channel-1 W4 invocation after
the last marked render should have a nonempty committed envelope. A
refusal **before** the memory transaction predicts the same two zeros
but no committed bytes. Row programming alone predicts neither event.

<a id="post-inputs"></a>
## Boundary and inputs

Re-analyze the six [#46 captures](avc-w8-row-selection.md#row-replay)
from `53e622a`, not six additional runs. That check ends its turn
census at the last marked render. Here start **after** it, at the
channel-1 counter restart. End at `VTIME-END` in the same log. Verify
the earlier rows, ordered VCLs and files again before accepting the
later observations. This interval follows the STOP key and last NAL,
not a demonstrated last consumer, card close or reset of the camera.

Original Thumb masters at guest `10020000`. [Source provenance](mipu-avc-frame-identity.md#inputs-and-method).
Times below are virtual. Model addresses are runtime addresses, not
file offsets.

| Master | SHA-256 | Re-analysis |
| --- | --- | --- |
| C1.70 `eg1850_mas_01700` | `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` | PASS · four cases, one counterexample |
| C1.62 `eg1850_mas_0162a` | `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` | PASS · two existing plain controls only |

Arne Baeyens, qemu-expeed main
[`663416a2`, `expeed6_dma_guard_ok`](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6.c#L54-L74)
and the [existing observer](../../patches/iip-663416a2-selection.patch).
`static`: `iip_mem_write` calls the address-space writer only after
the model accepts that address range. Rejection returns from a void
callback. The observer counts successful **transactions** and failed
**transactions**, not rejected requests. Warnings are first-only per
model name. Do not equate warning count with requested or lost bytes.
No change to the emulator or its memory policy.

<a id="post-result"></a>
## Observed counterexample

`emulated` · **Refuted** on C1.70. In `mixed`, last NAL 50 is at
28,353,153,640 ns. A write to IIP offset `2390` programs row 6 W4
with `C2D2DB80` at 30,201,718,928 ns. Channel 1 takes it at
30,471,216,192 ns, turn 39. The next warning reports a **refused
1,024-byte request** at that address. The matching output, same ns,
channel, turn and window: **return 0, committed bytes 0, failed
transaction bytes 0, empty envelope**. Do not call this an overwrite.
For comparison, turn 37 (30,391,211,744 ns) targets `ECA73A00`,
returns 0 with zero failed bytes and **884,736 committed bytes**.
Turn 125 later commits the same byte count. The episode is not proof
of a persistent stall.

| Capture | Channel-1 rows | W4 selected inside the model's RTOS interval | Nonempty W4 returns | Empty W4 returns with a matched refusal |
| --- | ---: | ---: | ---: | ---: |
| C1.70 good | 127 | 1 | 14 | 0 |
| C1.70 complement | 127 | 0 | 13 | 0 |
| C1.70 mixed | 127 | 5 | 14 | 1 |
| C1.70 unshifted | 126 | 1 | 11 | 0 |
| C1.62 check162 | 127 | 2 | 14 | 0 |
| C1.62 base162 | 126 | 2 | 13 | 0 |

**Positive control:** all 79 nonempty W4 calls have the selected low
address, the same conservative 1,528,832-byte envelope and 884,736
committed bytes. Gaps are not credited. **Negative control:** of 11
selected W4 words inside the model interval only one has a corresponding
call. The other ten are not refusals or transfers. Absence of the
C1.70 counterexample in the two C1.62 controls does not generalize to
a mixed or instrumented C1.62 case.

**Impact.** The [six-guest W1 result](avc-w8-row-selection.md#row-result)
checks nonempty actual writes and hashes in an earlier, disjoint
interval. The later W4 event cannot explain read 49 or those marks.
The [bounded W6 result](safety-surface-lifetime.md#surface-write-order)
also used actual commits. Neither needs to be withdrawn. A return-only
monitor could falsely credit a refresh; stale display, actual consumption
and corruption are **not observed**. Hardware remains **NO-GO**.
**Next:** identify which guest producer supplies that W4 word, and
whether a real later consumer uses the previous destination contents.

<a id="post-check"></a>
## Reproduce

Use the [same private input layout](avc-w8-row-selection.md#row-replay)
including the complete logs after the marked renders. Python 3.9.6 on
macOS arm64, FFmpeg 6.0 and ffprobe 4.4. No new guest required.

```sh
"$py" scripts/check_safety_post_roll.py
"$py" -m unittest discover -s tests -p test_safety_post_roll.py
"$py" scripts/check_safety_post_roll.py --root "$out"
```

[Checker](../../scripts/check_safety_post_roll.py) · [tests](../../tests/test_safety_post_roll.py).
`programmed` stores [turn, selected W4 hex, last write ns, take ns]
for addresses in the model interval. `completed` lists nonempty turns
only. `refused` holds [turn, first refused size, return, low, high,
committed bytes, failed transaction bytes]. Use `--json` to inspect
differences; the default private replay requires exact equality. Public
controls reject wrong times, another channel, an unmatched warning,
a false commit and an invented failure count. They do not authenticate
the logs.

**Clock counterexample and correction.** The first checker at
`db7d1dd` checked end-label order, not the timestamps of every row
before the labels. In memory only, move the last take time from
33,991,216,064 to 35,000,000,000 ns in each original case block
(`block.replace(" 33991216064 ", " 35000000000 ")`). All six
`analyze` results still equalled the original reduced witnesses.
The host prints the labels after collection, so line order is not
sufficient. Require nondecreasing RS nanoseconds through 34 s and
compare PX at its integer-ms precision without losing the previous
nanosecond bound. All six altered blocks are now rejected and all six
originals still reproduce the unchanged reference. This tests the
checker, not a delayed hardware event.

<details>
<summary>Evidence graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.safety-post-roll",
  "label":"Compare channel-1 W4 programming, model refusal and actual output after the final marked render",
  "anchor":"post-question",
  "runs":{
    "C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},
    "C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}
  },
  "scripts":["scripts/check_safety_post_roll.py","scripts/check_w8_row_selection.py","scripts/check_w8_input_bytes.py","scripts/check_w8_pixel_audit.py","scripts/w8_recorded_mov.py","scripts/run_w8_full_movie.py"],
  "conditions":"Re-analysis of six complete private guest logs, channel 1 W4 only after last marked render; C1.62 plain controls only.",
  "limits":"An observed model refusal, not physical damage. No proof of readback, file-close order, consumer release or recovery.",
  "nodes":[
    {"id":"condition.safety-post-window","label":"First-only warning, observed address-space transactions and returns in the later channel-1 window. Check row clocks through 34 s, not only end-label order.","anchor":"post-check"},
    {"id":"claim.safety-post-return","label":"A zero return with no failed transaction bytes proves W4 committed data. C1.70 mixed turn 39 contradicts it.","anchor":"post-result","builds":["C1.70"],"evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"claim.safety-post-program","label":"Selecting a W4 address in the model interval implies an observed transfer attempt.","anchor":"post-result","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.safety-post-reader","label":"Who supplied the late W4 address, and does any later consumer actually see retained bytes?","anchor":"post-result","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.safety-post-roll","depends_on","exp.avc-w8-row-selection"],
    ["exp.safety-post-roll","depends_on","exp.safety-surface-lifetime"],
    ["claim.safety-post-return","limited_by","condition.safety-post-window"],
    ["claim.safety-post-program","depends_on","claim.avc-w8-row-counter"],
    ["claim.safety-post-program","limited_by","condition.safety-post-window"],
    ["question.safety-post-reader","depends_on","claim.safety-post-return"],
    ["question.safety-post-reader","depends_on","claim.safety-post-program"]
  ]
}
```

</details>
