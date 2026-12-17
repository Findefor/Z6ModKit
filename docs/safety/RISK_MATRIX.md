# Risk and admission matrix

17 December 2026 · Z6 II C1.70 primary. C1.62 confirms selected results
only. This is a proposed engineering policy (`inferred`), not a Nikon
risk scale, a probability estimate or authorization. Classify by the
**highest credible consequence of failure**, including dependencies, not
the intended duration of a change. Ordinary stock photography is L2
despite normal file/counter updates; a test that deliberately changes
persistent calibration is not. An unknown write or reset boundary cannot
be assigned the safer category by assumption.

| Level | Scope and credible loss | Minimum evidence and control to admit | Limit and decision now |
| --- | --- | --- | --- |
| L0 | Read-only static analysis, existing files and references. Wrong build, misattribution, private data leakage or loss of originals. | Pin provenance, digest, address space and units; reject a mismatched input; read originals, keep private inputs local. | **GO** for local analysis and public-source review only. No observation of live state. |
| L1 | Synthetic state and offline execution. False confidence from stubs, implausible timing, environment or output damage. | Confine writes to disposable fixtures, bound memory and progress, verify input identity before execution, compare clean and specifically faulted controls; review actual bytes and independent outputs. | **GO** offline. Unsupported peripherals, unobserved durability and omitted consumers stay unknown. |
| L2 | Observe normal stock operation, e.g. two ordinary recordings. Lost clip, media/thermal interruption, normal changes to file numbers, settings and counters. | Separate task; confirmed stock build, standard healthy operating conditions, noncritical media, prior settings recorded, visible STOP/write completion, unique take markers and independent readback. Stop on abnormal indications. | **Not authorized**. First candidate only: [stock reference](HARDWARE_VALIDATION.md). No fault induction, service mode or required firmware change. |
| L3 | Temporary experimental runtime state. Hang, stale frame, buffer misuse, incomplete file, actuator or thermal stress; indirect durable effects possible. | Bound writers, consumers, time, temperature and memory; show absence of durable changes, independent disable, cancellation, full quiescence, fresh restart and verified baseline after every relevant interruption. Compare stale replies and retained state, not just normal exit. | **NO-GO**. RAM-only intent is insufficient; elevate if durability or boot is at risk. STOP is not a last-use fence. |
| L4 | Persistent settings outside ordinary capture, configuration, per-unit data or resident experiment. Loss of identity, calibration, authorization or usability. | L3 evidence plus mapped mutation set, independently verified specimen-specific baseline and restore, interruption-safe consistency checks and supported escalation. Test rollback without the experiment; compare every affected domain. | **NO-GO**. Menu export, masked equality and stock package are not complete backups. A boot dependency is L5. |
| L5 | Any change able to prevent normal startup, update, independent recovery or access to required state. Loss of the body or need for service. | Specific fault/revision evidence for recovery without the failed component or normal UI, independent readback, preserved per-unit state and verified service limits; distinguish failure of recovery itself. | **NO-GO**. No matched, independently demonstrated Z6 II route. Never induce a boot fault to qualify the first experiment. |

A **GO** applies only to the scoped work, not the next level. No accumulated
score offsets a missing hard requirement. A new task is necessary for any
physical interaction and by itself would not close an evidence gap.

## Requirements for a future experimental system

At L1, [scheduled rows and both AVC planes](../experiments/avc-w8-row-selection.md#row-result)
distinguish a future slot, an older surface, a blank pair and a new W1
with mixed input. The absence of W6 writes in that interval invalidates neither
the [separate overlap control](../experiments/safety-surface-lifetime.md)
nor the need for an independent last-consumer witness before reuse.
[Later reads](../experiments/safety-w3-last-read.md) reach two earlier W3
generations within one evaluation. A last touch in channel 0 does not
exclude other consumers. Require separate Y and C allocation bounds,
owner changes, all readers and an actual release before inferring safe reuse.
In the [later W4 interval](../experiments/safety-post-roll.md#post-result)
a model refusal preceded a zero return with neither committed nor
failed transaction bytes. Require positive transfer evidence; no
hardware overwrite or recovery outcome follows.

| Requirement | Discriminating acceptance test | Evidence today / missing proof |
| --- | --- | --- |
| Optional and off by default | Absent data and disabled feature must preserve the same observable stock behavior; compare a valid distinct payload as a sensitivity control. No resident dependency may be hidden in “off”. | [Host controls](FAILURE_SCENARIOS.md) preserve synthetic output. [Z30](EXTERNAL_EVIDENCE.md) distinguishes optional behavior from persistent installation. No Z6 II proof. |
| Preflight before effects | Match camera/build/module hashes, interface and resource versions, format, length, integrity and semantics. Corrupt, incompatible or incomplete input must not start experimental work. | Master hash gate on actual replays; synthetic schema controls only for optional data. CRC is not authenticity or semantic validation. |
| Minimize persistence and isolate failure | Default to no persistent writes. Account for all aliases, indirect callbacks, reset domains, card and per-unit side effects. Keep bounded resources and an independent means of disabling an experiment. | [Power and persistence map](RECOVERY.md) incomplete. Disabling a feature does not remove a resident change. |
| Distinguish acknowledged from stored bytes | Reopen independently; compare generation, both FATs, size, bytes and A/V through the last packet. Account for failure before and after commit; recheck after retry. | [Virtual media counterexamples](../experiments/safety-media-faults.md): valid video can mask a stale block or lost audio. Host fault model only. No causal link to a refused IIP transaction, guest durability or camera recovery. |
| Preserve ownership through shutdown | Separate receipt, completion, final consumer, release, storage commit and verified readback. Bound waits and block restart until prior work cannot be mistaken for new work. | [W8 lifetime](../experiments/avc-stop-pending.md#avc-w8-lifetime), [IPCU](../experiments/avc-stop-pending.md#avc-w8-port) and [short writes](../experiments/hardware-safety-recovery.md) provide counterexamples. [Full guest STOP](../experiments/avc-w8-finalization.md#final-result): 53 staged, 51 saved, final count zero. Require a sample-by-sample reconciliation; no target shutdown guarantee. Epoch reuse fails the host-only negative control. |
| Make errors independently visible | Record stage, epoch, first failing operation, actual/expected lengths and per-domain readback; retain the last verified artifact separately. Preserve the first error across cleanup without logging private payloads. | Two different failures can leave identical bytes. A file hash alone does not tell where a failure occurred. Atomic publication is a host assumption, not camera behavior. |
| Distinguish readiness from freshness (L1, L4/L5 implications) | Change every synthetic backing byte with and without retained ready state. Verify every domain and its generation independently, including copy boundaries. | [C1.70 EX](../experiments/safety-state-binding.md#binding-readers): six valid child pointers coexist with entirely old data. The [next stock consumer](../experiments/safety-ex-consumer.md#consumer-freshness) uses that old state; all its observed loads can miss a stale 24-byte parent. Compare full domains and check that observation itself is neutral. No evidence that physical reset preserves this state. Do not clear the risk without actual reset coverage, publication order and an independent post-fault observer. |
| Recover independently | Prove access without the experimental component and verify what survived using a different observer. Include unavailable media, failed restoration, omitted per-body fields and a reset that leaves a peer alive. | [Four distinct outcomes](RECOVERY.md#four-outcomes-four-different-acceptance-tests). Independent Z6 II recovery and complete restoration remain unverified. |

**Next gate:** obtain discriminating evidence for reset coverage and late
work across a restart. Any reachable unaccounted writer, stale reply,
unsupported build or missing postcondition vetoes a claim of reversibility.
