# Which image descriptor does the frame receive?

<a id="prepared-owner"></a>
On both Z6 II EG masters the tested frame setup removes the sole prepared
descriptor from the pool at +0x50, stores its pointer at frame+0x68 and reads
the aligned backing key at descriptor+0x34. An isolated downstream stock
lookup given the first A key after A/B/C/D/A took the *second* A candidate.
Delivering the same key once more, with no candidate available, returned zero.
A missed duplicate after removal therefore provides no evidence that a late A
will preserve its original owner after reuse. **C1.62 PASS, C1.70 PASS** for
these controls. Physical RAW generation through to AVC remains open.

## Inputs and comparison

The existing output-2/3 and AVC-notice checks come from local
`ff8a5e43968628c2f48d5d96b0846de62ef5d393:scripts/check_frontend_handoff.py`.
This step extends that diagnostic on the evidence base `4f54d01`. Use the
original little-endian Thumb images, the project analysis environment and
the separately verified master hashes. All instruction addresses below are
runtime addresses. Subtract load base 0x10020000 for master file offsets.
[Inputs](mipu-avc-frame-identity.md#inputs-and-method) · [Prior question](mipu-tone-bank-pixels.md#frontend-generation-next)

| Instruction or boundary | C1.62 | C1.70 |
| --- | --- | --- |
| Load descriptor+4 and backing word | 0x103062F8 | 0x10306B30 |
| Round backing up to 512 / store at desc+0x34 | 0x10306302 / 0x1030630A | 0x10306B3A / 0x10306B42 |
| Supply zero selector / call pool getter / store frame+0x68 | 0x1023B9B8 / 0x1023B9BC / 0x1023B9C0 | 0x1023BA78 / 0x1023BA7C / 0x1023BA80 |
| Load desc+0x34 / reach pool operation | 0x1023B9D2 / 0x1023B9E2 | 0x1023BA92 / 0x1023BAA2 |
| Separate keyed list lookup | 0x102CD7A2 | 0x102CDB56 |

The fixture supplies five distinct descriptor pointers, two independently
seeded lists, four backing addresses and a single-threaded mutex substitute.
The positive control checks the actual R5 backing load, native rounding,
native getter and list count, frame store and argument at the next call.
The geometry initializer between backing load and rounding is omitted with
R5 retained. Each frame setup consumes one populated list, with its native
ready count changing from one to zero. The host chooses each publication and
the relative timing of key delivery. The subsequent keyed lookup runs in a
separate window. These labels describe fixture epochs. The first and last A
have identical supplied backing addresses and distinct candidates.

| Original key delivered | A₁ | B | C | D | A₂ |
| --- | --- | --- | --- | --- | --- |
| Lookup result | A₁ candidate | 0 | 0 | 0 | A₂ candidate |
| Immediately repeat after success, with empty list | 0 | — | — | — | 0 |

## Reproduce

Pass each extracted master from the verified stock package. The runner rejects
an incorrect build hash. It also checks the previous two-bank, callback-stack
and three AVC notice cases.

```sh
work/.venv/bin/python -B scripts/check_frontend_handoff.py C1.62 "$MASTER162"
work/.venv/bin/python -B scripts/check_frontend_handoff.py C1.70 "$MASTER170"
```

**Limits and next discriminator.** The stored pointer identifies a prepared
descriptor. Physical frontend publication, IRQ delivery at this call, exposure,
completed DMA, bytes read by the encoder and a finalized clip are unverified.
The next experiment must intervene upstream of this getter. Observe who adds
the prepared descriptor to pool+0x50, with its backing and owner, and which
event triggers that addition. Delay one observed publication through a ring
turn while holding the consumer's first descriptor. A genuine generation
witness must preserve that owner or reject the stale event before accepting
the new generation. Keep the corresponding IIP job and queued Y/C pair as
separate observations until they occur in the same trace.
[Frame and AVC controls](mipu-avc-frame-identity.md#timer-driven-avc-consumption)

## Read an external RST capture on the host

Run the [RST reader](../../scripts/read_capture_rst.py) on a local RST1 file.
Supply the exact upstream `tools/analyze_zrv_source.py` from xioi branch
`port/z7ii-storage-diagnostics`, commit
`1b161125ebc66ec5cbcb8794e89c3878051abc1c` (MIT, copyright JKWTCN).
Its SHA-256 is `45270278344d454eeffad884f4ef902de35bfd9114f558cb5df56c6a80e5eee3`.
The original host CLI imports three unavailable ZRV symbols at startup.
Its standalone RST parser can operate independently. The local adapter checks
the entire source hash, skips that import in memory and applies the writer's
260-byte v6/v7 layout to the fourth slot ordinal and tagged PCM fields.
The upstream v7 decoder otherwise truncates a four-slot ordinal list to
three entries. The trace rows and any WBEN measurements retain separate
fields. A missing entire v7 trailer is visible in the report. A partial
trailer fails validation. [Pinned analyzer](https://github.com/xioi/z6iifw_patch/blob/1b161125ebc66ec5cbcb8794e89c3878051abc1c/tools/analyze_zrv_source.py) · [Publisher fields](https://github.com/xioi/z6iifw_patch/blob/1b161125ebc66ec5cbcb8794e89c3878051abc1c/z62_extensions/sdk/raw12_video.h)

```sh
work/.venv/bin/python scripts/read_capture_rst.py "$RST" --analyzer "$XIOI_ANALYZER"
XIOI_RST_ANALYZER="$XIOI_ANALYZER" work/.venv/bin/python -m unittest discover -s tests -p test_capture_rst.py
```

**Host controls.** Synthetic rows separate stable frontend reads on either
side of a DMA-return marker, a 1→2 index change with equal sample hashes,
and a same-index sample mismatch (the latter two share result 0x3307).
A nonzero modeled call result 0x55 has a return marker and unknown sample
comparison. A busy slot in the writing state has no DMA-return marker.
The fixture crosses the notification and timing counter boundaries, records
131 ms for one write, reports seven unlogged attempts over trace capacity,
and decodes optional PCM and WBEN data. Loss of diagnostic rows, missed
notifications and image loss have separate meanings. Equal three-region sample
digests cannot attest the whole image. A recorded software call return does
not independently attest DMA completion. v1/v2 lack a stage bit for this
observation. Both original ZRV/RST and measured PCM for the author's clip
were unavailable in the pinned source tree. No Z6 II firmware run is assigned
to these format tests. [Regression fixtures](../../tests/test_capture_rst.py)

<!-- research-graph -->
```json
{
  "id":"exp.prepared-frame-owner",
  "label":"Prepared frame descriptor and delayed address key across reuse",
  "anchor":"prepared-owner",
  "runs":{
    "C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"},
    "C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}
  },
  "scripts":["scripts/check_frontend_handoff.py","scripts/analyze_frame_producer.py","scripts/trace_card_format.py","scripts/fw_inspect.py"],
  "conditions":"Five fixture publications, mutex stubs, distinct descriptors and exactly repeated backing A. Native load and round windows, frame setup, independent native keyed lookup.",
  "limits":"The fixture selects the prepared pool and delivery time. No physical IRQ, generation tag, copy completion or codec data read observed.",
  "nodes":[
    {"id":"claim.prepared-frame-store","label":"The getter consumes one prepared descriptor, stores it at frame+0x68 and passes its aligned backing key to the next pool operation.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.delayed-key-retains-owner","label":"A delayed address key always rejects the reused candidate or selects the original owner in the tested keyed lookup.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"object.prepared-key-writer","label":"Store of aligned descriptor backing","space":"runtime-code","addresses":{"C1.62":"0x1030630A","C1.70":"0x10306B42"}},
    {"id":"question.ready-head-publication","label":"Which producer and completion event place an identified generation on the prepared list at pool+0x50?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.prepared-frame-store","depends_on","object.prepared-key-writer"],
    ["question.ready-head-publication","depends_on","claim.prepared-frame-store"]
  ]
}
```
