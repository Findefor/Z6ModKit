# Z6ModKit research status

Updated 4 December 2026. Target Nikon Z6 II C1.62 and C1.70.

## Current question

Which incoming file span supplies the two sample bytes in resource
`0x50` backing before the worker uses them? The conditional data call
targets group `0x20` with `0x168000` bytes from RAM. A separate conditional
call targets the footer with four `ENDM` bytes from the executing master.
The actual external sample, installed footer, physical placement and the
effect of prior IIP completion on fourth-frame admission remain open.
[Resource data and footer](experiments/mipu-avc-frame-identity.md#group20-resource-write) · [Admission question](experiments/mipu-avc-frame-identity.md#recording-admission-outcome)

Use `python3 scripts/research_graph.py context question.group20-backing-origin --build C1.70`
(or C1.62) for the source spans, controls and first missing link.

## Established evidence

The shared-surface trace is covered in the research notes. Earlier
completion and descriptor controls are recorded in the experiment card.
[Shared-surface evidence](RESEARCH.md#profile-controls-on-the-shared-surface)

## Latest verification

On C1.62 and C1.70 the five decoded members reached their respective
first consumers. Resource `0x4F` exceeded its group `0x1F` length limit.
Resource `0x50` passed the group `0x20` guard. The separate success-side
windows reached a data call from model backing `0xC7F00000` to `0x13E80000`
and a footer call from the executing master's initialized RAM to
`0x13FFFFFC`. Both runs passed their argument checks and stopped before
each backend operation. Incoming file provenance for backing + `0xCA0F0`
and the installed footer are `BLOCKED`.
[Five package consumers](experiments/mipu-avc-frame-identity.md#group20-update-routes) · [Footer source by build](experiments/mipu-avc-frame-identity.md#group20-footer-source)

## Earlier EG-master verification

On C1.70 and C1.62, moving the modeled package base from `0x82000000` to
`0x86000000` moves the EG-master pointer in catalog slot 4 by the same
delta. Its byte count excludes the two-byte member CRC. Clearing the master
bit leaves both slot fields zero. All four build/base runs passed. The descriptor
exports CPU-visible base `0x10020000` and capacity `0x02940000` for group 2.
In a separate conditional window the first data-block call has destination
`0x10040000`, source member + `0x20000` and length `0x20000`. The control
and data windows each stop before the operation. Physical placement and
group `0x20` coverage are `BLOCKED`.
[Pair and selector](experiments/mipu-avc-frame-identity.md#eg-ram-member-pair) · [Block arguments and limits](experiments/mipu-avc-frame-identity.md#eg-ram-first-block)

## Earlier header verification

On C1.70 and C1.62 the native parser requests eight bytes at raw package
offsets `0x8E104` and `0x8E118`. The first fragment reaches the ID filter.
The second reaches an EG RAM copy and a type-3 version record. A seven-byte
return at either read gives status `0xD` and zero catalog entries. The
baseline and both short-read controls passed on each build.
[Replay and limits](experiments/mipu-avc-frame-identity.md#eg-fragment-replay)

## Earlier package verification

The full C1.70 package passed its SHA-256 and CRC checks. The local decoder
returned five members. All five passed their size, SHA-256 and CRC checks
and matched the previously extracted files byte for byte. The earlier C1.62
package replay also verified the container and its five members.
[Inputs and reproduction](experiments/mipu-avc-frame-identity.md#group20-source-corpus)

The master contains the expected comparison word `ENDM` on each build.
The external footer lies beyond both linked master ranges. The two stock
address converters preserve the group, sample and footer addresses. The
external footer and sample check is `BLOCKED` on both builds.
[Address mapping](experiments/mipu-avc-frame-identity.md#group20-source-map) · [Marker evidence](experiments/mipu-avc-frame-identity.md#group20-source-marker)

## Earlier transfer verification

On each hash-verified master, the phase-8 loader programs a transfer of
`0xCA100` bytes and the whole-resource loader programs `0x168000` bytes.
Both requests start at `0x13E80000` and target the allocated backing. After
the start write, the native driver reaches a wait for bit `0x2` or `0x4`,
respectively. Both master-only runs stop earlier at `0x13FFFFFC`, the
address checked for the external `ENDM` marker.
[Transfer sites and limits](experiments/mipu-avc-frame-identity.md#resource50-fill-command)

With a synthetic source, executing the programmed transfer in the model
makes the subsequent isolated capture load return the source tag
(`0x5217` or `0xA6C3`). With the same valid command and the bus copy
withheld, the load returns the destination's initial zero. Per build,
eight modeled controls passed and both master-only runs were `BLOCKED`.
[Paired controls](experiments/mipu-avc-frame-identity.md#resource50-fill-controls)

## Earlier allocation verification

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

Watch the first producer of the two bytes at resource `0x50` backing +
`0xCA0F0` before the resource worker reads its source pointer. Identify
the bytes' source and whether it belongs to a verified incoming file.
[Next experiment](experiments/mipu-avc-frame-identity.md#group20-backing-next)
