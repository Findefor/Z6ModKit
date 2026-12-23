# Nikon Z6 II · spatial detail at the host precision tap

<a id="nikon-spatial"></a>

**C1.70 PASS; C1.62 decisive replay PASS.** This is a pixel experiment
on the pinned host developer, not an EXPEED demosaic or a guest run.
The original 10-bit tap preserves code precision, but not luma detail
within its 2×2 Bayer quad.

## Prediction and byte comparison

Use RAW12 values 512 and 2560, alternated in horizontal and vertical
stripes 1, 2 and 4 pixels wide. Begin the dark stripe at an even RGGB
crop. In a width-1 quad, orientations exchange Gr and Gb but not R or
B; equal green gains and offsets make the adjusted green mean identical.
The model computes one Y/Cb/Cr from (R, mean(Gr,Gb), B), writes the same
Y to four pixels, and produces one chroma sample per quad. The separate
pre-clamp `precision10_tap` duplicates one quantized Y at those same
four pixels; its FHD software box cannot restore lost spatial content.

| H vs V, phase matched | Neutral unity-CFA | C1.70 archived profile | C1.62 archived profile |
| --- | --- | --- | --- |
| Width 1 | Equal | Equal | Equal |
| Width 2 | Different | Different | Different |
| Width 4 | Different | Different | Not repeated |

Each entry compares all **3,413,730 W8 bytes and 6,220,800 FHD 10-bit
bytes directly**, with unequal input RAW bytes. Phase reversal at
width 1 makes both outputs different under every profile. In a separate
neutral arm, changing only Gr/Gb gains to 320/192 from unity 256/256
also breaks both equalities. This is a phase- and CFA-dependent
collision, not a result for arbitrary one-pixel patterns. The equal
outputs are not neutral gray: neutral-profile Y10/Cb10/Cr10 is
348/669/373; the archived N-Log profile gives 672/702/335.

The wider stripes aligned to quads retain their two neutral Y10
levels, 128 and 639. This control distinguishes spatial repetition
from global flat output. An independent quad evaluation agrees with
the original W8 stores and the cumulative pre-clamp/box output on every
fixture. Half-resolution chroma is not a native packing inference.

## Reconstruction comparison

With the same calibrated CFA sites, point matrix, tone knots and
Y/C gains, compare quad hold, bilinear Bayer reconstruction, and
edge-directed green with same-primary curvature and bilinear R−G/B−G
interpolation. The latter two compute Y at every native pixel. Their
Cb/Cr is separately averaged on the existing centered 2×2 grid after
10-bit conversion. All use the same integer FHD box. A fourth, **explicit
monochrome-only control** (`site-luma`) treats each CFA site as neutral
RGB: numerically exact on the neutral truth here, but wrong on a
chromatic scene. A measured CFA sample does not constrain the other two
colors at that pixel.

Against point-sampled synthetic RGB truth (not an optical reference):

| Native metric | Quad | Bilinear | Edge-directed | Monochrome control |
| --- | ---: | ---: | ---: | ---: |
| Width-1 neutral Y10 range | 348–348 | 165–530 | 119–603 | 128–639 |
| Slanted-edge MTF50, cycles/pixel | 0.252 | 0.342 | not below 0.5 by Nyquist | not below 0.5 by Nyquist |
| Slanted-edge SFR at 0.4 cycles/pixel | 0.124 | 0.412 | 1.000 | 1.000 |
| Siemens star, Y10 RMSE | 62.09 | 29.70 | 20.58 | 0.00 |
| Siemens star, inner 8–15 px Y10 RMSE | 180.49 | 155.78 | 169.37 | 0.00 |
| Vertical sine at 0.40625 cycles/pixel, relative fundamental | 0.093 | 0.412 | 1.000 | 1.000 |
| Same sine, off-target RMS / reference AC RMS | 0.306 | 0.352 | 0.001 | 0.001 |
| Color-edge Y10 RMSE | 12.93 | 6.84 | 8.75 | 216.08 |

The 0.113-slope edge uses 4× binned ESF and a windowed finite-difference
SFR, not an ISO qualification. The 48-cycle star crosses 0.5
cycles/pixel tangentially near radius 15.3 px; all non-monochrome
models show aliasing in its center. Gain near 1 on this axis-aligned
sine does not prove a general MTF guarantee. Off-target includes
noncoherent residual and boundary effects, not solely spectral folding.
The neutral frequency wedge and the star show less false color with the
edge model overall, but that model loses to bilinear in the star core
for Y error and at the color edge for Y and Cr error. Both full-color
methods recover some width-1 directional contrast but also introduce
false color and periodic artifacts; neither reconstructs its true RGB.
`site-luma` preserves its true orientation only by assuming achromatic
input. Its color-edge wrong-color and false-detail control rules out
using it as a general substitute for demosaic.

## Bound archival profiles and reproducibility

Use the original [#96 FE55](nikon-live-color.md#nikon-live-color)
N-Log cold snapshots, sibling logs and embedded masters under the
[existing precision tap checks](nikon-precision10.md#nikon-precision10).
Both use master load base `0x10020000`. No new firmware function,
file offset or runtime address is measured. The model C is pinned to
`663416a2` and the generated original tap source to SHA-256
`c03a7ecbf03b88dfc1cdc4cc6e6209242efd305fe23d658acc6cd9ad928f5e8e`.
The archive's exact CFA Q8 gains are `[884, 512, 512, 684]` on each
build, input offsets all −1008 and output offsets all 300. The common
profile gives the same width-1 output across builds, but the original
FE55 RAW and register snapshots have build-specific hashes.

The original C reproduces each archived FE55 W8 byte and each
previous [prototype FHD checksum](nikon-precision10.md#observed).
Relative to the original FHD outputs, the bilinear and edge arms change
60,494 and 50,964 Y samples on C1.70, and 68,213 and 54,071 on C1.62.
These are host reprocessings of an archived **synthetic** RAW scene,
not camera captures, and lack RGB ground truth for quality scoring.
Preview PNGs use the same diagnostic full-range 709 conversion without
an N-Log display transform; compare structure and artifacts, not looks.

```sh
"$py" scripts/check_nikon_spatial.py "$model" "$private_output" \
  --original-develop10 "$archived_develop10" \
  --capture-170 "$reference/live170nlog" --capture-162 "$reference/live162nlog"
"$py" -m unittest discover -s tests -p test_nikon_spatial.py
```

On macOS arm64, Python 3.9.6, NumPy 2.0.2, Apple clang 21 and FFmpeg 6
with `drawtext`: both replays pass and all five spatial unit tests pass.
The private directory contains `measurements.json`, the preserved
`original-develop10.c`, native synthetic stripe/chart comparison PNGs
and FHD FE55 per-method PNGs and detail panels. The compiled adapter
shares the exact pinned point color arithmetic extracted locally at
unique anchors without distributing upstream C. The optional original-C
argument verifies the emitted file against the prior local artifact.

The next comparison should use more color textures/phases and a choice
of matched antialias filters before scaling. The present results do
not identify the EXPEED spatial stage, stock IIP/codec response, real
sensor color/detail, or safe operation on a camera. No QEMU run.

<details>
<summary>Evidence graph · host spatial discrimination</summary>

<!-- research-graph -->
```json
{
  "id": "exp.nikon-spatial",
  "label": "Host quad luma collision and per-pixel Bayer alternatives",
  "anchor": "nikon-spatial",
  "runs": {
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"},
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"}
  },
  "scripts": ["scripts/check_nikon_spatial.py", "scripts/check_nikon_precision10.py"],
  "conditions": "Pinned host MIPU and original precision10 box with synthetic RAW12 stripes and a separate neutral chart. Archived #96 FE55 W8 baseline and profile-controlled decisive repeats.",
  "limits": "Synthetic sensor input, no new guest execution, OEM IIP or EXPEED algorithm, hardware packing, native encoder, optical MTF or sensor fidelity.",
  "nodes": [
    {"id": "claim.nikon-spatial-quad", "label": "Distinct phase-matched one-pixel H/V stripes have identical whole-frame W8 and 10-bit bytes when green site terms agree; width 2 and inversion break the equality.", "evidence": ["static", "emulated"], "hypothesis": "supported"},
    {"id": "claim.nikon-spatial-alternatives", "label": "The edge-directed host arm improves slanted-edge SFR and whole-star luma error over quad; it still aliases and is worse than bilinear for luma in the star core and color edge.", "builds": ["C1.70"], "evidence": ["emulated"], "hypothesis": "supported"},
    {"id": "claim.nikon-spatial-monochrome", "label": "Treating every CFA sample as neutral luma recovers the neutral reference without producing large errors on the tested colored edge.", "builds": ["C1.70"], "evidence": ["emulated"], "hypothesis": "refuted"},
    {"id": "question.nikon-spatial-optical", "label": "Which spatial and antialias filters operate in the native hardware, and how do independent known-color optical targets respond?", "evidence": ["unverified"], "hypothesis": "open"}
  ],
  "edges": [
    ["exp.nikon-spatial", "depends_on", "exp.nikon-precision10"],
    ["exp.nikon-spatial", "depends_on", "exp.nikon-live-color"]
  ]
}
```
</details>
