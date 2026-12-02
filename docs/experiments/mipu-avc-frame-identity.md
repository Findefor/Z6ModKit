# MIPU → AVC frame identity on Nikon Z6 II

## Question and discriminator

Does AVC receive the same completed generation of image data that MIPU/IIP
produced, or can a repeated notification or recycled address look like a new
frame? Follow a firmware-derived completion and generation through ownership of
both Y/C planes, ready-slot transition, successful enqueue, dequeue, and pixel
samples at AVC. A repeated notification, reused address with new ownership, or
failed enqueue must remain distinguishable from a new completed frame.

The replay in this card checks a prerequisite. Moving a synthetic backing
allocation must move both MIPU plane registers and the IIP input descriptor in
both allocation paths. That tests shared descriptor construction upstream.

## Inputs and method

| Nikon Z6 II firmware | Nikon package SHA-256 | EG master SHA-256 |
| --- | --- | --- |
| C1.62 `Z6_2_0162.bin` | `cb0bef25b66a1cdc8a055897240d292fb4865ca432bac991aa3d777d7a6d0328` | `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` |
| C1.70 `Z6_2_0170.bin` | `5a9640b4c07abe1ecbf5a52655cbec6b893bba045bb2a1a1d21055b9f8f9d06d` | `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` |

The EG masters `eg1850_mas_0162a` and `eg1850_mas_01700` come from the stock
containers using the documented local extraction setup. The source file for a
master-only replay is the extracted module. The C1.70 package hash is recorded
provenance for that input. [Module records](../../work/analysis/version_comparison.json) · [Extraction provenance](../../work/vendor/sources.json)

The originals execute as ARM Thumb in Unicorn at base `0x10020000`. Trace
landmarks are runtime addresses, and a byte offset within the master is the
runtime address minus that base. Plane and MMIO addresses are modeled runtime
addresses outside the image. [Per-build landmarks](../RESEARCH.md#profile-controls-on-the-shared-surface)

The reference comes from the shared-surface trace and report at
`9d04b16ddb178d5d86254ed8cbb1784e1f668a26`. The replay is pinned by the commit
containing this card. Method checked on macOS arm64, Python 3.9.6, NumPy 2.0.2,
Capstone 5.0.9, and Unicorn 2.1.4.

```sh
.venv/bin/python scripts/replay_mipu_surface.py \
  --source-162 work/analysis/Z6_2_0162/eg1850_mas_0162a.bin \
  --master-170 work/analysis/Z6_2_0170/eg1850_mas_01700.bin
```

The C1.62 option also accepts the verified stock package if the existing local
extraction helper and key are available. Keep both inputs local. Each case
starts a fresh model with a synthetic frame, an empty or populated pool, one of
two allocation addresses, one configuration (N-Log or HLG) and one MIPU instance.

## Expected and observed

1 December 2026. `PASS` on C1.62 and C1.70, 16 cases each. Both runs matched IIP
node `01`, the per-instance register destinations, and both plane addresses
across the allocation change and both allocation paths. The mock report with
a changed C plane triggered a difference, and an unknown input produced
`BLOCKED` in both builds with exit code 1. [Recorded reference](mipu-surface-baseline.json) · [Tests](../../tests/test_research_checks.py)

### Completion and descriptor controls

The [two-build probe](../../scripts/trace_frame_identity.py) runs three bounded
sequences on each verified master. This verification passed on C1.70 and
C1.62. The commands accept extracted masters. The C1.62 command also supports
the locally verified retail package under the extraction conditions above.

```sh
.venv/bin/python -B scripts/trace_frame_identity.py C1.70 work/analysis/Z6_2_0170/eg1850_mas_01700.bin
.venv/bin/python -B scripts/trace_frame_identity.py C1.62 work/analysis/Z6_2_0162/eg1850_mas_0162a.bin
```

| Landmark, Thumb runtime addresses unless marked RAM | C1.70 | C1.62 |
| --- | --- | --- |
| MIPU IRQs `0x63` and `0x64` | `1036BAEC` / `1036BAB0` | `1036B2F0` / `1036B2B4` |
| MIPU raw-event indirect calls | `102E722A` / `102E7190` | `102E6F1E` / `102E6E84` |
| Image-event decoder and counter store | `102646CC` / `1026490C` | `10264590` / `102647D0` |
| Image-event counter, RAM | `C1864860` | `C18643E8` |
| IIP IRQ `0x66` and per-job callback setup | `103BF564` / `103B705E` | `103BE7C8` / `103B6302` |
| Card object acquisition and AVC request callback | `102645A8` / `1026B1E0` | `1026446C` / `1026B0A4` |
| AVC adapter and ring append/dequeue | `10488238` / `104A50EA` / `104A518C` | `10487368` / `104A421A` / `104A42BC` |

- **MIPU completion.** On both instances, status zero left the native arm
  guard set. The first status `2` sent flag `0x20` and cleared it. A duplicate
  `2` sent nothing until the original code re-armed the guard. With the stock
  mask setter applied separately, raw status `0x1000` produced event
  `0x42190805` and reached an indirect branch with a zero target. Both callback
  slots at RAM `C180961C/C1809620` were read from the actual startup data in
  this test. Injecting the matching message into the image-task decoder
  independently yielded counter values `0, 1, 2` for raw inputs
  `0, 0x1000, 0x1000`. Repeated delivery alone advanced the firmware counter.
- **IIP completion.** The original job initialization, callback lookup,
  parser store and channel writer populated the IRQ callback table. On
  channel `0x35`, zero status emitted nothing. Repeating status `0x10`
  sent flag `0x20` twice to the first job's event object. Posting that same
  channel for a second job sent the identical status to the second object.
  The native dispatch followed the current binding.
- **IIP terminal and AVC handoff.** The original pool code acquired slots 1
  and 2, and the native IIP job wrote both selected plane bases to terminal
  `0x15`. The AVC adapter applied the 128-byte displacement to both planes,
  kept both 3984-byte strides and appended both 20-byte descriptors. The
  original dequeue returned them at positions 29 and 0. A repeated request
  for slot 2 produced the same descriptor, and reselecting slot 1 reproduced
  its first pair. The firmware's AVC acceptance counter read
  `1, 2, 3, 4, 4`. A full ring rejected the final offer and preserved the
  ring bytes and both cursors. The counter measures accepted descriptors.

**Model inputs.** The probe supplies MMIO status and delivers IRQs explicitly.
The native IRQ acknowledgement stores run against RAM-backed MMIO. The
probe logs OS event sends in place of a running scheduler, seeds the
initialized IIP job objects and synthetic card pool, and supplies the
recording request and property values. The trace models list allocation and
free, lock/synchronization services, bounded memcpy/clear, and transfer
between the request and AVC task stacks. The IIP terminal register writes
run up to the hardware timing loop. Pixel planes stay unmapped.

### Raw-event handler registration

2 December 2026.
The [registration probe](../../scripts/trace_mipu_registration.py) checks
whether the stock image caller supplies the IRQ callback through the MIPU
worker. The discriminator is a firmware write of the caller's pointer followed
by an IRQ that reads the same word and reaches that pointer. Both runs validate
their own master hash above before executing Thumb at `0x10020000`.

```sh
.venv/bin/python -B scripts/trace_mipu_registration.py C1.70 work/analysis/Z6_2_0170/eg1850_mas_01700.bin
.venv/bin/python -B scripts/trace_mipu_registration.py C1.62 work/analysis/Z6_2_0162/eg1850_mas_0162a.bin
```

| Landmark, runtime address | C1.70 | C1.62 |
| --- | --- | --- |
| Initial scatter copy source and length | `123A1C14`, `0xAEDB8` | `123891D4`, `0xAC338` |
| Device binding / default setup / active mask setter | `1036BB30` / `102E7DC8` / `102BF91C` | `1036B334` / `102E7ABC` / `102BF568` |
| Image call of request builder | `10265D04 → 102C176C` | `10265BC8 → 102C13B8` |
| Copy of caller pointer into `request+0x0C` | `102C17A8` | `102C13F4` |
| MIPU0 / MIPU1 request in model RAM | `C2379568` / `C2379E50` | `C23768E8` / `C23771D0` |
| Task worker binding / receive dispatch | `103D650A` / `103D64F0` | `103D56DA` / `103D56C0` |
| MIPU0 store, load, branch | `102E7D22`, `102E7220`, `102E722A` | `102E7A16`, `102E6F14`, `102E6F1E` |
| MIPU1 store, load, branch | `102E7BFA`, `102E7186`, `102E7190` | `102E78EE`, `102E6E7A`, `102E6E84` |
| Thumb callback pointer and decoder's own context in RAM | `102646CD`, `C18647BC` | `10264591`, `C1864344` |
| Flag `0x400000` / `0x8` event group in RAM | `C18647D8` / `C1864804` | `C1864360` / `C186438C` |
| Native event-group creation calls | `10263BEE` / `10263C52` | `10263AB2` / `10263B16` |
| Matching wait for `0x8` / subsequent wait for `0x2` | `1026605A` / `10266070` | `10265F1E` / `10265F34` |

**Observed on both builds.** A write watch covers both raw slots from before
the startup copy. The native `STM` at `10020072` writes zero to each. The
default device setup and mask setter leave both words zero. The image caller
selects MIPU0 and loads the Thumb callback literal. The request constructor
stores it at `request+0x0C` and writes command `0x42190802` at `request+0x10`.
Native queue marshaling writes the request's self pointer. Native receive
dispatch loads the worker from its task object and passes that request. The
worker makes the only post-startup write to the selected raw slot. The trace
records each PC, address, width, old and new word, and register context.

`C180961C` holds the MIPU0 callback. `C1809620` holds a separate callback for
MIPU1. Each active IRQ loads its own word into `R2` and branches through it
with message `0x42190805` in `R0` and raw status in `R1`. The image decoder
loads a fixed context address from its own ROM literal. A direct-caller scan
and instruction review found the stock builder call with selector 0 on each
master. The selector-1 diagnostic changes only `R0` after that original
selector is loaded. It exercises the second native worker, store and IRQ
load. A stock caller that selects MIPU1 remains `unverified`.

**Controls.** With the active mask installed and the selected raw slot still
zero, status `0x1000` reaches the real `BX` and faults on a fetch at zero in
Unicorn. This is a deliberately early IRQ in the model. Once registered,
masked status `0x4` emits nothing. Two deliveries of the same status `0x1000`
each request flag `0x400000` and flag `0x8`. The counter deltas are `0, 0, 1, 2`
across the initial state, masked input, first raw event and redelivery. These
deliveries precede any IIP completion. The model has no launched IIP job, so
delivery while a stock job owns a slot remains untested. The raw notification
counter measures deliveries in this case. The separate one-shot MIPU IRQ
path in the previous experiment has its own guard.

**Model and stubs.** The harness supplies RAM pages, an identity cache-address
translation model, the MMIO status and the captured packet as the OS receive
output. Fixture memory writes are logged separately. The original worker
instructions supply both raw callback pointers after startup.
The task setup runs the original worker-pointer binding slice. Task start,
creation of OS task resources and real queue transport are outside the replay.
The image builder resumes after the live configuration serializer with its
original callback argument and stack. The serializer needs a populated image
configuration. With only zeroed configuration pages, an original load from
`0x39A8` faults at `102C0712` on C1.70 and `102C035E` on C1.62. Mutex calls
in the single-threaded request path return without a lock operation. The
worker trace stops after the pointer store, before subsequent device work.
The original IRQ, decoder, and event-shim instructions run. The event-set
OS call is logged and returned without delivering a wakeup. In this model both
event handles are zero when the shim loads them. No camera or pixel memory
is used.

**Result.** `emulated`, `PASS` for the MIPU0 handler registration slice and raw
dispatch controls on both builds. The matched wait code forms the same group
address and mask `0x8`. Static flow from that call can enter a wait for `0x2`
on the same group. `BLOCKED` at delivery from the RTOS event groups to a
specific IIP job that owns both planes. The earlier IIP terminal and AVC ring
results still hold under their original fixtures.

The public repository checks and all eight unit tests passed locally.
Both builds also passed the completion/descriptor probe and all 16 cases of
the shared-surface replay.

## Evidence and limits

`emulated` and `static` evidence supports the individual completion and
descriptor paths above on both builds. The frame-identity hypothesis remains
`unverified`. The MIPU0 registration and raw-event call now have a continuous
firmware path across the modeled message transfer. The event-to-IIP wakeup and
the card pool draw remain separate observations. A specific Y/C slot's ready
transition has yet to be observed after a raw event. Card N-Log transfer,
actual samples and the file's encoded bit depth require other evidence.

## Next step

On C1.70, seed the experiment from the native event-group creation calls and
trace the flag consumer, starting at the matched `0x8` wait. With one natively
bound IIP job, send an early raw event, complete the job, and redeliver the
event. Watch the real job context and the first writer that changes readiness
or ownership of its Y/C slot. If that object reaches `frame+0xA8`, check both
planes through AVC append and dequeue. Run the same control independently on
C1.62.
