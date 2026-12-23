# Nikon Z6 II · exposure and profile factors in the Live27 model

<a id="nikon-exposure-profile"></a>

**C1.70 PASS; C1.62 decisive verification PASS.** The C1.70 exposure
transition can collapse highlight detail **before** the N-Log developer.
Conversely, changing only the measured develop profile changes color
and tone on identical RAW even with no exposure transition (C1.62).
Neither contrast demonstrates a calibrated N-Log transfer or stock REC.

## Source binding and prediction

Use the original [Live27](nikon-live-recording.md#nikon-live-recording)
short sessions. In each, bind RAW and all register bytes to the logged
FE/JR generation, verify the embedded master SHA-256 at load base
`0x10020000`, match all six uploaded RGB ROM windows, rerender the
full pinned sensor/FE RAW and compare both tight MIPU Y/C plane hashes.
Also compare the observed pre-clamp tap arm's W8 bytes directly to the
plain model. Do not equate an evaluation hash with a W8 store.

| Build | N-Log FE / developer | First Off evaluation without stores | First Off with two logged W8 stores | Exposure before → after |
| --- | ---: | ---: | ---: | ---: |
| C1.70 | 55 / 58 | 133 / 137 | 134 / 138 | 2.095 → 16.765 |
| C1.62 | 55 / 58 | 138 / 142 | 139 / 143 | 1 → 1 |

The first early Off evaluation and the next stored job reproduce their
logged output hashes; no completed write is attributed to the first.
The profile factors are the observed FE55 and first stored Off register
images, bound to existing master RGB-window VAs N-Log `0x11C164AE` and
Off `0x11AD965A` (C1.70), N-Log `0x11BFDB1E` and Off `0x11AC0CCA`
(C1.62). These are **runtime VAs**, not file offsets. The modeled CFA
calibration `[884,512,512,684]` Q8, pre/post offsets −1008/+300, and
tone offset 270 match across the two profiles. The primary matrix,
RGB-to-YCC matrix, three tone inputs and both gain families differ;
substituting only an RGB table is not the measured profile change.
Use a common readdressed W8 pitch for the two-by-two crossover; the
original Profile/RAW diagonals reproduce the build-specific Y/C hashes
with either the original or the common pitch. No stock IIP evaluation.

## Same scene: change exposure and profile independently

On the FE55 synthetic scene hold the marker, shape and digital gains
constant. Reproduce the exact original N-Log RAW and rerender that same
scene at the **observed** later multiplier (not by scaling encoded Y).
Develop each of those two RAW inputs with both measured profile images.
As a separate control, change only FE digital gain
(1.001709 → 1.001465) at the initial analog multiplier.

- **C1.70:** the multiplier is ×8.002386, +3.00043 EV. Among 2,275,820
  cropped RAW12 sites, code 4095 rises from **226,234 to 1,688,107**
  (9.94% to 74.18%); distinct RAW codes fall 114→17. In the digital-only
  contrast the number of 4095 sites stays 226,234. A 4095 hit bounds
  available RAW code, not an independent ADC saturation flag.
- **C1.62:** exposure-alone RAW is directly byte-identical; zero sites
  hit 4095 in either arm. Digital-gain-only RAW still changes, and
  switching profile on the identical RAW changes all 568,955 Y, Cb
  and Cr quad codes. This does not resolve the [C1.62 sensor register
  caveat](nikon-live-color.md#live-color-exposure) or measure physical AE.

| C1.70 same-scene Y contrast, projected 10-bit codes | Mean delta | RMS delta |
| --- | ---: | ---: |
| N-Log − Off at initial exposure | −25.04 | 108.86 |
| N-Log − Off at later exposure | −10.63 | 74.56 |
| Later − initial at fixed N-Log profile | +148.82 | 211.25 |
| Later − initial at fixed Off profile | +134.42 | 226.10 |
| Exposure-by-profile interaction | +14.40 | 91.72 |

The respective fixed-RAW Cb/Cr RMS differences in the initial arm are
99.73/61.36 codes on C1.70 and 110.41/83.12 on C1.62 (with Y RMS
114.35 on C1.62). They are changes in model code values, not color error
in a common calibrated gamut. W8 is the exact original byte output;
projected 10-bit numbers come from the [pre-clamp probe](nikon-raw-precision.md#nikon-raw-precision)
with scale 1023/255, centering chroma at 512, then rounding and clipping.
They are not stored 10-bit pixels, source precision or a display LUT.

## Neutral ramp, shadows, highlights and color

The [Nikon N-Log Specification v1.0.0, pp. 4–5](https://download.nikonimglib.com/archive3/deHU500g8zYS03Crat379bMLUc33/N-Log_Specification_%28En%2901.pdf#page=4)
puts 18% scene reflectance at stop zero, code **372.032** (rounded 372),
and defines BT.2020 primaries with D65 white. This is a comparator,
not an assertion that the archived RAW maps linearly to reflectance or
that its RGB/YCC basis matches that gamut.

Separately synthesize flat Bayer quads from a neutral ramp, 13 neutral
steps, 12 RGB patches, 24 shadow steps (0–1%), and 24 highlight steps
(3.5–100%). Declare a linear scene mapping: add the model RAW14 black
1008, multiply the signal relative to RAW14 span by the measured
exposure, clip at 16383, divide by four and round to RAW12. This is a
chosen chart scale with unity white at 1.0, **not** a fit of FE55. Include
the separate old `RAW12/4095` convention, which has no added black or
exposure.

| Inputs marked “18%” | RAW12 RGB equal code | N-Log Y10 | Off Y10 |
| --- | ---: | ---: | ---: |
| Fixed code fraction 0.18 (both builds) | 737 | 715 | 698 |
| Declared scene, C1.70 at 2.095 | 1701 | 881 | 959 |
| Declared scene, C1.70 at 16.765 | 4095 | 1004 | 1023 |
| Declared scene, C1.62 at 1 either way | 944 | 768 | 804 |

For C1.70 the neutral ramp first reaches RAW12 4095 at declared scene
0.4781→0.0596. N-Log keeps **12→2** distinct values across the 24
highlight patches; its ramp uses 303→61 Y codes and never reaches
Y1023. Lost highlight distinctions here therefore precede the output
rail. Off retains 11→2 highlight values and its pre-quantization Y
exceeds the 10-bit diagnostic rail in 143,700→283,290 chart quads.
Both profiles show 24 distinct steps on the black-referenced shadow
ramp; the no-black nominal arm condenses those 24 into one. This is a
counterexample to interpreting a fixed RAW fractional ramp as a
physical shadow test. Code prevalence is chart-dependent.

Fixed RAW12 737 on the observed N-Log background yields 715. On C1.70
replace **only** the measured Off RGB windows, primary matrix, YCC
matrix, or Y2Y/Y2C blend and tables: respectively **434, 735, 715, 948**
for gray Y. The YCC-only swap changes gray Cb/Cr from 537/555 to
596/610 at the same Y. These single changes do not sum to the full Off
result because the stages compose nonlinearly. Neither clipping nor a
simple offset alone explains the transfer discrepancy; the color basis,
transfer and scene normalization remain separate unknowns.

## Reproduction and limits

```sh
"$py" scripts/check_nikon_exposure_profile.py "$model" "$private_output" \
  --capture-170 "$live27/data/live170" --capture-162 "$live27/data/live162"
"$py" -m unittest discover -s tests -p test_nikon_exposure_profile.py
```

Reuse pinned `663416a2` Sensor/FE and MIPU sources; macOS arm64, Python
3.9.6, NumPy 2.0.2, Apple clang 21, FFmpeg 6 with `drawtext`. The private
report binds original scene, log, master, RAW, register and W8 hashes;
private PNGs show the archival diagonal, same-scene four-way crossover,
and diagnostic chart on each build. Their common 709 preview is not a
calibrated rendition or the Nikon display transform. Five focused unit
checks cover explicit black and nominal mappings, exposure-factor
isolation, profile interaction, RAW12 Bayer packing and the diagnostic
quantizer. No QEMU run or physical camera/sensor operations.

Next: establish a same-generation, independently calibrated input
exposure and color basis before fitting or validating any physical
N-Log correction. Do not use the code differences as a camera LUT.

<details>
<summary>Evidence graph · factor exposure from measured profile</summary>

<!-- research-graph -->
```json
{
  "id": "exp.nikon-exposure-profile",
  "label": "Live27 archived profile crossover at fixed RAW and fixed scene",
  "anchor": "nikon-exposure-profile",
  "runs": {
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"},
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"}
  },
  "scripts": ["scripts/check_nikon_exposure_profile.py", "scripts/check_nikon_live.py", "scripts/check_nikon_live_color.py", "scripts/check_nikon_raw_precision.py", "scripts/check_nikon_nlog_scale.py", "scripts/check_nikon_color_fidelity.py"],
  "conditions": "Hash-bound Live27 archived FE55, first evaluated Off and first stored Off jobs; separate same-scene exposure-only render and fixed-RAW measured profile crossover; explicit synthetic scene and raw-fraction ladders.",
  "limits": "Pinned host Sensor/FE and MIPU arithmetic; synthetic source, separate diagnostic quantization, no new guest execution, stock IIP, physical AE, transfer calibration, native N-Log REC or hardware test.",
  "nodes": [
    {"id": "claim.nikon-exposure-profile-fixed", "label": "Changing only the full archived develop profile alters luma and chroma on the exact same input RAW; changing profile is not equivalent to changing input exposure.", "evidence": ["emulated"], "hypothesis": "supported"},
    {"id": "claim.nikon-exposure-profile-raw-clip", "label": "On C1.70 the recorded exposure scenario merges distinct synthetic highlights at the RAW ceiling although the N-Log diagnostic luma remains below the output rail.", "builds": ["C1.70"], "evidence": ["emulated"], "hypothesis": "supported"},
    {"id": "claim.nikon-exposure-profile-unity", "label": "With the observed C1.62 1-to-1 multiplier, the fixed-scene exposure factor alone changes RAW or developed codes.", "builds": ["C1.62"], "evidence": ["emulated"], "hypothesis": "refuted"},
    {"id": "question.nikon-exposure-profile-calibration", "label": "Which independent same-generation exposure and color reference binds physical RAW to the Nikon N-Log reflectance and gamut scale?", "evidence": ["unverified"], "hypothesis": "open"}
  ],
  "edges": [
    ["exp.nikon-exposure-profile", "depends_on", "exp.nikon-live-recording"],
    ["exp.nikon-exposure-profile", "depends_on", "exp.nikon-live-color"],
    ["exp.nikon-exposure-profile", "depends_on", "exp.nikon-color-fidelity"],
    ["exp.nikon-exposure-profile", "depends_on", "exp.nikon-nlog-scale"]
  ]
}
```
</details>
