# Z6ModKit research status

Updated 1 December 2026. Target Nikon Z6 II C1.62 and C1.70.

## Current question

Which completed MIPU/IIP image supplies the Y and C samples sent to AVC for card
recording? Track frame generation and slot ownership through submission and
consumption. [Experiment card](experiments/mipu-avc-frame-identity.md)

## Established evidence and GitHub sync

- `emulated` on both builds. MIPU writes the two plane addresses also seen at
  IIP input node `01` in the tested model. The public report and trace are in
  GitHub `main` at `9d04b16`. [Shared-surface evidence](RESEARCH.md#profile-controls-on-the-shared-surface)

## Unknowns

`unverified` on both builds. Firmware-derived completion and slot ownership,
frame lifetime, and corresponding pixel contents at AVC are open. Card N-Log
transfer and encoded bit depth require separate observations.

## Latest verification

`PASS` on macOS arm64 with Python 3.9.6. The shared-surface replay matched its
hash-bound reference in 16 cases per build. [Exact commands and limits](experiments/mipu-avc-frame-identity.md)

## Next step

Trace the stock completion callback and the ready-slot transition on C1.70,
then locate and test both on C1.62. Use two actual firmware-derived generations
with both plane descriptors. Check repeated notification, reuse of a buffer
address, and rejected enqueue as separate controls.
