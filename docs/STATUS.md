# Z6ModKit research status

Updated 13 December 2026 · Nikon Z6 II C1.62 and C1.70 · Offline only

## Current question and result

**Can the original movie writer accept known H.264 data during STOP?**
Yes, in the tested session on both builds. **Can this replay save a MOV?**
No. The file service has no backend. The test starts with known H.264 data,
not with an image recorded by a camera.

| Replay | C1.62 | C1.70 | What was actually checked |
| --- | --- | --- | --- |
| [AVC delivery](experiments/avc-stop-pending.md#avc-output-lane0) | PASS | PASS | A group of 15 synthetic results reaches the writer. Its conversion can be reversed byte for byte. |
| [STOP and ownership](experiments/avc-stop-pending.md#movie-teardown) | PASS | PASS | A reply can arrive while inputs remain pending. Teardown can clear a queue without consuming its contents. |
| [IIP and JPEG](experiments/avc-stop-pending.md#movie-jpeg-consumer) | PASS | PASS | Four JPEG still views go into Nikon `NCDT` metadata intended for `udta`. They are not video samples. |
| Input pixels → completed AVC | BLOCKED | BLOCKED | No observed encoder output links a particular Y/C buffer generation to these bytes. |
| File write and successful MOV close | BLOCKED | BLOCKED | The lower OPEN returns −1. Logical handle 1 has no container behind it. |

**What the test supplies.** A synthetic, independently decoded Annex B
stream, 15 type-4 codec completions, memory, interrupt timing and a 64 MiB
session budget. The STOP replay starts in an existing session. In separate
preview tests, a pinned software model performs the pixel work. The
[Y phase](experiments/avc-stop-pending.md#movie-iip-phase) and
[chroma row](experiments/avc-stop-pending.md#movie-iip-chroma) fixes apply
to that model, not to the camera.

**What the original code does.** With 14 results the worker is still
waiting. At 15 it sends one `0x420C0003` with a group descriptor. Output
lane 0 is separate from the Y/C input queue. The writer extracts the
parameter sets, changes the NAL framing in place and asks the file service
to handle 15 sample descriptors. An empty queue generates no packet.
An invalid reported picture type leads to a rejected group. With the original
zero budget the writer accepts the packet but discards it before reading
the payload.

**Where storage stops.** With sufficient budget, the first descriptor
(`0x80001016`, 32,414 bytes) reaches the container helper. Its null-context
check returns 3. The file service reports error 2. The writer releases its
queue entry and invokes the AVC release callback. The output entry is
retired and 486,508 bytes of stream credit are returned. The writer
records an error. This does not prove that the underlying memory was
reused or that any sample reached a file.
[Ordered events and hashes](experiments/avc-output-trace.json) ·
[Separate JPEG trace](experiments/movie-iip-deadline.json)

## Next milestone: a verifiable MOV from the existing AVC fixture

Give the file service a **minimal local backend**. Keep the synthetic
stream unchanged. Let the original writer open a real test file, create
the container, submit samples and finish it. Preserve the missing-backend
case as a negative control. Do not have a host muxer construct the result.

Verify the resulting MOV independently: check track type, sample counts,
offsets, sizes and timing against the media data, recover the expected
AVC bytes and decode the pictures. Check write, flush and close results
separately. This would test the writer and file path, **not** prove
encoding from a specific Y/C surface or recording on a camera. See also
`python3 scripts/research_graph.py context question.avc-output-mov --build C1.62`.

## What you can reproduce

- **Without firmware:** [public checks](../README.md#quick-start) validate
  the tracked files, dependencies, evidence graph and synthetic tests.
  Use `python3 scripts/research_graph.py index 420C0003`, then
  `python3 scripts/research_graph.py context claim.avc-output-writer --build C1.70`
  (or `C1.62`). A graph link is not a continuous execution trace.
- **With private inputs:** [replay commands and input hashes](../README.md#replay-the-movie-path)
  cover both builds. The [experiment card](experiments/avc-stop-pending.md)
  lists the original code addresses, supplied events, controls and optional
  model sources. Short historical revision IDs in the cards refer to the
  original research checkouts; they are not required to run the published code.

## Related video work

- [Frontend slot writes](experiments/frontend-surface-request.md#preview-writer):
  the model writes 1,146,840 new bytes per slot on each build; without
  launch it writes none. This does not raise group-5 bits 26/27.
  [Pool ownership](experiments/pool-origin.md) and a PREVIEW index
  change cannot identify an exposure.
- [MIPU callback timing](experiments/mipu-callback-order.md) separates
  interrupt assertion, actual plane writes and guest reads. The
  [tone-bank replay](experiments/mipu-tone-bank-pixels.md) changes modeled
  pixels. The [host color fit](experiments/host-tone-fit.md) is not
  in-camera LUT support.
- [Capture diagnostics](experiments/frontend-owner.md) and the
  [ZRV export manifest](experiments/zrv-export-manifest.md) distinguish
  captured data from donor copies. A host PCM fix restores sample
  positions, not just track length. [IMU timing](experiments/imu-sidecar.md)
  uses external sources and host fixtures, not a verified Z6 II gyro stream.
- [Open Gate comparison](experiments/open-gate-transfer.md) and
  [source decisions](RESEARCH.md#external-methods-and-integration-decisions-6-december-2026)
  identify which methods transfer and which camera claims remain untested.

## Earlier package and recording evidence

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

## Group 0x20 route verification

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

## Open question about resource 0x50

Watch the first producer of the two bytes at resource `0x50` backing +
`0xCA0F0` before the resource worker reads its source pointer. Identify
the bytes' source and whether it belongs to a verified incoming file.
[Next experiment](experiments/mipu-avc-frame-identity.md#group20-backing-next)
