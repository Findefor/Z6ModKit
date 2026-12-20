# Does the RAW12 color result survive a MIPU revision change?

<a id="color-revisions"></a>
## Question and prediction

Keep the [#54 RAW12 scene and conditioned RGB windows](nikon-documented-behavior.md#nikon-color)
fixed. Change only the [#53 model](color-bench.md#color-method)'s Y→C lookup
order. If the order matters, Y should match but Cb or Cr should differ,
first at MIPU and then at the conditional MOV. Flatten the C gain or make
Y gain unity: either removes the ordering distinction. Separately test
whether the name of the N-Log override establishes Nikon's actual
transfer with this input scale or any of the explicit exposure/range
controls.

## Inputs and stage boundaries

Base `11b74d3da6310f1b48655169c0d30cec28f53d14`. Load each extracted
EG master at `0x10020000`. The input hash, not the filename, identifies the
extracted module before replay. Addresses below are runtime hex; subtract
the base for file offsets.

| Build / module | Master SHA-256 | RGB upload chooser / store | Lower MIPU START |
| --- | --- | --- | --- |
| C1.70 / `eg1850_mas_01700` | `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` | `1036DD70 / 1036EBD2` | `1036C108` |
| C1.62 / `eg1850_mas_0162a` | `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` | `1036D574 / 1036E3D6` | `1036B90C` |

- **Original fragments:** repeat the [snapshot/reader/chooser trace](nikon-documented-behavior.md#nikon-ramp)
  on the respective stock master. Recheck all six ROM upload windows,
  cache substitution and forced-refresh poison controls. Same RGB uploads for
  STANDARD and NEUTRAL at the six windows despite different
  normalized input triples; different N-Log and HLG RGB arrays. The drive
  into the original fragments is still conditioned: transferred snapshot,
  synthetic auxiliaries, direct calls and supplied refresh.
- **Bridge:** use those RGB payloads on the same supplied #43 ordinary
  signed Q9 YCC coefficients and four hash-verified stock ROM gain
  windows. Neither the matrix nor the active gains are a measurement of
  a live profile. Offset zero, identity primary and RGGB site gains are
  fixture inputs. Standalone C uses synthetic addresses and padded pitch
  3024. In the conditional guest, all six movie arms use STANDARD and
  mode 7 Off, including the transplanted curves; the bridge writes RGB,
  coefficients and gain windows at modeled START. No native lower RGB
  write is observed there.
- **Synthetic input:** all 4096 neutral codes at quad rows 500…507,
  columns 0…511 of the #54 chart, plus the same 960-step gradient,
  twelve color patches and 12-step exposure strip. Tight packed RGGB12
  SHA-256 `3d7747b1cd12767c366ab34b7b89c32bac9a09c05f794b6cd736d8e7289212b5`.
  FE fixture uses multiples of four as 14-bit sites; independent Bayer
  packing and the padded FE payload
  `ecc89132dd2e00bf7ea8f734646d07140f333dceb4c539c976bade4c85521e2c`
  must both match. This is not a sensor read or an exposure calibration.

**Model under test.** Arne Baeyens, qemu-expeed main,
`mipu_job_from_regs` / `mipu_model_develop` at
[663416a2eebf9ea67c6e4fd3bfe5e05606525975](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/mipu_model.c#L323-L438)
and
[2a29e303ead1888c52a3b2e3fcb9c70c4cb2e209](https://github.com/abaeyens/qemu-expeed/blob/2a29e303ead1888c52a3b2e3fcb9c70c4cb2e209/qemu/mipu_model.c#L323-L438).
SHA-256 respectively
`382c2c69925c40a2e9d428a23c6be54e34a926e070869a1eac5fd7301c771e72` and
`bf5064ed9e64734b68765e88ccc3ef246cae138468726249c9f1b986d5622318`.
The two C bodies differ by moving the Y-gain multiplication after the C-gain
lookup. Both use the same [hash-pinned headers](../../scripts/check_y2c_order.py).
In the newer conditional guest, compile a fresh W8 adapter with only
`mipu_model.c` changed to the newer hash. FE, device glue, IIP and AVC stay on
the existing #54 adapter and pins; this is **not** a new full-machine QEMU
run. The older guest and its three registered hashes are unchanged.

<a id="color-revisions-result"></a>
## Results

`emulated` · **C1.70 PASS; C1.62 PASS (decisive replay).** Compare frame
planes at their own resolution: 2,073,600 Y samples, 518,400 each Cb/Cr.
Every standalone plane matches the per-pin independent NumPy prediction
with zero error after rounding. The W1 Y and C reads and decoded conditional
MOV match the corresponding standalone samples: one I_PCM IDR from
submission 3, 14 skips, 15 decoded at 30000/1001 per file. No substituted
newer AVC encoder or diagnostic libx264 was used.

Each row below changes **only** the C developer pin. Count / max is
changed samples / greatest absolute code delta. Hue is signed
`atan2(Cr−128, Cb−128)` displacement, wrapped, not perceptual hue;
the report omits vectors at or below two chroma codes.

| RGB payload | Y | Cb | Cr | Changed color patches / 12 | Largest absolute patch hue shift |
| --- | ---: | ---: | ---: | ---: | ---: |
| STANDARD | 0 / 0 | 44,800 / 8 | 32,000 / 14 | 8 | 2.5274° |
| N-Log override | 0 / 0 | 83,536 / 20 | 51,373 / 20 | 8 | 2.8271° |
| HLG override | 0 / 0 | 110,155 / 16 | 58,783 / 21 | 7 | 4.2293° |

On either pin, the **RGB-only** substitutions change all twelve color
patches against STANDARD. The largest patch-vector hue shifts on the
old / new pin are N-Log RGB 14.3959° / 14.7612° and HLG RGB 23.6880° /
23.9212°. These comparisons keep matrix, gains, RAW and model pin fixed
within each pair; they are not comparisons of effective picture profiles.

### Neutral ramp and quantization

There are zero downward **Y** steps on 4096 codes. Cb/Cr are exactly 128
for STANDARD; the overrides' shadow casts return toward neutral, so their
chroma codes do have downward steps. Neither Cb nor Cr hits a rail on
the neutral ramp.

| RGB payload | Y min…max (distinct) | Y 255 hits / predicted Y >255 | Longest Y plateau | Max absolute neutral Cb/Cr offset, old → new | Distinct even–odd Y/C pairs old → new |
| --- | --- | ---: | ---: | --- | ---: |
| STANDARD | 0…244 (245) | 0 / 0 | 137 | 0/0 → 0/0 | 114 → 114 |
| N-Log override | 19…255 (210) | 797 / 633 | 797 | 3/3 → 4/4 | 94 → 94 |
| HLG override | 0…255 (215) | 2,901 / 2,823 | 2,901 | 4/4 → 5/4 | 109 → 110 |

Of 2048 pairs, Y alone differs in 114 / 93 / 108 for STANDARD /
N-Log RGB / HLG RGB on both pins. This narrows #54's counts: the HLG
triple's 109 is a **663416a2** result, not a pin-independent count or
retained output bit. For the neutral ramp, Y rounding RMS against its
clipped continuous fixture prediction is 0.289148 / 0.263670 / 0.159408
codes; the report also records Cb/Cr, full-frame rails, predicted
below-/above-range counts, and rounding RMS. A rail hit is not proof of
pre-round clipping.

Decoded planar SHA-256 on **2a29e303** (also matches standalone planes):

| RGB payload | SHA-256 |
| --- | --- |
| STANDARD | `fa86535e84f950bb8c6908975e50a4d7be277084566ff8b29f57507320252ffd` |
| N-Log override | `fa2ca0c0cc18adaff97430efdc093c28b7cb4ab62ff898caa253256486751c7a` |
| HLG override | `b0b2c4c9bd2828a39009e076c1e0aaf3670ff1a70b6c26b2324933eafc7cd7d0` |

**Controls.** Either host gain neutralization (unity Y or flat C) aligns
both pins byte-for-byte; the wrong order still misses 44,800 Cb and
32,000 Cr in STANDARD even with identical Y. Ordinary NEUTRAL and the
changed bank-1 index are byte-identical to STANDARD on both pins. R/B
input swap leaves the ramp intact and changes ten color patches; RAW12
bit-0 XOR changes 228 ramp Y samples and seven color patches per pin.
Distinct Cb/Cr arrays reject reversing planar order. None of the private
inputs are fetched during replay.

<a id="color-transfer"></a>
## Nikon's transfer versus the fixture

`documented` · [Nikon N-Log specification v1.0.0, §2](https://download.nikonimglib.com/archive4/WWuOR00CGNjC04dNyIW74y9tBN58/N-Log_Specification_%28En%2901.pdf),
local PDF SHA-256 `037f4dbd8bce2e63b17e3400588131e4b3a17c12fe058320b30de17a907715b4`.
The project's [reference function](../../scripts/check_nlog_tables.py)
implements both forward branches at reflectance 0.328. Native 10-bit
anchors for 0 / 18% / 90% / 100% reflectance are 127 / 372 / 603 / 619,
nearest integer. Do not equate transport range with this transfer.

For the comparison only, assume RAW code/4095 is scene reflectance
and scale it by `2^EV` for −1, 0, +1 EV without fitting any exposure.
Keep a **separate linear** control capped at unity before encoding;
N-Log uses the Nikon function on the uncapped exposure-scaled scene.
Evaluate the signal `s` as `255*s` and, independently, `16+219*s`;
for the Nikon reference `s = NikonCode/1023`. These are explicit
full/nominal-legal **comparison mappings**, not inferred camera range.
At 0 EV, the same nominal 18% patch maps to Y 46 or 55 in the linear
controls, about 93 or 96 in Nikon's reference, and **132 / 228 / 249**
in the three conditioned model arms. The N-Log override differs from the
Nikon neutral response by 118.04 / 119.05 codes RMS on the full/legal
mapped 0-EV ramp; the best tested unfitted Nikon variant is still 93.94
codes RMS at +1 EV full. This rejects equality under **these** controls,
not native N-Log: no identified sensor-to-reflectance scale, live
matrix or gain order, native output range, 10-bit stream or picture
profile pipeline was observed. No official HLG transfer fit was made.

## Reproduce and next step

Local arm64, Python 3.9.6 / NumPy 2.0.2 / Unicorn 2.1.4, Apple clang 21
C11 `-O2`, FFmpeg and FFprobe 6.0. With both exact masters and both local
source directories, use:

```sh
"$py" -B -m unittest discover -s tests -p test_nikon_color_revisions.py
"$py" -B scripts/check_nikon_color_revisions.py \
  --old "$old" --new "$new" --master-170 "$m170" --master-162 "$m162" \
  --movies > work/color13/color-revisions.json
```

For `--movies`, `$old` includes the old W8/FE source bundle, and the
unchanged older movie/IIP/AVC sources remain in the configured
`work/vendor/frontend-model-663416a2` location. Without `--movies`, only
the two standalone developers run; it is not a fresh MOV check.
The local JSON distinguishes master and input hashes, both compiled pins,
register image hashes, plane hashes, predicted and measured samples, controls
and the optional MOV stage. Final two-build JSON SHA-256
`f4ad7e2dad3436ac8f4717ec2a9e87050fd19b7002ad39860a258fd3bb474392`.
No firmware or ROM window payloads are exported.

**Hypotheses:** revision-dependent chroma is supported in bounded emulation;
direct Nikon-transfer equivalence under the declared reference controls is
refuted for this fixture. The first unobserved capture transition is the
active recording worker's native RGB / matrix / gain commit to the MIPU
generation later read by AVC. Observe that and the real sample layout
before inferring any camera transfer, gamut, physical clipping, internal
10-bit recording or preferred hardware ordering. Keep the 8-bit model
format separate from the unanswered width/packing question.

<details>
<summary>Evidence graph · Y and chroma revision contrast with the same RAW12</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-chroma-revision",
  "label":"Y and chroma revision contrast with the same RAW12",
  "anchor":"color-revisions",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":[
    "scripts/check_nikon_color_revisions.py",
    "scripts/check_y2c_order.py",
    "scripts/color_bench.py",
    "scripts/color_chart.py",
    "scripts/check_nikon_ramp.py",
    "scripts/check_nikon_rgb_route.py",
    "scripts/check_nlog_tables.py"
  ],
  "conditions":"Change only the verified MIPU C implementation. Repeat controlled RGB transfer and lower Off MOV on each stock build.",
  "limits":"Not the entire new board, automatic profile selection, physical YCC, or a calibration of scene exposure.",
  "nodes":[
    {"id":"condition.nikon-chroma","label":"Supplied Q9 coefficients, gain windows, scene and bridge into the Off movie."},
    {"id":"claim.nikon-chroma","label":"Y is identical, Cb and Cr change through the conditional MOV after changing model lookup order.","anchor":"color-revisions-result","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-transfer-fit","label":"The transplanted N-Log RGB gives the Nikon transfer for one of the tested unfitted exposure and range mappings.","anchor":"color-transfer","evidence":["emulated"],"hypothesis":"refuted"}
  ],
  "edges":[
    ["claim.nikon-chroma","depends_on","claim.nikon-ramp"],
    ["claim.nikon-chroma","depends_on","claim.nikon-route"],
    ["claim.nikon-chroma","limited_by","condition.nikon-chroma"],
    ["claim.nikon-transfer-fit","depends_on","claim.nikon-chroma"],
    ["claim.nikon-transfer-fit","limited_by","condition.nikon-chroma"]
  ]
}
```
</details>
