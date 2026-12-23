<a id="nikon-pcm-lifetime"></a>
# Which source supplies the last PCM chunk, and why is there no fifth?

**Two different schedules, two different questions.** The
[active handoff](nikon-pcm-markers.md) has 60 pictures by construction.
It cannot demonstrate a lost 61st picture. The separate
[pre-roll close](nikon-writer-service.md) has 63 encoded pictures.
Repeat both, with a producer, RX and ordinary writer trace in each
guest. If cancellation causes a late read, it must precede that copy.
If audio is lost in the writer, look for a fifth offer to the writer,
not just a fifth input to the audio worker.

## Same-guest evidence (emulated)

Each cold guest uses the original Thumb master. Model: pinned
qemu-expeed `663416a2eebf9ea67c6e4fd3bfe5e05606525975`, synthetic
scene and timed RX markers, diagnostic AVC and original guest MOV/FAT
writer. The handoff retains the FE55 color hold and diagnostic W8/W1
address changes. Pre-roll instead uses saved diagnostic surfaces in
that guest and the terminal DMA observer. No firmware modification,
injected audio descriptors or host mux. The RX model writes the entire
block only at completion. Probe the EB falling-edge path in
`expeed6_hdmac.c` (SHA-256
`80068c65ecaf381872cfd4ba40f1120985cabd4f56835b298803b610805b52cb`),
record active RX timer cancellation, and reject any partial-write mode.

In the original #102 handoff on both builds, the markers show a skip
of 14,160 stereo frames into RX 888888, followed by three whole blocks.
The measured head branch explains the deficit: **295 ticks × 192 bytes**
= 56,640 bytes, leaving 39,456 bytes from that RX block. This provides
**81,936 fresh** frames from index 903048 before RX 984984. A head of
296 ticks instead leaves 39,264 bytes and **81,888 fresh** frames
from index 903096. These are whole stereo frames (four bytes).

Immediately before the final source, the preceding record is already
marked consumed. The producer selects a prefix of the next record,
arm **984984**, not the previous completed record. The buffer still
contains bytes from completed index **720720** at that address.
The active RX is cancelled **after** the native copy, zero-fill and
fourth successful enqueue, but before its scheduled completion.
A partial write at cancellation would be too late to supply this copy.

| Cold arm | Head / tail ticks | Fresh / old / zero frames | Copy returned ns | Final PCM pushed ns | RX cancelled ns |
|---|---:|---:|---:|---:|---:|
| C1.70 handoff 41.960 s | 295 / 42 | 81936 / 2016 / 12144 | 42380113024 | 42381008352 | 42416799800 |
| C1.62 handoff 41.960 s | 296 / 43 | 81888 / 2064 / 12144 | 42380591464 | 42381387544 | 42416333352 |
| C1.70 pre-roll 42 s | 295 / 147 | 81936 / 7056 / 7104 | 42481503024 | 42482109840 | 42516243800 |
| C1.62 pre-roll 42 s | 296 / 147 | 81888 / 7056 / 7152 | 42480791320 | 42481387552 | 42515407704 |

The new GDB stops can change guest timing. Do not silently substitute
these captures for #102: C1.70 handoff had **43** ticks' worth of old
bytes there, versus **42** here. Comparing four-byte frames in stsc
order changes only [83952, 84000); all 60 coded video packet hashes
agree. C1.62 instead changes both cuts by +1 tick relative to #102
(295 / 42 → 296 / 43). All 83,952 frames before silence change; all
60 coded video packets remain identical. Thus the original #102
intervals are reconstructed from their bytes and the isolated native
rule, not attributed to unobserved GDB stops in those earlier guests.

Check the RX completion hashes against the synthetic clock and RAW
events. Join GDB stops to that same log by PC and order. Compare
every source and copy hash (including both sides of each split), the
destination on return, the padding on return, the four lane-0 offers,
successful queue insertions and four actual PCM submits to the PCM
read from the FAT movie. Confirm packet extents and timing with and
without edits. Two partial inputs and three whole ones are **not**
five output chunks. Neither duration nor the final MOV alone identifies
the owner of a partially used RX buffer.

## Native cut and counterfactual (static, emulated)

Little-endian EG Thumb; runtime PCs below. Subtract load base
`0x10020000` for master file offsets. RAM addresses are not file offsets.

| Site | C1.70 | C1.62 |
|---|---|---|
| Head / tail timestamp subtraction calls | 0x10390046 / 0x10390152 | 0x1038f332 / 0x1038f43e |
| Consumed previous slot test | 0x1039012e | 0x1038f41a |
| Producer entry / input queue return | 0x10487a5c / 0x10487a84 | 0x10486b8c / 0x10486bb4 |
| Copy / zero-fill calls | 0x104877bc / 0x10487b30 | 0x104868ec / 0x10486c60 |
| Pending lanes OR result | 0x10487b6c | 0x10486c9c |
| Writer queue insert / PCM submit | 0x104a88cc / 0x104a7a3c | 0x104a79fc / 0x104a6b6c |
| RX reuse / writer audio queue RAM | 0xc842e7c0 / 0xc1f598a4 | 0xc842e740 / 0xc1f56e24 |

Replay the original producer arithmetic with synthetic timestamp pairs
in Unicorn. One tick contributes 192 bytes (48 stereo frames, one ms
at this rate), not an exact measurement of elapsed RX time. Negative
tail deltas clamp to zero. A 501-tick head skip saturates at the full
block. For a 295-tick head the worker has 39,456 bytes in its fourth slot.
Change only the last interval. Execute the native split, full-slot
branch, residual subtraction and partial-slot padding calculation.
Stop before each service call and resume at its return where needed.
No actual DMA, scheduler, queue service, guest memory payload or file
is provided in this isolated control.

| Last delta | Copy into fourth / pad (bytes) | Carry into a free fifth (bytes) |
|---:|---:|---:|
| 42 | 8064 / 48576 | 0 |
| 43 | 8256 / 48384 | 0 |
| 147 | 28224 / 28416 | 0 |
| 294 | 56448 / 192 | 0 |
| 295 | 56640 / 0 | 0 |
| 296 | 56640 / 0 | 192 |

**296** is the first positive carry for that state. Repeat with a
296-tick head: 296 final ticks fit exactly and 297 carry 192 bytes.
Both are conditional on availability of another slot. It would leave 95,904 padding bytes in
that slot, not a fifth block of fresh audio. This is a local threshold,
not a demonstrated STOP setting, extra submission or 63-picture MOV.

## Only the pre-roll guests

The fifth **video** entry (sequence 9, pictures 61–63) is already in
the queue before the last audio input. Only the fourth **audio**
entry is being finished. The original stop worker sees the OR of
pending lane counts 2/3/4 change from one to zero, with no more
source calls. The fourth submit, empty drain and RX cancellation
all precede the 60 consecutive waits with one video and zero audio.
At threshold, flush removes sequence 9 without a video FS request.

| Build | Sequence 9 queued ns | Audio drain empty ns | Last PCM submit ns | First of 60 waits ns | Sequence 9 removed ns |
|---|---:|---:|---:|---:|---:|
| C1.70 | 42383824360 | 42511692552 | 42514774712 | 42561917904 | 45395710712 |
| C1.62 | 42383680728 | 42510972632 | 42513554624 | 42561282096 | 45394889552 |

The respective tail intervals fall short of the positive-carry
threshold by **149 / 150 ticks**. This compares local intervals,
not required delays to the actual STOP key.

**Measurement PASS, PCM continuity FAIL** on C1.70 and C1.62.
**Pre-roll publication FAIL**, 60/63 on both. The old bytes and absent
fifth descriptor coexist; the missing descriptor follows from the
available length and packing, not the values of the copied samples.
A model that only refreshed the same bytes would not add a descriptor.
No claim of synchronized physical audio or hardware behavior.
Next: explain why the guest's endpoint timestamps and the modeled
RX progress diverge before the stop worker runs.

## Reproduction

Base af00189 plus this card and its scripts; use the pinned Python
environment (Capstone 5.0.9, Unicorn 2.1.4, NumPy 2.0.2) and [isolated private build](nikon-active.md#reproduce-privately).
For each mode relink into a fresh output and mount that ELF as QEMU.
Keep the same read-only masters and recorded input settings. No network.
Use a sibling combined .log; start with C1.70 then verify on C1.62.

```sh
python3 /tools/relink_nikon_pcm_lifetime.py "$mode"
# handoff: export LAB_ACTIVE=handoff; schedule=preroll_early
# preroll: unset LAB_ACTIVE; schedule=preroll
unset LAB_RX_PARTIAL
LAB_QMP_BARRIER=1 LAB_PCM=1 python3 /tools/run_nikon_pcm_lifetime.py \
  capture "$build" /master /vendor /out/replay --arm late --observer rec \
  --tone nlog --schedule "$schedule" --end-at 48
# Host: reference is the same-build independent pre-roll AVC byte reference only.
python3 scripts/check_nikon_pcm_lifetime.py "$handoff" --previous "$same_build_marker_102"
python3 scripts/check_nikon_pcm_lifetime.py "$preroll" --reference "$reference"
```

Handoff ELF `4a13c79dca9fc6b90b6ef2f3bb7f40f738c5bf4b7dcf3b613af0380da62f28f3`;
pre-roll ELF `3a5a0895fe2b35813f44861e5707b757a09b8544714067c6634e4b3cb24771c8`.
Repeated builds matched these hashes. The local reports record the log
and MOV hashes. Keep private captures and firmware local.

<details>
<summary>Evidence graph · producer and writer extents</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-pcm-lifetime",
  "label":"Same-guest RX cancellation, original PCM cuts, padding and writer service",
  "anchor":"nikon-pcm-lifetime",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_pcm_lifetime.py","scripts/run_nikon_pcm_lifetime.py","scripts/relink_nikon_pcm_lifetime.py","scripts/check_nikon_pcm_markers.py","scripts/relink_nikon_pcm_markers.py","scripts/run_nikon_writer_service.py","scripts/check_nikon_writer_service.py","scripts/check_nikon_handoff.py","scripts/relink_nikon_drain.py"],
  "conditions":"Separate active handoff and 42 s pre-roll, original guest worker and writer, timed synthetic RX. Bounded replay of cut and packing branches.",
  "limits":"Observer-sensitive times. No physical DMA inference, fifth audio injection or successful 63-picture publication.",
  "nodes":[
    {"id":"claim.nikon-pcm-lifetime-cancel","label":"The active RX cancellation precedes the guest copy of stale RX bytes.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-pcm-lifetime-input","label":"A 295-tick leading skip leaves 14160 stereo frames to be supplied by a prefix of an in-flight buffer and native zero-fill. The 296-tick variant leaves 14208.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-pcm-lifetime-fifth","label":"In the 42 s pre-roll guests only four PCM chunks are offered. A positive carry requires the last interval to exceed the first skip at this packing state.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"question.nikon-pcm-lifetime-clock","label":"Which event establishes each guest interval endpoint relative to the modeled RX time?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.nikon-pcm-lifetime-input","depends_on","claim.nikon-pcm-markers-tail"],
    ["claim.nikon-pcm-lifetime-cancel","depends_on","claim.nikon-pcm-lifetime-input"],
    ["claim.nikon-pcm-lifetime-fifth","depends_on","claim.nikon-writer-service-gate"],
    ["claim.nikon-pcm-lifetime-fifth","depends_on","claim.nikon-pcm-lifetime-input"],
    ["question.nikon-pcm-lifetime-clock","depends_on","claim.nikon-pcm-lifetime-input"]
  ]
}
```
</details>
