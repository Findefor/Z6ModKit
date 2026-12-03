# Z6ModKit research status

Updated 3 December 2026. Target Nikon Z6 II C1.62 and C1.70.

## Current question

Which stock path supplies the two bytes at offset `0xCA0F0` of resource `0x50`
before the capture producer reads them? The table initializer now supplies
a backing address in an isolated replay on both masters. Whether the third
IIP job's owner affects admission of a fourth recording frame is still open.
[Resource contents and limits](experiments/mipu-avc-frame-identity.md#resource50-limits) · [Admission question](experiments/mipu-avc-frame-identity.md#recording-admission-outcome)

The [evidence graph](../scripts/research_graph.py) indexes selected card results.
Use `context question.resource50-backing --build C1.70` (or C1.62) for the
resource trace and `question.prior-job-admission` for the paired task controls.
Append `--format json` or `--format mermaid` for other views.

## Established evidence

The shared-surface trace is covered in the research notes. Earlier
completion and descriptor controls are recorded in the experiment card.
[Shared-surface evidence](RESEARCH.md#profile-controls-on-the-shared-surface)

## Latest verification

Both controls passed on each hash-verified master. The native startup copy
initializes descriptor `+8` to zero. The first allocation in the isolated
table-initializer run yields `0xC7F00000`. The store at `0x10248250` (C1.70)
or `0x10248114` (C1.62) writes that address to the descriptor. Lookup,
setter and producer reload preserve it. The next halfword address is
`0xC7FCA0F0`, or `0x000CA0F0` when the table prefix is omitted. Both runs
stop before the load. Full boot allocation order and the halfword contents
remain open.
[Replay and addresses](experiments/mipu-avc-frame-identity.md#resource50-replay)

## Earlier admission verification

On 3 December the `--controller-input` replay passed its boundary checks on
both hash-verified masters. After request 3 completes, its scheduler owner
clears. With channel `0x38` withheld the owner stays bound and the job stays
parked. In both cases the capture producer stops before a halfword load at
backing + `0xCA0F0` (C1.70 PC `0x1030250E`, C1.62 PC `0x10301CD6`).
The lookup returns zero in the fixture. The producer emits no `0x04200001`
event. End-to-end admission is `BLOCKED`, and the hypothesis remains open.
[Paired capture runs](experiments/mipu-avc-frame-identity.md#recording-capture-pair)

The earlier cold controller at `0/0` rejects mode `0x12`. The stock selector
publishes `0x12` from the recording configuration. The continuous prefix stops
in transport before open. In a separate caller window the open request uses
the selected mode and changes the controller to `1/0x12`. A direct
entry at the factory call places a frame on the pending list (one pending,
zero ready) and stops before a word load at resource `0x29` backing + `0x48`.
[Cold control](experiments/mipu-avc-frame-identity.md#ev-avc-admission) · [Open request](experiments/mipu-avc-frame-identity.md#recording-mode-open) · [Factory boundary](experiments/mipu-avc-frame-identity.md#recording-resource29)

## Earlier AVC verification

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

## Next experiment

Trace the first stock fill or copy covering bytes `+0xCA0F0..+0xCA0F1` in
the resource returned by lookup. Compare the same allocation with the fill
omitted, and stop before the producer load on each build. Record the source
of the bytes or the first missing input.
[Prediction and limits](experiments/mipu-avc-frame-identity.md#resource50-limits)
