# Stage 46 · FHD W1 allocation versus the AVC work area

<a id="layout46"></a>

**Question.** Does the C plane cross the allocation if On uses the same
geometry as Off? A 3,133,440-byte stride would fit 540 C rows exactly,
but 544 would exceed it. This predicts a violation **only if** it is
the W1 slot size. It is not.

**Inputs (static, emulated).** The two stock EG1850 masters, SHA-256
below, Thumb addresses at load base `10020000` (subtract for file
offsets); [stage 45](nikon-menu45.md#menu45-files), revision
`347efccc4d32054367231d29777e3fcd3b00327b`, sealed record cases
On → On → Off. Each is one modified guest boot in mode 10, no sink,
1920×1080 at 30000/1001, High, diagnostic AVC IDR/skip model.
Recheck its original menu, boot, color, media and ownership assertions
separately. No physical device or new camera firmware.

<a id="layout46-addresses"></a>

| Runtime operation | C1.70 | C1.62 |
|---|---|---|
| FHD slot size literal / pool record ready | 10309A88 / 10309942 | 10309250 / 1030910A |
| Pooled constructor / STRD Y,C | 1030981C / 103098B6 | 10308FE4 / 1030907E |
| Indexed backing store / seed call entry | 1029A400 / 102CCC4A | 1029A1D4 / 102CC896 |
| Adapter entry / send | 10488238 / 10488286 | 10487368 / 104873B6 |
| Platform registration / work split | 104A756A / 1048842E | 104A669A / 1048755E |
| Split store / AVC setup | 104884A0 / 104A4CD0 | 104875D0 / 104A3E00 |
| Six small slots, ROM row | 11993E38 | 1197B4F0 |

<a id="layout46-ranges"></a>

## What crosses the interface

[Checker](../../scripts/check_nikon_avc46_layout.py): in each clip,
start a fresh object map at the first pool slot. Require the exact
constructor STRD operands **before** the accepted queue copy: R4+24
(decimal) identifies the source record, R7−511 the incoming slot, R2
the aligned Y and R0 the rounded C. Match the seven source words
to the 32-byte packet and every successful five-word FIFO pop in order.
A programmed triple must be the popped records in order **3,1,2**;
the Y/C indices are 0/1,4/5,8/9 then 32/33,36/37,40/41, alternating
on refill. Inspect actual IDR reads separately. The last three accepted
records per archived clip are not programmed. No read is inferred for
a P-skip or for a whole bank on acknowledgement.

| Guest / clip | Constructors | Accepted | Programmed pairs (triples) | W1 card + other | IDR reads |
|---|---:|---:|---:|---:|---:|
| C1.70 On 1 | 130 | 72 | 69 (23) | 71 + 3 | 5 |
| C1.70 On 2 | 90 | 39 | 36 (12) | 42 + 2 | 2 |
| C1.70 Off 3 | 130 | 69 | 66 (22) | 71 + 2 | 4 |
| C1.62 On 1 | 130 | 69 | 66 (22) | 70 + 3 | 4 |
| C1.62 On 2 | 90 | 39 | 36 (12) | 44 + 3 | 2 |
| C1.62 Off 3 | 130 | 69 | 66 (22) | 70 + 2 | 4 |

For the 357 accepted source records the byte offsets are decimal:
tag 2, format 0, pitches +2/+4 both 1920, storage +6/+8 = 1920×1088,
active +10/+12 = 1920×1080, horizontal displacement +14 = 0,
bases +20/+24. The constructor uses selector 1 geometry:
`Y = align512(slot)`, `C = align256(Y + 1920 × (1088 + 4))`.
Here Y equals the slot base, starting at `8D000000` with stride
`339800` hex = **3,381,248**, not 3,133,440. The 23,040-byte interval
is eight extra luma storage rows plus four guard rows, no rounding
increment. For each plane, bound
`[base + shift, base + shift + (rows−1) × pitch + width)`
once against its own Y-to-C or C-to-slot-end interval. No second
displacement on the adapted pair. The two independent base fields
do not imply two separate allocations.

| Relative to Y, bytes | Start | Last active row start | Exclusive end | Available end |
|---|---:|---:|---:|---:|
| Y, 1080 rows | 0 | 2,071,680 | 2,073,600 | 2,096,640 |
| Interleaved C, 540 rows | 2,096,640 | 3,131,520 | 3,133,440 | 3,381,248 |

The [row observer](../../patches/iip-663416a2-bars.patch) counts
successful 1920-byte writes in plane order. In this model, last W1
write and last IDR read rows are Y 1079 and C 539, zero-based.
The [model](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_h264.c#L208-L306)
uses Cb then Cr per pair; the stage-45 VCL check compares reinterleaved
chroma. Edge repetition in the coded picture is not an extra input
read. The hypothetical 544-row C end is 3,141,120 (240,128 bytes
still free), the tag-dependent ROM span, not measured DMA.

<a id="layout46-pools"></a>

## Work area and controls

The original work splitter reads **platform entry 3**, independent of
the source descriptors. FHD requires at least `8FF000` hex: one
`2FD000` region, then `5FA000` containing two slots at +`2FD000`
and +`5FA000`, then `8000` at +`8F7000`. Setup takes the second
region's base from encoder context +40h and programs +404/+408.
These writes are not indexed +438/+43C input pairs. A plausible
reconstruction/reference use of this workspace is **unverified**:
no reconstruction write or reference read is established by its size.
Archive register pair readback: **BLOCKED** (not in the stage-45 taps).

The stage-46 passive register probes separately test the pool count,
lookup → STRD → seed (same object and index), entry 3 base and size,
split operands, and both setup stores in a single recording. **C1.70 and C1.62, cold On and cold Off: PASS** on all four
complete logs. These are separate first recordings, not extra clips
in the archive. All four register 240 card slots (pool 2Ch),
`[8D000000,BD5E8000)`, and construct 130, not 240, objects. Platform
entry 3 is `[FD825000,FE124000)`; CPU stores and 4-byte model MMIO
writes to +404/+408 both give `FDB22000/FDE1F000`. The two adjacent
slots neither contain nor limit the card inputs. The same numerical
stride also describes the active end from Y; its coincidence is not
a provenance link.

| Fresh run | Accepted | Programmed (triples) | W1 card + other | IDRs | Small-slot lookups |
|---|---:|---:|---:|---:|---:|
| C1.70 On | 72 | 69 (23) | 71 + 3 | 5 | 579 |
| C1.70 Off | 72 | 69 (23) | 71 + 3 | 5 | 579 |
| C1.62 On | 69 | 66 (22) | 70 + 3 | 4 | 577 |
| C1.62 Off | 69 | 66 (22) | 66 + 3 | 4 | 575 |

All 520 observed constructor stores have the two incoming alignment
biases (R7 = slot+511, R1 = Y+1920×1092+255), aligned R2/R0 and a
matching same-index seed. The Thumb selector-1 constants are at
`10309882/1030904A`; shifts, multiply-add and low-byte clearing at
`10309898..103098B2/10309060..1030907A` lead to the observed STRD.
The arithmetic is observed at the join and replayed from the ROM;
there is no claim of a branch trace for each individual instruction.
Neither the difference of four card writes in C1.62 nor changes of
actual input addresses change the per-plane bounds.

For both builds, the checker runs bounded original code with the
repository's pinned Unicorn, synthetic metadata, slot zero in an
18-slot fixture (not a measured pool count), no pixel memory and
substituted clear/copy/cache services. An independent adapter control
reverses non-contiguous source bases and adds 16 to each exactly once.
A synthetic aligned entry 3 of size `8FEFFF` fails; `8FF000` passes.
The setup suffix receives the split by explicit host copy. These
slices are controls, not guest observations.

<a id="layout46-small"></a>

## A different W1 hazard

**C1.70 / C1.62 archive replay PASS; all W1 writes confined to the card
pool: refuted.** In 7 / 8 early writes, channel 0 selects retained rows
4–6 or 5–6 programmed before the current clip's first constructor. The
first C1.70 case selects row 4, Y `88FB7000`, set 35.061465184 s,
used 36.027521032 s; C1.62 row 4, Y `88F4B000`, set 35.052499512 s,
used 36.050894648 s. All 15 addresses are members of the six-entry
`88EDF000 + i × 36000` range, yet the model writes **full FHD**
planes. Even Y alone extends beyond that entire `144000`-byte range.
None of these pairs is in the 339 programmed AVC inputs or 21 IDR reads.
In the four fresh runs, the indexed lookup independently records all
six of these addresses with capacity `36000` and count 6. Each run
has three successful full-size W1 writes there; none supplies a
programmed pair. The paired observer lacks the archive's RS row
history, so the exact prior programming times apply only to the
archive. This is a numerical overlap in model memory, not proof of
corruption of a live object or an ASIC overrun. It does not show that N-Log
changes the AVC input contract.

**Replay.** Under the host [storage contract](../research-storage.md),
run `python -B scripts/check_nikon_avc46_layout.py BUILD MASTER GUEST45`
once per version with its original master and complete sealed triple.
Use `observe(raw, events, image, build, setup)` for the authenticated
single-clip observations. Missing primary evidence blocks that comparison.
Next: establish whether the six small slots still have live consumers
during those specific W1 writes, before attributing any downstream effect.

<details>
<summary>Research graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-avc46-layout",
  "label":"FHD card allocations, retained window rows and separate AVC setup slots",
  "anchor":"layout46",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_avc46_layout.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/check_nikon_packet_order.py","scripts/nikon_display_packets.py","scripts/run_w8_full_movie.py"],
  "conditions":"Stage 45 authenticated On On Off triples, stage 46 passive cold On and Off pairs, baseline diagnostic AVC and separate stock Thumb controls with synthetic work addresses.",
  "limits":"No hardware DMA claim. Descriptor geometry does not establish freshness, reconstruction use or transfer of the entire storage area.",
  "nodes":[
    {"id":"claim.nikon-avc46-slot","label":"The FHD card slot is 3381248 bytes, not the 3133440-byte AVC setup stride, under both selected profiles.","anchor":"layout46-pools","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-avc46-geometry","label":"All programmed pairs in the two archived triples agree with the FHD card constructor and bounded plane intervals.","anchor":"layout46-ranges","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-avc46-all-card","label":"Every successful full FHD W1 write in the two archived triples targets the card pool.","anchor":"layout46-small","hypothesis":"refuted","evidence":["emulated"]}
  ],
  "edges":[
    ["exp.nikon-avc46-layout","depends_on","exp.nikon-menu45"],
    ["exp.nikon-avc46-layout","depends_on","exp.avc-w8-row-selection"],
    ["claim.nikon-avc46-slot","depends_on","claim.nikon-menu45-profile"],
    ["claim.nikon-avc46-geometry","depends_on","claim.nikon-avc46-slot"],
    ["claim.nikon-avc46-geometry","depends_on","claim.nikon-ownership44-order"],
    ["claim.nikon-avc46-all-card","depends_on","claim.avc-w8-row-counter"]
  ]
}
```

</details>
