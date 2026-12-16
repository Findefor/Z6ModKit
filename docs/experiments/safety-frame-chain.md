# State persistence: who completed this frame?

15 December 2026 · Z6 II · L0–L1 only · [Decision and readiness](../safety/STATUS.md)
· [State and recovery matrix](../safety/STATE_PERSISTENCE.md)
· [Per-build observations](safety-frame-chain.json).

**Yes, an old report can satisfy F14. It does not guarantee a non-skip
terminal.** In another schedule F13 reaches a non-skip terminal without
a new LV turn. With a new report just after each consumption, every
subsequent lane-3 wait through F22 returns immediately. A different
boundary occurs at F17: the guest switches from zeroing to decrementing
the pending word. Later a graph can pass the lane **without calling WAIT**.
This is not a camera reset, an observation of stale recorded video or a
guarantee of hardware behavior.

## Question and predictions

* If the report belongs to a particular frame, retaining only F12's
  second live-view (LV) interrupt should not help F14. If consuming an
  event implies a completed image, later waits and a change of scene
  should add no information. Check both propositions separately.
* If the reader realigns automatically, the one-turn displacement should
  end even under continued post-store delivery. Compare a missing report
  and a report just **before** the clear. If a level is the only memory
  of prior reports, four versus five coalesced callbacks should make no
  difference once cleared. Test both sides of the actual count branch.
* If accepting the IPCU status identifies this command, an older pending
  reply cannot complete a later request without a new reply. Withhold
  image traffic throughout this comparison.
* If discarding local state suffices, an orphan stage cannot affect a
  new STOP. If structure and decode suffice, there can be no bad picture
  or wrong audio phase at the right duration. Test these separately on
  host data, not by attributing files to the guest.

## Inputs, provenance and replay

Base `5b8266f318db3549121926c041e3510b635a64a0`, preserving `ccbe00e`.
[PR 31](https://github.com/Findefor/Z6ModKit/pull/31) merge
`7305e7938600fbc070132bcdcf473def7f6dda24` established the two command
waits. [PR 32](https://github.com/Findefor/Z6ModKit/pull/32) merge
`d06810afca58b1f14c03aed3bcee7c9d8f8a2291` established the separate
image path. [Stage 2](safety-recovery-validation.md#safety-late-event)
stopped at F13's lane completion entry. No reference was replaced.
New code and reference are pinned by the commit containing this card.

[Stock master extraction and hashes](mipu-avc-frame-identity.md#inputs-and-method)
· [Local prerequisites](../../README.md#replay-the-movie-path).
Original Thumb code, EG runtime base `0x10020000`. Code addresses below
are runtime hex; subtract the base only for module offsets. RAM, flags,
register offsets and masks are hex. Frame numbers, counts and time are
decimal. macOS arm64, Python 3.9.6, NumPy 2.0.2, Unicorn 2.1.4,
Capstone distribution 5.0.9, FFmpeg 6.0 and ffprobe 4.4.

| Build / EG module SHA-256 | Executed in separate guests | Result |
| --- | --- | --- |
| C1.70 `eg1850_mas_01700` `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` | 17 IIP + 7 IPCU schedules, 185 post-F12 graph terminals | PASS, primary |
| C1.62 `eg1850_mas_0162a` `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` | 11 IIP + 4 IPCU, 125 post-F12 terminals | PASS, confirmations and negative controls only |

The C1.62 subset is `after_clear after_store timeout_first resume18 current
change shift overlap gap four five silent delay16 pipeline drain`. All
other names below are **C1.70 only**. Matched schedules agree after
accounting for the recorded build-specific PCs. Neither host experiment
has an EG build. A run PASS means reproducibility, not acceptance of the
tested safety property.

```sh
"$py" scripts/check_safety_frame_chain.py C1.70 "$master170" --check-trace
"$py" scripts/check_safety_frame_chain.py C1.62 "$master162" --check-trace
"$py" scripts/check_safety_late_event.py C1.70 "$master170" --check-trace
"$py" scripts/check_safety_late_event.py C1.62 "$master162" --check-trace
"$py" scripts/check_safety_restart.py --trace
"$py" scripts/check_safety_av_sequence.py --trace
"$py" -m unittest discover -s tests -p 'test_safety*.py'
```

Use `--trace` instead of `--check-trace` to inspect a fresh build. The
[runner](../../scripts/check_safety_frame_chain.py) checks identities,
schedule membership, signed count decisions, PC/value pairs, wait
results, ownership, downstream results, device levels and clocks. Public
[trace and model tests](../../tests/test_safety_frame_chain.py) include
mutated observations; they do not execute the private masters.

### What the bench controls

[Continuation](../../scripts/safety_frame_chain.py) reuses the [port
fixture](avc-stop-pending.md#avc-w8-port) and [bound live
fixture](avc-stop-pending.md#avc-w8-lane3). Same profile 4, mode 6,
serialized original workers, modeled heap, synthetic sensor, virtual
interrupt and timer boundaries. Same upstream
[IPCU peer](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_dsp.c)
and [IIP model](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/iip_model.c)
at `663416a2eebf9ea67c6e4fd3bfe5e05606525975`, with the existing local
adapters and model limitations. No new firmware component. No
generation tag, guest wait result, flag, descriptor, ownership or
counter is inserted. Device events are host-scheduled, **not** predictions
of physical frequency, preemption, real latency or legal sensor cadence.

* Separate guest per schedule, **same** guest from F12 to its last frame.
  Compare the saved PR 31 steps, bus prefix and graph through F12 for
  IPCU; for IIP compare the original two LV turns, producer, request
  fingerprints, IRQ and stage 2 F13 entry including the R3 exception.
  The kernel timer and peer nanoseconds are independent. Same tick does
  not mean simultaneous work. A ready level may give a return without
  sleeping. A bypass is different: **no call**, no returned pattern.
* Beyond the previous cut, finish each real receiver and check all
  eleven graph state bytes, one terminal visit and the queue head.
  Stop at the sleep PC if a downstream TCB blocks. Resume only after
  service or observed expiry, using the saved wrapper LR, not a nested
  exception return. In image runs all three original START tasks are
  still asleep at their queue heads at each sampled terminal.
* F18 is not a ready source at the end of the supplied 18 objects.
  For F18–22 only, run one more existing factory call per frame (through
  F23), requiring exactly the preceding FIFO head to become ready.
  An exploratory reuse of the early host stack clobbered the now-live
  TCB byte at `31100A2B` (1→0); **discarded bench artifact**. Use
  only the mapped host scratch stack `3120B000` for extra factory calls;
  compare all ten worker TCB slots byte-for-byte before/after, never
  repair guest state. F23 stays active and not ready. This is a finite
  observation across an eight-row wrap, not an upper bound on delay.
* Trace: `before/bits` are group snapshots before lane and after terminal;
  `pending/final_count` are cell +90, not frame+AC. `stores90` lists
  (PC,value), `compare` lists (word,threshold). `lane4` gives the separate
  +8C word (entry, ordered stores, comparison or null, final). `down`
  lists actual extra waits (lane in column 2, return PC if parked, skip
  afterward).
  `lv` lists additional (turn, injection slot, row, W8 row word, third
  status word, total I/O, output writes, reads starting in either W8
  span, producer generation, active Y SHA-256). `descriptors` are factory
  (frame number, RAW, companion, W8 object, card, first plane), including
  the look-ahead frame. Host labels specify order, not sensor ownership.

<a id="safety-image-chain"></a>
## IIP: retained level, next wait, downstream result

`static, emulated` · **Refuted**: an image wake requires a fresh LV
turn; successful lane 3 implies a non-skip terminal; a non-skip terminal
implies fresh pixels. The two IPCU IRQs are normal in these runs.

Start with F12 waiting on mask `81000000`. The first LV report consumes
the cell +AC allowance. Hold the second level (`0,0,073C`, called T2);
F12 expires at tick 1105. F13 sends a new command and parks. Stage 2's
different T2 service positions around tick 2106 produce these continuations:

| Schedule / intervention | Lane 3 observation | Independent result |
| --- | --- | --- |
| `held`, no service | F13–17 time out. | T2 still asserted at cut. |
| `timeout_first`: expiry before IRQ, before clear | F13 timeout stands; no bit for F14, which also times out. | No later successful lane. |
| `irq_first`: service before expiry scan | F13 returns 1, F14 waits and times out. | With the producer IRQ held, **F13 skips** later. |
| `after_clear` / `after_store`: service after expiry, either side of +90 store | F13 skips. F14 enters with `63800000` and +90 **0 / 1**. Both return 1 immediately with that pattern, no T3. | Both reach 4.2, then 0.2 times out; F14 terminal skip 1. F15–17 wait again. |
| `long` / `long18`: T2 not serviced until F16 / F18 is asleep | Four / six consecutive expired lanes from F12. The single old report still wakes the selected later wait. | 0.2 times out, skip 1. No further successes. |
| `current`: as `irq_first`, but service already-held MIPU status at 0.2 | F13 finishes **before** T3; F14–22 each park for a new report. | F13 terminal skip 0, producer generation 1, no new LV or producer transfer needed for F13. |
| `shift`: also run one LV callback after every lane store from F13 | T2 satisfies F13. During F13, T3 sets the next bit. F14 consumes it without sleeping; T4 arrives after that store. F14–22 all immediate. | Ten non-skip terminals F13–22. T12 leaves its lane bit and +90=1 for a later wait; the device IRQ is clear. No autonomous realignment observed. |
| `overlap`: same through F14; move F15's new report before clear | +90 goes 1→2→0, lane bit coalesces and is cleared. F16 sleeps until T6. | No skip. Realignment depends on changed service order. |
| `gap`: omit F15's new report instead | F15 lane 3 succeeds using T4; **4.2 expires**, skip 1. F16 sleeps for T5. | Later returns resume, not proof the missing data were recovered. |

4.2 waits on `80800000`; the IIP path can also set `00800000`.
0.2 waits on `80400000`. For the serviced controls only, present the
modeled [MIPU](../../scripts/avc_w8_mipu.py) `1000` status at its own
ISR; the group receives `00400000`, not the lane bit. Later unchanged-key
callbacks have no producer transfers. A separate IIP start indication
`1,0,0`, when present before another LV, sets a different group, not
lane 3. No signal is counted twice as a different source.

**Actual bus control.** In `shift`, the extra T3/T4 have 6,630/4,935
W8 reads and 5,280/4,260 output writes. T5–T12 (F15–22) each report
completion with **zero** such reads and **zero** output writes. Other
I/O continues: 574 transactions per turn, then 819 after wrap. This
is a concrete renderer boundary, **not** a claim of a dead sensor, a
specific stale recorded frame, or absent reads by all hardware. In
`change`, relative to `current`, change synthetic scene A→B **and** gain
1→0.5 at F14. Generation 1→2, active Y digest `30696af5…`→`96858cb7…`,
F15 writes 4,260→5,280. This distinguishes changed bytes from notification;
it does not isolate a scene-only effect or prove frame ownership.

<a id="safety-counter-fork"></a>
## A second boundary: countdown, not a frame token

`static, emulated` · runtime hex; **supported for these observations**.
No result depends on setting a counter directly.

| Site | C1.70 | C1.62 |
| --- | --- | --- |
| Callback increments cell+90 | 10263D30 | 10263BF4 |
| Signed compare / decrement without lane WAIT | 10269494 / 1026949A | 10269358 / 1026935E |
| WAIT / post-clear decrement / zero store | 102694AE / 102694C8 / 102694CC | 10269372 / 1026938C / 10269390 |
| Callback increments cell+8C | 10263DDE | 10263CA2 |
| 4.2 signed compare / no-WAIT decrement | 1026A340 / 1026A346 | 1026A204 / 1026A20A |
| 4.2 post-clear decrement / zero store | 1026A3C2 / 1026A3C6 | 1026A286 / 1026A28A |
| 4.2 / 0.2 wait wrapper return | 1026A3A4 / 10269EE0 | 1026A268 / 10269DA4 |
| Terminal / IPCU reply word store | 103D32EE / 102447B6 | 103D24BE / 1024467A |

* F13–16: `arg+64` = 2–5. After lane clear the guest stores zero.
  F17–22: 6–11. The post-wait path **decrements**, even on timeout,
  before checking the returned pattern. When +90 exceeds the observed
  signed threshold 4 there is a separate decrement **without WAIT**.
  F17 is specific to these initial conditions, not a fixed camera index.
* `resume18` holds T2 through F17. At F17 the store takes 0→`FFFFFFFF`.
  F18's signed comparison waits, the old report increments to 0 and
  the guest decrements back to `FFFFFFFF`. With the independent 0.2
  service F18 does **not** skip. F19–22 park and receive one new LV
  apiece with the same 0→`FFFFFFFF` tail. Wait cadence returned;
  **counter baseline did not**. Without these new events `long18`
  instead ends at `FFFFFFFB`.
* In `overlap17`, move one report before the F17 clear rather than F15's.
  Unlike `overlap`, 1→2→**1**. F18 waits despite nonzero +90.
  In `four`, `five` and `six` deliver 4/5/6 distinct modeled LV callbacks
  in this same interval. These are deliberately exaggerated host orders,
  not a measured physical burst. The cleared bit is absent in all three.

| +90 after F17 | F18 | F19 | First new lane-3 sleep |
| --- | --- | --- | --- |
| 4 | compares 4:4, waits, then 5→4 | waits | F18 |
| 5 | compares 5:4, no WAIT, 5→4 | waits | F19 |
| 6 | compares 6:4, no WAIT, 6→5 | no WAIT, 5→4 | F20 |

No new LV is supplied in those lane-3 no-WAIT turns. 0.2 still parks
and receives its separate service. Do not equate an omitted wait with a
successful return. A later trace with no distinguishing store or actual
lane WAIT at 5:4 under these inputs would contradict the branch result.

<a id="safety-lane4-word"></a>
### Why 4.2 omits its wait one frame earlier

`static, emulated` · Same runs, separate guest writes. The 4.2 receiver
compares **cell+8C**, not +90. Its consumer runs **after** the burst
that lane 3 sees only after its own comparison. The first LV already
left +8C at 1 on entry to F13. In `timeout_first` dispatch of T2 leaves
+8C=2 even after F17 while the skipped frames never consume it.

| F17 burst | 4.2: observed comparisons and stores | Lane 3: no-WAIT frames |
| --- | --- | --- |
| `four` | F17 compares 4:4, calls WAIT and decrements to 3. | None |
| `five` | F17 compares 5:4, omits WAIT, 5→4. F18 compares 4:4, calls WAIT and decrements to 3. | F18 only |
| `six` | F17 and F18 omit WAIT, 6→5→4; F19 calls WAIT, 4→3. | F18 and F19 |

A comparison at 5:4 is not inferred from absence of a log entry: the
trace includes the actual operand pair, the distinct decrement PC, the
stored value and the absence of the corresponding WAIT service. With
`resume18` both lanes return to ordinary consumption but +8C ends at 1
while +90 ends at `FFFFFFFF`. Neither word identifies the active picture.

<a id="safety-reply-chain"></a>
## IPCU: old E4 after a new SEND

`emulated` · **Refuted**: a successful reply must be from the current
timer. These runs supply **no LV turns**. Every lane 3 times out and
every graph skips, including when the command builder succeeds.

| Schedule | E3 / E4 order and observation |
| --- | --- |
| `normal` / `silent` | Each current E3 is served. With its E4, builder 1 and one status store; ACK-only timer interruption leaves builder 0 after expiry, no store. |
| `delay14` / `delay16` | Hold F12 E4 high. E3-only timers through the selected frame prevent any newer E4. F12–13 / F12–15 time out. Dispatch the old E4 only at the parked F14 / F16 reply wait: builder 1 and status store. Later ordinary request succeeds. |
| `pipeline` | After each subsequent SEND but **before** its timer, service the preceding E4. It does not release the E3 wait. The new timer supplies E3 and leaves a new E4 pending. Every F13–22 builder succeeds with the next level still high. |
| `drain` | Same, but omit replacement E4 at F15. F15 still succeeds. F16–22 now park and consume their own replies. |
| `overwrite` | Let the next full timer fire with F12 E4 still high. Only one E4 service and one status store for F13. A zero echo does not identify which generation survived. |

`ipcu` records incoming level, dispatch before timer, generation by the
timer, level at ACK, later dispatch, builder, actual store PCs, outgoing
level. One timer per command (50,000 virtual ns); ACK-only is a deliberate
cut in that callback, not a camera setting. The interrupt bridge,
GIC and wait assumptions are inherited from PR 31. Reused request
address, differing consecutive fingerprints, and the zero reply cannot
prove any Core B execution or an operation-specific pixel result.
No branch analogous to the IIP +90 count is needed for this result.

### What actually retired

Each observed terminal loses owner mask 2 (`3→1`, `7→5` on F17/F21
when present); argument list membership `4→0`. On skip the guest clears
frame+94 (W8), +A8 (card), +AC (companion); otherwise those pointers
remain. Frame+68 and +130 stay. W8 objects and card descriptors are
distinct in the assignment ledger. RAW and companion addresses repeat
every four, W8 first planes every two. **Frame+AC is not cell+AC**.
Frame+30 stays zero at the sampled boundaries. No submitted AVC input
or connected writer here. Neither graph retirement nor address reuse
establishes the last consumer, exposure, encoded picture or file closure.

<a id="safety-host-lifetime"></a>
## Partial replacement is not cleanup (host only)

[ModelLifetimeTests](../../tests/test_safety_frame_chain.py) reuse
[Session](../../scripts/check_safety_model.py) and the [stage 2 restart
matrix](safety-recovery-validation.md#safety-restart). L1 synthetic,
not EG reset code. The earlier stale-rejection **FAIL** is unchanged:
12/96 old-token commits; purging all three locations removes that one
alias in the tested schedules.

New counterexample without a pending reply: interrupt after staging
`04`, preserving the previous committed artifact. Deliver only current
data `0A` on the next operation. Reinitialize the same session, or
recreate all volatile objects retaining only committed media: in each
case just `0A` publishes. Replace only Session while keeping the medium:
`04 0A` versus one witnessed byte. STOP detects `READBACK_MISMATCH`,
clears the stage and **preserves** the previous commit. No stale publish
in this case. A separate orderly STOP→START rejects (1,1) at (2,1);
after timeout/reinit the next request is (3,1) at tick 5 with deadline
10 and succeeds. Resetting the host objects is not an EG reboot or
evidence of survival across actual loss of power.

<a id="safety-av-sequence"></a>
## MOV: compare contents independently of sample tables

L0 synthetic artifacts, `static` observations. [Runner](../../scripts/check_safety_av_sequence.py)
· [public controls](../../tests/test_safety_av_sequence.py).
One valid control accepted, **seven decoded negatives rejected**, plus
three isolated header-duration mutations rejected. No Nikon input.
Two `--trace` outputs on this toolchain, SHA-256
`64fabe93b312a1eaa714b7688c36335ed7b9a8438bd5501505625e03a6532695`.

Each baseline has six 32×24 raw RGB24 pictures at 24 fps and 12,000
mono 48 kHz signed 16-bit samples. Distinguish eight binary label pixels
from the digest of **all other** picture bytes. Independently recover the
coded bipolar PCM pulses at `2000*i+256` and compare phase to the
actual presentation times using either identity. Missing or ambiguous
matches have no defined residual, not zero.

Parse the two sample tables and require exact shared `mdat` coverage,
track and movie durations with integer rounding. Cross-check packet
offset, size, PTS, DTS and duration with ffprobe (including grouped PCM);
strictly decode without frame-rate conversion and compare payload bytes.
Normal video PTS=DTS `0,1000,…,5000` at scale 24,000. The first six
negative rows still pass structural and demux consistency. The last
uses a deliberately invalid table, checked before any decoder inference.

| Fault | Measured discriminator; every case decodes |
| --- | --- |
| Repeat previous | IDs and bodies 0,1,1,3,4,5. Count, timing and last picture are right. |
| Drop middle | 0,1,3,4,5; 5 pictures, PCM intact. Later residuals +2,000 samples. Video header 209 vs audio 250 ticks at movie scale 1,000. |
| Fresh label, old body | Label 2 and its audio phase pass. Body is 1, not 2. Body order and sync fail. |
| Swap two pictures | 0,1,3,2,4,5 at normal times. Residuals −2,000 / +2,000 samples. |
| Nonuniform PTS | PTS[2] 2,250 not 2,000, adjacent deltas 1,250/750. Total unchanged. Residual −500 samples. |
| Audio content late | Move **samples** +400 (8⅓ ms); clocks, counts, pulse codes and total durations unchanged. Both phase checks fail. |
| Coincident timestamps | Zero delta and compensating 2,000. Demux PTS=DTS 0,1000,1000,3000,4000,5000. All six RGB pictures and all PCM bytes correct; sample-table check rejects. |

Review exposed a false positive in the first version: changing only
`mvhd` or either `tkhd` duration left samples intact. The final parser
rejects each 250→1,000,000 change. This is a small unedited, non-reordered
MOV fixture, **not** a universal file validator, compressed-video or
physical sync result. No causal link from a guest report to a host file
is claimed. A clean decode, final ID and equal lengths are insufficient.

## Acceptance and next question

**PASS within the recorded scope.** Independent Astra review (explicit
`gpt-6.3-astra`, xhigh) reproduced 14 distinct C1.70 schedules and seven
C1.62 controls in the initial review, then checked both actual WAIT call
sites in `four` and `five` on both masters and `six` on C1.70. The +8C
observer changed no earlier trace field. The public cross-build test
maps **only** the eleven reviewed PCs in their instruction fields; all
other observations in the 15 matched schedule records agree. The
reviewer independently rejected 12 corrupt mvhd/tkhd duration variants
after the fix. No guest-to-MOV link or external camera trial was reviewed
as a hardware result.

[Persistence and recovery requirements](../safety/STATE_PERSISTENCE.md)
· [External delta](../safety/Z6II_EXTERNAL_VALIDATION.md#stage-3-delta).
The guest cannot test partial hardware resets or a full second clip.
The next L1 test should isolate changes in per-output I/O after ring
wrap, holding both lane schedules fixed. Compare programmed versus
actually read W8 sources and independently marked destination content.
A stock file with independent image/audio timing witnesses would test
the file method only. Emergency recovery and restoration of per-unit state
remain **UNVERIFIED**. No hardware authorization follows.

<details>
<summary>Evidence graph: Safety: signal age, counter branches and downstream retirement through F22</summary>

<!-- research-graph -->
```json
{
  "id": "exp.safety-frame-chain",
  "label": "Safety: signal age, counter branches and downstream retirement through F22",
  "anchor": "safety-image-chain",
  "runs": {
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}
  },
  "scripts": ["scripts/check_safety_frame_chain.py","scripts/safety_frame_chain.py","scripts/check_safety_av_sequence.py","scripts/check_safety_model.py","scripts/check_safety_restart.py","scripts/check_safety_late_event.py","scripts/check_w8_lane.py","scripts/avc_w8_lane.py","scripts/check_w8_port.py","scripts/avc_w8_port.py","scripts/avc_w8_payload.py","scripts/avc_w8_irq.py","scripts/w8_ipcu_model.py","scripts/trace_resource50.py","scripts/check_w8_raw.py","scripts/avc_w8_prepared.py","scripts/avc_w8_companion.py","scripts/avc_w8_raw.py","scripts/avc_w8_holder.py","scripts/check_surface_producer.py","scripts/compare_hdmi_card.py","scripts/check_w8_admission.py","scripts/avc_w8_admit.py","scripts/avc_w8_wake.py","scripts/avc_w8_metadata.py","scripts/avc_w8_property.py","scripts/trace_card_controller.py","scripts/avc_w8_graph.py","scripts/avc_w8_lifetime.py","scripts/avc_w8_restart.py","scripts/avc_w8_refill.py","scripts/avc_w8_status.py","scripts/avc_w8_retire.py","scripts/avc_w8_mipu.py","scripts/avc_w8_owner.py","scripts/avc_w8_crop.py","scripts/check_pool_origin.py","scripts/movie_worker_resources.py","scripts/check_frontend_model_writer.py","scripts/movie_chroma_stock.py","scripts/avc_producer_stream.py","scripts/avc_producer_config.py","scripts/movie_iip_model.py","scripts/trace_mipu_image_wait.py","scripts/trace_frame_identity.py","scripts/check_avc_pixels.py","scripts/avc_pixel_model.py","scripts/avc_pixel_planes.py","scripts/avc_pixel_request.py","scripts/check_movie_file.py","scripts/movie_file_backend.py","scripts/verify_movie_file.py","scripts/movie_mode2_upper.py","scripts/movie_mode2_work.py","scripts/movie_tail_inventory.py","scripts/check_avc_output.py","scripts/avc_output_source.py","scripts/check_movie_jpeg_consumer.py","scripts/movie_jpeg_consumer.py","scripts/check_movie_teardown.py","scripts/movie_mux_worker.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_card_format.py","scripts/trace_iip_completion.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py"],
  "conditions": "Independent mode-6 FIFO runs from the original held IIP or IPCU prefix; scheduled callbacks, guest expiry and additional factory calls. C1.70 24 schedules; C1.62 15 controls.",
  "limits": "No Core B program, full camera reset, physical timing, last use, connected file or hardware acceptance. Host-only AV and restart controls are separate, not EG runs.",
  "nodes": [
    {"id":"object.safety-aux-decrement","label":"4.2 decrements cell+8C without a WAIT","anchor":"safety-lane4-word","space":"runtime-code","addresses":{"C1.70":"0x1026A346","C1.62":"0x1026A20A"}},
    {"id":"claim.safety-aux-count","label":"The F17 burst of five trips the separate 4.2 threshold at cell+8C on F17, while lane 3 omits WAIT on F18. Four trips neither threshold.","anchor":"safety-lane4-word","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"object.safety-pending-decrement","label":"Lane 3 decrements cell+90 after WAIT and clear when arg+64 exceeds 5","anchor":"safety-counter-fork","space":"runtime-code","addresses":{"C1.70":"0x102694C8","C1.62":"0x1026938C"}},
    {"id":"object.safety-pending-no-wait","label":"Lane 3 decrements cell+90 without calling WAIT above the signed threshold","anchor":"safety-counter-fork","space":"runtime-code","addresses":{"C1.70":"0x1026949A","C1.62":"0x1026935E"}},
    {"id":"claim.safety-f14-carry","label":"With only the old T2 level served on opposite sides of the F13 +90 store, F14 returns immediately at +90 zero or one; 0.2 still times out and the graph skips.","anchor":"safety-image-chain","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.safety-f22-shift","label":"T2 can serve F13 without another LV turn. Post-store reports sustain a displacement through F22; a pre-clear overlap realigns waits at F16, while a gap costs a downstream skip.","anchor":"safety-image-chain","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.safety-signal-freshness","label":"Every non-skip terminal requires new W8 reads and output writes. All eight shifted turns F15–22 report zero of both, despite other modeled I/O.","anchor":"safety-image-chain","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.safety-counter-recovery","label":"Renewed one-for-one LV service after six lane timeouts returns +90 to zero. F17 decrements zero; F18–22 each end at FFFFFFFF despite non-skip terminals.","anchor":"safety-counter-fork","evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"claim.safety-counter-threshold","label":"After F17 coalescence with no lane bit left, +90=4 parks F18 but 5 decrements without calling WAIT. Both are distinct from an immediate successful WAIT.","anchor":"safety-counter-fork","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.safety-counter-six","label":"After six modeled pre-clear reports at F17 the lane omits WAIT twice before sleeping at F20. No measured hardware cadence.","anchor":"safety-counter-fork","evidence":["static","emulated"],"hypothesis":"supported","builds":["C1.70"]},
    {"id":"claim.safety-ipcu-relay","label":"A held F12 E4 can complete F16 after four reply timeouts. Alternating service after SEND and before the next timer sustains displacement to F22; omitting replacement at F15 drains it.","anchor":"safety-reply-chain","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.safety-chain-owner","label":"Both skip and non-skip terminals clear owner mask 2. Only skip clears the three frame pointers here; surviving addresses and distinct W8 objects do not identify generation.","anchor":"safety-reply-chain","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"condition.safety-chain","label":"Controlled callbacks on an incomplete renderer. No autonomous sensor cadence, connected movie, last owner, physical reset or second full clip.","anchor":"safety-image-chain"},
    {"id":"condition.safety-orphan","label":"Host-only Session control: replacing the local session while retaining an orphan stage fails readback without any stale reply. Not an EG or card restart.","anchor":"safety-host-lifetime"},
    {"id":"condition.safety-av-witness","label":"Host-only RGB/PCM MOV: seven decodable negatives and three isolated duration changes rejected. No EG video or in-camera timing link.","anchor":"safety-av-sequence"},
    {"id":"question.safety-restart-scope","label":"Which components, in-flight work, pending flags, backing bytes and per-unit state can be independently verified across a defined Z6 II restart?","anchor":"safety-host-lifetime","evidence":["unverified"],"hypothesis":"open","builds":["C1.70"]},
    {"id":"question.safety-av-provenance","label":"Can an unaltered stock clip with independent per-picture and audio witnesses establish continuity beyond valid timing tables, decode count and labels?","anchor":"safety-av-sequence","evidence":["unverified"],"hypothesis":"open","builds":["C1.70"]},
    {"id":"question.safety-downstream-account","label":"After ring wrap, which modeled output writes and later owners can independently be tied to each request with both lane schedules held fixed?","anchor":"safety-counter-fork","evidence":["unverified"],"hypothesis":"open","builds":["C1.70"]}
  ],
  "edges": [
    ["claim.safety-aux-count","depends_on","object.safety-aux-decrement"],
    ["claim.safety-aux-count","depends_on","claim.safety-counter-threshold"],
    ["claim.safety-aux-count","limited_by","condition.safety-chain"],
    ["question.safety-downstream-account","depends_on","claim.safety-aux-count"],
    ["exp.safety-frame-chain","depends_on","exp.safety-late-event"],
    ["exp.safety-frame-chain","depends_on","exp.avc-w8-port"],
    ["exp.safety-frame-chain","depends_on","exp.avc-w8-lane3"],
    ["claim.safety-f14-carry","depends_on","claim.safety-f13-order"],
    ["claim.safety-f14-carry","depends_on","claim.safety-f13-count"],
    ["claim.safety-f22-shift","depends_on","claim.avc-w8-lane3-late"],
    ["claim.safety-f22-shift","depends_on","claim.safety-f13-order"],
    ["claim.safety-signal-freshness","depends_on","claim.safety-f22-shift"],
    ["claim.safety-counter-recovery","depends_on","object.safety-pending-decrement"],
    ["claim.safety-counter-threshold","depends_on","object.safety-pending-no-wait"],
    ["claim.safety-counter-threshold","depends_on","object.safety-pending-decrement"],
    ["claim.safety-counter-six","depends_on","claim.safety-counter-threshold"],
    ["claim.safety-ipcu-relay","depends_on","claim.avc-w8-port-late"],
    ["claim.safety-chain-owner","depends_on","claim.avc-w8-last-owner"],
    ["question.safety-downstream-account","depends_on","claim.safety-counter-threshold"],
    ["question.safety-downstream-account","depends_on","claim.safety-chain-owner"],
    ["question.safety-downstream-account","depends_on","claim.safety-signal-freshness"],
    ["question.safety-restart-scope","depends_on","question.safety-partial-restart"],
    ["question.safety-restart-scope","depends_on","question.safety-recovery"],
    ["question.safety-restart-scope","depends_on","claim.safety-ipcu-relay"],
    ["question.safety-restart-scope","depends_on","claim.safety-counter-recovery"],
    ["question.safety-restart-scope","depends_on","claim.avc-w8-restart"],
    ["question.safety-restart-scope","depends_on","claim.avc-w8-disposal"],
    ["question.safety-av-provenance","depends_on","claim.safety-mov-decode"],
    ["question.safety-av-provenance","depends_on","claim.safety-mov-marker"],
    ["question.safety-av-provenance","depends_on","claim.safety-signal-freshness"],
    ["question.safety-av-provenance","limited_by","condition.safety-av-witness"],
    ["question.safety-restart-scope","limited_by","condition.safety-orphan"],
    ["question.safety-restart-scope","limited_by","condition.safety-chain"],
    ["claim.safety-f14-carry","limited_by","condition.safety-chain"],
    ["claim.safety-f22-shift","limited_by","condition.safety-chain"],
    ["claim.safety-signal-freshness","limited_by","condition.safety-chain"],
    ["claim.safety-counter-recovery","limited_by","condition.safety-chain"],
    ["claim.safety-counter-threshold","limited_by","condition.safety-chain"],
    ["claim.safety-counter-six","limited_by","condition.safety-chain"],
    ["claim.safety-ipcu-relay","limited_by","condition.safety-chain"],
    ["claim.safety-chain-owner","limited_by","condition.safety-chain"]
  ]
}
```

</details>
