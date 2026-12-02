# Z6ModKit research status

Updated 1 December 2026. Target Nikon Z6 II C1.62 and C1.70.

## Current question

Which completed MIPU/IIP image supplies the Y and C samples sent to AVC for card
recording? Track the completion and slot ownership through submission and
consumption. [Experiment card](experiments/mipu-avc-frame-identity.md)

## Established evidence and GitHub sync

- `emulated` on both builds. GitHub `main` contains the earlier shared-surface
  trace. The completion and slot tests add a local result on top of
  `82f7ec6`. [Shared-surface evidence](RESEARCH.md#profile-controls-on-the-shared-surface)

## Latest verification

`PASS` on C1.70 and C1.62. The native MIPU guard suppresses repeated completion
in a single arm cycle. The native IIP IRQ dispatch follows the currently
bound job. Both planes from two natively acquired card slots reach the IIP
terminal and the AVC ring. A duplicate request is accepted, the pool reuses a
slot address, and the full ring rejects the offer without advancing the
accepted counter. [Commands, addresses and controls](experiments/mipu-avc-frame-identity.md#completion-and-descriptor-controls)

## First gap

`unverified`. The startup state has zero raw-event callback pointers at
`C180961C/C1809620`. The separate image-event consumer counts duplicate
deliveries. Its link to a completed IIP job that marks the specific card slot
ready remains open.

## Next step

Capture the stock write to the MIPU raw callback slots during image-task
initialization. If the real callback reaches the decoder, follow the resulting
job and both planes through the first ready-slot transition.
