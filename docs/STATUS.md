# Z6ModKit research status

Updated 2 December 2026. Target Nikon Z6 II C1.62 and C1.70.

## Current question

What changes readiness or ownership of the IIP output slot before the
AVC-side frame read?
[Experiment card](experiments/mipu-avc-frame-identity.md)

## Established evidence

The shared-surface trace is covered in the research notes. Earlier
completion and descriptor controls are recorded in the experiment card.
[Shared-surface evidence](RESEARCH.md#profile-controls-on-the-shared-surface)

## Latest verification

`PASS` on independently verified C1.70 and C1.62 masters. In the card
caller's image state, `[R5+0x68]` remembers the input surface's Y address
while the caller waits for `0x200`. A second code path compares its input
Y to this field to decide whether to retry. The native card caller clears
the field both after notification and after a 1000-tick timeout.
[Card wait and reader checks](experiments/mipu-avc-frame-identity.md#card-caller-input-address-guard)

The worker calls `0x421930F1` directly with `BLX`. The modeled mailbox only
carries the starting card request. With the idle IRQ omitted, the worker
enters F1 and stays in the scheduler's idle wait while the card task times
out. The selected Y/C slot was removed from the card list and bound to
that IIP job before the card wait. The post-wait store leaves the slot and
the watched frame-pool fields unchanged.
[F1 completion replay](experiments/mipu-avc-frame-identity.md#per-job-f1-completion-and-resource-release)

The direct wakeup of an IIP job by MIPU `0x8` remains refuted. The image
task and IIP job use distinct event objects. The earlier image `0x2` path
is a separate result.
[Per-job event controls](experiments/mipu-avc-frame-identity.md#image-poll-and-per-job-iip-wait) · [Image wait replay](experiments/mipu-avc-frame-identity.md#image-flag-0x2-and-the-waiting-caller)

The offline model redirects `SVC #6` to native services, models mailbox
delivery, scheduling and the clock, and supplies MMIO status. Hardware
completion and frame generation remain `unverified`.

## First gap

The first readiness or ownership change tying the selected IIP output
slot to AVC remains `unverified`. Static AVC-side candidates read
`frame+0xA8` at `1026B224` on C1.70 and `1026B0E8` on C1.62.

## Next step

Trace the native path that makes the selected output slot available to
that AVC caller. Preserve the request and both planes and identify the
first state change that depends on IIP processing.
