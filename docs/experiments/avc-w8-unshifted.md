# Five scene marks without the diagnostic clock shift

16 December 2026 · Z6 II · C1.70 primary, C1.62 contrast.
[Witnesses](avc-w8-unshifted.json) · [Checker](../../scripts/check_w8_unshifted.py)
· [Negative tests](../../tests/test_w8_unshifted.py) · [Safety](../safety/STATUS.md).

<a id="unshifted-question"></a>
## Question and prediction

Is the 38 ms diagnostic delay **necessary** to see a sequence of current
marks in a saved movie? In the [earlier timing study](https://github.com/Findefor/Z6ModKit/pull/46)
the unshifted control missed the target writes. A later
[selector experiment](avc-w8-selector-input.md#input-media) stored five
zero IDRs on C1.70. Neither observation establishes necessity.

The direct [predicate guest](avc-w8-input-predicate.md#predicate-method)
first revealed an exception. Before the new inverse run the prediction
was: if those IDRs carry the synthetic input, flipping every source bit
should change the five decoded codes from 11/23/35/47/59 to
244/232/220/208/196. If timing or a stale plane wins instead, the
two-plane hashes, earlier writer, or decoded bits should disagree.
Check a separate cold direct repeat. Do not select successful frames
from different runs.

<a id="unshifted-method"></a>
## Inputs and checks

Base `7159138`. The **same** direct and confirmation guests as the
predicate card, not a second run inferred from a hash. Separate fresh
C1.70 direct repeat, inverse and independent inverse repeat. ARM Thumb base `10020000`, no
firmware edits. Both original masters, [extraction](mipu-avc-frame-identity.md#inputs-and-method)
and injected board inputs as on that card. Host Python 3.9.6, guest
driver Python 3.12.3, isolated Linux arm64 with 3 CPUs and 4 GiB.
Arne Baeyens, qemu-expeed main
[663416a2](https://github.com/abaeyens/qemu-expeed/tree/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu)
with the existing [synthetic bars](../../patches/iip-663416a2-bars.patch)
and [bus observer](avc-w8-input-bytes.md#input-method).
Same QEMU binary SHA-256 `71760e9de43528a06504a9427fc364f985d9d47e82253f4653782e851b07396b`.
No model change here. No hardware, network, forced selector or new
clock override. "Default" refers to this model's clock, **not** to
uninstrumented firmware or physical scheduling.

| Build | Unmodified master / SHA-256 | Scope |
| --- | --- | --- |
| C1.70 | `eg1850_mas_01700` / `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` | PASS · direct and inverse, each twice |
| C1.62 | `eg1850_mas_0162a` / `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` | PASS · direct control only; current marks **not** reproduced |

1. Keep the saved request and keys (`v@20,r@25,r@28`). Recheck
   the master inside each virtual flash, host result, 56-event predicate
   trace and the complete 34 s interval. The C1.70 input scene file
   and flash hashes match between polarities. Only the test generator
   is asked to invert: `generation XOR 255` before FE rendering.
   `LAB_LATE_CLOCK` must be **unset**, not set to 0; a phase record
   fails the check. Instrumentation differs from the older experiments.
2. Check the consecutive RAW → FE-read → develop triplets, W1 paths,
   completed writes and both planes of each real AVC read. Compare
   returned callback bytes with the last **monitored** writers. Reject
   an earlier partial overlap not accounted for by the expected paths.
   Track turn 3 as well as turn 11: they reuse exactly the same pair.
3. Walk both FAT copies, compare the complete file with the guest
   allocation chain, parse each MOV sample, decode with FFmpeg with and
   without edits, match coded Y and reinterleaved chroma to read hashes,
   and apply the [unchanged marker test](avc-w8-pixel-audit.md#bar-clock).
   Index by sample ordinal, not by hash. A full P-skip is not another
   source read. These probes do not separately observe the transient
   pre-container NAL or the hardware row counter.

<a id="unshifted-result"></a>
## Result

`emulated` · **Refuted** on C1.70: the 38 ms override is not necessary
in every fixture. The direct and inverse captures both show five
marked IDRs. The fresh repeats match their respective ordered PX/BY tokens,
events and MOV bytes. **Not** evidence of deterministic behavior under
all probe schedules.

| MOV sample | Target FE / MIPU | W1 ms | C1.70 AVC ms | Direct / inverse marker | C1.62 AVC ms / earlier W1 |
| ---: | --- | ---: | ---: | --- | --- |
| 1 | 11 / 13 | 26391 | 26395 | 11 / 244 | 26354 / 3 |
| 13 | 23 / 25 | 26871 | 26875 | 23 / 232 | 26834 / none |
| 25 | 35 / 37 | 27351 | 27355 | 35 / 220 | 27314 / none |
| 37 | 47 / 49 | 27831 | 27835 | 47 / 208 | 27794 / none |
| 49 | 59 / 61 | 28311 | 28315 | 59 / 196 | 28274 / none |

* Times are integer virtual ms. Target means **candidate**, not a
  successful join. In both builds each monitored FE comparison covers
  3,435,200 bytes with no reported mismatch. Each target W8 base is
  `EDB82C00`. Of the observed callback traffic during the evaluation,
  5,343,106 bytes match the current MIPU tag and 432 are outside
  attribution. W1 reuses a unit in the same evaluator. These are counts
  of accesses, not distinct bytes or all writers.
* **C1.70:** W1 precedes each read by 4 ms and both hashes match.
  First pair `8D673000 / 8D872E00`: T3 at 26,071 ms is not T11.
  T11 supplies both read hashes. The measured low/high Y taps are
  9/246. The five target slots and times match between polarities;
  the **whole schedules do not**. Among 63 W1 writes each, T34 appears
  only in direct and T29 only in inverse. The source change is not
  proof of the cause of these scheduling differences.
* **C1.62:** W1 follows each read by 37 ms. The first read matches
  T3 from 283 ms earlier, not T11. Four subsequent reads and their
  IDRs have zero active planes and no earlier observed overlapping
  output. No marker passes, including the first 57/2 pattern. This
  refutes transferring the C1.70 timing result to this guest, not
  feasibility on the build in general.
* **Files:** 51 coded, 50 presented, 46 full skips each. Sample 1
  is edited out but its picture is repeated. The `ctts` table covers
  only 17 samples, with an edit overhang of 1,000 ticks. Sample 49
  is in these files; the [earlier two-item tail](https://github.com/Findefor/Z6ModKit/pull/44)
  was in different guests. The controls do not establish 51 fresh
  inputs, valid timing, a new effective profile or physical recovery.

| File | MOV SHA-256 |
| --- | --- |
| Direct and repeat | `af8e678f97a386a13258a33266dd681cf7c5081c05e9042f74061451a79f2831` |
| Inverse and repeat | `559fde0ed7f7d5c2143c8e1c79a3a6b124a6c8bab9d13b0a068a88120541b93c` |
| C1.62 control | `ad69a4b95bbacbbc1ac191b2c6814b47092f059acc0de58a0858b6f06dacc1a9` |

<a id="unshifted-replay"></a>
## Reproduce and continue

Public: `python3 scripts/check_w8_unshifted.py` and
`python3 -m unittest discover -s tests -p test_w8_unshifted.py`.
The compact witness includes hashes of the tokenized PX/BY rows
(JSON without spaces) and plane sequences, not original logs.
It checks relationships, not authenticity. Use the private roots to
verify the complete observations.

Use `pair` with the two original predicate runs (or reproduce them as
documented), plus distinct fresh `repeat`, `inverse` and `inverse_repeat` directories.
Use the same pinned Linux environment for all five isolated runs.

```sh
unset LAB_LATE_CLOCK
export LAB_BYTES=1
LAB_BARS=1 python3 -Bu scripts/run_w8_input_predicate.py "$master170" "$vendor" "$repeat/record" >"$repeat/record.log" 2>&1
LAB_BARS=invert python3 -Bu scripts/run_w8_input_predicate.py "$master170" "$vendor" "$inverse/record" >"$inverse/record.log" 2>&1
LAB_BARS=invert python3 -Bu scripts/run_w8_input_predicate.py "$master170" "$vendor" "$inverse_repeat/record" >"$inverse_repeat/record.log" 2>&1
python3 -B scripts/check_w8_unshifted.py --pair "$pair" --repeat "$repeat" --inverse "$inverse" --inverse-repeat "$inverse_repeat"
```

The inverse output directory and adjacent log were renamed together
to the standard `record` basename after exit, without changing bytes.
Use `--json` to inspect validated observations. Never change the
reference just because a different phase occurred.

**Next:** which event sets the first useful encoder tick relative to
the producer? The read phase differs by 41 ms here, not the explicit
38 ms control. Hold the model, build, source and initial settings fixed;
compare observable startup events without changing any timers. Hardware
remains **NO-GO**; recovery **UNVERIFIED**.

<details>
<summary>Evidence graph — unshifted clock controls</summary>

<!-- research-graph -->
```json
{
  "id":"exp.avc-w8-unshifted",
  "label":"Five marks and their inverses under the default model clock",
  "anchor":"unshifted-question",
  "runs":{
    "C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},
    "C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}
  },
  "scripts":["scripts/check_w8_unshifted.py","scripts/check_w8_input_predicate.py","scripts/run_w8_input_predicate.py","scripts/check_w8_selector_input.py","scripts/check_w8_selector_media.py","scripts/check_w8_pixel_audit.py","scripts/check_w8_input_bytes.py","scripts/check_w8_full_movie.py","scripts/w8_recorded_mov.py"],
  "conditions":"Synthetic bars on the scheduled model. Default clock in five predicate captures. Only C1.70 has independent repeats of direct and inverse.",
  "limits":"Not uninstrumented hardware. Selected callbacks, not all writers; no independent pre-container NAL probe. Skips, edit and timing defects remain.",
  "nodes":[
    {"id":"condition.avc-w8-unshifted","label":"Original timed keys, different observation set from earlier experiments. No causal inference from probe count to timing. No effective N-Log demonstrated.","anchor":"unshifted-method"},
    {"id":"claim.avc-w8-unshifted-necessity","builds":["C1.70"],"label":"The diagnostic 38 ms delay is necessary for current markers. Five direct marks and their inverses instead reach decoded IDRs with the default clock.","anchor":"unshifted-result","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.avc-w8-unshifted-control","builds":["C1.62"],"label":"Each target write is 37 ms after the corresponding read. The first IDR matches turn 3; four others have zero planes.","anchor":"unshifted-result","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"question.avc-w8-unshifted-start","label":"Which startup event determines the first usable read phase relative to the producer, without a clock override?","anchor":"unshifted-replay","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.avc-w8-unshifted","depends_on","exp.avc-w8-input-predicate"],
    ["claim.avc-w8-unshifted-necessity","depends_on","claim.avc-w8-cached-reader"],
    ["claim.avc-w8-unshifted-necessity","depends_on","claim.avc-w8-input-empty"],
    ["claim.avc-w8-unshifted-necessity","limited_by","condition.avc-w8-unshifted"],
    ["claim.avc-w8-unshifted-control","depends_on","claim.avc-w8-predicate-init"],
    ["claim.avc-w8-unshifted-control","limited_by","condition.avc-w8-unshifted"],
    ["question.avc-w8-unshifted-start","depends_on","exp.avc-w8-unshifted"],
    ["question.avc-w8-unshifted-start","limited_by","condition.avc-w8-unshifted"]
  ]
}
```

</details>
