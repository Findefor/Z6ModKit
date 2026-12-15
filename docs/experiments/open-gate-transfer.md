# Z7 II Open Gate transfer boundary

<a id="open-gate-transfer"></a>
## Question and prediction

Can the Z7 II Open Gate implementation be directly transferred to stock Z6 II C1.62 or C1.70? A necessary prediction is that its resource and geometry assumptions match the corresponding Z6 II stock consumers. The resource-length comparison and original constructor runs discriminate this limited prediction; matching a number would not establish a transferable ABI or complete route. Hypothesis **refuted for direct transfer**, not a proof that Open Gate is impossible on Z6 II.

## Sources and inputs

<a id="open-gate-menu-delta"></a>
[Z7 II v0.31.0](https://github.com/JKWTCN/z7ii-extensions/commit/ac0e9eb4e9c2b011eae1149d4943c43b360e84a4) adds Open Gate menu suspension/reentry and `capture_class` diagnostics. The author reports recovery after i/main menus and e-VR disable on Z7 II (`hardware-reported`, not independently reproduced). Compared with v0.30.0 `bcfd45e50b46fd7a8c26b1bd935380d45bd217f1`, both `movie_slow_shutter_vfr.h` (Git blob `60a5e85e0243ba94a41f7791bee1a6a996adbcc4`) and `movie_slow_shutter_vfr_dispatch.h` (`972bd9f740077bfdfb11875ff535b98ab65cfcf6`) are byte-identical. This release adds no change to those STOP/drain files. The earlier conclusion that tail-time extension can mask unwritten samples still applies; see [AVC STOP comparison](avc-stop-pending.md#stop-checkpoints). None of these Z7 II menu or capture-class observations establishes corresponding Z6 II behavior.

[Z7 II v0.29.0, 4 December 2026](https://github.com/JKWTCN/z7ii-extensions/releases/tag/v0.29.0), [tree 4219f346ab150dad02ee51d987ccdcd9a607865f](https://github.com/JKWTCN/z7ii-extensions/tree/4219f346ab150dad02ee51d987ccdcd9a607865f), MIT, local `work/vendor/dec6/z7ii`: `plugins/movie_open_gate/movie_open_gate.c`, `open_gate_sensor_start.h`, `open_gate_isp_input.h`, `open_gate_mipu.h`, `open_gate_native_record.h`, `open_gate_native_writer.h`, `open_gate_live_codec.h`, `sdk/movie_raw_source.h`, `docs/movie-open-gate.md`. Author reports Z7 II C1.70 FX/MP4 2070×1380 25p 3:2 and hardware verification; this is **hardware-reported**, not independently replayed. The local v0.29.0 release has module, calibration module and WAVs; `shasum -a 256 -c SHA256SUMS` reports all eight OK. Local documentation has menu/recording photos; no MOV/MP4 source clip was found in the tree. No independent coverage measurement or frame-by-frame cadence measurement is available here; menu photographs are not such a measurement. The public tag resolves to the same pinned tree. The release API lists three Windows executables and the module ZIP. The release, pinned tree and author documentation supplied no original movie or independent coverage measurement.

Z6 II root revision `98b50d0a72405133789e340419653c25dd930cd1`. Original module load base `0x10020000`, runtime-code addresses below; C1.62 `eg1850_mas_0162a` SHA-256 `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b`, C1.70 `eg1850_mas_01700` SHA-256 `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4`. Script inputs are local stock package C1.62 and extracted master C1.70, using existing `work/.venv`. See [capture pair and boundaries](mipu-avc-frame-identity.md#recording-capture-pair) and [external-source decisions](../RESEARCH.md#external-methods-and-integration-decisions-4-december-2026). Graph context was read for `exp.capture-resource50` and `claim.capture-resource50-stop`, both builds; `index geometry` had no entry (pilot coverage gap).

## Stage-by-stage comparison

| Stage | Z7 II pinned source | Z6 II C1.62 and C1.70 evidence / remaining question |
|---|---|---|
| Sensor resource / packet | Resource `0x50` requires `0x16e000`, base identity, packet `+0xc0078` and exact 16-byte signature; sensor task shadow. | Both capture fixtures bind length `0x168000`, descriptor `0xC185EFF4` / `0xC185F468`; native producer loads at backing `+0xca0f0`, PCs `0x10301CD6` / `0x1030250E`. This is a semantic candidate, **not** evidence of the same packet, structure, or Z7 NOR origin. Actual bytes and full startup still missing. |
| Sensor window | Code selects start 28, height 1840 vs stock start 454, height 1556; receive width 2760 and separate sync/readout rows. | No traced continuous movie sensor-window packet or cadence in either build; determine native setter and actual rows before comparing. |
| Front / scaler / DMA | Adjusts front/scaler height and DMA raster, guards stock register geometry; RAW test height 1380. | No matched complete window-to-front route; original card geometry below is downstream, not sensor coverage. |
| RAW slots | Guards four stock slots and exact arena; shadows four input descriptors; stock HD RAW 1380×778, stride 2080, modified height 1380. | Frontend pool/key handoff and synthetic A/B/C/D/A controls exist, but real generation/publication, slot ownership and full-turn identity remain open. No Z7 slot address or stride transfer. |
| MIPU/IIP | Validates and modifies input and output descriptors; MIPU 2058×1372, pitch 2064. | Both card-format fixtures program IIP IRQ `0x66`, bank `0x20100000`, idle channel 15→1 and busy→2. These are native selected fixtures, not a match of Z7 descriptor semantics or continuous frames. |
| Y/C planes | Source C starts at Y + `2064*1372`; copy uses distinct destination pitch and Y/UV planes. | Pooled UHD constructor gives 3984 pitch, 2176 storage rows, active 3840×2160, gap 8,685,312, tag span 13,019,904, slot 13,028,352; general family differs (3840 pitch, tag 1). Neither proves a sensor window or pixel reads. |
| Encoder input / crop and padding | Native writer/live codec use pitch 2080, storage 1392, active 2070×1380; UV offset aligned 256 and slot aligned 512, separate preview 1920×1080. | Encoder request/service and card descriptors are independently exercised, but actual encoded plane reads, crop and resulting samples remain unverified. Storage padding is not active image. |
| Declared file geometry | Author documents 2070×1380, 25p FX MP4, not derived solely from one code constant. | No Z6 II Open Gate file or container output; declaration and frame sequence unverified. |

## Reproduction and observations

```sh
py=work/.venv/bin/python
src162='Библиотека старых прошивок/Z6_2_0162.bin'
src170=work/analysis/Z6_2_0170/eg1850_mas_01700.bin
"$py" -B scripts/analyze_frame_producer.py "$src162" --master-170 "$src170"
"$py" -B scripts/trace_card_format.py "$src162" --master-170 "$src170"
"$py" -B scripts/trace_resource50_fill.py C1.62 "$src162"
"$py" -B scripts/trace_resource50_fill.py C1.70 "$src170"
```

All four commands exited 0. Both original constructor and IIP fixtures produced the same stated outputs on both builds (**PASS**, selected fixtures). For each build, resource phase-8 and whole-resource controls: bad footer rejected with zero commands; no-fill reads 0; synthetic modeled fills read distinct tags `0x5217` and `0xa6c3` (**PASS**). Native requested lengths are `0xca100` and `0x168000`. Master-only case **BLOCKED** at external footer `0x13fffffc` (PC `0x103e2356` / `0x103e322e`). Model destination `0xc7f00000`, source `0x13e80000`, tagged offset `+0xca0f0`; supplied tag, completion and mapping do not establish factory bytes, physical transfer or actual capture timing. Previous capture-pair result is a separate fixture with zero backing and stops before load; it does not join these traces. [Limits](mipu-avc-frame-identity.md#resource50-fill-controls).

## IBIS candidate, not an IMU stream

[Original Z7 pinned fd1ac5311fe99013c554417d6215a77db6064093](https://github.com/tylermcm/nikon-z7-extensions/commit/fd1ac5311fe99013c554417d6215a77db6064093), local `notes/PIXEL_SHIFT_RESEARCH.md` and `notes/VR_SURVEY_TEST.md`: author identifies Z7 C3.80 BodyVrCommandService and a 40-byte request with callback; The reported service reads controller memory. This provides an architectural lead only. The notes carry no verified Z6 II raw gyro samples. Z7 survey author reports default-matching tuning table versus separate per-body factory calibration; in VR Off, a read stopped answering and the service remained busy. The survey is not reproduced here and its pending command outcome should not be generalized to Z6 II. The project declares licenses per component and provides no blanket license for the survey note. This comparison uses attributed observations only. Z6 II service bindings, sensor units, axes, clock and sample lifecycle remain open.

## Next step

Identify original Z6 II sensor packet consumer and actual resource bytes independently for each build (the Z6 II group 0x20 factory bytes remain unavailable), then trace stock window, timing and successive distinct frames through bounded slots, IIP and encoder. Compare request/descriptor/source before and after copy; separate RAW IRQ, job completion and recorder wake; track queue references, active batches and safe reuse. No menu, firmware patch or hardware action is implied.

<!-- research-graph -->
```json
{
  "id":"exp.open-gate-transfer-controls",
  "label":"Z7 II Open Gate direct-transfer stock resource and geometry controls",
  "anchor":"open-gate-transfer",
  "runs":{
    "C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"},
    "C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}
  },
  "scripts":["scripts/analyze_frame_producer.py","scripts/trace_card_format.py","scripts/trace_resource50_fill.py"],
  "conditions":"Stock constructor and IIP selected fixtures, bad footer, no-fill and two synthetic source tags, separately per build.",
  "limits":"External footer and source bytes unavailable in master-only case; copied bytes and completion are modeled; no physical frames or movie file.",
  "nodes":[
    {"id":"claim.open-gate-direct-transfer","label":"Z7 II resource and geometry assumptions directly match stock Z6 II controls.","evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"question.open-gate-window","label":"What are the Z6 II continuous-movie sensor window and successive frame timings through the encoder?","evidence":["unverified"],"hypothesis":"open"},
    {"id":"condition.open-gate-tail-time","label":"Z7 II v0.31 menu and capture-class changes do not change the pinned VFR/dispatch files. Extending the last sample can match track length without preserving every frame.","anchor":"open-gate-menu-delta"}
  ],
  "edges":[["question.open-gate-window","depends_on","claim.capture-resource50-stop"],["question.open-gate-window","limited_by","condition.open-gate-tail-time"]]
}
```
