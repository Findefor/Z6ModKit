# Prepared list and AVC timer service on Nikon Z6 II

<a id="frame-event-contract"></a>

The prepared-list getter can refill its own list. This does not identify a
hardware completion that publishes a frame to that list. Separately, the AVC
timer wakes both workers and receives the same service acknowledgement even
without a new AVC input packet. **C1.62 PASS, C1.70 PASS** for the controls
below; joining a native frontend completion to the source descriptor remains
**BLOCKED** on both builds.

## Inputs and prediction

Base `98b50d0`. Use the original little-endian ARM EG masters at load base
`0x10020000`. Instruction addresses below are runtime addresses; subtract the
load base for file offsets. Replayed on arm64 macOS using Python 3.9.6,
Capstone 5.0.7 and Unicorn 2.1.4.
[Extraction provenance](mipu-avc-frame-identity.md#inputs-and-method) ·
[Module records](../../work/analysis/version_comparison.json)

| Build | Verified input to the runner | Verified EG master SHA-256 |
| --- | --- | --- |
| C1.62 | Stock package `Z6_2_0162.bin`, SHA-256 `cb0bef25b66a1cdc8a055897240d292fb4865ca432bac991aa3d777d7a6d0328`; extract and verify `eg1850_mas_0162a` in memory. | `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` |
| C1.70 | Extracted `eg1850_mas_01700` master. | `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` |

A getter that only consumes an externally prepared head cannot produce an
entry when that list starts empty. A local refill predicts a write to that
list when its separate source list holds a descriptor, but no such write
with an empty source. If an AVC tick or its acknowledgement identifies a
new frame, identical notifications without an input packet should not give
the same acknowledgement. A service wake predicts the same handshake but
no new ring record.

<a id="frame-ready-refill"></a>

## Prepared list: native consumer-side refill

In the selector-0 branch, `pool+0x50` is the ready-list header, not a
descriptor: its first word is the head node, `+0x54` is the tail and
`+0x58` the count. The getter locks `pool+4`, tests the ready-list count
and, if empty, calls a helper. The helper takes a descriptor from the
separate `pool+0x10` list, restores the source membership in the one-entry
control, and appends the descriptor to `pool+0x50`. The getter then appends
the helper result to the distinct list at `pool+0x70` and pops the prepared
head. The frame setup stores the returned descriptor in `frame+0x68` and
loads `descriptor+0x34` for the next operation.

| Runtime landmark | C1.62 | C1.70 |
| --- | --- | --- |
| Getter entry / empty-list helper entry | `0x102CE0F8` / `0x102CE02A` | `0x102CE4AC` / `0x102CE3DE` |
| Take from source / append to prepared list (call sites) | `0x102CE03A` / `0x102CE062` | `0x102CE3EE` / `0x102CE416` |
| Append to `pool+0x70` / pop prepared head (call sites) | `0x102CE124` / `0x102CE12A` | `0x102CE4D8` / `0x102CE4DE` |
| Store at `frame+0x68` / read `descriptor+0x34` | `0x1023B9C0` / `0x1023B9D2` | `0x1023BA80` / `0x1023BA92` |

With one source descriptor (`0x20008000` in model RAM), the observed
counts for `(+0x10,+0x50,+0x70)` are `(1,0,0)` initially,
`(1,1,1)` immediately before the prepared pop and `(1,0,1)` after it.
The frame store gets that descriptor and the next call sees its supplied key
`0x81000200`. With no source entry, the helper skips the append to the ready
list and the isolated getter returns zero. The `+0x70` list still gets a
null payload in that isolated case. The control does not proceed into frame
setup with a null descriptor or claim that a normal caller reaches that state.

The [earlier prepared-head control](frontend-owner.md#prepared-owner) supplied
the ready-list entry. This replay supplies the source descriptor instead
and observes the ready-list write by the original instructions. Both probes
use a fixture pool and neither observes an image event carrying the pointer.

<a id="frame-avc-wake"></a>

## AVC: work and acknowledgement are separate

The original enqueue copies one input into a lane-0 **32-byte inlet queue**.
A registered timer callback receives scalar `1` and posts `0x10` to the
outer task. If the inlet supplies a packet, the outer task adapts it to a
**20-byte AVC ring** record. On both the hit and the miss it posts `0x10`
to the inner task, which tests existing ring depth with override zero.
The inner task posts the reply bit; the outer task consumes it and clears
it, and both workers park again.

| Modeled timer tick | Queue/adapter observation | Ring cursors (write/read) | Inner depth / service reply |
| --- | --- | --- | --- |
| No packet; initial empty ring | Inlet returns 0; adapter not called | `(28,28) → (28,28)`, ring bytes unchanged | 0 / native `0x10` |
| One successful enqueue | One packet adapted; ring record carries Y/C `0x50C6CC80/0x514B5380` | `(28,28) → (29,28)` | 1 / native `0x10` |
| Repeat, no additional enqueue | Inlet returns 0; adapter not called | `(29,28) → (29,28)`, ring bytes unchanged | 1 / native `0x10` |

The first ring record stays below the existing three-record threshold.
The reply is not a receipt for a frame, its dequeue, or a hardware encode.
The negative control would fail if the tick fabricated another record or
if the workers acknowledged only ticks carrying new work.

| Runtime landmark | C1.62 | C1.70 |
| --- | --- | --- |
| Timer's outer-task post callback | `0x1048754E` | `0x1048841E` |
| Inlet queue read return / record adapter | `0x10487350` / `0x10487368` | `0x10488220` / `0x10488238` |
| Inner ring consumer / depth observation | `0x104A3816` / `0x104A383E` | `0x104A46E6` / `0x104A470E` |

This refines the [admitted-packet timer result](mipu-avc-frame-identity.md#ev-avc-service)
with an empty inlet. No append, pixel access or encoder response is needed
for this service acknowledgement.

## Separate objects, remaining boundary

| Structure | Supported relation |
| --- | --- |
| Raw MIPU notification / image flag object | Raw status `0x1000` can set image `0x8` (and `0x400000` on a companion group) on repeat. Image `0x8` does not wake the separate IIP job object, even with matching masks. [Event-object control](mipu-avc-frame-identity.md#ev-event-objects) |
| IIP job / scheduler record | A different, job-bound wait accepts the full `0x1E2` and the direct F1 path uses the original bound request. F1 clears scheduler ownership and posts image-companion `0x200` after idle acknowledgement, without returning the watched Y/C slot. [F1 control](mipu-avc-frame-identity.md#ev-f1-writes) |
| Frontend pool `+0x10`, `+0x50`, `+0x70` | Separate list headers within one fixture pool. The tested empty-ready path refills synchronously from `+0x10`. It is not the card pool's `frame+0xA8` slot acquisition or the independent address-key lookup. [Earlier handoff](frontend-owner.md#prepared-owner) |
| AVC inlet, ring and reply group | The inlet and ring hold the work. The timer flags and worker reply are separate event objects; no slot identity travels in the posted bit. |

This replay left the origin of the **source** entry open. The
[stock registration and return replay](pool-origin.md) subsequently
identified its writers on both builds: the list contains available
destinations even before image work. The outstanding exposure-identity
question is therefore downstream of allocation, not which completion
published a frame into `pool+0x10`. No observation here joins a
specific exposure, IIP job and AVC input.

The prepared-list window uses synthetic pool/list nodes, selector 0, no
configured descriptor callback or extra per-lane lists, a pre-written
descriptor key and single-thread lock stubs. The AVC replay supplies the
session configuration, a constructed card descriptor as input to the
native inlet enqueue, modeled peripheral status and IRQ delivery, task
scheduling and uncontended mutex/cache substitutes. Enqueue, flag state,
queue/ring logic and acknowledgement execute as original code. No camera,
firmware writes, forced release or address reissue were used.

## Reproduce

From the repository root, with the existing local extraction setup for the
C1.62 package (an extracted hash-matching master is also accepted):

```sh
py=work/.venv/bin/python
"$py" -B scripts/check_event_contract.py C1.62 'Библиотека старых прошивок/Z6_2_0162.bin'
"$py" -B scripts/check_event_contract.py C1.70 work/analysis/Z6_2_0170/eg1850_mas_01700.bin
```

Evidence: `static`, `emulated` for the refill and service control;
`unverified` for the frontend completion link. The scoped service-wake
interpretation is supported on each build; an acknowledgement necessarily
identifying a new frame is refuted in these controls.

<details>
<summary>Evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.frame-event-contract",
  "label": "Prepared-list refill and AVC service without new input",
  "anchor": "frame-event-contract",
  "runs": {
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"},
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"}
  },
  "scripts": ["scripts/check_event_contract.py", "scripts/check_frontend_handoff.py", "scripts/analyze_frame_input.py", "scripts/analyze_frame_producer.py", "scripts/trace_avc_service.py", "scripts/trace_card_avc.py", "scripts/trace_iip_completion.py"],
  "conditions": "Initially empty ready list and one or zero source entries. Independent AVC session, one normal enqueue bracketed by inlet-empty timer ticks.",
  "limits": "Synthetic source membership and key, separate modeled AVC input, scheduling, IRQs and uncontended locks. No linked frontend source publication, physical image data or encoder completion.",
  "nodes": [
    {"id": "claim.local-prepared-refill", "label": "The selector-0 getter can refill the empty prepared list from a supplied entry in the source list and pop that descriptor.", "anchor": "frame-ready-refill", "evidence": ["static", "emulated"], "hypothesis": "supported"},
    {"id": "object.prepared-refill-append", "label": "Call that appends the descriptor to the prepared list at pool+0x50", "anchor": "frame-ready-refill", "space": "runtime-code", "addresses": {"C1.62": "0x102CE062", "C1.70": "0x102CE416"}},
    {"id": "claim.avc-wake-without-packet", "label": "The timer service receives its normal reply with an empty inlet but does not append another ring record.", "anchor": "frame-avc-wake", "evidence": ["static", "emulated"], "hypothesis": "supported"},
    {"id": "claim.avc-reply-identifies-new-frame", "label": "A timer-service acknowledgement necessarily identifies a newly queued frame.", "anchor": "frame-avc-wake", "evidence": ["emulated"], "hypothesis": "refuted"},
    {"id": "question.frame-source-publication", "label": "The original source-list writer is now known (exp.pool-origin); does any frontend event associate the prepared descriptor with a particular exposure?", "evidence": ["unverified"], "hypothesis": "open"}
  ],
  "edges": [
    ["claim.local-prepared-refill", "depends_on", "object.prepared-refill-append"],
    ["question.frame-source-publication", "depends_on", "question.ready-head-publication"],
    ["question.frame-source-publication", "depends_on", "claim.local-prepared-refill"],
    ["claim.avc-wake-without-packet", "depends_on", "claim.timer-service"]
  ]
}
```

</details>
