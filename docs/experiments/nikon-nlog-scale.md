# Is the approximate ×8 N-Log match an exposure normalization?

<a id="nikon-nlog-scale"></a>
## Question and status

**C1.70 PASS; C1.62 PASS (decisive regression). Hardware NO-GO.**
[#61](nikon-pre-y2y.md#nikon-pre-y2y-exposure) found a much closer
pre-Y2Y comparison at a fixed ×8 than at ×1. That ×8 was a candidate
from a prior table search, not an observed exposure gain. Test it
independently at the ROM knots (no image, matrix, Y2Y, or fit) and ask
whether exposure and gain placements with equal nominal products are
interchangeable in the pinned sensor → FE → MIPU model. The exact-scale
and interchangeable-placement hypotheses are **refuted** under these
conditions. The physical scene-to-log scale remains **open**.

## Sources and input identity

Base `d2aa2b3`; original EG load base `0x10020000`. Subtract it from
the runtime addresses below for file offsets. Require the exact extracted
master, the six matched ROM upload-window hashes, the no-refresh
poison control, and the same ordinary gain ROM hashes as
[#61](nikon-pre-y2y.md#nikon-pre-y2y). Only the conditioned RGB chooser
has an N-Log input; the stock recording path is not running.

| Build | EG master SHA-256 | RGB6 ROM start / chooser / upload store (runtime) |
| --- | --- | --- |
| C1.70 | `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` | `0x11C164AE / 0x1036DD70 / 0x1036EBD2` |
| C1.62 | `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` | `0x11BFDB1E / 0x1036D574 / 0x1036E3D6` |

- [Baeyens/qemu-expeed, main at 663416a2eebf](https://github.com/abaeyens/qemu-expeed/tree/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu):
  `sensor_model.c` (`sensor_exposure`, `sensor_readout`), `fe_model.c`
  (`fe_render`, `fe_digital_gain`), `mipu_model.c` (`tone_knots`,
  `mipu_job_from_regs`, `mipu_model_develop`) execute unchanged. The
  wrappers `z6ii_sensor.c` (`sensor_exposure_now`, `sensor_exposure_factor`,
  `z6ii_sensor_config`) and `expeed6_mipu.c` (`mipu_fe_produce`,
  `fe_dgains`) are hash-checked static evidence; the harness does not
  boot the device or execute those wrappers. All source and header hashes
  are pinned in the runner or [frontend registry](../../scripts/check_frontend_model_writer.py)
  and included in the report.
- [Nikon N-Log v1.0.0 §2](https://download.nikonimglib.com/archive4/WWuOR00CGNjC04dNyIW74y9tBN58/N-Log_Specification_%28En%2901.pdf),
  PDF SHA-256 `037f4dbd8bce2e63b17e3400588131e4b3a17c12fe058320b30de17a907715b4`;
  [formula implementation](../../scripts/check_nlog_tables.py) SHA-256
  `38a9ca0275a2a10f3f8f79823e03687f6804670b6434effc763653a115aabf11`.
  Code mapping here is `Q15 × 1023/32768` for direct comparison, not
  inferred device packing or range.
- Neutral FHD scene before exposure: equal RGGB sites at
  0, 1008, 1088, 1248, 2008, 5008 and 16383; no crop, resize, compand
  or DPCM. LE16 scene SHA-256
  `f38617fdfefad5aa719ea58c63abc42d30ce45922b5061ff2fd85027cc2e1502`.
  Each FE output is checked against an independent per-site predictor
  and exact RAW12 packing roundtrip. Unchanged C then develops those
  exact bytes. As in #61, geometry, ordinary matrices and gains,
  conditioned snapshot/refresh and auxiliary records remain substitutions.

<a id="nikon-nlog-rom-domain"></a>
## ROM evidence without the pixel pipeline

`static`, `emulated`. The ×8 interpretation compared
`x=8·RAW12/4095` at zero offset and unit site gain. Since the C model
widens RAW12 by four, its equivalent ROM input denominator is **2047.5**
widened units per unit reflectance. No ×8 multiplier is applied by the
firmware replay or by the normal model RAW12 widening.

**Stock grid anchor.** Reuse the independent initializer slice from local
research commit `12cbf244203fd6d94d65dddbf42ef235f45fca5d`,
`scripts/trace_mipu_tone.py:grid_witness`, but verify the binding with a
poisoned output-pointer control. On C1.70 the slice at `0x104112EC`
binds pairs pointing to `0x108B0C90/0x108B0E30/0x108B0FD0`;
on C1.62, `0x10410404` binds `0x108AE110/0x108AE2B0/0x108AE450`.
Stopping immediately before the final pointer store
(`0x10411312/0x1041042A`) preserves poison despite all six inner stores.
Executing it binds the six pointers. All three native tables agree with
the model's first 204 input coordinates and terminate in 32767 (then a
zero after the payload); the model's last knot is 32768. This is a
separate identity initializer, not an observed hardware interpolation
sequence for the N-Log LUT. The following probes use only coordinates
shared by both grids.

Inspect the verified ROM payload at those coordinates:

| Nikon formula evaluated at scene coordinate | R/B knots bracketing the reference code | Implied scale interval, if one fixed zero-origin mapping held |
| --- | --- | --- |
| 0.18 | 384–416 | 7.0875–7.6781 |
| 0.328 (start of log branch) | 704–736 | 7.2998–7.6316 |
| 0.90 | 1920–1984 | 7.4304–7.6781 |
| 1.00 | 2176–2304 | 7.1094–7.5276 |

For example, ×8 predicts the 0.328 code near index **671.58**, below
the bracket. These are **output code crossings**, not independently
located physical breakpoints or a fit for a new scale. G differs from
R/B at knots 1–44 (through index 512); the high-code result uses R/B.

In the logarithmic branch, a zero-origin linear rescale of the index
can translate the curve but cannot change the octave step
`150 ln(2) × 32768/1023 = 3330.359` Q15. Inspect direct knot pairs
starting at 1024, 2048, 4096 and 8192; both endpoints of each pair are
above the document's join code. The rounded-documentary positive control
gives **3330 / 3331 / 3330 / 3330**; the retained ROM gives
**3338 / 3349 / 3372 / 3416**; the ordinary payload is the different-shape
negative control (**2696 / 3693 / 5061 / 5912**). The ROM deltas grow
beyond the tolerance from rounding two endpoints. This excludes an exact
scale-only logarithmic match in those named units without attributing the
difference to a particular firmware algorithm. The ROM begins at 4096
and reaches 32736 at index 30464, both compatible with a five-bit left
shift at those points; **190/205** R/B words are not multiples of 32.
A left shift of already integer 10-bit codes is not the storage form
of the full inspected LUT. Using 32 units per code instead of
32768/1023 would predict a constant step of 3327.106 and does not
remove the counterexample.

<a id="nikon-nlog-source-order"></a>
## Source normalization and gain locations

`static`, `emulated`. The model's absolute exposure factor comes
from `sensor_exposure_now`: `sens/e0`, with scene-specific
`e0=t0·ISO0/100` and fallback one if exposure is unavailable. The
rendering wrapper rounds the factor to increments of 1/200. In the
timing fixture, the C exposure function calculates
`sens=t·gain·HCG/1.121` (HCG multiplier one in this arm); the
integration times 0.1/0.4/0.8 s, unity gain and declared scene
0.1 s at ISO 100 yield factors **0.890/3.570/7.135**.
They are in exact 1:4:8 proportion **before the producer rounds**,
but eight times the shutter does not prescribe an absolute ×8 factor.
The timing-derived ×7.135 lane at scene site 2008 gives RAW12 2036.
A deliberately invalid timing value (frame length shorter than
twice SHR) is rejected by the original C exposure function.

The source model defines black **1008** and white **16383** in its
14-bit units. Exposure changes the signal relative to black and clips
to 0…16383. FE digital gain uses the same pedestal, **after** that
clip, and clips again before rounding and packing 12 bits. Consequently
unity maps those levels to RAW12 252 and 4095. The latter widens to
16380, not 16383, and after the modeled black subtraction the
maximum no-site-gain tone input is **15372**, not the LUT end **32768**.
In the MIPU experiment, supply pre-site −1008, Q8 unity, zero post
and index offsets, the conditioned RGB payload, ordinary matrices and
unity Y2Y/Y2C unless stated otherwise. The scene white below is the
model clip limit, **not** known reflectance 1.0.

| Gain placement | RAW12 at scene 2008 / scene white | R tone index at scene white | Y8 at scene 2008 / scene white |
| --- | --- | ---: | --- |
| All unity | 502 / 4095 | 15372 | 125 / 228 |
| Sensor ×4 or FE ×4 | 1252 / 4095 | 15372 | 177 / 228 |
| Sensor ×8 → FE ×0.5 | 1252 / 2174 | 7688 | 177 / 201 |
| MIPU site ×4 instead | 502 / 4095 | 32768 | 177 / 255 |

Sensor ×4 and FE ×4 are byte-identical across full RAW12 and all C
output planes (positive); all three placements agree from black
through scene code 2008, but the split/late placements are not
equivalent on the full frame. In particular later ×0.5 cannot restore
the highlights lost to earlier sensor clipping. Moving the gain after
RAW to the MIPU site bypasses that upper clip for multiplication; it
can reach the model's tone ceiling. Omitting only pre-site black
subtraction changes Y at the model black from **32 to 125**; restoring
only the ordinary Y2Y/Y2C tables instead keeps the tone index zero
but changes Y from **32 to 19**. These isolate where black and gains
act, not their physical calibration or native profile programming.

**First missing transition (`unverified`).** No same-generation
witness supplies a calibrated scene exposure/white and channel basis
to the RAW input then shows the recording-path N-Log gain, offsets,
matrix and RGB/YCC commit for that input. This run starts with
synthetic sensor samples/exposure; the native RGB route and host
developer are separate. It does not settle the origin of the physical
scale, black/white values, native packing/transfer, any HDMI signal
or internal recording. Next: attribute the sensor/exposure and FE
gain/RAW values to the same effective N-Log job and retain all
relevant MIPU windows at its commit without table substitution.

## Reproduce

From the repository root, `$py` is the pinned analysis Python,
`$model` is an unmodified local pin's `qemu/` source directory,
`$spec` the local N-Log PDF and `$m170`/`$m162` the extracted masters.
First used C1.70 alone, then the combined invocation for C1.62 regression.
arm64, Python 3.9.6 / NumPy 2.0.2 / Unicorn 2.1.4, Apple clang C11 `-O2`.

```sh
"$py" -B -m unittest discover -s tests -p test_nikon_nlog_scale.py
"$py" -B scripts/check_nikon_nlog_scale.py --model "$model" --nikon-spec "$spec" \
  --master-170 "$m170" --master-162 "$m162"
```

Local two-build JSON SHA-256:
`b51892b71cf2a824e646099e2f14a3926624db5f865bb25f6c76cdf5c42ec0b4`.
The unchanged #61 two-build command also reproduced its published run
JSON SHA-256 `bd659f03ddc1046955423367eff31402d92576ec7188188e9b36f006edd81f81`.
Keep private inputs and run JSON local. Deliverables: this card and graph,
STATUS, [runner](../../scripts/check_nikon_nlog_scale.py) and
[public numerical controls](../../tests/test_nikon_nlog_scale.py).

<details>
<summary>Evidence graph · independent N-Log scale and exposure-order controls</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-nlog-scale",
  "label":"N-Log ROM coordinates and model exposure normalization",
  "anchor":"nikon-nlog-scale",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_nlog_scale.py","scripts/analyze_frame_producer.py","scripts/check_nikon_rgb_route.py","scripts/check_frontend_model_writer.py","scripts/check_nikon_color_fidelity.py","scripts/check_nlog_tables.py","scripts/color_bench.py"],
  "conditions":"Independent firmware ROM knots interpreted on the pinned model grid; separate model source/timing/FE/RAW12 runs with explicit exposure and gain controls, then conditioned RGB develop.",
  "limits":"No scene calibration, actual N-Log RAW-to-commit transition, measured physical levels or hardware recording.",
  "nodes":[
    {"id":"condition.nikon-nlog-scale-synthetic","label":"Hash-verified ROM and source C plus synthetic sensor codes; ordinary matrices and explicit black/gain controls."},
    {"id":"object.nikon-nlog-grid-bind","label":"Stock identity table binding store (separate initializer)","anchor":"nikon-nlog-rom-domain","space":"runtime-code","addresses":{"C1.70":"0x10411312","C1.62":"0x1041042a"}},
    {"id":"claim.nikon-nlog-scale-exact","label":"The conditioned R/B ROM is exactly the documentary log on a scaled, zero-origin model index before YCC/Y2Y.","anchor":"nikon-nlog-rom-domain","evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-nlog-gain-equivalence","label":"Equal nominal products of sensor, FE and MIPU gain are equivalent across the pinned model's clipping and RAW12 boundary.","anchor":"nikon-nlog-source-order","evidence":["static","emulated"],"hypothesis":"refuted"}
  ],
  "edges":[
    ["exp.nikon-nlog-scale","depends_on","exp.nikon-pre-y2y"],
    ["claim.nikon-nlog-scale-exact","depends_on","object.nikon-nlog-grid-bind"],
    ["claim.nikon-nlog-scale-exact","limited_by","condition.nikon-nlog-scale-synthetic"],
    ["claim.nikon-nlog-gain-equivalence","limited_by","condition.nikon-nlog-scale-synthetic"]
  ]
}
```
</details>
