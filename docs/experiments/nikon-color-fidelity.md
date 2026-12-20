# What explains the nominal 18% gray discrepancy in the Nikon color fixture?

<a id="nikon-color-fidelity"></a>
## Question and prediction

At fixed RAW12 input and unchanged conditioned RGB uploads, does an
isolated normalization, exposure-order, matrix, RGB interpolation,
gain-table, or output-code substitution account for the difference between
model N-Log Y and the Nikon forward curve? If the gap were quantization or
only transport range, it would not already exist before Y2Y and 8-bit
encoding. If it were only Y2Y, making that gain unity would close the gap.
Separately ask whether the pinned developer reproduces exact Y and C from
same-generation **cold Off** register and RAW witnesses without substituting
any array or coefficient.

## Inputs and provenance

Base `b4f4902`, EG load base `0x10020000`. See the
[revision card](nikon-color-revisions.md#color-revisions) for both extracted
master SHA-256 values, per-build runtime chooser/store addresses and
verified gain-ROM inputs (subtract the base for file offsets). The
[original RGB chooser/refresh replay](nikon-documented-behavior.md#nikon-ramp)
provides the six hash-verified upload windows for each arm. The normalized
triples, supplied snapshot and refresh, synthesized auxiliary records and
separate original calls remain conditioned. No master or keys are exported.

- Main reference: `b07f9469bc64d0ab92126c3760d50a9f463cfefd`,
  [`nlog_code`](../../scripts/check_nlog_tables.py), source SHA-256
  `38a9ca0275a2a10f3f8f79823e03687f6804670b6434effc763653a115aabf11`.
  The hash-pinned [Nikon N-Log specification v1.0.0, §2](https://download.nikonimglib.com/archive4/WWuOR00CGNjC04dNyIW74y9tBN58/N-Log_Specification_%28En%2901.pdf)
  has SHA-256 `037f4dbd8bce2e63b17e3400588131e4b3a17c12fe058320b30de17a907715b4`.
  Apply its unrounded forward formula to `raw/4095 × 2^EV`, with no
  fitting, treating that mapping only as a hypothesis. For HLG, STANDARD
  and NEUTRAL the values below are model controls, not errors against a
  documented target for those modes.
- Model from Arne Baeyens, qemu-expeed main, `mipu_job_from_regs` and
  `mipu_model_develop` at
  [663416a2eebf9ea67c6e4fd3bfe5e05606525975](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/mipu_model.c#L323-L438)
  and
  [2a29e303ead1888c52a3b2e3fcb9c70c4cb2e209](https://github.com/abaeyens/qemu-expeed/blob/2a29e303ead1888c52a3b2e3fcb9c70c4cb2e209/qemu/mipu_model.c#L323-L438).
  Keep each C body and both headers on the [registered hashes](../../scripts/check_y2c_order.py).
  Hold the older pin fixed for chart contrasts. Change the C body only in
  the explicit Y→C order control, not between picture modes.
- Use the existing full FHD `target()` fixture; packed RGGB12 SHA-256
  `3d7747b1cd12767c366ab34b7b89c32bac9a09c05f794b6cd736d8e7289212b5`.
  The decoded model layout is 8-bit Y/Cb/Cr 4:2:0. Quad-space coordinates:
  the 18% RAW code 737 is `(225,501)` in the all-code ramp and repeated as
  exposure patch 8 at `(680,220)`; the luma coordinate is twice each quad
  coordinate. Full ramp `x=0…511, y=500…507`; gradient `y=180`, 960
  samples; 12 color and 12 exposure-patch centers at `x=40+80j`, on
  `y=300` and `y=220`. That chart is **not** the cold sensor-bars fixture.

<a id="nikon-color-gray"></a>
## 18% gray and one-variable controls

`emulated` · **C1.70 PASS; C1.62 PASS (decisive replay).** C1.70 explores
four RGB payloads at −1, 0, +1 EV. C1.62 repeats all 0 EV observations and
both non-unity exposure-order controls for N-Log; overlapping outputs and
metrics agree byte-for-byte. EV changes uniform Q8 site gain 128/256/512
at fixed RAW. The stage-13 conditional MOV plane SHA-256 values reappear
at 0 EV. No new MOV was encoded in the chart check. Full-frame comparison
of the pinned model to the independent numerical predictor had zero
sample errors in the recorded arms, including no ambiguous half-code ties.

| EV | STANDARD / NEUTRAL | N-Log RGB | HLG RGB | Nikon N-Log Y, full | N-Log Y−Nikon, full |
| ---: | ---: | ---: | ---: | ---: | ---: |
| −1 | 80 / 80 | 205 | 232 | 74.570 | +130.430 |
| 0 | 132 / 132 | 228 | 249 | 92.731 | +135.269 |
| +1 | 188 / 188 | 243 | 255 | 116.092 | +126.908 |

For RAW737 at 0 EV the widened index is 2948. With N-Log RGB, Q15 21237
and unit-sum neutral YCC give **165.266 full-range Y before Y2Y**, already
**+72.535** above Nikon. Y2Y ×1.379242 adds **62.676** to 227.942;
rounding adds **0.058**. No clipping acts at this gray. Removing Y2Y
leaves Y165 and 73.04 codes RMS error on the 4096-code ramp. The reference
only mapped to nominal legal 16–235 gives Y95.640 vs model Y228;
applying nominal legal mapping to **both** gives Y95.640 vs 212. The
full-range 0 EV ramp RMS is 118.04; the corresponding both-legal RMS
is 101.46. No tested single-variable control identifies a calibrated
reflection scale or yields the Nikon transfer.

| One diagnostic factor at 0 EV unless noted | Result vs N-Log model Y/C |
| --- | --- |
| RAW black declared 64, then stretch to same white; separately white 3840 at black 0 | Gray Y226 / Y230. Black moves 1,713 ramp Y samples (up to 90); white moves 3,004 (up to 4). Both are chosen inputs, not measured levels. |
| Positive +64 RAW12-equivalent site offset before vs after gain | Same Y230 at unity (and equal planes); pre/post Y208/211 at −1 EV and 245/244 at +1. Host-only after-RGB exposure yields Y113/228/255 instead of 205/228/243, with identity at unity and a different ramp elsewhere. |
| Site white balance R/G/G/B = 288/256/256/224 times EV; separately row-sum-one primary matrix and nominal BT.709 Q9 YCC | WB makes gray 229/121/133. Primary control leaves all neutral ramp triples intact but changes eight of 12 patch Ys (max 85). Alternate Q9 YCC changes only 20 neutral ramp Ys by one code but all 12 patch Ys (max 68). |
| RGB knot hold; separately unrounded linear RGB interpolation (host only) | Neither moves gray Y228. Hold changes 1,125 ramp Ys by up to 5; dropping internal rounding changes 7 Ys by one. |
| Unit Y2Y; separately flat Y2C and alternate pin | Flat Y2C and alternate pin leave all ramp/patch Ys identical while moving chroma. Alternate pin moves Cb by up to 20 on eight chart patches and Cr by up to 20 on six. Unit Y2Y or flat Y2C separately cancels the pin difference. |
| Final floor, nominal legal encoding, hard clamp at nominal legal endpoints (separate host controls) | Gray Y227 / 212 / 228. N-Log ramp has 797 Y255 samples but only 633 continuous predictions above 255 (rounding RMS 0.26367 against clipped signal). HLG override: gray Y249 and 2,901 upper rail hits, 2,823 predicted overrange; STANDARD/NEUTRAL: no upper rail hits nor upper overrange. |

**Model signedness result, common to both pins.**
Only the pre-site field uses `MIPU_GETS`. Both pins use unsigned
`MIPU_GET` for post, reading 0xff00 directly as 65280 into `uint16_t rggb_out_offset[4]` in the pinned job header. A diagnostic
`0xff00` (intended −256 in the widened domain) instead saturates **all**
Y samples, including gray Y255. Signed pre-offset gives gray Y225;
the host signed-post alternative matches signed-pre at unity and misses
3,363 of 4,096 actual post-offset ramp Ys. Positive pre/post controls
agree at unity, discriminating placement from the unsigned interpretation.
A separate 2a29e303 run of the same two `site_offset(..., -256)` arms with
`execute` reproduced Y225/Y255 on both builds (local JSON SHA-256
`6f6340377f3ae867823c527dcd061da7e0c7447e6a18eb0c05e1c59cc895fae7`).
Do not infer physical register signedness from this software behavior.

<a id="nikon-color-cold-replay"></a>
## Cold Off: original developer versus captured inputs and planes

The cold bytes are not a continuation of the chart. The companion
[observer patch](../../patches/nikon-fidelity.patch) on the 663416a2
board with the registered #50/#59 inputs (local QEMU ELF SHA-256
`bf7d0e2dd8a624f0c53dbf3acff18011e93f180e7bbe999e3fcdcf283a8de5ae`) captures one complete
0x6000 register image at develop and 3,459,520 bytes of modeled frontend
RAW (pitch 3040). Join `VF job`, `BY fe` and `PX raw`/`PX dev` at the
same timestamp and preserve both RAW and developer generation IDs. The
compared FE reads cover 3,435,200 bytes with zero errors for each fixture.
The host independently recreates the pinned C job and changes only the
modeled output routing to tight local buffers, as in the cold developer:
2014×1130 Y, 2014×565 interleaved C, crop `(4,4)`, RAW12. Require byte
identity and logged register/RAW/Y/C SHA-256 before accepting a match.

`emulated` · **C1.70 PASS; C1.62 PASS**, every Y/C byte on RAW generations
4, 11, 26, 48 (develop generations 7, 14, 29, 51). Changing only Y←R
coefficient bit 9 (`+0xb64`) changes 655,724 / 655,220 / 655,560 / 655,724
Y bytes on C1.70 and 2,275,820 on each C1.62 generation. Every swap with
the next captured RAW, at fixed registers, also misses the recorded planes.
Active RGB bank 0 and four gain ROM hashes match the ordinary fixture, as
do the primary and YCC coefficients and weights. Unlike the
fixture, the cold job has all six RGB windows on the ordinary base curve,
Q8 site gains 884/512/512/684 (R/Gr/Gb/B), pre-site offsets −1008, post-site
+300 and a tone offset of 270. The named register windows match between
builds, but the captured RAW differs. The different Y spans (14…255 vs
3…247) therefore do not demonstrate changed developer semantics or matched
exposure. No cold gray is compared to the chart's 18% reference.

The first remaining transition for **native profile fidelity** is a matched
source generation and effective profile leading to a live, recording-path
RGB/matrix/gain commit for the profile in question, then traced to the
same AVC input. Cold **Off** develop replay identifies neither a live
N-Log/HLG render nor the physical relationship between sensor exposure
and reflectance. Do not infer native log/HLG recording, hardware YCC,
clipping thresholds, HDMI packing or a firmware change from these controls.

## Reproduce

```sh
"$py" -B -m unittest discover -s tests -p test_nikon_color_fidelity.py
"$py" -B scripts/check_nikon_color_fidelity.py \
  --old "$old" --new "$new" --nikon-spec "$spec" \
  --master-170 "$m170" --master-162 "$m162" > work/color14/fidelity.json
"$py" -B scripts/check_nikon_color_fidelity.py --old "$old" \
  --cold-log "$log" --cold "$bundle_dir"/develop-{4,11,26,48}.bin
```

Chart JSON SHA-256 `e8831bc375f7e59f12bd75b8240107125f8b97b421e69949e04a145c80f11659`.
Cold replay JSON: C1.70 `38090e11c6e2ec0406bdf4eda4a27039969518375315d2f8de47b433cf375baa`;
C1.62 `c00b53ff68ed92f0d60a95052d36cbc75911897c6999b83b5c766d0785bbcb43`.
Host arm64, Python 3.9.6 / NumPy 2.0.2 / Unicorn 2.1.4, Apple clang 21
C11 `-O2`. Model pins, documentary formula, master hashes, measured outputs
and diagnostic substitutions are separate in the report. Keep full cold
logs, register dumps, firmware and recorded media local.

<details>
<summary>Evidence graph · 18% gray decomposition and cold Off develop replay</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-color-fidelity",
  "label":"18% gray decomposition and cold Off develop replay",
  "anchor":"nikon-color-fidelity",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_color_fidelity.py","scripts/check_nikon_color_revisions.py","scripts/check_nikon_rgb_route.py","scripts/check_nlog_tables.py","scripts/check_y2c_order.py","scripts/color_chart.py","scripts/color_bench.py"],
  "conditions":"Chart: original conditioned profile uploads and unmodified pinned C; explicit single-factor controls at known RAW codes and exposure gains. Separate cold Off job capture and tight byte replay.",
  "limits":"Not a calibrated RAW-to-reflectance map, live N-Log or HLG render, physical decoding/range/packing claim, or new internal 10-bit result.",
  "nodes":[
    {"id":"condition.nikon-color-unfitted","label":"Use synthetic RAW12/4095, fixed RGB uploads, relative site gain and named comparison range without fitting."},
    {"id":"claim.nikon-gray-quantization","label":"Quantization, output range or Y2Y alone accounts for the tested 18% N-Log discrepancy.","anchor":"nikon-color-gray","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-model-post-offset","label":"Both pinned models decode post-site as unsigned; 0xff00 saturates Y in the test.","anchor":"nikon-color-gray","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"condition.nikon-cold-color-input","label":"Cold Off bars from the modeled frontend; same-job live register snapshot with only host output routing substituted.","anchor":"nikon-color-cold-replay"},
    {"id":"claim.nikon-cold-develop-replay","label":"Same-generation cold Off register and RAW witnesses reproduce tight Y and interleaved C in the pinned developer.","anchor":"nikon-color-cold-replay","evidence":["emulated"],"hypothesis":"supported"}
  ],
  "edges":[
    ["claim.nikon-gray-quantization","depends_on","claim.nikon-transfer-fit"],
    ["claim.nikon-gray-quantization","limited_by","condition.nikon-color-unfitted"],
    ["claim.nikon-model-post-offset","limited_by","condition.nikon-color-unfitted"],
    ["claim.nikon-cold-develop-replay","depends_on","claim.nikon-cold-join"],
    ["claim.nikon-cold-develop-replay","limited_by","condition.nikon-cold-color-input"]
  ]
}
```
</details>
