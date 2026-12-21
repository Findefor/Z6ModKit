# W8 pool membership across frame release and allocator overlap

<a id="nikon-w8-lifetime"></a>
## Question and prediction

Did W8 fetch the older image descriptor from an already-enrolled node, or
did a later enrollment/reused node supply the address after the allocator
overlap? An older enrollment must show a programmed image word, an
insertion into the W8 list, a frame-slot assignment and a call on the same
descriptor from the frame-slot release path, then the overlapping writer,
and only then removal of that same node, copy, and actual publication.
An equal RAM address, equal MMIO value, or a call to the common free routine
without the frame-slot caller does not establish that sequence.

**Host replay: C1.70 PASS; C1.62 PASS.** The retained membership
hypothesis is **supported** for the three observed refusals. This extends
the [W8 source-word result](nikon-w8-source.md#nikon-w8-source);
it does not extend the watch to other W8 refusals. Evidence: `static, emulated`.

## Observed chronology

In both stock guests the image programming checkpoint and exact 4-byte
store to descriptor `+2C` precede enqueue; the register value is
`EDB82C00` in all three captured episodes. This exact value is a fixture
regression check, not a general W8 rule or the word later selected by
the failed turn. The same descriptor is appended to the W8 `pool+90`
list. On the same CPU, the `pool+50` pop returns it immediately before
the write to a frame's `+94` slot. A call to common free with that object comes from
the frame-slot release path, while the W8 node is still enrolled. The
allocator later stores the selected invalid word to descriptor `+2C`.
No intervening insertion or removal of the selected node is observed.
The native pop returns the same node's descriptor to the exact copy
dispatch consumed by the job-9 publisher. The selected rows refuse W8
and do not refresh W1; the adjacent valid rows write W1.

| Build / turn | Descriptor / W8 header / node | Frame at assignment | Release CPU | Selected MMIO / virtual ns |
| --- | --- | --- | ---: | --- |
| C1.70 T41 | `C2D06920 / C235EAD0 / C2CC60DC` | `C2D25340` | 1 | `20102220 ← C2D06931` / 27118158976 |
| C1.62 T37 | `C2D28300 / C235BE90 / C2CC60B8` | `C2D05540` | 0 | `20102320 ← C2D28311` / 26917338016 |
| C1.62 T69 | `C2D0FC78 / C235BE90 / C2CC60B8` | `C2D0E1C0` | 1 | `20102320 ← C2D0FC89` / 27985327032 |

The repeated C1.62 node address is two distinct observed enrollments,
not one node lifetime spanning T37–T69. At T37 a second common-free call
(CPU1, LR `10235D6F`) comes from a `+DC` load, not the `+94` release
path. It is not counted as the frame-release witness.

All code locations are runtime addresses (EG load base `10020000`).
On the pinned masters the frame assignment is the `STR r0,[r4,#94]`
at `1026454E` / `10264412` (C1.70 / C1.62). The release caller
loads `[r4,#94]` at `10266ED6` / `10266D9A` and, on nonzero,
calls `102CE6B2` / `102CE2FE`. This helper tail-branches to free
(`1034C23E` / `1034B31A`) with the original object and caller's
Thumb LR `10266EE1` / `10266DA5`. The logged free entry contains
the object and caller, **not** the releasing frame address or a return
value. The final overlapping stores are `10118914` / `101188E0`;
the corresponding native pop/copy PCs are `1034C0B2 → 102CE544` /
`1034B18E → 102CE190`.

Zero-based line indices in the retained state-case slice, not virtual
timestamps; see the report for the enqueue entry and pop coordinates:

| Turn | Shape | Insert | Frame assignment | Release call | Allocator store | Remove | Copy | MMIO |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| C1.70 T41 | 12857 | 12864 | 12869 | 12987 | 13007 | 13035 | 13037 | 13107 |
| C1.62 T37 | 12674 | 12681 | 12686 | 12784 | 12810 | 12838 | 12840 | 12910 |
| C1.62 T69 | 15036 | 15043 | 15048 | 15166 | 15188 | 15220 | 15222 | 15292 |

## Replay and controls

Use the [source-word capture](nikon-w8-source.md#nikon-w8-source) on
the pinned model (`663416a2eebf9ea67c6e4fd3bfe5e05606525975`),
with the same cold FHD30, request 10-bit, Off, marked state-direct
recording, late EDID and stopped capture. Add the read-only TCG
[pool checkpoints](../../scripts/nikon_pool_witness.c), passing
`build=C1.70,pool=c235ea40,objects=c2d06920` with row watch `c2d0694c`,
or `build=C1.62,pool=c235be00,objects=c2d28300:c2d0fc78` with row
watches `c2d2832c:c2d0fca4`. No additional guest stops or network. Build the observer against the same
QEMU 9.1.0 source and attach it through the existing row launcher:

```sh
cc -shared -fPIC -O2 $(pkg-config --cflags glib-2.0) \
  -I"$qemu_src/include" scripts/nikon_pool_witness.c \
  -o "$private/pool.so" $(pkg-config --libs glib-2.0)
```

Mount the plugin at `/pool.so`, set `LAB_POOL_ARGS` to the per-build
arguments above and set `QEMU` to the executable wrapper inside the
container. Keep the [row launcher settings](nikon-w8-source.md#nikon-w8-source)
and `--network=none --pull=never`.

```sh
#!/bin/sh
set -eu
exec /tools/nikon_row_qemu.sh -plugin "/pool.so,$LAB_POOL_ARGS" "$@"
```

Build succeeded. ELF SHA-256
`e9248a4fc98197cb516c623f932233f9970470aecb280f51ba202bc77ee728bc`;
row observer SHA-256
`6bd2af11ad0f70bc1e6e59765a82ebaa85665c2a03a2685af233d2b3b99b0126`;
pool observer SHA-256
`6178fa744881aa113355835ef715472ce5a77ac78b414338e482867b1edc8535`;
wrapper SHA-256
`5a752e4011d021363ebf0618e7637c9cbe898610be519dc8897cc56ac3123dbe`.

The host first verifies the capture envelope and unchanged marked
trajectory (inputs, jobs, writes, reads, NALs, MOV and published timeline)
against the distinct same-build reason run. It uses the inherited
builder/job/bank/MMIO join; deleting the consumed copy alone must remove
that exact publication witness in the analyzer. The copy must directly
follow the paired drop/pop, with matching node, header, descriptor,
stack and return address. The same node address must have an uninterrupted
observed insertion→removal history, even across headers. Release caller
and overlap must be between insertion and removal. Only the exact last
full CPU store is accepted as the allocator witness. The observed stack
joins are shape SP + `0x50` = W8 insert SP, W8 insert SP + `0x40` =
frame assignment SP, and the same-descriptor `pool+50` pop SP +
`0x28` = frame assignment SP. The pop must directly precede the
assignment; this does not add evidence of the releasing frame pointer.

```sh
"$py" scripts/check_nikon_w8_lifetime.py "$life170" "$reason170"
"$py" scripts/check_nikon_w8_lifetime.py "$life162" "$reason162"
"$py" -m unittest discover -s tests -p 'test_nikon_w8*.py'
```

The two arguments are existing capture directories, each with a
`replay/fixture.json` and adjacent same-name `.log`. The verifier
uses the embedded EG master hash in each capture to check build identity.
It prints the selected chains and aligned controls as JSON. Keep raw
captures, dumps and firmware local.

| Build | Capture log SHA-256 | Reason-control log SHA-256 |
| --- | --- | --- |
| C1.70 | `5a9f3fc9996f957a3555404fde8ec96e8672a97e3099ce1fafcd72f7ed47172e` | `7a9c0905ccbb54d12830cf162dc429048e04a3e43ea0ffe2fe2b52a6b68be4b3` |
| C1.62 | `fc3eda41fd1b8928a6dab6e1c38a18c49ffd8594348655cc116e748565c18b79` | `a5cccb967018c2ce0a1c7fd1f9fcd2a78b5fa9593c2192b0193c1afc91028eb0` |

The aligned neighbors T42 / T38 / T70 all publish `EF5A6A00` and
write W1. Synthetic analyzer negatives omit each boundary, interrupt the
trace, substitute cross-build sites, a different aligned shape word or
wrong object/node/caller/CPU/stack, break the `pool+50` pop join,
introduce node reuse or a duplicate consumed copy, or move the release
after the overlap. An unused equal copy after shadow programming does
not replace the proven input. These controls do not alter a guest.

## Limits and next step

The observed release call is tied to the exact descriptor and the frame
slot release code path, **not** to the releasing frame pointer. The
trace does not establish a successful free return, reference-count
history, per-frame identity at release, all other descriptor aliases, DMA
activity, or physical behavior. Hardware NO-GO. To establish the exact
frame identity, capture the frame pointer at the `+94` load and join it
to the corresponding helper/free entry and return on the same call path.

<details>
<summary>Evidence graph · W8 retained node</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-w8-lifetime",
  "label":"W8 image-descriptor membership through frame-slot release and allocator overlap",
  "anchor":"nikon-w8-lifetime",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_w8_lifetime.py","scripts/check_nikon_w8_source.py"],
  "conditions":"Independent same-build cold state controls; exact image-field store, uninterrupted W8 list node, stack-linked pool+50 pop and frame assignment, frame-slot release call, allocator store, W8 pop and consumed copy to MMIO for T41 / T37 and T69.",
  "limits":"Only the three exact watched failures. Caller and descriptor, not releasing frame pointer or successful free return; no DMA or physical effect demonstrated.",
  "nodes":[
    {"id":"claim.nikon-w8-retained-node","label":"The enrolled W8 image-descriptor node remained in the same list through the observed frame-slot release-path call and allocator overlap, then supplied the selected W8 row.","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"object.nikon-w8-frame94-release","label":"Frame +94 load at the observed release caller","space":"runtime-code","addresses":{"C1.70":"0x10266ED6","C1.62":"0x10266D9A"}},
    {"id":"question.nikon-w8-release-frame","label":"Does the frame pointer at the release-slot load match the observed frame-slot assignment, and what is the return outcome?","hypothesis":"open","evidence":["unverified"]}
  ],
  "edges":[["claim.nikon-w8-retained-node","depends_on","claim.nikon-w8-allocator-overlap"],
           ["claim.nikon-w8-retained-node","supports","question.nikon-w8-pooled-alias"],
           ["claim.nikon-w8-retained-node","depends_on","object.nikon-w8-frame94-release"],
           ["question.nikon-w8-release-frame","depends_on","claim.nikon-w8-retained-node"]]
}
```
</details>
