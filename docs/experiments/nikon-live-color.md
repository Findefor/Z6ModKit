<a id="nikon-live-color"></a>
# Cold native color before REC: same scene, same RAW?

## Discriminators

**C1.70 PASS** (primary); **C1.62 PASS** (decisive regression).
Hardware NO-GO. Is a saved N-Log request merely a recording restriction,
or are different pixels **already in W1** when REC is denied? If only
the gate changes, the same scene and FE ordinal should not produce
profile-specific register files matching all six ROM windows. If only
exposure changes, a byte-identical RAW and common luma path up to RGB
should yield identical Y. If the internal encoder actually consumes this
W1, expect programmed input slots and a corresponding AVC plane read.
Use Off as the positive recording control, HLG as a distinct override
sharing the denial, and separate whole-register host controls below.

This narrows [the pre-Y2Y gap](nikon-pre-y2y.md#nikon-pre-y2y-placement)
for **synthetic pre-REC** generations. The earlier chart used conditional
RGB, ordinary matrices and deliberate gain substitutions. None of those
choices are injected into these guests. No new proof of calibrated scene
reflectance, a live recording worker refresh, physical HDMI transport,
an N-Log file, bit packing, or a usable internal mode.

## Inputs and observation

Base `a40ff8f` plus this change. Original ARM/Thumb EG masters, runtime
base `0x10020000`; subtract it for file offsets, not for RAM addresses.

| Build | EG SHA-256 | Off / N-Log / HLG RGB array VA | cache commit / condition return PC |
| --- | --- | --- | --- |
| C1.70 | `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` | 11AD965A / 11C164AE / 11C19094 | 10459E28 / 1024727E |
| C1.62 | `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` | 11AC0CCA / 11BFDB1E / 11C00704 | 10458F54 / 10247142 |

[Stock extraction and boot assumptions](avc-w8-full-movie.md),
[DDC, REC and virtual medium](nikon-fidelity.md#nikon-rec),
[late observed inputs](nikon-avc-inputs.md). Fresh defaults guest then
a fresh record guest **per arm**, not a transferred RAM image. FHD30,
synthetic working card, movie lever at 20 s, modeled HPD at 22 s,
class-1 DDC, ten-bit request, one REC down/up at 35/35.1, observe
through 36 s. The time limit tests onset, **not** file completion.
Match initial scene, defaults, card and all six EX inputs within build;
different flash images, requests and live snapshots. No live code patch,
forced table, REC bypass, lower OPEN, or firmware write.

[Baeyens/qemu-expeed main 663416a2](https://github.com/abaeyens/qemu-expeed/tree/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu)
plus the pinned [journal](nikon-lineage.md) and AVC input observers.
One new read-only log after `mipu_fe_produce` calls `fe_render`: geometry,
rounded exposure (hex float), green register pair, four applied gains,
compand hash and four mirror addresses. No new guest breakpoint.
`run_w8_full_movie.scene` and direct generation bars, not camera RAW:
6064×4040 NKSCENE1 SHA-256
`6be9a2c779b0598794ea661b47e2eabbd503da74bd46c111f2755893886c0d81`;
after inserting the eight 14-bit 1012/1480 bars of ordinal **55**,
sample-array SHA-256
`4b03eee73317a340f7cd2c821b976f6d83bfc714b03d1ffe140fa0a2ab8ab068`.
The FE ordinal is not a timestamp or an encoder sequence number.

<a id="live-color-exposure"></a>
## Exposure, decoded register inputs and pixels

`static`, `emulated`. In `z6ii_sensor.c:sensor_exposure_now`,
`sensor_model.c:sensor_exposure` and `expeed6_mipu.c:mipu_fe_produce`,
the multiplier is sensitivity divided by scene reference
`0.01 s × 100 / 100`, rounded to increments of 1/200. Sensitivity
is integration seconds times the model gain times HCG (1 or 5.09),
divided by 1.121. The factor alone cannot separate these terms.
The wrapper can fall back to one. Its `FW_SENSOR_PARAMS_VA` stays at
C1.70's `C18A7694` in **both** boots (`z6ii_fw.h` SHA-256
`3f8ba0ec541d2c2852b404a5c0d2d6226816d962037a97d22e21d32cb1c073fd`).
Do not infer C1.62 sensor timing from a successful model replay.

After scene sampling, `sensor_readout` scales around black 1008;
`fe_digital_gain` independently applies the green-pair average /4096
to all four sites, also around 1008. Both stages clip. Resize 6064×1138
to 2022×1138, packed RAW12, no DPCM, stride 3040. Check **all**
3,459,520 FE bytes by running the source C anew on the reconstructed
scene. All four mirrors written; the recorded mask must identify
the actual MIPU address. Match 3,435,200 transferred bytes (1130 full
rows), offsets 4,4. Separately rerun `mipu_job_from_regs` and
`mipu_model_develop` on the observed register file and RAW; only output
routing is redirected to tight host buffers. Compare every Y and C byte.

| Build / profile | renders | factor | FE Q12 | RAW low/high | developed Y and W1 Y low/high | REC cache |
| --- | ---: | ---: | ---: | --- | --- | --- |
| 1.70 Off | 125 | 16.765 | 4102 | 269/2233 | 14/248 | 1:0 |
| 1.70 N-Log | 125 | 2.095 | 4103 | 254/500 | 49/153 | 0:512 |
| 1.70 HLG | 124 | 2.095 | 4103 | 254/500 | 31/189 | 0:1024 |
| 1.62 Off | 125 | 1.0 | 4102 | 253/370 | 3/68 | 1:0 |
| 1.62 N-Log | 125 | 1.0 | 4103 | 253/370 | 46/126 | 0:512 |
| 1.62 HLG | 125 | 1.0 | 4103 | 253/370 | 28/151 | 0:1024 |

The C1.70 factors stay constant across the counted renders. Off/N-Log
is **8.0024**, not a measured scene-to-N-Log LUT scale. Off differs by
3,117,080 packed bytes. In contrast, **N-Log and HLG give identical
RAW**, SHA-256 `45812f1600a5bdb39db4277d1e8c02e8c9decdc1e9aa41190fe835f2abf2a7b9`,
despite reading different mirrors (8448DC00 vs 85D1B800). All
2,275,820 developed Y bytes and 2,073,512 of 2,073,600 W1 Y bytes differ;
also 1,137,554 developed C and 1,036,459 W1 C bytes. This directly
refutes exposure alone. No cross-guest writer attribution.

On C1.62 the N-Log and HLG RAW also match byte for byte
(`d7ef20e3f1b6b25f87bb9dd7403c58db5fc018577443fd52b75b9f169cc327b1`).
All 2,275,820 developed Y and all 2,073,600 W1 Y bytes change.
Despite the identical **bar** input levels, Off differs by 483,797
packed RAW bytes. The constant model factor one does not distinguish
a fallback from a valid unity response.

MIPU offsets are register-relative. RGGB Q8 `[884,512,512,684]`
at +708, pre −1008, post +300, tone offset 270. The ordered pair of
CPU0 conversions between jobs 54 and 55 uses choice 1; the two
overrides share the preset pointer, not their full RGB windows.
At +3900…+4120 check all six 205-halfword arrays plus padding against
the build's original ROM, **not** a preset name or single channel.
Off repeats the ordinary bank pair for each color. Both banks are
observed; the pinned developer actually consumes the first per color.

| FE55 inputs | Off | N-Log | HLG |
| --- | --- | --- | --- |
| converted word | 84888C | 808080 | 828284 |
| primary Q10, +B00 | identity ×1024 | [951,322,−249; −59,1511,−428; 12,−253,1265] | same as N-Log |
| YCC Q9, +B64 | [200,313,−1; −61,−531,592; 498,−500,2] | [153,301,58; −86,−170,256; 256,−214,−42] | same as N-Log |
| Y2Y A/B Q12 range | 154–6170 / 247–5932 | both 4096 | both 4096 |
| Y2C A/B Q12 range | both 614–7137 | both 4096 | both 4100–4900 |

Weights +BAC = [256,0]. On C1.70 the two override arms share bar
tone indices [55,43,52] and [3190,1652,2854]. At the low bar RGB Q15
is [6637,5971,6542] vs [4628,3603,4498]. The independent flat-quad
predictor and the C output agree on the bar Ys. In this model Y2C
affects only chroma; identical RAW, site, matrix and unity Y2Y
isolate the luma difference to RGB lookup. Not a measured BT.2020
conversion or proof of the physical transfer function.

### Separate host control, not a guest or an IIP continuation

Run each FE55 RAW through each **intact** captured register file via
the same pinned C, resolving its input address against that host buffer.
No table replacements. All three diagonal Y and C planes must exactly
match the corresponding guest. Low/high Y at the two bar interiors:

| RAW source | Off registers | N-Log registers | HLG registers |
| --- | --- | --- | --- |
| 1.70 Off | 14/248 | 71/232 | 63/247 |
| 1.70 N-Log or HLG | 4/119 | 49/153 | 31/189 |
| 1.62 Off | 3/68 | 46/126 | 28/151 |
| 1.62 N-Log or HLG | 3/68 | 46/126 | 28/151 |

These are whole-set differences, not a single-coefficient fit. In
each build two identical override RAW inputs give identical rows;
they are shown once, not counted as independent stimulus levels.

<a id="live-color-boundary"></a>
## Last common model unit and actual consumption

`emulated`. On the selected developer **58**, the W8 input is
EDB82C00/EDEC5020 (3024 pitch, 2014 active bytes per row). Check
the independent sealed journal and the online comparisons. Across
1,695 Y/C rows, 75,090 callbacks count **5,343,106** in-scope read
bytes with repetition. All resolve to this MIPU store; 164,696
additional bytes outside that monitored range are not attributed.
No blanket statement about unmarked writers or other generations.

Read `iip_model.c:render` / `iip_out_run` in the pinned source: a
star means reuse of a completed evaluator unit, not a new W8 read.
On this turn the completed paths under one evaluator are:

- W3, 1024×576: `w3<31<2a<(10000000)14<3d<2d<(10000000)w8`
  (the W8 read occurs here).
- W1, 1920×1080, pitch 1920: `w1<35<48<2d*`. Both planes at
  8E359000/8E558E00 have ordered successful writes and matching dumps.
- W2, 1920×1080, pitch 2880: `w2<36<29<(10000000)14*`.
  W4, 1024×576: `w4<37<2b<(10000000)14*`.

Thus **0x2D** is the last shared modeled unit for W1 and the display
branches; **0x14** is shared farther along the latter. W2's wide
display geometry and W3/W4's preview-sized jobs are not observations
of a physical HDMI transmitter or panel. W1 is a candidate internal
surface, not evidence of enqueue or an encoder load.

| Build | W1 time ns Off / N-Log / HLG | Off START ns | First actual Off AVC load ns / scoped FE |
| --- | --- | ---: | --- |
| 1.70 | 33674409360 / 33683678800 / 33717048800 | 35319876112 | 35717620840 / 108 |
| 1.62 | 33683678800 / 33683678800 / 33683300176 | 35328201600 | 35758130840 / 108 |

The committed cache, live depth/tone triple and the per-key scalar
are separate evidence from the RGB windows. N-Log [0,1,0] and HLG
[0,0,1] both have a successful input dispatch to the condition, but
**scalar zero before intent**, not failure of START. No observed
AVC input-slot program, sync, read or NAL anywhere in these arms.
Off [0,0,0] reaches intent, admission, successful START and AVC.
Its first load is not FE55: the matching W1 bytes alone do not
confirm FE108, which also requires the matching developer stores,
IIP reader byte counts and marker. The Off runs have 9 and 8 picture NALs
respectively, one load each. Do not transfer that read to either
override or report a closed file from the 36 s window.

The original C1.70 N-Log observer without the new FE log also ran
through **48 s**, REC at 35 and 38. Same initial fingerprint,
identical FE55 developer fixture, sealed source attribution, W1 time
and planes, two observed zero returns, and no intent, AVC slot
program, sync (including reset), owner/diagnostic activity, load or NAL.
This controls the selected branch and observation window only.

**Supported:** native guest settings already differ at development and
W1. **Refuted in scope:** those W1 pixels are consumed by AVC before
the denial. **Open:** actual panel/HDMI readout, calibrated color
basis and a native admitted N-Log encoder generation. Next, trace
an actual display read to a specific W2/W3/W4 writer; do not infer it
from geometry, reuse a separate Off admission, or force permission.

## Private reproduction

Use the [input observer recipe](nikon-avc-inputs.md), networkless
ARM64 Linux, pinned #78 journal tree read-only, this checkout's
scripts at /tools and patches at both /patch and /owner. In
`/opt/qemu-9.1.0/build` run
`python3 /tools/relink_nikon_live_color.py` with an empty private
/out. Two links gave ELF SHA-256
`2915f58c949a06b5dd81a0ca62ccb74ef34a6e488bec1550b7abb70f8162c8e1`.
Use it as QEMU. Keep all media, logs and dumps private. Use a fresh
/out and sibling capture.log for each command (redirect both streams).
Set LAB_LANE to 170 or 162. For the optional longer control use
the [previous ELF](nikon-avc-inputs.md) with the same flags and
`--tone nlog --schedule after_wide --end-at 48` instead.

```sh
export LAB_BARS=1 LAB_BYTES=1 LAB_FIXTURE=1 LAB_W1=1 LAB_LANE="$lane"
export LAB_ROWS=1 LAB_ROW_PC=1 LAB_OWNER=1 LAB_INPUTS=1
python3 /tools/run_nikon_ddc.py capture "$build" /master /vendor /out/replay \
  --arm late --observer rec --depth 10 --tone "$tone" --schedule live_color --end-at 36
# Host: existing analysis environment, pinned checkout's qemu/ directory.
"$py" -B scripts/check_nikon_live_color.py --model "$model" "$off" "$nlog" "$hlg"
# C1.70 only: append --long-control "$long_nlog"
"$py" -B -m unittest discover -s tests -p test_nikon_live_color.py
```

The launcher adds only the new paired schedule/duration. The checker
requires full native role and generation matches, not merely the saved
setting. Public controls reject a changed sixth window, wrong FE slot,
gain or ordinal, inconsistent live snapshot, late W1, unexpected slot
program, mixed scenes and crossed replay diagonal. Local JSON SHA-256:
C1.70 including long control
`224158a0a4238b4f4eeb64f23189705f4f136be055ecf58dd5356ee5322b5f4b`;
C1.62 `e8035c8fc519e72b9e0f91a22f626a14f8fe375c2dd867d57efc97014535386a`.

**Replay acceptance correction:** dropping the developer 111 stores
from either Off log kept matching W1/read hashes but left the first
load's FE generation unknown. The checker now rejects both mutations.
Independent DI, OW, slot-program and reset-only sync insertions into
the 48 s N-Log log also fail the same silence check used for both
36 s overrides. Original captures reproduce both report hashes above.

<details>
<summary>Evidence graph · live pre-REC color</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-live-color",
  "label":"Cold same-scene and same-RAW FE55 color through W1 before REC",
  "anchor":"nikon-live-color",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_live_color.py","scripts/relink_nikon_live_color.py","scripts/run_nikon_ddc.py","scripts/relink_nikon_inputs.py","scripts/check_nikon_color_fidelity.py","scripts/check_nikon_nlog_scale.py","scripts/check_nikon_rec.py","scripts/check_nikon_fidelity.py","scripts/check_nikon_lineage.py"],
  "conditions":"Separate stock cold boots, modeled DDC and card, FHD30, FE55 marker, ten-bit request, one REC at 35 s through 36 s. Off control requires first AVC FE108; no AVC activity in overrides, including the separate C1.70 48 s N-Log control. Separate whole-register host crossings.",
  "limits":"Pre-REC model pixels only. Fixed sensor parameter VA is C1.70-specific; no C1.62 exposure inference, physical transport, calibrated color or override recording.",
  "nodes":[
    {"id":"condition.nikon-live-color-model","label":"Synthetic scene and FE, fixed C1.70 sensor parameter address, observed modeled W8 and W1 traffic."},
    {"id":"claim.nikon-live-color-raw","label":"N-Log and HLG already have distinct developed and W1 luma on identical live FE55 RAW, matching their respective ROM windows.","anchor":"live-color-exposure","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-live-color-split","label":"Display-sized branches reuse unit 14 hex downstream of unit 2D hex, the latter shared with W1 on turn 55.","anchor":"live-color-boundary","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-live-color-load","label":"The stock modeled encoder reads N-Log or HLG W1 before REC denial in these boots.","anchor":"live-color-boundary","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-live-color-display","label":"Which display reader consumes the matched W2, W3 or W4 output and at what precision?","anchor":"live-color-boundary","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.nikon-live-color-raw","depends_on","claim.nikon-route"],
    ["claim.nikon-live-color-raw","limited_by","condition.nikon-live-color-model"],
    ["claim.nikon-live-color-split","depends_on","claim.nikon-live-color-raw"],
    ["claim.nikon-live-color-load","depends_on","claim.nikon-rec-mask"],
    ["claim.nikon-live-color-load","depends_on","claim.nikon-live-color-split"],
    ["claim.nikon-live-color-load","limited_by","condition.nikon-live-color-model"],
    ["claim.nikon-live-color-raw","depends_on","question.nikon-live-color-basis"],
    ["claim.nikon-live-color-load","depends_on","question.nikon-live-refresh"],
    ["question.nikon-live-color-display","depends_on","claim.nikon-live-color-split"]
  ]
}
```
</details>
