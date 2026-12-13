# Stock video backing-descriptor pool

<a id="pool-origin"></a>

**C1.62 PASS, C1.70 PASS** for the pool registration, ordinary descriptor
assignment, counted-notice gate, and return controls. On the tested
`frame+0x68` route, `pool+0x10` is the rotation of registered backing-slot
descriptors available to the refill, not a list of completed images. The
initializer puts four descriptors there before there is an image. The
[previous refill control](frame-event-contract.md#frame-ready-refill)
supplied the list member; this replay gets it from original Nikon code.

## Inputs and prediction

Base `d6f2616`. Original little-endian ARM EG code, loaded read-only and
executable at `0x10020000`. Code sites below are runtime addresses; subtract
that load base for master file offsets. The pool and manager addresses are
runtime RAM, not file offsets. Python 3.9.6 and Unicorn 2.1.4 on arm64 macOS.
[Stock extraction provenance](mipu-avc-frame-identity.md#inputs-and-method).

| Build | Verified input | EG master SHA-256 |
| --- | --- | --- |
| C1.62 | Retail `Z6_2_0162.bin`, SHA-256 `cb0bef25b66a1cdc8a055897240d292fb4865ca432bac991aa3d777d7a6d0328`; extract and verify `eg1850_mas_0162a` in memory. | `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` |
| C1.70 | Extracted `eg1850_mas_01700` master. | `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` |

A list of completed frames should not gain members from backing registration
without an image producer or notification. A rotation of slot descriptors
should gain members at initialization, serve assignment without pixel RAM,
and respond to a stock return command as a list operation. A non-final
notice should not issue the command. A final notice with an empty return list
should issue the command without adding a member.

<a id="pool-registration"></a>

## Initialization and assignment

The stock startup call first constructs the lists (two lanes, 24 reusable
list nodes per list). The ordinary mode-0 initializer registers an indexed
backing region with manager `0x10`, then indexes it four times. For each
ordinal it allocates a 56-byte (`0x38`) descriptor and an eight-byte
backing pair. It fills `desc+4` with the pair pointer, `desc+8` with the
slot ordinal, `desc+0x0C` with the raw backing base, and clears
`desc+0x10/+0x14`. The shape constructor computes the rounded
`desc+0x34` key. The 12-byte list node, whose payload word at `+8` holds
the descriptor pointer, is not the descriptor or the backing pair.
The guest's append increments `pool+0x18` from zero to four through
four observed word stores. The run exercises the actual manager registration
and slot calculation; both builds calculate a span of `0x188DC00` per slot
in this fixture. The input base is aligned, so raw and rounded keys agree.

| Runtime landmark | C1.62 | C1.70 |
| --- | --- | --- |
| Primary pool instance (RAM) | `0xC269CE24` | `0xC269FAE4` |
| Startup call that constructs the list headers | `0x102393BC` | `0x1023947C` |
| Mode-0 backing setup / registrar | `0x10306502` / `0x10299EC8` | `0x10306D3A` / `0x1029A0F4` |
| Pool initializer / indexed descriptor constructor | `0x102CC920` / `0x10306644` | `0x102CCCD4` / `0x10306E7C` |
| Initial append call / actual list-counter store | `0x102CC970` / `0x1034B078` | `0x102CCD24` / `0x1034BF9C` |
| Frame setup loads the same pool instance | `0x1023B9A4` | `0x1023BA64` |
| Refill / append to `+0x50` / pop `+0x50` | `0x102CE02A` / `0x102CE062` / `0x102CE12A` | `0x102CE3DE` / `0x102CE416` / `0x102CE4DE` |
| Assignment to `frame+0x68` / read `desc+0x34` | `0x1023B9C0` / `0x1023B9D2` | `0x1023BA80` / `0x1023BA92` |
| Keyed reservation call / append to `+0x30` | `0x1023B9E2` / `0x102CDEC0` | `0x1023BAA2` / `0x102CE274` |
| Companion pop call under `frame+0x2C` | `0x1023BA1C` | `0x1023BADC` |
| Load from `frame+0x68` / copy 56 bytes of descriptor metadata | `0x1023C068` / `0x1023C074` | `0x1023C128` / `0x1023C134` |

The getter reaches refill exactly once. It rotates the source head to the
source tail, appends that descriptor to `+0x50` and both lane lists, and
inserts the helper result into `+0x70`. Before the ready pop, the counts
for `+0x10/+0x30/+0x50/+0x70` are `4/0/1/1` and both lane counts are 1.
The ready pop supplies the first descriptor to `frame+0x68`. The tested
`frame+0x2C=1` branch takes its companion and consumes both lane entries;
all three transient counts are zero when the setup window ends. A separate
original copy window then copies the same descriptor's 56 bytes to the
output record at `+0x4F8`, not the frame backing bytes.

With `frame+0x40=1` the setup also finds the rounded key against the raw
base in this same pool and moves its member from `+0x10` to `+0x30`.
The refill looks at `+0x10`, not `+0x30`. Both ready and companion lists
are empty at the end of the tested setup, so this reserved member is no
longer available to that normal refill. After the first notice the frame
still stores the same pointer, and the member is still absent from the source
and present in the reservation list. Without reservation it is still in the
source; this does not establish a second issuance to a live consumer. The
test makes no second request or comparison between exposures. The observed
gate is list membership, not a demonstrated universal exclusion protocol.

<a id="pool-return"></a>

## Counted command and ordinary return

In the tested receiver, phase byte `+6` must be 3. The receiver increments
its `+0xAC` count and compares it with the expectation at `+0xA8`. The
first of two model-delivered notices returns normally with phase 3 and
count 1/2, without invoking the pool command. The second crosses the
original equality gate and calls the return command. The command consumes
`+0x30` and **prepends** each member to `+0x10`; it neither frees the 56-byte
descriptor and backing pair nor allocates a new backing region. The command
is also reachable with `+0x30` empty. This is a native threshold wait across
calls, not an observed RTOS sleep or a per-image hardware acknowledgement.

| Runtime landmark | C1.62 | C1.70 |
| --- | --- | --- |
| Receiver / call when the notice count equals the expectation | `0x1031B89A` / `0x1031B8BE` | `0x1031C20E` / `0x1031C232` |
| Status adapter / guarded pool return command | `0x102350E6` / `0x1023C0B2` | `0x102351A6` / `0x1023C172` |
| Drain-return routine / prepend call / count store | `0x102CDD88` / `0x102CDDA6` / `0x1034B046` | `0x102CE13C` / `0x102CE15A` / `0x1034BF6A` |

The receiver takes no descriptor argument and clears the expected and
observed counts when equal. The trace stops after its return command,
before the receiver's next dispatch. Separately, a static predecessor loads
the receiver pointer and submits a zero-payload software dispatch when the
expectation is nonzero (C1.62 `0x1031E0D4`, C1.70 `0x1031EA48`).
This is a stock path to issue the command, not the physical producer of
an identified descriptor or evidence a particular exposure was consumed.

| Control, by stock slot ordinal (not image identity) | After setup | After first notice | After last notice |
| --- | --- | --- | --- |
| Reserve branch: `frame+0x40=1` | `3/1/0/0`; source order 1,2,3 | Same counts and order; command not reached | `4/0/0/0`; same descriptor prepended, order 0,1,2,3 |
| No reservation: `frame+0x40/+0x20=0` | `4/0/0/0`; source order 1,2,3,0 | Same counts and order; command not reached | `4/0/0/0`; empty return list, no prepend; order unchanged |

<a id="pool-pixel-boundary"></a>

## First missing transition and scope

None of these operations reads the unmapped backing region or demonstrates
a write to it. In this experiment, `+0x14` is still zero before and after the
notices. The exact missing link is between **this initialized 56-byte
descriptor and backing address**, and a native request/completion that
carries that address through the pixel writer and associates it with an
exposure. A command with no object argument cannot supply that link.

The [subsequent frontend run](frontend-surface-request.md) resolves the
address-programming part: output 2 receives all four registered bases and
is enabled before assignment. Its no-launch control still obtains the same
descriptor and a positive expected count. The first unobserved operation
is now a device write to the selected slot; a matching completion and an
identified exposure remain open. The two cards are separate replays.

There is a separate movie path for a 104-byte (`0x68`) descriptor, put
at context `+0x440`. Its IIP call tests `desc+0x14==0`, supplies
`desc+0x18` as a job output, waits for mask `0x20`, then sets
`desc+0x14=1` (C1.62 wait/store `0x102C70E2/0x102C70F8`, C1.70
`0x102C7496/0x102C74AC`). These are static landmarks for a different
object, not the readiness condition of the primary pool. In particular,
that caller does not branch on the timed wait's return before its store.
[Separate movie geometry and IIP path](../RESEARCH.md#who-supplies-the-4k-frame-planes)
· [Prior isolated IIP and AVC object controls](frame-event-contract.md#frame-avc-wake).

The offline replay supplies a zeroed ordinary-mode context, an eligible
backing manager's catalog and address range, host heap storage, uncontended
locks and the frame flags; it invokes the counted receiver with phase 3 and
expected count 2. A later hook audit of this path on both builds corrected
the initial stub description: the guest enters its own 20-byte clear
helper five times in the reservation run and its 56-byte metadata copy once.
Actual firmware creates the backing registry entry, descriptor fields and
list nodes, selects the frame descriptor, copies its metadata, checks the
notice count and returns the registered member. No host code writes a list
member, supplies a successful notice result or simulates pixel writes.
Full boot, producer identity, exposure, native DMA/encoder reads and MOV
are not tested. No hardware run is assigned. Keep the earlier
`question.frame-source-publication` open where it asks for an *identified
exposure*: only the descriptor-origin part is now resolved.

## Replay

```sh
py=work/.venv/bin/python
"$py" -B scripts/check_pool_origin.py C1.62 'Библиотека старых прошивок/Z6_2_0162.bin'
"$py" -B scripts/check_pool_origin.py C1.70 work/analysis/Z6_2_0170/eg1850_mas_01700.bin
```

[Runner and assertions](../../scripts/check_pool_origin.py). The JSON reports
the guest append, pop and counter-store sites separately from the model's
RAM addresses. The ordinal labels are firmware slot indices, not image
generations. The next discriminator is a traced native pixel request and
completion for one of the recorded backing bases; follow the completion
into its actual consumer rather than reissuing a descriptor.

<details>
<summary>Evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.pool-origin",
  "label": "Stock video backing-descriptor registration and counted return",
  "anchor": "pool-origin",
  "runs": {
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"},
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"}
  },
  "scripts": ["scripts/check_pool_origin.py", "scripts/analyze_frame_producer.py", "scripts/check_event_contract.py", "scripts/check_frontend_handoff.py", "scripts/trace_card_wait.py", "scripts/trace_mipu_wait.py"],
  "conditions": "Original mode-0 initializer, four registered slots, preceding empty lists, same selected pool, setup with or without reservation, two callback entries under phase 3.",
  "limits": "Modeled heap, backing region and notice entry; no pixels, actual producer-to-notice continuity, repeated issue, timing or hardware samples.",
  "nodes": [
    {"id": "object.primary-video-pool", "label": "Pool instance selected by the tested frame+0x68 path", "space": "runtime-ram", "addresses": {"C1.62": "0xC269CE24", "C1.70": "0xC269FAE4"}, "anchor": "pool-registration"},
    {"id": "object.video-pool-source-init", "label": "Native initial insertion into pool+0x10", "space": "runtime-code", "addresses": {"C1.62": "0x102CC970", "C1.70": "0x102CCD24"}, "anchor": "pool-registration"},
    {"id": "claim.video-pool-backing-rotation", "label": "The tested source-list initializer publishes registered backing-slot descriptors, independently of pixel completion.", "anchor": "pool-registration", "evidence": ["static", "emulated"], "hypothesis": "supported"},
    {"id": "claim.video-pool-reservation", "label": "The tested flag-gated setup moves the keyed descriptor out of refill rotation into pool+0x30; no reservation preserves rotation.", "anchor": "pool-registration", "evidence": ["static", "emulated"], "hypothesis": "supported"},
    {"id": "claim.video-pool-counted-return", "label": "The original receiver delays the return until its count reaches the expectation; the return restores reserved members and does not add one when empty.", "anchor": "pool-return", "evidence": ["static", "emulated"], "hypothesis": "supported"},
    {"id": "claim.video-pool-source-implies-complete-image", "label": "Membership in the tested pool+0x10 proves pixel completion.", "anchor": "pool-pixel-boundary", "evidence": ["static", "emulated"], "hypothesis": "refuted"},
    {"id": "question.video-pool-pixel-witness", "label": "Which device write and completion for the programmed backing address identify an actual exposure for this descriptor?", "anchor": "pool-pixel-boundary", "evidence": ["unverified"], "hypothesis": "open"}
  ],
  "edges": [
    ["claim.video-pool-backing-rotation", "depends_on", "object.primary-video-pool"],
    ["claim.video-pool-backing-rotation", "depends_on", "object.video-pool-source-init"],
    ["claim.video-pool-reservation", "depends_on", "claim.local-prepared-refill"],
    ["claim.video-pool-counted-return", "depends_on", "claim.video-pool-reservation"],
    ["question.video-pool-pixel-witness", "depends_on", "question.frame-source-publication"],
    ["question.video-pool-pixel-witness", "depends_on", "claim.video-pool-backing-rotation"],
    ["question.video-pool-pixel-witness", "depends_on", "question.frontend-slot-dma"]
  ]
}
```

</details>
