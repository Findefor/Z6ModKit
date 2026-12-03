# Z6ModKit research status

Updated 2 December 2026. Target Nikon Z6 II C1.62 and C1.70.

## Current question

How does the incoming-frame controller admit a mode-`0x12` frame to the
card graph before the verified AVC path? The downstream hardware boundary
is the encoder response to `[0x24070454] = 2`.
[Experiment card](experiments/mipu-avc-frame-identity.md#timer-driven-avc-consumption)

The [evidence graph](../scripts/research_graph.py) indexes selected card results.
Start with `context question.admitted-to-command --build C1.70` for the
admitted-request boundary or `context claim.direct-mipu-wake --build C1.62`
for the matching-mask control. Add `--format json` or `--format mermaid`
for a machine-readable view or diagram. The graph cites the recorded runs.

## Established evidence

The shared-surface trace is covered in the research notes. Earlier
completion and descriptor controls are recorded in the experiment card.
[Shared-surface evidence](RESEARCH.md#profile-controls-on-the-shared-surface)

## Latest verification

`PASS` on C1.70 and C1.62, with each EG master checked against its own
SHA-256. The native session opener activates both workers from idle after
a modeled response on registered device IRQ `0xFA`. A modeled expiration of the registered timer IRQ `0xAC` wakes
the outer AVC worker. It appends the queued record and signals the inner
worker with bit `0x10`. In the tested 4K preset a depth of two produces
no read. At three, the worker takes the first three records. From two
empty banks it needs a second group of three before programming the encoder.
[Service, conditions and address map](experiments/mipu-avc-frame-identity.md#timer-driven-avc-consumption)

Starting each input at card graph node 3, six separate native requests
acquire slots 0–5 from the stock pool. Request 6 reaches the writer last.
All twelve Y/C addresses and the subsequent command `[0x24070454] = 2`
match with and without its IIP channel `0x38` completion. In the latter
case the job remains parked and the card wait expires. No additional
IIP completion gate was observed up to this command. The driver then
waits for bit 1. Device-side reads and pixel readiness remain unverified.
[Request provenance and controls](experiments/mipu-avc-frame-identity.md#timer-driven-avc-consumption)

Withholding completion earlier, at request 3, leaves the first bank
populated. The next caller would overwrite the input that still belongs
to request 3. The trace stops before that store with no fourth request
submitted and no encoder command.
[Card wait](experiments/mipu-avc-frame-identity.md#card-caller-input-address-guard) · [Native submit](experiments/mipu-avc-frame-identity.md#native-card-dispatch-to-avc)

Earlier controls distinguish the per-job IIP event from the shared image
event and establish the native F1 callback and scheduler release.
[F1 and release](experiments/mipu-avc-frame-identity.md#per-job-f1-completion-and-resource-release) · [IIP event controls](experiments/mipu-avc-frame-identity.md#image-poll-and-per-job-iip-wait)

## First gap and next step

The incoming-frame controller in the fixture has state/mode `0/0` and
rejects mode `0x12` on both builds. Find the original controller start
and mode transition, then follow a frame through nodes 0–2 to the tested
node-3 boundary. The six-request result establishes downstream descriptor
provenance under that admission condition. It leaves the number of
independent image generations open.
