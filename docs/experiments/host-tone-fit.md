# Can the modeled MIPU tone stages approximate a 3D look?

## Question and prediction

Can the primary matrix, monotone RGB tone curves and luma-indexed chroma gain
approximate a target transform on unseen RGB coordinates? The positive control
uses a target from the floating-point model family with a known nonidentity
matrix, tone and chroma gain. It should have mean absolute channel error
below 0.003 and maximum below 0.03 with quantized tables. The negative control
rotates chroma by a hue-dependent angle and should exceed 0.03 and 0.15,
respectively, while retaining a neutral ramp. A Nikon reference cube measures
approximation error on a third target without a preset acceptance threshold.

This host experiment follows the register layout and arithmetic in the
[two-build MIPU bank replay](mipu-tone-bank-pixels.md#mipu-tone-bank-result).
The follow-up asks whether the existing RGB score ranks comparable workflows,
and whether a hue-sector stage helps when only that stage is changed. The
aligned overlay should lower both held-out hue errors relative to MP01 and
to a shifted overlay; an identity overlay should leave MP01 unchanged.
The static source gives the model structure. The numerical fit tests the stated
host assumptions. Native processing order, the input scale and the pixel
generation reaching the card encoder remain `unverified` for C1.62 and C1.70.

## Sources and host model

**Z6 II model, `static`.** The published qemu-expeed model at
`0d8476d245f95cf6bdbd3bddb360df2538417da1` on `main` implements
`tone_knots`, `y2x_gain_at`, `y2x_gain_blend` and `mipu_model_develop`.
The card replay observes two 205-value banks per RGB channel and two
257-value banks per Y2Y and Y2C gain family. The model parses the first RGB
bank of each channel. Its modeled pixel arithmetic applies the primary Q10
matrix before subtracting tone offset, then truncates the lookup address in
0…32768. The developer interpolates the 205 nonuniform knots at each address
with integer half-up rounding and divides by 32768. It computes Y/C with the
Q9 output matrix. The A/B gains use interpolated Q12 values and Q8 weights.
The model applies Y2Y to luma before selecting the Y2C gain, then rounds and
clamps to eight-bit Y, Cb and Cr. The earlier firmware replay also identified
PPC and precision differences between card and HDMI presets. The host fit excludes PPC; its
physical place in the processing order remains open. [Model developer](https://github.com/abaeyens/qemu-expeed/blob/0d8476d245f95cf6bdbd3bddb360df2538417da1/qemu/mipu_model.c#L142-L167) · [Final arithmetic](https://github.com/abaeyens/qemu-expeed/blob/0d8476d245f95cf6bdbd3bddb360df2538417da1/qemu/mipu_model.c#L384-L435) · [Firmware presets](mipu-tone-bank-pixels.md#provenance-and-source-comparison)

**Host substitutions.** The script starts at a normalized, three-channel
code coordinate. It scales that coordinate to 0…32768 for lookup and sets
tone offset to zero. It uses a row-sum-preserving Q10 primary matrix and
a fixed full-range Rec.709-derived Q9 Y/C matrix, with unity Y2Y in both
banks and weights A=256 and B=0. One nonnegative Y2C curve in A has nine
equidistant fit anchors over the 257 modeled nodes. B is unity. The neutral
diagonal fixes the three independent monotone curves. The script tests
matrix terms by coordinate search with least-squares chroma gain estimates.
The selection criterion is unweighted RGB squared error on the fit grid.
This harness reconstructs RGB with the inverse of its fixed Y/C matrix.
The output-byte variant uses C offsets of 128 and scale 255. Its float64
arithmetic follows the modeled rounding rules, with C float32 parity
unmeasured. Demosaic, real RAW-domain calibration, PPC and the IIP/AVC chain
are outside this experiment. [Fitter and exporters](../../scripts/fit_tone_model.py)

**Z30 comparison, executed locally.** On Wonder Lantern Z30 `main`, source
at `01556324a6312ba5a2e4f0e72fbc862a40f52183` retains the fitter introduced at
`503a9947f68260efa2514dff1ca42db2444e2c4f`. The reviewed file SHA-256 is
`559b50f39cd4170f11ef27c3ba6d148087aca93acd37ce0f3360e504720c0489`.
The comparison calls the original `compile_grid65_to_mipu` with its default
legacy initialization and LM refinement, then `_mipu_params` and
`_mipu_forward` with the returned quantized parameters. It uses 17 tone
points per channel, five chroma anchors and its own 2.2 photo transfer,
BT.601-style Y/C math, photo weighting and Lab objective. The 65³ input is
sampled from the same target and quantized to uint16. Both evaluations use
the same numeric input coordinates and target RGB values. The photo
transfer remains part of Z30's approximation during the Nikon comparison.
This measures the two workflows together with their different model
assumptions, objectives and parameter constraints. The repository license
states MIT apart from four sound implementation files. The fitter file
retains a community-license SPDX header. The comparison loads the local
source file by hash. No upstream implementation is included here.
[Pinned Z30 fitter](https://github.com/WonderLantern/wonder-lantern-z30/blob/01556324a6312ba5a2e4f0e72fbc862a40f52183/src/z30_extensions/host/photo_lut.py) · [Pinned license](https://github.com/WonderLantern/wonder-lantern-z30/blob/01556324a6312ba5a2e4f0e72fbc862a40f52183/LICENSE)

**Nikon reference, `static`.** Nikon's N-Log LUT v2.00 archive includes
`N-Log_BT2020_to_REC709_BT1886_size_33.cube`, SHA-256
`e898acc5c7d00b145ff64d28ada99fec3aa9c3e321fc9cbfcc1dfdc83de356d5`.
We evaluate this cube in its declared N-Log-encoded BT.2020 reference
coordinates and score against its Rec.709 BT.1886 RGB output. The 0…1 lattice
uses encoded RGB coordinates including extreme combinations. A Bayer signal
or ordinary sRGB values would be a different input domain. The cube parser
uses trilinear interpolation and clips output RGB to the fixture interval.
[Nikon Download Center](https://downloadcenter.nikonimglib.com/en/download/sw/258.html)

The read-only v2.00 disk image used here had SHA-256
`8b1113091f4f7a38080c26003027be99e1453d4521003f0c4afa450e567c5572`.
The original development cube and the disk image remain local Nikon resources.

## Held-out results

The fit grid has 17³ points at `k/16`, plus the 205 neutral knot coordinates.
The shared validation grid has 16³ points at `(k+1/3)/16`. The neutral check
has 127 points at `(k+1/5)/127`. Both validation sets are disjoint from the
fit coordinates. Each reported error is an absolute RGB channel code error
in 0…1, pooled over samples and channels. The neutral column is the maximum
on the separate ramp. These are sample counts and code differences.

| Target | Prediction | Mean | P95 | Maximum | Neutral maximum |
| --- | --- | ---: | ---: | ---: | ---: |
| Representable | Tone only | 0.021453 | 0.055445 | 0.109160 | <0.000001 |
| Representable | Quantized tables | 0.000024 | 0.000052 | 0.000122 | 0.000060 |
| Representable | With Y/C bytes | 0.001613 | 0.003962 | 0.005519 | 0.001951 |
| Representable | Z30 photo fit | 0.016235 | 0.055916 | 0.194746 | 0.033956 |
| Hue rotation | Tone only | 0.169282 | 0.580146 | 0.979167 | <0.000001 |
| Hue rotation | Quantized tables | 0.128733 | 0.374608 | 0.742716 | 0.000030 |
| Hue rotation | With Y/C bytes | 0.128766 | 0.375040 | 0.743618 | 0.001976 |
| Hue rotation | Z30 photo fit | 0.139178 | 0.362982 | 0.790331 | 0.229840 |
| Nikon v2.00 | Tone only | 0.111725 | 0.554034 | 0.874370 | 0.001006 |
| Nikon v2.00 | Quantized tables | 0.093948 | 0.260441 | 0.589859 | 0.002292 |
| Nikon v2.00 | With Y/C bytes | 0.093989 | 0.261074 | 0.592178 | 0.006509 |
| Nikon v2.00 | Z30 photo fit | 0.047852 | 0.129887 | 0.291637 | 0.074593 |

**Positive and negative controls passed.** The positive fit recovered the
known primary matrix and had a float maximum of 0.000022. The hue target
retained near-zero neutral chroma while a hue-selective transform produced
large errors. One held-out witness fixes G=`5/6`, B=`1/12` and varies R
through `1/48`, `13/48`, `46/48`. Its R−G differences were −0.390179,
+0.374794 and −0.431776. The fitted quantized model instead produced
−0.119346, −0.130262 and −0.111222. Where all three tone curves are the same
nondecreasing function, the sign of toned R−G follows the sign of the
difference of the two primary matrix rows applied to the input, with
possible ties. That difference is affine along the tested line and can
change sign at most once. A common nonnegative scalar chroma gain and
channel clipping preserve the sign or make it zero. Thus one sample needs
an absolute error of at least `0.374794/2 = 0.187397` in at least one of
R and G before byte encoding. The fitted hue fixture has identical
quantized tone tables. This bound applies to the shared-curve subclass.

**Nikon approximation.** With the byte output omitted, table rounding
changes the floating-point fit by 0.000028 mean and 0.000149 maximum.
Adding the Y/C byte output changes it by 0.001522 mean and 0.019977 maximum
relative to the quantized-table result. Twelve Cr sample values exceeded
255 before the byte clamp. The check found no Y or Cb sample outside the
byte range. The target neutral channel spread peaked at 0.010877,
compared with 0.014040 for the quantized host fit and 0.097445 for the
Z30 fit. On 12,288 held-out RGB channel values, the reference rounded to
24 black and 203 white endpoints. The quantized host fit predicted 545
extra black and 68 extra white endpoints and missed 1 black and 144
white. Z30 predicted 746 extra black and 1,854 extra white endpoints with
zero missed endpoints. The Z30 fit lowered aggregate RGB error and
increased neutral error and endpoint overprediction on this reference.

An independent visual review of the exported swatches found a cooler cast
on bright neutral patches in the Z30 approximation. Red, green and turquoise
patches also differed between the target and the fitted transforms. Each
strip uses the same source coordinates. These observations refer to this swatch
image; the held-out neutral and maximum errors give the numerical comparison.

## Common-score and optimization controls

**Same target and score, different forward models.** The 33³ Nikon cube does
not declare `DOMAIN_MIN/MAX`; both workflows receive the same numeric
N-Log BT.2020 reference coordinates in `[0,1]³`, with no legal/full-range
remapping, primary conversion or separate Nikon log decoding. The file names
the output primaries/transfer Rec.709/BT.1886. Its sampled output channels
span `[0,1]`, `[0,0.986374]`, `[0,0.984649]` respectively. The common reader
indexes `[B,G,R,output]` (R fastest), trilinearly interpolates from the 33³
nodes and clamps the RGB result to `[0,1]`. The original Z30 *fitter* is run
unchanged, but its `.cube` import and YF4 expansion are not the target
sampler: the harness feeds it `[B,G,R,output]` 65³ samples made with that
same reader, rounded to uint16. Both the LM implementation and the HS01
extension use stride 4 of that array (17³ points); the legacy initial
search uses the 9³ subset, with 17 neutral nodes for the initial curves.
The host fit additionally samples the 205 neutral knots. The scored 16³
grid and 127 neutral samples are disjoint from both fitting lattices and
the neutral fitting knots. The score is `abs(predicted code − target code)`,
mean or maximum pooled across 4096 samples × three RGB channels, in `[0,1]`
code units, not Lab or ΔE. There is no 8-bit encoding step in this comparison.

| Item | Z6 II-derived host fit | Z30 photo MP01 fit |
| --- | --- | --- |
| Matrix input / curve lookup | Input code → row-sum-1 matrix → clamp `[0,1]` → nonuniform 205 knots in code coordinates | Code^2.2 → row-sum-1 matrix → clamp `[0,1]` → power 1/2.2 → 17 uniform knots |
| Matrix search / table quantization | Six terms in `[-1,1]`, diagonal ≥0.125; Q10 off-diagonal rounded half up, diagonal restored to row sum | Six terms initially clamped to ±0.85, diagonal projected toward ≥0.15; Q10 rounded nearest-even, signed 13-bit storage with diagonal row-sum correction |
| Tone | Monotone curves fixed by neutral target, Q15, input address truncated and interpolated table word rounded half up | Monotone 17-node curves in `[0,1]`, all refined by LM, integer code units 0…4096 (scale 4096); forward interpolation stays float |
| Saturation and clipping | Rec.709-derived Q9 Y/C, nine Y2C fit anchors expanded to 257 Q12 nodes (gain `[0,2.5]`), unity Y2Y, fixed inverse and RGB clamp; optional separately scored Y/C byte rounding and clipping | Floating BT.601-style Y/C, Q10 Y2C with five anchors across `[0,2.5]`, interpolated and applied to chroma; RGB channels clamped separately |
| Fit objective | Unweighted RGB MSE on 17³, with regularized gain solve | Weighted 9³ legacy initializer then 17³ weighted Lab residuals (sRGB/D65 interpretation) plus tone curvature penalty; keep legacy if quantized refinement does not improve the training objective |

The old Z30 pin and [838be6f8 host source](https://github.com/WonderLantern/wonder-lantern-z30/blob/838be6f8f956c31408f262bd955314f87c14422d/src/z30_extensions/host/photo_lut.py)
gave identical Nikon MP01 results and held-out witnesses. The latter file
SHA-256 is `0363bd0d64569c6651ebb33e4757aa1915488eb86a44ee15d275ce3a29563b64`.
The base compile, projection and forward function bodies match between the
pins; the HS01 generator and forward stage are additional. Z30's photo transfer
and Lab weighting are model assumptions, not a second identification of the
Nikon cube's transfer or the camera's physical input.

A full Z30 parameter set cannot be transferred into the host family: the
power around the matrix does not generally commute with channel mixing,
and the Y/C matrices, gains and free tone knots differ. Its Nikon Q10
matrix `[[790,90,144],[171,633,220],[217,278,529]]` is admissible as a
*matrix-only* start. With the host curve constraints, gain refit, search
and objectives unchanged, this start reduced training RGB MSE from
0.01910977 to 0.01910269. Held-out mean/max changed from 0.093948/0.589859
to 0.093914/0.594272. It did not dominate the ordinary host start or
match the original Z30 MP01 (0.047852/0.291637). Neither fitter's default
changes. This ranks complete workflows on the shared RGB score, not
optimizers on an identical parameter family.

### Nikon worst-case rows

Each row is selected by one method's largest absolute single-channel error;
all displayed methods see the *same* input on that row. JSON also includes
the tone-only, floating and Y/C-byte outputs at every method's own worst row.

| Method choosing row (channel, error) | Input RGB | Reference RGB | Host tables RGB | Host Z30-seed RGB | Z30 MP01 RGB |
| --- | --- | --- | --- | --- | --- |
| Host tables (B, 0.589859) | (0.020833, 0.958333, 0.020833) | (0.273336, 0.981816, 0.840518) | (0.022092, 0.774884, 0.250659) | (0.020042, 0.774751, 0.263658) | (0, 1, 0.786867) |
| Host Z30 seed (B, 0.594272) | (0.958333, 0.020833, 0.020833) | (1, 0.635326, 0.771389) | (1, 0.048479, 0.195473) | (1, 0.050515, 0.177117) | (1, 0.395201, 0.618634) |
| Z30 MP01 (R, 0.291637) | (0.208333, 0.958333, 0.333333) | (0.291637, 0.981650, 0.847616) | (0.105762, 0.840511, 0.645805) | (0.104383, 0.840524, 0.653880) | (0, 1, 0.848496) |

**Quantization, approximation and hardware are different measurements.**
For Nikon, host floating approximation versus the target is
0.093943/0.589844 mean/max. The paired change at fixed fit parameters from
float to quantized tables is 0.000028/0.000149; adding Y/C bytes contributes
a further paired 0.001522/0.019977. The Z30 fitter's uint16 training-target
input differs from the float grid by `2.28e−7 / 5.28e−7`; the upstream
compiler returns quantized MP01, so its parameter-quantization delta is not
isolated here. Neither host fit measures the hardware residual.

### Z30 physical Live View report

The [pinned 9dab688 author report](https://github.com/WonderLantern/wonder-lantern-z30/blob/9dab6880220faeeeeb4234eb1c49914b9bf29548/docs/lut-liveview-research.md#L260-L283),
SHA-256 `a714f7bce8bf1723f2f3edfc8aeea7eab9380fc5909bb10e6801b78f6b9f32eb`,
is byte-identical to the report in 838be6f8. It concerns a single LUT4
“DAILY FILM” look on Z30 JPEG Live View (640×424), with 72 patches and
eight OFF plus eight ON frames averaged. The ideal applies the exact
64 MiB `.YF4` table to the OFF patch colors, not the nominal monitor RGB.
[Chart generation](https://github.com/WonderLantern/wonder-lantern-z30/blob/838be6f8f956c31408f262bd955314f87c14422d/tools/make_lut_chart.py),
[patch sampling](https://github.com/WonderLantern/wonder-lantern-z30/blob/838be6f8f956c31408f262bd955314f87c14422d/tools/lv_chart_sample.py),
[comparison](https://github.com/WonderLantern/wonder-lantern-z30/blob/838be6f8f956c31408f262bd955314f87c14422d/tools/lv_preview_check.py)
and [ΔE2000 implementation](https://github.com/WonderLantern/wonder-lantern-z30/blob/838be6f8f956c31408f262bd955314f87c14422d/tools/eval_lut_preview.py)
are present. The comparison reads MP01 for its model, not HS01.

`hardware-reported` ΔE2000 mean / P90 / maximum: model vs ideal 2.7 / 5.7 / 6.9;
JPEG preview vs ideal 4.9 / 7.1 / 11.1; preview vs model 4.3 / 6.4 / 8.7.
The reviewed 838be6f8 tree and 9dab688 report do not provide the OFF/ON
images or patch samples, the exact “DAILY FILM” YF4 table or a published
digest sufficient to identify it. The author reports matching the table
by SHA-256 but gives no value in the report. Independent recomputation is
`BLOCKED`; no values here are compared to those ΔE scores. The author's
reported lower preview chroma is not a transferable correction factor.
No global boost or claim about Z6 II card video follows.

## HS01 hue-stage candidate

**Format and host model (`static`).** In the pinned 838be6f8 host source,
`build_yf4_from_cube_text` calls `compile_grid65_to_mipu`, `compile_hs01`
and `pack_hs01_block`. MP01 occupies 144 bytes from `.YF4` header `+0x60`;
HS01 occupies 264 bytes at header `+0xF0` (at `mipu_buf+0x90` after only
the MP01/HS01 area is cached). Little-endian `<2I128h`: magic `HS01`
(`0x31305348`), flags with bit 0 valid, then 32 tuples of signed Q8
`(A,B,E,F)`. An invalid block is emitted as zeros. `_mipu_forward_hsl`
takes a hue angle `atan2(Cr,Cb)` from post-tone, pre-gain color and linearly
interpolates on a circular 32-sector grid, including the 31→0 seam. It
computes `Y′=Y+E·Cb+F·Cr`, `Cb′=A·Cb+B·Cr`, `Cr′=−B·Cb+A·Cr` before
Y2C indexed by `clamp(Y′)`. The generator solves weighted smooth least
squares with a circular adjacent difference penalty and quantizes
nearest-even to A `[64,512]`, B `[-256,256]`, E/F `[-192,192]` in Q8.
The block is accepted only if its quantized prediction lowers the weighted
Lab code-space training objective by more than 2%; the monochrome path
disables it. `(256,0,0,0)` is identity, not a saturation offset.

**Z30 runtime overlay (`static`, not executed).** The pinned
[feature source](https://github.com/WonderLantern/wonder-lantern-z30/blob/838be6f8f956c31408f262bd955314f87c14422d/src/z30_extensions/features/photo/photo_lut.py#L1231-L1459),
SHA-256 `a21bb5c6aca44f41deea2769ccde2d3ba50084d46978f992ddf7eb201b665d04`,
gates `_mipu_hook_asm` to five listed Live View/Video return sites, after
successful stock apply and with a valid active LUT. The stock still path
is excluded. `ov_hsl` consumes current `param+0x68` or saved pointers if
the LUT generation changes and an HSL snapshot exists. It requires six
non-null rows per bank; slots `2×row+bank` have order `(a,b,c,d,e,f)`
for the stock matrix from `[Y,Cb,Cr]` to `[Y+e·Cb+f·Cr,a·Cb+b·Cr,c·Cb+d·Cr]`.
The overlay left-multiplies the HS01 matrix on that stock matrix per
sector. For example `a′=ssat12((A·a+B·c+128)>>8)` and
`e′=ssat12(e+((E·a+F·c+128)>>8))`; `b′,d′,f′` use `(b,d)` analogously.
This limits composed entries to `[-2048,2047]`. It writes 64 bytes per
row via the Z30 C1.20 `MIPU_WRITE_HSL` (`0x1011DC48`). OFF with changed
generation restores snapshot rows; a new MP01 without HS01 also restores
them if available. The snapshot path branches straight to done when
`param+0x78` is null, before the HSL capture; `ov_mark` checks only tone
and Y2C snapshot flags. There is no assurance that HSL was captured or
restored on every refresh. Z30 `param+0x68` is not Z6 II `frame+0x68`.

**Held-out numerical control (original Z30 host code only).** Freeze the
compiled MP01 matrix, tone curves and gains, and toggle only HS01. Use
the same 17³ fit grid and 16³ holdout as above. The identity-sector
override matches the MP01 prediction exactly on all 4096 held-out rows.
The negative control circularly shifts the fitted rows by five sectors,
with no refit. It keeps the exact coefficient tuples but assigns them to
different hues.

| Target | Z30 MP01 mean / max | Same MP01 + HS01 | Same MP01 + shifted HS01 |
| --- | --- | --- | --- |
| Representable host control | 0.016235 / 0.194746 | 0.009348 / 0.118194 | 0.023548 / 0.197891 |
| Selective hue | 0.139178 / 0.790331 | 0.126543 / 0.738420 | 0.138475 / 0.844964 |
| Nikon v2.00 | 0.047852 / 0.291637 | Disabled by original 2% gate | Not run |

The hue control passes the prediction that aligned HS01 reduces mean
and maximum versus both competitors. Its own worst held-out row is
`RGB=(0.020833,0.833333,0.458333)`, reference `(0.609548,0.591249,1)`;
MP01 gives `(0.742835,0.757928,0.303031)` and MP01+HS01 gives
`(0.683914,0.751118,0.261580)`. The stage reduces overall maximum yet
worsens this particular B sample relative to MP01. Large hue errors remain;
the 0.742716 maximum in the Z6-derived base model is not eliminated by a
demonstrated Z6 II stage. The generated synthetic hue block SHA-256 is
`9fc68a3bb0884162c26250b85b3425f23e46f55f9830a41663617a58fe49deff`.

<a id="mipu-hue-upload-stock"></a>

### Stock Z6 II candidate upload

`static, emulated` **C1.62 PASS / C1.70 PASS for the selected upload
window**, not for a Z6 II HS01 pixel stage. On hash-checked stock EG masters
(hashes in [RGB bank replay](mipu-tone-bank-pixels.md#inputs-and-reproduction)),
this MIPU parameter reader loads the pointer at `[r5+0x68]`. It skips a
null list or null rows; it dispatches the remaining indices 0…21 to
the 64-byte uploader (12…21 are not included in the Z30 overlay).
The stock helper selects the destination from the native ROM table:
MIPU0 `0x20381400 + 0x40×slot`, or MIPU1 `+0x40000`.

| Build | Caller `param+0x68` read / call (Thumb PCs) | Upload helper / word store (Thumb PCs) | ROM destination table |
| --- | --- | --- | --- |
| C1.62 | `0x102E74E8 / 0x102E74FE` | `0x1036D8D4 / 0x1036E3D6` | `0x1078C5C8` |
| C1.70 | `0x102E77F4 / 0x102E780A` | `0x1036E0D0 / 0x1036EBD2` | `0x1078F148` |

These are runtime positions; for the master file subtract `0x10020000`.
The control stages only a handle, param and tagged rows at slots 0, 1,
10, 11, 12 and 21. For each instance, the original caller, ARM table copy
and Thumb word writer produce exactly six independent 64-byte rows
(96 exact native stores) in the expected windows. Null `param+0x68`
produces no stores. Null slots and a non-null slot-22 canary also produce
no stores. The peripheral is modeled RAM. This verifies a structural
analogue of the upload ABI, not the banking, coefficient semantics or
physical pixel effect. The first missing transition is a stock video
parameter producer populating `+0x68` with identified rows for a known
frame; the stage's silicon arithmetic, live bank selection and native
recorded pixel read remain `unverified` on both builds. The pinned QEMU
bank probe has no HS01 consumer.

## Reproduce

Use the existing pinned NumPy environment. The first command checks the
controls without the external fitter or Nikon resource. For the other two,
set the paths to the reviewed local files. The Nikon cube remains a local
input.

```sh
z30_fitter=work/vendor/dec6/z30/src/z30_extensions/host/photo_lut.py
# Set nikon_reference_cube to the .cube in the Nikon v2.00 read-only image.
work/.venv/bin/python -B scripts/fit_tone_model.py --self-test
work/.venv/bin/python -B scripts/fit_tone_model.py --self-test \
  --z30-source "$z30_fitter" --json work/analysis/dec6-color-controls.json
work/.venv/bin/python -B scripts/fit_tone_model.py --cube "$nikon_reference_cube" \
  --input-domain nikon-nlog-bt2020-code --z30-source "$z30_fitter" \
  --json work/analysis/dec6-color-nikon.json
work/.venv/bin/python -B -m unittest discover -s tests -p test_tone_fit.py
work/.venv/bin/python -B scripts/check_hue_upload.py
work/.venv/bin/python -B scripts/check_tone_bank_pixels.py
```

For the HS01 controls, use `z30_fitter` from 838be6f8; substituting the
original 0155632 source reproduces MP01 only. The analysis used
Python 3.9.6, NumPy 2.0.2 and Unicorn 2.1.4 on arm64. All execution is
offline; no camera is necessary.

The JSON contains fit and held-out metrics, the Q10 primary matrix, 205
knot addresses and Q15 values per active RGB row, Q9 output coefficients,
the two pairs of Q12 gain curves and weights, shared-input worst witnesses,
and Z30 comparison/HS01 diagnostics when a matching source is supplied.
The optional `--preview` PPM shows neutral and color swatches as target,
host with Y/C bytes, and Z30 when supplied. This is a host fixture. The five
independent tests check cube axis order and boundaries, address truncation
and tone interpolation rounding, the hue witness, shared worst rows and
matrix-seed admissibility.

**Expressible looks.** A global toe, shoulder and midtone contrast, broad
channel mixing, monotone per-channel tints and brightness-dependent saturation
fit the available model stages. This is a class of candidate looks. The fitted
hue rotation illustrates the limit of targeted hue changes while holding
neutral patches fixed. No named film stock was calibrated against measured
film samples or attributed to a photo, preview or recorded-camera pipeline.

**Outcome.** The numerical hypothesis is supported for the positive control
and refuted for the hue-selective target in the stated shared-curve scope.
The Z30-only HS01 addition improves this synthetic held-out hue score but
does not pass the Nikon objective gate. It is not a Z6 II model result.
Both stock upload-window controls passed. Next, trace the stock `+0x68`
producer to pin which rows are actually selected for ordinary video,
without assuming the Z30 lookup order. Same-frame physical card
attribution still depends on the
[frontend ownership test](mipu-tone-bank-pixels.md#frontend-generation-next).

<!-- research-graph -->
```json
{
  "id": "exp.mipu-hue-upload",
  "label": "Stock MIPU param+0x68 64-byte row upload",
  "anchor": "mipu-hue-upload-stock",
  "runs": {
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"},
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}
  },
  "scripts": ["scripts/check_hue_upload.py", "scripts/analyze_frame_producer.py", "scripts/fw_inspect.py"],
  "conditions": "Stock parameter-reader window, native ROM destination table and writer; six tagged rows in each MIPU instance; null param and out-of-range slot controls.",
  "limits": "Synthetic parameter handle and rows, modeled MMIO. No stock producer, HS01 arithmetic, live bank selection, silicon output or encoder pixel attribution.",
  "nodes": [
    {"id":"claim.mipu-hue-upload","label":"The stock param+0x68 branch writes six independent 64-byte rows in each MIPU instance (96 native word stores) with the tagged inputs. A null list, null slot and slot 22 do not write.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"object.mipu-hue-param-reader","label":"Original Thumb load of param+0x68, not frame+0x68","space":"runtime-code","addresses":{"C1.62":"0x102E74E8","C1.70":"0x102E77F4"}},
    {"id":"condition.mipu-hue-upload-fixture","label":"The native window consumes synthetic handle, parameter pointer and rows; the observation is MMIO writes, not developed pixels."},
    {"id":"question.mipu-hue-stock-producer","label":"Which stock video parameter producer populates +0x68 with identified 64-byte rows for a known frame?","evidence":["unverified"],"hypothesis":"open"},
    {"id":"question.mipu-hue-native-pixels","label":"Which stock hue-row state, if any, changes native card-encoder pixels for the same frame?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["claim.mipu-hue-upload","depends_on","object.mipu-hue-param-reader"],
    ["claim.mipu-hue-upload","limited_by","condition.mipu-hue-upload-fixture"],
    ["question.mipu-hue-native-pixels","depends_on","question.mipu-hue-stock-producer"],
    ["question.mipu-hue-native-pixels","depends_on","question.tone-to-card-generation"]
  ]
}
```
