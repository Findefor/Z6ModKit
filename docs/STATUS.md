# Z6ModKit research status

Updated 2 December 2026. Target Nikon Z6 II C1.62 and C1.70.

## Current question

What allows the AVC worker to read the selected Y/C planes after queue
admission, and where does IIP completion enter that decision?
[Experiment card](experiments/mipu-avc-frame-identity.md)

## Established evidence

The shared-surface trace is covered in the research notes. Earlier
completion and descriptor controls are recorded in the experiment card.
[Shared-surface evidence](RESEARCH.md#profile-controls-on-the-shared-surface)

## Latest verification

`PASS` on independently verified C1.70 and C1.62 masters. The mode
`0x12` graph advances from the card caller through nodes 3, 4 and 5.
The native worker invokes the callback that reads `frame+0xA8` and
submits the same selected Y/C descriptor. Both the IIP completion case
and the 1000-tick card timeout case reach submit. In the timeout case
the job still holds the original request and waits for channel `0x38`.
The original AVC queue and adapter accept the same descriptor in both.
[Native card dispatch and AVC controls](experiments/mipu-avc-frame-identity.md#native-card-dispatch-to-avc)

The worker calls `0x421930F1` directly in the completion case. The IIP
mailbox carries the initial request. The card caller clears its saved
input Y at `[R5+0x68]` on both return paths.
[F1 completion](experiments/mipu-avc-frame-identity.md#per-job-f1-completion-and-resource-release) · [Card wait and reader checks](experiments/mipu-avc-frame-identity.md#card-caller-input-address-guard)

The direct wakeup of an IIP job by MIPU `0x8` remains refuted. The image
task and IIP job use distinct event objects. The earlier image `0x2` path
is a separate result.
[Per-job event controls](experiments/mipu-avc-frame-identity.md#image-poll-and-per-job-iip-wait) · [Image wait replay](experiments/mipu-avc-frame-identity.md#image-flag-0x2-and-the-waiting-caller)

The offline model redirects `SVC #6` to native services, models mailbox
delivery, task switches and the clock, and supplies MMIO status. AVC
consumption starts at its native consumer entry on a separate stack.
Hardware completion and frame generation remain `unverified`.

## First gap

Automatic AVC service timing remains open. After adapter admission, the
native ring worker defers its read at a depth below three. The tested
single record leaves the depth at one on both paths. The actual Y/C use
after the reader call remains `unverified`.

## Next step

Follow the AVC service trigger and repeat the two IIP cases with two
independently sourced descriptors already in the ring. Trace the same
request's record through the actual reader to the first Y/C consumer.
