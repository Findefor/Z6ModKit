# Z6ModKit research status

Updated 2 December 2026. Target Nikon Z6 II C1.62 and C1.70.

## Current question

What does the card caller do with the held Y/C slot after its completion
notification or timeout?
[Experiment card](experiments/mipu-avc-frame-identity.md)

## Established evidence

The shared-surface trace is covered in the research notes. Earlier
completion and descriptor controls are recorded in the experiment card.
[Shared-surface evidence](RESEARCH.md#profile-controls-on-the-shared-surface)

## Latest verification

`PASS` on independently verified C1.70 and C1.62 masters. The native
IIP worker calls `0x421930F1` with its job index after the all-channel wait.
The handler uses the original request, releases IIP scheduler resources
and sends `0x200` to the image companion group after the idle IRQ.
The selected Y/C slot and frame-pool fields stay unchanged through the
callback. Removing channel `0x38` leaves the job queued on its indefinite
wait through the same idle IRQ and clock checkpoint.
[F1 completion replay](experiments/mipu-avc-frame-identity.md#per-job-f1-completion-and-resource-release)

The direct wakeup of an IIP job by MIPU `0x8` remains refuted. The image
task and IIP job use distinct event objects. The earlier image `0x2` path
is a separate result.
[Per-job event controls](experiments/mipu-avc-frame-identity.md#image-poll-and-per-job-iip-wait) · [Image wait replay](experiments/mipu-avc-frame-identity.md#image-flag-0x2-and-the-waiting-caller)

The offline model redirects `SVC #6` to native services, models mailbox
delivery, scheduling and the clock, and supplies MMIO status. Hardware
completion and frame generation remain `unverified`.

## First gap

The nearest identified image consumer waits for `0x200` at `1026A548`
on C1.70 and `1026A40C` on C1.62. The next store in that caller, at
`1026A554` / `1026A418` after it clears the flag, writes `[R5+0x68]`.
Its relation to the selected slot remains `unverified`.

## Next step

Resume the original card caller with the same request and `frame+0xA8`.
Compare its notification and timeout paths, watching the first write tied
to slot readiness or ownership on each build.
