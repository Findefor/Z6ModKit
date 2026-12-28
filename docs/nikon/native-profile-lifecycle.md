# Internal N-Log: where does compatibility actually get decided?

## Stage 42 · Keep the existing recorder, isolate the color input

```text
HPD low throughout → effective Off → ordinary REC → F1 mode 10
  phase 1: original factory links the configuration
           A no change | B once +46E | C once + preset | D repeat +46E
  original conversions → phase-2 refresh → descriptor → one RGB load → job 9
  phase 3: new ordinary input → matrices revert, RGB stays (one-shot)
           D: log pair rebuilt by Nikon, no second RGB list
  post-START FE → modeled MIPU/W8 → IIP/W1 → diagnostic AVC
                 → guest writer → original closed MOV on FAT
```

[Measured intersection](../experiments/nikon-direct.md#direct-card):
D yields **three** verified log sources in each file (C1.70 and C1.62).
Neither the four distinct decoded pictures nor the 59 presentations
mean four attributable sources or continuous recording. This is
a volatile guest input, not a new stock HDMI transition. It does
not fix the independent handoff failure below. The next question is
who supplies [the selector](../experiments/nikon-direct.md#direct-input)
to later configurations, not how long to hold an RGB table.

## Stage 41 · The lifetime of the consumer is a separate condition

```text
162R: old 21 → 19 accepted → ACK12 assigns 18/16/17 → only 19 left
               ACK15: hit, miss, miss → 240h → retire 15 → state 7
               PX15: blank 18 → result 16 copied, not staged
               ACK18: three misses → F1 readback → STOP → 29
```

[Measured ledger](../experiments/nikon-input-gap.md): never count
a repeated pair or already assigned bank as spare input. [Manager
admission](../experiments/nikon-manager-gap.md) is not [worker
readiness](../experiments/nikon-avc-worker.md). On isolated copies
a different startup policy can wait for depth three. Its [matching
upper condition](../experiments/nikon-input-gap.md#input-gap-policy)
is not established in the live movie configuration.

## Stage 40 · A prepared frame is not an applied transform

```text
manual REC → intent → post 1 → frame service posts 2 → upper checks → START → post 3
                  phase changes on callback, not post
first STANDARD → format 1 / D+14=0 / service 0 / observed pending state
   phase 0,1 → no reverse copy → ordinary F1 → setup clears descriptor → Off
   phase 2,3 → update lane + rate → restore old color → compare equal
                                     AC5 → 21     AC1 → 10
    isolated restored 10 → serializer 1/0 → log RGB upload at setup
    actual 162L factory → still 0/0 → no refresh before STOP → 29
```

[Measured order and controlled copies](../experiments/nikon-mode10.md#mode10-phase).
In 170V the new 10 F1 already exists **before** its phase-2 message.
In 162L the ongoing 21 posts 2 while still registered. A global wait
for release is therefore not the explanation. Neither accepting REC
nor retaining a log word constitutes a color handoff.

[Startup vs later work](../experiments/nikon-mode-color.md#mode-color-update):
the narrow cache is rewritten. A different wide enum can select log;
the post-setup test copies the descriptor without uploading the arrays.
[The card controls](../experiments/nikon-mode10.md#mode10-movie)
locate the loss upstream of AVC. Packet 18 can hold an earlier log W1
at enqueue and Off at load, or carry mixed data through a successful
writer. Test refill through the first incoming node-1 invocation
before attributing [interruption](../experiments/nikon-launch.md#launch-interrupt)
to the new profile. No physical encoder claim.

## Stage 39 · Intent no longer implies prior teardown

```text
saved 0100   0 → no change → late 2 ─────┐
             1 → 2 to 1   → early 3 ─────┴→ clear template 04
HDMI input   VIC 34 → 4→6 ─────────────────→ rate mismatch
             VIC 32 → 6→6 ─────────────────→ rate mismatch removed
STANDARD cache +1A → candidate +50A, independent depth / log stores
    phase 0, service 0, format 1 → no inheritance → compare unequal
    162R phase 3 → transfer AC and rate → restore old tone → compare equal
                                                       └→ selector still tests AC
mode 10 re-entry → fresh frames → successful +A8 enqueue → AVC reads Off
```

These are separate paths, **not** a synthetic joined chronology. In
[170V32](../experiments/nikon-routes.md#routes-record), intent precedes
the loss of the original job. The first ordinary candidate already
differs in each of 50B/C/D and in 46E while the lane is still set.
On the changed [output](../experiments/nikon-output.md) the early
sender clears it; its subsequent reconciliation is not established
in the cold traces. In [other graphs](../experiments/nikon-reroute.md)
neither job number, address nor pitch identifies log pixels. Node 6
alternatives are not a demonstrated normal recording route. The next
question is whether inheritance can start **before** the ordinary
candidate without sacrificing the output lane.

## Stage 38 · Why changing the logical output need not save job 9

The [stock panel reader](../experiments/nikon-panel.md#panel-input)
uses 6.2. The board does not expose a normal level-change control.
The conditional branch below is **not** a new recording mode.

```text
GPIO 6.2 → DisSvC seed / two mismatches → saved byte ─┬→ getter [0,1,3]
                                                     └→ optional 42060016
first force OR (+4 ∈ {0,3,4} AND getter == 3) → select output 2
  unchanged (observed) → final 3300 low → normal disable, mask 2
  changed (conditional) → saved +1 != 1 AND second status outside {0,3,4}
    → option 1, fresh 3300 low → synchronous mask 3 or 6
    → check postwork separately; no inference from the switch return
when consumed, packet bit 02 clears template 04 → next CFG+AC → selector
```

In 170C, preview retired **before** the REC key; the rate fallback already
matters. In 162R, the falling property allowed START before the delayed
display decision. Packet 18 had no completed W1 and result 16 never reached
staging. [One source remains visible](../experiments/nikon-panel.md#panel-record).
Next inspect the **producers** of the saved +1 and status windows at
ordinary changed switches. Do not equate loss of the late call with
retention or add together observations from different guests.

## Stage 37 · Which event actually turns off the source?

**Offline result.** A lost HDMI signal, a low live property, a posted
request and a decision to disable are four distinct events. No tested
route both admits N-Log REC and retains the original job 9 through
two visible source images. This is not a hardware impossibility proof.

```text
162R, C1.62 only (seconds on this record guest's clock)
36.125184  3300 goes low → post 2000, display task already busy
36.675315  START accepted; applied log source still alive
            ↓ worker receives 2186 (including 80 and 2000)
36.803100  event 9 → START recalculation → +D4 4→6; 1688 clears
            ↓ history absorbs +D4, restores log; phase 3 keeps mode 21
37.018221  FE155 → W1 → PX0 → first published group
37.310929  event 6 → display recalculation → +D4 6→6
            ↓ output unchanged 2→2, late 3300=0 → disable → +AC 5→1
37.347027  17th equal comparison → selector 10 instead of 21
37.348173  release job 9 → last RAW FE165 → MIPU stops
37.519…    pop 19 succeeds, next two fail → state 7 before PX15
37.552131  PX15 loads zeros for packet 18; no second staged IDR
37.795126  closed MOV: one N-Log source, 14 presentations
```

The [worker trace](../experiments/nikon-display-dispatch.md) divides
the 1.186 s at the **START builder**, not at the earlier acceptance.
The [output switch](../experiments/nikon-display.md#display-gate) can
skip the late check in other states. It did not do that here. Once the
late check returns zero the local disable path is unconditional; this
is not a rule that every unplug immediately turns off the lane. In
[Off A/B](../experiments/nikon-display.md#display-off), the guest
defers the falling publication until after STOP. The same address
then names a **new** instance. The earlier word-1 selector matrix
does not describe the captured wide Off word 0.

The [packet trace](../experiments/nikon-display-frames.md) separates
the missing plane owner from later FIFO failures. A later RAW,
a staged descriptor or a repeated decoded frame cannot substitute for
a fresh, visible owner. The [24p control](../experiments/nikon-display.md#display-rate)
changes sensor timing, not the connected VIC 34 mapping.

**Next discriminator:** trace the stock output selection immediately
before the late test. Can an ordinary display transition during REC
actually take the earlier nonzero switch return **without** an already
sent synchronous disable? Require the same registration, a completed
packet-18 W1 and a staged, presented second source. Do not equate
skipping a call with retaining a lane.

## Stage 36 · The same HDMI event has two outcomes

**Offline result.** A stock START and one internal read with measured
N-Log settings coexist on C1.62. Two different log images visible in
one closed file: **FAIL**. Continuous recording: **FAIL**. The physical
Z6 II's encoder input, precision and sustained resource sharing remain
**unverified**. HDMI 10-bit selection, W8 pitch 3024 and an 8-bit
4:2:0 modeled AVC file describe different interfaces.

The [source trace](../experiments/nikon-decision-graph.md#decision-rate)
identifies an input **before** the later display lane change. With
3300=1 the connected path maps 30 to code 4. With 3300=0 it skips
the rate query and chooses code 6. This is not a switch to a 24 fps file.

```text
                  3300 low → element 1 → selector 2 → template+28 → CFG+D4
                                             │
  preview:  prior 4, new 6 → no transfer → compare 1 → service accepts
            → teardown target 21 → idle → new request in phase 1 → 10 (C1.70)

  live REC: prior 4, new 6 → partial copies 6 into prior → restore tone
  (C1.62)   → compare 0 → selector 21 → fresh log W1 and first IDR
            → later lane loss → partial copies +AC=1 → restore tone
            → compare 0 → selector 10 → release → no live PX15 source
```

In the [original comparison](../experiments/nikon-decision-compare.md)
changing the code alone flips the return on preview copies. It does
**not** change the isolated mode selector. Conversely, in
[admitted REC](../experiments/nikon-decision-graph.md#decision-active)
the selector changes despite a zero comparison. Phase by itself is
not the input that starts every transfer. On C1.70 keeping HDMI retains
the producer but prevents both requests from reaching intent.

The [Y/C ledger](../experiments/nikon-decision-frames.md) separates
address capture from later consumption. The [file test](../experiments/nikon-decision-file.md)
separates the coded pair, edit-list visibility and continuity. Both
manual Off controls have two different pre-STOP sources, 14 and 15
presentations, changes confined to the marker region. They demonstrate
the test and guest writer, not a bypass of admission or a log recording.

**Next discriminator:** trace the stock display worker between an
admitted START and the lane-disable call. Compare the normal decisions
on the two sides of the 3300 check with the same recording phase and
measure whether a native path omits disable while still permitting
intent. Require continued registration, a newly written pair for
packet 18 and successful refill 19–21 independently. No forced state.

## Stage 35 · A recording can outlive its image producer

**C1.62, emulated.** In the cold O control, neither changing 1688
nor running out of movie samples identifies the shutdown request.
The [source and history audit](../experiments/nikon-stream-cfg.md)
and [channel and worker observations](../experiments/nikon-stream-boundary.md)
separate three decisions. Passive repeats retain the original file
and timed records; extra GDB stops do not. Edges below describe the
reproduced schedule, not all HDMI changes.

```text
accepted REC → START recalculation → live 1688=0, applied log survives
display disable → template 5→1 → candidate → prior → restored candidate
                  (tone restored, lane lost) → 21→10 → job 9 release
                                                   ├─ IIP gated, row 1 not taken
                                                   │       → PX15 reads zeros
                                                   └─ MIPU cancel, ack, drain
19 source entries → refill misses 20 and 21 → 0x240 → group one published
                                             └────→ state 7, no group two
                                                    → 420C0082 → reason 5
next tick → callback 6 → movie wake 4000h → 43040109(3) before RX
```

In the [closed MOV](../experiments/nikon-stream-boundary.md#stream-slot)
the only source remains FE155. The **first missing sample** reaches
the result ring, not the staging queue. In two other boots a completed
W1 is still readable after end: FE155 and FE160 are distinct actual
AVC inputs with different test-bar pixels. Neither boot closes the
file. Those IDRs cannot be added to the successful control.

The [error relay](../experiments/nikon-stream-boundary.md#stream-relay)
connects the observed misses to the internal request, not just
their timestamps. That every graph change must exhaust the queue
is **unverified**. The [movie owner](../experiments/nikon-stream-stop.md)
is distinct from the phase worker. Its internal key [2,5]
is a consequence of an earlier owner decision and participates
in a later STOP. The [delayed packet](../experiments/nikon-stream-wire.md)
lets the key and prepare post occur before RX but delays dispatch
until the CPU0 wait returns. There is no fixed RX-to-STOP latency.

**C1.70.** The [first key and HDMI report](../experiments/nikon-stream-order.md)
are processed in the opposite order in S. Other C1.70 guests show
that a first refusal alone does not preserve log until the second
check. This is a control-plane difference, not a consequence of
2.095 versus 1.0 modeled N-Log exposure. In the C1.70 G2 repeat the
[preview manager](../experiments/nikon-stream-cfg.md#stream-cfg-same)
already retires the stream while targeting 21 again. The display
disable comes later. The first field that necessitates this rebuild
is unknown. This compares different states, not proof of a new veto
in the newer build. No C1.70 positive transfer or physical recording
is established.

## Stage 34 · A ready card, two checks and two different clocks

**C1.62 O, confirmed in the model only.** A first rejected key
precedes the HDMI withdrawal handler. A second key arrives after
3300 falls but while 1688 and a settled log stream are still active.
The key **and** fresh upper recheck admit. [Timing and
publication](../experiments/nikon-overlap.md):

```text
qualified log → key refused → 3300 falls → key allowed → recheck → START
                                                                    │
live 1688     1 ─────────────────────────────────────────────────────┴── 1 → 0
job 9         registered mode 21 ────────────────────────────────────────────→ release
MIPU          N-Log tables ────────────────────────────────────── FE145…148 → FE155 → halt
                                                                               │
model pixels                                   W8 → IIP (W3/2D → W1) ←────────┘
                                                      ↓
guest file                      modeled AVC reads W1 → one IDR + 14 skips → MOV/FAT
```

Accepted START precedes the typed clear by 130.483 ms. Four numbered
jobs occur in that interval. None is the published source. FE155 is
later, still under the complete measured log transform. The [mode-21
registration](../experiments/nikon-job-route.md#job-route-overlap) is
not rebuilt at START. A conditional ROM history copy can explain the
observed tone retention, but not every branch input was captured.
The guest initiates shutdown without another modeled REC press.
**One distinct 8-bit image**, not continuous video or physical proof.

**C1.70 S, negative.** With the same key times, withdrawal wins,
and live log is gone before the first condition, even though its
snapshot lags. [Other timings](../experiments/nikon-producer.md)
include both early denial and direct Off admission. The [#99
gap](../experiments/nikon-producer.md#producer-gap) includes a
smaller preview. On both builds the guest cancels an outgoing
producer, not simply a menu flag. A typical later START therefore
uses new Off work, not the previously settled log configuration.

**Follow-up:** see stage 35 above for the first-key/handler order,
the source of +AC and the internal [2,5] call.
The [external reports](native-comparison.md) motivate independent
reader checks; none establishes this stock mode on hardware.

## Stage 33 · prior schedules

**Stage 33 · 26 December 2026 · Z6 II · C1.70 discovery, C1.62 verification.
Offline, original EG code.** There is an upper software decision **and**
a separate connection policy. Starting with log active is rejected;
connecting after START does not switch the recording producer. A third
mechanism defers application of the output change **during teardown**.
It does not explain the earlier refusal to connect. No physical
encoder ceiling or internal log recording has been demonstrated.

## Two inputs to the same decision

```text
saved output request ───────────────────────────┐
EDID → 4206101E → display +2D4 → +2D0 callback  │
    │                              │           │
    │                       controller 2C      │
    │                 row busy ─┘     └ ready  │
    │                 slot 5 / 45       │      │
    │                 retry ↺       3300=1 ────────┐
    │                                   │      │   │
    └── sampled display ──┐    bit 2000 / event 6  │
                          ↓             ↓      │   │
START / STOP → latch 3/5 → output builder ←────┘   │
                          │ +44 comparison         │
                 40000113 if changed               │
                 40010000 common                   │
                          ↓                        │
               resolver → pending descriptors      │
                          ↓                        │
       dirty callback → queue → scheduler gate     │
                    mask≠0: retain work            │
       owner clears 80h → direct re-entry          │
                          ↓                        │
              rule → live 16A5 / 1688 / 16BF ──────┤
                    │                              ↓
                    │                 REC snapshot + reason cache
                    ↓                       ↓              ↓
           chooser → MIPU RGB       key test → intent → upper recheck
                    ↓                                      ↓
           W8 → IIP → W1 ─── potential input ───→ START / lower AVC
                                                       ↓
                                    packets → MOV writer → virtual FAT
```

Arrows denote **dependencies, not a single successful execution**.
In particular N-Log identity at W1, a successful admission, and an
AVC read do not all come from one stock boot. The START notification
is part of preparation; the success site is later. STOP is not close.

| Transition and evidence | C1.70 / C1.62 | Limit |
|---|---|---|
| Report → display → connection: **CONFIRMED**, stock code in [slices](../experiments/nikon-output-request.md#request-connection) and [boots](../experiments/nikon-lifecycle.md#lifecycle-requests) | Same 2→1 change, command and row policy. D: 32+16 / 31+17 denied attempts in states 6+7. | Not a physical EDID or real retry frequency. |
| Owner event → build: **CONFIRMED**, [separate causes](../experiments/nikon-output-request.md#request-movie) | Same 3C/3F latches; START and STOP saved LR differ on each build. C1.62 Q can consume latch 3 before the first phase transition. | The retry is not the STOP request. No universal ordering of latch take and phase change. |
| Candidate → effective properties: **CONFIRMED**, [queue and publication](../experiments/nikon-lifecycle.md#lifecycle-gate) | Q callback in ring slot 43 / 37. Both pass the same 19 ordered entries into 216 after the mask clears. | Not a file-close callback or a general ban on changing color while recording. |
| Live properties → RGB: **CONFIRMED** for register contents. [Ordinary load controls](../experiments/nikon-lifecycle.md) and [same-RAW comparison](../experiments/nikon-live-color.md) | D: first full log set at 41.856 / 41.799 s, after all observed recording jobs. E: log registers in 485 / 484 jobs. | Pixel effects are measured in the model separately. Table hashes do not identify a frame. |
| Snapshot → REC: **CONFIRMED**, [two checks](../experiments/nikon-recheck.md) | Both: 3300 qualifies the FHD log reason 200h. Q has a brief 0/0/1/0 snapshot and 1:0 cache before 1/0/1/0 and 0:512. | An allowed cache is neither a fresh recheck nor an accepted START. This interval precedes the measured RGB upload. |
| START → live processing: **SUPPORTED** continuity, [W versus X](../experiments/nikon-start-inheritance.md#nikon-start-live) | Both: metadata copy, lower preset 1/2/0 in W; 80 refreshes and 80 initializers in the active interval and matching preview. No new wide layout commit until after STOP. | Existing Off processing, not a log START. A mandatory N-Log reset is **UNKNOWN**. No hit on the specific cold job-9 builder. |
| W8 → IIP → W1 → AVC: **SUPPORTED** intersection, [original commands](../experiments/nikon-route-scope.md), [conditional pixels](native-nlog-pixel-delivery.md) | Both: common FHD addresses, one distinct decoded log picture in the **separate** lower model session. | Supplied phase, OPEN and task turns; actual camera reads, precision, freshness and continued ownership **UNKNOWN**. |
| Packets → storage: **CONFIRMED** guest path for compatible streams, [writer](../experiments/nikon-writer-scope.md) | Admitted arms on both builds reach join and close; existing model supplies AVC. | No new log MOV. Closing does not verify time, color metadata, media bandwidth or native encoding. |

## Mode assessment · 30000/1001

[Published controls](https://onlinemanual.nikonimglib.com/z7II_z6II/en/11_connecting_to_computers_and_hdmi_devices_02.html),
[original restrictions](../experiments/nikon-recheck.md),
[34 encoder presets](../experiments/nikon-encoder-capability.md) and
[writer boundaries](internal-nlog-feasibility.md) are distinct evidence.
Output depth in the setup menu is **not** coded depth on the card.

| Layer | FHD 8-bit derivative | FHD 10-bit | UHD 8-bit derivative | UHD 10-bit |
|---|---|---|---|---|
| UI | No internal log choice | External 10 only | No internal log choice | External 10 only |
| Admission with requested HDMI 10 log | 200h before intent | Same; no independent 10-bit card switch | 800h precedes tone even for a proposed narrow derivative | Same wide-output veto |
| Lifecycle | Early denied; late applies after STOP | Same measured FHD output policy, no coded-depth test | UHD cold lifecycle untested | UHD cold lifecycle untested |
| Color | Stock log tables; levels and quantization need measurement | Tables do not establish numeric precision | FHD measurements not UHD proof | Precision and clipping unknown |
| Routing | Conditional same objects; not continuous | Wide W8, no established wide W1-to-codec path | No equivalent UHD chain established | Packing, geometry and scheduling open |
| Physical AVC | Ordinary FHD program consistent with 8-bit 4:2:0 | No demonstrated high-depth program | Ordinary UHD presets, not log proof | No demonstrated high-depth program |
| MOV | Compatible diagnostic FHD closes | Software-only wide sample control, not hardware | FHD SPS in modeled UHD is a failed control | No matching native parameter sets verified |
| Physical unknowns | Inlet format, simultaneous readers, lifetime | Also low bits through IIP and codec | Also scaling, memory and rate margins | All preceding plus sustained precision |
| Stock / engineering | **BLOCKED / PLAUSIBLE**, priority | **BLOCKED / UNKNOWN** | **BLOCKED / PLAUSIBLE**, weaker | **BLOCKED / UNKNOWN** |

No new 10-bit codec experiment: the stock configuration evidence has
not established a wider card inlet. No reason to wait for one before
investigating FHD 8-bit. An 8-bit log derivative is not the specified
10-bit HDMI output. The [external comparison](native-comparison.md)
suggests tracking each consumer separately, not importing another
camera's addresses or capabilities.

## Stage 33 prediction tested above

**Does a stock output transition ever leave the log producer settled
while the independent recording qualification is absent?** The
Q snapshot alone is a false positive: the next connection qualifies
the veto before the complete log RGB load. Start from the approved
wide Off and rejected early-log controls. Compare the reverse direction
on a ready virtual card: observe which of withdrawal of 3300, fallback
selection, RGB replacement and upper recheck wins **after** a verified
log upload. Track source and epoch through the actual refresh callback,
not a saved menu byte. First inspect the existing disconnect captures;
add only missing observer sites. A key, if handled, must pass both
checks and keep the same active tables on **fresh** jobs through
admission. If every legal path invalidates color first, identify that
first invalidating writer rather than advancing to a long movie.
A positive result would still need coherent W1 consumption, native
encoder characterization and independent pixel verification. No
hardware action is authorized by this experiment.
