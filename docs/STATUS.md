# Z6ModKit research status

Updated 2 December 2026. Target Nikon Z6 II C1.62 and C1.70.

## Current question

Which completed MIPU/IIP image supplies the Y and C samples sent to AVC for card
recording? Track the completion and slot ownership through submission and
consumption. [Experiment card](experiments/mipu-avc-frame-identity.md)

## Established evidence

The shared-surface trace is covered in the research notes. Earlier
completion and descriptor controls are recorded in the experiment card.
[Shared-surface evidence](RESEARCH.md#profile-controls-on-the-shared-surface)

## Latest verification

`PASS` on C1.70 and C1.62 for bounded MIPU0 registration and raw-event dispatch.
The image task builds request `0x42190802`, the worker installs the image
callback in `C180961C`, and IRQ status `0x1000` calls it. `C1809620` is the
MIPU1 callback slot. The MIPU1 worker write and IRQ load were reproduced with
a diagnostic instance selector. The image callback loads its own context.
Two deliveries before any IIP completion each signal both event groups.
The earlier IIP/AVC test still passes for both planes and the full-ring rejection.
[Registration commands and controls](experiments/mipu-avc-frame-identity.md#raw-event-handler-registration) · [Descriptor controls](experiments/mipu-avc-frame-identity.md#completion-and-descriptor-controls)

## First gap

`BLOCKED` at event delivery to a specific IIP job. The firmware reaches the
RTOS flag-set API with uninitialized event handles in this model. A separate
native wait targets one of the emitted masks. We have yet to run that wakeup
with an active job and observe the first change in Y/C slot ownership or readiness.
The stock caller that selects MIPU1 also remains unverified.

## Next step

On C1.70, replay the event-group creation and follow the registered IRQ through
the real waiter and the first write to an active IIP job or its owned Y/C slot.
Use the same job for an early event and a repeated raw delivery. Then check
whether the slot reaches `frame+0xA8` and the AVC ring. Repeat on C1.62 with its
own addresses and state.
