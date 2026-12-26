# Nikon Z6 II: can N-Log pixels reach the internal AVC input?

**25 December 2026 · Stage 32 · C1.70 and C1.62 · FHD 1920×1080,
30000/1001 · target 8-bit 4:2:0 · offline only**

**Yes for one actual read by the existing software model under
supplied lower recording conditions. No demonstrated stock mode
on the camera.** The original code can configure log processing,
publish real card destinations and submit those same objects to the
internal AVC driver. The new result is not just a command match:
both planes of assignment 3 reach the model's IDR and the original
writer preserves that access unit. The other fourteen samples are
skips. The stock recording decision and active log profile still do
not coexist in the tested boots.

## Keep the evidence chains separate

| Execution | Observation | What it cannot establish |
|---|---|---|
| A. [Conditional lower session](../experiments/nikon-delivery.md), one CPU per profile per build | Same-session configuration → nonempty W8 queue → IIP completion → node 77 → AVC reads → closed MOV | A successful key, continuous buffer lifetime or hardware decoding of the commands |
| B. [Two cold HPD schedules](../experiments/nikon-rec-state.md) per build | Early N-Log prevents REC. Later HPD during accepted REC leaves processing Off until after STOP. | Pixel identity with A, the precise cause of the deferred switch, or all possible transitions |
| C. [Earlier Off recording controls](../experiments/nikon-late-rec.md#nikon-late-simultaneous) | Wide W8 and active recording can coexist under Off | Log processing or 10-bit AVC |
| D. [IIP](../experiments/nikon-iip-nibble.md) and [AVC](../experiments/nikon-codec-order.md) static analysis | Command fields, writers and descriptor order | Electrical operation, physical sample depth, sustained bandwidth or DMA order |

The arrows below apply **within** a row, not between experiments.

~~~text
B, early  HDMI report → qualified 3300 + 1688 → 0:512 → no REC intent
B, late   Off → recheck → OPEN → START → HPD, still Off → STOP
          → phase 6 candidate → close → phase 0 log → qualification

A only    supplied OPEN + phase and effective log snapshot
          → Nikon RGB generation and register upload → MIPU model ← generated FE RAW12
          → W8 DRAM → job 9 / IIP model → W1 Y+C → IRQ → Nikon worker
          → node 77 → native AVC queue and commands → model IDR read
          → access unit → Nikon MOV writer → modeled storage → independent decode
~~~

## Evidence matrix

CONFIRMED is limited to the named observation. SUPPORTED means the
evidence favors a mechanism, not that every required link ran in a
camera. REFUTED is scoped to the tested alternatives. A successful
experiment is not necessarily a successful recording.

| # | Proposition | Verdict and evidence |
|---|---|---|
| 1 | Original N-Log configuration applied | **CONFIRMED** in A: mode 21, six ROM windows, 618 original stores. All 15 measured gain, matrix and RGB regions agree with an independent N-Log header. B separately has actual log preview. [Selector and worker](../experiments/nikon-delivery.md#from-selector-to-bus) |
| 2 | Origin of RAW | **CONFIRMED** for synthetic FE input, not a sensor read. All 15 packed generations per build match across Off/N-Log/HLG, not merely the scene name. Four RAW mirrors are distinct from the two W8 backings. [Control](../experiments/nikon-delivery.md#from-selector-to-bus) |
| 3 | Stock W8 processing | **CONFIRMED** for the original first quartet's acquisition and two subscriber copies. **SUPPORTED** for common routing. Pixel calculations are modeled. **BLOCKED** for a fresh native MIPU lease after the quartet: no +8C refill; +70 retains pending entries while +90 progresses. [Lifetime](../experiments/nikon-delivery.md#ownership-and-the-two-orders) |
| 4 | Both W1 planes actually written | **CONFIRMED** in A: 15/15 distinct Y images, 1,620 ordered writes per assignment, full Y and C equal corresponding W8 prefixes. No LV peer read. **UNKNOWN** for physical narrowing. [Transfers](../experiments/nikon-delivery.md#ownership-and-the-two-orders) |
| 5 | Same object reaches AVC | **CONFIRMED** in A: 15 native submits, first five with no program; six triggers 178 stores. Inverting actual pairs gives 3,1,2,6,4,5,9,7,8,12,10,11 plus 15,13,14. [Independent ROM explanation](../experiments/nikon-codec-order.md) |
| 6 | Consumer reads those pixels | **CONFIRMED** for one model IDR: 2,073,600 Y and 1,036,800 C bytes from assignment 3, no intervening W1 rewrite. **REFUTED** for all 15 in the pin. POC, DTS and CTTS cannot turn 14 P-skips into new images. [Read and file](../experiments/nikon-delivery.md#ownership-and-the-two-orders) |
| 7 | Tone survives delivery | **CONFIRMED** for distinct decoded bytes at matched RAW. **SUPPORTED** for useful log-like eight-bit luma: 200 levels, monotone, about 26 codes per highlight doubling. Not a calibrated Nikon transfer. [Sweep and official reference](../experiments/nikon-delivery.md#tonal-survival-not-a-camera-calibration) |
| 8 | Active N-Log survives admitted REC | **REFUTED** for both B schedules. No log OPEN in the early case; no log RGB during accepted late-HPD REC. **BLOCKED** for a positive stock demonstration. [Controller](../experiments/nikon-rec-state.md) |
| 9 | Hardware limits established | **UNKNOWN**: actual W8 packing, IIP arithmetic, AVC input aperture and precision, last-use fence, concurrent resource and bandwidth margins. A physical incompatibility is not established by a conditional emulator or a menu veto. [Format evidence](../experiments/nikon-encoder-capability.md) |

**Presentation timing fails separately.** All six files have monotonic
packet DTS. Decoder output follows coded order, not PTS-sorted order;
strict passthrough framehash fails. The pixel test uses a counter only
on the verification pipe, not in the MOV. [Timing control](../experiments/nikon-delivery.md#delivery-time).

## What prevents recording?

**An explicit software decision precedes the encoder.** The
[decision path](internal-nlog-feasibility.md#2-where-the-recording-decision-is-made)
qualifies the FHD profile with 3300. N-Log adds reason 200h (512);
HLG adds 400h. The key consumes the cached result. A separate upper
request can rebuild the check. In B with HPD at 22 s, 3300/16A5/1688/16BF
is 1/0/1/0: no intent or lower OPEN. On both builds the preview has
+AC=5, +4D8=1, phase 0, mode 21 and pitch 3024.

**Starting first does not keep the desired producer.** With HPD at
36 s, REC starts under 0/1/0/0. OPEN (1,2,0), +AC=1, +4D8=1, phase
3 and mode 10 are consistent with ordinary RGB. Each expanded boot
includes 62 active jobs, 45 after HPD. There is no invocation of the
measured evaluator between START and STOP. The same evaluator runs
again after STOP in phase 7 with Off. The [first observed +44=0](../experiments/nikon-rec-state.md#nikon-rec-state-selector)
is in phase 6 before file close. Effective 1688=1 is observed after
close in phase 0, before 3300 rises. This separates selector,
publication and qualification; it does not prove a specific phase
guard. All four expanded **host exits FAIL** on QMP reset after the
observation interval. A reduced C1.70 reverse repeat exits cleanly.
These are guest-state findings, not four successful host runs.

**Neither pitch nor ordering explains the veto.** Per build,
[early HDMI 10 Off](../experiments/nikon-lane.md#nikon-lane-contrasts)
has 62/62 at 2016, late 10 Off has 80/80 at 3024, and late 8 Off
has 80/80 at 2016. In [separate FHD selectors](../experiments/nikon-route-scope.md)
+AC bit 2 and +4D8 distinguish modes 6/7, 10/11 and 21/25 even at
the same job 9. Wide is compatible with REC; it does not imply log.

The [two FHD builders](../experiments/nikon-iip-nibble.md) put 4 in
+68 bits 7:4 of nodes **6, 15, 16** for nonzero +7CC, with limits
4095. The narrow case uses 0 and 255. Node 14 retains its prior field.
Not card-exclusive. No pixel shift is proved. In 34 presets the
[original descriptor service](../experiments/nikon-codec-order.md)
rotates complete records for 14 order-3 entries, not the 20 order-1
entries. Both paths give +E48=400h. No independent depth producer in
that scope. FHD 8-bit remains **PLAUSIBLE** as a research target.
This says nothing decisive about a higher-depth hardware mode.

[External review](native-comparison.md#stage-32--p6--public-metadata-refresh):
the reported mixed Z6 II RAW and MOV run supports concurrent
consumers, not a common log image or frame-for-frame identity.
Z7 II bitrate changes and Z30 still-color processing answer different
questions. No external code or changed model pin entered A.

## Highest-value next discrimination

**Follow-up:** [Stage 33](native-profile-lifecycle.md) resolves the
worker and scheduler timing below; the stock log START remains open.

The [existing C1.70 38 vs 42 s STOP contrast](../experiments/nikon-reverse-hpd.md)
already rules out a fixed post-plug delay in that window. Do not replay
it for timestamps alone. Use those schedules with new observations of the
display callback, **first request for the output builder**, its queue
and caller, +44 construction, comparison against 40000113, setter,
1688 publication, 3300 qualification and actual MIPU RGB. If no
request is made while recording, look upstream of the builder. If
it is queued but not consumed, identify the phase-dependent service.
If consumed, distinguish unchanged +44 from a deferred commit.
Include early HPD as positive log control and late 10 Off as wide REC
control. Do not equate any single property write with log delivery.

Only an admitted run retaining real log processing would justify a
new boot-level ownership test against the [strict gates](../experiments/nikon-command-order.md).
No camera commands, firmware changes or physical experiment are implied.
