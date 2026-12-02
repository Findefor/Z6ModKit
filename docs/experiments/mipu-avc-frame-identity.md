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

### Image poll and per-job IIP wait

2 December 2026. The
[event-object probe](../../scripts/trace_mipu_wait.py) checks whether the
registered MIPU IRQ can wake the same IIP job that holds the selected card
request. A direct wakeup requires the setter and the parked waiter to resolve
to the same event object. The matching-mask control uses a single IIP channel
`0x33`, whose native wait also requests `0x8`.

```sh
.venv/bin/python -B scripts/trace_mipu_wait.py C1.70 work/analysis/Z6_2_0170/eg1850_mas_01700.bin
.venv/bin/python -B scripts/trace_mipu_wait.py C1.62 work/analysis/Z6_2_0162/eg1850_mas_0162a.bin
```

Both runs verify the master hash above. Code addresses below are runtime
addresses at load base `0x10020000`. The probe starts fresh for each build and
for the card and matching-mask controls.

| Landmark | C1.70 | C1.62 |
| --- | --- | --- |
| Kernel event create / set / wait | `10110D34` / `101110EC` / `10111410` | `10110D00` / `101110B8` / `101113DC` |
| Image `0x8` setter call / poll call | `10264926` / `1026605A` | `102647EA` / `10265F1E` |
| Image event handle field, RAM | `C1864804` | `C186438C` |
| Job 0 and its event handle field (`job+0x2C`), RAM | `C1D523C0` / `C1D523EC` | `C1D4F940` / `C1D4F96C` |
| IIP native job-group creation / indefinite wait | `103B6F7C` / `103B6F42` | `103B6220` / `103B61E6` |
| Selected slot write to `frame+0xA8` | `102645B2` | `10264476` |
| First kernel success store into the parked wait frame | `10120860` | `1012082C` |
| IIP completion dispatch / callback's original request load | `103B6F5A` / `1038AF5E` | `103B61FE` / `1038A24A` |

**Event identity and wait conditions.** The original image initializers and
the IIP job initializer call the original ARM kernel allocator. The modeled
pool assigns handle `0x01000002` to the image group at `0x20002020` and
`0x01000003` to the IIP job group at `0x20002040`. These allocation-dependent
values describe the model. The MIPU setter and the image poll both load the
former handle. The IIP worker loads the latter from `job+0x2C`. The companion
flag `0x400000` reaches a separate image object. The first image poll tests mask
`0x2`, then mode 3 checks `0x8` with timeout zero. The kernel requires all
requested bits with options `0`. It returns `0xFFCE0000` for an unsatisfied poll
and `0` for a successful poll. The Thumb wrapper converts those to `0` and `1`.
The success path copies the flag pattern to the output word. Clear options
`0x20` and `0x10` would remove the mask and clear the whole group respectively.
Options `0` preserve the bits in both the polling and waking paths. A
successful `0x8` poll proceeds to a wait for `0x2` with timeout `1000`. The
probe observes the arguments to that second kernel call.

**Specific slot and controls.** Original pool code selects synthetic slot 1
at `0x20006400` before the IRQ tests. On both builds the code writes
`frame+0xA8` at `0x200044A8` from `0x20006600` to `0x20006400` and increments
the pool list count at `pool+0x78` from 0 to 1 in the acquisition slice. The
native builder carries this slot's Y/C pair `0x50C6CC00` / `0x514B5300` to
terminal `0x15`. Native scheduler copy and activation bind that same port list
at `job+0x3C`. The job stays the same through all event deliveries.

- With neither IRQ delivered, the image poll returns `0` and the IIP worker,
  once started, queues on its own event object. The card job requests `0x1E2`
  indefinitely. The matching-mask job requests `0x8` indefinitely.
- After MIPU registration and before entering the IIP wait, raw MIPU status
  `0x1000` makes the image poll return `1`. Repetition before and after the
  poll leaves the same bit set. The test only clears it through an explicit
  native clear call. The job group remains empty.
- With the IIP job parked, repeating the MIPU IRQ sets the image bit again.
  The IIP event pattern stays zero, the job's wait stays queued, and the wait
  result word still contains `0xFFCE0000` while the call is pending. The
  selected slot, pool list and frame handle fields show no write that changes
  a watched value.
- The positive control supplies IIP IRQ status. In the card case, flag `0x2`
  alone leaves the task waiting. After all bits in `0x1E2` arrive, native code
  changes the wait result from `0xFFCE0000` to `0` at model address
  `0x20008FA0`, unlinks the same waiter and marks it runnable. The resumed
  worker dispatches `0x421930F1`. In the card case the callback reads the
  original frame request `0x20005790` at request-bank offset `0x28`. The slot
  and pool watch is unchanged through that instruction.

**Model and stubs.** The probe supplies one CPU's task record, namespace
storage, an event-pool backing region, a deterministic frame-pool heap and
synthetic MMIO registers. It dispatches `SVC #6` to the ROM service table
without the exception-vector context switch. Event allocation, bit tests,
group queue insertion/removal, flag storage and the wait-result write execute
as original ARM instructions. It bypasses ready-list scheduling, hands off
execution to the IIP worker after native activation arguments, and uses a
separate interrupt stack. It runs the native continuation only after the
native wake changed the original stack result and task state. Single-thread
mutex operations and pool frees are modeled. The MIPU registration slice
retains the earlier configuration and mailbox boundaries. The test selects
image mode 3, enables its wait branch, and supplies one card-pool slot and
scheduler index 0. The IIP single-channel control supplies its own port
entry. The `0x2` follow-up timer is observed at entry. The supplied IRQ
statuses do not measure hardware completion or video samples.

**Result.** `emulated`, `PASS` for distinct event handles and for the
positive IIP wake on both builds. The direct MIPU `0x8` → parked IIP job
hypothesis is refuted for both controls. The tested MIPU event reaches the
image-side poll. `BLOCKED` for linking that poll to slot readiness. The first
open path is the image-side continuation after the poll and possible `0x2`
wait. The IIP-only control reaches the matching request lookup and has yet
to show a later change in slot ownership or readiness.

## Evidence and limits

`emulated` and `static` evidence supports the individual completion and
descriptor paths above on both builds. The frame-identity hypothesis remains
`unverified`. The MIPU0 registration and raw-event call now have a continuous
firmware path across the modeled message transfer. The shared image event
object and the per-job IIP wake use distinct handles. A specific Y/C slot's
ready transition has yet to be observed after a raw event. Card N-Log transfer,
actual samples and the file's encoded bit depth require other evidence.

## Next step

On C1.70, find the setter of `0x2` on the same image group the `0x8` poll
uses. Resume an original caller at `103D2BCA` or `103D2EB8` and trace any
submission it makes for the same frame. Follow `0x421930F1` beyond the
original request lookup. Watch the first store that changes the selected
slot or the active owner, then repeat independently on C1.62.
