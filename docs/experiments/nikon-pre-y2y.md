# What explains the discrepancy before Y2Y?

<a id="nikon-pre-y2y"></a>
## Question and status

Can the already-observed pre-Y2Y error be explained by an exposure domain,
by where a gain acts, or by the supplied matrix and channel basis? Test
these separately. A fixed ×8 domain should reduce the error if nominal
RAW12/4095 is the wrong comparison scale. If an affine exposure and
pedestal were sufficient for an **exact** match in the declared code units,
independently inverted secants would permit a common slope. A gain relocation
or basis change should restore the output only if corrected **at the
appropriate boundary**.

**C1.70 PASS; C1.62 PASS (decisive regression).** Both runs have identical
six-window RGB bytes, complete plane hashes per arm and decisive metrics.
The affine hypothesis is refuted under the tested mapping. A scale/domain
mismatch explains much of the fixture-to-reference difference numerically,
without establishing a physical exposure scale or an effective N-Log
profile. Gain placement and channel order are distinguishable only with
the stated interventions; no changed build semantics were observed.

## Sources and inputs

Base `352397a`. Use [stage 14](nikon-color-fidelity.md#nikon-color-fidelity)'s
synthetic full-size chart (packed RAW12 SHA-256
`3d7747b1cd12767c366ab34b7b89c32bac9a09c05f794b6cd736d8e7289212b5`),
conditioned RGB/refresh replay and exact ordinary matrix and gain inputs.
No capture, MOV encode or forced recording-path profile is involved. The
first arm is unchanged and matches the prior N-Log RGB planar SHA-256
`3d3fd34fd83bfd667ef95c6ca9184c57f31adc6598585d9e5e62176a19546601`.
The remaining arms intentionally replace both Y2Y and Y2C with unity to
read the model's pre-gain signal through the same 8-bit encoding. The
unmodified pinned C output separately checks all three full-frame planes
against the existing independent array predictor; zero half-code ties.

| Build | EG master SHA-256 | RGB chooser / upload store, runtime |
| --- | --- | --- |
| C1.70 | `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` | `0x1036DD70 / 0x1036EBD2` |
| C1.62 | `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` | `0x1036D574 / 0x1036E3D6` |

EG base `0x10020000`; subtract it for file offsets. The
[stage-13 card](nikon-color-revisions.md#color-revisions) records the source
and load assumptions of the conditioned call. Each build replays the
chooser/refresh and verifies the six windows against the original uploads
and the four stock-ROM gain hashes before deliberate substitutions.
[Baeyens/qemu-expeed main at 663416a2eebf](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/mipu_model.c#L323-L438),
`mipu_job_from_regs` / `mipu_model_develop`, body SHA-256
`382c2c69925c40a2e9d428a23c6be54e34a926e070869a1eac5fd7301c771e72`;
two unchanged headers checked by [`compile_probe`](../../scripts/color_bench.py).
All register offsets below are relative to the modeled register block.

Document: [Nikon N-Log v1.0.0, §§2–3](https://download.nikonimglib.com/archive4/WWuOR00CGNjC04dNyIW74y9tBN58/N-Log_Specification_%28En%2901.pdf)
PDF SHA-256 `037f4dbd8bce2e63b17e3400588131e4b3a17c12fe058320b30de17a907715b4`;
[`nlog_code`](../../scripts/check_nlog_tables.py) source SHA-256
`38a9ca0275a2a10f3f8f79823e03687f6804670b6434effc763653a115aabf11`.
This deliberately compares `NLog(x) / 1023 × 255` to continuous model Y
in full-range code units; the division is not a transport-range claim.

<a id="nikon-pre-y2y-exposure"></a>
## Exposure domain and an affine counterexample

`emulated`. Keep the ROM tables unchanged. Use the fixed ×1 and ×8 domains
already enumerated in `check_nlog_tables.candidate_tables`; do not fit
coefficients to the chart. The inverse check below uses **C's quantized
Y**, not regression on the continuous predictor.

| Reflectance assigned to code `r` | RAW737 predicted ref. Y | Model pre-Y2Y Y | Model minus ref. | 4096-code RMS / peak |
| --- | ---: | ---: | ---: | ---: |
| `r/4095` | 92.731 | 165.266 | +72.535 | 73.037 / 76.169 |
| `8r/4095` | 167.925 | 165.266 | −2.659 | 2.254 / 2.813 |

Invert the named comparison of each observed 8-bit Y bin (±0.5 code)
through Nikon's forward branches. Omit endpoint bins and any bin that
could intersect the join at 0.328. For RAW pair `(a,b)`, the minimum
necessary affine slope is `(x_b,low − x_a,high) / ((b−a)/4095)` and the
maximum reverses the endpoints. This cancels any intercept. On all
admissible bins the `3793→3995` witness forces scale **≥7.890858** while
`0→2` forces **≤4.721278**. Removing RAW codes below 1024 and widening each
bin by another 0.05 code still gives incompatible **≥7.785960**
(`2925→3995`) and **≤7.622542** (`1048→1558`). This rejects exact
`x = a·r/4095 + b` in these code units; it does not select a nonlinear
sensor mapping, another code transform or a missing physical setting.

**Positive and negative controls.** Replace only the RGB tables with
Nikon's formula at the 205 model knot positions, `x=index/(4×4095)`,
encoded Q15, with the same curve in all six windows. At RAW737 the pinned
C returns 93 vs the continuous 92.731; maximum error is 0.506561 code over
all 4096 samples. The model's sampled/interpolated LUT need not match the
direct formula at exact rounding boundaries; allowing the same additional
0.05 code admits scale 1 in `[0.998571, 1.001268]`. Comparing that control
to the wrong ×8 domain instead yields RMS 75.238. This proves the
comparator can recognize a known mapping, not that Nikon uses the
injected payload, normalization or code packing.

<a id="nikon-pre-y2y-placement"></a>
## Gain placement and color-space correspondence

`static`, `emulated`. The tested C computes
`max((4·RAW + pre)·site_gain + post, 0)`, then Q10 primary matrix,
then subtracts the tone-index offset, indexes RGB tables, applies Q9 YCC
and only then Y2Y/Y2C. Equal output on neutrals alone does not determine
where a gain acts or the primaries. Two independent full-plane controls:

- **Site vs primary gain.** Borrow only the cold Off numeric offsets
  (pre −1008, post +300, tone 270), not its RAW, gain or effective
  profile. At Q8 site gain 128, post +300, identity Q10, gray is Y125.
  Moving the half-gain to Q10, leaving +300 at the site, wrongly halves
  that pedestal: Y119, 3,714 ramp Ys change (max 36). With Q8 unity
  and post +600 feeding Q10 half-scale the result is byte-identical to
  the half-site arm in all planes. This is equal affine composition,
  not evidence identifying which control a native profile programs.
- **Channel basis and YCC.** Swap R/G in the same RAW quads and undo it
  in the Q10 primary matrix (`+0xb00`) before RGB lookup: all three
  planes are byte-identical to the unity-gain baseline. Moving the undo
  swap into the Q9 YCC columns (`+0xb64`) cannot commute with the
  different green and red LUTs: ramp Y/Cb/Cr change in 17/69/66 samples
  (max 1/3/6); only one of the twelve color patch Ys changes by one,
  no patch C changes in that arm. Separately derive linear-Y weights
  `(0.262700, 0.677998, 0.059302)` from Nikon §3 BT.2020 primaries and
  D65. A diagnostic non-constant-luminance Q9 YCC projection with exact
  row sums 512/0/0 has luma row `[135,347,30]`, unlike supplied
  `[200,313,−1]`. It leaves gray Y165, changes seven ramp Ys by only 1,
  and changes Y, Cb and Cr on all twelve patches (max 25/64/45). This is a
  controlled projection, not a sensor-to-BT.2020 matrix or a measured
  Nikon YCC encoding.

**First missing transition (`unverified`).** No same-generation witness
links known scene reflectance and primaries through RAW black/white and
linear gain into a live, recording-path N-Log primary/RGB/YCC/gain
commit. The trace supplies conditioned RGB uploads, not that transition;
chart RAW and the ordinary matrix are substitutions. Testing the native
pipeline would require that link before following the result to AVC.
The fixture cannot settle actual scene scale, black level, profile
matrix, physical Y2Y, HDMI transport, or camera behavior.

## Reproduce

From the repository root, with the existing analysis Python and exact
local inputs above. Supply `$old` as a directory containing
`mipu_model.c`, `mipu_model.h`, `mipu_regs.h` from the pinned commit's
`qemu/` tree; use the local `$spec` PDF and extracted `$m170`/`$m162`.

```sh
"$py" -B -m unittest discover -s tests -p test_nikon_pre_y2y.py
"$py" -B scripts/check_nikon_pre_y2y.py --old "$old" --nikon-spec "$spec" \
  --master-170 "$m170" --master-162 "$m162"
```

The local two-build JSON `work/pre-y2y/results.json` has SHA-256
`bd659f03ddc1046955423367eff31402d92576ec7188188e9b36f006edd81f81`.
Keep the firmware, raw inputs and vendor checkout private. Deliverables:
this card and graph relations, STATUS, `scripts/check_nikon_pre_y2y.py`
and `tests/test_nikon_pre_y2y.py`.

<details>
<summary>Evidence graph · pre-Y2Y exposure and coordinate controls</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-pre-y2y",
  "label":"Pre-Y2Y exposure domain, gain placement and color coordinates",
  "anchor":"nikon-pre-y2y",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_pre_y2y.py","scripts/check_nikon_color_fidelity.py","scripts/check_nikon_rgb_route.py","scripts/check_nlog_tables.py","scripts/color_bench.py"],
  "conditions":"Synthetic RAW12, conditioned Nikon RGB, unchanged 663416a2 model, explicit unity Y2Y/Y2C to observe the pre-gain output.",
  "limits":"Not a calibrated RAW-to-reflectance or RAW-to-BT.2020 conversion, native N-Log commit, capture, or physical encoding claim.",
  "nodes":[
    {"id":"condition.nikon-pre-y2y-synthetic","label":"Same synthetic RAW12 ramp and patches; fixed code comparison and diagnostic register substitutions."},
    {"id":"claim.nikon-pre-y2y-affine","label":"An exact affine reflectance scale and pedestal suffices for the conditioned pre-Y2Y neutral ramp in the named full-range code units.","anchor":"nikon-pre-y2y-exposure","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-pre-y2y-placement","label":"Compensated site-to-primary half-gain and pre-RGB basis restoration are exact; uncompensated placements differ.","anchor":"nikon-pre-y2y-placement","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"question.nikon-live-color-basis","label":"Which RAW-to-linear color basis and live N-Log RGB/matrix/gain commit apply to a matched recording-path generation?","anchor":"nikon-pre-y2y-placement","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.nikon-pre-y2y-affine","depends_on","claim.nikon-gray-quantization"],
    ["claim.nikon-pre-y2y-affine","depends_on","claim.nikon-transfer-fit"],
    ["claim.nikon-pre-y2y-affine","limited_by","condition.nikon-pre-y2y-synthetic"],
    ["claim.nikon-pre-y2y-placement","limited_by","condition.nikon-pre-y2y-synthetic"],
    ["question.nikon-live-color-basis","depends_on","claim.nikon-pre-y2y-placement"]
  ]
}
```
</details>
