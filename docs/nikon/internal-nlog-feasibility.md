# Can the Nikon Z6 II record N-Log internally?

**24 December 2026 · Stage 31 · C1.70 primary, C1.62 confirmation · offline only**

**Stage 33:** [updated feasibility matrix and original lifecycle](native-profile-lifecycle.md).
The late display connection and the STOP build have separate causes.

**Stage 32 follow-up:** [pixel delivery and REC state](native-nlog-pixel-delivery.md)
extends the command-only finding below to one verified software IDR.
It does not join that lower session to an admitted stock boot.

**Not in the demonstrated stock mode.** The camera has a log image path
and a card movie path. The original controller explicitly denies their
requested combination. In a separate, bounded experiment, the **same four
card objects** connect the FHD log configuration to both IIP destination
commands and AVC input commands. That is stronger than matching buffer
sizes. It is weaker than observing one encoded log pixel. There is no
demonstration here of internal N-Log on a physical camera.

| Question | Answer and strongest evidence |
|---|---|
| Can Nikon form the image? | **CONFIRMED** for external N-Log and the firmware configuration. **SUPPORTED** for a shared upstream transform feeding the card branch: [cold color](../experiments/nikon-live-color.md) and [job 9](../experiments/nikon-route-scope.md). Physical card-side transfer accuracy is **UNKNOWN**. |
| Can the onboard encoder take it? | **CONFIRMED** that original code can program the corresponding FHD addresses under supplied lower inputs. **PLAUSIBLE** for an 8-bit derivative. Actual pixel consumption, retained curve and 10-bit input/output are **UNKNOWN**. [Driver](../experiments/nikon-encoder-capability.md) |
| Can the stock file path save it? | **CONFIRMED** for the guest writer closing compatible diagnostic streams on virtual FAT, including a separate 10-bit test. **SUPPORTED** for similarly framed AVC irrespective of appearance; not universal pass-through or proof of log metadata. [Writer](../experiments/nikon-writer-scope.md) |
| Why no stock recording? | **CONFIRMED** software denial before intent and a second evaluation on the upper request path. A silicon prohibition is **not established**. [REC](../experiments/nikon-fidelity.md#nikon-rec) · [recheck](../experiments/nikon-recheck.md) |

## 1. Evidence map and confidence

**CONFIRMED** means directly observed in the named scope; **SUPPORTED**
means converging indirect evidence; **PLAUSIBLE** is an unverified design
consistent with the controls. **REFUTED** names a discriminated prediction.
**BLOCKED** identifies a missing prerequisite for a measurement;
**UNKNOWN** means the fact is not determined. These are not test exit
statuses. Evidence classes below separate ROM inspection, replay of
original instructions, diagnostic device behavior and external reports.
All new ROM results use hash-checked EG masters at 0x10020000; the
linked cards give the build-specific addresses and reproductions.

```mermaid
flowchart TD
  A["Saved depth, tone, size and rate"] --> C["Movie state + sink lookup"]
  B["HPD / DDC / CTA classification"] --> C
  C --> D["Effective 16A5 / 1688 / 16BF"]
  D --> E["RGB banks, matrices, FE controls"]
  D --> U["Lane-qualified mode choice"]
  V["Config +AC bit 2 and dispatcher phase"] --> U
  E --> F["MIPU → W8 → IIP"]
  U --> F
  F --> G["HDMI / display branches"]
  F --> H["Card branch → W1"]
  D --> J["REC record and judge"]
  I["3300 connection, geometry, rate, media, other vetoes"] --> J
  J --> K["Cached scalar at REC key"]
  K -->|zero| X["No intent"]
  K -->|permit| L["Command → queue → intent"]
  L --> M["Upper request rebuilds and evaluates"]
  M -->|permit| N["START / lower OPEN and frame eligibility"]
  N --> O["Card objects and AVC submission"]
  O --> H
  O --> P["AVC queue → ring → hardware commands"]
  H -. "Actual log pixel read unverified" .-> P
  P -. "Device reply modeled" .-> Q["Coded groups → MOV writer → file service"]
  Q --> R["Virtual FAT / close"]
  Q -. "Physical delivery not tested" .-> S["SD or CFexpress / XQD"]
```

Arrows summarize dependencies, not one uninterrupted trace. The lower
experiment starts **separately** with OPEN and a phase stimulus. It does
not extend a denied REC into a successful START.

## 2. Where the recording decision is made

**ROM + original execution, CONFIRMED in tested paths.** Saved 126D
(0 requests 10, 1 requests 8), 126E and 12A4 are not live depth/log/HLG.
In the [classifier experiment](../experiments/avc-profile-state.md)
a recognized HDMI vendor block and CTA 4:2:2 flag give class 1.
The qualified lookup, movie state 168C, depth request and dependency
resolver matter; a class byte alone is insufficient. Event 40000113
can refresh the result. Losing the lookup can restore Off even while
the class byte remains 1. Separate [display notices](../experiments/avc-display-notice.md)
feed 3300. With 8-bit output the requested tone flags clear. With
eligible 10-bit output the effective properties choose the override.
STANDARD is the saved control, not a second active look layered on log.
The snapshot holds depth and tone at +46C/+46E/+46F and format at +4D4.

The following combines the [stock 30p guest controls](../experiments/nikon-documented-behavior.md#matched-mode-and-negative-controls)
with **independent** [record evaluations](../experiments/nikon-recheck.md).
Reasons are hex contributions, not the whole mask. Both builds passed
the isolated matrix; the full eight-arm timed writable-card matrix is
C1.70. C1.62 confirms the key contrasts, not every full-boot cell.

| Output / effective tone | FHD reason and guest | UHD reason and guest |
|---|---|---|
| 8 Off, STANDARD | 0, START and close | 0, START; modeled geometry fails |
| 10 Off, STANDARD | 0, START and close | 800, no upper request |
| 10 N-Log | 200, no upper request | 800, no upper request |
| 10 HLG | 400, no upper request | 800, no upper request |
| Disconnected and settled | No connected-group reason; Off START observed | Same qualification; Off guest geometry control, not wide N-Log |

At 30000/1001, +20 (from 3300) qualifies the group. Wide UHD wins
before tone, as do the tested high-rate FHD selectors. Else log precedes
HLG. A separate condition can also yield 800. The connection qualification
explains a real ordering distinction: in both removal logs the pair
permits again **before** the tone fields clear; in the reverse logs
the changed tone alone does **not** close the gate until +20 rises.
There is no observed recording window in that intermediate state.

The controller also checks readiness, busy and permission. Empty,
unformatted and exhausted media independently prevent recording.
On the measured path the key caller requests only the low byte, not
the reason word. With zero, no command, callback, intent, transition
or START follows. An absent key event is not a denied one:
[observer-sensitive runs](../experiments/nikon-fidelity.md#nikon-rec)
and the [later scoped key captures](../experiments/nikon-live-color.md)
are distinct. Guest file closure and QEMU process exit also differ.

**New, ROM + replay.** Changing effective notifications without scheduling
a cache refresh leaves the optional reader stale. The original upper
request nonetheless rebuilds and calls the same evaluator again
(BL 1045A68A / 104597B6). All 18 unmounted cases per build reject;
isolating storage on a copy preserves the profile vetoes. A single
cached permission is therefore not a sufficient explanation of START.
A continuous profile poll during recording is **UNKNOWN**; no such
requirement follows from this second call.

[Nikon's HDMI rules](https://onlinemanual.nikonimglib.com/z7II_z6II/en/11_connecting_to_computers_and_hdmi_devices_02.html)
separate UHD 10-bit and external log/HLG restrictions. Do not equate
FHD HDMI depth with card depth. [Nikon Professional Services](https://nps.nikonimaging.com/technical_info/technical_solutions/z7_2_z6_2_tips/filming_n-log_footage/)
also links N-Log to minimum ISO 800, inactive Picture Controls, disabled
Active D-Lighting and high-ISO NR, still capture and display restrictions.
View Assist is a preview, not proof of recorded color. These are documented
dependencies of the mode, not proven consequences of the REC mask itself.

**Recording-state follow-up (stage 32).** The [same-guest trace](../experiments/nikon-rec-state.md)
distinguishes HPD from the effective profile. After an Off START, the
HPD handler runs in phase 3 with 3300 still zero and ordinary RGB
windows. No evaluator entry between START and STOP. A distinct
(0,2) evaluation follows STOP in phase 7, before the effective log
refresh in phase 0. A saved log request is not an active log producer.

## 3. Image processing and the new intersection

* **ROM + execution, CONFIRMED.** In [the FE55 controls](../experiments/nikon-live-color.md)
  the original code selects six padded RGB tables of 205 halfwords
  at MIPU +3900…+4120, RGGB gain [884,512,512,684] in Q8, primary
  matrix +B00 in Q10 and YCC +B64 in Q9. Log and HLG share these
  two matrices in this contrast but have different RGB tables. A
  common preset pointer is not a common transform.
* **Model only, CONFIRMED within the model.** With identical packed
  RAW12, log versus HLG changed 2,073,512 / 2,073,600 W1 luma bytes
  out of 2,073,600. Exposure alone is **REFUTED**. The C1.70 model
  factor 2.095 → 16.765 on return to Off is not camera ISO; C1.62
  unity does not establish physical equivalence. W8 is the developed
  Y/C source, not a RAW slot. Wide pitch 3024 does not make the
  byte developer high precision. In the scoped IIP model, W1 and
  display share unit 2D hex before the display branches share 14 hex;
  these are not ROM node numbers or a witnessed HDMI wire signal.
* **New, original code under supplied lower conditions, CONFIRMED.**
  [FHD job 9](../experiments/nikon-route-scope.md) modes 6/7/21/25
  produce different startup work and two different task tables.
  In mode 21 the native card pool still seeds 30 entries. The original
  four-row builder takes the exact first four acquired slots. In the
  20-node job the card fork runs 1→2→3→4→5→6→7 (decimal); a sibling
  goes 4→8→9→10→14→17. At wide depth both processing ports have
  4095 limits, but +68 bits 7:4 are 4 on 6, 0 on 14. The card terminal
  remains 1920 pitch, tag 2 format 0. Occupying channel 1 moves its
  four Y targets to channel 2 without changing AVC commands. This
  is not proof of two simultaneous streams or sufficient resources.
* **Consumer, CONFIRMED to the first device wait.** The selected
  node-77 callback submits the actual card descriptor. All four
  configurations give identical 178 ordered register writes including
  Y/C in 3,1,2,6,4,5 order. With phase withheld there is no submit;
  without OPEN it returns zero. This uses a single fallback input
  descriptor, explicit scheduling and no pixel transfers. The first
  three submissions even precede our chosen quartet build. The result
  is address agreement, **not** producer-before-consumer timing.
* **UHD, separate ROM replay.** [Job 10](../RESEARCH.md#precision-controls-before-card-output-15)
  splits card and HDMI settings. The two card outputs have the same
  candidate reduction 4 vs HDMI 0 at wide depth. The wide input,
  HDMI and card pitches are 6048, 5760 and 3984. Different geometry,
  same qualitative asymmetry; no transfer of FHD address proof.

### What the cold recording does differently

**CONFIRMED early control.** The [early 10-bit Off guests](../experiments/nikon-lane.md#nikon-lane-contrasts)
show 62/62 narrow W8 jobs per build during REC. The [layout observations](../experiments/nikon-active-w8.md#nikon-active-w8-native)
put wide W8 after STOP and the last sync, at flags 5 instead of 1.
The preceding [wait](../experiments/nikon-lane-delay.md) is not proof
that STOP causes the change. The request alone does not determine the pitch.

**CONFIRMED positive control.** In [late Off REC](../experiments/nikon-late-rec.md#nikon-late-simultaneous),
the channel-8 commit and full store precede START. With lever and HPD
at 22 s and keys at 35/38 s, both builds show **80/80** active W8 jobs
at pitch **3024** with HDMI 10, versus **80/80 at 2016** with HDMI 8.
The separate lever-20 late 10-bit arms also give 80/80 at 3024.
Thus recording does not universally force narrow W8. These are
upstream row strides, not a measure of AVC sample depth or proof of
log admission. The [live color](../experiments/nikon-live-color.md)
and [separate Off writer](../experiments/nikon-movie-bridge.md) do not
supply the missing simultaneous log and REC observation.

**New, ROM + 48 controls per build.** The [FHD selector](../experiments/nikon-route-scope.md#countercheck-why-the-cold-10off-recording-is-not-this-setup)
itself changes which inputs it reads. With +AC bit 2 clear it consults
dispatcher phase, not the two tone bytes. With bit 2 set it consults
tone instead. At +4D8=1 and phase 3, 10 Off goes from mode 10 to 11,
log from 10 to 21, HLG from 10 to 25 as flags change 1→5. This
reproduces the Off mode contrast on controlled inputs, not an observed
active log state. Measure the actual lane, MIPU tables and job together;
neither a phase nor the recorded profile indicator suffices.

### What survives a transition?

[After denial](../experiments/nikon-movie-bridge.md) another 23 / 15
scoped log W1 results appear without AVC enqueue or NAL. On
[removal](../experiments/nikon-preroll.md), cache permission returns near 36.083 s,
**before** the last log jobs at 36.226 / 36.393 s (rounded). The first
Off jobs precede the accepted START near 39.915 s. The stored sequence
is diagnostic. In
[reverse order](../experiments/nikon-reverse-hpd.md) the guest starts
Off, closes normally and the override refresh is observed after closure;
no measured mid-take log handoff. No proof of erasure or retention
of all earlier buffers. In the [active model](../experiments/nikon-active.md)
a held configuration works on the first picture but sample 2 already
retrieves an older FE. [300 unique results](../experiments/nikon-handoff.md)
needed explicit model interventions, not a stock path.

| Hypothesis | Evidence for | Contrary evidence or missing test | Verdict |
|---|---|---|---|
| H1 Stock AVC can take the existing log result | Same acquired objects at card and AVC commands | Late 10 Off retains wide W8; no original active log REC, current write or device read in the lower replay | **PLAUSIBLE** for narrow AVC input, silicon **UNKNOWN** |
| H2 Incompatible HDMI/card processing is mandatory | Different graph tables, resource requests, terminal formats | Shared input and reachable card commands under log; no requirement that both outputs have identical pitch | Blanket software exclusion **REFUTED** in slices; physical concurrency **UNKNOWN** |
| H3 Common color transform before distribution | Original RGB programming, same-RAW model contrast, shared job prefix | Pointers, downstream tables, packing and HDMI transfer not fully measured | **SUPPORTED**, not identity of final pixels |
| H4 Simultaneous resources are the limiting factor | Extra setup in tone modes, UHD restriction, wider surfaces | Same FHD command list even with busy-channel reassignment; denial occurs before codec activity | **PLAUSIBLE** contributor, not demonstrated cause |

## 4. Codec and physical constraints

[34 stock presets and four one-variable contrasts](../experiments/nikon-encoder-capability.md)
per build reach the CPU's first device wait. **CONFIRMED**: HD, FHD and
UHD AVC settings differ in geometry, group order, timing, Level and
bitrate. Examples: FHD30 maximum/target 28/24 or 14/12 Mb/s;
UHD30 144/120 or 72/60; UHD50/60 360/300 with a halved rate input
to this configuration. The ROM has high-speed FHD rows, not 34
guaranteed menu choices. Compare [published movie rates](https://onlinemanual.nikonimglib.com/z7II_z6II/en/07_the_i_menu_03.html).

All 34 write +E30=100 and +E48=400h, **SUPPORTED** as High 8-bit
4:2:0 signaling by the constructor, embedded SPS and [physical file prefixes](../RESEARCH.md#card-movie-baseline-and-n-log-research-priorities)
(FHD/UHD25, Ver.01.01, not the two tested revisions).
Changing tag alone changes 0/178 writes, doubling pitch changes
only +480 in both tested geometries. The descriptor size expression
is pitch × active height × 3/2. Neither change selects high depth.
**UNKNOWN**: actual unpacking, accepted precision before quantization,
additional profiles, 4:2:2, another encoder or an undocumented mode.
No silicon maximum follows from a constant in software.

**Hard conditional limit:** a contiguous independent 10-bit Y row
needs 2400 or 4800 bytes. The measured 1920 or 3984 cannot hold it
in that layout. This does not exclude other planes, packing schemes
with shared information, compression or a different surface. A 1920×1080
8-bit 4:2:0 frame takes 3,110,400 active bytes, UHD 12,441,600;
10-bit packed minima are 3,888,000 and 15,552,000. These are not
measured bus loads. No independent hardware-only veto is confirmed.

| Target, 30000/1001 | With present user controls | Engineering assessment |
|---|---|---|
| FHD 8-bit | **BLOCKED** | **PLAUSIBLE**, strongest: wide processing and narrow card commands already intersect. Check levels, clipping, banding and actual curve. An 8-bit derivative is not Nikon's specified 10-bit output. |
| FHD 10-bit | **BLOCKED** | **UNKNOWN**. Needs a wider card representation and demonstrated input and output depth, not just a wide source. |
| UHD 8-bit | **BLOCKED** | **PLAUSIBLE**, weaker. Stock UHD AVC exists; separate depth veto even with tone Off. The emulator's UHD sample entry with FHD SPS is a failed control, not a camera limit. |
| UHD 10-bit | **BLOCKED** | **UNKNOWN**. Both the wide storage and codec questions plus UHD scheduling, memory and throughput remain. |

## 5. From coded units to the destination

**Execution + modeled replies.** The [file path](../experiments/nikon-writer-scope.md)
takes grouped results (15 in the control), separate output and writer
queues, sample sizes, timing, parameter sets and a container handle.
The guest repacks NAL lengths, sends sample descriptions to the file
service, drains, updates mdat and finalizes. Credits or a successful
enqueue alone do not prove a valid file. No separate log predicate
was established in those observed writer/FS fragments. This is not
a global proof of profile independence.

Ten existing closed files (five per build) each contain 60 coded
pictures and 96,096 stereo frames, including a separate
[software 10-bit path](../experiments/nikon-depthwriter.md).
All have nclc 1/1/1 even when modeled color differs. The diagnostic
SPS lacks an explicit video-signal description. The guest can substitute
parameter sets for settings 1/7–9; in the isolated contrast lengths
still describe the input. FHD30 lower OPEN actually supplies 1/2.
FS can choose nclc or nclx constants independently. **REFUTED**:
a tag or a nominal depth proves log, or every input header survives.
Correct levels, transfer interpretation, parameter sets and any Nikon
metadata contract must be checked together. No new PCM or edit-list claim.

**Media:** [Destination](https://onlinemanual.nikonimglib.com/z7II_z6II/en/09_menu_guide_04_03.html)
selects one movie slot; exhaustion ends recording.
[Nikon's card guidance](https://onlinemanual.nikonimglib.com/z7II_z6II/en/15_technical_notes_09.html)
distinguishes CFexpress B/XQD (maximum at least 45 MB/s) and SD
(UHS-I/II, U3 or better); for 2160p50/60 look for at least 250 MB/s
maximum on either, retaining U3 for SD. Even 360 Mb/s is 45 MB/s
video alone, not a sustained-write guarantee. Physical driver differences,
stalls, real buffer capacity and thermal limits are **UNKNOWN**. Virtual
FAT did not test either transport.

## 6. What is a model problem, and what generalizes?

* **ROM on modeled timings:** [queue evidence](../experiments/nikon-supply.md)
  and [completion](../experiments/nikon-fence.md) separate pending +90,
  owner release at +94 and consumption. Row 0 has three entries, row 1
  can already have four. [The archive recheck](../experiments/nikon-route-scope.md)
  finds both successes and misses with a single RAW edge. [Early F19](../experiments/safety-ring.md#ring-refill)
  before F14 supplies 4:4, deferring by one loses T5 on C1.70.
  That is job lead in a different fixture, not a future pixel source;
  4/62 early W3 comparisons still differ. Moving just the IRQ status
  edge rescues row 1, not 0. **REFUTED**: supply or this IRQ change
  alone explains everything. A separate +90 obligation and true DMA
  timing are **UNKNOWN**. No long new QEMU capture was needed.
* **Model only:** [developer detail](../experiments/nikon-spatial.md),
  retained color, byte precision, software AVC, address selection
  experiments and synthetic timing cannot bound EXPEED. Keep strict
  [writer](../experiments/nikon-ledger.md) and [order](../experiments/nikon-command-order.md)
  checks: neither a PC-only substitute nor conflicting decoded times
  count. Distinct decodes, ownership, freshness and audio are separate.
* **External reports, not local reproduction:** [pinned comparisons](native-comparison.md)
  and [revisions and licenses](external.json). xioi's modified physical
  Z6 II concurrent MOV and RAW, JKWTCN Z7 II bitrate samples and
  Wonder Lantern Z30 results motivate comparing packets against closed
  files. None establishes N-Log on stock Z6 II. The Z5 and Z50 model
  branches, Baeyens and new-Beginner are not physical codec evidence.
  [Z6/Z7 documentation](https://onlinemanual.nikonimglib.com/z7_z6/en/10_connections_04.html)
  shows a similar external restriction, not a transferable address.
  Nikon manuals and [N-Log specification](https://download.nikonimglib.com/archive3/hDCmK00m9JDI03RPruD74xpoU905/N-Log_Specification_%28En%2901.pdf#page=4)
  are copyright Nikon, consulted 24 December 2026, not redistributed.

## 7. Minimum functions and next tests, in order

1. **First choice: close the producer/consumer gap for one FHD quartet.**
   In stock ROM replay replace the fallback *stimulus* with native
   nonempty W8 queue inputs and let the job scheduler reach its own
   completion and node 77. First record +AC, +4D8, phase, actual mode
   and RGB loads at each end. Compare Off 10 vs N-Log with identical RAW
   and explicit lower service conditions; withhold completion as the
   negative. Require ordered W8 generation, both W1 plane stores and
   no intervening writer before the same submitted pair is read.
   A stale or merely matching address fails. Distinguish missing
   resource setup, missing callback and wrong contents. A modeled DMA
   read still would not establish physical unpacking.
2. **Preserve the resolved image state across recording.** Determine
   whether any existing profile transition keeps the log tables,
   exposure and routing through both evaluations and the phase arm.
   A future mode would have to reconcile those decisions with all
   other media, rate and readiness checks. A menu flag alone cannot.
3. **Prove the narrow conversion first.** Follow the job-9 port field
   to its consumer, then compare a linear ramp and neutral chart at
   fixed RAW, including the Nikon reference of roughly 372 at 18% gray
   in 10-bit coding. Verify levels and transfer before describing an
   8-bit derivative as useful. Independently look for a real wider
   producer, unpacker and matching SPS; never gate the 8-bit test on it.
4. **Validate publication separately.** Bind the exact REC-selected
   settings to headers, color description, packet order, close and
   independent decode. Compare real pre-existing reference media when
   available. No assumption that the writer or card driver needs changing.

These are functional requirements and discriminating tests, not a
firmware modification or a hardware procedure. Hardware remains NO-GO.
