# Can this bench detect a chroma-only change through a diagnostic MOV?

17 December 2026 · [Compact results](color-bench.json) ·
[Runner](../../scripts/color_bench.py) · [Chart and measurements](../../scripts/color_chart.py)
· [C client](../../scripts/color_bench_probe.c) · [Tests](../../tests/test_color_bench.py)

<a id="color-question"></a>
## Question and prediction

**C1.70 PASS.** This is an instrument check, **not** a pair of effective
picture profiles. Can a known change in Y2C evaluation order be detected
on individually identified images, separately at the model output and
after a lossless diagnostic encode? With identical RAW bytes and uploaded
tables, expect equal Y but different Cb or Cr. Each model must match its
own independently computed response; decoding must preserve every
sample. A repeated picture, a chroma-only edit and a wrong transfer
function must fail different checks.

<a id="color-method"></a>
## Scope and pins

Base `fecdbb97563d5ed1d241bc97895e6ab6e9f64805`. Use the
[C1.70 EG master](mipu-avc-frame-identity.md#inputs-and-method)
`eg1850_mas_01700` SHA-256
`bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4`.
The [#43 register fixture](mipu-y2c-order.md#y2c-method) executes the
original Thumb upload chooser/store at `1036DD70 / 1036EBD2` (runtime,
subtract load base `10020000` for file offsets). Only the **ordinary**
snapshot of the [bank fixture](../../scripts/check_tone_bank_pixels.py)
enters this run. Supplied RGB tables, ordinary gains, identity primary
and RGGB gains, zero offsets, synthetic addresses and full-frame geometry.
No effective selector change, observed live gains, full-machine QEMU,
IIP, stock encoder, guest writer or camera. No C1.62 result here.

Arne Baeyens, qemu-expeed main, `mipu_job_from_regs` and
`mipu_model_develop` at
[663416a2eebf9ea67c6e4fd3bfe5e05606525975](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/mipu_model.c#L323-L438)
and [2a29e303ead1888c52a3b2e3fcb9c70c4cb2e209](https://github.com/abaeyens/qemu-expeed/blob/2a29e303ead1888c52a3b2e3fcb9c70c4cb2e209/qemu/mipu_model.c#L323-L438).
Compile each original C source and its two headers separately against
the [same enforced hashes as #43](../../scripts/check_y2c_order.py).
The local probe checks every RAW row read and Y/C row written. The
older model indexes chroma gain with mapped luma; the newer one uses
pre-gain luma. **Never combine these pins in a profile comparison.**

## Chart and measurement contract

51 distinct frames per polarity. Use 1-based positions **1, 13, 25, 37,
49** from the [prior guest](avc-w8-unshifted.md#unshifted-result), not
a claim that scene turn 11 there equals chart ordinal 1. Each 1920×1080
frame consists of 960×540 RGGB quads. Linear RGB codes 0…4095, two
little-endian 12-bit samples per three bytes, pitch 2880. Inversion is
`4095−x` over the entire input, including the marker. Unpack and
compare before interpreting the five selected inputs.

| Full-resolution Y rows, inclusive | Input, left to right |
| --- | --- |
| 0–119 | 16 cells, each 120 px wide: eight ordinal bits LSB first, then complements. Require two separated levels, correct cells, polarity and ordinal. |
| 120–279 | 12 equally spaced neutral steps from 0 to 4095 |
| 280–439 | 960-step linear neutral gradient, 0 to 4095 |
| 440–599 | 18% × 2^EV, EV −8…+3; last step capped at source white |
| 600–759 | R, G, B, C, M, Y at the rails, then six chromatic midtones; exact triples in `color_chart.COLORS` |
| 760–919 | Low-contrast neutral shadow steps, 0 to 88 by 8 |
| 920–1079 | 3800, 3900, 4000, 4048, 4072, 4080, 4084, 4088, 4090, 4092, 4094, 4095 |

**Expected response.** RAW is not YCbCr. Compare the observed 8-bit
4:2:0 planes to a separate float64 calculation. For this fixture only,
index each active RGB table at `4 × RAW12` on the nonuniform
[205 knots](../../scripts/fit_tone_model.py), round interpolated words
half up, normalize by 32768, apply the fixture's signed Q9 YCC matrix,
interpolate the two selected A gains at 257 Q12 knots and apply the
specified Y2C order. Use full-range `255 × signal + (0,128,128)`, clamp
then round half up. The independent firmware-free control uses
`sqrt(RGB/4095)` and the host Q9 matrix, not a Nikon tone function.

**Local output.** Each `.raw12` and `.nv12` file contains the five
selected frames in order; each frame is 3,110,400 bytes in **either**
layout. NV12 means Y then Cb/Cr, both pitch 1920. Each software MOV
contains all 51 pictures. FFmpeg libx264 QP 0, full-range flag, 25/1,
no B frames, no scene cuts, GOP 12, 2.04 seconds. Check actual type-5
NAL positions, not just key flags. Decode the native 8-bit pixel format
without a range conversion, ignoring edits. Verify every decoded planar
SHA-256 against its independently saved pre-encode hash. The timing
here is supplied, not a guest-clock estimate.

`measurements.json` keeps separate plane and decoded records at each
of the five positions, each with a whole-frame row, ID band, gradient
and 60 individual patches. Per Y/Cb/Cr: count, min, max, sparse exact
histogram, mean, endpoint counts, predicted below/above-range counts,
bias and RMS to the clipped continuous reference, expected quantization
RMS, unequal count and peak error to rounded codes. Chroma vector MAE
is mean Euclidean Cb/Cr error in codes, not a perceptual ΔE. Endpoint
hits alone do not prove clipping. The compact public record keeps
frame-one statistics, hashes and the per-frame revision difference;
sequence hashes cover all 51 ordered planar SHA-256 hex strings.

<a id="color-result"></a>
## Results and limitations

`emulated` · Four model streams, each with 51 distinct spatial IDs.
All **204/204** decoded pictures match their pre-encode inputs. The
20 selected frames match all three independently predicted code planes
before and after encoding. The two host-only controls separately pass
102/102. Each cell below is **changed samples / peak absolute code
difference per selected frame** between model pins. All five positions
give the same counts; no pooling across revisions or polarities.

| Input | Y (2,073,600) | Cb (518,400) | Cr (518,400) |
| --- | ---: | ---: | ---: |
| Direct | 0 / 0 | 44,800 / 8 | 32,000 / 14 |
| Inverse | 0 / 0 | 51,200 / 8 | 32,000 / 5 |

Direct Y spans 0…244. The gradient occupies 242 codes. The twelve
shadow means are 0,3,5,7,9,11,13,15,17,19,21,23. Near white, twelve
distinct inputs compress to 241…244 without reaching code 255. The
old direct output has 192,320 Y zeros but only 25,600 predicted
negative Y values. Its Y/Cb/Cr RMS rounding errors are
0.302117/0.091535/0.054831 codes. No claim about sensor noise, actual
headroom, dynamic range, supported profile or physical color accuracy.

**Negative controls.** A +3 change in an 8×8 Cb patch changes 64 Cb
samples and zero Y/Cr, and a linear expectation fails on the square-root
output. Replacing frame 25 by 13 is rejected from the spatial code,
not the filename. A matching Y plane does not license a pin change.
This extends the small #43 sensitivity check, **not** its open question
about measured live gains and the same guest IDR.

**Next.** Only after separately observing effective profile selection,
use identical sources, model revision, gain provenance, geometry and
range. Record RAW generation, active and consumed tables, W1, actual
AVC reads and unedited decoded IDRs as separate evidence. Reject missing
or stale marks. Do not equate this software path to any of those joins.

## External delta · 17 December 2026

Compared default heads and recent discussions against the
[16 December ledger](mipu-y2c-order.md#y2c-external) and the [safety
source list](../safety/EXTERNAL_EVIDENCE.md). No later default-branch
code for qemu-expeed, xioi, xtd1145's lab or the Z6 II firmware tools.
In particular the pinned [AVC model](https://github.com/abaeyens/qemu-expeed/blob/2a29e303ead1888c52a3b2e3fcb9c70c4cb2e209/qemu/expeed6_h264.c)
did not acquire a new prediction path in this interval. Two other-body
changes are leads, not code or constants imported into this bench:

* **RealCaCl2 / WonderLantern Z30 C1.20 project, main**:
  [`c347ad5a`, `_pool_and_load_asm`](https://github.com/WonderLantern/wonder-lantern-z30/blob/c347ad5acc3755b210b30b2067a0dbfc4fdee95f/src/z30_extensions/features/photo/photo_lut.py#L1635-L1639)
  changes work distribution after the worker's last card read. It
  does not measure video transfer on a Z6 II. HaiBooLang's [issue 94](https://github.com/WonderLantern/wonder-lantern-z30/issues/94)
  at [`634bf9bf`](https://github.com/WonderLantern/wonder-lantern-z30/tree/634bf9bff1477b785c1ffbc9bf2add17945eb9ca)
  reports offline experiments and a proposed base-profile comparison.
  Unknown on the Z6 II: the original input response before any
  downstream fit and whether distinct highlights already map to one code.
* **JKWTCN / Z7 II 1.70-r5 project, main**:
  [`ce6c149d`, photo LUT documentation](https://github.com/JKWTCN/z7ii-extensions/blob/ce6c149ddd1983b8d73b744717296a0639e6563c/docs/3d-lut.md#L77-L90)
  distinguishes an approximate preview from pre-JPEG processing.
  Reported still timing is not reproduced here. Compare preview and
  recorded branches separately on the same marked Z6 II frames, not
  by assuming that a change on one reached the other.

<a id="color-replay"></a>
## Reproduce

macOS arm64, Python 3.9.6, NumPy 2.0.2, Unicorn 2.1.4, Apple clang 21
C11 `-O2`, FFmpeg and FFprobe 6.0 with libx264. No camera or network.
Output directories may be absent or contain an identical run, never
overwritten on a mismatch. Public default checks the compact witness
and synthetic controls; it does not pretend to have rerun the model.

```sh
"$py" scripts/color_bench.py
"$py" -m unittest discover -s tests -p test_color_bench.py
"$py" scripts/color_bench.py --out work/analysis/host-control
dir=work/analysis/color-bench
"$py" scripts/color_bench.py --out "$dir" --old "$old" --new "$new" --master-170 "$master170"
"$py" scripts/color_bench.py --measure "$dir/663416a2-direct.mov" --format mov \
  --transfer 663416a2 --master-170 "$master170" > "$dir/direct-check.json"
"$py" scripts/color_bench.py --measure "$dir/2a29e303-inverse.nv12" --format nv12 \
  --transfer 2a29e303 --inverse --master-170 "$master170" > "$dir/inverse-check.json"
```

Use the two source directories from [#43](mipu-y2c-order.md#y2c-method).
For any separate aligned stage, `--measure` accepts a five-frame or
51-frame tight `nv12`/`yuv420p` dump, or a 51-sample H.264 MOV with
the above IDR order and no B pictures. The requested transfer is an
**expected** response, not inferred provenance. Nonzero residuals
are reported, not discarded. No provision for 10-bit or padded dumps.

<details>
<summary>Evidence graph — color measurements</summary>

<!-- research-graph -->
```json
{
  "id":"exp.color-bench",
  "label":"Full-HD RAW12 chart through two separate MIPU revisions and software MOV checks",
  "anchor":"color-question",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}},
  "scripts":["scripts/color_bench.py","scripts/color_chart.py","scripts/fit_tone_model.py","scripts/check_tone_bank_pixels.py","scripts/check_y2c_order.py","scripts/analyze_frame_producer.py","scripts/fw_inspect.py","scripts/w8_recorded_mov.py"],
  "conditions":"Synthetic 1920x1080 RGGB12, ordinary C1.70 uploads, two pinned MIPU developers, direct and inverse. Separate full-range 8-bit lossless software encode and independent chart response.",
  "limits":"Not a full guest or a matched profile comparison. No live gain, real encoder, hardware ordering, 10-bit or camera calibration claim.",
  "nodes":[
    {"id":"condition.color-bench-standalone","label":"Original upload code with supplied ordinary tables. Measure the two developers separately; the downstream encoder is diagnostic libx264.","anchor":"color-method"},
    {"id":"claim.color-bench-chroma","label":"All five direct positions preserve Y across model revisions but change 44800 Cb and 32000 Cr samples each. Inverse changes 51200 Cb and 32000 Cr.","anchor":"color-result","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.color-bench-decode","label":"All 204 generated pictures from the two model revisions and both polarities decode to the pre-encode planes. Selected IDRs pass spatial and per-code checks.","anchor":"color-result","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"question.color-bench-profile","label":"With an independently confirmed effective profile, which of the matching RAW, consumed-table, W1, AVC-read and decoded stages first differs?","anchor":"color-result","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.color-bench","depends_on","exp.mipu-y2c-order"],
    ["exp.color-bench","depends_on","exp.avc-w8-unshifted"],
    ["claim.color-bench-chroma","depends_on","claim.mipu-y2c-revision"],
    ["claim.color-bench-chroma","limited_by","condition.color-bench-standalone"],
    ["claim.color-bench-decode","limited_by","condition.color-bench-standalone"],
    ["question.color-bench-profile","depends_on","question.mipu-y2c-live"]
  ]
}
```

</details>
