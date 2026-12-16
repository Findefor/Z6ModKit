# When the LV ring turns but the pixels do not

15 December 2026 · Z6 II · L0–L1 · [Decision and N-Log handoff](../safety/STATUS.md)
· [Per-build traces](safety-ring.json) · [Counter experiment](safety-counter-balance.md)
· [Independent recovery controls](../safety/RECOVERY_SCOPE.md).

**Two different causes, not a permanent stop.** In the [Stage 3 shift
schedule](safety-frame-chain.md#safety-image-chain), T5–8 select rows
with no programmed W3–W6 or W8 addresses. T9–12 select populated rows
but the renderer recognizes their previous generation. T13 resumes
writing, **still with the original picture**. Conversely, even when
W3 writes every row of the right picture, a second output can overwrite
it in this fixture. These are not observations on a camera.

## Question and predictions

* A ring-capacity failure should survive an earlier supply and a new
  develop. A missed four-entry publication should instead track the
  original comparison and the **order** of row selection and publication.
* If new scene bytes always create a new generation, a fixed exposure
  should suffice. If equal bytes mean no writes, rewriting an identical
  active crop at a later generation should not cause traffic.
* If the isolated W3 payload is the final image, every byte should agree
  at the next gate, including on address reuse. Replay the writes in
  bus order and separately without the other channels. Distinguish an
  aliasing write from a wrong source, a missing render and a failed wait.

## Inputs and replay

Base `c09e8c30d9f6cd46f10188d675b3d563092ad94f`. Code and trace are
pinned by the commit containing this card. [Master provenance and
extraction](mipu-avc-frame-identity.md#inputs-and-method) · [Local
prerequisites](../../README.md#replay-the-movie-path). Original Thumb
EG code at `0x10020000`. PCs and RAM below are runtime hex; subtract
the load base for module offsets only. Counts and frame indices are
decimal. macOS arm64, Python 3.9.6, Unicorn 2.1.4, NumPy 2.0.2,
Capstone distribution 5.0.9.

| Build and master SHA-256 | Replayed after T1/T2 | Outcome |
| --- | --- | --- |
| C1.70 `eg1850_mas_01700` `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` | Ten independent schedules, 264 turns | PASS primary; several safety properties FAIL |
| C1.62 `eg1850_mas_0162a` `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` | Four key controls, 132 turns | PASS; identical common rows and assignment prefixes |

```sh
"$py" scripts/check_safety_ring.py C1.70 "$master170" --check-trace
"$py" scripts/check_safety_ring.py C1.62 "$master162" --check-trace
"$py" scripts/check_safety_ring.py C1.70 "$master170" --schedule freeze --trace
"$py" -m unittest discover -s tests -p 'test_safety_ring.py'
```

[Runner and public trace checks](../../scripts/check_safety_ring.py)
· [Observers](../../scripts/safety_ring.py)
· [Mutations and byte-order controls](../../tests/test_safety_ring.py).
`--trace` prints observations; `--check-trace` compares a fresh guest
against the reviewed JSON. The public tests do not execute either master.

### Boundaries

* One uninterrupted [Stage 3 guest](safety-frame-chain.md#safety-image-chain)
  per arm, mode 6, profile 4. Same two A warm-ups, F12 expiry, held T2
  report served at F13. T is a **model LV callback**, not a frame number.
  In the seven shifted arms T3 is scheduled **after** the lane-3 store
  at F13; in this series T runs
  at F(T+10). Each later lane wait consumes a pending signal immediately.
  Three additional C1.70 [zero-pair controls](#ring-zero) instead
  schedule T3 at F14 inside the wait, so T runs at F(T+11).
  Subsequent IPCU commands use the ordinary modeled reply path, not old
  replies. The three lower startup workers stay parked.
* Original code runs factory, FIFO, waits, predicates, job publication,
  IRQ handlers, graph and terminal. The harness selects runnable windows,
  moves the extra factory's host stack off the live task records and checks
  those records unchanged. It supplies memory, sensor scenes, exposure,
  timer and interrupt order. No new firmware component, replacement guest
  return, injected tag in a descriptor, counter adjustment or slot release.
  No autonomous sensor, physical DMA/cache coherence, second processor
  program, full camera reset or legal real-time cadence is demonstrated.
* Actual reuse: abaeyens/qemu-expeed `main` at
  `663416a2eebf9ea67c6e4fd3bfe5e05606525975`,
  [FE and MIPU](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_mipu.c#L80-L127),
  [stream tick](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_mipu.c#L308-L392),
  [IIP LV selection and render](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_iip.c#L97-L183).
  Same [temporary host adaptations](../../scripts/movie_iip_model.py)
  for phase, chroma and live rows. The [W8 exception](../../patches/iip-663416a2-w8-row.patch)
  for developed W8→**W1** is not a W3 bypass. Encoder input table empty;
  no speculative encoder write credited. Count actual writes/read spans,
  not just the final [probe diagnostic](../../scripts/movie_iip_probe.c).
  Unsupported outputs such as W2 are not promoted to pixel evidence.

<a id="ring-refill"></a>
## 1. Empty rows vs old rows (shifted arms)

`static, emulated` · **Supported** on both masters. The eight-row table
starts at IIP `20102200`, stride `40`, alternating banks of four.
Inspect both selected channel rows against the table *before* any new
publication. Observe the comparison, its return, both job-9 calls and
all 20 corresponding MMIO stores (W3,4,5,6,8) per successful bank.
Job 8 can still update W1/2. “Empty” here does **not** mean all-zero
hardware, an absent IRQ, or a completely empty MMIO table.

| Thumb observation | C1.70 | C1.62 |
| --- | --- | --- |
| Four-row publication gate; RAM word | `1026A456`; `C186484C` | `1026A31A`; `C18643D4` |
| Available vs four, signed CMP/BGE | `10264D22/24` | `10264BE6/E8` |
| Return tested; job 9 reform / publish | `1026A466`; `102BF2E0 / 102BF070` | `1026A32A`; `102BEF2C / 102BECBC` |
| Node 5.2 checks frame+30, CBZ | `1026B1F2` | `1026B0B6` |

The refill word is **cell+74**, not the two [report balances](safety-counter-balance.md).
In the shifted arms, at T4/F14 the gate is armed in both schedules. With only F1–18 issued
the comparison sees 3:4, returns zero and no new bank is published.
Issuing F19 ahead of F14 yields 4:4, return one and a bank for F16–19.
F19 is a **factory assignment**, not the image that wakes F14.

| Arm | Supply and input | Observed W3 operation, post-warm-up |
| --- | --- | --- |
| `late`, T3–16 | Stage 3 supply (F19 before F18, then one per turn), fixed FE key | Exact Stage 3 `shift` turn records through F22. T5–8 no destination, 574 other transactions. T9–12 rows 0–3 still point at F12–15; trace-only, 819 other transactions. Zero W8 reads/output writes across all eight. T13/F23 first W3 writes again, to **F16**. |
| `late_new`, T3–16, C1.70 | Same supply, fresh develops | T5–8 still blank. T9–12 rewrite old targets with new pixels; this is **not** the current frame's card. No observed prior W3 payload for the current gate on F16–26 in either late arm. |
| `defer`, T3–12, C1.70 | Only F19 moves from before F14 to before F15 alongside F20, vs `early` | T5 already selected a blank row when the 5:4 comparison succeeds. T6 writes F17. At F16's gate its card still lacks a witnessed W3 render. One missed turn, not four. |
| `fixed` and `early` | F(n+5) before Fn from F14 on; fixed vs changing exposure | No blank rows. T3–64 primary, T3–36 confirmation. Compare identical assignments, gate decisions, selected W8/W3 and owner observations between these two arms. |
| `twin`, T3–33, C1.70 | Like `early`; T33 intentionally repeats T3's active image | New generation and all W3 writes despite unchanged W3 bytes. |
| `freeze`, T3–52 | Like `early` through T10; keep the T10 FE key thereafter | T50–52 reuse three previously filled W3 slots with **zero** output writes. The first two still contain mixed images. |

In `late`, job 9 first publishes at T8, **after** the last blank row.
The next selected bank is the previous one; the newly published bank
is first used at T13. The earlier eight silent turns are reproduced,
not reclassified as eight identical cache hits. A successful publication
before the blank selection, or a blank row despite matching early stores
and selection, would defeat this explanation.

<a id="ring-generation"></a>
## 2. Source, transfer and changed bytes

`static, emulated` · Each T3+ offers a distinct 2020×1138 synthetic Bayer
array. Each 2×2 cell has equal sites. A seven-bit complementary slate
and a separate spatial body identify the active crop. `twin` alone
duplicates an active input on purpose, with a different excluded border.
The slate is read from measured luma, not a return code. For each new
primary image also require a distinct digest **outside** the slate.
The checker does not assume an identity tone curve or neutral chroma.

1. **Offer ≠ ingest.** `mipu_fe_produce` keys on geometry, table, addresses,
   gains and rounded exposure, not scene bytes. `fixed` and `late` keep
   exposure 1; input changes alone yield zero new FE/MIPU bus operations
   and generation 1 (A). Changing exposure also (odd 0.5 / even 1)
   produces four full packed RAW writes, 1,130 reads and 3,390 W8 row
   writes per turn: 4,524 total. Compare every RAW buffer against an
   independently packed prediction, both Y/C pairs, padding and slate.
   `mipu_stream_tick` can assert `1000` before that work. T3 starts with
   this level already pending; no claim of two separate notifications.
2. **Generation ≠ destination.** `iip_lv_outputs` skips a previously
   traced window's Y base with matching generation and geometry (including
   relative C, pitches and output). It does not compare the memory's present
   bytes. In `fixed` a new W3 address can still receive A. At T31–35,
   T46–53 and T64 all four outputs hit: **14** turns with no pixel transfers.
   Other turns can have just W3 activity. No evidence of cache eviction is
   needed: at most 50 W3 addresses in a 64-entry window cache.
3. **Write ≠ change.** `early`: 62/62 measured turns after warm-up each
   read 6,630 W8 rows and write 5,280 rows across W3/4/5/6. Capture
   every address, length and outgoing byte using the existing host bus.
   The 1,620 W3 rows alone reconstruct the top-left 1920×1080 Y and
   1920×540 C of W8 exactly, including at reuse. At T33 the W3 destination
   last used at T3 receives tag 33. In `twin` that same 1,620-row transfer
   leaves identical active bytes (tag 3); in `fixed` there is **no**
   W3 transfer and no change. Both negative controls would fail if judged
   solely by whether a hash changed.

<a id="ring-overlay"></a>
## 3. Last writer, gate and ownership

`emulated` · **FAIL** for “a full correct W3 transfer guarantees later
byte identity”. [Session.prepare](../../scripts/check_w8_admission.py)
supplies `CE000000` for the card backing, not a verified on-camera layout.
Select the actual W3 and W6 planes and replay the recorded writes in
order into a **separate** host view. Compare all active Y/C bytes with
guest readback. The W3-only reconstruction matches the W8 crop; adding
the observed W6 writes over that image (or over a retained prior image)
explains the entire discrepancy. No synthetic repair or change to the
guest mapping. The independent replay test also reverses overlapping
writes and clips writes at both boundaries.

| `early` witness | Observation in the supplied address space |
| --- | --- |
| T10 during F20 | W3 for F21 at `CFD05800`. W6 at `CFDD2200` starts 838,144 bytes into Y. After T10, **1,031,941 Y bytes** differ; C still matches. |
| T11 during F21 | W6 at `CFF54400` also reaches that C plane. At F21 gate the slate still decodes **10** but 1,031,941 Y and 690,549 C bytes differ. Another W3, F22 at `D003F000`, now has 176,007 differing Y bytes. |
| T12 during F22 | W6 at `D00D6600`. F22 gate has 1,214,060 different Y bytes; the slate is unreadable. |
| T50–52, C1.70 | Same two W3 bases, F61 and F62. At the gates, slates 50 and 51 survive but full comparison fails. In all **4/62** early gates differ from the last isolated W3 payload. The remaining 58 include initial A, not 58 proven current sensor frames. |

**Persistence control, both builds.** In `freeze`, W6 still updates its
other destinations at T11–12 with develop 9 (tag 10). At T12 F21's
prior image differs by 1,031,941 Y and 693,728 C bytes; F22's by
1,208,530 Y bytes. No further W6 traffic through T52. At T50/51
reuse of those exact W3 objects, matching generation prevents even a
W3 rewrite. The checker verifies the prior full readback before reuse.
At the F61/62 gates the stale mixed bytes survive (readable 10 /
unreadable). In `fixed` W6 stops writing after T3, so all comparable
W3 A images agree despite the same address layout. This separates
**possible address overlap**, **actual writes** and **observable damage**.
A mismatch in the isolated W3, unexplained bytes after ordered replay,
or an intervening replacement would refute the respective attribution.

**Handoff is bounded.** On the shifted early supply T maps to the W3 backing
of F(T+11), not the frame currently finishing its graph. Node 5.2
checks zero at `frame+30`; we sample `+A8` and both planes there as
**host observers**. No AVC submit, encoded input, saved file or
physical read is established. A final `null` means no previously
witnessed W3 render there, not proof of zeros. The graph reaches
all eleven terminal states; membership 4→0, owner mask 2 removed
(3→1; also 7→5 on the late supply). This is not a last-reader fence.
At T31 F12's old card was detached on skip; at T32 F13 still points to
the same card assigned to F43, with owner byte 1 at the old frame.
The card object, address and payload age are distinct. The W3 pool is
not a simple modulus: initial 30 slots, revisit 0–4, then 30–39,
5–12, 40–49, and 13 through T64; the 8-row LV selector completes
eight revolutions including the warm-ups. No conclusion about real
pool capacity, last use or safety of overwriting a retained object.

<a id="ring-zero"></a>
## 4. What if both counters do finish at zero?

`emulated` · **C1.70 only.** Three more independent guests use the
[Stage 3 `current` schedule](safety-frame-chain.md#safety-image-chain)
instead of `shift`. F13 consumes T2 without a post-store callback.
Hold report order fixed: T3–9 run during the actual F14–20 lane waits.
All 21 turns end at **(+8C,+90)=(0,0)** without a skip. `zero_late`
reproduces the old `current` turn records through F20. No artificial
zeroing and no claim that the post-timeout `aux-two` guest reached
these same byte states.

| F20 / T9 | W8 reads / total output writes | W3 selected → tag | F20 card at the closed gate |
| --- | ---: | --- | --- |
| `zero_late`: late supply, fixed key | 0 / 0 | `CE000000` → A retained | No prior render witnessed |
| `zero_new`: late supply, fresh | 6,630 / 5,280 | `CE000000` → 9 | No prior render witnessed |
| `zero_early`: early supply, fresh | 6,630 / 5,280 | `CF9CC000` → 9 | Both planes exact, slate 9 |

The F20 descriptor points at `CF9CC000` in **all three**. Both fresh
arms have generation 8, 1,620 W3 writes and the same offered scene
and slate 9. Each selected W3 matches its own measured W8 crop.
In the late arms F18/T7 publishes F16–19;
F19/T8 sees 1:4 and F20/T9 sees 2:4. Row zero still selects F12's
backing. Early supply publishes F20–23 at F19/T8 (5:4). Thus even
**fresh transfers plus zero balances** do not identify the current
gate's image without the actual descriptor and matching readback.
This would be refuted by an earlier witnessed F20 render on the late
schedule or an unmatched full crop on the early one.

### Reading the evidence

`cards` lists factory [object, Y] from F12, including look-ahead.
Each `turns` row is, in order:

```text
T, selected W8 Y, selected W3 Y, develop generation, FE/MIPU transfers,
IIP status[2], all IIP transfers, W3 diagnostic, [W3,W4,W5,W6 row writes],
previous W3 tag, last isolated W3 tag, active W3 changed vs before,
[old frame, old owner byte, old frame still references reused object],
[[affected W3 Y, W6 Y, total differing Y bytes, total differing C bytes],...],
[gate (, availability, required, return)], published W3 bases,
[owner before, after], [isolated tag, exact at current gate, observed slate],
[terminal +8C, terminal +90]
```

Tag 0 denotes unmarked initial A, **not** a decoded zero slate. Nulls
denote absent observations, including an unreadable marked slate.
Diagnostic −2/1/0 here: W3 not traced / trace only / rendered. Effects
are logged on a foreign change; differences are **cumulative vs the
last isolated W3**, not the contribution of one W6 write. `proof` is
SHA-256 over per-turn concatenations of binary SHA-256 digests of the
offered array, measured W8 crop Y and C and final selected W3 Y and C
(64 zero bytes for absent W3). No image or private master is distributed.

<a id="ring-limits"></a>
## Limits, recovery and next discriminator

The seven shifted schedules retain a pending lane bit and end each
measured turn at +90=1. The three `current` controls bound a zero pair
without reproducing the [distinct expiry history](safety-counter-balance.md#counter-zero-not-recovery).
Do not join the traces.
[Draft PR #33](https://github.com/Findefor/Z6ModKit/pull/33)
(`codex/avc-w8-frame30` at
[29073ed](https://github.com/Findefor/Z6ModKit/blob/29073ed9686172f39b6043f34c016c7bb852663e/docs/experiments/avc-stop-pending.md#avc-w8-frame30))
runs a different gate and follows F12's W3 through IDR reads. That
neither proves nor disproves the later overlap in our fixture. No
upper START or settings-origin work was added.

**Next, C1.70 only:** independently constrain both backing allocations,
compare disjoint and overlapping views at a real modeled reader, and
identify its final read before any subsequent window write. Match the
entire two-plane payload, not just a slate. A different allocation,
a read before overwrite or a lifetime exclusion could remove this
particular risk. `unverified` for hardware. The independent [recovery
experiment](../safety/RECOVERY_SCOPE.md) uses documents and synthetic
backup, view and route controls, not either video guest. It cannot
turn an EG replay into evidence of recoverability.

<details>
<summary>Evidence graph</summary>

<!-- research-graph -->
```json
{
  "id": "exp.safety-ring",
  "label": "Safety: LV bank refill, FE key, W3 payload and W6 overlay across slot reuse",
  "anchor": "ring-refill",
  "runs": {"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts": ["scripts/check_safety_ring.py","scripts/safety_ring.py","scripts/check_safety_recovery_scope.py","scripts/check_safety_frame_chain.py","scripts/safety_frame_chain.py","scripts/check_safety_model.py","scripts/check_safety_restart.py","scripts/check_safety_late_event.py","scripts/check_w8_lane.py","scripts/avc_w8_lane.py","scripts/check_w8_port.py","scripts/avc_w8_port.py","scripts/avc_w8_payload.py","scripts/avc_w8_irq.py","scripts/w8_ipcu_model.py","scripts/trace_resource50.py","scripts/check_w8_raw.py","scripts/avc_w8_prepared.py","scripts/avc_w8_companion.py","scripts/avc_w8_raw.py","scripts/avc_w8_holder.py","scripts/check_surface_producer.py","scripts/compare_hdmi_card.py","scripts/check_w8_admission.py","scripts/avc_w8_admit.py","scripts/avc_w8_wake.py","scripts/avc_w8_metadata.py","scripts/avc_w8_property.py","scripts/trace_card_controller.py","scripts/avc_w8_graph.py","scripts/avc_w8_lifetime.py","scripts/avc_w8_restart.py","scripts/avc_w8_refill.py","scripts/avc_w8_status.py","scripts/avc_w8_retire.py","scripts/avc_w8_mipu.py","scripts/avc_w8_owner.py","scripts/avc_w8_crop.py","scripts/check_pool_origin.py","scripts/movie_worker_resources.py","scripts/check_frontend_model_writer.py","scripts/movie_chroma_stock.py","scripts/avc_producer_stream.py","scripts/avc_producer_config.py","scripts/movie_iip_model.py","scripts/trace_mipu_image_wait.py","scripts/trace_frame_identity.py","scripts/check_avc_pixels.py","scripts/avc_pixel_model.py","scripts/avc_pixel_planes.py","scripts/avc_pixel_request.py","scripts/check_movie_file.py","scripts/movie_file_backend.py","scripts/verify_movie_file.py","scripts/movie_mode2_upper.py","scripts/movie_mode2_work.py","scripts/movie_tail_inventory.py","scripts/check_avc_output.py","scripts/avc_output_source.py","scripts/check_movie_jpeg_consumer.py","scripts/movie_jpeg_consumer.py","scripts/check_movie_teardown.py","scripts/movie_mux_worker.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_card_format.py","scripts/trace_iip_completion.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py"],
  "conditions": "Mode 6, profile 4, held IIP prefix. Factory lead and FE exposure controls. C1.70 seven shifted schedules through T64 at most and three current controls through T9, C1.62 four controls through at most T52.",
  "limits": "No actual AVC handoff, final reader or physical allocation proof. The independent backup, observer-domain and route tests are host-only, not EG or camera runs.",
  "nodes": [
    {"id":"condition.safety-ring-fixture","label":"Inherited forced schedule and synthetic resource-2C backing. Closed node 5.2 gate. Host byte observations, not codec reads, last use, camera RAM layout or recovery.","anchor":"ring-limits"},
    {"id":"object.safety-ring-available","label":"Available count compared against the four requested entries","anchor":"ring-refill","space":"runtime-code","addresses":{"C1.70":"0x10264D22","C1.62":"0x10264BE6"}},
    {"id":"claim.safety-ring-refill","label":"Under late supply the F14 four-entry check sees three. W3–W6 and W8 are empty on T5–8, not on T9–12. Job 9 first publishes at T8; T13 writes again.","anchor":"ring-refill","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.safety-ring-defer","label":"Moving only the F19 issue across F14 vs early supply loses T5. The 5:4 publication at F15 is too late for that turn.","anchor":"ring-refill","evidence":["emulated"],"hypothesis":"supported","builds":["C1.70"]},
    {"id":"claim.safety-ring-dedup","label":"Changing scene bytes alone forces a new FE develop. With a fixed key A persists; T31–35 suppress output on reused destinations. Alternating exposure restores transfers.","anchor":"ring-generation","evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"claim.safety-ring-twin","label":"Unchanged active bytes mean no transfer. At T33 a new develop rewrites all 1620 W3 rows with the same active crop as T3.","anchor":"ring-generation","evidence":["emulated"],"hypothesis":"refuted","builds":["C1.70"]},
    {"id":"claim.safety-ring-overlay","label":"A correct W3 transfer guarantees identical bytes at the next gate. W6 overlaps two W3 slots in the fixture; the F21 slate still reads 10 despite changed Y and C.","anchor":"ring-overlay","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.safety-ring-freeze","label":"Retaining the T10 FE key preserves mixed W3 bytes across T50/51 reuse without a W3 transfer. The F61 gate still reads slate 10; F62 has no readable slate.","anchor":"ring-overlay","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.safety-ring-owner","label":"At T32 the F13 owner byte is one and its card pointer still matches the object assigned to F43. Removing mask 2 is not evidence of final use.","anchor":"ring-overlay","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"question.safety-ring-reader","label":"With an independently constrained layout, can a real modeled reader finish the exact W3 planes before any overlapping write or reuse?","anchor":"ring-limits","evidence":["unverified"],"hypothesis":"open","builds":["C1.70"]},
    {"id":"claim.safety-ring-zero-card","label":"A zero pair plus fresh W3 writes identifies the current gate image. At F20/T9 late and early supply both write tag 9; only early selects the F20 card.","anchor":"ring-zero","evidence":["emulated"],"hypothesis":"refuted","builds":["C1.70"]},
    {"id":"condition.safety-recovery-observer","label":"Synthetic only, no EG build: a complete pinned comparison can match 31 inexact media in 32 states if both observer domains retain desired bytes. Entry, writer and verifier dependencies are separate.","anchor":"ring-limits"},
    {"id":"question.safety-recovery-observer","label":"Which offline evidence binds the same specimen to a complete inventory and a post-reset reader and restore path independent of MAIN and retained views?","anchor":"ring-limits","evidence":["unverified"],"hypothesis":"open","builds":["C1.70"]}
  ],
  "edges": [
    ["exp.safety-ring","depends_on","exp.safety-frame-chain"],
    ["claim.safety-ring-zero-card","depends_on","claim.safety-counter-zero-recovery"],
    ["claim.safety-ring-zero-card","depends_on","claim.safety-ring-refill"],
    ["claim.safety-ring-zero-card","limited_by","condition.safety-ring-fixture"],
    ["question.safety-ring-reader","depends_on","claim.safety-ring-zero-card"],
    ["claim.safety-ring-refill","depends_on","object.safety-ring-available"],
    ["claim.safety-ring-refill","depends_on","claim.safety-f22-shift"],
    ["claim.safety-ring-refill","limited_by","condition.safety-ring-fixture"],
    ["claim.safety-ring-defer","depends_on","claim.safety-ring-refill"],
    ["claim.safety-ring-defer","limited_by","condition.safety-ring-fixture"],
    ["claim.safety-ring-dedup","depends_on","claim.safety-ring-refill"],
    ["claim.safety-ring-dedup","depends_on","claim.safety-signal-freshness"],
    ["claim.safety-ring-dedup","limited_by","condition.safety-ring-fixture"],
    ["claim.safety-ring-twin","depends_on","claim.safety-ring-dedup"],
    ["claim.safety-ring-twin","limited_by","condition.safety-ring-fixture"],
    ["claim.safety-ring-overlay","depends_on","claim.safety-ring-refill"],
    ["claim.safety-ring-overlay","depends_on","claim.avc-w8-lane3-gate"],
    ["claim.safety-ring-overlay","limited_by","condition.safety-ring-fixture"],
    ["claim.safety-ring-freeze","depends_on","claim.safety-ring-overlay"],
    ["claim.safety-ring-freeze","depends_on","claim.safety-ring-dedup"],
    ["claim.safety-ring-freeze","limited_by","condition.safety-ring-fixture"],
    ["claim.safety-ring-owner","depends_on","claim.safety-chain-owner"],
    ["claim.safety-ring-owner","limited_by","condition.safety-ring-fixture"],
    ["question.safety-ring-reader","depends_on","question.safety-downstream-account"],
    ["question.safety-ring-reader","depends_on","claim.safety-ring-owner"],
    ["question.safety-ring-reader","depends_on","claim.safety-ring-freeze"],
    ["question.safety-ring-reader","depends_on","claim.safety-ring-twin"],
    ["question.safety-ring-reader","depends_on","claim.safety-ring-defer"],
    ["question.safety-ring-reader","depends_on","claim.safety-counter-zero-recovery"],
    ["question.safety-ring-reader","limited_by","condition.safety-ring-fixture"],
    ["question.safety-recovery-observer","depends_on","question.safety-restart-scope"],
    ["question.safety-recovery-observer","depends_on","question.safety-recovery"],
    ["question.safety-recovery-observer","limited_by","condition.safety-recovery-observer"]
  ]
}
```

</details>
