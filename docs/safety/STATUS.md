# Hardware safety and recovery — decision record

15 December 2026 · Nikon Z6 II · C1.70 primary, C1.62 confirmation only.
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
| Distinguish structural and content faults | PASS on host fixtures | [Seven decodable negatives and three isolated header changes](../experiments/safety-frame-chain.md#safety-av-sequence). No actual camera A/V measurement. |
| Confirm Z6 II reversibility | UNVERIFIED | No controlled restoration of a specified temporary or persistent change across the affected domains. |
| Confirm Z6 II emergency recovery | UNVERIFIED | No independent C1.70 failure-to-recovery comparison. Other bodies and normal OFF/ON do not count. |
| Allow hardware modifications | **NO-GO** | No L3–L5 admission. A new task alone cannot supply missing technical evidence. |

<a id="safety-stage4"></a>
## Stage 4 — buffer lifecycle, reset and recovery

Base `c09e8c3` preserved. **NO-GO unchanged.** Better discrimination
of false success is progress in the bench, not a reduction in demonstrated
device risk. Camera access and physical validation remain outside this task.

### Handoff to N-Log (C1.70 first)

* [Draft #33](https://github.com/Findefor/Z6ModKit/pull/33) reviewed at
  [29073ed](https://github.com/Findefor/Z6ModKit/blob/29073ed9686172f39b6043f34c016c7bb852663e/docs/experiments/avc-stop-pending.md#avc-w8-frame30),
  base `d06810a`. Its F12 IDR reads the earlier **W3**, not later W8;
  five P-skips are not five independent pixel reads. No saved MOV is
  implied. Here node 5.2 remains closed. These are **different guests**.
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

Start at the [stage 3 card](../experiments/safety-frame-chain.md), [stage 2 card](../experiments/safety-recovery-validation.md) and [original controls](../experiments/hardware-safety-recovery.md) for
methods, hashes, addresses, expected vs actual bytes and commands.
The [host-only policy](FAILURE_SCENARIOS.md) has no EG build. It is
linked from the card, not registered as a fictitious firmware run.

```sh
python3 scripts/research_graph.py index safety
python3 scripts/research_graph.py context exp.safety-frame-chain --build C1.70
python3 scripts/research_graph.py context exp.safety-short-write --build C1.70
python3 scripts/research_graph.py context question.safety-recovery --build C1.70
python3 scripts/research_graph.py context exp.safety-late-event --build C1.70
python3 scripts/research_graph.py context exp.safety-movie-integrity --build C1.70
python3 scripts/research_graph.py context exp.safety-external-identity --build C1.70
```

**Next:** prioritize attributable board/revision evidence for reset
scope and per-unit preservation. At L1, trace output-specific writes after
ring wrap. Keep both lane schedules fixed and require an independent
content witness.
The practical L0 baseline needs an
unaltered C1.70 recording with known take and mode. None of these
results alone would establish safe modification.
