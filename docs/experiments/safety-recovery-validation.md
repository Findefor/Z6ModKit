# Recovery validation: does success belong to this operation?

15 December 2026 · Z6 II · [Decision](../safety/STATUS.md) ·
[External evidence and requests](../safety/Z6II_EXTERNAL_VALIDATION.md).
**NO-GO** for modifications. No discovery, physical operation, installation
or execution of third-party firmware. These checks do **not** join the IIP
guest, a restarting host session and a MOV writer into one execution.

## Question and predicted outcomes

Can we distinguish an old completion, apparently successful publication or a
stale last frame from success of **the current** operation?

* If a wake requires a new live-view (LV) turn, the old IRQ cannot satisfy
  an already sleeping F13. If expiry and delivery commute, reversing their
  order at the same tick cannot change the result. If notification and
  pending count are interchangeable, they should not diverge across the
  store that resets the count.
* If local reinitialization is sufficient, retained messages cannot win a
  new request. If cached readback establishes persistence, all successful
  reads should survive reopening without any change to a separate witness.
* If 15 decoded frames prove integrity, neither substituting the last
  sample, perturbing timing nor overrunning the file boundary can yield
  15 decoded frames in a rejected MOV. Verify visible content separately
  using a last-frame marker, not just an ID or a gray picture.

## Inputs and method

Base `ccbe00e17287fa787b70dc7bf660ac77157220ff` on top of
[PR #32](https://github.com/Findefor/Z6ModKit/pull/32). New runners and
observations are pinned by the commit containing this card. No prior
reference changed. [Package, extraction and module provenance](mipu-avc-frame-identity.md#inputs-and-method);
verified stock EG masters, ARM Thumb, runtime base `0x10020000`.
[Existing local inputs](../../README.md#replay-the-movie-path), including
the [pinned IPCU source](avc-stop-pending.md#avc-w8-port) for the lane replay.
macOS arm64; Python 3.9.6, NumPy 2.0.2, Capstone distribution 5.0.9,
Unicorn 2.1.4, FFmpeg 6.0 and ffprobe 4.4.

| Build and EG SHA-256 | Five F13 schedules | Original writer + file controls | External identity |
| --- | --- | --- | --- |
| C1.70 `eg1850_mas_01700` `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` | PASS | PASS | PASS, input only |
| C1.62 `eg1850_mas_0162a` `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` | PASS, confirmation | PASS, regression | Not applicable |

```sh
"$py" scripts/check_safety_late_event.py C1.70 "$master170" --check-trace
"$py" scripts/check_safety_movie_integrity.py C1.70 "$master170" --check-trace
"$py" scripts/check_safety_late_event.py C1.62 "$master162" --check-trace
"$py" scripts/check_safety_movie_integrity.py C1.62 "$master162" --check-trace
"$py" scripts/check_safety_restart.py --trace
"$py" scripts/check_safety_external.py "$soak100" "$variants_try" --master-170 "$master170"
"$py" -m unittest discover -s tests -p 'test_safety*.py'
```

Use `--trace` instead of `--check-trace` for one guest report. Do not
update a reference until the first divergent observation is explained.
[Public report pins](../safety/Z6II_EXTERNAL_VALIDATION.md#l0-cross-checks-not-more-boot-trials).
The synthetic restart runner needs neither report nor master.

<a id="safety-late-event"></a>
## F13 already waiting: expected and observed

[Runner](../../scripts/check_safety_late_event.py) · [trace](safety-late-event.json).
[PR #32](avc-stop-pending.md#avc-w8-lane3) already showed a delayed live
report **before** F13 SEND can pre-signal the lane. Its other, ACK-only
IPCU schedules showed an old command reply being accepted separately.
Here `ParkedLane.follow_next` continues the **held** path, not either
substitution: F12 times out and reaches its terminal; F13 has its own
SEND, ACK and reply, and sleeps on lane 3 with the relevant bit clear.
The same second IIP level is still high. There is no third LV callback.

Fresh guest per schedule; mode 6 profile 4, synthetic scene and FE inputs,
scheduled workers, pinned peripheral model `663416a2eebf9ea67c6e4fd3bfe5e05606525975`
and existing image patches, MIPU IRQ held. The runner compares the setup,
payloads, workers, producer, two LV turns (25,080 model transfers), initial
interrupts, expiry, F12 graph observations and F13 packet/park with the
[prior trace](avc-w8-lane3.json). No counter, flag, reply result or frame
is inserted at the tested wait. The observer chooses dispatch order,
saves/restores CPU context around the existing ISR adapter and uses
the original timeout and wait return path. These are **conditional
schedules**, not measured latency or evidence the physical CPU can
take an interrupt at every chosen instruction.

At tick 1105 F13 is parked (state 2); still waiting at 2105, due at
2106. The parked `FFCE0000` slot is **not** yet a completed timeout.
Group cell +AC (initial qualifying reports to skip) is already 0
throughout; +90 is the separate pending count. Neither is the host
policy epoch. F13 starts with group `62800000`, +90 = 0, output mask
`81000000`, pending device status `(0,0,073C)`. Words are hex, ticks
and counts decimal. The last observation is at graph completion **entry**,
not the F13 terminal or an AVC submission.

| At tick 2106, same withheld second level | Wait return / output | Skip | Final group / +90 | Device level |
| --- | --- | ---: | --- | ---: |
| `held`, do not service | 0 / `81000000` | 1 | `62800000` / 0 | 1 |
| `irq_first`, service before timeout scan | 1 / `63800000` | 0 | `62800000` / 0 | 0 |
| `timeout_first`, service after scan, before resume | 0 / `81000000` | 1 | `62800000` / 0 | 0 |
| `after_clear`, after group clear, before +90 store | 0 / `81000000` | 1 | `63800000` / 0 | 0 |
| `after_store`, one guest instruction later | 0 / `81000000` | 1 | `63800000` / 1 | 0 |

**Supported, `static` + `emulated`.** The old IRQ can wake the sleeping
next frame. After expiry the same ISR still sets the bit and increments
+90 but cannot retroactively change the timeout result. The first two
serviced cases finish with identical flags, counters and IRQ status but
opposite returns. The last two retain the same set bit with different
counts. Checking only end flags or only +90 loses information. Across
the delivery comparisons the job-8 path matches PR #32. Besides time,
job 9's live R3 is 128 rather than 0 at seven logged PCs for the two
pre-resume deliveries; the trace records it, not a causal attribution.

| Build | Wait call → resume PC | +90 zero store PC (file offset) → next PC |
| --- | --- | --- |
| C1.70 | `102694AE → 102694B2` | `102694CC` (`2494CC`) → `102694CE` |
| C1.62 | `10269372 → 10269376` | `10269390` (`249390`) → `10269392` |

Both stores statically decode to `STR r7,[r5,#0x2c]`. At that PC R5 is
group cell +64 hex and R7 = 0. A new qualifying turn, changed prefix,
nonmatching IRQ path, identical returns on reversed order or equal +90
after the last pair would invalidate the corresponding result. **Open:**
does another original wait consume the residual bit before it is cleared?
No F14 consumption, peer reset, actual Core B program, fresh W8 generation,
recorded frame or physical fault is established.

<a id="safety-restart"></a>
## Partial restart and persistence — synthetic only

[Policy from stage 1](../safety/FAILURE_SCENARIOS.md) ·
[Matrix runner](../../scripts/check_safety_restart.py) ·
[public falsifiers](../../tests/test_safety_validation.py).
No model-specific firmware version, protocol, hardware timing, or
probability is attached to these rows. The trace contains the before
and after observations, deliveries and actual result for each case.

1. The original host `Session` times out after five virtual ticks with
   token (1,1) and the previous artifact intact. Keep the epoch and
   reinitialize, or lose it by recreating only the local session.
   Leave one old response at the peer, in transit or in the inbox.
   Vary three independent purges and old-first vs fresh-first:
   3 × 2⁵ = 96 orderings. With gain 2 the old input `02` gives `04`;
   the current `05` should give `0a`. **84 current, 12 stale**, all
   locally COMMITTED. None of the 48 epoch-preserving schedules was
   stale. Exactly four stale cases per location: epoch
   lost, that location survives, old arrives first. Readback validates
   bytes accepted by the session, not their origin. Clearing only the
   inbox fails if the old response arrives later from the link.
2. **Controls.** Preserving the epoch rejects the old token; purging
   every location and delivering fresh data works in this closed model.
   With all purged and no fresh delivery, IPC_TIMEOUT, no publication.
   Deliberately attach old data to a *fresh* (2,1) token: stale `04`
   still commits. Message correlation and payload freshness differ.
   Any retained-token acceptance across unequal epochs would falsify
   the first control. Protection after epoch loss remains **FAIL**.
3. **Durability.** A separate mutable four-byte medium starts at `abcd`
   with a synthetic adjacent witness `unit`. Stage `WXYZ`, independently
   vary the return status, every subset of four durable byte changes and
   one witness disturbance. Drop the cache and reopen. All 64 cached
   views match the request. **Per status**, 2 old, 28 mixed, 2 new;
   only one new with intact witness. Even an error can leave exact new
   data. This tests an observer against explicitly injected outcomes,
   not the probability of tearing, a media protocol or an EG writer.
   An unchanged medium or corrupt witness accepted as exact fails the
   oracle. The previous atomic `MemoryMedia.publish` is unchanged.

Two full `--trace` runs: identical SHA-256
`6afd71e1c7e29efa56bd0e36ff07b9eb35fd2720e576ecd442e4b37b1fa82c06`.
**Relation to PR #32:** the shared risk is confusing completion with
generation. The synthetic failure needs token reuse; the F13 result
needs neither a reset nor a demonstrated token. They do not prove each
other's mechanism. Require evidence of quiescence across producer,
transit and consumer, plus an independent payload witness. Which domains
actually survive a Z6 II partial restart is **unverified**.

<a id="safety-movie-integrity"></a>
## MOV: content, timing and extents after faults

[Runner](../../scripts/check_safety_movie_integrity.py) ·
[trace](safety-movie-integrity.json) · [parser tests](../../tests/test_safety_movie_integrity.py).
The [stage 1 input and write boundaries](hardware-safety-recovery.md#inputs-and-method)
are unchanged. Run five fresh `movie.execute` guests per build.
All ten file digests match the accepted control/cuts; 15 synthetic
AVC units admitted, writer latch and phase 10 = 1 for the cuts, 0
for control, local close 0 in all five. No camera filesystem or physical
codec. The remaining cases change **temporary copies only**. They are
falsifiers of a file check, not observed faults produced by Nikon code.

Check top-level layout and actual EOF, expand `stsz`, `stsc` and `stco`/`co64`
to consecutive ranges within the finalized `mdat`, then measure declared
frames, duration and time base, every demuxed PTS/DTS/duration and sample
hash against the independent input order. Decode strictly with FFmpeg
`-xerror` and no frame duplication; compare every decoded YUV420p hash.
This is the single-track 3840×2160 all-intra fixture: PTS = DTS =
index × 1001, duration 1001 per sample, 15,015 ticks at 30,000 Hz.
The range test alone is not a timeline test. A known-offset comparison
can identify surviving bytes even when no MOV can be opened; it is **not**
recovery. A missing measurement (—) is not zero.

| Case | Packets / decoded | Last PTS = DTS / duration | Last coded identity, physical file result | Complete |
| --- | --- | --- | --- | --- |
| Full control | 15 / 15 | 14014 / 1001 | IDs 0…14, all exact, EOF 617290 | PASS |
| Last byte missing | 15 / — | 14014 / 1001 | 14 exact, final NAL 1 byte short, strict decode fails, unfinalized size | FAIL |
| Last sample missing | 14 / 14 | 13013 / 1001 | IDs 0…13; declaration still 15; clean decode, extents short | FAIL |
| 4/8 size rewrite | — / — | — | No `moov`, all 15 exact samples including 14 at known media offsets | FAIL |
| 0-byte prefix | — / — | — | Same media without header; same unavailable fields | FAIL |
| Host: substitute tail | 15 / 15 | 14014 / 1001 | IDs 0…13,13; geometry and gray pixels pass | FAIL |
| Host: `stts` delta 1002 | 15 / 15 | 14028 / 987 | IDs 0…14; last duration clipped by demux, header still 15015 | FAIL |
| Host: `mdat` +8 | 15 / 15 | 14014 / 1001 | IDs 0…14; declared end 617298 > 617290 despite successful demux | FAIL |

**Refuted:** even the right count and matching gray decoded pixels do
not establish integrity. Wrong identity, wrong time and invalid physical
bounds are three independent reasons to reject. The control must pass
and each mutation fail on its intended axis; extra rejection by another
tool version is a trace change to investigate.

<a id="safety-movie-marker"></a>
### Does the last picture itself match?

A direct variable-length marker input stopped at the existing equal-size
guest observer assertion on C1.70. This is a **fixture limit**, not a
firmware rejection. We left the observer intact. Instead two temporary
**host MOVs** use a variable `stsz` in existing header padding, adjusted
`mdat` length, unchanged first 14 samples, and final ID 14 with an
I_PCM bottom-right 16×16 tile. Both are 617675 bytes with valid ranges,
15 packets and decodes, last packet 32799 bytes at 584876, PTS/DTS
14014 and duration 1001. Independently construct the expected pixel
plane, luma 160 on the tile, 128 elsewhere, chroma 128. The marked
picture matches (`721b95ca…76bb`); the neutral substitute does not
(`dcce5c11…fd82`). The latter is a deliberate negative, not an observed
stale exposure. These checks do not generalize to arbitrary MOVs,
reordering, audio, split takes or undocumented capture provenance.

<a id="safety-external-identity"></a>
## C1.70 external record — provenance is not reproduction

**L0 PASS, `static`, input extent only.** The [local digest and report
checks](../safety/Z6II_EXTERNAL_VALIDATION.md#l0-cross-checks-not-more-boot-trials)
match xioi's reported raw digest over the 38,750,136-byte prefix,
not the whole 38,750,138-byte master. The graph's C1.70 run refers to
this comparison, **not** a run of xioi or a camera. The October lab
report scores are reproducible at >30, not at README >50. Neither
criterion is a physical boot or a reset-domain test. [Z5 issue #2](https://github.com/WonderLantern/z5-sapp-rescue/issues/2#issuecomment-7705028456)
is an unverified Z6 II assertion, not a matched result on C1.70.

<a id="safety-external-video"></a>
### Open transfers to the recording research graph

Attribution: [xioi `master@caa77dd640298dc07d133092fcc047db68e7e192`](https://github.com/xioi/z6iifw_patch/tree/caa77dd640298dc07d133092fcc047db68e7e192).
[Per-claim sources, historical failures and module boundaries](../safety/Z6II_EXTERNAL_VALIDATION.md#xioi-observed-failures-and-feature-specific-boundaries).
These are `records` of **open questions**, not `supports` edges from a
successful guest run. No external clips were independently inspected here.

| Reported subject | Separating check still needed |
| --- | --- |
| `hardware-reported` ZRV v13: both repeated source bitstreams and missing timeline positions | [Compare recorded ordinals, distinct payloads, exported copies and timed audio](zrv-export-manifest.md); a repeated export cannot identify a new exposure. |
| `hardware-reported` continuous RAW12 in selected modes; other historical runs froze or restarted | Match artifact, mode, original records, full-frame hashes, gaps, tail and repeated STOPs. A file alone does not establish stability. |
| `static` effective RAW10: discard two low bits of RAW12 before 12-bit coding | Compare declared vs effective precision and decoded ramps. Neither native sensor RAW10 nor internal 10-bit AVC/N-Log follows. |
| `hardware-reported` Waveform in rear-LCD photo/video views | Match known brightness, update generation and stale/disabled controls. Not EVF, calibrated clipping or actual encoded pixels. |
| `hardware-reported` MOV/MP4 orientation and **separately** ZRV ZEI1 EI400 → Python DNG +2 EV | Verify track matrices per segment vs unchanged pixels; compare absent, valid and inconsistent EI fields across converter versions. Not radiometric calibration or a Rust hardware run. |

## Critical acceptance

Independent `gpt-6.3-astra` (xhigh) replayed all ten parked-wait schedules
with TCB observation and an additional +90 write hook. The pre-IRQ task
was still blocked in `irq_first` and already runnable in `timeout_first`.
The last pair showed +90 writes 1→0 vs 0→1. Both traces matched. All ten
accepted movie hashes and statuses matched; independent YUV comparison
of the equal-size host pair found exactly 256 changed luma values in the
last 16×16 tile. The reviewer also checked 96+2 restart cases, 64 byte
states, both lab score thresholds and the C1.70 prefix digest. **PASS
within L0–L1**. The reviewer did not repeat the online source review or
any hardware trial. [Run status and checks](../safety/STATUS.md).

## Next step

Advance the **unchanged** post-clear and post-store states to the next
original lane wait, with no new LV turn vs one identifiable new turn.
Track the wait result, residual notification, payload generation and
which owners remain; stop at any unmodeled dependency. Separately seek
[matched independent recovery evidence](../safety/Z6II_EXTERNAL_VALIDATION.md#evidence-required-before-reconsidering-no-go).
Neither a correct movie nor a quiet peer proves it is safe to modify a body.

<details>
<summary>Evidence graph: Safety: old IIP report at the already parked F13 timeout</summary>

<!-- research-graph -->
```json
{
  "id": "exp.safety-late-event",
  "label": "Safety: old IIP report at the already parked F13 timeout",
  "anchor": "safety-late-event",
  "runs": {
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}
  },
  "scripts": ["scripts/check_safety_late_event.py","scripts/check_w8_lane.py","scripts/avc_w8_lane.py","scripts/check_w8_port.py","scripts/avc_w8_port.py","scripts/avc_w8_payload.py","scripts/avc_w8_irq.py","scripts/w8_ipcu_model.py","scripts/trace_resource50.py","scripts/check_w8_raw.py","scripts/avc_w8_prepared.py","scripts/avc_w8_companion.py","scripts/avc_w8_raw.py","scripts/avc_w8_holder.py","scripts/check_surface_producer.py","scripts/compare_hdmi_card.py","scripts/check_w8_admission.py","scripts/avc_w8_admit.py","scripts/avc_w8_wake.py","scripts/avc_w8_metadata.py","scripts/avc_w8_property.py","scripts/trace_card_controller.py","scripts/avc_w8_graph.py","scripts/avc_w8_lifetime.py","scripts/avc_w8_restart.py","scripts/avc_w8_refill.py","scripts/avc_w8_status.py","scripts/avc_w8_retire.py","scripts/avc_w8_mipu.py","scripts/avc_w8_owner.py","scripts/avc_w8_crop.py","scripts/check_pool_origin.py","scripts/movie_worker_resources.py","scripts/check_frontend_model_writer.py","scripts/movie_chroma_stock.py","scripts/avc_producer_stream.py","scripts/avc_producer_config.py","scripts/movie_iip_model.py","scripts/trace_mipu_image_wait.py","scripts/trace_frame_identity.py","scripts/check_avc_pixels.py","scripts/avc_pixel_model.py","scripts/avc_pixel_planes.py","scripts/avc_pixel_request.py","scripts/check_movie_file.py","scripts/movie_file_backend.py","scripts/verify_movie_file.py","scripts/movie_mode2_upper.py","scripts/movie_mode2_work.py","scripts/movie_tail_inventory.py","scripts/check_avc_output.py","scripts/avc_output_source.py","scripts/check_movie_jpeg_consumer.py","scripts/movie_jpeg_consumer.py","scripts/check_movie_teardown.py","scripts/movie_mux_worker.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_card_format.py","scripts/trace_iip_completion.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py"],
  "conditions": "Continue the held lane-3 path through F12 expiry and F13 fresh command exchange. Vary ISR delivery at tick 2106 with two LV turns.",
  "limits": "Scheduled ISR boundaries, no third LV, no physical preemption, reset, F14, Core B program or connected movie. Separate host restart matrix has no EG build.",
  "nodes": [
    {"id":"object.safety-f13-store","label":"F13 store zero to group cell +90 after group clear","space":"runtime-code","addresses":{"C1.70":"0x102694CC","C1.62":"0x10269390"}},
    {"id":"claim.safety-f13-order","label":"The old second IIP IRQ can wake an already parked F13 before expiry scan. After the scan the same serviced level leaves the same final flags but the timeout stands.","anchor":"safety-late-event","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.safety-f13-count","label":"A set lane bit requires a nonzero +90 at completion entry. The after-clear schedule leaves the bit set with +90 zero; one instruction later delivery leaves +90 one.","anchor":"safety-late-event","evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"condition.safety-schedule","label":"Modeled old IIP level, fresh F13 IPCU exchange. Neither lost epoch nor physical reset; +AC and +90 are not generation tokens."},
    {"id":"question.safety-partial-restart","label":"Which producer, transit and inbox states survive a Z6 II partial restart? A synthetic epoch loss and a no-reset late IRQ are different mechanisms.","anchor":"safety-restart","builds":["C1.70"],"evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["exp.safety-late-event","depends_on","exp.avc-w8-lane3"],
    ["claim.safety-f13-order","depends_on","claim.avc-w8-lane3-late"],
    ["claim.safety-f13-order","limited_by","condition.avc-w8-lane3"],
    ["claim.safety-f13-count","depends_on","object.safety-f13-store"],
    ["claim.safety-f13-count","limited_by","condition.safety-schedule"],
    ["question.safety-partial-restart","depends_on","claim.safety-f13-order"],
    ["question.safety-partial-restart","depends_on","claim.avc-w8-port-late"],
    ["question.safety-partial-restart","depends_on","question.safety-recovery"],
    ["question.safety-partial-restart","limited_by","condition.safety-schedule"]
  ]
}
```

</details>

<details>
<summary>Evidence graph: Safety: short MOVs, sample order, timing, physical extent and last picture</summary>

<!-- research-graph -->
```json
{
  "id": "exp.safety-movie-integrity",
  "label": "Safety: short MOVs, sample order, timing, physical extent and last picture",
  "anchor": "safety-movie-integrity",
  "runs": {
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}
  },
  "scripts": ["scripts/check_safety_movie_integrity.py","scripts/check_movie_short_write.py","scripts/check_movie_file.py","scripts/movie_file_backend.py","scripts/verify_movie_file.py","scripts/movie_mode2_upper.py","scripts/movie_mode2_work.py","scripts/movie_tail_inventory.py","scripts/check_avc_output.py","scripts/avc_output_source.py","scripts/check_movie_jpeg_consumer.py","scripts/movie_jpeg_consumer.py","scripts/check_movie_teardown.py","scripts/movie_mux_worker.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_card_format.py","scripts/trace_iip_completion.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py","scripts/trace_frame_identity.py"],
  "conditions": "Five guest writer replays per build, all file hashes compared with stage 1. Three mutations and a marked/neutral pair made on host copies only.",
  "limits": "Single-track gray synthetic IDRs, explicit guest short counts. Host mutations do not establish guest corruption, image provenance, physical storage or recovery.",
  "nodes": [
    {"id":"claim.safety-mov-tail","label":"One-byte cut leaves 15 timed packets but only 14 exact complete samples. Whole-sample cut ends at ID 13; both header-loss cases have all 15 sample bytes but no demuxed timeline.","anchor":"safety-movie-integrity","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.safety-mov-decode","label":"Fifteen decoded gray pictures guarantee a correct MOV. Three host derivatives of the guest control pass that count despite a duplicate last ID, wrong timing or mdat beyond EOF.","anchor":"safety-movie-integrity","evidence":["static"],"hypothesis":"refuted"},
    {"id":"claim.safety-mov-marker","label":"Two equal-length host derivatives with identical packet times and final ID 14 decode different last 16x16 tile contents. Only one matches the independent image witness.","anchor":"safety-movie-marker","evidence":["static"],"hypothesis":"supported"},
    {"id":"condition.safety-mov-oracle","label":"Guest output versus deliberately changed copies: exact compressed and pixel witnesses are for this fixture only. No claim of a physical stale exposure or recovered take."}
  ],
  "edges": [
    ["exp.safety-movie-integrity","depends_on","exp.safety-short-write"],
    ["claim.safety-mov-tail","depends_on","claim.safety-short-write"],
    ["claim.safety-mov-tail","limited_by","condition.safety-file-only"],
    ["claim.safety-mov-decode","depends_on","claim.movie-file-saved"],
    ["claim.safety-mov-decode","limited_by","condition.safety-mov-oracle"],
    ["claim.safety-mov-marker","depends_on","claim.movie-file-saved"],
    ["claim.safety-mov-marker","limited_by","condition.safety-mov-oracle"]
  ]
}
```

</details>

<details>
<summary>Evidence graph: Safety: C1.70 stock input comparison and open external reports</summary>

<!-- research-graph -->
```json
{
  "id": "exp.safety-external-identity",
  "label": "Safety: C1.70 stock input comparison and open external reports",
  "anchor": "safety-external-identity",
  "runs": {
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}
  },
  "scripts": ["scripts/check_safety_external.py"],
  "conditions": "L0 only: verified full C1.70 master then compared the reported raw extent. Rescored the two pinned lab reports without running upstream programs.",
  "limits": "PASS is a digest comparison, not device execution. Questions record external reports, not locally reproduced camera runs. No attribution to C1.62.",
  "nodes": [
    {"id":"claim.safety-xioi-input","label":"The first 38750136 bytes of the verified C1.70 EG master match the xioi raw SHA-256. The full master is two bytes longer.","anchor":"safety-external-identity","evidence":["static"],"hypothesis":"supported"},
    {"id":"condition.safety-attribution","label":"Author reports and historical module configurations only. No external feature, physical restart or emergency recovery was independently reproduced."},
    {"id":"question.safety-zrv","label":"xioi ZRV v13 reports repeated bitstreams and gaps. Which positions are captured payloads, exported copies or missing exposures?","anchor":"safety-external-video","builds":["C1.70"],"evidence":["hardware-reported","unverified"],"hypothesis":"open"},
    {"id":"question.safety-raw12","label":"xioi RAW12 continuous recording and specific freeze/restart reports: which builds and modes preserve unique full frames through STOP?","anchor":"safety-external-video","builds":["C1.70"],"evidence":["hardware-reported","unverified"],"hypothesis":"open"},
    {"id":"question.safety-raw10","label":"xioi RAW10 uses reduced RAW12 precision. Does an independent ramp verify effective 10-bit samples, distinct from native readout or internal AVC?","anchor":"safety-external-video","builds":["C1.70"],"evidence":["static","unverified"],"hypothesis":"open"},
    {"id":"question.safety-waveform","label":"xioi Waveform reportedly displays rear-LCD luminance. Does it follow a calibrated current generation rather than a stale image?","anchor":"safety-external-video","builds":["C1.70"],"evidence":["hardware-reported","unverified"],"hypothesis":"open"},
    {"id":"question.safety-video-metadata","label":"xioi video metadata: can MOV/MP4 orientation per segment and, separately, ZRV ZEI1 exposure index to DNG be reproduced on matched originals?","anchor":"safety-external-video","builds":["C1.70"],"evidence":["hardware-reported","unverified"],"hypothesis":"open"},
    {"id":"question.safety-lab-boot","label":"xtd1145 QEMU boot: can matched per-core progress and fresh post-reset work be shown beyond a threshold-sensitive HUD score?","anchor":"safety-external-identity","builds":["C1.70"],"evidence":["static","unverified"],"hypothesis":"open"},
    {"id":"question.safety-z6ii-rescue","label":"Z5 rescue issue 2 asserts Z6 II recovery without a public build-matched fault and restoration record. Is independent C1.70 recovery verified?","anchor":"safety-external-identity","builds":["C1.70"],"evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["question.safety-zrv","limited_by","condition.safety-attribution"],
    ["question.safety-raw12","limited_by","condition.safety-attribution"],
    ["question.safety-raw10","limited_by","condition.safety-attribution"],
    ["question.safety-waveform","limited_by","condition.safety-attribution"],
    ["question.safety-video-metadata","limited_by","condition.safety-attribution"],
    ["question.safety-lab-boot","limited_by","condition.safety-attribution"],
    ["question.safety-z6ii-rescue","limited_by","condition.safety-attribution"],
    ["question.safety-zrv","limited_by","condition.avc-stop-output-identity"],
    ["question.safety-raw12","depends_on","question.safety-zrv"],
    ["question.safety-video-metadata","limited_by","condition.safety-mov-oracle"],
    ["question.safety-lab-boot","depends_on","question.safety-partial-restart"],
    ["question.safety-z6ii-rescue","depends_on","question.safety-recovery"]
  ]
}
```

</details>
