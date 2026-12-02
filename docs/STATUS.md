# Z6ModKit research status

Updated 2 December 2026. Target Nikon Z6 II C1.62 and C1.70.

## Current question

What follows the shared image-task poll of MIPU flag `0x8`, and where does the
image task match the IIP completion request to a ready Y/C slot?
[Experiment card](experiments/mipu-avc-frame-identity.md)

## Established evidence

The shared-surface trace is covered in the research notes. Earlier
completion and descriptor controls are recorded in the experiment card.
[Shared-surface evidence](RESEARCH.md#profile-controls-on-the-shared-surface)

## Latest verification

`PASS` on C1.70 and C1.62. The original kernel creates distinct event objects
for the image task and the IIP job. The image task polls MIPU flag `0x8` with
zero timeout and preserves the bit. The IIP worker stays queued after MIPU
IRQ and redelivery, including the control where it also waits for mask `0x8`.
In the card case, all IIP channel flags are required to resume the same
worker. Its completion callback looks up the original request for the
selected Y/C slot. The watched slot and pool fields show no change through
that lookup. [Commands and observations](experiments/mipu-avc-frame-identity.md#image-poll-and-per-job-iip-wait)

## First gap

The tested direct wakeup from MIPU flag `0x8` to an IIP job is refuted. The
image poll and the parked job receive different handles. The first open edge
is what the image-side callers do after the shared-group poll and follow-up
wait for flag `0x2`. The first completion-dependent write to the selected
slot or its owner is still `unverified`.

## Next step

On C1.70, find the native setter of `0x2` on the same image event object and
resume the image caller from `103D2BCA` or `103D2EB8`. Watch whether that
continuation submits the same frame's IIP request. Follow the IIP completion
callback beyond the request lookup to the first write tied to `frame+0xA8`.
