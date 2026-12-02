# Z6ModKit research status

Updated 2 December 2026. Target Nikon Z6 II C1.62 and C1.70.

## Current question

Where does the per-job IIP completion path first change the readiness or
ownership of the selected Y/C slot?
[Experiment card](experiments/mipu-avc-frame-identity.md)

## Established evidence

The shared-surface trace is covered in the research notes. Earlier
completion and descriptor controls are recorded in the experiment card.
[Shared-surface evidence](RESEARCH.md#profile-controls-on-the-shared-surface)

## Latest verification

`PASS` on independently verified C1.70 and C1.62 masters. Direct wakeup of
a parked IIP job by MIPU `0x8` is refuted in the card and matching-mask
controls. The MIPU setter and per-job waiter use distinct event objects.
[Per-job event-object controls](experiments/mipu-avc-frame-identity.md#image-poll-and-per-job-iip-wait)

The auxiliary IIP IRQ path uses the bound request to dispatch `0x42193081`,
whose callback sets `0x2` in the image group shared with MIPU `0x8`. The
image waiter preserves the bits. The replay covers expiry, a preexisting
`0x2`, arrival between poll and queuing, and arrival after queuing. In the
tested mode, the original caller updates its mode record and posts
notifications on both success and timeout. The watched request, job and
Y/C slot fields remain unchanged throughout the continuation.
[Image flag and caller replay](experiments/mipu-avc-frame-identity.md#image-flag-0x2-and-the-waiting-caller)

The model routes `SVC #6` to native kernel services, bypasses ready-list
scheduling and resumes the saved wait context after native wake or expiry.
It supplies MMIO status and models packet delivery and the clock. Hardware
completion and frame generation remain `unverified`.

## First gap

The per-job positive control reaches the original request load in the
`0x421930F1` callback with the selected slot still held. The first write
that changes readiness or ownership remains `unverified` beyond that load
at `1038AF5E` on C1.70 and `1038A24A` on C1.62.

## Next step

Continue the C1.70 per-job completion callback with the same request and
`frame+0xA8`, watching the selected slot and its owner. Compare with the
same job state without IIP completion and repeat on C1.62.
