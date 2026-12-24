<a id="nikon-encoder-capability"></a>
# What the stock AVC driver requests at its first wait

**C1.70 PASS · C1.62 verification PASS.** All 34 preset rows reach the
same profile, candidate chroma/depth and color fields. No tested row
requests a different depth. This is **not** an EXPEED capability ceiling
or proof of encoded samples. Physical support for 10-bit input and
output remains **open**. Hardware NO-GO.

## Question and prediction

Could changing the stock preset, inlet tag or pitch select another format?
Look for different profile/depth stores, not just a larger pitch, bitrate or
Level. The earlier [constructor fragments and FHD SPS templates](../RESEARCH.md#avc-configuration-sps-templates-and-derived-video-state)
did not follow every row into the driver. This extends the two
[lower OPEN presets](avc-skip-model.md#skip-stock), not the separate
[host encoder](avc-sample-depth.md#avc-sample-depth).

## Original code and test boundary

Use the [stock EG masters, hashes and extraction provenance](mipu-avc-frame-identity.md#inputs-and-method).
ARM/Thumb runtime addresses in hex; subtract `10020000` for master file
offsets only. Both 34 × 32-byte ROM tables SHA-256:
`139acdf7632ec66ea7657570349d656a1194e261d4c7aec0e701bf44a2b0c6c2`.

| Landmark | C1.70 | C1.62 |
| --- | --- | --- |
| Table / copy call | `1091D594 / 10523E22` | `1091AA14 / 105204C6` |
| Setup / constructor | `104A4CD0 / 104BE39A` | `104A3E00 / 104BA8DE` |
| Adapter / descriptor builder | `10488238 / 104D9CC4` | `10487368 / 104D63D4` |
| Config writer / CPU store | `104BE748 / 1051F25C` | `104BAC8C / 1051B900` |

`static` — Profile byte +60 is set to 100 at `104BE3CE / 104BA912`.
The stores starting at `104BE4B8 / 104BA9FC` set words +70,+74 to
0,1 and bytes +78,+79 to 0,0. The writer packs those four fields
into +E48 (calls at `104BE890 / 104BADD4`). Offsets are hex. The
adapter takes two pitches, active dimensions, crop and two bases;
the first descriptor halfword is not forwarded as a format field.

`emulated` — Fresh Unicorn state per case. Supply only family, rate
index and quality at lower OPEN; other optional settings clear. Reuse
the native service with modeled work areas, power IRQ, timer turns,
task scheduling, selected heap, lock and cache services. Submit six
synthetic 28-byte descriptors with distinct Y/C addresses, zero crop,
active width as pitch and storage height rounded up to 32. Observe the
original ROM copy, configuration object, two three-entry builder calls,
and **ordered CPU writes** to `24070000..24070FFF` during submission.
No such writes on turns 1–5. Stop at the first device wait on turn 6.
No host codec, emulated device reply, pixel DMA, REC admission, file,
camera or measured frame rate. These are lower presets, not proof all
are user-selectable.

## Results on each master

Rates are nominal ROM ratios (fractional labels rounded); bitrate pairs
are maximum/target in decimal Mb/s for quality 0 then 1. Level and
+E0C are decimal. +E10 is hex, one entry per rate index.

| Rows | Preset rates | ROM rates Q0; Q1 | Level Q0; Q1 | +E0C | +E10 |
| --- | --- | --- | --- | --- | --- |
| 0–3 UHD | 59.94, 50 | 360/300 both | 61 both | 29, 25 | 1, 1 |
| 4–9 UHD | 29.97, 25, 23.98 | 144/120; 72/60 | 51 both | 29, 25, 23 | F, C, C |
| 10–13 FHD | 59.94, 50 | 56/48; 28/24 | 50; 42 | 59, 50 | 201E, 2018 |
| 14–19 FHD | 29.97, 25, 23.98 | 28/24; 14/12 | 41 both | 29, 25, 23 | 200F, 200C, 200C |
| 20–23 FHD | 119.88, 100 | 144/120; 72/60 | 51 both | 119, 100 | 3C, 30 |
| 24–27 HD | 59.94, 50 | 28/24; 14/12 | 41 both | 59, 50 | 201E, 2018 |
| 28–33 FHD | 119.88, 100, 119.88 | 144/120; 72/60 | 51 both | 119, 100, 119 | F, C, C |

* Rows 0–3 halve the requested rates to 180/150 before the ten-bit
  right shift. All rows match the shifted target and maximum in the
  +A80/+A84 and +A88/+A8C low/high pairs. Rows 0–3 and all 119.88
  rows write +E74=7 and timing words (ticks, twice the numerator);
  the rest write 3 and zero timing words. Do not infer cadence from
  +E0C alone.
* +E00 low bits and +E04 select 3840×2160, 1920×1080 or 1280×720.
  Only FHD writes +E38/+E44 = 8000/4 instead of 0/0. Config +8=2
  accompanies order 3, +E10 high nibble 2 and programmed pairs
  3,1,2,6,4,5. With order 1, +8=0 and pairs stay in submission
  order. This contrast does not identify +8 as a depth control.
* **34/34** write +E30=100 decimal, +E48=400 hex and +E68/+E6C =
  3701/0101 hex. `inferred`: consistent with AVC High, 4:2:0,
  8/8-bit and unchanged signaling, **not** a parsed SPS for these
  runs, a pixel transform, or evidence of internal N-Log.

### Two one-variable controls per geometry

Q0, 30000/1001, FHD and UHD (rows 14 and 4). Changing only the
first halfword 2→1 changes **0/178** ordered stores per case. Doubling
all three pitch halfwords at tag 2 changes **1/178**, +480 only:
`40000780→40000F00` (FHD), `40000F00→40001E00` (UHD). The builder
still computes pitch × active height × 3/2: 3,110,400→6,220,800
and 12,441,600→24,883,200 bytes. Larger byte counts are not proof
of a wider sample interpretation. The hypothesis that either contrast
selects a distinct signaled depth is **refuted for this path**.

**Next:** seek an independent stock producer of the format fields
and a corresponding input unpacking contract. Without measured low
bits at both input and decoded output, do not claim high-precision
recording or rule out other hardware modes.

## Offline replay

Base `6b50c4b1547b39c6dbf40e60d5d986e92f4178fd` plus this card's
[checker](../../scripts/check_nikon_encoder_capability.py) and
[negative tests](../../tests/test_nikon_encoder_capability.py).
macOS arm64, Python 3.9.6, Unicorn 2.1.4. Each replay passed 34 rows
and four contrasts; five public tests passed.

```sh
.venv/bin/python scripts/check_nikon_encoder_capability.py C1.70 work/analysis/Z6_2_0170/eg1850_mas_01700.bin
.venv/bin/python scripts/check_nikon_encoder_capability.py C1.62 work/analysis/Z6_2_0162/eg1850_mas_0162a.bin
.venv/bin/python -m unittest discover -s tests -p test_nikon_encoder_capability.py
```

<details>
<summary>Evidence graph · configuration, not physical capability</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-encoder-capability",
  "label":"Stock lower AVC setup and first device wait across 34 ROM rows",
  "anchor":"nikon-encoder-capability",
  "runs":{
    "C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},
    "C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}
  },
  "scripts":["scripts/check_nikon_encoder_capability.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_avc_service.py","scripts/trace_card_avc.py","scripts/trace_iip_completion.py","scripts/trace_mipu_wait.py"],
  "conditions":"Fresh lower OPEN per preset, six synthetic descriptors, first device wait. Tag and pitch varied separately on two geometries.",
  "limits":"No device response, pixel unpacking, SPS output, REC admission or physical capability test.",
  "nodes":[
    {"id":"object.nikon-encoder-init","label":"Stock AVC configuration constructor","space":"runtime-code","addresses":{"C1.70":"0x104BE39A","C1.62":"0x104BA8DE"}},
    {"id":"object.nikon-encoder-depth","label":"Packed candidate chroma and sample depth fields","space":"mmio","addresses":{"C1.70":"0x24070E48","C1.62":"0x24070E48"}},
    {"id":"condition.nikon-encoder-wait","label":"Lower presets and controlled descriptors only. No codec reply or pixel consumption."},
    {"id":"claim.nikon-encoder-fields","label":"All 34 presets write profile-like 100 and E48=0x400 despite different geometry, order, rates and Levels.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-encoder-contrast","label":"Changing the inlet tag or doubling pitch selects different signaled depth in the FHD and UHD 30000/1001 controls.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-encoder-unpack","label":"Is there an independent stock format producer and a matching high-precision input unpacker?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["question.nikon-encoder-unpack","depends_on","claim.nikon-route-quartet"],
    ["exp.nikon-encoder-capability","depends_on","exp.avc-skip-model"],
    ["claim.nikon-encoder-fields","depends_on","object.nikon-encoder-init"],
    ["claim.nikon-encoder-fields","depends_on","object.nikon-encoder-depth"],
    ["claim.nikon-encoder-contrast","limited_by","condition.nikon-encoder-wait"],
    ["question.nikon-encoder-unpack","limited_by","condition.nikon-encoder-wait"],
    ["question.nikon-encoder-unpack","depends_on","question.avc-sample-depth-native"]
  ]
}
```

</details>
