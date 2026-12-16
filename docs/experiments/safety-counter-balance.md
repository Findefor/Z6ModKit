# IIP counter balance is not frame recovery

15 December 2026 · Nikon Z6 II · L0–L1 only · [Decision record](../safety/STATUS.md)
· [Trace](safety-counter-balance.json)

Both words can go from zero to `FFFFFFFF` on a real guest timeout,
but they belong to different receivers. A second report can compensate
one word numerically while leaving the other at one. Both can finish
at zero on a frame that **skips**. A later frame can finish at the same
zero pair without any new modeled W8 reads or output writes.

## Question and predictions

Are `cell+8C` and `cell+90` report balances, special states, or artifacts
of missing initialization? A sentinel-only interpretation predicts a
special assignment or a special exit from `FFFFFFFF`. An arithmetic
balance predicts an ordinary subtract at zero and the same callback
add through `FFFFFFFF` back to zero. A missing-initialization account
would not produce two observed stock zero stores in the running fixture.
To distinguish arithmetic from event order, hold one report until the
same deadline, and reverse whether IRQ dispatch or expiry is first.
To test recovery rather than just a word value, require the actual wait
result, downstream skip and independent modeled I/O observations.

## Inputs and replay

Base `c09e8c3` and the [Stage 3 fixture](safety-frame-chain.md#safety-image-chain);
[stock extraction and provenance](mipu-avc-frame-identity.md#inputs-and-method).
The runner uses the stock Thumb master at `10020000`. All instruction and
RAM addresses below are runtime hex, except explicitly marked file offsets.
Apple Silicon macOS, Python 3.9.6, Unicorn 2.1.4, Capstone distribution
5.0.9 and NumPy 2.0.2. The device adapters and pin
`663416a2eebf9ea67c6e4fd3bfe5e05606525975` are unchanged from Stage 3.

| Build / extracted master SHA-256 | Executed, fresh guest per schedule | Run |
| --- | --- | --- |
| C1.70 `eg1850_mas_01700` `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` | Seven schedules | PASS, primary |
| C1.62 `eg1850_mas_0162a` `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` | Six decisive schedules; no repeat of the F18 two-timeout extension `lane3-silence` | PASS, confirmation |

All six matched schedule snapshots agree after mapping the build-specific
instruction PCs; startup RAM and ROM addresses are recorded per build.

```sh
"$py" scripts/check_safety_counter_balance.py C1.70 "$master170" --check-trace
"$py" scripts/check_safety_counter_balance.py C1.62 "$master162" --check-trace
"$py" -m unittest discover -s tests -p 'test_safety_counter_balance.py'
```

The [runner](../../scripts/check_safety_counter_balance.py) rejects any
other extracted master before execution. Use `--trace` to inspect the
result or `--trace --schedule lane3-two` to isolate one guest. The public
tests only check recorded observations and reject changes to the witness;
they do not execute the private master.

The mode-6 guest starts with the original Stage 3 callbacks, factory,
event services and modeled normal IPCU exchange. The runner compares
the bound F12/F13 prefix against the existing traces and continues the
same guest through F22 with the original look-ahead factory. It changes
only the schedule of genuine modeled IIP report dispatch and kernel
expiry. MIPU completion is separate, as in Stage 3. The trace retains
counter accesses, wait calls, event marks and IIP activity for F16–20.
Nothing seeds, repairs or replaces either counter, register comparison,
guest WAIT result, event flag or skip. The sensor, interrupt and virtual
clock inputs, incomplete renderer, RAM, scheduler and IPCU peer are
model boundaries; neither a camera nor Core B executes here.

<a id="counter-arithmetic"></a>
## The two instructions are arithmetic

`static, emulated` · **Supported** as report balances in the tested
mode-6 interval; **refuted** as an absorbing sentinel or saturation at
zero in the observed paths. The two stock ROM words are zero. A separate
startup observation executes the scatter copy (`STM` at `10020072`),
records both writes, and compares source and destination bytes. The live
guest uses that initialization and separately executes both zero stores
in the stream setup/reset routine before the first LV report, at the
PCs below. This is not a run of that reset after a fault.

| Role, in +8C then +90 order | C1.70 | C1.62 |
| --- | --- | --- |
| Scatter source (first word; file offset) | `12406478` (`23E6478`) | `123ED5C0` (`23CD5C0`) |
| Counter destinations (RAM) | `C1864864` / `C1864868` | `C18643EC` / `C18643F0` |
| Stream setup/reset stores zero | `10265A42` / `10265A46` | `10265906` / `1026590A` |
| Qualifying report add stores | `10263DDE` / `10263D30` | `10263CA2` / `10263BF4` |
| Counter comparison loads | `1026A33E` / `10269492` | `1026A202` / `10269356` |
| Threshold branches (signed `BGE`) | `1026A342` / `10269496` | `1026A206` / `1026935A` |
| WAIT-path subtract stores | `1026A3C2` / `102694C8` | `1026A286` / `1026938C` |
| Early WAIT-path zero stores | `1026A3C6` / `102694CC` | `1026A28A` / `10269390` |

The report path has separate initial allowances, then ordinary
`LDR; ADDS #1; STR` for each word before posting its separate bit. The
first LV at the F12 setup boundary increments +8C but not +90. For
`arg+64 > 5` the respective receiver compares the signed 32-bit value
against four in this configuration. `FFFFFFFF` compares as minus one,
not an unsigned backlog of 4,294,967,295. In the WAIT branch the receiver
clears its bit, then `LDR; SUBS #1; STR` runs even if the wait expired,
before skip is decided from the result pattern. Up to `arg+64 = 5` the
WAIT path instead stores zero. The [above-threshold branch](safety-frame-chain.md#safety-counter-fork)
also decrements, but is not entered in these new schedules.

The access watch starts before the live binding and checks each read
and write on these two words in the selected window, rather than
inferring either counter from a frame or another field. The observed
listeners and consumers explain the values through that window. This
is **not** a whole-image cross-reference census or proof that no other
mode, task or reset path ever uses these words differently.

<a id="counter-balance-schedules"></a>
## One report per frame does not erase a deficit

`emulated` · All pairs below are signed displays of **(+8C, +90)**.
First change after the normal prefix: F17 lane 3 parks at zero and
receives no report. The native expiry returns 0, the receiver stores
minus one to +90, and the graph already has skip when 4.2 would run.
Thus +8C is untouched. In the independent shifted prefix the F17 lane-3
WAIT returns immediately from an old bit, taking +90 from one to zero.
Without another report after that store, 4.2 actually parks at +8C=0,
expires, stores minus one, and sets downstream skip.

| Schedule | F17 tail | F18 intervention → tail | F18 terminal skip |
| --- | --- | --- | --- |
| `current` | (0, 0) | One report during a real park → (0, 0) | 0 |
| `lane3-silence` (C1.70 only) | (0, −1) | No report, second expiry → (0, −2) | 1 |
| `lane3-one` | (0, −1) | One report before expiry scan → (0, −1) | 0 |
| `lane3-two` | (0, −1) | Two serviced reports before the consumer resumes → (1, 0) | 0 |
| `lane3-expire-first` | (0, −1) | One report after expiry scan, before clear/store → (1, −1) | 1 |
| `aux-one` | (−1, 0) | One report during park → (−1, 0) | 0 |
| `aux-two` | (−1, 0) | Two reports during one wait interval → (0, 1) | 0 |

For `lane3-one` and `lane3-expire-first`, the same modeled report is
serviced at tick 4108. In both, the IRQ adds one to each word and
+90 briefly reads zero. Only IRQ-first wakes lane 3 with success. In
expiry-first the TCB is already ready with the timeout result; the
report sets the bit but does not retroactively change that result.
4.2 then does not consume, so its bit and +8C=1 remain. A latched bit
does not identify the successful wake, and neither does a zero read.

For the tested post-threshold windows the local balance is
`old + qualifying callbacks − executed consumes (mod 2^32)` for each
word. One callback plus one consume preserves a pre-existing deficit
despite restored waits. Two reports and one consume cancel minus one
in one word and add one to its sibling; these reports are scheduled,
not measured physical bursts. When both receivers consume once per
qualifying report, that schedule cannot remove a difference between the words.

<a id="counter-zero-not-recovery"></a>
## Two zeros do not verify recovery

`emulated` · **Refuted**: yes/no recovery can be determined from the
counter pair. In `aux-two`, F19 arrives at (0, 1) with no lane-3 bit.
It parks, gets no report, then expires. The subtract from one produces
(0, 0) without another 4.2 consumption, but F19 **skips**. At F20 one
report and both consumers return to (0, 0) with no terminal skip;
that turn has **zero modeled W8 reads and zero output writes**. Both
normal-ordered F18 reports in `lane3-two` also have zero of both.
These are different observables, not a joined sensor-to-file run.
Neither number proves an image completed, a previous frame was recovered,
all work was drained, or any device was reset.

**Follow-up (C1.70):** [three distinct current-wait controls](safety-ring.md#ring-zero)
hold report order fixed and compare the selected destination with the
current descriptor at a zero pair. They are not this `aux-two` run.
The actual consumer's last read after the expiry history is still open.
No change in physical admission follows from this experiment.

<details>
<summary>Evidence graph record</summary>

<!-- research-graph -->
```json
{
  "id": "exp.safety-counter-balance",
  "label": "Safety: separate +8C and +90 balance after wait expiry",
  "anchor": "counter-arithmetic",
  "runs": {
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}
  },
  "scripts": ["scripts/check_safety_counter_balance.py","scripts/check_safety_frame_chain.py","scripts/safety_frame_chain.py","scripts/check_safety_late_event.py","scripts/avc_w8_lane.py","scripts/avc_w8_port.py","scripts/avc_w8_mipu.py","scripts/movie_iip_model.py","scripts/w8_ipcu_model.py","scripts/trace_iip_completion.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py"],
  "conditions": "Stock mode-6 FIFO. Native initial zero writes, two monitored words, controlled report and expiry order; C1.70 seven schedules, C1.62 six confirmations.",
  "limits": "Synthetic device events, incomplete renderer, no autonomous cadence, joined movie, full firmware boot or physical reset test.",
  "nodes": [
    {"id":"object.safety-counter-cell8c","label":"4.2 balance word","space":"runtime-ram","addresses":{"C1.70":"0xC1864864","C1.62":"0xC18643EC"}},
    {"id":"object.safety-counter-cell90","label":"Lane-3 balance word","space":"runtime-ram","addresses":{"C1.70":"0xC1864868","C1.62":"0xC18643F0"}},
    {"id":"object.safety-counter-aux-wait-decrement","label":"4.2 subtracts one from cell+8C after WAIT and clear when arg+64 exceeds 5","space":"runtime-code","addresses":{"C1.70":"0x1026A3C2","C1.62":"0x1026A286"}},
    {"id":"claim.safety-counter-arithmetic","label":"Both words receive stock zero stores, then qualifying adds and unguarded WAIT-path subtracts through FFFFFFFF in the tested mode-6 cases.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.safety-counter-compensation","label":"A second qualifying report can compensate the deficit in either word while leaving the other at one. At the same tick, an expiry-first report is not consumed by skipped 4.2.","anchor":"counter-balance-schedules","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.safety-counter-zero-recovery","label":"A zero pair verifies graph or content recovery. F19 skips at the zero pair; F20 is non-skip at that same pair without modeled W8 reads or output writes.","anchor":"counter-zero-not-recovery","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"condition.safety-counter-diagnostic","label":"Report/expiry controls and two-word watch in a bounded renderer; no image identity, whole-master caller inventory, connected file or hardware reset inferred.","anchor":"counter-zero-not-recovery"},
    {"id":"question.safety-counter-output-witness","label":"After the specific aux-two expiry history, which active bytes and last reader, if any, can be tied to the current card at a zero pair?","anchor":"counter-zero-not-recovery","evidence":["unverified"],"hypothesis":"open","builds":["C1.70"]}
  ],
  "edges": [
    ["exp.safety-counter-balance","depends_on","exp.safety-frame-chain"],
    ["claim.safety-counter-arithmetic","depends_on","object.safety-counter-cell8c"],
    ["claim.safety-counter-arithmetic","depends_on","object.safety-counter-cell90"],
    ["claim.safety-counter-arithmetic","depends_on","claim.safety-counter-threshold"],
    ["claim.safety-counter-arithmetic","depends_on","object.safety-counter-aux-wait-decrement"],
    ["claim.safety-counter-arithmetic","limited_by","condition.safety-counter-diagnostic"],
    ["claim.safety-counter-compensation","depends_on","claim.safety-counter-arithmetic"],
    ["claim.safety-counter-compensation","depends_on","claim.safety-counter-recovery"],
    ["claim.safety-counter-compensation","depends_on","claim.safety-f13-order"],
    ["claim.safety-counter-compensation","limited_by","condition.safety-counter-diagnostic"],
    ["claim.safety-counter-zero-recovery","depends_on","claim.safety-counter-compensation"],
    ["claim.safety-counter-zero-recovery","limited_by","condition.safety-counter-diagnostic"],
    ["question.safety-counter-output-witness","depends_on","claim.safety-counter-zero-recovery"],
    ["question.safety-counter-output-witness","depends_on","question.safety-downstream-account"]
  ]
}
```

</details>
