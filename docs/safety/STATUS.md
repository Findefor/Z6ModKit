# Hardware safety and recovery — decision record

17 December 2026 · Nikon Z6 II · C1.70 primary, C1.62 confirmation only.
[Main research status](../STATUS.md) remains the N-Log team's working
record. This independent track changes no recording-pipeline result.

**NO-GO for physical modification or deliberate faults.** No independently
verified Z6 II C1.70 emergency recovery or complete per-body restore was
found. A [December claim](Z6II_EXTERNAL_VALIDATION.md#six-independent-recovery-questions)
has no public matched fault, build and post-recovery record. Nikon's
[normal updater](https://downloadcenter.nikonimglib.com/en/download/fw/560.html)
lists C1.00–1.62 as source versions, not a rescue path for an unbootable
C1.70 body. A working stock image is not a demonstrated recovery path.

**First physical observation:** not authorized here. The first candidate
for a *separate* L2 task is a pair of ordinary stock recordings on an
already functioning C1.70 body, with independent take markers and readback
after normal STOP. No update, forced failure or experimental data.
An existing original with known provenance is preferable at L0. The
project's available MOVs were model/demo outputs, not such a reference.
No device access, discovery, USB/PTP, service interaction or hardware
operation was performed.

## Readiness

PASS means the stated check ran or the specified review was completed;
FAIL means an observed property failed. BLOCKED names a missing input
or mechanism. UNVERIFIED means a claim lacks target evidence. NO-GO is
an admission decision, not a technical assertion that recovery is impossible.

| Criterion | Status | Evidence / boundary |
| --- | --- | --- |
| Review named external projects | PASS, dated scope | [Six projects, other bodies, history and issue/PR ledger](EXTERNAL_EVIDENCE.md). [Four priority sources and six recovery questions](Z6II_EXTERNAL_VALIDATION.md). Hardware reports not independently reproduced. |
| Classify risks | PASS, policy | [L0–L5 and architectural gates](RISK_MATRIX.md). Only L0–L1 in this task. |
| Bound permanent state | BLOCKED | [Known retention, exclusions and unknowns](RECOVERY.md). Reported dual NOR images do not identify SPI2, reset/rail coverage, all writers or all per-unit state. |
| Prepare and execute fault models | PASS, scoped | [20 synthetic scenarios](FAILURE_SCENARIOS.md), [writer cuts](../experiments/hardware-safety-recovery.md), [F13 schedules, partial restarts, torn bytes and MOV controls](../experiments/safety-recovery-validation.md). |
| Check recovery in the model | PASS for same-session reinit; **FAIL** after loss of local epoch | With a surviving late peer reply a recreated local session accepts stale data. Reinit does not repair persistent write faults or restore a failed clip. |
| Prepare stock validation | PASS for method; target execution UNVERIFIED | [Method and negative controls](HARDWARE_VALIDATION.md). No qualifying stock C1.70 input here. |
| Bound frame-to-frame state | PASS in schedule; **FAIL** for guaranteed freshness | [F13–F22](../experiments/safety-frame-chain.md). Signal, counter, owner and actual traffic disagree. No physical reset observation. |
| Distinguish ring stalls, reuse and content | PASS for attribution; **FAIL** for guaranteed current content | [W3/W6](../experiments/safety-ring.md). A slot can be rewritten correctly and then overwritten by another output in the supplied address space. |
| Diagnose counter recovery | PASS for the bounded arithmetic; **FAIL** for zero as a recovery criterion | [Two balances](../experiments/safety-counter-balance.md); [matched zero-pair controls](../experiments/safety-ring.md#ring-zero) distinguish no write, a wrong destination and the current card. |
| Verify copy scope and independent recovery | PASS on host counterexamples; target **BLOCKED** | [Inventory, observer domains and recovery dependencies](RECOVERY_SCOPE.md). No authoritative body map, complete reset scope or independent target writer/observer. |
| Bound partial and full reset | PASS only for named host replacements; guest **BLOCKED** | [Lifetime and failure matrix](STATE_PERSISTENCE.md). No guest-wide restart or proof of independent rail/reset coverage. |
| Reopen virtual media after a modeled fault | PASS for detection, not a recovery guarantee | [C1.70 FAT32 readback](../experiments/safety-media-faults.md). Check both FATs, directory length, exact packet content and audio. Neither a close result nor 51 decoded images identifies the stored generation. |
| Distinguish structural and content faults | PASS on host fixtures | [Seven decodable negatives and three isolated header changes](../experiments/safety-frame-chain.md#safety-av-sequence). No actual camera A/V measurement. |
| Check EX initialization and copy coverage | PASS within scope; **FAIL** for summed lengths or a retained view as proof | [C1.70 EX scatter and host inventory](../experiments/safety-restore-inventory.md). 60 blind offsets in a named projection; no body-wide coverage claim. |
| Attribute later W3 changes | PASS in model; last consumption **BLOCKED** | [Paired sink control](../experiments/safety-surface-lifetime.md). Holding the commanded transactions fixed separates initial copy correctness from later interference. |
| Trace the first EX consumer | PASS for groups 2–3; full startup BLOCKED | [Continuous dispatch](../experiments/safety-ex-consumer.md#consumer-limit). A ready state neither ensures fresh data nor covers every byte. C1.62 EX still missing. |
| Confirm Z6 II reversibility | UNVERIFIED | No controlled restoration of a specified temporary or persistent change across the affected domains. |
| Confirm Z6 II emergency recovery | UNVERIFIED | No independent C1.70 failure-to-recovery comparison. Other bodies and normal OFF/ON do not count. |
| Allow hardware modifications | **NO-GO** | No L3–L5 admission. A new task alone cannot supply missing technical evidence. |

<a id="safety-post-roll"></a>
## After the last marked render

[Six full-guest logs](../experiments/safety-post-roll.md) give 79
nonempty channel-1 W4 calls and one empty return following a refused
request (C1.70 mixed). All return zero with zero failed transaction
bytes. Counting successful calls would overstate actual writes. Neither
the earlier W1 trace nor a later reader is established by this count.
The C1.62 plain controls do not reproduce the empty return. Keep
actual transfer length and independent readback as separate checks.

<a id="safety-consumer"></a>
## Stage 7 — what the next EX caller actually consumes

On C1.70 the [original group-3 reader](../experiments/safety-ex-consumer.md#consumer-first)
uses the working copy from the same uninterrupted groups 2–3 dispatch.
It can use old data after success. It also cannot distinguish an
8,168-byte refresh from an 8,192-byte refresh in the tested controls.
Working-read traces match the uninstrumented twins; [two other empty
hooks change RAM](../experiments/safety-ex-consumer.md#consumer-observer).
Do not transfer that Unicorn result to QEMU. The [external update](Z6II_EXTERNAL_VALIDATION.md#recovery-delta-17)
does not close the earlier startup, per-body or emergency recovery gaps.

<a id="safety-stage6"></a>
## Stage 6 — what does EX actually refresh?

[C1.70 EX, bounded dispatch](../experiments/safety-state-binding.md):
one original callback has two successful returns with different effects.
Argument 1 copies 3,628 + 4,540 + 24 bytes before publishing the first
working view. Argument 2 leaves those pages alone. With a previously
ready snapshot and a different synthetic source, all six child pointers
can still succeed over old data. At offset 557 the same original reader
stores the old byte (175) or the new byte (80) through the same pointer.
A second copy can also expose mixed prefixes to isolated snapshot probes;
no live race was demonstrated. C1.62 EX confirmation **BLOCKED**: only
the master was independently matched, not an extracted EX pair.

| State | Established scope | What a recovery claim still needs |
| --- | --- | --- |
| Release firmware | Hash-matched EG/EX modules; EG identity only here | Boot-independent restoration and independent verification of the affected domains |
| User settings | [Nikon Save/Load](https://onlinemanual.nikonimglib.com/z7II_z6II/en/09_menu_guide_06_36.html) documents a same-model subset, including substitution of Auto for custom Picture Controls | Verify individual values after load, not just file acceptance |
| EX working copy | This initializer covers the 60 bytes missing in the child projection, not the whole body | Identify first access across reset and all tasks, writer order and backing independently after the stated fault |
| Body-specific and factory adjustments | Possible separate domains. No assignment of these 8,192 bytes to calibration or identity | Authoritative revision map, specimen-bound baseline, guards and independent same-body readback. A generic package cannot attest to original individual values |

**L0–L1 only, hardware NO-GO.** [Troubleshooting a nonresponsive
camera](https://onlinemanual.nikonimglib.com/z7II_z6II/en/14_troubleshooting_02.html),
ordinary OFF/ON, function after restart, restoring settings and emergency
recovery are separate tests. On 17 December the [Z6 II report thread](https://github.com/WonderLantern/z5-sapp-rescue/issues/2)
still ended with the 15 December referral, not a matched before/after record.
No target recovery or complete restoration is established.

<a id="safety-stage5"></a>
## Stage 5 — restoration evidence and surface lifetime

**NO-GO unchanged.** [The EX experiment](../experiments/safety-restore-inventory.md)
separates unbound descriptors from working data. The seven C1.70 scatter
entries produce all nine descriptors, not their later pointer bindings.
The two working pages keep three different supplied prefills, even with
writes prohibited in a paired guest. Adjacent initialization is real.
This is a bounded startup interval, not survival across actual reset or
loss of power.

* [Scope](../experiments/safety-restore-inventory.md#inventory-coverage):
  186 of 512 subsets meet the naive length threshold but are incomplete.
  Six child views miss 60 of 8,192 individual one-byte changes. No
  attribution of those bytes to calibration or private settings.
* [Recovery](../experiments/safety-restore-inventory.md#inventory-acceptance):
  of 17 constructed controls only the closed, independently matched fixture
  satisfies every premise. A shadow can both hide and invent a difference.
  No target recovery path, complete per-body map or actual writer demonstrated.
* [Video](../experiments/safety-surface-lifetime.md): C1.70 and C1.62
  confirmation PASS with the same model transactions per build. The
  outcome depends on effective backing, not just output programming.
  Existing MIPU controls: 16/16 per build.
* Local checks: 171 tests run, 164 passed, 7 optional skips. All 64
  safety tests passed. Dependency, public file, graph and CLI checks PASS.
  See [the draft](https://github.com/Findefor/Z6ModKit/pull/36) for
  independent acceptance and CI, not hardware results.

<a id="safety-nlog"></a>
## Handoff to N-Log (C1.70 first)

**Minimum evidence for frame identity:** distinguish completion from
freshness, identify the actual destination (not always W3), then
compare **both** active planes through a demonstrated last consumer.
An unchanged pointer, a slate or a release bit cannot replace this check.

* [W3 selected readers](../experiments/safety-w3-last-read.md#w3-reads):
  on C1.70 and the C1.62 control, a later call can reach two W3
  generations. On C1.70 W4 replaces T4 Y at T7 but the next observed
  touch of C is T16. No intervening read of that split is established.
  These model windows do not bound all readers or identify a free event.
* [Full guest, both builds](../experiments/avc-w8-row-selection.md#row-limits):
  no W6 output in 384 monitored live turns. The bounded W6 → W3
  counterexample below stands, but these AVC reads target W1. Even
  without that overwrite, reads can be early, blank or from a W1
  backed by an unrelated input. No evidence of final release or
  recovery follows. Physical readiness is unchanged.

* [Draft #33](https://github.com/Findefor/Z6ModKit/pull/33) reviewed at
  [29073ed](https://github.com/Findefor/Z6ModKit/blob/29073ed9686172f39b6043f34c016c7bb852663e/docs/experiments/avc-stop-pending.md#avc-w8-frame30),
  base `d06810a`. Its F12 IDR reads the earlier **W3**, not later W8;
  five P-skips are not five independent pixel reads. No saved MOV is
  implied. Here node 5.2 remains closed. These are **different guests**.
* [Draft #34](https://github.com/Findefor/Z6ModKit/pull/34) at
  [4530a5a](https://github.com/Findefor/Z6ModKit/blob/4530a5a57cc0ab8059e2b837a470af0de57ae04e/docs/experiments/avc-stop-pending.md#avc-w8-upper-start)
  sees six notices but no cold enqueue without separate lower OPEN;
  draining the STOP callback is not last release.
  [Draft #35](https://github.com/Findefor/Z6ModKit/pull/35) at
  [a317d9c](https://github.com/Findefor/Z6ModKit/blob/a317d9c6b5b9c00ec06d021bf4bef89be7909f33/docs/experiments/avc-stop-pending.md#avc-w8-media-admission)
  distinguishes a driver reply from its consumption. Six separate
  submits yield no cold acceptance, new sample, file or close in that
  model. Neither establishes a cold sensor-to-file chain, mounted medium or
  recovery. All three are read-only context; no upper START work here.
* [Check the actual bank and generation](../experiments/safety-ring.md#ring-refill).
  T5–8 are blank for the measured windows; T9–12 select old rows and
  hit the renderer cache in `late`. Writes resume at T13 with A. Empty
  rows persist even with fresh FE inputs. Do not equate IRQ, changed
  scene, actual transfers and changed bytes.
* [Compare both active planes through last use](../experiments/safety-ring.md#ring-overlay).
  With the inherited `CE000000` backing, W6 reaches W3 at `CFD05800`
  and `D003F000`. In `early` four of 62 gate samples disagree with
  the correct isolated W3 payload. The slate alone can still pass.
  Check disjoint lifetimes or disjoint backing before attributing any
  later content to a frame. Owner mask 2 clearing is not final release.
* [At a zero pair](../experiments/safety-ring.md#ring-zero), F20/T9
  can write the same fresh tag 9 to F12's address **or** the current
  F20 address. Match the actual selected destination to `frame+A8`,
  then verify the payload at a reader. No upper START or settings-origin
  changes; no new claim about #33's reader, color or recording.
* [Interpret +8C and +90 separately](../experiments/safety-counter-balance.md#counter-arithmetic).
  These are report/consume balances for distinct paths. An expired
  wait can subtract from zero, yielding `FFFFFFFF` before skip. A
  compensating report is not evidence that a particular frame completed.
* [Paired W6 backing](../experiments/safety-surface-lifetime.md#surface-write-order):
  the ordered 5,280 modeled writes per turn match across arms, T3–12.
  W3 finishes exact at #2640. On shared backing F21 Y diverges at T10
  #4261, C at T11 #4261; the gate still reads slate 10. F22 Y first
  diverges at T11 #5108. Only separating W6 storage keeps both planes
  exact at all three observed gates **in this pair**. No actual reader,
  physical overlap, safe reuse or last-use time is thereby established.

<a id="safety-stage4"></a>
## Stage 4 — buffer lifecycle, reset and recovery

Base `c09e8c3` preserved. **NO-GO unchanged.** Better discrimination
of false success is progress in the bench, not a reduction in demonstrated
device risk. Camera access and physical validation remain outside this task.

### Counter and recovery findings

[+8C and +90](../experiments/safety-counter-balance.md#counter-arithmetic)
have stock zero initialization. Post-threshold expiry can subtract from
zero before skip, producing signed −1. One qualifying report per consume
preserves the deficit; an extra one compensates one word, not both.
A zero pair occurs with skip and also without fresh transfers. No reset
after an induced guest fault is inferred.

[Independent of video](RECOVERY_SCOPE.md), menu reset, orderly OFF,
local software re-entry and loss of all volatile domains are not
interchangeable evidence. Seven synthetic backups, seven route cases
and 128 reader comparisons distinguish integrity, binding, observer
independence and writer/verification availability. If both retained
views hide the medium, 31 of 32 distinct media can falsely appear exact.
This is constructed coverage, not odds. A board-matched domain map,
per-body inventory and an independently observed recovery path under
the named failure remain necessary. See the [offline discriminators](RECOVERY_SCOPE.md#what-could-resolve-the-remaining-unknowns).

**Replay:** ring C1.70 10 schedules / 264 turns, C1.62 four controls /
132 turns; counters 7 / 6 schedules respectively. [Inputs and commands](../experiments/safety-ring.md)
and [counter evidence](../experiments/safety-counter-balance.md). No
private masters, scene bytes or camera records are included.

**Independent Astra review — PASS, L0–L1 only.** Both ring references
and both counter references were reproduced, including the three
additional C1.70 zero-pair schedules. Review distinguished cumulative
damage from individual writes and a host gate sample from a consumer.
The public checker now also rejects a missing T12 overlay in `freeze`.
All 128 synthetic reader comparisons were independently reconstructed.
The 16 existing MIPU controls per build passed. Public suite: 157 run,
150 passed, 7 optional skips; all 50 safety tests passed. Repository,
dependencies, graph and CLI checks passed. None is a hardware verdict.

## Stage 3 — state persistence and recovery boundaries

**NO-GO unchanged.** [The evidence required per failure class](STATE_PERSISTENCE.md)
now separates a restored wake cadence from restored internal state and from
verified data. Preserved `5b8266f`. [Public delta](Z6II_EXTERNAL_VALIDATION.md#stage-3-delta):
no new matched stability or recovery evidence in the checked sources.

| Check | Result and boundary |
| --- | --- |
| [IIP](../experiments/safety-frame-chain.md#safety-image-chain) | F12's old report satisfies F14 at +90 = 0 or 1. With MIPU held a different timeout still causes skip. F13 can finish non-skip without T3. Continued post-store delivery stays displaced through F22; eight later turns have no modeled W8 reads or output writes. |
| [Counter and branch](../experiments/safety-frame-chain.md#safety-counter-fork) | After six timeouts, renewed service need not restore +90. With the bit clear F18 parks at 4 but omits WAIT at 5. The separate 4.2 counter crosses its threshold one frame earlier. No-WAIT is not a successful wait. |
| [IPCU](../experiments/safety-frame-chain.md#safety-reply-chain) | Old F12 reply can satisfy F16. A separate command-only displacement persists to F22 until the schedule changes. No Core B computation or image inferred. |
| [Host lifetime](../experiments/safety-frame-chain.md#safety-host-lifetime) | Even without delayed replies a surviving orphan stage spoils a new STOP after local replacement. The previous commit survives. Not the stale-commit case. |
| [MOV](../experiments/safety-frame-chain.md#safety-av-sequence) | A new label can cover an old picture. A real 400-sample audio lag can leave all packet times intact. Equal PTS can coexist with correct decoded bytes. |
| [Replay and review](../experiments/safety-frame-chain.md) | PASS: C1.70 24 schedules; C1.62 15 confirmations. Stage 2 F13 and 16 MIPU surface regressions per build unchanged. These are replay counts, not reliability estimates. |

[Independent Astra review](../experiments/safety-frame-chain.md#acceptance-and-next-question):
PASS in scope, including direct WAIT-site checks and retest after the movie
header correction. Repository, dependency, graph and CLI checks PASS.
139 tests run, 132 passed, 7 optional RST/ZRV checks skipped. All 32 safety
tests passed. The [full guest reference](../experiments/safety-frame-chain.json)
is distinct from the host-only synthetic MOV and session tests.

## Stage 2 — external evidence and recovery validation

**What changed:** two independent failure mechanisms can mimic current
work. Clearing local state is not enough if old replies survive. Conversely
a stale interrupt can satisfy a fresh wait **without any reset**. Require
operation identity, observable quiescence and independent content checks.
No evidence justifies a lower hardware risk classification.

| Check | Result and boundary |
| --- | --- |
| [Public sources and controls](Z6II_EXTERNAL_VALIDATION.md#l0-cross-checks-not-more-boot-trials) | PASS: C1.70 raw prefix SHA and 129 published row classifications at >30. **FAIL** for agreement with the lab README >50 threshold (0/100 stock, 0/29 variants at >50). No QEMU reruns, no new camera observations. |
| [Generation and restart](../experiments/safety-recovery-validation.md#safety-restart) | **FAIL** for stale rejection: 12 of 96 constructed orderings commit stale data. Silence and old data with a fresh token are distinct controls. In 64 synthetic persistence states cached reads cannot distinguish a torn or collateral change. These counts are not frequencies. |
| [PR #32 extension](../experiments/safety-recovery-validation.md#safety-late-event) | PASS C1.70, C1.62 confirmation. Reversing delivery and expiry at one virtual tick changes the wait result despite identical final flags. No inference of physical scheduling or reset. |
| [MOV acceptance](../experiments/safety-recovery-validation.md#safety-movie-integrity) | PASS both builds: prior outputs unchanged. Three host negatives decode 15/15 but fail integrity. Two equal-size host MOVs with the same final ID and times differ in the last picture. |
| [External video graph](../experiments/safety-recovery-validation.md#safety-external-video) | C1.70 only: ZRV, RAW10/RAW12, Waveform and video metadata recorded as **open**, not reproduction. |
| [Evidence still needed](Z6II_EXTERNAL_VALIDATION.md#evidence-required-before-reconsidering-no-go) | BLOCKED for physical admission: missing exact fault, independent recovery, repeated stock-function checks and matched per-unit preservation. No outreach or device actions. |

Base `ccbe00e` preserved. [Independent acceptance](../experiments/safety-recovery-validation.md#critical-acceptance)
PASS in scope. W8 lane-3 reference and all 16 MIPU surface cases per build
passed unchanged. Public repository, graph, dependency and CLI checks PASS;
123 tests run, 116 passed, 7 optional external-tool checks skipped. The new
card, three graph records, two traces, four offline runners and two test
files are local to the separate safety branch.

## Stage 1 — accepted baseline (`ccbe00e`)

* The prior [failed-write and false-success controls](../experiments/avc-stop-pending.md#movie-file-backend)
  were retained. One new cut removes a complete sample: FFmpeg exits
  successfully with 14 pictures despite a declaration of 15. Two distinct
  later faults preserve all sample bytes but no usable MOV header.
  **Require independent counts, extents and content, not status alone.**
* A simulated timeout followed by a local reset can publish old data
  while passing readback. This is a counterexample to a proposed host
  policy, not evidence that a camera reset preserves peer state.
* On both masters these are offline results only. A physical stock
  baseline, full recovery, Core B execution and last physical buffer
  use are still missing. A [valid modeled MOV](../experiments/avc-stop-pending.md#avc-w8-lifetime)
  is not evidence that all owners have retired.

### Stage 1 acceptance checks

Base `d06810a`, no open project PRs at the 15 December snapshot.
Existing service, power and EX evidence was reviewed, not reclassified
as new firmware runs. The separate branch adds the safety documents,
one [experiment card](../experiments/hardware-safety-recovery.md), its
trace and graph entries, two runners, two test files, explicit tracked-file
allowlist entries and one link from the main status page.

* [Repository checks](../../AGENTS.md#checks-from-the-repository-root):
  dependency, file, graph and CLI help checks PASS. 113 unit tests:
  106 passed, 7 optional external RST/ZRV checks skipped. All nine new
  tests passed. The host scenario JSON repeated byte-for-byte.
* [Existing MOV backend](../experiments/avc-stop-pending.md#movie-file-backend)
  and [surface regression](../experiments/mipu-avc-frame-identity.md#inputs-and-method)
  PASS on both builds with unchanged references (16 surface cases each).
* Independent L0–L1 review reproduced all ten movie hashes using a separate
  write adapter and confirmed the claimed counts, error stores and stale
  reply counterexample. It did not retest third-party hardware reports.

## Reproduce and continue

[Stage 5 recovery](../experiments/safety-restore-inventory.md) ·
[Stage 5 surfaces](../experiments/safety-surface-lifetime.md) ·
[Stage 4 ring](../experiments/safety-ring.md) ·
[Stage 4 counters](../experiments/safety-counter-balance.md).
See the [stage 3 card](../experiments/safety-frame-chain.md), [stage 2 card](../experiments/safety-recovery-validation.md) and [original controls](../experiments/hardware-safety-recovery.md) for
methods, hashes, addresses, expected vs actual bytes and commands.
The [host-only policy](FAILURE_SCENARIOS.md) has no EG build. It is
linked from the card, not registered as a fictitious firmware run.

```sh
python3 scripts/research_graph.py index safety
python3 scripts/research_graph.py context question.safety-binding-order --build C1.70
python3 scripts/research_graph.py context question.safety-inventory-closure --build C1.70
python3 scripts/research_graph.py context exp.safety-surface-lifetime --build C1.70
python3 scripts/research_graph.py context exp.safety-frame-chain --build C1.70
python3 scripts/research_graph.py context exp.safety-short-write --build C1.70
python3 scripts/research_graph.py context question.safety-recovery --build C1.70
python3 scripts/research_graph.py context exp.safety-late-event --build C1.70
python3 scripts/research_graph.py context exp.safety-movie-integrity --build C1.70
python3 scripts/research_graph.py context exp.safety-external-identity --build C1.70
```

**Next:** prioritize the [missing per-body evidence](../experiments/safety-restore-inventory.md#inventory-open).
At L1 trace earlier callbacks through the first actual reader in a
continuous initialization path with distinct source and retained bytes.
Independently bound W3/W6 allocation
and actual reader lifetime. The practical L0 baseline still needs an
unaltered C1.70 recording with known take and mode.

**Publication.** [PR #36](https://github.com/Findefor/Z6ModKit/pull/36)
is merged. Each further stage uses a fresh research branch and its own
review. Publication is not hardware authorization.
