<a id="nikon-word-route"></a>
# Active IIP at ten bits: isolate low-bit transport from interpolation

**Model only, hardware NO-GO.** Does retaining the fractional MIPU
result through the observed IIP route change anything relative to
the [earlier box scaler](nikon-depthwriter.md)? Can this work in a
running guest with the [programmed AVC pair](nikon-handoff.md)?
A 10-bit SPS, nonzero suffixes or a difference from byte output alone
would be insufficient: interpolation can itself create new low bits.

## What was changed

Single active developer, same observed FE55 color hold and accepted
Off controls as the [8-bit experiment](nikon-active.md). Immediately
before the old clamp8, quantize 1023 Y and 512 + 1023 Cb/Cr, saturated
and rounded, not an upshift of previously stored bytes. Keep the
original model's four identical luma values per 2×2 block as a control.
For the selected pitch-2016 stream, 2014×1130 Y and half-height
interleaved C are split into:

* the **actual upper byte** in guest W8 at each active address and
  an explicit software array of two-bit suffixes at the corresponding
  logical offsets, overwritten on each new develop;
* widened pixel rows, accumulators and model-private shared intermediate
  buffers in the pinned IIP evaluator. Keep commands, geometry, grid,
  filter order and addresses. W3 normally evaluates 0x2D first; W1
  reuses that intermediate via 0x48 and 0x35. This is **not** a
  reread of the separate 1024×576 guest W3 preview; that output stays
  byte-only. With no W3 evaluation, W1 must evaluate the grid itself.
  Reject any other window between the resolved row and W1;
* FHD W1 high bytes written to guest memory, plus a separate suffix
  array. The synchronous diagnostic AVC actually reads the guest pair,
  reassembles the words and deinterleaves C as yuv420p10le. No external
  stream, box scaler, pre-roll or parallel developer in the guest.

These are two **single-generation** software extensions, not addressable
guest ten-bit surfaces or an interpretation of physical pitch 3024.
Require the most recent complete develop for each W1, the last W1 for
each read, exact sample counts and hashes; do not model per-slot suffix
history. W8 has 568,955 quads. 5,343,106 counts byte reads **with
repetition**, not unique locations. W1 has 3,110,400 samples.

## Host factorial controls · both builds

Use the pinned FE55 register dump and verified command tape per build.
Ordinary byte mode equals the original active-byte model on all three
RAW stimuli. Independently compare every word of W8 with the #77
float tap, allowing ±0.0001 code only around half-code rounding as in
the [precision controls](nikon-precision10.md). 709 / 71 / 284
ambiguous sample positions respectively, none outside the interval.
A separate vector area reduction of the reconstructed W8 words matches
the old box implementation exactly. The new route differs on all planes:

| Stimulus | Different from box Y / Cb / Cr | Clear only W8 bit 0 | Clear only W8 bit 1 |
|---|---|---|---|
| Ramp | 274134 / 12269 / 18197 | 977503 / 284715 / 262980 | 1055488 / 185895 / 163890 |
| Chart | 264890 / 83706 / 47910 | 1149372 / 284545 / 299655 | 975327 / 278514 / 257538 |
| Chart RAW XOR 1 | 321783 / 124813 / 63637 | 1146465 / 285096 / 300243 | 985457 / 279098 / 257337 |

Last two columns count changed W1 samples versus that row's unmodified
wide route. Verify that every W8 upper byte stays fixed and **only**
the named bit is cleared. Results are identical across the two host
controls. For the chart pair differing only in RAW bit zero, at sites
with equal standard byte output **and** equal top eight W1 bits,
the changed bit-0 / bit-1 counts are Y 167607 / 74570, Cb 52429 /
16161, Cr 28976 / 10431. A byte-upshift negative cannot do this.

## Guest test

Two builds of the model, not two paths feeding one encoder. The
**route** control selects the latest actual W1 at sync. The **bound**
variant binds the destination before IIP with no AVC address override.
Each uses its own same-boot reference and actual DMA. Re-render the
measured current RAW, high and low W8, W1 and all 6,220,800 encoder
input bytes on the host. A separately built host copy of the same
route checks reproducibility, not independent correctness of its
filter algorithm. Check the original guest's bank transitions, MOV
sample bytes against VCL, FAT, SPS (4:2:0 and both depths 10) and
every independently decoded word. The encoder profile label alone
would be misleading: profile_idc 244 also occurs in the byte arm.

**C1.70 and C1.62 PASS** for guest publication, paused barriers and
exit zero, exact coded PCM duration and two-boundary continuity.
Each arm produced 60/60 and 300/300 distinct post-START samples per
build. The counts below are from the respective runs, not carried
over from the byte model. "W1" counts changed **reads** in route and
changed **destinations** in bound. Bound has zero read overrides.

| Arm | Build | FE | W8 changed | W1 changed | W3 cache / direct W1 |
|---|---|---|---:|---:|---:|
| route / bound | C1.70 | 146–205 | 12 | 45 | 60 / 0 |
| route / bound | C1.62 | 151–210 | 14 | 45 | 60 / 0 |
| route | C1.70 | 146–445 | 69 | 225 | 300 / 0 |
| bound | C1.70 | 146–445 | 123 | 205 | 298 / 2 |
| route / bound | C1.62 | 151–450 | 115 | 206 | 299 / 1 |

In each 300-picture bound run only **54** samples needed neither
address change. Compare equal-length, same-build runs in sample order:
RAW, W8 content including suffix, W1 high and low planes, encoder input
and VCL hashes match across arms. **Not identical traces.** On C1.70
the long runs differ at 64 selected W8 addresses, 91 original W8
addresses and 196 sync timestamps. One must not assume a common
schedule implies equal events or count the route's interventions
as the bound arm's. Neither file-level equality nor an unchanged
allocator is required by the pixel comparison.

First sync 381.531 / 382.339 ms after acceptance. The initial ten
active FEs are not selected; eight selected FEs per long bound run
follow the finish notification. In those runs age is 32.596–32.622 ms
on C1.70 and 34.501–34.527 ms on C1.62. All three independent
[freshness criteria](nikon-active-validator-order.md)
**fail on every C1.62 sample**, exactly one newer RAW at sync.

Each 300-picture file has 480,480 stereo PCM frames (60: 96,096),
no evidence of scene synchronization. One picture hidden by the edit
and CTTS covering only one third persist. No measured hardware
throughput, sensor calibration or physical bit allocation follows.
Next: establish actual stream ownership and packing independently
of these logical address extensions.

## Reproduction

Same isolated build, model, Linux mounts, masters at 0x10020000 and
controls as [active](nikon-active.md#reproduce-privately); no new
firmware addresses. No host model source, tape or precomputed picture
is mounted into the recording guest. Use new output directories.
On the host, control is the same-build verified #100 barrier300
directory, model is pinned upstream qemu, iip the linked hw/arm.

```sh
python3 scripts/check_nikon_word_route.py "$control" --model "$model" --iip "$iip"
# Inside the build container: relink_nikon_wide.py (route) OR
# relink_nikon_combined.py (handoff). Use the respective ELF for capture.
LAB_ACTIVE="$mode" python3 /tools/run_nikon_active.py capture "$build" /master /vendor /out/replay \
  --arm late --observer rec --tone nlog --schedule "$schedule" --end-at "$end"
# Host, add --bound only for handoff
python3 scripts/check_nikon_word_writer.py "$capture" --model "$model" --iip "$iip" \
  --tape "$control/live-route.bin"
```

ELF SHA-256 route `18058bf1bb55f61e7cfc560491c6eff81749bbe5e5f8eb68353adc3510f605cb`,
bound `7df4a6c0234a90a007d454ea3bb27e3d55ab795a6faa70771093f931ef2e4f0e`.

<details>
<summary>Evidence graph · High-precision active IIP with software W8 and W1 extensions</summary>

<!-- research-graph -->
```json
{
  "id": "exp.nikon-word-route",
  "label": "High-precision active IIP with software W8 and W1 extensions",
  "anchor": "nikon-word-route",
  "runs": {"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts": ["scripts/nikon_word_path.py","scripts/relink_nikon_wide.py","scripts/relink_nikon_combined.py","scripts/check_nikon_word_route.py","scripts/check_nikon_word_writer.py","scripts/check_nikon_handoff.py","scripts/check_nikon_active.py","scripts/check_nikon_precision10.py","scripts/check_nikon_live.py"],
  "conditions": "Observed FE55 color, current RAW, 10-bit quantization before byte storage, actual upper bytes and software low bits through the modeled route. Original guest writer.",
  "limits": "Diagnostic extensions, active row selection and lossless software AVC. Not physical W8 packing, measured Nikon transfer, full-resolution demosaic, or hardware recording.",
  "nodes": [
    {"id":"claim.nikon-word-route-low","label":"With W8 upper bytes fixed, removing either W8 suffix bit separately changes all three W1 components in each chart control.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-word-route-box","label":"Replacing the observed modeled IIP with the previous integer area scaler gives the same output words for the tested charts.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-word-route-movie","label":"The software wide active path delivers exact 10-bit decoded samples for all 60 and 300 current generations using the original programmed AVC pair.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"question.nikon-word-route-precision","label":"Which bits, if any, are represented by a physical expanded stream store rather than the software extension?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["claim.nikon-word-route-low","depends_on","claim.nikon-precision10-raw-low"],
    ["claim.nikon-word-route-box","depends_on","claim.nikon-word-route-low"],
    ["claim.nikon-word-route-movie","depends_on","claim.nikon-word-route-low"],
    ["claim.nikon-word-route-movie","depends_on","claim.nikon-handoff-programmed"],
    ["claim.nikon-word-route-movie","supports","question.nikon-depthwriter-filter"],
    ["question.nikon-word-route-precision","depends_on","claim.nikon-word-route-movie"]
  ]
}
```
</details>
