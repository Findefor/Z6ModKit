# Z6ModKit research status

Updated 31 December 2026 · Nikon Z6 II C1.62 and C1.70 · Offline only

## Can the stock camera record N-Log internally?

**Stage 51 · [Wide W8 addressing and the live reader](experiments/nikon-layout51.md).**
Both builds: Nikon's generic (1,2) helpers add **2 bytes per x+2**
and include **1,130 UV rows**. Job 9 instead programs a relative
channel-8 window; its optional length path was not taken. Modes 11
and 21 share the measured wide reader controls. Mode 21 writes
+E14=1, then explicitly 0 before job 4 after a parameter clear.
The model still transfers 2,014 active bytes per row and only 565 UV
rows. No observed in-row residual or second half. No new pixel model,
file or hardware claim. [Missing evidence](experiments/nikon-layout51.md#layout51-hardware).

**Stage 50 · [Which pixels reach SIDE?](experiments/nikon-source50.md)**
Both builds: the original W8 constructor selects pitch 3024 vs 2016.
In five targeted jobs the model fills and reads all 3,413,730 active
**byte** samples, not the gaps. First reader W3, or W1 when W3 is
rejected. The intermediate image responds to W8; final diagnostic W2
does not. Twelve isolated low-bit collisions per build rule out exact
recovery from the measured W8 alone. The extra precision comes from
the pre-byte RAW tap, **not** from a demonstrated Nikon packing.
With an independent witness ring, manual STOP closes 101 diagnostic
NLC8 images per build. Three trailing RAWs still lack a timely
successor. Historical phase FAIL, physical capability UNKNOWN.
No W8-only 12-bit file. [Next measurement](experiments/nikon-source50.md#source50-next).

**Stage 49 · [Guest movie_nlog port](experiments/nikon-movie49.md).**
**100 consecutive unique images from the first RAW after REC** on
C1.70 and C1.62, one 4 s NLC8 per cold run. A separate menu On →
REC/stop → REC/stop → Off control closes 1 then 25 images per build.
Three trailing RAWs before each stop are not saved. Synthetic preview
21/9, N-Log at W2, 1920×1080 25p 12-bit 4:2:2, two guest NEF calls
per image and guest FAT. No HDMI, AVC, MOV or audio. New fixed
per-build phase, **not** a pass of the historical absolute-phase test.
Neither stock internal recording, physical 12-bit processing nor
continuous W8 ownership is established.
[Passive 29/6](experiments/nikon-fx49.md) uses W3, not the tested W2.
[Earlier recording](experiments/nikon-lifecycle49.md) changes the
next allocation; [SIDE](experiments/nikon-side49.md) and
[W8](experiments/nikon-w849.md) show why storing just a pointer fails.

**Stage 48 · [One closed preview NLC8](experiments/nikon-nef48.md).**
An experimental recorder in guest RAM, not stock REC. The [original
Nikon NEF service](experiments/nikon-nef48-service.md) handles two
requests per image. The guest file service closes one file on FAT;
full Y and UV reads, independent unpack and ztools core → FFV1 agree.
No HDMI, AVC, MOV or audio. Early trigger: 5/7 consecutive on C1.70,
7/7 on C1.62, then 13/25 on C1.62. A later fixed start on
C1.70 failed before the first copy (unaligned W8). No 100-frame test.
[Assignment epochs](experiments/nikon-nef48-side.md) and
[object probes](experiments/nikon-nef48.md#nef48-life) locate a small
descriptor before dequeue at the two early gaps. Model 12-bit 4:2:2
with horizontal Y pairs, **not** physical W8 or camera throughput.

**Stage 47 · [Direct preview → guest files](experiments/nikon-route47-direct.md).**
An experimental guest RAM change selects wide preview without HDMI.
The original file service stores distinct FHD25 model N-Log frames
on FAT, with no AVC or MOV. Both builds: 100 verified in 157 display ticks.
Longest run seven consecutive FE inputs; not continuous. Full 12-bit 4:2:2 is supplied
by a separate pre-byte model tap, **not** proven on EXPEED or via
the contents of W8. No hardware testing.

[Q18](experiments/nikon-route47.md) and [the producer](experiments/nikon-route47-producer.md):
C1.70 Off selects a zero W8 after reuse before queue consumption.
No evidence to change the guest color choice. [Mode 10 SIDE](experiments/nikon-route47-side.md)
is narrow in REC; both planes can be overwritten next tick.

**Stage 46 · [Does the FHD AVC configuration need to change?](experiments/nikon-avc46.md)**
No evidence it does, on either build in the offline test. Matched
cold first takes with guest menu On vs Off: 594 / 575 CPU writes
per take (C1.70 / C1.62); 110 change per build, all W1 addresses,
none after matching their descriptor roles. [Card and AVC working
slots are distinct](experiments/nikon-avc46-layout.md). The only
changed model reply is the final byte count. Both close original
guest movies; [no On label](experiments/nikon-avc46-tags.md) in
the compared headers. **Not** a hardware result. The basic model
only loads IDRs. C1.70 Off even encodes a blank input at sample 16;
next compare its Q18 IIP programming and completion against On.
Whole-file purity BLOCKED, continuity FAIL, Hardware NO-GO.

**Stage 45 · [Internal N-Log in the guest Movie menu](experiments/nikon-menu45.md).**
One On confirmation, two recordings, explicit Off and a third
recording, in one isolated boot per build. No HDMI. Nikon closed
three original FAT movies on each build. The complete model profile
matched all 204 / 203 jobs (C1.70 / C1.62). Visible verified sources
per clip: **3 / 2 / 3** and **4 / 1 / 3**; with strict ownership:
**2 / 1 / 2** for each. [Mixed inputs and missing ownership](experiments/nikon-menu45.md#menu45-files)
block whole-file purity. Continuous fresh output fails. This is
a volatile guest modification and software AVC, not a stock feature
or a hardware demonstration. [Stage 46 resolves the direct gap writers,
not their upstream inputs](experiments/nikon-avc46.md#avc46-carry).

**Stage 44 · [stock control and real input ownership](experiments/nikon-ownership44.md).**
No stock internal N-Log shown. The unchanged Off guest also has
mixed, missing and out-of-order images with HDMI absent and the same
per-input software AVC. Over the first 51 loads per lane:

| C1.70 / C1.62 | Stock VA | Guest Off V0 | Guest N-Log V1 |
|---|---:|---:|---:|
| Unverified | 8 / 9 | 11 / 10 | 11 / 12 |
| Distinct verified FE shown | 41 / 40 | 38 / 39 | 39 / 38 |

* [Stock overlap](experiments/nikon-ownership44.md#ownership44-stock):
  9/23 V1 losses recur at the same coded index, 16/23 at the same
  relative IIP turn; 12/23 agree on turn **and** failure kind.
  Timing moves the phase on C1.70. This is a stand discrepancy,
  not a measured cost of the guest modification or a camera defect.
* [Passive CPU evidence](experiments/nikon-ownership44.md#ownership44-live):
  on all 34 relative-zero turns in the later N-Log runs, +94 has
  returned before the +90 quartet is available. The descriptor word
  changes. Independently, the fourth live row can already refer to
  the next command. No forced holds or address fixes.
* Later STOP: **50 / 49 distinct N-Log FE shown** in one MOV per
  build, 75 coded, 74 shown, 66 pre-key loads. First 51 unchanged.
  Longest consecutive run **two**, not 60. The extra generations
  come from duration. Movement PASS, continuity FAIL.
* Next feature question: can a native guest-side option control
  the demonstrated color branch consistently across starts, restarts
  and return to Off, with no external selector writes? Compare to
  stock at matched IIP turns. Retain strict recording checks, but
  do not gate functional development on perfect peripheral timing.
  Hardware NO-GO.

### Earlier switch baseline

**Stage 43 · [one changed guest function](experiments/nikon-session.md)
is sufficient in QEMU, not evidence of stock camera support.** The
guest reads a switch, not a per-frame host correction. No legacy DR42
events (not an independent all-writer count). HPD low, mode 10 throughout recording, no graph 21.
Admission, manual STOP, MOV writer and FAT remain Nikon's.

| One MOV per build | M1 High · verified FE / shows | Per-input V1 · verified FE / shows | Consecutive |
|---|---|---|---|
| C1.70 | 3 / 44 of 59 | 39 / 39 of 59 | 2 at most in V1 |
| C1.62 | 3 / 44 of 59 | 38 / 38 of 59 | 2 at most in V1 |

* [Original inputs](experiments/nikon-session-origin.md): history on
  F1, a fresh property value on later factories. Both paths converge
  before the link. Signal alone stays Off. [Crossed RAW replay](experiments/nikon-session.md#session-raw)
  separates exposure and processing; it is not file evidence.
* [Second clip](experiments/nikon-session.md#session-return): guest profile
  returns to Off on both. C1.70 M2E passes (29/29 verified Off
  presentations); C1.62 M2E remains BLOCKED (14/29, next input mixed).
* [Movement PASS, continuity FAIL](experiments/nikon-session.md#session-motion).
  V1 is a different software encoder configuration, not High.
  [FE14 → FE4 at input vs actual presentation](experiments/nikon-ownership44.md#ownership44-archive).

### Previous repeated-input baseline

**Stage 42 · [direct mode 10 without HDMI](experiments/nikon-direct.md):
three confirmed post-START N-Log sources in one closed guest MOV
on each build.** This requires a repeated, deliberate RAM input in
the model. **No stock menu route or physical recording demonstrated.**

| Repeated input D | Attributed sources in order | Full log shows | First two IDRs | Continuous |
|---|---|---|---|---|
| C1.70 + cold repeat | FE14 / ? / FE36 / FE59 | 44/59 | FAIL | FAIL |
| C1.62 | FE4 / FE27 / FE42 / ? | 44/59 | PASS | FAIL |

* [First loss](experiments/nikon-direct.md#direct-rebuild): a single
  input lets Nikon load log RGB. On the next real initialization the
  matrices revert independently. Three extra preset bytes do not
  prevent this on C1.70. Repeating **only** the selector on fresh
  configurations keeps the full model transform.
* [File evidence](experiments/nikon-direct.md#direct-card): 60 coded,
  59 presented, 4 distinct pictures, 55 repeated presentations.
  One IDR remains unattributed per file. Stock REC and writer, diagnostic 8-bit AVC.
* The selector question is revisited in Stage 43 above.

### Previous stock-transition baseline

**Stage 41 · recording across 21 → 10: FAIL in full 162R.**
In these transition trials, **zero** confirmed visible mode-10 N-Log sources in a closed
MOV on either build. No 21 + 10 pair. No new camera or guest run.

* [Attempt 20](experiments/nikon-input-gap.md#input-gap-clock) fails
  before F1 readback by 168.785–169.070 ms. One unassigned entry at
  ACK15. Two more would not cover the next observed triple before F1.
* [A single miss](experiments/nikon-avc-worker.md) suffices with the
  running policy. Service of 240h completes group one then sets 7.
  Input and bank assignment can continue without further staging.
* [Manager state 4 excludes admission](experiments/nikon-manager-gap.md).
  The return from the outstanding call is later than failure. Its
  unsampled interior is not a measured sleep. Later STOP in D adds no input.
* [Guarded issue](experiments/nikon-input-gap.md#input-gap-policy)
  works on copies of both builds. Next: find whether a real FHD
  selection supplies **both** 18s and retry service before REC.
  No live switch into that policy has been demonstrated.

### Previous mode-10 baseline

**Stage 40 · two visible N-Log sources from mode 10: FAIL on both
builds.** Zero confirmed. [Mode 10 really records Off](experiments/nikon-mode10.md#mode10-movie):
FE139/154 in 170T and FE137/152/167/174 in historical 162C. The new
162U has a mixed second input, **not** an equivalent replay. The
single visible log source in 162R is still FE155 on **21**.

* [The phase gate](experiments/nikon-mode10.md#mode10-copy) can restore
  the log word **and** select 10. Original instructions on private
  copies then build the six log RGB windows. No cold pixel claim.
* [The interrupted F1](experiments/nikon-launch.md#launch-interrupt)
  reaches the pool 4.727 ms before STOP, not a running registration.
  [The color consumer](experiments/nikon-mode-color.md) loads Off in
  the actual mode-10 controls. Later descriptor copies alone do not rearm RGB.
* Stage 40 question: can the producer cover refill 20/21 across the change
  until node 1 runs, before worker state 7? No hardware test.

### Previous route baseline

**Stage 39 · two distinct post-START N-Log images in one closed MOV:
FAIL.** On C1.70 the new 30p [VIC 32 run](experiments/nikon-routes.md#routes-record)
preserved mode 21 through REC intent, **not** START. Release followed
intent by 22.846640 ms. On C1.62 the strongest fully evidenced file
is still 162R: FE155, 14 presentations. No hardware demonstration.

* [Saved choice](experiments/nikon-output.md): current 0100 is a word.
  Cold 0→1→0 changes the withdrawal decision without a panel change.
  [Early mask 3](experiments/nikon-routes.md#routes-choice) actually
  clears 04. Candidate 2 is not a switch.
* [Rate versus color](experiments/nikon-routes.md#routes-components):
  matching 6/6 eliminates one difference, not STANDARD or the 46E
  change. Next test the order of profile rebuild versus phase entry.
* [New producer](experiments/nikon-reroute.md): the recording graph
  accepts new frames, but in C the address that held log FE68 at
  enqueue already contains Off at the encoder. Reused storage is not
  continued ownership. [External scope](nikon/native-comparison.md).

### Previous panel baseline

**Stage 38 · two distinct N-Log images shown in one closed MOV: FAIL.**
C1.70: zero verified; the original job retired before the first key.
C1.62: one (FE155, 14 presentations). The [light observations](experiments/nikon-panel.md#panel-replay)
matched the corresponding guest ledgers and the 162R MOV. A separate
C1.70 run with added stops **changed the order** and is not pooled.

* [Input](experiments/nikon-panel.md#panel-input): GPIO 6.2, not 6.5.
  Two consecutive mismatches change the saved value. Testing an actual
  level transition across START is BLOCKED by the pinned board's inputs.
* [Changed output](experiments/nikon-panel.md#panel-early): skipping the
  late call is insufficient. With open gates and low 3300, the synchronous
  caller builds 3 or 6. Both remove lane 04 on copies. No such send on
  the measured withdrawal: unchanged 2 led to the normal late mask 2.
* [Next](nikon/native-profile-lifecycle.md): can a real changed request
  close the early gate and avoid later withdrawal in the same registration?
  No proof of hardware recording. Hardware NO-GO.

### Previous display baseline

**Stage 37 · two visible N-Log images in a single closed MOV: FAIL.**
The repeated C1.62 recording still shows **one** log source (FE155,
14 presentations). No equivalent active N-Log result on C1.70.
This tests firmware on the model, not the physical encoder.

* [Why the delay?](experiments/nikon-display-dispatch.md) The signal
  arrived while the display task was busy. The next wait delivered
  2186h. From 3300=0 to START dispatch: 677.916480 ms; from there
  to display dispatch: 507.828672 ms. No D7 repost.
* [Why the release?](experiments/nikon-display.md#display-active)
  Output remained 2. Once the late check returned zero, no further
  REC condition separated it from disable. The packet cleared 04
  in the template. The next merge selected 10 despite restored tone.
  In Off on **both** builds, dropping HPD during REC instead deferred
  the property change until after STOP. A new job used the old slot.
  [24p on C1.70](experiments/nikon-display.md#display-rate) changed
  sensor timing but did not change negotiated VIC 34 or connected +D4.
* [Where is the second image?](experiments/nikon-display-frames.md)
  No completed W1 for packet 18. Separately, pop 19 succeeded, 20/21
  failed and state 7 preceded PX15. Result 16 reached the ring, not
  staging. All were observed in **this** 162R. The Off controls can
  publish two sources but do not establish continuous advancement.
* [Next test](nikon/native-profile-lifecycle.md): can a normal output
  transition skip the late test **without** an earlier disable, with
  the original registration and a second presented N-Log source?

### Prior comparison

**Stage 36 · two visible N-Log sources in one closed MOV: FAIL.**
One verified source (FE155, 14 presentations) in the C1.62 guest.
No evidence of continuous internal N-Log or physical encoder support.

* [The executed comparison](experiments/nikon-decision-compare.md):
  in C1.70 preview the two mode-21 inputs still have +AC=5 and
  log tone. With 3300=0 the [setter](experiments/nikon-decision-graph.md#decision-rate)
  bypasses the rate query and supplies 6 instead of 4 at CFG+D4.
  That alone flips the
  original comparator on copies. The service accepts a rebuild of 21.
* [The live instance](experiments/nikon-decision-graph.md):
  the last KEEP really produces FE127 through W1. Teardown consumes
  the command for 21. A **later** phase-1 request selects 10 from
  idle. Keeping the sink instead gives 359 KEEP decisions but both
  REC keys are rejected.
* [Active REC on C1.62](experiments/nikon-decision-graph.md#decision-active):
  the partial copy absorbs 4→6 **before** comparison. Sixteen
  rechecks keep 21. After lane loss the seventeenth still compares
  equal, but the selector chooses 10 despite restored tone.
* [What AVC reads](experiments/nikon-decision-frames.md) is not
  frozen at enqueue. On C1.70 the second IDR's pair changes from
  log FE68 to Off FE154. On C1.62 a completed log image can instead
  survive the producer without making it into another published group.
* [Manual Off control](experiments/nikon-decision-file.md), both
  masters: FE228 and FE251 generated and loaded before STOP; 30
  samples, 29 presentations (14+15), 28 skips. No differences outside
  the marker guard. Two visible sources are **not** continuity.
  See the [updated mechanism map](nikon/native-profile-lifecycle.md).

### Previous boundary

**Stage 35 · two N-Log sources in one closed MOV: FAIL.** One verified
source in the C1.62 closed guest file. Two other boots each reach AVC
with FE155 and FE160, but neither closes. No physical-camera result.
See the [lifecycle map](nikon/native-profile-lifecycle.md).

* [Original graph](experiments/nikon-stream-cfg.md): START clears
  1688, not the applied log transform. A later display update removes
  a lane. The history merge restores tone but carries +AC=1; mode
  21 exits, job 9 is released and MIPU stops before STOP.
* [Two independent checks](experiments/nikon-stream-boundary.md):
  PX15 reads both planes as zeros. Before it arrives, two failed
  input pops have already put the stock worker into state 7. The
  second IDR reaches the result ring but not staging.
* [Error relay](experiments/nikon-stream-boundary.md#stream-relay):
  the refill error sets reason 5. On the next tick, callback 6
  wakes the movie worker, which sends 43040109(3) before RX.
  [STOP owner](experiments/nikon-stream-stop.md): owner 4 is **not**
  dispatcher phase 4. The internal key participates in posting the
  latter. [Delay one Ex MCU packet](experiments/nikon-stream-wire.md)
  and STOP moves by +408.411440 ms; graph release and end do not.
* [Portability](experiments/nikon-stream-order.md): O handles the
  first key before withdrawal. S reverses that order and admits Off.
  The selected REC branches match after verified call relocation.
  The [C1.70 G2 manager](experiments/nikon-stream-cfg.md#stream-cfg-same)
  retires a preview targeting **21→21** before the display disable.
* **Next:** capture both inputs and the first differing predicate of
  the stock preview comparison on C1.70 G2 versus a retained pair.
  Does it request replacement even with identical lane and tone?
  Do not assume the C1.62 recording trigger applies in preview.

### Stage 34 · C1.62 baseline
[Stage 34 overlap](experiments/nikon-overlap.md): after HDMI withdrawal
both REC checks pass while 1688 is still live. The actual register
set survives its clear. FE155 reaches one modeled IDR; the other 14
samples are skips. The guest stops without another REC press. The
same key pair admits Off on C1.70. No continuous or physical proof.

[What happens when HDMI falls](experiments/nikon-producer.md): both stock masters request
stream teardown. The #99 FHD trace also hid a smaller preview write.
On the repeated #99 schedule the first new preview already receives
ordinary RGB, before the next record request. The key cache, live
properties, active register image and card consumer are different witnesses.

* [Actual IIP dispatcher](experiments/nikon-job-route.md): job 9 uses
  the second builder at setup. A settled stream can acquire a card
  consumer without rebuilding. In C1.62 O two submit calls precede
  the live clear, 17 follow. The final marked frame never submits.
* [Pending check](experiments/nikon-lifecycle.md#lifecycle-pending-validation):
  missing snapshots now fail in the required modes. The original 24
  controls pass. [External comparison](nikon/native-comparison.md).
* The earlier questions about +AC and the internal key are addressed
  above. Do not treat 1688 or an encoder counter as pixel proof.

### Stage 33: [profile lifecycle and mode matrix](nikon/native-profile-lifecycle.md)

* [Connection and owner](experiments/nikon-output-request.md): a late
  display report schedules connection retries. STOP independently
  samples the display before the connection succeeds.
* [Matched cold boots](experiments/nikon-lifecycle.md): on both
  builds the STOP resolver queues 19 descriptors. The wake runs, but
  80h inhibits the scheduler. After clear, direct owner re-entry
  transfers those same 19 as the prefix of 216. Log tables arrive
  after the last observed recording job. All 62 active short and
  182 extended jobs per build in D and L were ordinary RGB.
* [START versus preview](experiments/nikon-start-inheritance.md):
  wide Off persists through accepted REC. The metadata copy is not
  the live frame configuration. No admitted active log START in those arms.
  Hardware NO-GO. [External comparison](nikon/native-comparison.md).

### Prior delivery result: one conditional log image read
[Stage 32: delivery and recording state](nikon/native-nlog-pixel-delivery.md)
· [Feasibility and evidence map](nikon/internal-nlog-feasibility.md)
· C1.70 and C1.62, original EG replay, no hardware or firmware changes.

* [REC](experiments/nikon-recheck.md): 3300 qualifies the profile
  decision. At FHD30, N-Log adds 200h and HLG 400h; wide UHD takes
  800h first. The key consumes the cached scalar. A separate upper
  request rebuilds and tests again, even with a stale reader.
* [Recording state](experiments/nikon-rec-state.md): on both builds
  late HPD during accepted Off REC leaves the effective profile Off.
  No entry to the measured evaluator between START and STOP; it runs
  again after STOP in phase 7, then at the phase-zero log refresh.
  With early HPD both keys reject effective N-Log before intent.
* [FHD intersection](experiments/nikon-route-scope.md): supplied
  lower OPEN and phase, fallback input. Under effective N-Log the
  original job-9 builder selects four acquired card objects whose Y
  addresses also reach the AVC driver. All 178 register writes match
  Off 10. No DMA proof, natural REC or physical encoder response.
  In the guest, [early HDMI 10 Off](experiments/nikon-lane.md#nikon-lane-contrasts)
  gives 62/62 active W8 jobs at pitch 2016 per build. [Late Off](experiments/nikon-late-rec.md#nikon-late-simultaneous)
  gives 80/80 at 3024 with HDMI 10 and 80/80 at 2016 with HDMI 8
  on each build. Wide W8 and REC coexist, not evidence of coded depth.
  In 48 controls per build, +AC bit 2
  separates dispatcher-phase selection from tone selection.
* [Codec](experiments/nikon-encoder-capability.md): 34 lower presets,
  no observed change of depth signaling. [Writer](experiments/nikon-writer-scope.md):
  ten existing closed files, one color triplet. Keep metadata, pixel
  identity and capability separate. [Upstream](nikon/native-comparison.md).
* [Lower delivery](experiments/nikon-delivery.md): with supplied phase,
  OPEN and task turns, 15 matching RAW inputs across Off/N-Log/HLG
  per build give distinct W1 planes. The first quartet reaches both
  request lists; subsequent +70 refills are missing. The existing
  AVC model actually reads pair 3; 14 skips. One distinct decoded
  picture per file, not live N-Log REC. [Passthrough timestamps](experiments/nikon-delivery.md#delivery-time)
  fail separately on all six. [Descriptor rotation](experiments/nikon-codec-order.md)
  precedes the builder. [IIP +68](experiments/nikon-iip-nibble.md)
  is not card-exclusive or a demonstrated pixel shift.
* Next: [can log survive loss of qualification](nikon/native-profile-lifecycle.md#highest-value-next-discrimination)
  through a fresh upper recheck and an active developer job?
  The [ledger](experiments/nikon-ledger.md) and
  [time checks](experiments/nikon-command-order.md) remain strict.

## Native buffer lifetime and frame ordering · offline model

**No continuous 60-picture pass on original addresses.** All pairs
are C1.70 / C1.62. Measurement and guest file publication are not
the recording gate.

* [Release context](experiments/nikon-ledger.md#release-context-recheck-after-102):
  the old check accepted 18/20 CPU, stack and return-link mutations;
  the new check rejects all 20. Twelve archived ledger, command and
  single-store reports retain their previous fields. Common-free entry,
  return to the caller, a subsequent heap write, pool reuse and last
  pixel consumption are different observations.
* [Native release](experiments/nikon-fence.md): the bank-9 listener
  has separate per-frame wake and grouped refill signals. A graph
  terminal and another task remove owner bits 2 and 1 in either order.
  The last clear leads to +94 release two IIP ticks after +A8 assignment,
  with or without a successful four-input copy.
* [Quartet supply](experiments/nikon-supply.md): relative row 0 has
  only three entries at return. On row 1 in the prior 300-picture
  controls **68 / 55 of 75** miss despite four at the FIFO head.
  The short C1.70 trace separates one early depth-three check from
  seven skipped requests. Moving just unit 4 to bank entry from either
  CMD or +440 restores row 1, **not** row 0. Both variants still give
  only **10 / 10** intact current reads out of 60 and **10 / 0**
  also newest RAW. Neither authorizes a longer or 10-bit trial.
* [CMD order](experiments/nikon-command-order.md), separate archival
  arm: predicted 3,1,2 and lag 0,3,3 at every coded position. On both
  builds 60 object matches, 55 / 58 actual expected W1 writes read,
  45 / 45 also intact through W8 copy. Losses at 3,4,11 modulo 12.
  **59 distinct images** per 60 decoded; ten backward edges between
  adjacent intact RAW generations, nine after the edit. Only 20
  explicit composition offsets. Do not reinterpret older as newest.
* [PCM lifetime](experiments/nikon-pcm-lifetime.md): the original
  14,160-frame deficit corresponds to a 295-tick head cut. The
  extended probes see a copy from a still-armed RX address and silence
  **before** cancellation. In the separate 60/63 pre-roll close case
  the fifth audio entry is never offered: 149 / 150 more tail ticks
  would be needed under the measured split rule with a free slot.
  This is not a shared audio/video root cause or proof of scene sync.
* [Source review](nikon/native-comparison.md) includes Z7 II v0.42.0,
  Wonder Lantern Z30 and qemu-expeed. No dependency change, camera
  access or physical EXPEED inference. **Hardware NO-GO.**

**Next:** trace an independent +90 lifetime obligation at insertion,
transfer or cancellation. A different IRQ phase alone does not let a
four-input request consume a descriptor before all four exist.


## Previous native buffer ownership and recording fidelity · offline model

**No consecutive unredirected N-Log stream.** All pairs below are
C1.70 / C1.62. The [same-boot ledger](experiments/nikon-ledger.md)
links W8 and W1 to a common frame for every scheduled turn in 60-
and 300-picture captures on both builds. With no W8 or W1 changes,
**61 / 56 of 300** reads match the current development, not the
279 / 284 distinct decoded pictures. Only **51 / 51** also have no
observed premature W8 release, **51 / 0** also meet newest RAW at sync.
These are subsets, not uninterrupted sequences. A W1 +A8 clear
precedes the read but the next rotation follows the group ACK. For
all 242 foreign scheduled W8 sources in the two long runs, a CPU
store overlaps +2C after release and before the +90 consumer.

* [Bank and phase controls](experiments/nikon-active-bank-phase.md):
  932 of 1,094 misses match the next bank, not all. A fixed 24-position
  correction fails. The IIP builder advances linearly, sometimes
  replaced eight submissions later, while the programmed triple is
  3,1,2. [One alternating MIPU store](experiments/nikon-single-store.md)
  cannot repair consumer ownership.
* [Command latch](experiments/nikon-model.md): holding the four commands
  from preparation recovers **60/60 W1 object assignments in submission
  order on each build** without consulting a desired address. Of those,
  45 / 45 have an intact observed source lease and the actual post-START
  read, 30 older and 15 current per build. Only 15 / 0 of the latter
  are newest. Two always-on controls on C1.62 fail at 30/60.
  Do not advance to 300 corrected-model pictures or extend the software
  10-bit route under a failed 60-picture 8-bit gate.
* [Causality and freshness](experiments/nikon-active-validator-order.md):
  both #101 counterexamples reproduced and rejected, 22 archived
  reports retain their original fields. All ten additional store,
  DMA completion and bank receipt order mutations fail validation.
  A [−2 ms AVC start](experiments/nikon-phase.md)
  restores newest RAW on both **bound** controls without changing the
  60-picture MOV on either build, not continuity on original addresses.
* [PCM markers](experiments/nikon-pcm-markers.md): exact duration,
  only 81,936 of 96,096 fresh stereo samples; stale then silent tail,
  0 of 48 common pulses within one sample before or after edits.
  [Writer readiness](experiments/nikon-writer-service.md), separate
  pre-roll close case: 60 waits with one video and zero audio entries,
  then flush without file service for 61–63. Added XQD latency acts
  after the pop. See the later PCM lifetime trace above for the missing fifth entry.
* [External sources](nikon/native-comparison.md) refreshed separately;
  simulation pins unchanged. Guest firmware owns admission, queue and
  bank programming, and MOV/FAT. Synthetic input, FE55 color retention,
  modeled DMA/timing and diagnostic AVC remain. **Hardware NO-GO.**

**Earlier question:** identify the release signal two IIP ticks after frame
assignment while the four-command consumer still needs its first
sources. Do not equate acquisition, coded order and presentation.

## Previous native pipeline convergence and spatial fidelity · offline model

**A single active developer now supplies the original guest MOV writer.**
The [measured color hold](experiments/nikon-active.md) starts with
FE55 settings, not pictures. Holding color alone gives only 13 / 10
current pictures in 60 on C1.70 / C1.62. Correcting only W8 gives
60 distinct pictures but in the wrong order. With the
[programmed-pair model](experiments/nikon-handoff.md), AVC reads the
originally programmed guest Y/C pair at every sync. There is **no**
parallel developer, pre-roll feed, independent picture queue or
encoder-address fallback. In 300 eight-bit samples the model still
resolves 93 / 130 W8 sources and redirects 215 / 203 W1 destinations
before IIP. Only 52 / 53 samples need neither address change.

* **60/60 and 300/300 unique post-START samples** on each build,
  at 8 and [software 10 bits](experiments/nikon-word-route.md).
  The wider path retains low bits from before MIPU byte storage,
  through the modeled IIP instead of a box scaler. Actual memory holds
  upper bytes, **not** a demonstrated physical 10-bit format. Removing
  either W8 suffix bit with all upper bytes fixed changes Y, Cb and Cr.
  Exact independent decode; the edit presents 59 / 299. Guest and
  process PASS. The first ten active generations are not selected,
  some pictures are collected in drain. Strict one-period age
  PASS C1.70, **FAIL C1.62** (one newer RAW at sync).
* [Spatial limits](experiments/nikon-spatial.md): the original quad
  model collapses one-pixel H/V stripes. Full-color host alternatives
  improve some edges but still alias; they are not in the MOVs.
  [Exposure crossover](experiments/nikon-exposure-profile.md):
  C1.70's ~3-stop change can clip the synthetic RAW before the
  developer. The C1.62 fixed multiplier is a model limitation.
  Neither calibration nor physical Nikon N-Log compliance follows.
* [Verifier gates](experiments/nikon-live-verifier-gates.md):
  the 13 earlier MOVs still pass guest checks, but just 3 of 11
  original boots prove clean process exits; 8 lack evidence.
  [Writer close](experiments/nikon-writer-closure.md): the older
  60/63 failure is a successful release of the final packet by the
  close flush without a video FS request. Silent PCM permits duration
  checks, not source-scene synchronization.
* [External comparison](nikon/native-comparison.md) includes ZR
  shared439/441 and physical Z6 II stills; no transfer assumed.
  **Then open:** explain inconsistent W8/W1 ownership without either
  model selector. A constant lag over the eight-row cycle fails.
  The original guest still admits Off only in this comparison.
  Diagnostic AVC and synthetic peripherals remain. Hardware NO-GO.

## Previous live continuity result · separate developer

[Live diagnostic recording](experiments/nikon-live-recording.md) ·
**60/60 and 300/300 fresh unique pictures on C1.70 and C1.62**;
360/360 on C1.70. Two START/STOP cycles in one cold guest yield
60+30 on each build. The model keeps N-Log parameters, **not pictures**:
its isolated MIPU/IIP matches pre-transition FE55 byte-for-byte, then
processes current Off-exposed RAW. Every selected FE follows the
corresponding accepted START. First sync lags acceptance by about
381 ms, not all initial ticks are selected, and the guest drains
after STOP. Independent decode matches every diagnostic input.
FHD 30000/1001, 8-bit 4:2:0, exact coded PCM duration. The edit
hides the first picture of each clip; CTTS only covers the first third.
Long runs without the host barrier reset QMP at quit after closure;
the barrier repeats pass with byte-identical MOVs. The 360-frame
C1.70 and 300-frame C1.62 barrier repeats also verify process exit 0.

[Pre-clamp precision](experiments/nikon-precision10.md) →
[10-bit guest MOV](experiments/nikon-depthwriter.md) · separate
software MIPU tap and integer box scaler, planar 4:2:0, lossless
diagnostic AVC. Exact decoded words including both low bits on Y/Cb/Cr
for 60/60 and 300/300 on both builds. Distinct from an
8-bit upshift and from a measured physical W8 packing.

[Reverse HPD](experiments/nikon-reverse-hpd.md) · connecting the
virtual sink during stock recording does **not** make new N-Log or
HLG frames. Off persists through recording; delayed state update
after close, no modeled automatic STOP. [Source phase](experiments/nikon-source-phase.md)
· in the 81-tick #98 source, mismatched W8 selections precede all
16 holds in phase 3 on C1.70; only 19 of 25 holds fall there on
C1.62. The first 60 reproduce #99’s 13 and 15 holds, respectively.
No allocator attribution.
[Final triple](experiments/nikon-preroll-tail.md) · in the late #99
control on both builds, samples 61–63 survive ACK and terminal readback.
All 63 reach the guest callback and staging copy. The last three pass
tail formatting and the fifth writer enqueue, but the observed file
requests cover only four groups of 15. The exact dequeue decision
remains open. Exact PCM does not certify publication or source-scene
synchronization. [External comparison](nikon/live-comparison.md).

**Boundary and next question**: Nikon executes admission, buffer service,
START/STOP and MOV writing in the guest. The successful diagnostics
still require **Off** admission and a separate model encoder. Can the
native active-record path keep measured N-Log processing without a
shadow developer? No stock internal N-Log, physical codec precision,
real-time throughput or camera modification demonstrated. Hardware NO-GO.

## Separate Nikon documentation track

[Single-guest pre-roll](experiments/nikon-preroll.md) · 41.96 s
STOP: 60/60 diagnostic IDRs decoded exactly on each build. C1.70
47 distinct + 13 holds, C1.62 45 + 15. PCM count exact, CTTS partial.
STOP 42 s: 60/63 on both builds, a publication FAIL even with
byte-identical MOVs between schedules within each build.
N-Log W1 saved in model memory before HPD loss. Off by accepted
START, **not** recording under active N-Log. Cold repeat identical
on C1.70. Both cache commits and all three timed presses checked.

[Diagnostic N-Log movie](experiments/nikon-movie-bridge.md) · both
builds PASS. W1 continues across denial; no native N-Log enqueue.
A separate Off writer takes measured W1 via a model-only input.
81/81 pictures decoded exactly: C1.70 65 distinct + 16 holds,
C1.62 56 + 25. C1.70 repeat byte-identical; Off/HLG controls differ.
8-bit, partial CTTS and strict PCM FAIL. No live N-Log recording.

[Late pixel lineage](experiments/nikon-lineage.md) · both builds, lever
20/22: decoded 318/318 match W1 or its P_SKIP reference. Only 16/24 IDRs
have scoped RAW attribution; C1.62 IDR31 uses pre-START FE55 despite
W1 144 ready. Eight other IDRs read mixed footprints; no blanket
freshness or complete unmarked-writer claim. Some marked prior outputs
in simultaneous IDR46 are themselves from evaluations without matching stores.

[Synchronous diagnostic AVC](experiments/nikon-native-avc.md) · stock
START/STOP and FAT writer, without a host remux. C1.70 78/78 and C1.62
78/78 syncs decode exactly to their own RAM samples, including
6 and 9 unbound blanks. Only six stss entries each. Repeating SPS/PPS
every sync produced 75 malformed C1.70 samples despite exact decode.
CTTS assigns only 26/78 diagnostic and 27/81 stock or malformed
samples per file. Linear PTS beyond those prefixes are ffprobe's
interpretation. Strict PCM FAIL; changed timing, no physical AVC inference.

[AVC input ledger](experiments/nikon-avc-inputs.md) · 320 picture syncs
in the four original late boots, six resident positions each. Only 24
stock loads; 18 potential inputs lack a measured W1. Two C1.62 syncs
are outside the movie. Both builds PASS paired observation: 106 bank
receipts, 28 invalid W8 targets (18 blank diagnostic pairs and 10
retained older inputs).

[Mixed IIP inputs](experiments/nikon-iip-mix.md) · eight alternate W8
rows are stock-programmed, not inferred from current rings. D00D6600
changes are chroma only. C1.62 +8 rerouting to a new W1 pair is
distinct from T145 targeting old FE55. On C1.62 lever 20 the replay now
requires W8 C2D201B9 (model DRAM class, remainder 0x39 modulo 128);
an arbitrary refused W8 does not establish a misalignment cause.

[Late REC](experiments/nikon-late-rec.md#nikon-late-rec) · 48 s
cold sessions, both builds. At 35 s after settled 3024 Y/C, stock
START succeeds, STANDARD observed, 80/80 active jobs **stay 3024**.
Lever and HPD at 22 s: 35/38 closes, 78 coded, 77 presented, PCM
−4.8 frames (clock FAIL); 8-bit control stays 2016. Lever at 20 s,
HPD at 22 s: 81 coded, 80 presented, PCM −1.6 frames; 35/37.8 gives
75 coded and exact PCM on both. Scoped source attribution only
3/6 and 4/6 IDRs for lever 20, keys 35/38. A held early 10-bit
request reaches STOP at 31.601 s but no closure by 48 s. C1.70
8-bit hold closes. No physical encoding inference. Hardware NO-GO.
Replayed with descriptor-bound, disjoint active Y/C rows; pitch
and independence are separate checks, not a physical lease.

[RAW precision](experiments/nikon-raw-precision.md#nikon-raw-precision) ·
both builds, four same-RAW12 pairs each. Pitch 2016→3024 does not
change 2014-byte writes or the modeled low-bit response. Partial
sensitivity after byte quantization is not physical packing evidence.

[RAW12 codebook](experiments/nikon-w8-codebook.md) · both builds PASS.
16 residues distinguishable before clamp in 987/1280 groups and in
0/1280 at the stored triple. One mid-scale bit-0 change vanishes
from the entire byte frame, another changes four Y bytes at both pitches.

[Intermediate layout](experiments/nikon-intermediate.md) · both builds PASS.
At substituted width 3626 and step 5440, packed12 and tight split12 both
fit; a 16-aligned nibble start does not. RAWOUT copies packed Bayer;
developed Y/C and the independent IIP test remain byte-based.
Physical W8 packing remains open.

[Acceptance correction](experiments/nikon-fidelity.md#nikon-acceptance)
· Rechecked original captures against typed per-press REC returns and
strict 4/4 published IDR polarity and developer coverage. C1.70 state
and C1.62 alternate dump pairs PASS. First C1.62 dump set correctly
rejected for replay. Fields joins remain partial; no change to REC scope.

[Simultaneous PCM](experiments/nikon-pcm-simultaneous.md) · both builds.
Lever=HPD at 22 s, STOP 37.8: 72 coded, 71 presented, 115312 stereo
frames; −3.2, not zero. The 19216-frame tail agrees with #69's
conditional prediction. Only lever 20 at this STOP gives exact PCM.

[Video Pipeline Fidelity & State Transitions](experiments/nikon-fidelity.md#nikon-fidelity)
· C1.70 primary, C1.62 regression · **Hardware NO-GO**.
Cold FHD30, 10-bit request, Off: state direct/inverse PASS on both.
C1.70 published IDRs use **11,26,4,48**; latest W1 **11,26,40,56**.
C1.62 uses 13,20,43,58. 56 P_SKIP per MOV, no new plane reads.
[Queue and bank ownership](experiments/nikon-owner.md#nikon-owner-lifetime):
C1.70 sample 31 reuses input 4 as 33; W8 rejected at turn 41, no refresh.
Sample 46 reads input 48; turn 56 wrote elsewhere. No missing bank response
on either build. Ownership pairs require the same observer and opposite
FE markers even without developer replay. Not a physical last-use guarantee.

[W8 source](experiments/nikon-w8-source.md#nikon-w8-source): C1.70 T41
and C1.62 T37/T69 read their exact allocator-link words through packed
descriptor copies. Both replays pass with fresh publication witnesses.
[W8 pool lifetime](experiments/nikon-w8-lifetime.md#nikon-w8-lifetime):
C1.70 and C1.62 PASS. The same enrolled node spans the frame-slot
release-path call and allocator overlap, then supplies the selected
row at T41 / T37 and T69. The releasing frame pointer and free return
remain unobserved. Hardware NO-GO.

[W1 route](experiments/nikon-w1-route.md#nikon-w1-route): job 9 takes a
different card descriptor on C1.70 T56 and C1.62 T28. Both writes
succeed while AVC reads the earlier pair.
Both build replays pass with fresh load and shadow witnesses.

[W1 queue history](experiments/nikon-w1-next.md#nikon-w1-next):
C1.70 T48→T56 and C1.62 T20→T28 PASS. The selected fourth +70
entry follows the observed source rotation and FIFO enqueue/dequeue;
an earlier use of the same descriptor address cannot supply this pop.
The +50 companion now requires uninterrupted all-CPU queue
membership and consistent counts. Both original replays are unchanged.
The AVC pair's release condition remains open.

[W1 return window](experiments/nikon-return-window.md) · both builds:
last observed read precedes bank W1C and preview overwrite. C1.62
reuses the descriptor before the source drain call; C1.70 rewrites
the same planes via another descriptor. Neither identifies a release.
JKWTCN v0.39.3 supplies a method only. Both first-overlap replays
pass with ordered RS clocks, a unique take, restart-local row and W8 match.

Selected state pairs replay same-run RAW/registers → developed Y/C for
all four published IDRs on each build. Observer effect: C1.70 plain changes the sequence; C1.62
plain has no marked activity or extracted movie. Call-site controls
separate pixel reads from 164,696 control bytes. Extended stride only
after STOP in the marked state run. [W8](experiments/nikon-consumer.md):
two model consumers do not resolve physical packing.
[Active W8 transition](experiments/nikon-active-w8.md): on both builds
normal 10/Off recordings keep W8 at 2016 despite selector 0; after the
ending sync, W8 widens to 3024 and IIP output 2 to 2880, while W1
stays 1920. C1.70 8/Off stays narrow after STOP; no-card 10/Off
produces wide stores without START or STOP. Delaying STOP does not
give a fixed shift in widening; the 32 s hold reaches STOP early and
never covers the baseline wide-job time. Separate cold probes on both:
FHD pool modes 10 then 11, config +AC 1→5 at unchanged depth 0.
Changing bit 2 alone widens the original W8 constructor in isolated
replay. [Native lane origin](experiments/nikon-lane.md): both builds
issue mask 2 after a call spanning START/STOP. Template 1→5 reaches
W8 and IIP via two full config copies. The same change without REC
or without a card refutes STOP necessity; 8-bit stays narrow at 5.
[Lane delay](experiments/nikon-lane-delay.md): shifting modeled HPD
21→23 s shifts the original call's return by 1.840–1.902 s on C1.70;
sham has no class-1 report or enable. On both builds the ~8.7 s gap is
inside the route-0 mask-0x40 wait, after rebuild and before mask-2
issue. Same-message callback observed; its scheduling is unresolved.

[Held REC](experiments/nikon-hold-drain.md) · both builds, 10-bit request:
mask 0x40 wakes, then CH_START and IN_MODE clear before the next
IIP service. STOP is notified without an AVC end command or closed MOV
by 48 s. C1.70 8-bit closes; 25p lacks a matched START. HPD +16 ms
does not move the first zero by a fixed interval. At 25p, VIC 33
instead of 34 changes preview commit time but still yields no request.
Gate replay now enforces equal-time log order and terminal state;
all nine comparison pairs still pass.

[AUX clears and STOP clock](experiments/nikon-hold-origin.md) · both builds:
CPU1 clears the two IIP gates. The CPU0 STOP probe sees a notification
argument, not a return value. At HPD 22, delaying only the 09:03 push by
500 ms moves STOP by about 500 ms without moving either gate clear.
At HPD 22.5 with the original push, both builds close a MOV (150 coded /
149 presented). Original arm/sync coverage is INCOMPLETE (no independent
final counters); AVC end not registered, not proven absent. Verified strictly: first close precedes the
active gate, which precedes the first positive IIP count by one turn. Neither recovery marker in the 32.1 control. Moving just that packet by 500 ms at HPD 22.5
moves STOP by about 268 ms and neither file closes by 48 s.
HPD 21.5 on C1.70 lacks a matching first START.

[Ex MCU and early STOP](experiments/nikon-exmcu-phase.md) · C1.70 and C1.62 PASS.
At HPD 22.5 the scheduled packet reaches SIO within 117 µs in all arms.
CPU0 resumes a mask-4 wait; CPU1 separately queues a prerequisite.
With the packet at 31.8 s, delivery of 0x04190042 precedes stage 6
(event 8: 9→14, MOV closes); at 31.9 s delivery follows stage 6
(6→6, no close by 48 s). All 2,264 observed transition-table visits match stock ROM.
New counted probes: no AVC end command or terminal sync, including
the closed 150 coded / 149 presented / 5.005 s PCM clips at 31.6 and 31.8.
The #90 recheck rejects duplicate posts through receive and a foreign
stage dispatch from number 6 through ROM lookup. Original depth captures
cannot directly witness dequeue. No camera timing threshold inferred.
[Matched timers](experiments/nikon-stage-grid.md): both builds remove
42 before event 8. Six other-flag waits precede deliver. At 31.825 s
resume precedes CPU1 posting but event 8 still reads 6→6; no MOV by 48 s.
The empty timer changes CPU budgets, not the paired closure outcome.

[Movie notice and flag service](experiments/nikon-ready-source.md):
sender timing is common. In C the delivery task is busy on A6.80;
it answers the movie task after delivery. D/F25 reply early, instant
on 170 but actually parked on 162. F25 still fails to close by 48 s.
Review: all six pairs unchanged with table/count continuity enforced.
In both D and F25, 08 sees 6→6 before waits 100/200 begin.

[STOP result slot](experiments/nikon-flag-result.md): new U grid,
the first stored word survives a different live A5 at return.
Nearest unlike controls: 31.801050/075 s on C1.70 and 31.801000/025 s
on C1.62. Request before link does not predict 40 first. Event 08
takes 9→14 with closure vs 6→6 without. Not a hardware threshold.

[One-ms STOP window](experiments/nikon-stop-window.md): both builds,
31.801 s A5.40 arrives before extraction but after wake for 42.
Service follows delivery; MOV/PCM PASS as at .800. At .802, .825
and .900 service comes first, ROM8 sees 6→6 and no close by 48 s.
The earlier readiness predictor fails at .802 and .825 on this grid.
In historical D the CPU0 worker sleeps on 139.4 across the copy until RX.
Clock correction: both backward-time controls rejected; old and window grids unchanged.

[Dense guest](experiments/nikon-fidelity.md#nikon-fields) STANDARD
confirmed live, but C1.70 sample 31 has mixed input, C1.62 sample 16
has zero planes without an observed prior writer. Dense host QMP quit FAIL.

[REC](experiments/nikon-fidelity.md#nikon-rec): before intent, cache Off 1:0
vs N-Log 0:512 vs HLG 0:1024. REC gets a scalar 1/0/0, not a failed START. C1.70 full
and C1.62 reduced joins PASS. C1.62 full N-Log producer only, key
unobserved. Closed 69-sample movies on **both** builds: strict PCM
clock FAIL at final chunk (−6.4 frames), even without cycling.
Both 66-picture controls match the predicted 9,608-frame tail,
not 9,600 (clock FAIL, −1.6); see the later native sizing probe.
[MOV tail](experiments/nikon-pcm-tail.md): measurement PASS on 11 C1.70
and 4 C1.62 durations. Only floor to 8 PCM frames matches within the
tested integer quantizers. All 12 partial groups still FAIL exact timing;
the three complete-group controls PASS. Not the host ZRV timeline.
[Native PCM sizing](experiments/nikon-pcm-origin.md): **PASS** for both
builds. Only if the offer exceeds the remaining budget, the stock PCM16
writer floors the **bytes** to a 32-byte boundary, then divides by 4
before submitting. The same guest publishes the exact counts and bytes:
14,408 frames at 84 pictures (C1.70), 19,216 at 72 (C1.62); strict clock
still FAIL. Both no-sink 25p stock guests: 51 pictures, 5,760 tail,
exact clock PASS. Extra REC stops block C1.70 before observed intent
on identical inputs. Next: upstream PCM offer and key delivery.
[Host AVC](experiments/nikon-codec.md): 125 synthetic and 339 observed
W1 frames recovered exactly, not proof of guest UHD or fresh content.
[Standalone AVC precision](experiments/avc-sample-depth.md#avc-sample-depth):
PASS for exact NV12 and planar 10-bit; NV12 erases both low-bit sentinels.
Direct 12-bit input rejected by this pinned Linux build; explicit 12→10
loses both added bits. #95 still takes 8-bit NV12. Native precision
C1.70/C1.62 BLOCKED; no guest run or physical claim.
[Every sync AVC](experiments/nikon-frame-avc.md) · both builds PASS.
320 diagnostic and 318 native pictures match their respective sources.
Only the 24 IDRs agree across outputs. Per-picture sampling eliminates
adjacent repeats but retains old, out-of-order and unbound zero inputs.
[W1 order](experiments/nikon-w1-order.md) · both builds, 318 common
syncs: 95 latest, 205 older, 18 unbound. Of 97 reversals, 88 avoid
retained pairs. Enqueue rank 3→1 inside a bank: 85/95 bound edges;
physical slot 3→1 across banks: 2/94. C1.62 lever 22: 24 reversals
without retained pairs. All 617 residence segments checked against the
original W1 journals; inconsistent writer/dev, boundaries and target swaps rejected.
No guest or MOV changed.
[Fixed-input display](experiments/nikon-presentation.md): both builds,
lever 20/22. Intact DI groups: 90→26 reversals over 249 edges
(within triplets 88→19 /176; between intact triplets 2→7 /73);
comparable bound edges 90→27 /260.
At a common start, intact groups have unchanged mean age; at each clock's
own minimum, the candidate starts about 33.367 ms later in each run
(zero-decode lower bound). C1.62/22 accounts for 18 residuals.
Stock CTTS: 106 explicit zeros, 212 unassigned. Actual decoded PTS
coverage 318/318 before and 314/314 after edit; screen order unknown.

[XDMAC repeat](experiments/nikon-xdmac-repeat.md) · both builds,
lever 20 and 22. Copy vs fill changes XDSAC bit 2, not GO. Repeating
one seed restores 106→318/318 assigned CTTS offsets; mdat, DTS, POC
and PCM unchanged. PTS vs decode order and PCM duration still FAIL.
The mode-only lever-22 variant also matches a second channel. No
physical width inference.

[CTTS workspace writer](experiments/nikon-ctts-memory.md): both lever-20
guests, CPU1 requests zero. QEMU XDMAC reads linearly into a fallback
peripheral region: all 54 reads of the 432-byte slice succeed with FF;
the bulk read also has faults elsewhere. Lower OPEN explicitly writes
zeros over a fresh mapping. Not a hardware result or a lever-22 trace.

[CTTS counter origin](experiments/nikon-ctts-origin.md): same 1001 ×
(3,0,0), different prior words. Lower OPEN starts from zero; cold
starts from FFFFFFFF, wrapping the first increment. Full taps match
170/20, 162/20 and 162/22. 170/22 full taps FAIL (81 not 78);
existing-site snapshots match all 78 and the MOV, not every increment.
The later source-mode experiment covers lever 22; screen presentation remains open.
Mirror correction: six false accepts rejected; original CTTS comparisons unchanged.

[Fixed sync choice](experiments/nikon-w1-choice.md): both exact W1
pairs already ready in 82/82 non-retained 3→1 reversals. Across 106
triples, 123 reduces reversals 97→27 but latest hits fall 95→2.
Both builds PASS; predicted addresses are not new stock reads.

[Fixed W1 phase](experiments/nikon-w1-cycle.md): original host replay
PASS on both builds. The frozen C1.62/22 result (18/18 exact −7 at phase 2,
0/55 elsewhere) does not transfer: 0/43 predicted hits on three holdouts,
eight off-phase reversals of 39–109. All eight end in a retained pair;
both exact writers are already resident at the earlier original sync.
Fresh same-condition C1.62/22 control PASS with identical #83 projection.
No new stock reads inferred from DI.

[W1 missed refresh](experiments/nikon-w1-retained.md): PASS on both
builds. All eight original large drops advance enqueue and IIP target
by one; refused W8 leaves the exact pre-enqueue W1 in a newly programmed
pair. No prior program of that exact pair. C1.62/22 −7 instead has two
successful targets seven turns out of order. Shifting both REC keys
+33 ms gives 13/18 exact −7 and three new retained drops (31, 41, 79);
closed 81-picture MOV, strict PCM clock FAIL. Last source-word writer
before the refused W8 publication and stock P_SKIP pixels unverified.
Replayed with complete 81/81 shifted AVC publication; a missing
trailing triplet no longer passes as a valid control.

[W8 refusal families](experiments/nikon-w8-families.md) · both builds
PASS. Of 28 refused targets, 3 are literal zero (one blank and two
retained), 24 unaligned DRAM-class and one below DRAM. C1.70/20
T133/T165/T177 publish contrasting words loaded from one shadow; an
enabled zero overwrites the old slot, a disabled publication does not.
[Late shadow writes](experiments/nikon-w8-shadow.md): both full
replays PASS. C1.70 T133/T165/T177 and aligned T173 consume actual
descriptor +2C copies, including the zero. C1.62 T145 binds to a
CPU0 allocator-header store before the CPU1 copy. C1.70 descriptor
writers and C1.62 pool lifetime remain open. The first C1.62 host
I/O failure is preserved separately from the complete retry.

[Color](experiments/nikon-color-fidelity.md): RAW737 → 165.266 before
Y2Y → 228 vs reference 92.731. Cold Off Y/C replays PASS; calibrated
N-Log remains open. [ZRV host correction](experiments/zrv-export-manifest.md#local-fix-for-the-dec-18-streaming-pcm-timeline)
restores synthetic markers, not capture timing.

[Live color before REC](experiments/nikon-live-color.md) · C1.70 and C1.62 PASS.
Same scene, C1.70 FE55 Off factor 16.765 vs
N-Log/HLG 2.095. The latter two have identical RAW12 and matrices,
different native RGB and W1 luma (49/153 vs 31/189). W1 shares unit
0x2D with display branches before the zero REC condition. No AVC input
program, sync, diagnostic/owner activity, load or NAL for either override,
including the separate C1.70 48 s N-Log control. Both Off first loads
require confirmed FE108, not merely matching W1 bytes. C1.62 model
factor 1.0, fixed C1.70 sensor address. Not calibrated color or HDMI output.

[Pre-Y2Y](experiments/nikon-pre-y2y.md) · C1.70 and C1.62 PASS.
The fixed ×8 scene-domain hypothesis lowers pre-Y2Y ramp RMS from 73.037
to 2.254 codes, but no exact affine remap fits the quantized witnesses,
even without RAW shadows. Gain-offset and R/G basis restoration controls
separate placement in the model; calibrated RAW-to-scene coordinates
and active N-Log recording remain open.

[N-Log scale](experiments/nikon-nlog-scale.md) · C1.70 and C1.62 PASS.
Direct ROM octave steps reject an exact ×8/log normalization on the model
index. Pinned sensor/FE sources normalize exposure to the scene and clip
before RAW12; equal nominal gains split across stages agree before
clipping but give white-patch Y201 / 228 / 255. See the later live
pre-REC comparison above for a matched modeled N-Log generation.

[N-Log toe](experiments/nikon-nlog-toe.md) · C1.70 and C1.62 PASS.
Both fixed formulas reproduce all 144 upper knots per channel, but both
miss at x=544 (ROM 13186 vs 13185 and 13184); 576 and 672 match only F1.
The ROM comparison does not establish physical exposure normalization.

[Affine input test](experiments/nikon-nlog-affine.md) · C1.70/C1.62 PASS.
Knots 544, 6400, 29440 rule out both affine-input rescues at ±0.5.
G−R reaches −394 at x=8 and vanishes by 544, where R/B still miss.

[N-Log ROM shape](experiments/nikon-nlog-octaves.md) · C1.70 and C1.62
PASS. Above the documentary join code, 55 real octave triples per
channel give a rounded invariant compatible with `150 ln(2) × 32`.
All 144 actual knots in that band admit a positive linear term in
addition to the log; `32768/1023` scaling and a pure log are rejected.
All 96 held-out bins overlap a frozen calibration envelope; its
single midpoint misses four. This is a ROM-shape result, not a physical
scene scale or live N-Log recording.

### Previous baseline

[External Evidence Integration](experiments/nikon-documented-behavior.md#nikon-external) ·
**C1.70 primary, C1.62 regression, Hardware NO-GO.**
[Cold board](experiments/nikon-documented-behavior.md#nikon-cold):
both guests PASS. Same 1080p30 / 10-bit request / Off / STANDARD,
virtual XQD, stock upper START and STOP. Plug at 22 s **after** lever:
class 1, effective selector 0, STANDARD 140/136/132 in the recording
interval. Closed 8-bit model MOV, 60 coded / 59 presented, 96,096
stereo PCM frames. No lower OPEN. Reduced observer hosts PASS; dense
path/fields hosts FAIL at QMP quit after guest completion. C1.70 path
and C1.62 state each have **one** distinct picture across 60 samples. Not physical HDMI,
an applied RGB transfer or proof of fresh source pixels. Early HPD is
not equivalent: no upper request. UHD8 sample entry and SPS disagree.
See the independent marked and REC runs above for the follow-up.

[Two MIPU revisions](experiments/nikon-color-revisions.md#color-revisions):
both builds PASS; 12 conditional MOVs. Equal Y, different Cb/Cr.
Synthetic N-Log RGB is not the reference curve in the tested controls.
[Open Gate](experiments/nikon-documented-behavior.md#nikon-geometry):
pitch cannot separate tight 12 from paired units. Two smaller targets
fit the reference slot; 6048×4024 does not. No sensor mode proven.
[ZRV streaming](experiments/zrv-export-manifest.md#zrv-dec18-streaming):
host PASS; source repeats, gap fills and WAV timing separated. Dec 18
converter still misplaces PCM markers. Third-party reports are not
local camera runs.

[Candidate View Assist](experiments/nikon-documented-behavior.md#nikon-assist-banks):
both builds PASS on twelve DDC settings plus four original controls.
10-bit N-Log / HLG select local 1 / 2 and upload different second
display banks; no toggle delta in HDMI packets or in three conditional
FHD RGB routes. Fixed FHD rectangle, cache miss; preview and recorded
pixels still unpaired. The menu binding is not proven.

[Snapshot → RGB and decoded color](experiments/nikon-documented-behavior.md#nikon-ramp):
C1.70 and C1.62 PASS with explicit host transfers. Different normalized
STANDARD/NEUTRAL triples give identical RGB windows and decoded samples.
N-Log and HLG select different override arrays. In separate mode 7 Off
movies, 114 / 94 / 109 of 2048 adjacent RAW12 pairs differ at decoded
8-bit Y/C (ordinary / N-Log / HLG RGB). Not native log recording. Next
join active refresh, gains and matrix to the same recorded generation.

[Generated contrasts](experiments/nikon-documented-behavior.md#nikon-differentials):
C1.70 / C1.62: 60 / 59 rules mapped to graph peers, **two** reviewed
execution joins per build (movie.fps-30 and movie.mov, low arm only).
Nine pinned repositories, 10 / 9 comparative tasks, not confirmations. 403 / 401 single-input alternatives, 75 on
each build also change other effective inputs. The same saved grid now
drives the DDC test. Keep observer controls separate. Run `differentials` and `verify-peers` offline.

[Layout](experiments/nikon-documented-behavior.md#nikon-layout) and
[DDC](experiments/nikon-documented-behavior.md#nikon-ddc): both builds PASS.
W8 and HDMI widen both strides. Channel 8 commits a separate format bit;
physical packing unknown. With a fixed RAW and separate stock-table
bridge, bank 0 changes decoded Y, bank 1 alone does not. No uninterrupted
preset → bank join. Register-driven EDID reaches classification. All 12
FHD/UHD30 requests reject **without** storage; no HDMI-specific verdict.
The [previous Linux blocker](experiments/nikon-documented-behavior.md#nikon-board)
is resolved. The older 25p controls and unmounted slice are separate experiments.

[HDMI controls and FHD constructor](experiments/nikon-documented-behavior.md):
C1.70 PASS, C1.62 PASS. Explicit 10-bit input with flags 00 still yields
2880-byte FHD pitches. [Joined 1080p30 replay](experiments/nikon-documented-behavior.md#nikon-joined)
on both masters: synthetic sink, 10-bit request, Off, ordinary STANDARD
retained at each lower AVC submit. Supplied lane, phase and lower OPEN.
Mode 7 W8 pitch 3024 → W1 1920 → 15 samples at 30000/1001. **Only**
the third submitted pair is read for the IDR; 14 skip pictures. This
is not an upper START, packed conversion, real HDMI or profile pixel test.

[Documentary model and replay](nikon/README.md): 576 indexed EN/RU
pages; 180 baseline menu items per locale. The [semantic audit](experiments/nikon-documented-behavior.md#nikon-semantic)
classifies 532/532 EN candidates and 46/46 controls. Only seven became
enumerations. C1.70 PASS (1,072 rules), C1.62 PASS (1,063); 9,091
predicate checks per build, no formal conflicting overlaps. The
[temporal sweep](experiments/nikon-documented-behavior.md#nikon-consequences)
checks 164 rows per build (117 annotated rule/effect pairs). Standby
expiry no longer implies wake or card admission. Replay with `sequence`, refresh the
per-build evidence and priority map with `roadmap`. View Assist: two positive
pairs in 12 documentary controls; no physical stream or pixel identification.
[Independent profile comparison](experiments/nikon-documented-behavior.md#nikon-notice):
C1.70 and C1.62 PASS on nine pinned stock slices each. At fixed 10-bit
request, changing only the N-Log request changes live 1688 from 1 to 0.
This is not a measured link or a simultaneous card recording.
[Candidate assist differential](experiments/nikon-documented-behavior.md#nikon-assist):
126F changes local +2B/+A8 reversibly under accepted N-Log, not the
paired HDMI command. No UI binding or recorded pixels.

[Upper request](experiments/nikon-documented-behavior.md#nikon-admission):
both builds PASS on seven refusal controls with no mounted media. The
1906 → +A8 rejection also occurs at 8 bits and with no enabled lane.
[Joined MIPU scene](experiments/nikon-documented-behavior.md#nikon-developed):
both PASS on separate lower sessions. Model writes 2014 bytes at pitch
3024, reads 1920. One source generation, identical closed MOVs with
STANDARD and NEUTRAL under a fixed synthetic tone curve. Independent
xHigh confirmed the boundary and rechecked corrected state transitions.
**Open:** cold mounted START with the accepted sink, PC → active tone
bank, real packing, and UHD rate vs output-resolution notes. Run
`roadmap --observations` with the per-build [witnesses](nikon/README.md#stock-replay).

## Current question and result

**Which row was actually used?** [Six instrumented guests](experiments/avc-w8-row-selection.md)
on C1.70 and C1.62 follow the model's eight-turn counter, not the last
W8 setting. An AVC slot can name a future write. The late diagnostic
reads current W1 on C1.70 yet still loses scene identity when rows
4/0 select preview or unattributed data rather than the current develop.
Next: find the guest source of these words and the two-turn offset.

**Does a successful output call imply a transfer?** No. In the
[later channel-1 window](experiments/safety-post-roll.md#post-result)
one C1.70 W4 call returned zero with zero failed transaction bytes
but committed nothing. This was after the last encoded sample, not
an explanation of the earlier W1/AVC mismatch.

**Where can current pixels be lost?** [Four C1.70 byte-traced guests](experiments/avc-w8-input-bytes.md)
reproduce the diagnostic clock cases below. Every compared FE segment
matches at MIPU. At 15 selected turns the live evaluation reads current
MIPU bytes while computing W3 and reuses an intermediate result for
W1. On five other turns the monitored input matches W3/W4 writes or
has no known writer. Thus even a new FE render and matching W1/AVC
hashes do not prove source identity. Row selection and programming
are separate questions. [Read 49](experiments/avc-w8-finalization.md)
was encoded but never published to the writer in the two-result tail.

**What does the encoder read?** In the [C1.70 changing-source controls](experiments/avc-w8-pixel-audit.md),
AVC reads W1 pairs, not the scheduled W3 outputs. Reads precede the
next matching writes by 36–37 virtual ms: old or zero pixels. Delaying
only the model's first codec tick by 38 ms lets four IDRs carry
11/23/35/47 and their inverses. A fifth read does not reach the file.
Another delayed case has four different IDRs but no valid marks.
The saved N-Log request loads; the effective selector stays zero.
No valid STANDARD/N-Log pair.

**Why is the saved request ineffective?** In [five guest traces](experiments/avc-w8-selector.md)
the original callback sees the saved value, but the fourth word of its input vector
(`40000113`) is 1. Both masters append `1688=0` to the collector.
The later worklists omit this rule. Both requested runs record; two
instrumented C1.70 ordinary runs do not reach admission. This is not
a matched tone comparison.

**Does hot-plug detection alone help?** [C1.70 full guest](experiments/avc-hdmi-hpd.md).
A constantly high model pin starts setup repeatedly. In a separate
transport trace, the first block request reaches the command
instruction but the wait returns zero. There is no successful sink
report or change to the effective profile. This bounds the offline
fixture, not the capabilities of a physical recorder.

**Why does the later input +44 stay at 1?** [Both stock masters](experiments/avc-w8-selector-input.md)
take an early exit with `168C=0`, then another exit after `168C=1`:
the lookup reads 2 at object +`2D4` where it requires 1. Removing
all timed keys leaves only the first path on C1.70. The three
new guest traces pass; host quit fails after the observation window
on both builds. [Separate FAT readback](experiments/avc-w8-selector-input.md#input-media)
recovers both clips, but every C1.70 IDR contains only zero bytes in its
image planes.

**Who writes that 2?** On [both masters](experiments/avc-w8-input-predicate.md)
argument 2 reaches callback 20 (zero-based) and runs an initializer
that writes a separate literal 2 to `+2D4` before the rule. Argument 3
reaches the same callback but skips the initializer. The three later
lookups still see 2.

**Can the effective word change without forcing it?** [Connected stock
slices on both builds](experiments/avc-profile-state.md#state-result)
take a synthetic HDMI edge through event `4206101E`. A successful
report changes `+2D4` from 2 to 1, but that alone is insufficient.
Sink class, movie state, depth and the saved request matter. With the
eligible inputs, the original dirty-key and property passes write
`1688=1` and dispatch selector 2. Removal returns to zero. The narrow
consumer switches ROM groups but reads identical controls. These
are host-scheduled slices, not a continuous guest: both unmodified
C1.70 board controls keep hot-plug detect low and the selector zero.
[The original subscriber](experiments/avc-display-notice.md) can publish
`3300=1` on connect and zero on removal in the offline slices. Forwarding
the resulting packet alone adds no work in this fixture. A later builder
invocation still takes the fallback; its launch is not established by
the notification. Trace the second status input and the actual job
before attributing any MIPU bank or pixel change to that event.

**Is the 38 ms override necessary?** [No, not in every guest](experiments/avc-w8-unshifted.md).
With the predicate probes, two direct and two inverse C1.70 captures
on the default model clock retain all five coded marks including sample 49.
W1 precedes each read by 4 ms. The C1.62 control reads 37 ms too early:
one older image, then four zero IDRs. These are separate runs from
the earlier zero-plane captures. No change of effective profile is
established.

**What changes the first usable tick?** [A single watch can change it](experiments/avc-observer-phase.md).
On C1.70 the status watch alone changes the input enables and the
first selected W1 pair. The guest programs the model clock at +440;
the 50 coding intervals are 40.002224 ms. The apparent 41 ms delta is
not an exact fixed delay. On C1.62 the minimal and status-only arms
instead match older W1 pairs seven turns behind the current IIP turn.
Do not transfer phase or freshness between different probe sets.

**Does a normal movie request work?** Yes in the [full QEMU guest](experiments/avc-w8-full-movie.md)
on both builds. A lever change publishes key 3 → 4 → `168C` → `+35`
even without a card. With CFexpress/XQD backed by a new FAT32 image,
the stock request returns (1,0), stores success, submits to active AVC
and closes a file after STOP. No manually supplied lower OPEN or admission.
C1.70 also mounts a nearly full volume but reports zero usable space
and does not send the request. This is a guest file, **not** a fresh
tone reference: 46 of 51 samples are full skips, only 50 pictures
are presented and composition runs cover 17 samples.

**Why CFexpress/XQD first?** [Probe controls](experiments/avc-w8-slot-routes.md)
separate active-low SD detect from CFexpress/XQD. On both builds the
SD-only case reaches an uninitialized transport, not PCI config. With
both present (C1.70), CF failure precedes that SD request. The full run above reuses the
existing single-master PCIe/NVMe machine and a separate FAT32 image. Detection is not movie destination
selection, mount or admission.

**What can change key 4 and snapshot `+35`?** The [property replay](experiments/avc-w8-key4-origin.md)
shows the original batch API writes live key 4 and queues changed values on
both builds when the packet has room. With a full packet the live word
still changes, but there is no append. A key-3-only input also generates
key 4 from `key3 != 0` before dispatch. The batch does not immediately write
`168C`. The tested startup import omits both groups. A separate mirror
represents key 4 as two bytes, but a
reverse load is unproven. The native rule can select key 4, retain the previous
value or apply an override or inhibit. The snapshot reads `168C`, not key 4,
and validation needs `+35 == 1` and nonzero `+18C`. These isolated calls do not
identify the live input publisher in a continuous guest.

**Does W3 have one owner until reuse?** [Not established](experiments/safety-w3-last-read.md).
In selected IIP calls on both builds, one later evaluation can read
addresses from two earlier W3 generations. On C1.70 W4 can replace Y
without touching the old C. Neither is proof of W6 damage or release.

**What still blocks the partial guest?** On both
C1.70 and C1.62 the [upper START replay](experiments/avc-stop-pending.md#avc-w8-upper-start)
now runs the original settings publisher, queue and subscriber.
Four reports and a consistent cache deliver `1B0C=1` to snapshot
`+18C`. The [media replay](experiments/avc-stop-pending.md#avc-w8-media-admission)
now runs the slot probe, the storage task and its driver before START.
With no card, a delayed driver or an unread reply, START returns `80000001`. With
presence but no PCI device, the driver fails and START returns
`80000002`. A successful **information query** still describes an
unusable slot. A separate boot check confirms key 4 is initialized
to zero; the other setting (`+35`) stays zero in all four captures.

**What reaches AVC in that partial guest?** F12–17 reach six submit calls with two distinct
1920×1080 images. Without a separate lower OPEN the encoder is inactive.
All six calls bypass the queue, although all six notifications arrive.
No AVC job, write or closed MOV follows. In the
[separately opened guest](experiments/avc-stop-pending.md#avc-w8-frame30)
all six are accepted. FFmpeg decodes F12 six times: one IDR and five
skips. Six container calls leave the file empty. The successful 120-frame
MOV below uses a different starting point.

**Did the owner callback finish?** Yes. The null pointer at
`C1811A80` was a missing logical GPIO descriptor. Original startup
code now installs it and the STOP notification drains. F12's owner
mask still ends at 1. This is not a last release or a file close.

**What wakes lane 3?** On both builds the [live IIP replay](experiments/avc-stop-pending.md#avc-w8-lane3)
follows frame 12 through a real wait. The first interrupt report
from IIP job 8 reduces a shared count from one to zero. The second
signals the waiting task before its deadline. The START workers are
asleep. The model supplies the interrupts; Nikon dispatches the
reports, updates the counter and resumes the graph.

**Did any pixels move?** Yes, in the model. MIPU writes two W8
surfaces from one test image. IIP reads both and writes matching
1920×1080 windows to the video slots. But the same wake occurs with
only test fill in both surfaces. A delayed image interrupt can let
frame 13 through without another IIP turn. This is separate from the
[earlier IPCU result](experiments/avc-stop-pending.md#avc-w8-port):
frame 13 can accept frame 12's reply even when no new reply is generated.
Neither result establishes camera timing or execution of Core B's program.

**Why did the previous graph miss AVC?** Its STOP fixture started
in session mode 2, which bypasses the recording-field writer. Holding
the upper START in mode 0 also leaves both fields zero. With admission
enabled Nikon accepts even unchanged or unwritten test pixels.
F12's terminal drops the owner mask from 3 to 1 but retains the W8,
card and companion pointers. Timeout clears those fields instead.
F16 shares the RAW and companion descriptors, not F12's video slot.
Final use and safe reuse remain open.

**Why was the request empty?** The [RAW replay](experiments/avc-stop-pending.md#avc-w8-raw)
started one call too late in pool setup. On both builds the [extended replay](experiments/avc-stop-pending.md#avc-w8-companion)
executes the missing constructor. Nikon now publishes four companion
descriptors to one subscriber. The builder copies them and returns 1.
The first seven frames still bypass assignment. That bypass did not
cause the empty queue. Four RAW references, or the same notice after
1,000 retries at three, do not establish readiness of either pool.

**Which frame gets W8?** For the supplied mode-6 configuration Nikon
selects resource profile 4 and sets a threshold of 12. Frame 12 clears
the bypass and receives a companion, W8 and a card slot. Frames 13–18
also receive them. Four companion descriptors circulate: the first
three recur while earlier frames still reference them. These are seven
assignments, not seven completed uses or seven new pictures.

**Does movie STOP return the 120 W8 descriptors?** No, not in the
separate node-2 replay. The file closes and both subscriber queues empty. The first
capture graph, however, waits for lane 1. Another 119 packets wait
behind it. All 120 frames still hold their descriptors. The notification
after submit (`0x041B0080`) is not graph return (`0x041B0040`).
Only a separate callback test reaches the last-owner check and frees
the allocation record and descriptor. The live replay enters midway
through capture; this is not evidence of a camera leak.

**Can we repeat START and measure growth across two clips?** Not yet.
The original restart test fails before the settings byte arrives. The
new upper replay supplies it through Nikon code and still fails later.
Neither result is a second recording. Four more test acquisitions give 124
distinct objects on the same two pixel regions. This tests allocation,
not two complete recording cycles.

**Does MIPU request new W8 descriptors?** Not with the pinned stream
model. Its 120 callbacks leave 116 MIPU references pending even though
the MOV is valid. Two experimental alternatives request a bank after
three or four completed transfers. Either lets Nikon commit 29 refills
and consume both W8 queues, with identical video. This establishes
the software response, **not which device event raises bit 10**.
All 120 frames still own their descriptors at movie STOP.

**Who writes the live input to IIP?** In the separate Full HD mode-6 movie replay,
Nikon programs MIPU with the same two Y/C pairs that IIP reads through
window 8 (W8). Modeled MIPU writes both planes. The (4,4) offset crops
its RAW input; IIP starts at the resulting surface origin. Two synthetic
scenes reach a closed MOV on each build: A for pictures 1–60, B for
61–120. Both 6,432,754-byte files match each other, not the earlier
supplied-plane control. This is not a camera recording.

| Replay | C1.62 | C1.70 | What was actually checked |
| --- | --- | --- | --- |
| [First capture graph](experiments/avc-w8-admission.json) | PASS | PASS | Factory, delayed/resumed sender, both real waits, eight bypasses and non-final owner return. |
| [Setting 1B0C](experiments/avc-stop-pending.md#avc-w8-admission) | PASS | PASS | Report masks 7 / F give readiness 0 / 1; the upper pending bit alone cannot distinguish them. |
| [W8 lifetime through STOP](experiments/avc-stop-pending.md#avc-w8-lifetime) | PASS | PASS | 120 submits, no terminal callback. Separate mask 2 releases; mask 3 retains. |
| [IRQ and content controls](experiments/avc-w8-lifetime.json) | PASS | PASS | Status before ACK distinguishes the two modeled thresholds, not the physical one. All 120 pictures match; replaying old pixels fails at 61. |
| [Metadata and next wait](experiments/avc-stop-pending.md#avc-w8-admission) | PASS | PASS | The short callback window publishes records 1 and 2 without posting +24. The longer window posts it and reaches the RAW list check. |
| [Capture source and RAW](experiments/avc-w8-raw.json) | PASS | PASS | Same frame through list membership, paired metadata and RAW 3→3→4. Alignment at depths 3/4/6/7: −1/−1/−1/3. |
| [Companion and W8 assignment](experiments/avc-w8-companion.json) | PASS | PASS | Delay/resume fourth publication, omit constructor and profile-2 controls. Assignment F12–18, four companion records and two W8 spans. |
| [F12 request, ACK, reply and continuation](experiments/avc-w8-port.json) | PASS | PASS | Pinned signalling only. Delay IRQ1 past timeout: the old signal can satisfy F13. Lane 3 expiry takes the skip path. |
| [Live IIP, lane 3 and the card slot](experiments/avc-w8-lane3.json) | PASS | PASS | Two serviced rows, wait vs timeout, no-develop and stale interrupt controls; old IPCU reply still accepted with only a second ACK. |
| [Capture graph → AVC → writer](experiments/avc-w8-frame30.json) | PASS | PASS | Seven guests per build. F12/13/16, delayed START or IIP IRQ, old and unwritten inputs, two distinct decoded IDRs, owner subscription control. |
| [Upper START, media gate and owner FIFO](experiments/avc-w8-upper-start.json) | PASS | PASS | 15 guests per build. Stock readiness, two rejection bits, six bypasses without lower OPEN. GPIO initialization lets the STOP callback finish. |
| [Slot 0 through the driver and START](experiments/avc-w8-media-admission.json) | PASS | PASS | Four cold runs plus three separate property checks. Reply 2 does not change the slot until the worker runs. Attach fails with `043A0089`. No PCI endpoint. |
| [Full QEMU request → FAT movie](experiments/avc-w8-full-movie.md#full-closure) | PASS | PASS | Cold UI, active submissions, STOP, join, close, disk extraction. Seven cases / two controls. |
| [Actual live input reads](experiments/avc-w8-input-bytes.md#input-result) | — | PASS | Four more C1.70 guests, 258 FE renders, 20 matched read pairs. Mixed inputs refute end-to-end freshness. |
| [Changing scene, W1 → IDRs](experiments/avc-w8-pixel-audit.md#bar-clock) | — | PASS | C1.70 only. Nine cases; late tick is diagnostic. Four marked IDRs, not a full sequence. |
| [Full guest timing and fresh images](experiments/avc-w8-full-movie.md#full-integrity) | FAIL | FAIL | Five IDRs, 46 skips; first IDR is preroll. Not a STANDARD/N-Log pair. |
| Partial Unicorn capture → closed MOV | BLOCKED | BLOCKED | Upper START posts STOP. Only the pre-opened control reaches six container calls. No backend write. |
| Core B work / W2 companion / second clip | BLOCKED | BLOCKED | Unsupported IIP unit `28` on W2. No second complete START/STOP. |
| [W8 status and refill](experiments/avc-stop-pending.md#avc-w8-refill) | PASS | PASS | Independent IRQ controls, START sender activation, full node 2 worker, first two bank changes and 29 total in each conditional model. |
| [W8 controls and balance](experiments/avc-w8-refill.json) | PASS | PASS | Delayed IRQ, insufficient RAW, inactive sender and stale redelivery. Two descriptor queues peak at four under the tested hypotheses. Frame disposal is separate. |
| Device origin of `0x400` | BLOCKED | BLOCKED | The pinned stream posts `0x1000`. Its status producers never set bit 10. |
| [MIPU → W8 → IIP → AVC → MOV](experiments/avc-stop-pending.md#avc-w8-source) | PASS | PASS | Native resource 0x1A and frame+0x94, two modeled develops, IDRs 1/61, 120/120 decoded pictures per file. |
| [Crop, freshness and cache controls](experiments/avc-w8-source.json) | PASS | PASS | Changing either crop axis moves the image. A repeated event with old bytes still passes submit. The old cache attempts writes to four pending inputs on generation change. |
| [Live IIP → AVC → MOV](experiments/avc-stop-pending.md#avc-producer) | PASS | PASS | Mode 6, job 9. 120 original submissions, 194,400 rows written per build. Both IDRs and all 120 decoded pictures verified. |
| [Freshness controls](experiments/avc-producer-trace.json) | PASS | PASS | The guest accepts untouched poison and old pixels on replayed status. Without the live-row fix, generation 31 still contains generation 2. |
| [Continuous A→B](experiments/avc-stop-pending.md#avc-next-idr) | PASS | PASS | One OPEN, two groups, one STOP and close. All 120 samples checked against output bytes, times and decoded pixels. |
| [Controls](experiments/avc-next-idr-trace.json) | PASS | PASS | Valid A→A fails the A→B check at picture 61. With the previous zero duration, the second group is discarded before its sample request. |
| [Pixels → AVC → MOV](experiments/avc-stop-pending.md#avc-pixel-movie) | PASS | PASS | Two IDRs per build across two files. All 60 samples per file matched bank bytes, timing and decoded pixels. |
| Unmodified H.264 model | BLOCKED | BLOCKED | The driver waits for bit 1 after `+454=2`. The pinned model has disarmed its timer; no DMA or IRQ. |
| [MOV from the AVC fixture](experiments/avc-stop-pending.md#movie-file-backend) | PASS | PASS | 15/15 exact samples and 15/15 decoded pictures, 3840×2160, 1001/30000 s each. Local files closed. |
| [AVC delivery](experiments/avc-stop-pending.md#avc-output-lane0) | PASS | PASS | The writer accepts one group of 15, not one message per picture. With 14, the group is still pending. |
| [STOP and ownership](experiments/avc-stop-pending.md#movie-teardown) | PASS | PASS | A reply can arrive while inputs remain pending. Teardown can clear a queue without consuming its contents. |
| [IIP and JPEG](experiments/avc-stop-pending.md#movie-jpeg-consumer) | PASS | PASS | Four still views go into Nikon `NCDT` metadata for `udta`. This separate run does not supply video samples. |

**Separate two-GOP movie replay — original code.** Nikon selects the preset, creates W8 descriptors
from the profile table, publishes them to separate MIPU and IIP lists
and starts MIPU. It builds card descriptors, programs the live IIP ring
and submits the descriptors to AVC. The
encoder driver programs six input pairs
and subsequent refills, acknowledges device interrupts and reads the NAL
records. The writer takes two groups of 60, sets `avcC` once, removes
the repeated SPS/PPS, changes NAL framing and builds the MOV. Encoder END cancels the
STOP alarm. The guest drains and closes the file; the host checks the
actual file, not just the reply.

**Model and inputs.** The bench supplies a marked scene, frontend settings,
profile 2, neutral color setup, RAM and scheduling. The model generates
RAW12; MIPU crops it to 2012×1130. IIP reads W8 at pitch 2016 and writes
window 1 at pitch 1920. A local model change limits the DRAM operation to
the current row even with a developed MIPU frame available.
The input duration is set to 2,000 ms before OPEN; the preset,
120000/1001 timing, pitch and 64 MiB budget are unchanged. The pinned
H.264 core reads generations 1 and 61 through the same register pair;
the host adapter adds sync at pause, gates encoding on the picture
command and preserves END. The model's virtual clock is not the MOV
timebase. The local backend performs real I/O and joins two file extents.
[Two-GOP trace, controls and hashes](experiments/avc-next-idr-trace.json) ·
[Earlier separate A and B files](experiments/avc-pixel-trace.json)

The [Y phase](experiments/avc-stop-pending.md#movie-iip-phase) and
[chroma](experiments/avc-stop-pending.md#movie-iip-chroma) fixes apply
to the preview model, not to the camera.

**Separate 15-sample fixture controls.** The earlier [missing-backend result](experiments/avc-output-trace.json)
still holds: OPEN returns −1, and logical handle 1 has no container. A real
write error sets the writer error and STOP returns 1. Without the segment
switch, STOP returns 0 but the header overwrites video bytes. Only the
independently checked file counts as saved.
[Traces, hashes and tables](experiments/movie-file-trace.json)

## Does a skipped picture imply a stale input?

**No.** The [codec control](experiments/avc-skip-model.md#skip-bench)
changed all 46 non-IDR inputs of a 51-picture sequence. The pinned
model did not read their pixels and emitted exactly the same stream.
Changing IDR input 13 instead changed only AU 13. A separate lossless
software control preserved all 51. The model's GOP-12 P samples match
both selected guest files byte for byte. Test freshness at actual reads,
not by interpreting the 46 skips as evidence about upstream writes.
The separate stock driver experiment also selected GOP 15 with a
different preset. No physical encoding behavior follows.

## Which pictures reach the file at STOP?

[The native tail comparison](experiments/avc-w8-finalization.md#final-result)
on C1.70 and C1.62 acts on staged **codec results**, not input submits.
At 50 results the last two, including IDR 49, never reach the writer.
At 53 results only 49–51 are added. The same IDR bytes survive the
later STOP within each build. C1.70: one extra 40 ms period changes
the STOP observation but not the file; +120 ms crosses the measured
boundary. C1.62 replicates the grouping, **not** readable scene marks.
The first-tick delay is diagnostic. No physical loss rule follows.

## Next questions for the full guest

The full guest now reaches START. The bounded media and settings
probes above retain their original limits. Determine which event fixes
the number of codec results arriving after the upper STOP. Check frame freshness
and presentation timing before comparing STANDARD and N-Log. Frame
last use, physical MIPU bit 10, sensor exposure and internal 10-bit
recording remain open.

## What you can reproduce

- **Without firmware:** [public checks](../README.md#quick-start) validate
  the tracked files, dependencies, evidence graph and synthetic tests.
  Use `python3 scripts/research_graph.py index avc-w8-media-endpoint`, then
  `python3 scripts/research_graph.py context question.avc-w8-media-endpoint --build C1.70`
  (use `C1.62` for verification or regression). A graph link is not a continuous execution trace.
- **With private inputs:** [replay commands and input hashes](../README.md#replay-the-movie-path)
  cover both builds. The [experiment card](experiments/avc-stop-pending.md)
  lists the original code addresses, supplied events, controls and optional
  model sources. Short historical revision IDs in the cards refer to the
  original research checkouts; they are not required to run the published code.

## Related video work

- [Hardware safety and recovery](safety/STATUS.md) (separate offline track):
  a one-sample short write can decode cleanly with 14 of 15 declared
  pictures. [Per-build controls](experiments/hardware-safety-recovery.md)
  do not establish device recovery or authorize a hardware experiment.
  [Stage 2](experiments/safety-recovery-validation.md) distinguishes an
  old IRQ at F13 expiry from a reset, and shows why even 15 decoded
  pictures are insufficient. [External claims](safety/Z6II_EXTERNAL_VALIDATION.md)
  are not reproduced camera results.
  [Media faults](experiments/safety-media-faults.md): an older or torn
  1024-byte block can survive 51 decoded frames; a short directory
  length can cut audio without changing any video hash. Host model only.
  [Stage 3](experiments/safety-frame-chain.md) follows IIP and IPCU
  separately through F22. A resumed wait cadence need not restore +90;
  [physical recovery](safety/STATE_PERSISTENCE.md) remains unverified.
  [Stage 4](safety/STATUS.md#safety-stage4) separates empty rows, cached
  outputs and W6 overlap in the safety fixture. Zero balances and a
  correct W3 transfer do not by themselves establish frame identity.
  [EX post-scatter copy](experiments/safety-state-binding.md): C1.70
  can expose six valid working pointers over entirely old synthetic
  state. The [first consumer in continuous EX groups 2–3](experiments/safety-ex-consumer.md#consumer-first)
  actually reads retained bytes. All 69 loads can agree with the fresh
  run while 24 working bytes still differ. Neither result measures a
  physical reset or a video buffer.
- [Frontend slot writes](experiments/frontend-surface-request.md#preview-writer):
  the model writes 1,146,840 new bytes per slot on each build; without
  launch it writes none. This does not raise group-5 bits 26/27.
  [Pool ownership](experiments/pool-origin.md) and a PREVIEW index
  change cannot identify an exposure.
- [MIPU callback timing](experiments/mipu-callback-order.md) separates
  interrupt assertion, actual plane writes and guest reads. The
  [tone-bank replay](experiments/mipu-tone-bank-pixels.md) changes modeled
  pixels. [Two model revisions](experiments/mipu-y2c-order.md) agree on Y
  but differ by up to 17 codes in C on the same small target on both
  builds. The [C1.70 color bench](experiments/color-bench.md#color-result)
  now measures both revisions on 51-picture charts. Equal Y masks
  differences in 44,800 Cb and 32,000 Cr samples per selected direct
  picture. Its lossless software MOVs are not guest profile pairs.
  The [host color fit](experiments/host-tone-fit.md) is not
  in-camera LUT support.
- [Capture diagnostics](experiments/frontend-owner.md) and the
  [ZRV export manifest](experiments/zrv-export-manifest.md) distinguish
  captured data from donor copies. A host PCM fix restores sample
  positions, not just track length. [IMU timing](experiments/imu-sidecar.md)
  uses external sources and host fixtures, not a verified Z6 II gyro stream.
- [Open Gate comparison](experiments/open-gate-transfer.md) and
  [source decisions](RESEARCH.md#external-methods-and-integration-decisions-6-december-2026)
  identify which methods transfer and which camera claims remain untested.

## Earlier package and recording evidence

Which incoming file span supplies the two sample bytes in resource
`0x50` backing before the worker uses them? The conditional data call
targets group `0x20` with `0x168000` bytes from RAM. A separate conditional
call targets the footer with four `ENDM` bytes from the executing master.
The actual external sample, installed footer, physical placement and the
effect of prior IIP completion on fourth-frame admission remain open.
[Resource data and footer](experiments/mipu-avc-frame-identity.md#group20-resource-write) · [Admission question](experiments/mipu-avc-frame-identity.md#recording-admission-outcome)

Use `python3 scripts/research_graph.py context question.group20-backing-origin --build C1.70`
(or C1.62) for the source spans, controls and first missing link.

## Established evidence

The shared-surface trace is covered in the research notes. Earlier
completion and descriptor controls are recorded in the experiment card.
[Shared-surface evidence](RESEARCH.md#profile-controls-on-the-shared-surface)

## Group 0x20 route verification

On C1.62 and C1.70 the five decoded members reached their respective
first consumers. Resource `0x4F` exceeded its group `0x1F` length limit.
Resource `0x50` passed the group `0x20` guard. The separate success-side
windows reached a data call from model backing `0xC7F00000` to `0x13E80000`
and a footer call from the executing master's initialized RAM to
`0x13FFFFFC`. Both runs passed their argument checks and stopped before
each backend operation. Incoming file provenance for backing + `0xCA0F0`
and the installed footer are `BLOCKED`.
[Five package consumers](experiments/mipu-avc-frame-identity.md#group20-update-routes) · [Footer source by build](experiments/mipu-avc-frame-identity.md#group20-footer-source)

## Earlier EG-master verification

On C1.70 and C1.62, moving the modeled package base from `0x82000000` to
`0x86000000` moves the EG-master pointer in catalog slot 4 by the same
delta. Its byte count excludes the two-byte member CRC. Clearing the master
bit leaves both slot fields zero. All four build/base runs passed. The descriptor
exports CPU-visible base `0x10020000` and capacity `0x02940000` for group 2.
In a separate conditional window the first data-block call has destination
`0x10040000`, source member + `0x20000` and length `0x20000`. The control
and data windows each stop before the operation. Physical placement and
group `0x20` coverage are `BLOCKED`.
[Pair and selector](experiments/mipu-avc-frame-identity.md#eg-ram-member-pair) · [Block arguments and limits](experiments/mipu-avc-frame-identity.md#eg-ram-first-block)

## Earlier header verification

On C1.70 and C1.62 the native parser requests eight bytes at raw package
offsets `0x8E104` and `0x8E118`. The first fragment reaches the ID filter.
The second reaches an EG RAM copy and a type-3 version record. A seven-byte
return at either read gives status `0xD` and zero catalog entries. The
baseline and both short-read controls passed on each build.
[Replay and limits](experiments/mipu-avc-frame-identity.md#eg-fragment-replay)

## Earlier package verification

The full C1.70 package passed its SHA-256 and CRC checks. The local decoder
returned five members. All five passed their size, SHA-256 and CRC checks
and matched the previously extracted files byte for byte. The earlier C1.62
package replay also verified the container and its five members.
[Inputs and reproduction](experiments/mipu-avc-frame-identity.md#group20-source-corpus)

The master contains the expected comparison word `ENDM` on each build.
The external footer lies beyond both linked master ranges. The two stock
address converters preserve the group, sample and footer addresses. The
external footer and sample check is `BLOCKED` on both builds.
[Address mapping](experiments/mipu-avc-frame-identity.md#group20-source-map) · [Marker evidence](experiments/mipu-avc-frame-identity.md#group20-source-marker)

## Earlier transfer verification

On each hash-verified master, the phase-8 loader programs a transfer of
`0xCA100` bytes and the whole-resource loader programs `0x168000` bytes.
Both requests start at `0x13E80000` and target the allocated backing. After
the start write, the native driver reaches a wait for bit `0x2` or `0x4`,
respectively. Both master-only runs stop earlier at `0x13FFFFFC`, the
address checked for the external `ENDM` marker.
[Transfer sites and limits](experiments/mipu-avc-frame-identity.md#resource50-fill-command)

With a synthetic source, executing the programmed transfer in the model
makes the subsequent isolated capture load return the source tag
(`0x5217` or `0xA6C3`). With the same valid command and the bus copy
withheld, the load returns the destination's initial zero. Per build,
eight modeled controls passed and both master-only runs were `BLOCKED`.
[Paired controls](experiments/mipu-avc-frame-identity.md#resource50-fill-controls)

## Earlier allocation verification

Both controls passed on each hash-verified master. The native startup copy
initializes descriptor `+8` to zero. The first allocation in the isolated
table-initializer run yields `0xC7F00000`. The store at `0x10248250` (C1.70)
or `0x10248114` (C1.62) writes that address to the descriptor. Lookup,
setter and producer reload preserve it. The next halfword address is
`0xC7FCA0F0`, or `0x000CA0F0` when the table prefix is omitted. Both runs
stop before the load. Full boot allocation order and the halfword contents
remain open.
[Replay and addresses](experiments/mipu-avc-frame-identity.md#resource50-replay)

## Earlier admission verification

On 3 December the `--controller-input` replay passed its boundary checks on
both hash-verified masters. After request 3 completes, its scheduler owner
clears. With channel `0x38` withheld the owner stays bound and the job stays
parked. In both cases the capture producer stops before a halfword load at
backing + `0xCA0F0` (C1.70 PC `0x1030250E`, C1.62 PC `0x10301CD6`).
The lookup returns zero in the fixture. The producer emits no `0x04200001`
event. End-to-end admission is `BLOCKED`, and the hypothesis remains open.
[Paired capture runs](experiments/mipu-avc-frame-identity.md#recording-capture-pair)

The earlier cold controller at `0/0` rejects mode `0x12`. The stock selector
publishes `0x12` from the recording configuration. The continuous prefix stops
in transport before open. In a separate caller window the open request uses
the selected mode and changes the controller to `1/0x12`. A direct
entry at the factory call places a frame on the pending list (one pending,
zero ready) and stops before a word load at resource `0x29` backing + `0x48`.
[Cold control](experiments/mipu-avc-frame-identity.md#ev-avc-admission) · [Open request](experiments/mipu-avc-frame-identity.md#recording-mode-open) · [Factory boundary](experiments/mipu-avc-frame-identity.md#recording-resource29)

## Earlier AVC verification

`PASS` on C1.70 and C1.62, with each EG master checked against its own
SHA-256. The native session opener activates both workers from idle after
a modeled response on registered device IRQ `0xFA`. A modeled expiration of the registered timer IRQ `0xAC` wakes
the outer AVC worker. It appends the queued record and signals the inner
worker with bit `0x10`. In the tested 4K preset a depth of two produces
no read. At three, the worker takes the first three records. From two
empty banks it needs a second group of three before programming the encoder.
[Service, conditions and address map](experiments/mipu-avc-frame-identity.md#timer-driven-avc-consumption)

Starting each input at card graph node 3, six separate native requests
acquire slots 0–5 from the stock pool. Request 6 reaches the writer last.
All twelve Y/C addresses and the subsequent command `[0x24070454] = 2`
match with and without its IIP channel `0x38` completion. In the latter
case the job remains parked and the card wait expires. No additional
IIP completion gate was observed up to this command. The driver then
waits for bit 1. Device-side reads and pixel readiness remain unverified
for this 4K experiment; the newer Full HD run starts with supplied pixels.
[Request provenance and controls](experiments/mipu-avc-frame-identity.md#timer-driven-avc-consumption)

Withholding completion earlier, at request 3, leaves the first bank
populated. The next caller would overwrite the input that still belongs
to request 3. The trace stops before that store with no fourth request
submitted and no encoder command.
[Card wait](experiments/mipu-avc-frame-identity.md#card-caller-input-address-guard) · [Native submit](experiments/mipu-avc-frame-identity.md#native-card-dispatch-to-avc)

Earlier controls distinguish the per-job IIP event from the shared image
event and establish the native F1 callback and scheduler release.
[F1 and release](experiments/mipu-avc-frame-identity.md#per-job-f1-completion-and-resource-release) · [IIP event controls](experiments/mipu-avc-frame-identity.md#image-poll-and-per-job-iip-wait)

## Open question about resource 0x50

Watch the first producer of the two bytes at resource `0x50` backing +
`0xCA0F0` before the resource worker reads its source pointer. Identify
the bytes' source and whether it belongs to a verified incoming file.
[Next experiment](experiments/mipu-avc-frame-identity.md#group20-backing-next)
