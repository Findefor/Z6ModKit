# Native pipeline convergence and spatial fidelity — external comparison

Reviewed 2026-12-23 UTC, read-only public sources; this is a source review,
not an experiment, dependency change, camera test or proof of transfer. The
project's [live comparison](live-comparison.md) gives the earlier deltas and
[status](../STATUS.md) distinguishes the diagnostic encoder from stock
recording. References below are immutable commit URLs; dates are commit UTC,
not release dates. No third-party code or data is incorporated.

## ZR: what shared439 and shared441 actually establish

[ZR source snapshot a188b3726b91eab6ae7ea217d0550f62887d10cf](https://github.com/WonderLantern/zr-qemu/blob/a188b3726b91eab6ae7ea217d0550f62887d10cf/docs/shared441.md)
(main, 2026-10-23; GPL-2.0-or-later overlay/tools, third-party notices in
[NOTICE](https://github.com/WonderLantern/zr-qemu/blob/a188b3726b91eab6ae7ea217d0550f62887d10cf/NOTICE.md))
is direct author evidence, corroborated by the same revision's
[local workflow receipts](https://github.com/WonderLantern/zr-qemu/blob/a188b3726b91eab6ae7ea217d0550f62887d10cf/docs/local-workflow-status441.json),
[portable device qualification](https://github.com/WonderLantern/zr-qemu/blob/a188b3726b91eab6ae7ea217d0550f62887d10cf/docs/device-qualification441.json)
and [source snapshot](https://github.com/WonderLantern/zr-qemu/blob/a188b3726b91eab6ae7ea217d0550f62887d10cf/source-snapshot.json).
These are reported emulator results, not independently rerun here.

* **shared439** is a historical local EXPEED 7 model and frozen harness,
  binary SHA-256 `2ef855d22c0c054a537656fd0abbd73a926bb0905e01401eb1bd54faf8905e85`.
  Authors report ZR C1.11 two Main10 clips (909 + 906 independently decoded
  frames) and two R3D clips (1803 + 1809 packets, all checked, six RED
  first/middle/last checks). Parents exited 5 and 4 respectively; subsequent
  file reconciliation does not change those exit statuses. They also report
  two ZR bursts of 16 NEFs each and menu-close plus HALF recovery, not pure
  menu-only recovery or indefinite stability.
* **shared441** is a newer portable source rebuild, executable SHA-256
  `d47c30344fe2ed28fdb7389d20a19d2ddcaf8eeaf83a12d1bd6f3a3ff95b4c7e`.
  The authors report device and pixel tests including the 4096-value ten-bit
  ramp; portable camera launchers were **not** rerun end-to-end. New direct
  ten-bit functional Bayer/YUV arithmetic is distinct from shared221's
  eight-effective-bit upshift, and does not prove physical precision. Opt-in
  temporal CFA, source epochs and ownership are modeled, not measured silicon.
* A separate **Z9** C30/PRE run using shared441 reports one packet matching
  45,705,600 samples and nine temporal CRC patches, but its source precedes
  FULL by 4.055 s for a one-second window; ring not latched and no completed
  card image. Pixel transport passed; pre-release acceptance **failed**. Do
  not mislabel it a ZR run or transfer shared439 results to shared441.
* The [historical shared221](https://github.com/WonderLantern/zr-qemu/blob/a188b3726b91eab6ae7ea217d0550f62887d10cf/README.md)
  two-clip results used 8-bit-effective Main10 source. The project states its
  ISP/JPEG and codecs are functional implementations, including host x264/x265
  and a public inverse, not original Nikon/RED processing. R3D dark/color
  calibration remains open. None demonstrates Z6 II native image path.

## Z6 II RAW article: input provenance is part of fidelity

[Arne Baeyens, *How raw are Nikon's RAW files?*, 13 December 2026](https://arnebaeyens.com/blog/2026/how-raw-are-nikon-raw-files/)
reports a **physical Z6 II still-photo** comparison between lossless NEF and
front-end RAM from the matching exposure. The author's reported ISO 100 and
12800 examples are bit-identical; at ISO 16000 and 204800 differences appear,
interpreted as RAW-domain noise/hot-pixel suppression. On a defocused flat,
author reports correlation about 0.57 for adjacent blue sensels on PDAF rows
versus approximately −0.03 to +0.02 for ordinary pairs, suggesting prior
interpolation; the exact kernel is unresolved. Histogram analysis supports
prior spatially periodic processing and an estimated analog ceiling near ISO
14500; DGAIN attribution is an inference. The article's camera JPEG vs model
comparison also retains visible color differences. These are author-reported
observations and interpretations, not a local replication, and its firmware
revision is not specified in the article. Its still path is not a measurement
of movie RAW, HDMI, W8, or native AVC. The camera acquisition described there
is not authorized for this offline task; existing legally available samples
would need provenance and exposure identity before any comparison.

## Pinned comparison and candidate tests

| Source, branch, head UTC and license | Direct evidence and transfer boundary |
|---|---|
| [qemu-expeed](https://github.com/abaeyens/qemu-expeed/tree/a1c3a4c17bb431e17543b1fd88cc19e0c400c82d) main `a1c3a4c17bb431e17543b1fd88cc19e0c400c82d`, 2026-12-21; GPL-2.0 text | Z6 II software model. Latest commit changes button documentation, not a pixel qualification. Keep existing experiment pin fixed; compare source/model hashes before any A/B. The article's color residual rules out assuming visual equivalence. |
| [JKWTCN Z7 II](https://github.com/JKWTCN/z7ii-extensions/blob/b613dc27e658a320467a0c33f255585796117fdb/docs/flexible-color.md) main `b613dc27e658a320467a0c33f255585796117fdb`, 2026-12-22; MIT | Flexible Color selection/preview is Z7 II photo work. Distinguish menu selection, applied coefficients and output pixels; no Z6 II movie equivalence. Earlier [open-gate ownership](https://github.com/JKWTCN/z7ii-extensions/blob/c2a4dd9cdf68d87ae8db3d231aa7b94e89b1fa9c/extensions/plugins/movie_open_gate/open_gate_native_record.h) is a candidate lifecycle method, not shared addresses. |
| [WonderLantern Z30](https://github.com/WonderLantern/wonder-lantern-z30/blob/697a78ae84cd15fad2ec020029276a05dbf788d1/docs/nlog-z6-comparison.md) main `697a78ae84cd15fad2ec020029276a05dbf788d1`, 2026-12-23; MIT root, exceptions per LICENSE | N-Log comparisons are model- and mode-scoped. The separate [experimental branch](https://github.com/WonderLantern/wonder-lantern-z30/tree/d7bfb2dc60e3892d7b792d513c4ee6f6a4d3ef57) is not main. Test state at START and output pixels; flags and preview do not prove recording. |
| [xioi Z6 II cinematic](https://github.com/xioi/z6ii-cinematic/blob/61fdd6b95af4cf676ce8ad9d8e99bc5cc344f5b8/docs/raw-video.md) master `61fdd6b95af4cf676ce8ad9d8e99bc5cc344f5b8`, 2026-12-23; MIT | ZRV generation/exposure metadata provides a candidate identity check, not evidence that Nikon AVC consumes the same generation. Repository renamed from z6iifw_patch; no patch execution here. |
| [Z8 QEMU](https://github.com/WonderLantern/z8-qemu/tree/d50b07dbaeebae45b2cff936e5bfcd85251ac1fd) main `d50b07dbaeebae45b2cff936e5bfcd85251ac1fd`, 2026-11-08; GPL-2.0 | Separate Z8 C3.11 model; functional RAW is not physical pipeline or Z6 II implementation. |
| [Z30 QEMU](https://github.com/WonderLantern/z30-qemu/tree/e365ac4ed21359c6f9fa4203efd41549cc0c0925) main `e365ac4ed21359c6f9fa4203efd41549cc0c0925`, 2026-11-03; GPL-2.0 | Synthetic RAW preview and capture lifecycle diagnostics are model methods only. |
| [Z9 QEMU](https://github.com/WonderLantern/z9-qemu/tree/02990ab1d59d537b6cc5b12f3728cd5a4aa5f33b) main `02990ab1d59d537b6cc5b12f3728cd5a4aa5f33b`, 2026-10-23; GPL-2.0 | Companion shared EXPEED 7 model; see separate Z9 vs ZR controls above. |
| [Miku-Z direct ISP](https://github.com/Miku-Z/z30-direct-isp-tool/tree/dde61cdd8f3927fcf007986efe76509c3c25cd0f) main `dde61cdd8f3927fcf007986efe76509c3c25cd0f`, 2026-12-21; MIT root, verify per-file | White-box color candidate; no matched Z6 II movie transform established. |

## Discriminating offline questions — all open

1. **Spatial provenance.** If the active movie window carries more scene
   height, tracked upper/lower target marks must appear at new positions in
   *input* rows and decoded output over several unique generations. Hold coded
   dimensions fixed; metadata-only aspect change and crop/scale-only inputs are
   negatives. Track geometry and actual sampling separately. Synthetic input
   can test model mechanics, not physical sensor field of view.
2. **Generation and release.** If a frame is fresh, same-guest FE ordinal,
   MIPU/IIP write and actual Y/C reads must agree with the decoded sample and
   precede the next overlapping writes. Hold or reused buffer is a negative;
   notification/ACK alone is not last-use proof. Existing
   [fidelity card](../experiments/nikon-fidelity.md#nikon-lineage) already
   finds old generations in a different bounded model; do not merge traces.
3. **Effective precision.** If low information bits survive the full modeled
   path, vary RAW low bits at fixed upper codes and observe actual pre-store,
   consumer words and decoded Y/C. Compare a byte-upshift negative; a 10-bit
   container or pitch alone is insufficient. Physical W8 remains unmeasured.
4. **Color and RAW processing.** At fixed RAW and exposure, separately vary
   input black/gain, active processing and output conversion; retain full-frame
   residuals, highlights and fine detail. A selected tone is not a measured
   transfer. The current [18% gray control](../experiments/nikon-color-fidelity.md#nikon-color-gray)
   does not establish a calibrated camera transform. Article's PDAF and ISO
   results motivate provenance controls, not synthetic proof of sensor behavior.

Start any future test on C1.70 with the graph context, smallest control and
negative; repeat decisive results on C1.62, recording a separate build result.
No device access or firmware writing is implied.
