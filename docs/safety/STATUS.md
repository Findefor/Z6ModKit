# Hardware safety and recovery — decision record

15 December 2026 · Nikon Z6 II · C1.70 primary, C1.62 confirmation only.
[Main research status](../STATUS.md) remains the N-Log team's working
record. This independent track changes no recording-pipeline result.

**NO-GO for physical modification or deliberate faults.** No independently
verified Z6 II C1.70 emergency recovery or complete per-body restore was
found. A [December claim](EXTERNAL_EVIDENCE.md#z5-rescue-a-narrowly-scoped-induced-failure-and-recovery)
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
| Review named external projects | PASS, dated scope | [Six projects, other bodies, history and issue/PR ledger](EXTERNAL_EVIDENCE.md). No independent reproduction of their hardware reports. |
| Classify risks | PASS, policy | [L0–L5 and architectural gates](RISK_MATRIX.md). Only L0–L1 in this task. |
| Bound permanent state | BLOCKED | [Known retention, exclusions and unknowns](RECOVERY.md). SPI2 identity, reset/rail coverage, all writers and per-unit state incomplete. |
| Prepare and execute fault models | PASS, scoped | [20 synthetic scenarios](FAILURE_SCENARIOS.md), plus [four write cuts and a control per build](../experiments/hardware-safety-recovery.md). |
| Check recovery in the model | PASS for same-session reinit; **FAIL** after loss of local epoch | With a surviving late peer reply a recreated local session accepts stale data. Reinit does not repair persistent write faults or restore a failed clip. |
| Prepare stock validation | PASS for method; target execution UNVERIFIED | [Method and negative controls](HARDWARE_VALIDATION.md). No qualifying stock C1.70 input here. |
| Confirm Z6 II reversibility | UNVERIFIED | No controlled restoration of a specified temporary or persistent change across the affected domains. |
| Confirm Z6 II emergency recovery | UNVERIFIED | No independent C1.70 failure-to-recovery comparison. Other bodies and normal OFF/ON do not count. |
| Allow hardware modifications | **NO-GO** | No L3–L5 admission. A new task alone cannot supply missing technical evidence. |

## What changed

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

## Acceptance checks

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

Start at [the card](../experiments/hardware-safety-recovery.md) for
methods, hashes, addresses, expected vs actual bytes and commands.
The [host-only policy](FAILURE_SCENARIOS.md) has no EG build. It is
linked from the card, not registered as a fictitious firmware run.

```sh
python3 scripts/research_graph.py index safety
python3 scripts/research_graph.py context exp.safety-short-write --build C1.70
python3 scripts/research_graph.py context question.safety-recovery --build C1.70
```

**Next:** prioritize attributable board/revision evidence for reset
scope and per-unit preservation. In parallel at L1, discriminate a
one-sided restart from full peer quiescence and test durability after
an apparently successful write. The practical L0 baseline needs an
unaltered C1.70 recording with known take and mode. None of these
results alone would establish safe modification.
