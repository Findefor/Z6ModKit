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

<a id="ev-event-split"></a>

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

<a id="ev-event-objects"></a>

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

<a id="ev-event-controls"></a>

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

<a id="ev-event-result"></a>

**Result.** `emulated`, `PASS` for distinct event handles and for the
positive IIP wake on both builds. The direct MIPU `0x8` → parked IIP job
hypothesis is refuted for both controls. The tested MIPU event reaches the
image-side poll. This stage ended at the image-side continuation after the
poll and possible `0x2` wait. The IIP-only control reaches the matching request
lookup, where the link to slot ownership or readiness was still `BLOCKED`.

<details>
<summary>Evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.event-split",
  "label": "Image event versus parked IIP job",
  "anchor": "ev-event-split",
  "runs": {
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"},
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"}
  },
  "scripts": ["scripts/trace_mipu_wait.py", "scripts/trace_mipu_registration.py"],
  "conditions": "Mode 3, one selected slot. Card mask 0x1E2 and a separate channel-0x33 job with matching mask 0x8.",
  "limits": "Injected IRQ status, modeled task switches and one CPU. No hardware completion or frame generation observed.",
  "nodes": [
    {"id": "claim.distinct-events", "label": "MIPU sets the image group. The parked worker waits on its own job group.", "anchor": "ev-event-objects", "evidence": ["emulated"], "hypothesis": "supported"},
    {"id": "claim.direct-mipu-wake", "label": "MIPU 0x8 directly wakes the parked IIP job.", "anchor": "ev-event-result", "evidence": ["emulated"], "hypothesis": "refuted"},
    {"id": "claim.job-mask-wake", "label": "The card job stays queued on 0x2 alone and wakes when IIP supplies the full mask 0x1E2.", "anchor": "ev-event-controls", "evidence": ["emulated"], "hypothesis": "supported"},
    {"id": "object.poll-image-group", "label": "Image event object in the modeled pool", "anchor": "ev-event-objects", "space": "model-ram", "addresses": {"C1.62": "0x20002020", "C1.70": "0x20002020"}},
    {"id": "object.parked-job-group", "label": "Job event object in the modeled pool", "anchor": "ev-event-objects", "space": "model-ram", "addresses": {"C1.62": "0x20002040", "C1.70": "0x20002040"}},
    {"id": "condition.parked-controls", "label": "Repeated MIPU leaves both jobs queued, even the matching-mask 0x8 job. In the card control, IIP supplies all 0x1E2 bits and wakes its waiter.", "anchor": "ev-event-controls"},
    {"id": "question.physical-wake", "label": "Does the tested event separation hold for a physical frame generation?", "anchor": "ev-event-result", "evidence": ["unverified"], "hypothesis": "open"}
  ],
  "edges": [
    ["claim.distinct-events", "refutes", "claim.direct-mipu-wake"],
    ["claim.distinct-events", "depends_on", "object.poll-image-group"],
    ["claim.distinct-events", "depends_on", "object.parked-job-group"],
    ["claim.direct-mipu-wake", "limited_by", "condition.parked-controls"],
    ["claim.direct-mipu-wake", "depends_on", "object.poll-image-group"],
    ["claim.direct-mipu-wake", "depends_on", "object.parked-job-group"],
    ["claim.job-mask-wake", "limited_by", "condition.parked-controls"],
    ["question.physical-wake", "depends_on", "claim.direct-mipu-wake"]
  ]
}
```

</details>

### Image flag 0x2 and the waiting caller

2 December 2026. This probe builds on the event-object controls above and checks whether the
same image caller changes the active IIP request or its selected slot after
the follow-up wait, and whether that depends on a successful wait. Each
case starts with the same mode `0x10`, empty mode-command lists, a selected
card slot and an already bound auxiliary IIP request. The commands verify
each master against its own hash above and use load base `0x10020000`.
[Continuation probe](../../scripts/trace_mipu_image_wait.py)

```sh
.venv/bin/python -B scripts/trace_mipu_wait.py C1.70 work/analysis/Z6_2_0170/eg1850_mas_01700.bin --image-followup
.venv/bin/python -B scripts/trace_mipu_wait.py C1.62 work/analysis/Z6_2_0162/eg1850_mas_0162a.bin --image-followup
```

| Landmark, runtime address | C1.70 | C1.62 |
| --- | --- | --- |
| IIP IRQ `0x66` / its auxiliary callback call | `103BF564` / `103BF5A6` | `103BE7C8` / `103BE80A` |
| IRQ callback entry / scheduler request dispatch | `103B754C` / `102E6A14` | `103B67F0` / `102E6708` |
| Image callback / call setting `0x2` / native pattern store | `10263D4C` / `10263DC0` / `101111C4` | `10263C10` / `10263C84` / `10111190` |
| Image event handle field, RAM | `C1864804` | `C186438C` |
| Poll `0x2` / poll `0x8` / finite wait `0x2` | `1026603C` / `1026605A` / `10266070` | `10265F00` / `10265F1E` / `10265F34` |
| Caller entry / first instruction after wait | `103D2C52` / `103D2EBC` | `103D1E22` / `103D208C` |
| Caller mode-byte stores / call setting image `0x10` | `103D2EC8`, `103D2ED0` / `10267590` | `103D2098`, `103D20A0` / `10267454` |
| Auxiliary request builder / send boundary / receiver | `102BD486` / `101048DC` / `102E4696` | `102BD0D2` / `101048A8` / `102E438A` |
| Active request / request-bank field / auxiliary job, RAM | `C23782B0` / `C1D521F0` / `C1D52600` | `C2375630` / `C1D4F770` / `C1D4FB80` |
| Native store of bound request / job port list | `1035D218` / `103B7698` | `1035C2C0` / `103B693C` |

**Stock source and object.** Original startup registers the auxiliary IIP
and image callbacks. With the original status mask configured and the
request bound, raw `0x4` at `0x20100020` makes IRQ `0x66` dispatch event
`0x41051003` with status `1`. The auxiliary path loads the active request from
the scheduler bank and follows its config callback with event `0x42193081`
and status `1`. The image callback tests status bit 0 and posts `0x2` to the
same object polled for MIPU `0x8`. The run resolves both to handle `0x01000002`
and kernel object `0x20002020`. The auxiliary job has its own handle
`0x01000003`. The setter first changes the image pattern from `0x0` to `0x2`
or from `0x8` to `0xA`. Under the observed counter state, a later branch of the
same callback sets `0x20`, leaving `0x22` or `0x2A`. Other callback flags go
to the companion object. The harness writes IRQ status to modeled MMIO.
Every event-group write comes from executed firmware.

**Wait and caller controls.** Options `0` require all requested bits and
leave the pattern intact. The helper first polls `0x2` with zero timeout
and exits immediately if it succeeds. In mode `0x10`, a miss leads to
the zero-timeout `0x8` poll. A hit there leads to a `1000`-tick wait for
`0x2`. The native result is `0` on success and `0xFFCE0000` for a missing
poll bit or expiry, which the wrapper maps to `1` and `0` respectively.
For the expiry control the wait stays linked one tick before its deadline.
The native timer queue then marks that same task runnable at the deadline.

| Source from the common initial state | Native wait outcome | Image pattern after caller |
| --- | --- | --- |
| Neither IRQ | Both polls miss | `0x10` |
| MIPU `0x8` only | `0x8` poll succeeds, finite `0x2` wait expires | `0x18` |
| IIP `0x2` only | First `0x2` poll returns pattern `0x22`, no `0x8` poll | `0x32` |
| Both sources before the caller | First `0x2` poll returns `0x2A`, no `0x8` poll | `0x3A` |
| IIP after the MIPU poll, before the task queues | Finite wait returns `0x2A` immediately | `0x3A` |
| IIP after the task queues | Native setter wakes that task and returns pattern `0xA`, before the later `0x20` post | `0x3A` |

In the parked case, kernel PC `10120860` on C1.70 or `1012082C` on C1.62
writes `0xFFCE0000 → 0` into the same wait frame at `0x20008F98` and unlinks
task `0x20002800`. No tested wait clears the arriving bits. A second call
after the MIPU-only timeout, with no new IRQ, finds the retained `0x8` in
pattern `0x18` and waits another `1000` ticks for `0x2`.

**Request and slot.** Before the waits, the firmware builds the auxiliary
packet, receives the same pointer with a modeled mailbox handoff, allocates
ports and binds the card list to auxiliary job 8. The packet points to
the card input job at `0x20005000`. Its `+0x738` and frame `+0xA8` at
`0x200044A8` identify selected slot `0x20006400` with Y/C `0x50C6CC00` /
`0x514B5300`. The original acquisition increments the pool list count from
0 to 1. This request is already in the bank when the image task enters the
wait. The simulated IRQ proves the callback route from the injected status.
Auxiliary task execution and hardware completion are outside this run.

The original caller tests its own entry argument after the helper returns.
Both success and timeout produce the same caller actions. With entry argument
1 it writes `2` and `0x10` to mode-record offsets `+4` and `+5`, posts
`0x8000` to a separate notification group and posts `0x10` to the image
group, then returns `1` with the command lists empty. The mode record is
`C1864CD0` on C1.70 and `C1864858` on C1.62. The watched IIP submission
entries are untouched. The request, bound job, selected frame/slot and
pool fields show no changed write through return. The second static caller
at `103D2BCA` / `103D1D9A` also overwrites the wait result, then passes
the mode to `1026629A` / `1026615E`. That second continuation was outside
the executable comparison.

**Model and stubs.** The harness supplies the mode, tile control data and
frame link for a synthetic card slot. It resets the port claims from the
terminal probe before handing off the packet, then executes original
allocation and binding. It captures the OS send arguments with an
uninitialized mailbox handle, delivers the unchanged packet to the original
receiver and stops before auxiliary task activation. It models one CPU and
separate interrupt stack, redirects `SVC #6` to ROM services, bypasses
ready-list scheduling and single-thread locks, and resumes the saved wait
context after native wake or expiry. The test clock advances to the
firmware's own deadline. The prior pool and MIPU registration stubs carry
forward. MMIO is RAM-backed and IRQs are injected. Pixels and physical DMA
are outside the model.

**Result.** `emulated` with `static` address checks. `PASS` on C1.70 and
C1.62 for the source, wait controls and tested continuation. This wait is
part of mode control in the exercised branch. The image task resumes on
the IIP-originated flag or timeout and leaves the active request in place.
`BLOCKED` for the first processing-dependent change in readiness or ownership
of the selected slot. The earlier refutation of direct MIPU-to-IIP wakeup
still holds.

The previous event-object replay and the shared-surface baseline also passed
on both masters. The baseline covered 16 cases per build. The standard
dependency and tracked-file checks, all 8 unit tests and both tool help
commands passed from this checkout.
[Public check commands](../../CONTRIBUTING.md#code-and-report-changes)

<a id="ev-f1-release"></a>

### Per-job F1 completion and resource release

2 December 2026. Starting point `243ae1b`. The question is whether the job
completion that loads the original request also changes readiness or ownership
of its selected Y/C slot. The paired replay starts from one card request.
The control removes one required IIP channel status and uses the same
mailbox handoff, clock checkpoint and idle IRQ. Each run verifies its master
against the hash above and executes at load base `0x10020000`.
[Completion probe](../../scripts/trace_iip_completion.py)

```sh
work/.venv/bin/python -B scripts/trace_mipu_wait.py C1.70 work/analysis/Z6_2_0170/eg1850_mas_01700.bin --iip-completion
work/.venv/bin/python -B scripts/trace_mipu_wait.py C1.62 work/analysis/Z6_2_0162/eg1850_mas_0162a.bin --iip-completion
```

<a id="ev-f1-site"></a>

| Landmark, runtime address | C1.70 | C1.62 |
| --- | --- | --- |
| Card request builder / OS send boundary | `102BB60E` / `101048DC` | `102BB25A` / `101048A8` |
| OS receive boundary / native queue handler | `1010471C` / `103B457C` | `101046E8` / `103B3820` |
| Queue task / IIP job 0, RAM | `C1D503E0` / `C1D523C0` | `C1D4D960` / `C1D4F940` |
| Worker wait call / direct F1 dispatch | `103B6F42` / `103B6F5A` | `103B61E6` / `103B61FE` |
| F1 handler / original request load | `1038AF44` / `1038AF5E` | `1038A230` / `1038A24A` |
| Scheduler idle IRQ flag setter / forward F1 with request | `1038B02C` / `1038AFB6` | `1038A318` / `1038A2A2` |
| Translate callback / branch to original image callback | `103B4698` / `103B4708` | `103B393C` / `103B39AC` |
| Image callback / companion flag setter | `102646CC` / `1026495E` | `10264590` / `10264822` |

**Request provenance.** The original card builder creates opcode
`0x42193009` in packet `0x20005790` and reaches the OS send boundary
with that pointer. The model puts that exact pointer into the original
receive output. Native code unwraps it, allocates the IIP ports and binds
the request bank and the IIP job's port list. The request names card input
`0x20005000`. Its `+0x738` and frame `+0xA8` at `0x200044A8` identify
slot `0x20006400` and the modeled Y/C planes `0x50C6CC00` / `0x514B5300`.
The native slot acquisition put the pool list count at `1`.

<a id="ev-f1-direct"></a>

The earlier queue-delivery assumption for F1 is withdrawn. The worker
calls F1 directly with `BLX` after returning from its event wait. The
kernel result is `0` and `job+0x40` is `0` on this branch. The callback
arguments are event `0x421930F1` and job index `0`. The index is distinct
from the kernel result and there is no separate status argument. The
scheduler handler loads the bank's original request and holds it in `R8`
through cleanup. It forwards `0x421930F1` and that request to the registered
translator, which then calls the packet's original image callback with
`0x42193009` and `0x20005000`. The replay observes direct calls throughout
this completion path. The earlier card submission is the only modeled
mailbox transfer.

**Two native waits.** The worker waits indefinitely for all of `0x1E2`
on its own handle `0x01000003`. Supplying `0xF1` at MMIO `0x2010001C`
lets the original IRQ setter finish the wait. The last active job then
enters a second, indefinite wait for mask `0x2` on the scheduler idle
handle `0x01000004`. In both runs the model advances the clock to tick 1000
and supplies `1` at MMIO `0x20100018`. The original idle callback sets the
scheduler bit. In the complete case the native code makes the task runnable
and the saved F1 handler resumes.

With channel `0x38` omitted, raw status `0x71` produces only `0xE2`. The
same task stays queued with the original request and port claims
intact. The idle IRQ sets its own group's bit, while the job remains
parked on the other handle. `0xFFCE0000` stays in the pending result word
and the native timer list has no deadline for that task. No F1 dispatch,
scheduler release or image `0x200` post occurs in this control. This scope
covers the stock indefinite wait and one missing channel.

<a id="ev-f1-writes"></a>

**Write classification.** The replay follows native F1 handling through
return. The table shows the first affected port word, the job index bit and
the original request pointer. It also gives the adjacent native use of
each structure.

| State and first observed change | C1.70 PC / field | C1.62 PC / field | Consumer or use |
| --- | --- | --- | --- |
| IIP port claims, `0x011E → 0` | `1038ADCE` / `C1D5222C` | `1038A0BA` / `C1D4F7AC` | The resource allocator tests the port masks at `1038B66A` / `1038A956`. |
| Active IIP job indices, `1 → 0` | `1038AED8` / `C1D52228` | `1038A1C4` / `C1D4F7A8` | `1038AD36` / `1038A022` tests whether any job remains. The allocator tests availability at `1038C046` / `1038B332`. |
| Scheduler request pointer, `0x20005790 → 0` | `1035D300` / `C1D52070` | `1035C3A8` / `C1D4F5F0` | The F1 handler took the pointer from this field before clearing the scheduler record. The original pointer still reaches the callback from `R8`. |
| Image companion flags, `0 → 0x200` | `101111C4` / `20002014` | `10111190` / `20002014` | The card caller waits on `0x200` at `1026A548` / `1026A40C` and explicitly clears it at `1026A550` / `1026A414`. The firmware handle fields are `C18647D8` / `C1864360`. |

The first three writes release IIP scheduling resources. The last signals a
card caller. Across both replays the watched frame and slot fields, both
plane pointers and frame-pool fields retain their original values. The pool
list count remains `1`. No change to Y/C readiness, release of the frame
owner or return of the slot to the frame pool was observed through callback
return. The downstream card caller overwrites the wait result before its
next store at `1026A554` / `1026A418`. Its continuation with the same
request and slot remains open.

**Model and stubs.** The initial synthetic slot and port probe follow the
preceding replay. The model resets the probe's resource claims before the
original receiver allocates ports for this request. The mailbox handle is
uninitialized in this setup. The original send and receive wrappers carry
the same packet through the modeled transfer. The single CPU advances
original kernel services via `SVC #6` and bypasses ready-list switches and
single-thread locks. The harness resumes only the task made runnable by
original code. The clock and MMIO IRQ statuses are fixture inputs. The
scheduler record clear is observed at its store PC and checked at return.
Watching the whole clear with a Unicorn write hook changed its last byte
in a synthetic control, so the final replay keeps that range outside the
write hook. Physical processing and encoded samples remain outside this
model.

**Result.** `emulated` with `static` consumer checks. `PASS` for C1.70 and
C1.62. The tested completion reaches job resource release and an image
notification after the required channel statuses and idle acknowledgment.
A direct change to this Y/C slot through F1 callback return is refuted in
the tested scope. The first state change on the receiving frame path remains
`unverified`.

The registration, event-object, image-wait and F1 replays all passed on
both builds. The shared-surface baseline passed 16 cases per build. The
tracked-file and dependency checks, all 8 unit tests and the CLI help
commands also passed.
[Public check commands](../../CONTRIBUTING.md#code-and-report-changes)

<details>
<summary>Evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.f1-release",
  "label": "Direct F1 callback and scheduler release",
  "anchor": "ev-f1-release",
  "runs": {
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"},
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"}
  },
  "scripts": ["scripts/trace_mipu_wait.py", "scripts/trace_iip_completion.py"],
  "conditions": "One bound card request. All required channels versus omission of channel 0x38, same scheduler idle IRQ.",
  "limits": "Modeled submission mailbox, clock and IRQs. Watched slot fields through callback return, no pixel observation.",
  "nodes": [
    {"id": "claim.queued-f1", "label": "The worker delivers F1 through a queue (withdrawn assumption).", "anchor": "ev-f1-direct", "evidence": ["emulated"], "hypothesis": "refuted"},
    {"id": "claim.direct-f1", "label": "After its channel wait the worker calls F1 directly with the job index.", "anchor": "ev-f1-direct", "evidence": ["emulated"], "hypothesis": "supported"},
    {"id": "claim.f1-release", "label": "In the full-channel and idle-ack control, F1 releases scheduler resources and the image callback posts 0x200. Watched Y/C and slot fields retain their values.", "anchor": "ev-f1-writes", "evidence": ["emulated", "static"], "hypothesis": "supported"},
    {"id": "object.f1-call", "label": "Original worker instruction that calls F1", "anchor": "ev-f1-site", "space": "runtime-code", "addresses": {"C1.62": "0x103B61FE", "C1.70": "0x103B6F5A"}}
  ],
  "edges": [
    ["claim.direct-f1", "supersedes", "claim.queued-f1"],
    ["claim.f1-release", "depends_on", "claim.direct-f1"],
    ["claim.direct-f1", "depends_on", "object.f1-call"]
  ]
}
```

</details>

<a id="ev-card-wait"></a>

### Card caller input-address guard

2 December 2026. Starting point `24386a8`. The question is whether the
post-wait store tracks the selected output slot or another part of the same
request. On each independently verified master, the original card caller
submits one request and waits. Both runs deliver the required channel IRQ.
The control omits the later idle IRQ and advances the same timer to the
card wait's deadline. Addresses below are runtime addresses at `0x10020000`.
[Card wait probe](../../scripts/trace_card_wait.py)

```sh
work/.venv/bin/python -B scripts/trace_mipu_wait.py C1.70 work/analysis/Z6_2_0170/eg1850_mas_01700.bin --card-wait-field
work/.venv/bin/python -B scripts/trace_mipu_wait.py C1.62 work/analysis/Z6_2_0162/eg1850_mas_0162a.bin --card-wait-field
```

<a id="ev-card-landmarks"></a>

| Landmark, runtime address | C1.70 | C1.62 |
| --- | --- | --- |
| Card caller entry / load of image-group address into `R5` | `1026A490` / `1026A4DC` | `1026A354` / `1026A3A0` |
| Image state in `R5` / its `+0x68` field, RAM | `C186483C` / `C18648A4` | `C18643C4` / `C186442C` |
| Remember input address / clear it | `1026A52A` / `1026A554` | `1026A3EE` / `1026A418` |
| Reader load / equality branch | `1026A076` / `1026A07C` | `10269F3A` / `10269F40` |
| Slot-list count store / store of selected slot in card input | `1034C05C` / `10264E98` | `1034B138` / `10264D5C` |
| Card input / emitted request / receiving IIP job, RAM | `C235F334` / `C235FAC4` / `C1D523C0` | `C235C6F4` / `C235CE84` / `C1D4F940` |
| First F1 call / request load | `103B6F5A` / `1038AF5E` | `103B61FE` / `1038A24A` |
| Companion handle, RAM | `C18647D8` | `C1864360` |
| Image callback posts `0x200` / card wait / explicit clear | `1026495E` / `1026A548` / `1026A550` | `10264822` / `1026A40C` / `1026A414` |

**Field and consumer.** The function first loads the frame context from
the task argument's `+0xC` into `R4`. On the tested branch it replaces `R5`
with the literal address of the image companion handle plus `0x64`. Before
sending the request it follows the pointer at `frame+0x94` and stores the
word at `+0x2C`, the input Y base `0x60000200`, into `[R5+0x68]`. The
post-wait instruction stores the four-byte `SB` value, which the caller
set to zero before submitting.
On both paths the field changes `0x60000200 → 0`.

The nearby reader derives the same base from the image context plus
`0x80`. Its mode `0x12` branch compares the candidate input Y base to the
remembered address. Equality makes it retry with a bounded delay before
its own submission. In each replay an isolated execution of the reader's
base selection and comparison observes equality while the address is held,
and inequality after the clear. This check stops at the comparison and
issues no second request. The field tracks the caller's input address
during its wait. The reader uses it as an address-conflict check.

<a id="ev-card-output"></a>

**Request and output slot.** Before the wait, the original card caller
removes the selected card slot from the list at `pool+0x70` and stores it in
the card input's `+0x738`. The native count store changes `1 → 0` at
`C235EC88` on C1.70 or `C235C048` on C1.62. Frame `+0xA8` still points
to slot `0x20006400`. Its Y/C bases are `0x50C6CC00` / `0x514B5300`.
The caller supplies that same card input in the packet at the original OS
send boundary. The receiver binds it to IIP job 0. Terminal `0x15` in that
job's native list holds both output planes. The list removal and this IIP
handoff precede the wait. The post-wait store leaves the slot, the output
planes and the watched pool fields unchanged. The replay observes no
additional submission through the caller's return.

<a id="ev-card-notify"></a>

**Notification and expiry.** The image setter and card waiter resolve
to handle `0x01000001` and object `0x20002000` in the model. The initial
pattern is zero in both runs. The card waits for all of mask `0x200`
with options `0` and timeout `1000`. The original wait preserves the flag.
The tested caller issues an explicit clear of `0x200` after the wrapper
returns in both cases. With a saved `0x200` at entry, the same native
initial bit test would return immediately, so that case would need
separate provenance for the retained bit.

| From the same submitted request | Native IIP path | Card wait and continuation |
| --- | --- | --- |
| Required channels, then idle IRQ at modeled tick 500 | The worker exits its channel wait, calls F1 directly, loads the request, resumes from idle wait and forwards the same request. The image callback posts `0x200`. | The kernel writes success `0` and the wrapper returns `1`. The explicit clear changes the event pattern `0x200 → 0`. The caller clears the input-address field and returns `0`. |
| Required channels, idle IRQ omitted | The worker again calls F1 directly and loads the same request. It stays parked on the scheduler idle group. The image callback is unreached. | At tick 999 the card task is still queued. At tick 1000 the native timer makes it runnable with `0xFFCE0000` and the wrapper returns `0`. The explicit clear leaves the zero event pattern in place. The caller clears the input-address field and returns `0`. |

The job worker's direct F1 call carries its index and the scheduler reads
the request bank. The modeled mailbox carries the initial `0x42193009`
packet from the card caller to the IIP request receiver. These are separate
steps in the same execution. The card caller overwrites the wait result
before clearing the flag and address. The address clear therefore records
the end of the caller's wait window, including expiry while IIP is still
parked. It provides no evidence of output readiness or pool return.

**Model and stubs.** The fixtures supply the caller's task argument, tile
controls, input descriptor pointer and the same acquired slot as the
preceding replay. The model accepts the original captured mailbox payload,
models scheduling with two task records and stacks, and bypasses ready-list
and single-thread lock calls. `SVC #6` invokes original event services.
The original code manages the queue links, timer expiry, result and flag
stores. The harness advances the clock and supplies RAM-backed IRQ status.
It preserves the submitted request, job and slot across the waits. Physical
IIP completion and frame generations are outside the observation.

**Result.** `emulated` with `static` consumer checks. `PASS` on both
builds. The field's input-address role is supported. A slot ownership or
readiness interpretation of this store is refuted in the tested scope.
This replay ends at the card caller's return.

The registration, event-object, image-wait, F1 and card-wait replays passed
on both masters. The shared-surface baseline passed all 16 cases per build.
The tracked-file and dependency checks, all 8 unit tests and the CLI help
commands passed.
[Public check commands](../../CONTRIBUTING.md#code-and-report-changes)

<details>
<summary>Evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.card-wait",
  "label": "Card caller after notification or expiry",
  "anchor": "ev-card-wait",
  "runs": {
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"},
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"}
  },
  "scripts": ["scripts/trace_mipu_wait.py", "scripts/trace_iip_completion.py", "scripts/trace_card_wait.py"],
  "conditions": "One submitted request, event initially clear. Channel IRQ in both runs, idle IRQ at tick 500 or withheld through tick 1000.",
  "limits": "Two modeled task contexts, supplied input descriptor and clock. The separate reader slice ends at its comparison.",
  "nodes": [
    {"id": "claim.input-guard", "label": "The card caller clears its input-Y address guard after 0x200 notification or expiry.", "anchor": "ev-card-notify", "evidence": ["emulated", "static"], "hypothesis": "supported"},
    {"id": "claim.card-clear-ready", "label": "The post-wait clear releases or marks the output slot ready.", "anchor": "ev-card-output", "evidence": ["emulated", "static"], "hypothesis": "refuted"},
    {"id": "object.card-input-guard", "label": "Image-state field holding the input-Y base", "anchor": "ev-card-landmarks", "space": "runtime-ram", "addresses": {"C1.62": "0xC186442C", "C1.70": "0xC18648A4"}},
    {"id": "question.readiness-write", "label": "Which write first changes output-slot readiness after IIP completion?", "anchor": "ev-card-output", "evidence": ["unverified"], "hypothesis": "open"}
  ],
  "edges": [
    ["claim.input-guard", "refutes", "claim.card-clear-ready"],
    ["claim.input-guard", "depends_on", "object.card-input-guard"],
    ["question.readiness-write", "depends_on", "claim.card-clear-ready"],
    ["question.readiness-write", "depends_on", "claim.f1-release"]
  ]
}
```

</details>

<a id="ev-card-submit"></a>

### Native card dispatch to AVC

**Scope:** the mode-`0x12` result below is not the Full HD high-rate
producer. The [mode-6 replay](avc-stop-pending.md#avc-producer) uses
live IIP rows and a different worker node, and checks bytes on reuse.

2 December 2026. Starting point `85fcfb2`. If IIP completion gates AVC
submission, leaving the same job parked on a necessary channel should
prevent submission after the card wait. C1.70 was tested first. C1.62 was
replayed separately. The replay verifies each master against its own
SHA-256 and uses runtime addresses at load base `0x10020000`.
[Card dispatch and AVC probe](../../scripts/trace_card_avc.py)

```sh
work/.venv/bin/python -B scripts/trace_mipu_wait.py C1.70 work/analysis/Z6_2_0170/eg1850_mas_01700.bin --card-avc-submit
work/.venv/bin/python -B scripts/trace_mipu_wait.py C1.62 work/analysis/Z6_2_0162/eg1850_mas_0162a.bin --card-avc-submit
```

| Landmark, runtime address | C1.70 | C1.62 |
| --- | --- | --- |
| Mode selector call / selected mode `0x12` graph in RAM | `103D35A2` / `C2BA8E98` | `103D2772` / `C2BA8CEC` |
| Node completion / activates next node | `10245378` / `10245430` | `1024523C` / `102452F4` |
| Indirect `BLX` in worker / `event_a8` Thumb target | `1029A77C` / `1026B1E1` | `1029A550` / `1026B0A5` |
| Target's table entry, ROM / boot-copied RAM | `12469458` / `C2BA8A58` | `1244DDEC` / `C2BA88AC` |
| Card input / emitted request / receiving IIP job | `C235F334` / `C235FAC4` / `C1D523C0` | `C235C6F4` / `C235CE84` / `C1D4F940` |
| AVC call site / common submit | `1026B232` / `10487514` | `1026B0F6` / `10486644` |
| AVC input queue / original adapter | `C1F58E04` / `10488238` | `C1F56384` / `10487368` |
| Ring depth branch / reader call it guards | `104A470E` / `104A472E` | `104A383E` / `104A385E` |

**Caller and arguments.** The controller selects the graph using
`frame+0xD`. The chosen graph's lane 0 runs the card caller in node 3.
Its native completion callback advances the cursor to node 4 and then
to node 5, setting the same coordinator group's bit 1 each time. The
coordinator consumes this bit with options `0x21` and constructs the
original `0x43080001` worker packet. Its context carries the same caller
argument `0x2000E800` and each node's callback table. The receiver loads
the registered worker. The worker's third operation in node 5 invokes
`event_a8` through the boot-copied table. The `a8` name denotes
`frame+0xA8`. The frame context `0x20004400` and the IIP request still refer
to slot `0x20006400`, with raw Y/C bases `0x50C6CC00` / `0x514B5300`.

The handler requires zero at argument `+0x4` and `+0x74`, nonzero at
frame `+0x30`, zero at frame `+0x10`, and a config byte other than 1
at `+0x2795`. For mode `0x12` the native cadence check also has to
return nonzero. Its inputs are `config[0x4D6]=2` and the frame counter
`frame[0x34]=1` in this replay. It returns 1. Both runs pass this gate.
The triple at submit is `(selected+0x18, 1, 0)`, recorded as
`(0x20006418, 1, 0)`. Submit's mode and count checks admit one
28-byte descriptor, which it places in a 32-byte queue record.

<a id="ev-submit-control"></a>

| From the same checkpoint | IIP and card state | Result through AVC |
| --- | --- | --- |
| Channel status `0xF1`, idle IRQ at tick 500 | The job meets the native wait mask `0x1E2`, calls F1 directly and releases its scheduler binding. Signal `0x200` gives the card wait result `0` and wrapper result `1`. | Graph reaches submit. Queue insertion and ring append return `1`. |
| Channel `0x38` omitted, status `0x71`, same idle IRQ at tick 500 | The job remains parked with group bits `0xE2` and retains the original request. F1 is unreached. Native card expiry at tick 1000 gives `0xFFCE0000` and wrapper result `0`. | Same graph, triple, queue result and ring record. |

The card task gets its turn at modeled tick 1000 in both runs. It
clears the input-address field and returns `0` to the graph in each.
Neither run changes the traced slot or pool fields between that return
and AVC admission. The enqueue success leaves the queue-full event clear.
At the modeled AVC task switch, the original consumer takes the exact
queued bytes. The adapter checks active width against both pitches and
requires equal pitches. Both records have geometry `3840×2160` and
pitches `3984/3984`. Applying crop `0x80` gives Y/C
`0x50C6CC80` / `0x514B5380` in both 20-byte ring records.

**First boundary after admission.** The native ring worker counts one
entry and takes its below-three branch. A separate diagnostic call to
the ring reader retrieves the identical record. This single-request test left the AVC service trigger and downstream
frame use open. The static AVC service
callback at `1048841E` / `1048754E` posts `0x10` when its input is 1.
Its execution and the downstream worker's read are separate from the
observed queue insertion.

**Model and stubs.** The replay starts with an acquired slot and lane 0
pending at node 3. It uses mode `0x12`, a selected cadence, a nonzero
`frame+0x270`, and config `+0x16BC=1` to leave the optional transform
off. It starts with AVC active and its input queue and output ring empty.
The boot copy, graph selection, worker-pointer stores, packet construction,
cursor advances, coordinator flag operations, wait results and AVC queue
payload transfers execute native code. The harness supplies OS mailbox
identities and delivers only the packet pointers emitted by firmware.
It models task switches, the clock and RAM-backed IIP IRQ status. It
supplies the index lists' heap storage and bypasses mutex creation,
uncontended mutex operations and ready-list scheduling. The AVC worker
is scheduled by the harness at its original consumer entry. The
experiment stops the producer before its post-submit callback and uses
descriptor memory only.

**Result.** `emulated` and `static`, `PASS` on both builds. A necessary
IIP completion gate on the tested submit path is refuted. The comparison
extends through native AVC queue admission and adapter conversion.
The registration, distinct event objects, image wait, F1 and input-address
replays passed again on each master. The shared-surface baseline passed
16 cases per build. Public repository and dependency checks, all 8
unittests and the CLI help checks passed.
[Public checks](../../CONTRIBUTING.md#code-and-report-changes)

<details>
<summary>Evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.card-submit",
  "label": "Single admitted request through AVC ring append",
  "anchor": "ev-card-submit",
  "runs": {
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"},
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"}
  },
  "scripts": ["scripts/trace_mipu_wait.py", "scripts/trace_iip_completion.py", "scripts/trace_card_wait.py", "scripts/trace_card_avc.py"],
  "conditions": "Mode 0x12, lane 0 pending at node 3, cadence passes, AVC active. Same slot with channel 0x38 delivered or withheld.",
  "limits": "Modeled mailbox and task switches. One ring entry. Diagnostic dequeue is separate from the worker's below-three branch.",
  "nodes": [
    {"id": "claim.submit-gate", "label": "IIP completion is required for the single admitted request to reach AVC queue insertion and ring append.", "anchor": "ev-submit-control", "evidence": ["emulated", "static"], "hypothesis": "refuted"}
  ],
  "edges": []
}
```

</details>

<a id="ev-avc-command"></a>

### Timer-driven AVC consumption

2 December 2026. Base `ee679863`. Does withholding channel `0x38` for one
identified card request change which descriptor the AVC worker reads or
which addresses reach the encoder? A completion check at ring admission
predicts different selections for otherwise identical requests. A wait in
the producer can also stop later requests before the consumer reaches its
own threshold. These observations distinguish the two explanations.

```sh
work/.venv/bin/python -B scripts/trace_mipu_wait.py C1.70 work/analysis/Z6_2_0170/eg1850_mas_01700.bin --avc-consumer
work/.venv/bin/python -B scripts/trace_mipu_wait.py C1.62 work/analysis/Z6_2_0162/eg1850_mas_0162a.bin --avc-consumer
```

**Session open.** Both AVC workers start in state 0. The native session
opener copies a 128-byte configuration (bytes at `+0x66..68` equal
`0,2,0`, other bytes zero), signals the outer worker with bit 1 and
waits for its acknowledgement. The worker writes `0xA1` to
`0x04287010` and parks on device `0x156` with wait mask 1 and bits 0.
Until the platform delivers the registered IRQ `0xFA`, the inner
worker has no pending command. The ISR writes 1 to `0x04287004`
and signals the waiter. The outer worker then initializes the driver,
sends configuration bit 1 to the inner worker, waits for its reply,
installs the timer callback and acknowledges the opener. Both workers
reach state 1 through firmware. The platform supplies the opening
request and the device IRQ. The notification table for `0x43040200`
has no subscriber in this fixture.

<a id="ev-avc-service"></a>

**Service wake.** The trace captures the timer IRQ binding and both task
entries at their OS registration boundaries. Before delivery both tasks
are parked in their own native kernel waits. The model sets the timer
status at `0x2C010110` and delivers IRQ `0xAC` to its registered entry.
The period register at `0x2C011108` holds 1,668,332 in the selected preset.
The timer's registered callback receives 1 and posts bit `0x10` to the
outer AVC task. The outer task consumes its pending 32-byte input,
appends the 20-byte record, posts bit `0x10` to the inner task and waits
for a reply. The inner task in state 1 calls the ring consumer with
its second argument (the depth override) equal to zero. While the encoder only
needs more inputs it acknowledges the outer task and both park again.
[Registered workers and kernel wait replay](../../scripts/trace_avc_service.py)

| Runtime landmark in the EG master | C1.70 | C1.62 |
| --- | --- | --- |
| Session opener / device IRQ `0xFA` entry / inner setup | `10488BCA` / `103889B0` / `104A4CD0` | `10487CFA` / `10387C9C` / `104A3E00` |
| Registered timer IRQ / timer service callback / callback posting `0x10` | `10370B7C` / `1055355A` / `1048841E` | `10370380` / `1054F996` / `1048754E` |
| Outer worker / queue consumer / adapted record | `10488796` / `104881DE` / `10488238` | `104878C6` / `1048730E` / `10487368` |
| Inner state-1 dispatch / first bank call / consumer | `104A5014` / `104A4A6A` / `104A46E6` | `104A4144` / `104A3B9A` / `104A3816` |
| Loads of Y and C from the dequeued record / descriptor builder | `104A4790` / `104A479A` / `104D9CC4` | `104A38C0` / `104A38CA` / `104D63D4` |
| Indexed plane writer / CPU store to the encoder register window | `104BEE26` / `1051F25C` | `104BB36A` / `1051B900` |

<a id="ev-avc-preset"></a>

**Encoder conditions.** Firmware sizes the descriptor pools from its fixed
heap, constructs the wrapper, selects the 4K HQ 29.97 preset and starts
with both input banks empty. The platform supplies independent work areas
at `0x80000000` and `0x90000000`. The two plane addresses in each request
come from the card pool. The selected preset has grouping field 1. Its
builder preserves dequeue order. With field 3 the same instruction block
moves the third record ahead of the first two. The 118 bytes from
`104A4770` / `104A38A0` through builder argument setup match on the two
masters. The older direct-entry C1.70 experiment exercises that permutation
with distinguishable synthetic records and an already active bank.
[Original diagnostic and live descriptor observations](../../scripts/analyze_frame_input.py)

<a id="ev-avc-inputs"></a>

**Request provenance.** The incoming frame, its cadence and pending lane 0
node 3 are fixture inputs. The stock mode `0x12` pool constructor builds
30 slots over synthetic backing memory. Each card caller acquires a
different slot, constructs the IIP request and sends its original packet.
The fixture reuses the source pair `60000200/608B6B80`. Software selects
distinct destination Y/C addresses for each request. The graph submits
`(slot+0x18, 1, 0)`. The adapter accepts matching pitches of 3984 for
active width 3840 and adds crop `0x80` to each base. The 32-byte queue
packet, 20-byte ring record and builder's `(size, Y, C)` are checked
against each other as the records move. The common size is `0xC4F680`.
[Producer and mailbox checks](../../scripts/trace_card_avc.py)

| Request | Input frame | Acquired slot (pool index) | Ring index (decimal) | Y / C after crop (hex) | Encoder indices Y / C (hex) |
| --- | --- | --- | ---: | --- | --- |
| 1 | `20040000` | `20032D18` (0) | 29 | `50000080 / 50848780` | `00 / 01` |
| 2 | `20045000` | `20032D88` (1) | 0 | `50C6CC80 / 514B5380` | `04 / 05` |
| 3 | `2004A000` | `20032DF8` (2) | 1 | `518D9880 / 52121F80` | `08 / 09` |
| 4 | `2004F000` | `20032E68` (3) | 2 | `52546480 / 52D8EB80` | `20 / 21` |
| 5 | `20054000` | `20032ED8` (4) | 3 | `531B3080 / 539FB780` | `24 / 25` |
| 6 (main target) | `20059000` | `20032F48` (5) | 4 | `53E1FC80 / 54668380` | `28 / 29` |

The frame and slot addresses in the table are model addresses. Ring
cursors start equal at 28 to exercise wrap. Each send reuses the card
request object (`C235FAC4` on C1.70, `C235CE84` on C1.62). Its input
points back to the specific frame at `+0x7E8` and slot at `+0x738`.
The scheduler releases each completed request before the next snapshot
uses its input buffer. Those links and both plane values distinguish the
sends even though the same job and packet addresses recur.

<a id="ev-avc-depth"></a>

**Depth and selection.** At depth two the reader stays idle. At three
it removes requests 1, 2, 3 in that order. Each dequeue succeeds,
and the consumer checks that the two pitches match before loading the Y/C
addresses and builds the first grouped descriptor. The second bank
immediately tests depth zero. Requests 4 and 5 take it to one and two.
Request 6 takes it to three and the reader selects 4, 5, 6 in order.
The two grouped descriptor addresses are `C1D4DFDC / C1D4E034` on
C1.70 and `C1D4B55C / C1D4B5B4` on C1.62. Each of the six ring
records came from its own card request. All seven observed consumer
calls pass zero as the depth override.

<a id="ev-avc-controls"></a>

**Matched IIP controls.** All runs use the same modeled timer delivery
and card deadline per request. In the main comparison requests 1–5
complete in both runs. Only request 6's channel `0x38` changes.

| IIP condition | Target card/IIP result | Last observed AVC action |
| --- | --- | --- |
| All six complete | Status `0xF1`, bits `0x1E2`, native F1, scheduler release and card result 1. | Both grouped descriptors reach the writer. Last CPU store is `[0x24070454] = 2`. |
| Only request 6 lacks channel `0x38` | Status `0x71`, bits `0xE2`, no F1. The card wait expires after 1000 ticks, the wrapper returns 0, and the IIP job remains bound. | Identical dequeues, target Y/C loads, twelve programmed plane addresses and command. |
| Only request 3 lacks channel `0x38` | Same outstanding IIP wait. Three distinct requests reach AVC. A fourth slot is acquired. | First grouped descriptor built. The second bank is empty. No plane-register stores or device command. |

In the third run the next caller reaches its original clear of
`input+4` for `0x784` bytes at `10264D30` / `10264BF4`. Request 3
still owns that input, including its slot pointer. The replay stops
before the first four-word store at `1035D2EC` / `1035C394`, with the
old words `(1,0,0,0)` intact and all four source registers zero. The
model has no established handoff that would permit this overwrite.
It leaves request 4 unsubmitted. This is an ownership boundary for
this experiment. A camera-wide deadlock remains unverified.

<a id="ev-avc-device"></a>

**Hardware boundary.** CPU loads from the dequeued copies and the
builder outputs establish descriptor use. On request 6 the writer makes
two calls, selects each Y/C index with a CPU store to `0x24070438`,
then stores its address to `0x2407043C`. The last pair belongs to
request 6, at indices `0x28/0x29`. After all twelve addresses, native
code at `104BDF14` / `104BA458` issues `(0x454, 2)`. The MMIO store at
`1051F25C` / `1051B900` executes and the worker parks on driver bit
`0x1`, which is clear. The outer worker still awaits its reply. The
model provides no encoder response. The checked active ranges of the
planes are unmapped throughout consumer execution. There was no CPU
read of sample memory. Actual DMA, pixel readiness, subsequent picture
commands and encoded output remain unverified **for this 4K path**.
The [Full HD pixel control](avc-stop-pending.md#avc-pixel-movie) uses
different, explicitly supplied surfaces and a command-paced H.264 model.
Its [continuous two-GOP extension](avc-stop-pending.md#avc-next-idr)
traces two actual reads of distinct allocations after a refill of the
same indexed pair. It does not join the card producer here to those pixels.

<a id="ev-avc-admission"></a>

**Upstream boundary.** A separate CPU control executes the incoming-frame
controller on C1.70 at `103D349E` and on C1.62 at `103D266E`. With
state/mode `0/0` it rejects frame mode `0x12` at `103D34B6` /
`103D2686`. The subsequent series starts from admitted node 3 for each
input. The controller's admission, preceding nodes 0–2, the other graph
lane and independent camera exposures are outside that result. The
first post-submit worker at node 6 remains parked and retries after
native five-tick timeouts. Its native mailbox keeps later packets linked,
including four queued at the six-request hardware boundary. No terminal
completion is supplied to clear this wait.

The model supplies frame arguments, source/HDMI descriptors, task
switches, clock and peripheral status. It models uncontended locks,
cache maintenance during buffer setup and selected mailbox transport.
Kernel bootstrap reserves space for 16 event objects to accommodate
the extra workers. Firmware constructs its own event objects, card pool
and descriptor banks. The replay supplies no duplicate records, slots or
extra queue entries.

<a id="ev-avc-outcome"></a>

**Outcome.** `PASS` on C1.70 and separately on C1.62. Evidence tags
`static`, `emulated`. The registered timer-driven worker and its use
of the target addresses are supported for an admitted frame in this
preset. A further software check for target IIP completion up to the
first encoder command is refuted in the tested controls. Independent
frame generations and device-side consumption remain `unverified`.

The new `--avc-consumer` entry in `scripts/trace_mipu_wait.py` combines
the series in `trace_card_avc.py`, per-request waits in `trace_card_wait.py`
and `trace_iip_completion.py`, the registered service in
`trace_avc_service.py` and plane/command observations in
`analyze_frame_input.py`. The stage also updates the script allowlist,
this card and the status page. The dependency check, public repository
check with dependencies, eight unit tests and both CLI help checks
passed. The shared-surface replay passed all 16 cases per build.
All five earlier wait, completion and submit replay modes passed on
both masters. The standalone C1.70 frame-input diagnostics also passed.
[Standard commands](../../AGENTS.md#checks-from-the-repository-root)

<details>
<summary>Evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.avc-command",
  "label": "Six admitted card requests up to the encoder command",
  "anchor": "ev-avc-command",
  "runs": {
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"},
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"}
  },
  "scripts": ["scripts/trace_mipu_wait.py", "scripts/trace_iip_completion.py", "scripts/trace_card_wait.py", "scripts/trace_card_avc.py", "scripts/trace_avc_service.py", "scripts/analyze_frame_input.py"],
  "conditions": "Mode 0x12, lane 0 at node 3 per request, simulated opening IRQ 0xFA and timer IRQ 0xAC, 4K HQ 29.97, two initially empty banks.",
  "limits": "Supplied frame cadence, common source planes, modeled clock, task switches and IRQs. Active pixel ranges unmapped. No encoder response.",
  "nodes": [
    {"id": "question.admitted-to-command", "label": "How far can an admitted request be traced toward verified use of its pixels?", "anchor": "ev-avc-outcome", "evidence": ["unverified"], "hypothesis": "open"},
    {"id": "claim.timer-service", "label": "The timer wakes the outer worker to append the record. Its 0x10 post wakes the inner consumer.", "anchor": "ev-avc-service", "evidence": ["emulated"], "hypothesis": "supported"},
    {"id": "claim.six-slots", "label": "Six admitted requests acquire slots 0–5, each traceable from its submitted descriptor to a ring record.", "anchor": "ev-avc-inputs", "evidence": ["emulated"], "hypothesis": "supported"},
    {"id": "claim.two-banks", "label": "Depth two gives no dequeue. The two empty banks take requests 1–3 then 4–6 in order.", "anchor": "ev-avc-depth", "evidence": ["emulated"], "hypothesis": "supported"},
    {"id": "claim.cpu-command", "label": "With or without request 6's channel 0x38, the CPU programs twelve Y/C addresses and command value 2, then waits for driver bit 1.", "anchor": "ev-avc-device", "evidence": ["emulated", "static"], "hypothesis": "supported"},
    {"id": "claim.target-completion-gate", "label": "The first encoder command requires IIP completion for request 6 after requests 1–5 complete.", "anchor": "ev-avc-controls", "evidence": ["emulated"], "hypothesis": "refuted"},
    {"id": "claim.third-request-stop", "label": "Without request 3's channel 0x38 the replay stops before reusing its input. One bank, no fourth submission or command.", "anchor": "ev-avc-controls", "evidence": ["emulated"], "hypothesis": "supported"},
    {"id": "condition.admitted-preset", "label": "Each request starts at node 3. 4K HQ 29.97, grouping field 1, equal pitches, two empty banks.", "anchor": "ev-avc-preset"},
    {"id": "object.encoder-command", "label": "Encoder command register written by the CPU", "anchor": "ev-avc-device", "space": "mmio", "addresses": {"C1.62": "0x24070454", "C1.70": "0x24070454"}},
    {"id": "object.sixth-slot", "label": "Slot 5 selected for request 6 in the six-request replay", "anchor": "ev-avc-inputs", "space": "model-ram", "addresses": {"C1.62": "0x20032F48", "C1.70": "0x20032F48"}},
    {"id": "question.node-admission", "label": "What admits a mode-0x12 frame through nodes 0–2 to node 3 after controller open? The cold 0/0 control rejects that mode.", "anchor": "ev-avc-admission", "evidence": ["unverified"], "hypothesis": "open"},
    {"id": "question.pixel-read", "label": "Does the encoder acknowledge the command and DMA-read ready pixels?", "anchor": "ev-avc-device", "evidence": ["unverified"], "hypothesis": "open"},
    {"id": "question.frame-generations", "label": "Do the six distinct software requests represent independent physical exposures?", "anchor": "ev-avc-admission", "evidence": ["unverified"], "hypothesis": "open"}
  ],
  "edges": [
    ["question.admitted-to-command", "depends_on", "claim.timer-service"],
    ["question.admitted-to-command", "depends_on", "claim.six-slots"],
    ["question.admitted-to-command", "depends_on", "claim.two-banks"],
    ["question.admitted-to-command", "depends_on", "claim.cpu-command"],
    ["question.admitted-to-command", "depends_on", "claim.target-completion-gate"],
    ["question.admitted-to-command", "depends_on", "claim.third-request-stop"],
    ["question.admitted-to-command", "depends_on", "question.node-admission"],
    ["question.node-admission", "depends_on", "claim.recording-mode-open"],
    ["question.node-admission", "depends_on", "claim.open-metadata-reject"],
    ["question.admitted-to-command", "depends_on", "question.pixel-read"],
    ["question.admitted-to-command", "depends_on", "question.frame-generations"],
    ["question.admitted-to-command", "limited_by", "condition.admitted-preset"],
    ["claim.cpu-command", "depends_on", "object.encoder-command"],
    ["claim.two-banks", "limited_by", "condition.admitted-preset"],
    ["claim.six-slots", "depends_on", "object.sixth-slot"],
    ["claim.cpu-command", "refutes", "claim.target-completion-gate"],
    ["question.admitted-to-command", "depends_on", "claim.submit-gate"],
    ["question.pixel-read", "depends_on", "question.readiness-write"],
    ["question.admitted-to-command", "depends_on", "object.encoder-command"]
  ]
}
```

</details>

### Recording controller and next input

Does the IIP job for request 3 have to release its input before the next
incoming recording frame can be admitted to card graph node 3? The test
varies channel `0x38` on request 3 and watches the next capture packet,
card caller entry, slot store and request send. A difference at admission
would distinguish the two prior-job states. A shared stop before capture
delivery leaves the admission question open.

<a id="recording-replay"></a>

Both commands verify the extracted EG master against the build's SHA-256
in [Inputs and method](#inputs-and-method). Code landmarks below are Thumb
runtime addresses at load base `0x10020000`. RAM and model objects are
identified separately.

```sh
.venv/bin/python -B scripts/trace_mipu_wait.py C1.70 work/analysis/Z6_2_0170/eg1850_mas_01700.bin --controller-input
.venv/bin/python -B scripts/trace_mipu_wait.py C1.62 work/analysis/Z6_2_0162/eg1850_mas_0162a.bin --controller-input
```

<a id="recording-mode-open"></a>

**Mode selection and open.** With the card recording configuration, the
native selector returns `0x12` and its caller writes that byte into the
recording state. The startup copy supplies controller state/mode `0/0`.
A separate window at the native open-request caller serializes the selected
mode into a four-byte request. The opener writes controller mode `0x12`
and state 1. This explains the cold rejection seen in the earlier
[controller control](#ev-avc-admission).

<a id="recording-transport"></a>

The continuous prefix starting at the selector reaches the transport call
with `(4, 0x13)` and stops at a null pointer before open. In a separate
transport boot window the native entry receives the ROM IRQ descriptor
table. Kernel service `0x80430200` rejects IRQ `0x7F` with `0xFFEF0000`
while the modeled IRQ count is zero. The probe observes the result
before the wrapper overwrites it. The direct open window begins after
this missing part of session startup.
[Controller probes](../../scripts/trace_card_controller.py)

<details>
<summary>Evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.recording-controller-open",
  "label": "Recording mode publication and controller open window",
  "anchor": "recording-mode-open",
  "runs": {
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"},
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"}
  },
  "scripts": ["scripts/trace_mipu_wait.py", "scripts/analyze_frame_input.py", "scripts/trace_card_controller.py", "scripts/trace_card_avc.py", "scripts/trace_iip_completion.py", "scripts/trace_card_wait.py", "scripts/compare_hdmi_card.py", "scripts/trace_avc_service.py"],
  "conditions": "Recorded card configuration, cold controller bytes from the startup copy. Execute the open-request caller separately after the selector window.",
  "limits": "The continuous selector prefix stops before open at a zero transport pointer. Native IRQ registration is examined in a separate boot window.",
  "nodes": [
    {"id": "claim.recording-mode-open", "label": "The selector publishes 0x12. The isolated open request sets controller state/mode to 1/0x12 from cold 0/0.", "anchor": "recording-mode-open", "evidence": ["emulated", "static"], "hypothesis": "supported"},
    {"id": "claim.transport-prefix-stop", "label": "The selector prefix reaches a zero transport pointer before open. The separate boot control sees IRQ count zero and registration rejection.", "anchor": "recording-transport", "evidence": ["emulated", "static"], "hypothesis": "supported"},
    {"id": "object.recording-opener", "label": "Native controller opener", "anchor": "recording-landmarks", "space": "runtime-code", "addresses": {"C1.62": "0x103D1A60", "C1.70": "0x103D2890"}}
  ],
  "edges": [
    ["claim.recording-mode-open", "depends_on", "object.recording-opener"]
  ]
}
```

</details>

<a id="recording-landmarks"></a>

| Runtime landmark | C1.70 | C1.62 |
| --- | --- | --- |
| Selector / select mode 0x12 / store to recording state | `10315A2C / 10315946 / 1031EE62` | `103150B8 / 10314FD2 / 1031E4EE` |
| Recording mode byte / controller base in RAM (state +1, mode +2) | `C1868A73 / C1864CD0` | `C18685F3 / C1864858` |
| Open call / opener / mode store / state store | `1031EF5C / 103D2890 / 103D290A / 103D2920` | `1031E5E8 / 103D1A60 / 103D1ADA / 103D1AF0` |
| Transport load / IRQ registration result before wrapper return | `1038A75A / 103A294A` | `10389A46 / 103A1C1E` |
| Capture producer / next halfword load through resource 0x50 | `10399AB8 / 1030250E` | `10398DA4 / 10301CD6` |
| Resource 0x50 binding call / descriptor in RAM | `1026E8DA / C185F468` | `1026E79E / C185EFF4` |
| Session handler / native call to the frame factory | `10322448 / 103225C4` | `10321AD4 / 10321C50` |
| Frame factory / writes of mode and cadence | `103215BC / 10321700 / 1032172C` | `10320C48 / 10320D8C / 10320DB8` |
| Pending append / factory's next word load via resource 0x29 | `102334F4 / 102132A4` | `10233434 / 1021325C` |
| Graph constructor / mode comparison / rejection after open | `103D3464 / 103D349E / 103D3640` | `103D2634 / 103D266E / 103D2810` |
| Metadata ready check / next load through frame+0x70 | `10273F26 / 103AAD30` | `10273DEA / 103AA004` |
| Work consumer / registered frame dispatcher | `10234DDA / 10323DC6` | `10234D1A / 10323452` |

<a id="recording-owners"></a>

**Previous-job controls.** Three fixture frames begin at the previously
tested node 3 and use the same source Y/C pair. Native code builds and
submits their three requests. The comparison starts after the third
card wait and post-submit notification, before attaching a fourth graph
or acquiring a fourth slot. The third slot is `0x20032DF8` in the
modeled heap in each run. Its identity is followed within that run.

| Request 3 | Parked job / scheduler bank at entry to the capture probe | Card state |
| --- | --- | --- |
| Required channels complete | Bits `0x1E2`, owner cleared, active count 0 | Third slot retained, saved input-Y guard clear |
| Channel `0x38` withheld | Bits `0xE2`, owner still names request 3, active count 1, job parked | Same third slot retained, saved input-Y guard clear after card timeout |

<a id="recording-capture-pair"></a>

**Matched capture producer.** In both cases the original binding looks
up resource `0x50` (length `0x168000`) and passes its zero backing
address to the setter. The producer calls the helper before the branch
that can send `0x04200001` to the capture callback. The helper reaches
`LDRH.W r0, [r0, #0xF0]` at `1030250E` on C1.70 and `10301CD6` on
C1.62. Its measured PC and registers give the next effective address
`0xCA0F0` for a two-byte read. The replay stops before that instruction.
The helper has not returned, the producer has not emitted the packet,
and the registered callback and `0x041A0001` dispatcher hooks see no call.
The watches see no new card entry, slot store or send. Each run preserves
its own previous owner and slot. The missing backing precedes the point
where the next request could test contention.
[Capture producer and watch sites](../../scripts/trace_card_avc.py)

<details>
<summary>Evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.capture-resource50",
  "label": "Matched capture-event producer after request 3",
  "anchor": "recording-capture-pair",
  "runs": {
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"},
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"}
  },
  "scripts": ["scripts/trace_mipu_wait.py", "scripts/analyze_frame_input.py", "scripts/trace_card_avc.py", "scripts/trace_card_controller.py", "scripts/trace_iip_completion.py", "scripts/trace_card_wait.py", "scripts/trace_avc_service.py"],
  "conditions": "Three fixture frames admitted to node 3. Only request 3's channel-0x38 input changes. Both controls enter the native capture-event producer after the third card wait.",
  "limits": "Synthetic task environment, supplied IRQ status and clock. Stop before the first halfword load through resource 0x50. Slot and owner compared within each run.",
  "nodes": [
    {"id": "claim.third-owner-contrast", "label": "Request 3 completes at 0x1E2 and clears its owner (active 0), or stays bound and parked at 0xE2 (active 1).", "anchor": "recording-owners", "evidence": ["emulated", "static"], "hypothesis": "supported"},
    {"id": "claim.capture-resource50-stop", "label": "Both capture runs bind resource 0x50 with zero backing and length 0x168000. The next instruction would read two bytes at backing + 0xCA0F0.", "anchor": "recording-capture-pair", "evidence": ["emulated", "static"], "hypothesis": "supported"},
    {"id": "claim.no-fourth-capture", "label": "Neither control emits capture packet 0x04200001 or delivers 0x041A0001. No fourth request or fourth slot acquisition occurs.", "anchor": "recording-capture-pair", "evidence": ["emulated", "static"], "hypothesis": "supported"},
    {"id": "object.resource50-descriptor", "label": "Capture resource 0x50 descriptor in master RAM", "anchor": "recording-landmarks", "space": "runtime-ram", "addresses": {"C1.62": "0xC185EFF4", "C1.70": "0xC185F468"}}
  ],
  "edges": [
    ["claim.capture-resource50-stop", "depends_on", "object.resource50-descriptor"],
    ["claim.no-fourth-capture", "depends_on", "claim.capture-resource50-stop"]
  ]
}
```

</details>

<a id="recording-factory"></a>

**Independent factory pair.** Two fresh runs recreate the same complete
and parked third-request states. Each enters the factory at its caller's
branch-and-link with the recording configuration and a zero event word.
The outer handler state remains zero. Static inspection places the
configuration branch in states 2, 7 and 8. State 6 is rejected before
the table. State 9 follows a different branch that can reach the factory.
The fixture supplies neither a capture packet nor an outer-handler transition.

The native factory requests a 64-byte-aligned `0x2C0`-byte frame and a
12-byte list node from the modeled heap. It assigns its first sequence ID
1, copies the published mode `0x12` into `frame+0x0D`, and stores the
configuration in `+0x144`. Sequence index 0, period 2 and phase 0 yield
`+0x270 = 1`. Its frame ID counts from the factory's own initial state,
independently of the three node-3 fixtures. Bootstrapped storage serves
five native mutexes. All twelve timed acquisitions succeed and releases
balance for each handle.

The pending list receives the allocated pointer `0x200B0000` in each
run's model. As the lists start empty, one frame is pending, zero are
ready and there are no work items. A separately scheduled supplier
returns zero while requesting work for participant `0x10`, before frame
selection or callback `0x041A0009`. Feeder diagnostics find a required
mask `0x200100` with zero active work/frame pointers and pending mask,
zero active capture sessions and an empty capture tail. Static code
distinguishes the `0x1584`-byte work object from the factory's frame.

<a id="recording-resource29"></a>

**Factory stop.** After the append, both access paths for resource
`0x29` return zero. Its startup descriptor declares offset `0x14500`,
length `0xBAF8` and zero backing. The observed next PC is
`102132A4` on C1.70 and `1021325C` on C1.62.
Disassembly gives `LDR r1, [r0, #0x48]`. With the observed `r0 = 0`,
its effective address would be `0x48`. The instruction is not executed.
Neither factory returns. The new frame's source
descriptor at `+0x94` and output slot at `+0xA8` still contain zero.
The native startup setter supplies the mathematical callback, and
additional global pages use the verified startup zero-fill range.
[Factory replay and matched checks](../../scripts/analyze_frame_input.py)

<a id="recording-constructor"></a>

**Constructor and metadata controls.** Direct constructor calls on the
factory's frame reject at the mode check with cold state/mode `0/0`.
With the controller opened, `1/0x12` passes that comparison. The boot
constructor initializes eight double-buffered metadata objects. Objects
1 and 2 have 10 and 11 bytes per copy and zero publication fields at
`+0x14`. The graph constructor tests object 1, gets zero and rejects
before testing object 2 or allocating the graph. The additional cold
and metadata producer controls use a completed request 3. In the latter
control the producer accepts sequence ID 1 and reaches the next halfword
load through the null surface at `frame+0x70` (effective address
`0x1E`) before metadata publication. These calls use saved execution
contexts and do not resume the suspended factory.
[Controller admission and metadata probes](../../scripts/trace_card_controller.py)

<details>
<summary>Evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.frame-factory-window",
  "label": "Independent factory pair, supplier and constructor diagnostics",
  "anchor": "recording-factory",
  "runs": {
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"},
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"}
  },
  "scripts": ["scripts/trace_mipu_wait.py", "scripts/analyze_frame_input.py", "scripts/trace_card_avc.py", "scripts/trace_card_controller.py", "scripts/trace_iip_completion.py", "scripts/trace_card_wait.py", "scripts/trace_avc_service.py"],
  "conditions": "Fresh complete/parked pair after request 3. Direct call to the factory with recording configuration and zero event word. Cold and metadata controls start fresh with request 3 complete.",
  "limits": "Modeled heap and bootstrap lock storage. Direct supplier, constructor and metadata calls preserve the factory stop. There is no capture delivery or factory return in these windows.",
  "nodes": [
    {"id": "claim.factory-pending", "label": "The directly called factory appends frame ID 1 (mode 0x12, cadence eligible). One pending, zero ready/work. The supplier returns zero.", "anchor": "recording-factory", "evidence": ["emulated", "static"], "hypothesis": "supported"},
    {"id": "claim.factory-resource29", "label": "In both factory controls the two resource-0x29 lookups return zero. Each run stops before the word load at effective 0x48.", "anchor": "recording-resource29", "evidence": ["emulated", "static"], "hypothesis": "supported"},
    {"id": "claim.open-metadata-reject", "label": "Cold 0/0 rejects mode 0x12. After direct open, 1/0x12 matches but metadata object 1 is unpublished. Graph allocation is unreached.", "anchor": "recording-constructor", "evidence": ["emulated", "static"], "hypothesis": "supported"},
    {"id": "claim.metadata-null-surface", "label": "A separate metadata producer call reaches a load through the null pointer in frame+0x70 before publication.", "anchor": "recording-constructor", "evidence": ["emulated", "static"], "hypothesis": "supported"},
    {"id": "object.factory-read", "label": "Instruction requiring the resource-0x29 word", "anchor": "recording-landmarks", "space": "runtime-code", "addresses": {"C1.62": "0x1021325C", "C1.70": "0x102132A4"}},
    {"id": "object.first-factory-frame", "label": "First factory-allocated frame in each factory control (ID 1)", "anchor": "recording-factory", "space": "model-ram", "addresses": {"C1.62": "0x200B0000", "C1.70": "0x200B0000"}}
  ],
  "edges": [
    ["claim.factory-pending", "depends_on", "object.first-factory-frame"],
    ["claim.factory-resource29", "depends_on", "object.factory-read"],
    ["claim.open-metadata-reject", "depends_on", "claim.recording-mode-open"]
  ]
}
```

</details>

<a id="recording-admission-outcome"></a>

**3 December 2026 replay on C1.62 and C1.70.** The expected stops and state
comparisons in the capture, controller and factory controls are `PASS` on
each master (`emulated` with `static` landmark checks). Continuous admission from
the capture source to node 3 is `BLOCKED` on each master. Whether a
previous job's ownership changes a successful next admission is **open**
(`unverified`). Both capture runs stop at resource `0x50` before the
discriminating transition.

The full JSON reports from the original experiment and the publication
replay have matching SHA-256 digests on each build. All six preceding
wait/card/AVC replay modes and all 16 shared-surface cases passed on each
master. The public file, dependency and graph checks, 16 unit tests and both
CLI help checks passed. [Public commands](../../AGENTS.md#checks-from-the-repository-root)

The earlier [third-request control](#ev-avc-controls) acquired a fourth
slot from a fixture-admitted frame. The harness then stopped before a
conflicting store to request 3's input. In the capture pair neither the
fourth slot nor that store is reached. The
[input-address clear](#ev-card-notify) remains observable after a card
timeout. Firmware protection of the still-bound buffer remains open. The
separate six-request evidence ends at the CPU's
[first encoder command](#ev-avc-device). It establishes neither a physical
frame generation nor a device-side pixel read.

<details>
<summary>Evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.admission-to-node3",
  "label": "Continuous capture-source-to-node-3 admission",
  "anchor": "recording-admission-outcome",
  "runs": {
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "BLOCKED"},
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "BLOCKED"}
  },
  "scripts": ["scripts/trace_mipu_wait.py", "scripts/analyze_frame_input.py", "scripts/trace_card_avc.py", "scripts/trace_card_controller.py", "scripts/trace_iip_completion.py", "scripts/trace_card_wait.py", "scripts/trace_avc_service.py"],
  "conditions": "Compare the next incoming recording frame with request 3 completed versus still bound. To test admission, a native capture delivery and a new graph entry must be observed.",
  "limits": "Both capture runs end at missing resource 0x50. The factory pair starts at a downstream call in fresh runs. Device DMA and frame generation remain unobserved.",
  "nodes": [
    {"id": "question.prior-job-admission", "label": "Does ownership by the previous IIP job determine whether the next incoming recording frame reaches node 3?", "anchor": "recording-admission-outcome", "evidence": ["unverified"], "hypothesis": "open"},
    {"id": "condition.controller-input-replay", "label": "Offline boundary replay: python3 -B scripts/trace_mipu_wait.py <build> <verified-EG-master> --controller-input.", "anchor": "recording-replay"},
    {"id": "object.capture-read-pc", "label": "Next Thumb load through resource 0x50 where continuous admission stops", "anchor": "recording-landmarks", "space": "runtime-code", "addresses": {"C1.62": "0x10301CD6", "C1.70": "0x1030250E"}},
    {"id": "claim.prior-iip-gates-admission", "label": "A still-bound previous IIP job prevents successful admission of the next recording frame.", "anchor": "recording-admission-outcome", "evidence": ["unverified"], "hypothesis": "open"}
  ],
  "edges": [
    ["question.prior-job-admission", "depends_on", "claim.third-owner-contrast"],
    ["question.prior-job-admission", "depends_on", "claim.capture-resource50-stop"],
    ["question.prior-job-admission", "depends_on", "claim.no-fourth-capture"],
    ["question.prior-job-admission", "depends_on", "claim.recording-mode-open"],
    ["question.prior-job-admission", "depends_on", "claim.transport-prefix-stop"],
    ["question.prior-job-admission", "depends_on", "claim.factory-pending"],
    ["question.prior-job-admission", "depends_on", "claim.factory-resource29"],
    ["question.prior-job-admission", "depends_on", "claim.open-metadata-reject"],
    ["question.prior-job-admission", "depends_on", "claim.metadata-null-surface"],
    ["question.prior-job-admission", "depends_on", "claim.third-request-stop"],
    ["question.prior-job-admission", "depends_on", "claim.input-guard"],
    ["question.prior-job-admission", "limited_by", "condition.controller-input-replay"],
    ["question.prior-job-admission", "depends_on", "question.node-admission"],
    ["question.prior-job-admission", "depends_on", "question.resource50-backing"],
    ["question.prior-job-admission", "depends_on", "question.resource50-external-window"],
    ["question.prior-job-admission", "depends_on", "claim.resource50-read-address"],
    ["question.prior-job-admission", "depends_on", "object.capture-read-pc"],
    ["question.prior-job-admission", "depends_on", "claim.prior-iip-gates-admission"],
    ["claim.prior-iip-gates-admission", "depends_on", "claim.third-owner-contrast"],
    ["claim.prior-iip-gates-admission", "depends_on", "claim.capture-resource50-stop"]
  ]
}
```

</details>

<a id="recording-next"></a>
<a id="resource50-replay"></a>

### Resource 0x50 backing before the capture read

The [capture pair after request 3](#recording-capture-pair) stopped at a
halfword load with a zero backing pointer. Which original instruction first
provides a nonzero backing for resource `0x50` in the modeled initialization,
and does that value reach the same producer load? If the table initializer
supplies the pointer, adding its prefix should change the descriptor, the
lookup result and the effective address together. The run without that
prefix should retain the startup zero through the same bind and producer.

```sh
.venv/bin/python -B scripts/trace_resource50.py \
  --master-170 work/analysis/Z6_2_0170/eg1850_mas_01700.bin \
  --master-162 work/analysis/Z6_2_0162/eg1850_mas_0162a.bin
```

Each master is checked against its own [SHA-256](#inputs-and-method).
Each case starts in a fresh model. Both execute the startup copy and the
native arena seed with storage for one synthetic kernel mutex slot. Both
execute the original mutex creation service. Only the writer case runs
the original bulk table initializer, including the allocator's native
lock and unlock, through its first store to the descriptor's backing field.
The replay restores the caller registers after this cut. Firmware RAM carries
the result into the same bind and capture-producer windows in both cases.
[Resource replay](../../scripts/trace_resource50.py)

<a id="resource50-writer"></a>

**First writes.** The startup copy at `0x10020072` writes zero to
descriptor `0x50`'s `+8` field on both builds. The native seed sets the
arena cursor to `0xC7F00000`. In the writer case the allocator reserves
`0x3A0000` on its first allocation, returns the old cursor and advances
it to `0xC82A0000`. The table row has offset 0 at `+4` and length
`0x168000` at `+0x0C`. The builder adds that offset to the native
allocation base and stores `0xC7F00000` at `+8`. The value comes from
the native allocator in this isolated ordering. The control omits the
builder prefix and the field retains the startup zero.

<a id="resource50-bind"></a>

**Bind and producer.** In each case the native lookup reads the backing
field and returns it to the caller. The setter writes that value to the
capture pointer field, which the producer's helper reloads. Both cases
reach the same `LDRH.W r0, [r0, #0xF0]` on their respective master.
Execution stops before that instruction. Its effective address includes
the helper's preceding address calculation, giving backing + `0xCA0F0`.

| Observation on both independently checked masters | Zero control | With native writer |
| --- | --- | --- |
| Descriptor backing returned by lookup | `0x00000000` | `0xC7F00000` |
| Value stored by setter and reloaded by helper | `0x00000000` | `0xC7F00000` |
| Effective address of the unexecuted two-byte load | `0x000CA0F0` | `0xC7FCA0F0` |

<a id="resource50-landmarks"></a>

| Thumb runtime instruction or RAM field (EG master load base `0x10020000`) | C1.70 | C1.62 |
| --- | --- | --- |
| Startup store of zero to descriptor backing | `10020072` | `10020072` |
| Boot call to arena initializer | `102000BA` | `102000BA` |
| Native arena seed store | `103C8172` | `103C7342` |
| Allocator cursor load / store | `103C818C / 103C8190` | `103C735C / 103C7360` |
| Phase-one call to the bulk initializer | `103A6C28` | `103A5EFC` |
| Bulk initializer entry / first nonzero backing store | `1024821C / 10248250` | `102480E0 / 10248114` |
| Descriptor backing field in RAM (row base +8) | `C185F470` | `C185EFFC` |
| Bind entry / lookup backing load | `1026E8DA / 103C21E0` | `1026E79E / 103C1444` |
| Setter store / bound pointer field in RAM | `102FADBA / C18A77AC` | `102FA582 / C18A4D34` |
| Capture producer / helper pointer reload / next halfword load | `10399AB8 / 10302508 / 1030250E` | `10398DA4 / 10301CD0 / 10301CD6` |

<a id="resource50-limits"></a>

**Outcome and limits.** `PASS` on C1.70 and independently on C1.62 for
the expected pointer and address changes (`emulated` with `static`
instruction checks). The bulk initializer supplies the backing in the
tested first-allocation window. The projected two-byte access lies
within the declared `0x168000` length. Neither run fills or reads the
backing. The contents and validity of the halfword, its producer and the
actual allocation order during complete boot remain open.

These are isolated code windows without an IIP job or a fourth request.
They end before a capture packet, event delivery or DMA. The earlier
[matched admission comparison](#recording-admission-outcome) remains
`BLOCKED` in both previous-job states.

<details>
<summary>Evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.resource50-backing",
  "label": "Resource 0x50 initialization through the producer's next load",
  "anchor": "resource50-replay",
  "runs": {
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"},
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"}
  },
  "scripts": ["scripts/trace_resource50.py", "scripts/trace_mipu_registration.py", "scripts/trace_mipu_wait.py", "scripts/trace_card_wait.py", "scripts/trace_card_avc.py", "scripts/analyze_frame_producer.py"],
  "conditions": "Two fresh models per verified master, native arena seed and one modeled mutex slot. Only the writer case enters the bulk initializer. Both then execute the same bind and producer windows.",
  "limits": "The initializer stops at its first store to row 0x50 +8. Full boot ordering and halfword contents are unknown. Both cases stop before the read and contain no IIP job, fourth request, emitted capture event or DMA.",
  "nodes": [
    {"id": "claim.resource50-first-write", "label": "The startup copy writes zero to row 0x50 +8. The bulk initializer stores arena allocation base + row offset (zero) on its first nonzero write.", "anchor": "resource50-writer", "evidence": ["emulated", "static"], "hypothesis": "supported"},
    {"id": "claim.resource50-arena", "label": "The stock seed gives cursor 0xC7F00000. The first allocation reserves 0x3A0000 and advances it to 0xC82A0000.", "anchor": "resource50-writer", "evidence": ["emulated", "static"], "hypothesis": "supported"},
    {"id": "claim.resource50-bind", "label": "The native lookup, setter and producer reload carry zero in the control and the allocated base in the writer case.", "anchor": "resource50-bind", "evidence": ["emulated", "static"], "hypothesis": "supported"},
    {"id": "claim.resource50-read-address", "label": "Adding the initializer changes the next two-byte address from 0x000CA0F0 to 0xC7FCA0F0. Both runs stop before LDRH.W.", "anchor": "resource50-bind", "evidence": ["emulated", "static"], "hypothesis": "supported"},
    {"id": "condition.resource50-replay", "label": "Use scripts/trace_resource50.py --master-170 PATH --master-162 PATH for the matched first-allocation and zero controls.", "anchor": "resource50-replay"},
    {"id": "object.resource50-writer-pc", "label": "First nonzero store to the backing field in the bulk prefix", "anchor": "resource50-landmarks", "space": "runtime-code", "addresses": {"C1.62": "0x10248114", "C1.70": "0x10248250"}},
    {"id": "object.resource50-backing-field", "label": "Resource row 0x50 +8 in master RAM", "anchor": "resource50-landmarks", "space": "runtime-ram", "addresses": {"C1.62": "0xC185EFFC", "C1.70": "0xC185F470"}},
    {"id": "object.resource50-ldrh-pc", "label": "Unexecuted LDRH.W at the producer read boundary in the allocation pair", "anchor": "resource50-landmarks", "space": "runtime-code", "addresses": {"C1.62": "0x10301CD6", "C1.70": "0x1030250E"}}
  ],
  "edges": [
    ["claim.resource50-first-write", "depends_on", "object.resource50-writer-pc"],
    ["claim.resource50-first-write", "depends_on", "object.resource50-backing-field"],
    ["claim.resource50-first-write", "depends_on", "claim.resource50-arena"],
    ["claim.resource50-bind", "depends_on", "claim.resource50-first-write"],
    ["claim.resource50-read-address", "depends_on", "claim.resource50-bind"],
    ["claim.resource50-read-address", "depends_on", "object.resource50-ldrh-pc"]
  ]
}
```

</details>

<a id="resource50-fill-replay"></a>

### Transfer requests covering the resource 0x50 halfword

Which source bytes can reach resource `0x50` at offset `0xCA0F0`?
The [allocation pair](#resource50-bind) stopped before the producer's
load. This experiment runs two native transfer request paths in separate
fresh models. If a programmed transfer covers the two bytes, performing
that transfer in the model should make the later native load follow
changes to the source. Omitting the transfer should preserve the initial
destination value under the same command.

```sh
.venv/bin/python -B scripts/trace_resource50_fill.py C1.70 work/analysis/Z6_2_0170/eg1850_mas_01700.bin
.venv/bin/python -B scripts/trace_resource50_fill.py C1.62 work/analysis/Z6_2_0162/eg1850_mas_0162a.bin
```

The [replay](../../scripts/trace_resource50_fill.py) checks each EG
master's [SHA-256](#inputs-and-method). Each case runs native windows
for the startup copy, first allocation, channel setup and capture bind.
The fixture supplies two kernel mutex slots, MMIO backed by model RAM
and a zeroed `0x168000`-byte destination at `0xC7F00000`. It delivers
no device IRQ. The resource row selects group `0x20`, source base
`0x13E80000`, extent `0x180000` and used length `0x168000`.

<a id="resource50-fill-command"></a>

**Native command.** The phase-8 caller selects a slice for resource
ID `0x50`. Its first selected row requests `0xCA100` bytes. A separate
caller requests the whole `0x168000`-byte resource. Both ranges cover
source `0x13F4A0F0..0x13F4A0F1` and destination
`0xC7FCA0F0..0xC7FCA0F1` under the tested first allocation. Each
programs count minus one, source and destination at bank offsets 0,
`+4` and `+8`, then stores start word `0x11109003` at `+0x18`.
The phase-8 bank is `0x04251040`, the whole-resource bank `0x04251070`.
Through command programming, watches see no CPU read of the two source
bytes and no CPU write to the destination buffer. After the start store
the driver reaches the original kernel wait entry in the same execution.
The timeout is `0xFFFFFFFF`. The requested bit is clear in both cases,
with mask `0x2` for phase 8 or `0x4` for the whole resource. The trace stops at
wait entry, before a completion IRQ or a successful wait return.

| Runtime instruction (Thumb, with ARM kernel wait entry; EG master load base `0x10020000`) | C1.70 | C1.62 |
| --- | --- | --- |
| Phase-8 selector / call / nested call selecting the ID-0x50 slice | `10200AEC / 10200AEE / 103A6F2C` | `10200AEC / 10200AEE / 103A6200` |
| Whole-resource ID-0x50 selector / call | `104B6C1E / 104B6C20` | `104B315A / 104B315C` |
| External group footer read | `103E322E` | `103E2356` |
| Count / source / destination stores | `10295EC6 / 10295ECE / 10295ED6` | `10295C9A / 10295CA2 / 10295CAA` |
| Start store / kernel wait entry / later capture-producer halfword load | `10295F82 / 10111410 / 1030250E` | `10295D56 / 101113DC / 10301CD6` |

<a id="resource50-fill-controls"></a>

**Matched controls.** For the synthetic cases the source is read-only
after initialization. The positive footer contains the four bytes
`ENDM` at `0x13FFFFFC`. At the wait boundary the test bench either
leaves the destination untouched or copies the full span latched in
the programmed registers. It restores the saved caller context and
enters the capture producer separately. A read watch records its native
two-byte load at `0xC7FCA0F0`. The replay samples `r0` after that load.

| Fixture per route, per master | Command observed | Later native halfword | Result |
| --- | --- | --- | --- |
| Master only, external source absent | None. Stops on footer load | Unreached | `BLOCKED` |
| Source present, four zero footer bytes | None. Native check returns zero | Unreached | `PASS` |
| Valid footer, source tag `0x5217`, no bus copy | Native count, source, destination and start | `0x0000` | `PASS` |
| Same source and command, modeled bus copy | Same fields | `0x5217` | `PASS` |
| Source tag changed to `0xA6C3`, modeled bus copy | Same fields | `0xA6C3` | `PASS` |

On **each** independently checked build, the two routes give eight
`PASS` model controls and two master-only `BLOCKED` cases. The evidence
is `emulated` with `static` instruction and range checks. The CPU
programs a transfer in the original code. The byte copy is an explicit
test-bench operation. The later CPU load executes in its own producer
window. Neither route observes a peripheral transfer, completion IRQ,
native wait return or full boot ordering.

<details>
<summary>Evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.resource50-fill-model",
  "label": "Native resource transfer commands and tagged producer loads",
  "anchor": "resource50-fill-controls",
  "runs": {
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"},
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"}
  },
  "scripts": ["scripts/trace_resource50_fill.py", "scripts/trace_resource50.py", "scripts/trace_mipu_registration.py", "scripts/trace_mipu_wait.py", "scripts/trace_card_wait.py", "scripts/trace_card_avc.py", "scripts/analyze_frame_producer.py"],
  "conditions": "Separate fresh models for phase 8 and the whole-resource caller. Native first allocation, read-only synthetic source, checked footer, zeroed destination and modeled MMIO.",
  "limits": "The driver reaches kernel wait entry with its requested bit clear. Only the bench copies the programmed span. The producer executes a separate load window. Hardware completion and full boot order remain open.",
  "nodes": [
    {"id": "claim.resource50-request-ranges", "label": "Phase 8 requests the first 0xCA100-byte slice. The whole-resource caller requests 0x168000 bytes. Both cover offsets 0xCA0F0..0xCA0F1.", "anchor": "resource50-fill-command", "evidence": ["emulated", "static"], "hypothesis": "supported"},
    {"id": "claim.resource50-fill-command", "label": "The CPU programs count minus one, source 0x13E80000, destination 0xC7F00000 and start 0x11109003 in the selected channel bank.", "anchor": "resource50-fill-command", "evidence": ["emulated", "static"], "hypothesis": "supported"},
    {"id": "claim.resource50-fill-wait", "label": "After the start write the driver reaches the native indefinite wait. The requested bit is clear (mask 2 in phase 8 or 4 in the whole-resource route).", "anchor": "resource50-fill-command", "evidence": ["emulated", "static"], "hypothesis": "supported"},
    {"id": "claim.resource50-fill-footer", "label": "With four zero footer bytes, the resource-0x50 call on each path returns zero before programming a transfer.", "anchor": "resource50-fill-controls", "evidence": ["emulated", "static"], "hypothesis": "supported"},
    {"id": "claim.resource50-fill-tags", "label": "No bus copy gives a native load of zero. With the full programmed span copied by the model, the native LDRH reads the chosen source tag (0x5217 or 0xA6C3).", "anchor": "resource50-fill-controls", "evidence": ["emulated", "static"], "hypothesis": "supported"},
    {"id": "condition.resource50-fill-replay", "label": "Run scripts/trace_resource50_fill.py <build> <verified-EG-master>. The valid ENDM marker and test tags are synthetic.", "anchor": "resource50-fill-replay"},
    {"id": "object.resource50-command-kick", "label": "CPU start store for the programmed transfer", "anchor": "resource50-fill-command", "space": "runtime-code", "addresses": {"C1.62": "0x10295D56", "C1.70": "0x10295F82"}},
    {"id": "object.resource50-wait-entry", "label": "Native kernel wait entry after the kick", "anchor": "resource50-fill-command", "space": "runtime-code", "addresses": {"C1.62": "0x101113DC", "C1.70": "0x10111410"}},
    {"id": "object.resource50-tagged-read", "label": "Executed LDRH.W in the producer's separate tagged controls", "anchor": "resource50-fill-controls", "space": "runtime-code", "addresses": {"C1.62": "0x10301CD6", "C1.70": "0x1030250E"}}
  ],
  "edges": [
    ["claim.resource50-fill-command", "depends_on", "claim.resource50-request-ranges"],
    ["claim.resource50-fill-command", "depends_on", "object.resource50-command-kick"],
    ["claim.resource50-fill-wait", "depends_on", "object.resource50-wait-entry"],
    ["claim.resource50-fill-tags", "depends_on", "object.resource50-tagged-read"],
    ["claim.resource50-fill-tags", "depends_on", "claim.resource50-fill-command"],
    ["claim.resource50-fill-tags", "limited_by", "condition.resource50-fill-replay"]
  ]
}
```

</details>

<a id="resource50-fill-external"></a>

**First missing external input.** Both master images end before group
`0x20`'s source. Without a supplied source the first missing word is
the group footer at `0x13FFFFFC` on both paths. The original load faults
before any transfer command. Consequently the master's table and call
sites identify a requested source range, while the actual footer, source
bytes at `0x13F4A0F0..0x13F4A0F1`, device completion and halfword on a
camera remain `unverified`. This experiment has no previous IIP job,
fourth request or recording-session dispatch. The
[matched admission comparison](#recording-admission-outcome) remains
`BLOCKED`.

<details>
<summary>Evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.resource50-external-source",
  "label": "Master-only external group footer and actual source bytes",
  "anchor": "resource50-fill-external",
  "runs": {
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "BLOCKED"},
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "BLOCKED"}
  },
  "scripts": ["scripts/trace_resource50_fill.py", "scripts/trace_resource50.py", "scripts/trace_mipu_registration.py", "scripts/trace_mipu_wait.py", "scripts/trace_card_wait.py", "scripts/trace_card_avc.py", "scripts/analyze_frame_producer.py"],
  "conditions": "Same two native callers, independently verified master per build. Group 0x20 source lies outside the master and is left unmapped.",
  "limits": "The first missing four bytes are the external group footer at 0x13FFFFFC. Actual source bytes, physical transfer completion and capture-read timing remain unknown.",
  "nodes": [
    {"id": "question.resource50-backing", "label": "During complete startup, which allocation backs resource 0x50, what bytes does group 0x20 supply, and has the transfer completed when capture reads them?", "anchor": "resource50-fill-external", "evidence": ["unverified"], "hypothesis": "open"},
    {"id": "claim.resource50-external-bytes", "label": "Valid external source bytes are transferred to backing + 0xCA0F0 before the capture load during complete recording startup.", "anchor": "resource50-fill-external", "evidence": ["unverified"], "hypothesis": "open"},
    {"id": "object.resource50-footer-load", "label": "Master-only first unmapped external footer load", "anchor": "resource50-fill-command", "space": "runtime-code", "addresses": {"C1.62": "0x103E2356", "C1.70": "0x103E322E"}}
  ],
  "edges": [
    ["question.resource50-backing", "depends_on", "claim.resource50-first-write"],
    ["question.resource50-backing", "depends_on", "claim.resource50-arena"],
    ["question.resource50-backing", "depends_on", "claim.resource50-bind"],
    ["question.resource50-backing", "depends_on", "claim.resource50-read-address"],
    ["question.resource50-backing", "depends_on", "claim.capture-resource50-stop"],
    ["question.resource50-backing", "depends_on", "claim.resource50-request-ranges"],
    ["question.resource50-backing", "depends_on", "claim.resource50-fill-command"],
    ["question.resource50-backing", "depends_on", "claim.resource50-fill-wait"],
    ["question.resource50-backing", "depends_on", "claim.resource50-fill-footer"],
    ["question.resource50-backing", "depends_on", "claim.resource50-fill-tags"],
    ["question.resource50-backing", "depends_on", "claim.resource50-external-bytes"],
    ["question.resource50-backing", "depends_on", "question.resource50-external-window"],
    ["question.resource50-backing", "depends_on", "object.resource50-footer-load"],
    ["question.resource50-backing", "limited_by", "condition.resource50-fill-replay"],
    ["question.resource50-backing", "limited_by", "condition.resource50-replay"],
    ["claim.resource50-external-bytes", "depends_on", "claim.resource50-fill-command"],
    ["claim.resource50-external-bytes", "depends_on", "question.resource50-external-window"]
  ]
}
```

</details>

<a id="resource50-fill-next"></a>
<a id="group20-source-replay"></a>

### Group 0x20 in the available update images

Can an existing, provenance-checked image locate both the external footer
and the two source bytes for the [resource-0x50 fill](#resource50-fill-external)?
The discriminator is a known mapping from a verified file to these exact
addresses in the EG master's address space. A matching four-byte string
elsewhere supplies a control for a mistaken identification.

```sh
.venv/bin/python -B scripts/check_group20_source.py C1.70 --modules work/analysis/Z6_2_0170
.venv/bin/python -B scripts/check_group20_source.py C1.70 --package work/inputs/Z6_2_0170.bin --work-dir work
.venv/bin/python -B scripts/check_group20_source.py C1.62 --package "Библиотека старых прошивок/Z6_2_0162.bin" --work-dir work
```

<a id="group20-source-corpus"></a>

**Verified inputs.** The package command uses the existing offline key
and [pinned decoder](../../work/vendor/sources.json). Either build also
accepts a directory of five extracted members via `--modules`.
The earlier C1.62 package run verified the container SHA-256 and CRC
and all five member CRCs. On C1.70 the initial package attempt stopped
at file open. The replay with the complete 49,002,888-byte container
passed the SHA-256 check against the [input table](#inputs-and-method)
and the package CRC. Its five directory entries are EG master, EG slave,
EX, TPJ and VR. Each passed its published size, SHA-256 and
member CRC checks. Comparing the bytes returned by `read_package` with
the corresponding previously extracted file from `read_members` found
all five identical. The directory offsets locate these members within
the package. Their physical placement remains open.
For both builds the EG master and slave matched the separate version
comparison. EX, TPJ and VR matched byte-for-byte by hash across builds.
[Extracted module manifest](../../work/analysis/modules.json) ·
[Version comparison](../../work/analysis/version_comparison.json)

<a id="group20-source-map"></a>

**Address mapping.** The verified group row and the earlier native lookup give
`[0x13E80000, 0x14000000)` on each master. The two requested bytes are
at group offsets `0xCA0F0..0xCA0F1` (EG addresses
`0x13F4A0F0..0x13F4A0F1`). The four-byte group footer starts at offset
`0x17FFFC` (EG address `0x13FFFFFC`). A direct mapping at the EG
master's linked base `0x10020000` would require file offsets
`0x3F2A0F0` and `0x3FDFFFC` respectively. Both exceed even the
generous upper bound that counts the master's trailing CRC as mapped.

| EG master landmark or bound | C1.62 | C1.70 |
| --- | --- | --- |
| Exclusive end at linked base, using complete member length | `0x124F913A` | `0x125147BA` |
| Native alias-table initializer (runtime PC) | `0x103C7158` | `0x103C7F88` |
| First / second native address converter (runtime PC) | `0x103C7376 / 0x103C7392` | `0x103C81A6 / 0x103C81C2` |
| Comparator's expected marker, master file offset | `0x23C7334` | `0x23E01E8` |
| Same expected marker, linked ROM / startup-copied RAM address | `0x123E7334 / 0xC185E160` | `0x124001E8 / 0xC185E5D4` |

Both native converters execute with the table built by the matching
master's initializer. The first entry has start 0, kind `0xFFFFFFFF`
and alternate 0. Both functions preserve the group base, both sample
addresses and all four footer addresses. At the next entry's start
`0x14000000` (kind 0, alternate `0xC6100000`), the first returns `0x14000000` and the second
returns `0xC6100000`. That boundary checks that the initialized table
can change the result. Physical storage layout and other address
translations remain outside these two functions.

The slave's startup copy table at file offset `0x14000` uses linked ROM
`0x1085C054` and copier `0x1002006C` in the slave CPU's own address
space. EX's reset vector is `0x080002B5` in the EX processor's space.
No EG-master installation address for TPJ or VR was established. In the inspected EG-master and
EG-slave member paths, the native directory consumer seeks in the open
file and reads a fragment into a work buffer. The master-member path begins
at `0x1039E406` on C1.70 and `0x1039D6F2` on C1.62. The slave-member
path begins at `0x1039E310` and `0x1039D5FC`, respectively. These reads
establish positions within the file. The physical installation map is unknown.

<a id="group20-source-marker"></a>

**Marker control.** The startup copy puts the *expected* `ENDM` literal
from the verified EG master into comparator RAM at the addresses above.
The external footer is the other operand of the comparison. A byte
search on each build finds four `ENDM` occurrences in the master, two
in the slave, and none in EX, TPJ or VR. The inventory alone supplied no mapped external footer. A later
[conditional resource operation](#group20-footer-source) also uses the
startup literal as its source. The inventory, linked-range,
alias and comparator checks are `PASS` on C1.62 and C1.70 (`static`,
with `emulated` converter controls).
[Offline checker](../../scripts/check_group20_source.py)

<details>
<summary>Evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.group20-update-inventory",
  "label": "Verified update members, linked bounds and comparator marker",
  "anchor": "group20-source-replay",
  "runs": {
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"},
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"}
  },
  "scripts": ["scripts/check_group20_source.py", "scripts/analyze_frame_producer.py", "scripts/trace_card_format.py", "scripts/trace_card_wait.py", "scripts/trace_mipu_wait.py"],
  "conditions": "Full package and five decoded members on each build. C1.70 also has a byte comparison with the five previously extracted files. Compare linked ranges and execute both native EG converters after table initialization.",
  "limits": "Directory offsets locate members within the package. Physical placement in the EG master's address space remains open. Native alias conversion covers only the tested addresses and functions.",
  "nodes": [
    {"id": "claim.group20-corpus-c162", "label": "C1.62 package hash, package CRC and all five member CRCs pass. Master and slave hashes match the version comparison.", "anchor": "group20-source-corpus", "evidence": ["static"], "hypothesis": "supported", "builds": ["C1.62"]},
    {"id": "claim.group20-corpus-c170", "label": "The full C1.70 package passes SHA-256 and CRC checks. All five decoded members pass size, SHA-256 and CRC checks and match the earlier files byte for byte.", "anchor": "group20-source-corpus", "evidence": ["static"], "hypothesis": "supported", "builds": ["C1.70"]},
    {"id": "claim.group20-master-extent", "label": "The required master file offsets 0x3F2A0F0 (sample) and 0x3FDFFFC (footer) both exceed the complete verified member.", "anchor": "group20-source-map", "evidence": ["static"], "hypothesis": "supported"},
    {"id": "claim.group20-converters", "label": "Both native converters preserve group start, both sample addresses and all four footer addresses. At 0x14000000 their results are 0x14000000 and 0xC6100000.", "anchor": "group20-source-map", "evidence": ["static", "emulated"], "hypothesis": "supported"},
    {"id": "claim.group20-markers", "label": "Four master and two slave ENDM hits per build, none in EX/TPJ/VR. The inventory identifies the expected comparator operand through its startup copy.", "anchor": "group20-source-marker", "evidence": ["static"], "hypothesis": "supported"},
    {"id": "condition.group20-corpus", "label": "Audit each full container and its five decoded members with the pinned local decoder and the two public manifests.", "anchor": "group20-source-corpus"},
    {"id": "object.group20-expected-file", "label": "Master file offset of the comparator's expected ENDM literal", "anchor": "group20-source-map", "space": "file-offset", "addresses": {"C1.62": "0x23C7334", "C1.70": "0x23E01E8"}},
    {"id": "object.group20-expected-ram", "label": "Comparator's startup-copied expected marker in EG RAM", "anchor": "group20-source-map", "space": "runtime-ram", "addresses": {"C1.62": "0xC185E160", "C1.70": "0xC185E5D4"}},
    {"id": "object.group20-alias-init", "label": "Native alias-table initializer", "anchor": "group20-source-map", "space": "runtime-code", "addresses": {"C1.62": "0x103C7158", "C1.70": "0x103C7F88"}}
  ],
  "edges": [
    ["claim.group20-markers", "depends_on", "object.group20-expected-file"],
    ["claim.group20-markers", "depends_on", "object.group20-expected-ram"],
    ["claim.group20-converters", "depends_on", "object.group20-alias-init"],
    ["claim.group20-corpus-c162", "limited_by", "condition.group20-corpus"],
    ["claim.group20-corpus-c170", "limited_by", "condition.group20-corpus"]
  ]
}
```

</details>

<a id="group20-source-blocked"></a>

**Outcome for the external bytes.** For each build the footer and the
source halfword are both `BLOCKED`. The available project, checkout
and download locations supplied no separate flash or group image with a
verified mapping covering the target addresses. The actual footer and the
two source bytes remain unknown. The
previous [synthetic tags](#resource50-fill-controls) measured the
response to an explicit model copy. The earlier
[capture and admission controls](#recording-admission-outcome) remain
bounded by their own inputs and leave the effect of previous IIP
ownership open.

<details>
<summary>Evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.group20-source-provenance",
  "label": "Location of group 0x20's external footer and source halfword",
  "anchor": "group20-source-blocked",
  "runs": {
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "BLOCKED"},
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "BLOCKED"}
  },
  "scripts": ["scripts/check_group20_source.py", "scripts/analyze_frame_producer.py", "scripts/trace_card_format.py", "scripts/trace_card_wait.py", "scripts/trace_mipu_wait.py"],
  "conditions": "Require an attributable build-specific mapping from an available offline file to group 0x20 in the EG master's address space.",
  "limits": "No separately mapped group image was identified in the checked corpus. The actual four-byte footer and two-byte sample are unavailable. Synthetic tags, device completion and prior IIP ownership belong to separate controls.",
  "nodes": [
    {"id": "question.resource50-external-window", "label": "Which provenance-checked offline image maps group 0x20's footer and the source halfword for this build?", "anchor": "group20-source-blocked", "evidence": ["unverified"], "hypothesis": "open"},
    {"id": "question.group20-actual-footer", "label": "What four bytes are actually present in external EG storage at 0x13FFFFFC?", "anchor": "group20-source-blocked", "evidence": ["unverified"], "hypothesis": "open"},
    {"id": "question.group20-actual-sample", "label": "What two bytes are present at external EG addresses 0x13F4A0F0..0x13F4A0F1?", "anchor": "group20-source-blocked", "evidence": ["unverified"], "hypothesis": "open"},
    {"id": "condition.group20-mapping", "label": "Derive a build-specific EG-visible destination and length for a verified file span, then check coverage of all four footer bytes and both sample bytes.", "anchor": "group20-source-next"}
  ],
  "edges": [
    ["question.resource50-external-window", "depends_on", "claim.group20-corpus-c162"],
    ["question.resource50-external-window", "depends_on", "claim.group20-corpus-c170"],
    ["question.resource50-external-window", "depends_on", "claim.group20-master-extent"],
    ["question.resource50-external-window", "depends_on", "claim.group20-converters"],
    ["question.resource50-external-window", "depends_on", "claim.group20-markers"],
    ["question.resource50-external-window", "depends_on", "claim.resource50-request-ranges"],
    ["question.resource50-external-window", "depends_on", "question.group20-actual-footer"],
    ["question.resource50-external-window", "depends_on", "question.group20-actual-sample"],
    ["question.resource50-external-window", "depends_on", "question.eg-fragment-placement"],
    ["question.group20-actual-sample", "depends_on", "question.eg-fragment-placement"],
    ["question.group20-actual-footer", "depends_on", "question.eg-fragment-placement"],
    ["question.resource50-external-window", "limited_by", "condition.group20-mapping"],
    ["question.resource50-external-window", "limited_by", "condition.group20-corpus"]
  ]
}
```

</details>

## Evidence and limits

The MIPU0 registration and raw-event call have a continuous firmware
path across modeled message transfer. The shared image event object and
per-job IIP wake use distinct handles. After the modeled incoming-frame
boundary, the card graph and timer-driven AVC worker carry the selected
slot to the encoder even while its IIP job remains parked. Physical
frame completion, sample values, Card N-Log transfer and encoded bit
depth still require separate evidence.

<a id="group20-source-next"></a>
<a id="eg-fragment-replay"></a>

## Two EG-master header reads

Does the parser hand either fragment to a consumer that specifies an installation
destination? A positive result requires a source span, a destination address
space, a destination and a length for the same bytes. The local replay starts
just after directory matching, with the verified master entry selected. It
runs the original parser, byte transform, RAM copy and version formatter up to
the parser's return. The [checker](../../scripts/trace_eg_member_fragments.py)
uses the two complete packages and the [pinned master hashes](#inputs-and-method).

```sh
.venv/bin/python -B scripts/trace_eg_member_fragments.py C1.70 --package work/inputs/Z6_2_0170.bin --work-dir work
.venv/bin/python -B scripts/trace_eg_member_fragments.py C1.62 --package "Библиотека старых прошивок/Z6_2_0162.bin" --work-dir work
```

The modeled open file serves original **encoded** bytes from the verified
container. The model supplies one 0x200-byte work buffer, adequate member
capacity, cache call returns, a reference starting with an underscore, a
character table with class zero for NUL and the long version format. The file
read reports its actual byte count separately from its success status. All
native stores are checked against the stack, parser state, work buffer,
version scratch and catalog fields. Other members and the caller's file-open
and allocation sequence are outside this run.

<a id="eg-fragment-consumers"></a>

**Observed data flow.** On each build the directory places the master at
body offset `0x8E0D4`, or `0x8E0F4` from the start of the raw file.
The two stock seeks use the directory offset plus `0x30` and `0x44`.
The native transform uses body coordinates. The decoded master and its
linked base `0x10020000` provide an independent reference for both fragments.

| Source in the raw package (inclusive) | Span in decoded master | First consumers in this run |
| --- | --- | --- |
| `0x8E104..0x8E10B` | `+0x10..+0x17` | Read 8 bytes to work RAM. The native transform decodes the first 4 in place. The character filter reads the first decoded NUL and skips the four-byte comparison under the stated conditions. |
| `0x8E118..0x8E11F` | `+0x24..+0x2B` | Read 8 bytes to the same buffer. The native CPU copy moves all 8 to version scratch. The transform there yields `01.70.02` or `01.62.a0`. The catalog formatter consumes those bytes for a type-3 record. |

| EG-master landmark | C1.70 | C1.62 |
| --- | --- | --- |
| First fragment entry / file-read call | `0x1039E406 / 0x1039E43A` | `0x1039D6F2 / 0x1039D726` |
| Second seek / file-read call | `0x1039E4AE / 0x1039E4D2` | `0x1039D79A / 0x1039D7BE` |
| CPU copy / second transform call | `0x1039E4F6 / 0x1039E504` | `0x1039D7E2 / 0x1039D7F0` |
| RAM slot holding work-buffer pointer | `0xC1887C00` | `0xC1887780` |
| Version scratch / catalog base in EG RAM | `0xC25D88F4 / 0xC25D887C` | `0xC25D5C34 / 0xC25D5BBC` |
| Type-3 formatter call | `0x1039E608` | `0x1039D8F4` |

Static inspection locates the allocator result store into the buffer slot at
`0x1039CCB6` and `0x1039BFA2` respectively. The request size is `0x200` on
both builds. The pointer value in this replay belongs to the fixture. The
formatter copies ten bytes from scratch. Only eight came from the file read.
Two model sentinels follow the version, and the long-format branch terminates
the destination at index 9. The baseline returns status 1 and one catalog entry.

**Short-read controls.** Returning 7 bytes for the first read stops before
either transform. Returning 8 then 7 allows the first filter to run and stops
before the version copy. Both controls return `0xD` with zero catalog entries.
Baseline and both controls passed separately on each package.

<details>
<summary>Evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.eg-member-header-reads",
  "label": "Two EG-master header reads through the native parser",
  "anchor": "eg-fragment-replay",
  "runs": {
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"},
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"}
  },
  "scripts": ["scripts/trace_eg_member_fragments.py", "scripts/check_group20_source.py", "scripts/analyze_frame_producer.py"],
  "conditions": "Hash-verified full package, master-only directory entry, modeled file and work buffer, native transform and copy, NUL class zero and long version format.",
  "limits": "Isolated post-directory parser. The file offsets and linked master coordinates describe sources. The work-buffer pointer is supplied by the fixture.",
  "nodes": [
    {"id": "claim.eg-header-consumers", "label": "Two 8-byte raw reads at 0x8E104 and 0x8E118 reach the ID filter and type-3 version record in EG RAM.", "evidence": ["static", "emulated"], "hypothesis": "supported", "anchor": "eg-fragment-consumers"},
    {"id": "claim.eg-header-short-read", "label": "Returning seven bytes for either read gives status 0xD and zero catalog entries.", "evidence": ["emulated"], "hypothesis": "supported", "anchor": "eg-fragment-consumers"},
    {"id": "object.eg-header-parser", "label": "First EG-master fragment branch", "space": "runtime-code", "addresses": {"C1.70": "0x1039E406", "C1.62": "0x1039D6F2"}},
    {"id": "object.eg-header-version", "label": "RAM destination of the eight-byte CPU copy", "space": "runtime-ram", "addresses": {"C1.70": "0xC25D88F4", "C1.62": "0xC25D5C34"}}
  ],
  "edges": [
    ["claim.eg-header-consumers", "depends_on", "object.eg-header-parser"],
    ["claim.eg-header-consumers", "depends_on", "object.eg-header-version"],
    ["claim.eg-header-consumers", "depends_on", "claim.group20-corpus-c170"],
    ["claim.eg-header-consumers", "depends_on", "claim.group20-corpus-c162"]
  ]
}
```

</details>

<a id="eg-fragment-placement"></a>

**First missing link.** Both destinations observed by the parser are in EG RAM.
The second fragment reaches a CPU copy and the type-3 record. The two direct
call sites consume the parser's return status (C1.70 `0x1039E828 / 0x1039FA1C`,
C1.62 `0x1039DB14 / 0x1039ED08`). No operation in the traced window supplies
an installation destination for either fragment. An independent C1.70 type
selection path at `0x1039ED70..0x1039ED96` passes a component mask onward.
The mask alone cannot locate either fragment.

| External EG-master span | Linked source coverage of these two fragments | Installation coverage |
| --- | --- | --- |
| Sample `0x13F4A0F0..0x13F4A0F1` | Disjoint from both `0x10020010..0x10020017` and `0x10020024..0x1002002B` | `BLOCKED` on both builds. Both sample bytes remain unknown. |
| Footer `0x13FFFFFC..0x13FFFFFF` | Disjoint from the same two linked spans | `BLOCKED` on both builds. The external four bytes and the marker comparison remain unverified. |

These observations apply to the two selected fragments. The subsequent
in-memory catalog experiment follows the whole member in a separate
path. [In-memory EG master](#eg-ram-member-pair)

<details>
<summary>Evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.eg-fragment-placement",
  "label": "Installation mapping of the two measured header fragments",
  "anchor": "eg-fragment-placement",
  "runs": {
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "BLOCKED"},
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "BLOCKED"}
  },
  "scripts": ["scripts/trace_eg_member_fragments.py", "scripts/check_group20_source.py", "scripts/analyze_frame_producer.py"],
  "conditions": "Only the two master header reads and their consumers up to parser return. Compare their linked spans separately with both external target spans.",
  "limits": "No installation destination ties either read to group 0x20. A different fragment or a later consumer needs its own evidence.",
  "nodes": [
    {"id": "question.eg-fragment-placement", "label": "Which later consumer ties either of the two measured EG header reads to an installation destination?", "evidence": ["unverified"], "hypothesis": "open"}
  ],
  "edges": [
    ["question.eg-fragment-placement", "depends_on", "claim.eg-header-consumers"],
    ["question.eg-fragment-placement", "depends_on", "claim.eg-header-short-read"],
    ["question.eg-fragment-placement", "limited_by", "condition.group20-mapping"]
  ]
}
```

</details>

<a id="eg-fragment-next"></a>

<a id="eg-ram-member-pair"></a>

## In-memory EG-master member and its destination group

4 December 2026. Does the in-memory catalog store a RAM pointer derived
from the package base and directory offset? Moving the package should move
the selected pointer by the same amount while preserving the byte count
and the destination group. The two verified packages
have five members each. The master begins at raw file offset `0x8E0F4`
(body offset `0x8E0D4`). Each replay starts from a verified raw header,
an offline-decoded body and a normalized directory of five records. The
stock matcher selects their component bits. The prior header reads belong
to a separate file-parser run. [Replay script](../../scripts/trace_eg_ram_pair.py) · [Package and master hashes](#inputs-and-method) · [Header-parser controls](#eg-fragment-consumers)

```sh
.venv/bin/python -B scripts/trace_eg_ram_pair.py C1.70 --package work/inputs/Z6_2_0170.bin --work-dir work
.venv/bin/python -B scripts/trace_eg_ram_pair.py C1.62 --package "Библиотека старых прошивок/Z6_2_0162.bin" --work-dir work
```

**Source pair and negative control.** All four build/base combinations
passed on 4 December. With modeled raw package bases `0x82000000` and `0x86000000`, the catalog
mask is `0x1F` and the EG master occupies slot 4. The getter returns a
pointer to the member and a count excluding its two-byte CRC. Moving the
base by `0x04000000` changes the pointer by that amount in each build.
The entire selected span equals the verified decoded master without its CRC.
With only the master bit cleared in the matched mask (`0x1D`), slot 4
retains a zero pointer and zero length at both bases. The fixture models
the slave's alignment move and the CPU fill of the master source's tail
with `0xFF`. Full-boot scheduling, authentication and the timing of the
in-memory decode fall outside these windows.

| EG master | Source at the first / second base | Byte count excluding CRC | Producer instructions |
| --- | --- | --- | --- |
| C1.70 | `0x8208E0F4 / 0x8608E0F4` | `0x024F47B8` | `0x1039EB38..0x1039EB44` |
| C1.62 | `0x8208E0F4 / 0x8608E0F4` | `0x024D9138` | `0x1039DE24..0x1039DE30` |

<a id="eg-ram-group2"></a>

**Destination selected by the stock descriptor.** Resource 2 refers to group
2 in the startup tables. The alternate base is zero. The exporter places
the primary base `0x10020000` and capacity `0x02940000` in the update
context. The exporter entry is `0x103A6C64` on C1.70 and `0x103A5F38` on
C1.62. Its base slots are `0xC25D8220` and `0xC25D5560`, respectively.
The returned base identifies a destination in the EG master's CPU-visible
address space. The resulting half-open interval is `[0x10020000, 0x12960000)`. Both
the group `0x20` sample at `0x13F4A0F0..0x13F4A0F1` and its footer at
`0x13FFFFFC..0x13FFFFFF` fall beyond that interval.

<details>
<summary>Evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.eg-ram-member-pair",
  "label": "EG master in the RAM catalog and its group-2 descriptor",
  "anchor": "eg-ram-member-pair",
  "runs": {
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"},
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"}
  },
  "scripts": ["scripts/trace_eg_ram_pair.py", "scripts/trace_eg_member_fragments.py", "scripts/check_group20_source.py", "scripts/analyze_frame_producer.py"],
  "conditions": "Two modeled package bases, offline-decoded body, normalized five-member directory, native mask 0x1F, paired mask 0x1D, startup resource 2 and group 2 with alternate base zero.",
  "limits": "RAM moves and tail fill are modeled. The source and destination have distinct roles in the EG address space. Authentication, decode timing and full-boot scheduling lie outside this trace.",
  "nodes": [
    {"id": "claim.eg-ram-source-pair", "label": "Mask 0x1F places the master in slot 4. Relocation by 0x04000000 moves its pointer by the same amount and leaves its CRC-excluded count fixed.", "anchor": "eg-ram-member-pair", "evidence": ["static", "emulated"], "hypothesis": "supported"},
    {"id": "claim.eg-ram-absent-master", "label": "With only the master bit removed (0x1D), slot 4 retains a zero pointer and zero length at both bases.", "anchor": "eg-ram-member-pair", "evidence": ["emulated"], "hypothesis": "supported"},
    {"id": "claim.eg-ram-group2", "label": "Resource 2 exports group 2 with CPU-visible base 0x10020000 and capacity 0x02940000. The group 0x20 sample and footer lie beyond this range.", "anchor": "eg-ram-group2", "evidence": ["static", "emulated"], "hypothesis": "supported"},
    {"id": "object.eg-ram-pair-store", "label": "Instruction storing the EG-master member pointer in the indexed catalog", "space": "runtime-code", "addresses": {"C1.70": "0x1039EB3C", "C1.62": "0x1039DE28"}},
    {"id": "object.eg-ram-group2-base-slot", "label": "RAM slot receiving the CPU-visible base selected by the exporter", "space": "runtime-ram", "addresses": {"C1.70": "0xC25D8220", "C1.62": "0xC25D5560"}}
  ],
  "edges": [
    ["claim.eg-ram-source-pair", "depends_on", "object.eg-ram-pair-store"],
    ["claim.eg-ram-absent-master", "supports", "claim.eg-ram-source-pair"],
    ["claim.eg-ram-source-pair", "depends_on", "claim.group20-corpus-c170"],
    ["claim.eg-ram-source-pair", "depends_on", "claim.group20-corpus-c162"],
    ["claim.eg-ram-group2", "depends_on", "object.eg-ram-group2-base-slot"]
  ]
}
```

</details>

<a id="eg-ram-first-block"></a>

**Conditional block preparation.** In a separate type-3 dispatch window,
the native getter (`0x1039F608` on C1.70, `0x1039E8F4` on C1.62) returns
the published pair. The setup saves the member pointer and copies a nine-word
list. The callback getter and registrar publish Thumb pointer `0xC2B90D37`
in EG RAM slot `0xC1809458`. A later worker window loads that same pointer.
The startup scatter record at master file offset `0x14010` places the
callback code in RAM on both builds. Platform notifications, scheduling
delays and device initialization lie outside these windows.

After loading the selected base, the control window stops at `0xC2B90E06`
before the first preparation operation, with sector index 1 in R0. A separate
window assumes that preparation succeeded and enters the success path. The
first prepared data block starts at member offset `0x20000`. The replay
compares its full `0x20000` source bytes with the decoded master. At the
call site `0xC2B90CA6`, before the operation executes, both builds agree.

| Register | Meaning | Value |
| --- | --- | --- |
| R0 | EG-visible block destination | `0x10040000` |
| R1 | Member source plus block offset | `0x820AE0F4` or `0x860AE0F4` |
| R2 | Byte count | `0x20000` |

The prepared source occupies raw-file coordinates `[0xAE0F4, 0xCE0F4)`
in the decoded body plus its 32-byte header. The CPU-visible destination
would span `[0x10040000, 0x10060000)`. The zero-offset block appears later
in the static code at `0xC2B90CF8..0xC2B90D08`. Both windows stop before
their device operations. The copied list and callback point to separate
inputs and code. R0 supplies the destination at the measured call.

<details>
<summary>Evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.eg-ram-block-preparation",
  "label": "Sector index and conditional first block call arguments",
  "anchor": "eg-ram-first-block",
  "runs": {
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"},
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"}
  },
  "scripts": ["scripts/trace_eg_ram_pair.py", "scripts/trace_eg_member_fragments.py", "scripts/check_group20_source.py", "scripts/analyze_frame_producer.py"],
  "conditions": "The control window stops at sector index selection. A separate data-block window assumes the preceding control operation succeeded and stops at the helper call.",
  "limits": "Sector preparation and block arguments describe the model. The zero-offset block appears later in static code. Media operations and completion fall outside both windows.",
  "nodes": [
    {"id": "claim.eg-ram-worker-callback", "label": "The setup publishes callback 0xC2B90D37 in RAM slot 0xC1809458. A separate worker window reloads it.", "anchor": "eg-ram-first-block", "evidence": ["emulated"], "hypothesis": "supported"},
    {"id": "claim.eg-ram-control-sector", "label": "The control path reaches its first sector operation with index 1 for the descriptor-selected base.", "anchor": "eg-ram-first-block", "evidence": ["static", "emulated"], "hypothesis": "supported"},
    {"id": "claim.eg-ram-first-block", "label": "The conditional first data-block call has destination 0x10040000, source member + 0x20000 and byte count 0x20000.", "anchor": "eg-ram-first-block", "evidence": ["static", "emulated"], "hypothesis": "supported"},
    {"id": "condition.eg-ram-block-entry", "label": "Independent callback windows stop before their respective sector or data operation. Entry to the data-block path assumes prior control success."}
  ],
  "edges": [
    ["claim.eg-ram-control-sector", "depends_on", "claim.eg-ram-worker-callback"],
    ["claim.eg-ram-control-sector", "depends_on", "claim.eg-ram-group2"],
    ["claim.eg-ram-first-block", "depends_on", "claim.eg-ram-group2"],
    ["claim.eg-ram-first-block", "depends_on", "claim.eg-ram-source-pair"],
    ["claim.eg-ram-first-block", "limited_by", "condition.eg-ram-block-entry"]
  ]
}
```

</details>

<a id="eg-ram-physical-placement"></a>

**Physical placement and group 0x20.** `BLOCKED` on C1.70 and C1.62. The
selected CPU-visible group and prepared block do not identify a physical
medium, bank or installed contents. The verified EG-master group does not
cover the external sample or footer. A build-specific source for those
six bytes remains open. The [tagged source replay](#resource50-fill-controls)
and [fourth-frame admission](#recording-admission-outcome) retain their
own experimental conditions.

<details>
<summary>Evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.eg-ram-physical-placement",
  "label": "Physical placement of EG-master data and coverage of group 0x20",
  "anchor": "eg-ram-physical-placement",
  "runs": {
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "BLOCKED"},
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "BLOCKED"}
  },
  "scripts": ["scripts/trace_eg_ram_pair.py", "scripts/trace_eg_member_fragments.py", "scripts/check_group20_source.py", "scripts/analyze_frame_producer.py"],
  "conditions": "Require an attributable physical mapping or a verified file span with an explicit destination covering the external EG addresses.",
  "limits": "Group 2 ends at 0x12960000. The medium, bank, installed bytes, and source span for the external footer and halfword remain open.",
  "nodes": [
    {"id": "question.eg-member-physical-placement", "label": "Which physical region backs group 2, and which verified file span supplies the separate group 0x20 sample and footer?", "evidence": ["unverified"], "hypothesis": "open"},
    {"id": "condition.eg-ram-source-map", "label": "Trace a stock group 0x20 lookup to the first caller that associates a verified file span with an EG-visible destination and length.", "anchor": "eg-ram-next"}
  ],
  "edges": [
    ["question.eg-member-physical-placement", "depends_on", "claim.eg-ram-source-pair"],
    ["question.eg-member-physical-placement", "depends_on", "claim.eg-ram-absent-master"],
    ["question.eg-member-physical-placement", "depends_on", "claim.eg-ram-worker-callback"],
    ["question.eg-member-physical-placement", "depends_on", "claim.eg-ram-group2"],
    ["question.eg-member-physical-placement", "depends_on", "claim.eg-ram-control-sector"],
    ["question.eg-member-physical-placement", "depends_on", "claim.eg-ram-first-block"],
    ["question.eg-member-physical-placement", "depends_on", "question.eg-fragment-placement"],
    ["question.eg-member-physical-placement", "depends_on", "question.resource50-external-window"],
    ["question.eg-member-physical-placement", "depends_on", "question.group20-actual-footer"],
    ["question.eg-member-physical-placement", "depends_on", "question.group20-actual-sample"],
    ["question.eg-member-physical-placement", "limited_by", "condition.eg-ram-source-map"]
  ]
}
```

</details>

<a id="eg-ram-next"></a>
<a id="group20-update-routes"></a>

## Update members and the source of group 0x20

4 December 2026. Can a verified span of an incoming package supply the
two sample bytes at `0x13F4A0F0..0x13F4A0F1` or the four footer bytes at
`0x13FFFFFC..0x13FFFFFF`? The checker verifies each full package and
all five decoded members against the release metadata and CRCs. It follows
the catalog and the resource worker in separate offline windows.
[Checker](../../scripts/trace_group20_update_routes.py) · [Package and master hashes](#inputs-and-method)

```sh
.venv/bin/python -B scripts/trace_group20_update_routes.py C1.70 --package work/inputs/Z6_2_0170.bin --work-dir work
.venv/bin/python -B scripts/trace_group20_update_routes.py C1.62 --package "Библиотека старых прошивок/Z6_2_0162.bin" --work-dir work
```

**Package dispatch — PASS on both builds.** With package base
`0x82000000`, the native matcher and pair producer use the normalized
five-member directory. With mask `0x1F`, the native catalog builder and
packer emit types `4, 9, 2, 17, 3` in order. The harness selects each
slot in a separate dispatch window. It skips version-string formatting
and the scheduler delay. At each first
consumer, the source and length match the verified decoded file span.
The count excludes the two-byte CRC except for the slave, whose RAM
copy is aligned to eight bytes and includes the CRC. The first-consumer
PCs below are in the executing EG master. The last column also records
the scope of the downstream static inspection.

| Slot, member, type | C1.62 first consumer | C1.70 first consumer | Destination evidence |
| --- | --- | --- | --- |
| 0, VR, 4 | `0x1039E3D0` | `0x1039F0E4` | The worker copies source chunks of up to `0x106` bytes to a message buffer. Its final storage address remains open. |
| 1, TPJ, 9 | `0x1039E2D6` | `0x1039EFEA` | A worker passes source chunks to transport. The cursor identifies positions in the transfer. |
| 2, EX, 2 | `0x1039E300` | `0x1039F014` | The receiver method gets the source pair. The C1.62 implementation passes a chunk index and source pointer onward. |
| 3, EG slave, 17 | `0x103AE8F2` | `0x103AF61E` | The master sends the pair to its peer. The slave code uses `[0x10020000, 0x10C20000)` in its own CPU space. Its physical mapping remains open. |
| 4, EG master, 3 | `0x1039E202` | `0x1039EF16` | The [group-2 descriptor](#eg-ram-group2) covers `[0x10020000, 0x12960000)` in the master CPU space. Group `0x20` lies beyond it. |

For VR, the copy into message RAM is at `0x103ABB00..0x103ABB0A`
(C1.62) or `0x103AC82C..0x103AC836` (C1.70). TPJ enters the payload-copy
helper at `0x103DD184` or `0x103DE05C`, respectively. EX dispatches through the method at `0x103A1518`
(C1.62) or `0x103A222C` (C1.70). On C1.62 the instructions at
`0x102069BC..0x102069C4` derive the source pointer from the chunk index.
In each slave, the peer handler loads the pair at `0x1012FB48` and
the local setup stores the base at `0x1012FBBC`. The relocated block
loop at `0xC1910896..0xC19108EA` explains the slave interval. These
are static landmarks in the independently verified slave members.
[Per-build master and slave hashes](../../work/analysis/version_comparison.json)

<a id="group20-resource-write"></a>

**Resource worker — PASS on both builds.** In each linked master the scan found
15 direct Thumb `BL` or `B.W` references to the group lookup. Each
takes the ID from resource row `+0x14`. Indirect calls fall outside
this census. Of
33 stock groups and 81 resource rows, two groups overlap the target
interval. Both have base `0x13E80000`, alternate base zero and extent
`0x180000`. Resource `0x4F` selects group `0x1F`. Its current length
`0x248000` exceeds that group's `0x180000` limit, so the common worker
returns zero. Resource `0x50` selects group `0x20` and passes with
length `0x168000`. The previously measured loader reads from this group
into RAM. A separate stock service handler can select the resource worker
with ID `0x50`. The replay starts inside that worker with the current
backing and length. [Earlier group-to-RAM reads](#resource50-fill-command)

| Worker boundary, both EG masters | C1.62 PC | C1.70 PC | Observed operands |
| --- | --- | --- | --- |
| Load current backing and length | `0x103C17FE` | `0x103C259A` | Resource row `+8` and `+0xC` |
| Resource length guard | `0x103C1082` | `0x103C1E1E` | Reject `0x4F`, admit `0x50` with these lengths |
| First preparation call | `0x102A8D78` | `0x102A912C` | Group base `0x13E80000`, 12 sectors of `0x20000` bytes |
| Data call on the preparation-success path | `0x102A8D86` | `0x102A913A` | Model RAM `0xC7F00000` to master-visible `0x13E80000`, `0x168000` bytes |
| Footer call on the data-success path | `0x102A8E28` | `0x102A91DC` | Initialized master RAM to master-visible `0x13FFFFFC`, 4 bytes |

The [isolated allocation](#resource50-replay) supplies the backing in this
fixture. The data arguments cover `[0x13E80000, 0x13FE8000)`. Thus the
two sample bytes would come from backing `0xC7FCA0F0..0xC7FCA0F1`.
The footer lies outside this payload. The checker skips the platform
critical-section entry and stops before each backend call. For the data window the model supplies a successful
preparation return. A zero data return leads back to the preparation call
for a retry. Restoring the same register state and supplying a successful
data return reaches the footer call. All three are argument observations.

<a id="group20-footer-source"></a>

**Source of the conditional footer.** The data-success branch uses the
group's footer flag and passes the four initialized bytes `ENDM` from the
*executing master* to a separate footer operation. This is the same literal
previously found at the loader's [marker comparison](#group20-source-marker).
The decoded file coordinates below include the 32-byte container header
and master member start `0x8E0F4`. They locate the literal in a verified
release image. The worker takes its operand from the startup copy in RAM.

| Build | Decoded file coordinates (inclusive) | Offset in master | Linked master ROM | Startup RAM | Conditional destination |
| --- | --- | --- | --- | --- | --- |
| C1.62 | `0x2455428..0x245542B` | `0x23C7334` | `0x123E7334` | `0xC185E160` | `0x13FFFFFC..0x13FFFFFF` |
| C1.70 | `0x246E2DC..0x246E2DF` | `0x23E01E8` | `0x124001E8` | `0xC185E5D4` | `0x13FFFFFC..0x13FFFFFF` |

<details>
<summary>Evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.group20-update-routes",
  "label": "Five update member consumers and the conditional group 0x20 data and footer calls",
  "anchor": "group20-update-routes",
  "runs": {
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"},
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"}
  },
  "scripts": ["scripts/trace_group20_update_routes.py", "scripts/trace_eg_ram_pair.py", "scripts/trace_resource50_fill.py", "scripts/check_group20_source.py", "scripts/trace_eg_member_fragments.py", "scripts/trace_resource50.py", "scripts/fw_inspect.py", "scripts/analyze_frame_producer.py", "scripts/trace_card_avc.py", "scripts/trace_card_wait.py", "scripts/trace_mipu_registration.py", "scripts/trace_mipu_wait.py"],
  "conditions": "Both verified full packages, normalized catalog, native type list with caller-selected slot, stock resource and group rows. Resource 0x50 has the backing from the isolated allocator. Formatting and delay are elided. Model preparation success and compare failure/success data returns before the backend calls.",
  "limits": "The first five consumers establish source pairs. The device operations, transfer completion and physical storage are outside the replay. The marker is part of the executing master.",
  "nodes": [
    {"id": "claim.group20-package-consumers", "label": "The five verified spans reach their own type consumers. The master uses group 2. Peripheral receipts and the slave CPU interval leave the master group 0x20 destination unassigned.", "anchor": "group20-update-routes", "evidence": ["static", "emulated"], "hypothesis": "supported"},
    {"id": "claim.group20-overlap-control", "label": "Two distinct groups share 0x13E80000. The stock 0x4F length exceeds its group 0x1F limit, while 0x50 meets the group 0x20 limit.", "anchor": "group20-resource-write", "evidence": ["static", "emulated"], "hypothesis": "supported"},
    {"id": "claim.group20-data-source", "label": "The conditional data call covers the sample at 0x13F4A0F0 using backing + 0xCA0F0. Its 0x168000-byte span ends before the footer.", "anchor": "group20-resource-write", "evidence": ["static", "emulated"], "hypothesis": "supported"},
    {"id": "claim.group20-footer-operand", "label": "After assumed data success, the worker targets 0x13FFFFFC with four ENDM bytes from the executing master’s startup RAM.", "anchor": "group20-footer-source", "evidence": ["static", "emulated"], "hypothesis": "supported"},
    {"id": "condition.group20-success-windows", "label": "Preparation success exposes the data call. A failed data return leads to a retry. A successful return reaches the footer call. The replay stops before each operation.", "anchor": "group20-resource-write"},
    {"id": "object.group20-data-call", "label": "Instruction where the worker has the data arguments", "anchor": "group20-resource-write", "space": "runtime-code", "addresses": {"C1.62": "0x102A8D86", "C1.70": "0x102A913A"}},
    {"id": "object.group20-footer-call", "label": "Call site with the source, destination and four-byte footer length", "anchor": "group20-footer-source", "space": "runtime-code", "addresses": {"C1.62": "0x102A8E28", "C1.70": "0x102A91DC"}}
  ],
  "edges": [
    ["claim.group20-package-consumers", "depends_on", "claim.eg-ram-source-pair"],
    ["claim.group20-package-consumers", "depends_on", "claim.eg-ram-group2"],
    ["claim.group20-data-source", "depends_on", "claim.group20-overlap-control"],
    ["claim.group20-data-source", "depends_on", "object.group20-data-call"],
    ["claim.group20-data-source", "depends_on", "claim.resource50-first-write"],
    ["claim.group20-data-source", "limited_by", "condition.group20-success-windows"],
    ["claim.group20-footer-operand", "depends_on", "object.group20-footer-call"],
    ["claim.group20-footer-operand", "depends_on", "claim.group20-markers"],
    ["claim.group20-footer-operand", "limited_by", "condition.group20-success-windows"]
  ]
}
```

</details>

<a id="group20-backing-origin"></a>

**Incoming file span and installed footer — BLOCKED on both builds.**
The package dispatch windows end at their five consumers. The resource
worker starts with an existing backing pointer. The latest trace identifies
no write from a verified incoming file span into the two source bytes
in backing RAM. The startup literal identifies the intended footer operand.
Successful installation, the physical medium and the actual external sample
and footer still require independent evidence.

<details>
<summary>Evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.group20-incoming-source",
  "label": "Source of the sample in backing RAM and contents of the installed external footer",
  "anchor": "group20-backing-origin",
  "runs": {
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "BLOCKED"},
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "BLOCKED"}
  },
  "scripts": ["scripts/trace_group20_update_routes.py", "scripts/trace_eg_ram_pair.py", "scripts/trace_resource50_fill.py", "scripts/check_group20_source.py", "scripts/trace_eg_member_fragments.py", "scripts/trace_resource50.py", "scripts/fw_inspect.py", "scripts/analyze_frame_producer.py", "scripts/trace_card_avc.py", "scripts/trace_card_wait.py", "scripts/trace_mipu_registration.py", "scripts/trace_mipu_wait.py"],
  "conditions": "Require attributable bytes in the resource backing from an incoming file and independent evidence of the actual installed footer.",
  "limits": "The measured resource input already exists in RAM. The footer operand is attributable to the running master. Its installation and the physical sample remain unknown.",
  "nodes": [
    {"id": "question.group20-backing-origin", "label": "Which incoming file span supplies the sample in resource 0x50 backing, and what footer was actually installed?", "evidence": ["unverified"], "hypothesis": "open"},
    {"id": "condition.group20-backing-producer", "label": "Watch the first producer of the two backing bytes before the resource worker and identify its source.", "anchor": "group20-backing-next"}
  ],
  "edges": [
    ["question.group20-backing-origin", "depends_on", "claim.group20-package-consumers"],
    ["question.group20-backing-origin", "depends_on", "claim.group20-overlap-control"],
    ["question.group20-backing-origin", "depends_on", "claim.group20-data-source"],
    ["question.group20-backing-origin", "depends_on", "claim.group20-footer-operand"],
    ["question.group20-backing-origin", "depends_on", "question.group20-actual-footer"],
    ["question.group20-backing-origin", "depends_on", "question.group20-actual-sample"],
    ["question.group20-backing-origin", "depends_on", "question.resource50-external-window"],
    ["question.group20-backing-origin", "depends_on", "question.eg-member-physical-placement"],
    ["question.group20-backing-origin", "limited_by", "condition.group20-success-windows"],
    ["question.group20-backing-origin", "limited_by", "condition.group20-backing-producer"]
  ]
}
```

</details>

<a id="group20-backing-next"></a>

## Next step

Watch the two bytes at resource `0x50` backing + `0xCA0F0` before the
worker takes that backing as its source. Follow the first producer of
those bytes to its source span. Record whether it comes from an identified
package member, from the existing group contents, or from an external
input whose bytes are unavailable.
