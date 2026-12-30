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
| [xioi Z6 II cinematic](https://github.com/xioi/z6ii-cinematic/blob/c0cde579b9b6b68b4ad73edf1087b3a9c84440b1/docs/raw-video.md) master `c0cde579b9b6b68b4ad73edf1087b3a9c84440b1`, 2026-12-23; PolyForm Noncommercial 1.0.0 | ZRV generation/exposure metadata provides a candidate identity check, not evidence that Nikon AVC consumes the same generation. Repository renamed from z6iifw_patch; no patch execution here. |
| [Z8 QEMU](https://github.com/WonderLantern/z8-qemu/tree/d50b07dbaeebae45b2cff936e5bfcd85251ac1fd) main `d50b07dbaeebae45b2cff936e5bfcd85251ac1fd`, 2026-11-08; GPL-2.0 | Separate Z8 C3.11 model; functional RAW is not physical pipeline or Z6 II implementation. |
| [Z30 QEMU](https://github.com/WonderLantern/z30-qemu/tree/e365ac4ed21359c6f9fa4203efd41549cc0c0925) main `e365ac4ed21359c6f9fa4203efd41549cc0c0925`, 2026-11-03; GPL-2.0 | Synthetic RAW preview and capture lifecycle diagnostics are model methods only. |
| [Z9 QEMU](https://github.com/WonderLantern/z9-qemu/tree/02990ab1d59d537b6cc5b12f3728cd5a4aa5f33b) main `02990ab1d59d537b6cc5b12f3728cd5a4aa5f33b`, 2026-10-23; GPL-2.0 | Companion shared EXPEED 7 model; see separate Z9 vs ZR controls above. |
| [Miku-Z direct ISP](https://github.com/Miku-Z/z30-direct-isp-tool/tree/dde61cdd8f3927fcf007986efe76509c3c25cd0f) main `dde61cdd8f3927fcf007986efe76509c3c25cd0f`, 2026-12-21; MIT root, verify per-file | White-box color candidate; no matched Z6 II movie transform established. |

## P7: buffer ownership, DMA and queues — source refresh

Snapshot checked 2026-12-23 UTC against public default-branch metadata and
immutable source at each pin. Review only: no external code was run, no
camera or hardware accessed, and no new Z6 II run is claimed. A source change
is not proof of a performance or hardware change.

| Source | Observed distinction and candidate transfer | Boundary / decisive Z6 II check |
|---|---|---|
| [qemu-expeed audio](https://github.com/abaeyens/qemu-expeed/blob/a1c3a4c17bb431e17543b1fd88cc19e0c400c82d/qemu/expeed6_audio.c#L102-L175) | TX reads a private snapshot at kick; RX prepares zero data and writes it at completion. RX and TX have separate busy clocks; same-channel restart cancels and replaces the pending transfer. Duration uses virtual time, configured rate and byte count. | This is model scheduling, not measured DMA beats or a physical audio clock. Observe source read, completion and first reuse on the **same** transfer; mutation after kick and a restarted channel distinguish snapshot from live consumption. |
| [JKWTCN Z7 II](https://github.com/JKWTCN/z7ii-extensions/blob/b613dc27e658a320467a0c33f255585796117fdb/extensions/plugins/movie_open_gate/open_gate_native_record.h#L285-L318) | Captures and validates per-slot Y/UV references before native completion, then debits those captured counts; [enqueue and pending](https://github.com/JKWTCN/z7ii-extensions/blob/b613dc27e658a320467a0c33f255585796117fdb/extensions/plugins/movie_open_gate/open_gate_native_record.h#L640-L673) are separate from reuse. Its event wait clears before rescanning to avoid losing a completion. | Z7 II extension policy, not stock Z6 II ownership. In one guest bind generation, two plane intervals, actual reads, completion, decrement and first overlap; reused addresses, repeat and absent completion are negative controls. The existing [return-window card](../experiments/nikon-return-window.md#nikon-return-window) still leaves return open. |
| [xioi Z6 II](https://github.com/xioi/z6ii-cinematic/blob/c0cde579b9b6b68b4ad73edf1087b3a9c84440b1/docs/research-notes.md#L2529-L2531) | Authors report direct write made empty SD B-volume files, while switching B to file service produced working RAW recording; this is a reported camera result, not a local replay. Their [mixed recording report](https://github.com/xioi/z6ii-cinematic/blob/c0cde579b9b6b68b4ad73edf1087b3a9c84440b1/docs/raw-video.md#L140) separately reports file-service queue saturation with concurrent MOV. | A storage service choice does not establish frame ownership, guaranteed throughput, or physical synchronization. Distinguish DMA duration, callback-to-READY delay, write latency, queue depth, tail coverage and final close; compare matched workload/volume, including saturation and missing trace rows. No route change is proposed. |
| [Z30 QEMU](https://github.com/WonderLantern/z30-qemu/blob/e365ac4ed21359c6f9fa4203efd41549cc0c0925/README.md#L74-L82) | Authors distinguish stop acknowledgement, DMA drain, idle counters and later same-instance restart. EndLV acceptance uses a different timing profile; restart remains unaccepted. | Independent model, not Z6 II time. A successful stop alone cannot prove drain, stable idle, restart or output. |
| [Z8 QEMU](https://github.com/WonderLantern/z8-qemu/blob/d50b07dbaeebae45b2cff936e5bfcd85251ac1fd/README.md#L35-L42) | A guarded input queue and capture reports are model-specific; the reported capture and preview profiles have separate conditions. | Neither input queue acceptance nor a Z8 capture identifies a Z6 II movie buffer owner or measured timing. |
| [Z9 QEMU](https://github.com/WonderLantern/z9-qemu/blob/02990ab1d59d537b6cc5b12f3728cd5a4aa5f33b/README.md#L3) and [ZR shared441](https://github.com/WonderLantern/zr-qemu/blob/a188b3726b91eab6ae7ea217d0550f62887d10cf/docs/shared441.md#L20-L39) | Source domains, pool ownership, per-job RAW ownership, output notifications and STOP are explicitly modeled; pending status and DMA are separate. See the Z9 failed pre-release control above. | Shared441 author model checks are not shared439 camera-launch evidence or measured silicon. Queue/pool state alone is not a completed card image. |
| [Wonder Lantern Z30](https://github.com/WonderLantern/wonder-lantern-z30/blob/697a78ae84cd15fad2ec020029276a05dbf788d1/README.md#L89) | The documented pre-capture queue is a separate photo feature. | It offers a history/retention question only, not a movie queue, video/audio sync or Z6 II result. |

The qemu-expeed change from `aef38ddeac5491f39560138211c99db9f265bbe2`
to `a1c3a4c17bb431e17543b1fd88cc19e0c400c82d` is one documentation
file, not a new ownership implementation; the source above is inspected at
the latter head. xioi moved five commits and nine paths from the previously
listed `61fdd6b95af4cf676ce8ad9d8e99bc5cc344f5b8`: SD file-service change,
release synchronization and license/disclaimer documentation. Its current
[license](https://github.com/xioi/z6ii-cinematic/blob/c0cde579b9b6b68b4ad73edf1087b3a9c84440b1/LICENSE)
is PolyForm Noncommercial 1.0.0, Git blob
`d0927ed6ca698aad1d1bda8bf25fc369c7dcd73b`; the older MIT-pinned records
remain historical and do not describe the new head. Check applicable terms
before any reuse; no external source code is incorporated here.

## P5: lifetime and completion refresh — 23 December 2026

Checked 21:00 UTC against GitHub default branches and immutable source. This
is source review only: no code execution, new camera measurement or simulation
pin change. Commit dates are distinct from the review and release dates.

* **Z7 II v0.42.0:** [`44e63c8c0c1275fa5151d3374ff084ff5d4712d6`](https://github.com/JKWTCN/z7ii-extensions/tree/44e63c8c0c1275fa5151d3374ff084ff5d4712d6),
  main commit 2026-12-23 14:50:01 UTC, [tag and release](https://github.com/JKWTCN/z7ii-extensions/releases/tag/v0.42.0)
  published 14:56:49 UTC; root MIT, license blob
  `011f20405c5d74de6edc0e65d1372a55277c2b13`. The
  [nine-commit, 77-path comparison](https://github.com/JKWTCN/z7ii-extensions/compare/b613dc27e658a320467a0c33f255585796117fdb...44e63c8c0c1275fa5151d3374ff084ff5d4712d6)
  changes AF, still-photo and shared-peer components, not the earlier movie
  open-gate ownership file. The release reports an on-demand wake of the
  second E6 worker with matched modules, and author-tested Z7 II still/AF
  cases. In [AF peer source](https://github.com/JKWTCN/z7ii-extensions/blob/44e63c8c0c1275fa5151d3374ff084ff5d4712d6/extensions/sdk/core/subject_af_peer.c#L67-L116),
  an unmatched reply prevents a new peer request from overwriting remote
  pixels after timeout/cancellation; requests carry sequence and epoch and
  the reply is checked separately from wake. This is a useful **negative
  control design**, not evidence that Z6 II W1/AVC uses this mailbox, that
  wake means completion, or that a stock return has occurred. The prior
  [movie Y/UV reference accounting](../experiments/nikon-return-window.md#nikon-return-window)
  remains the more directly relevant candidate; it is extension-specific.
* **Wonder Lantern Z30:** [`e587d80082c1e907ddcfd3e796c4a5af2a07e7a2`](https://github.com/WonderLantern/wonder-lantern-z30/tree/e587d80082c1e907ddcfd3e796c4a5af2a07e7a2),
  main 2026-12-23 16:06:45 UTC. [Five commits, 115 paths](https://github.com/WonderLantern/wonder-lantern-z30/compare/697a78ae84cd15fad2ec020029276a05dbf788d1...e587d80082c1e907ddcfd3e796c4a5af2a07e7a2)
  primarily modify menu framework, AF and tracking. The changed
  [video bitrate UI](https://github.com/WonderLantern/wonder-lantern-z30/blob/e587d80082c1e907ddcfd3e796c4a5af2a07e7a2/src/z30_extensions/features/video/bitrate_ui.py)
  describes settings for subsequent native movie configurations, not active
  encoder writes or completion; its own record marks physical verification
  false. No new movie-buffer or PCM lifetime result is established by this
  reviewed delta. Root [LICENSE](https://github.com/WonderLantern/wonder-lantern-z30/blob/e587d80082c1e907ddcfd3e796c4a5af2a07e7a2/LICENSE)
  blob `df8c75cb6585917a4e9ee86a74c479c754577122` states MIT with sound and
  white-box exclusions; the bitrate file itself carries a Community License
  header, so check both file and notices before reuse. No code is reused here.
* **qemu-expeed:** main remains
  [`a1c3a4c17bb431e17543b1fd88cc19e0c400c82d`](https://github.com/abaeyens/qemu-expeed/tree/a1c3a4c17bb431e17543b1fd88cc19e0c400c82d),
  2026-12-21 20:43:59 UTC; source and audio behavior as in P7 above. Its
  [README](https://github.com/abaeyens/qemu-expeed/blob/a1c3a4c17bb431e17543b1fd88cc19e0c400c82d/README.md)
  says GPL-2.0-or-later; inspect individual file headers as well. Model TX
  snapshot and RX completion do not explain the missing fifth PCM entry or
  establish physical audio/video clock alignment.

**Next discriminating Z6 II question:** bind generation and both plane
intervals to the final actual consumer read, completion/receipt, return and
first overlapping write; compare delayed-consumer, cancellation and repeated
address/absent-completion negatives. Independently join PCM source/read,
completion, READY queue and close on the same timeline; do not identify decode
order with capture or presentation order. These are proposed offline controls,
not measurements from these external repositories.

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

## Stage 31 · P5 — 24 December 2026 UTC

GitHub branch heads and license objects checked against the registry.
The four new comparisons below are source reviews, not local replays.
Dates identify commits; the camera reports concern earlier builds.

* **Z6 II:** [xioi, 23 Dec, PolyForm Noncommercial 1.0.0](https://github.com/xioi/z6ii-cinematic/blob/c0cde579b9b6b68b4ad73edf1087b3a9c84440b1/docs/research-notes.md#L2436-L2439)
  reports a 22 Dec camera run with modified build `dded145` on CFexpress A.
  The concurrent MOV reportedly decoded fully: H.264, 1920×1080 at
  60000/1001, 6,774 pictures in 113.013 s. The separate RAW stream
  had 6,661 valid records out of 6,662, with a placeholder at ordinal 3.
  The authors also note occasional delayed RAW starts. Neither count
  establishes a frame match. In an [earlier Open Gate failure](https://github.com/xioi/z6ii-cinematic/blob/c0cde579b9b6b68b4ad73edf1087b3a9c84440b1/docs/research-notes.md#L2322)
  counters advanced despite noisy preview, a stalled stop and no new MOV.
  These are different configurations, not a controlled pair.
* **Z7 II:** [JKWTCN, 24 Dec, MIT](https://github.com/JKWTCN/z7ii-extensions/blob/4fe230c0c92b049bbbc7d8525c338e8d12d25a4a/docs/movie-bitrate.md#L19-L30)
  reports 50.11 versus 62.45 Mbps for 1080p60 motion samples on C1.70
  with the separate r4 test module. The [v0.43.0 second-processor check](https://github.com/JKWTCN/z7ii-extensions/blob/4fe230c0c92b049bbbc7d8525c338e8d12d25a4a/Version.md#L90-L91)
  concerns AF and JPEG LUT output after standby, not movie color.
* **Z30:** [Wonder Lantern, 24 Dec](https://github.com/WonderLantern/wonder-lantern-z30/blob/6c721b98fe1a7e68e24cb48b59232521abc236ec/docs/bitrate-slowmo-uncap.md#L3-L21)
  cites user confirmation on C1.20. The setting affects later recording
  configurations, not an active encoder. The [MIT root has exceptions](https://github.com/WonderLantern/wonder-lantern-z30/blob/6c721b98fe1a7e68e24cb48b59232521abc236ec/README.en.md#L77-L79);
  the bitrate UI carries the Community license. [Miku-Z, 23 Dec, MIT](https://github.com/Miku-Z/z30-direct-isp-tool/blob/9b7e315dd44eda5e0731d5c512b477f7989ea2eb/whitebox/np3_to_yf4.py#L516-L533)
  computes per-channel black targets in a host converter, not camera samples.
* **Unchanged:** Baeyens main remains at the P5 pin above. New-Beginner's
  [Z6 II model, 8 Nov](https://github.com/new-Beginner/z62-qemu/blob/33c4cb609e3c088f22e1feb2cbfa92cd937c79c9/README.md#L35)
  explicitly excludes internal 8-bit N-Log from delivered features.
  Its [separate 28 Oct tree](https://github.com/new-Beginner/z62_qemu/tree/1a79b9dbdc7bef89f942baf0335b80cb6ba47e71)
  remains an exposure model. Both have GPL-2.0 COPYING text. The registered
  Z50 and Z30 open-gate branches and Z50 emulator are unchanged.
  [Wonder Lantern Z5, 1 Dec](https://github.com/WonderLantern/z5-qemu/blob/1541c0221853da086b9350af7ab1cf184301f8c5/README.md#L1-L8)
  (GPL-2.0-or-later overlay and tools) reports assisted C1.50 UI
  navigation with host file substitutes, not camera-verified recording.

The mixed recording supports an author-reported physical H.264 file, not
a specific AVC backend, continuous source identity or internal N-Log.
For each Z6 II build, compare fixed input under ordinary and requested
profiles. Join effective profile, actual plane reads, coded pictures and
closed file; use a rejected request and an interrupted close as negatives.
No external address, model timing or dependency transfers.


## Stage 32 · P6 — public metadata refresh

Checked 2026-12-25 UTC through GitHub public API and pages; this is
a read-only source review, not a local replay or physical camera test.

* [xioi](https://github.com/xioi/z6ii-cinematic/tree/c0cde579b9b6b68b4ad73edf1087b3a9c84440b1)
  master and [JKWTCN](https://github.com/JKWTCN/z7ii-extensions/tree/4fe230c0c92b049bbbc7d8525c338e8d12d25a4a)
  main still match the Stage 31 pins; the mixed RAW/MOV and bitrate
  numbers above remain author reports, not locally reproduced or evidence
  of matching frame identity, native N-Log or transfer between cameras.
  Their respective licenses are PolyForm Noncommercial 1.0.0 and MIT.
* [qemu-expeed compare](https://github.com/abaeyens/qemu-expeed/compare/a1c3a4c17bb431e17543b1fd88cc19e0c400c82d...e7482ad8bd1076e93b3f4a6655dbd743a737d5ca):
  main advanced 12 commits across 23 paths, including new DRAM-window
  and DDR model files. No MIPU or AVC path appears in that comparison;
  this does **not** establish whole-system equivalence. GPL-2.0 COPYING
  text is unchanged in the comparison. The earlier “unchanged” statement
  is historical to Stage 31; do not silently replace the experiment pin.
* [new-Beginner main](https://github.com/new-Beginner/z62-qemu/tree/33c4cb609e3c088f22e1feb2cbfa92cd937c79c9)
  remains at the earlier pin, with GPL-2.0 COPYING text. It is an original
  firmware execution plus software media model, not physical video evidence.
* [Wonder Lantern main](https://github.com/WonderLantern/wonder-lantern-z30/tree/5d27551d8932204f44def030f16082857c96bcde)
  moved 149 commits since the prior pin `6c721b98fe1a7e68e24cb48b59232521abc236ec`.
  The two untruncated recursive trees have 1,322 and 1,448 blobs;
  268 paths differ by presence or blob SHA (a rename counts twice).
  No C/C++ source or header change found under modules/ or src/ in
  the checked .c/.cpp/.h/.S set. This is not a functional equivalence
  test. The new [Z30 C1.20 author camera timing](https://github.com/WonderLantern/wonder-lantern-z30/blob/5d27551d8932204f44def030f16082857c96bcde/docs/research/photo-lut-82.md#L3-L14)
  compares full-size JPEG plus previews: 600.5 ms with timing only
  (4 shots), 907.7 ms with the resident Fuji Pro400H LUT (3), 1,415 ms
  cold (1). These include saving, not just color processing. Separate
  residency and processing cost in a video test; no streaming rate can
  be transferred. MIT root with per-file exceptions.
* [Miku-Z ISP tool](https://github.com/Miku-Z/z30-direct-isp-tool/tree/9b7e315dd44eda5e0731d5c512b477f7989ea2eb)
  remains at the reviewed host-converter revision (MIT root, see
  attributions). No direct evidence of Z6 II movie conversion.

* [Weedn88](https://github.com/Weedn88/Nikon-Z6II-Z7II-Firmware-Research/blob/1dba4d1ea72cf3a5042678f94ea5f38270a479aa/README.md#L16-L17)
  remains at the reviewed revision. The isolated HDMI decision tests
  are not a physical link or a recording result. No repository-wide
  documentation license is declared.

The xioi camera report is a reason to test coexistence of distinct
consumers, not a basis for equating them. Require one RAW episode,
the same processing state and actual codec reads in one run.
Hardware NO-GO.

## Stage 33 · P5 — 26 December 2026 UTC

Four new public revisions, with commit times and license blobs in
[external.json](external.json). The xioi pin remains unchanged.
No external code ran and no dependency pin moved.

* [Z7 II Open Gate](https://github.com/JKWTCN/z7ii-extensions/blob/c72e23b4b50ed93de78583123065bba7ea5952d9/extensions/plugins/movie_open_gate/open_gate_mipu.h#L258-L266)
  shifts the Graph 9 Y and UV reader bases inside the expanded ISP
  frame while retaining the 1158-row input and FHD A8 still output.
  The recorder reads the full frame from unchanged work+0x94 and
  uses a [separate padded H.264 queue](https://github.com/JKWTCN/z7ii-extensions/blob/c72e23b4b50ed93de78583123065bba7ea5952d9/extensions/plugins/movie_open_gate/open_gate_native_writer.h#L131-L136).
  The [authors report](https://github.com/JKWTCN/z7ii-extensions/blob/c72e23b4b50ed93de78583123065bba7ea5952d9/docs/movie-open-gate.md#L65-L68)
  1920×1080 photos and 2058×1372 video. On Z6 II, compare actual
  reads and completion per consumer with and without a still request.
  Neither queue separation nor a shared source proves ownership.
* [qemu-expeed](https://github.com/abaeyens/qemu-expeed/blob/9f26d57018bf6c81696bfc51ab6d906bd6907230/docs/address_map.rst#L101-L103)
  updates the system counter label and [bus region enables](https://github.com/abaeyens/qemu-expeed/blob/9f26d57018bf6c81696bfc51ab6d906bd6907230/docs/address_map.rst#L286-L288).
  This does not establish a clock model or a pixel change.
* [Wonder Lantern](https://github.com/WonderLantern/wonder-lantern-z30/blob/4902bda6b133f4721a0305b2fa85fb65e9f546b9/pyproject.toml#L24)
  adds cryptography to host verification for Quick Share tests.
  This is not a camera recording change.
* [Miku-Z](https://github.com/Miku-Z/z30-direct-isp-tool/blob/43ea85f75c6a0ccc20d910fb7d0e96c53693eced/whitebox/np3_to_yf4.py#L76-L86)
  changes host HS01 sector mapping and hue phase. Test sector
  boundaries independently of profile selection; this does not
  establish a stock video curve.

Hardware NO-GO.

## Stage 34 · P5

Read-only review of four GitHub projects. [Registry](external.json) links
the exact commits, license blobs and open local questions. No external
code ran, no dependency changed and no camera was accessed.

**Z7 II.** [v0.44.0](https://github.com/JKWTCN/z7ii-extensions/releases/tag/v0.44.0)
resolves to [dca7ab525ecb7f94f68f527086f4ba75521adb30](https://github.com/JKWTCN/z7ii-extensions/commit/dca7ab525ecb7f94f68f527086f4ba75521adb30),
not the subsequent main merge. The guide, MIPU and writer blobs match
the Stage 33 main revision. The [authors report](https://github.com/JKWTCN/z7ii-extensions/blob/dca7ab525ecb7f94f68f527086f4ba75521adb30/docs/movie-open-gate.md#L65-L68)
that stills in standby and REC no longer show corruption and that a
standby shot no longer resets 1372P to 1080p. Stills are 1920×1080;
video remains 2058×1372. This is a Z7 II hardware report, not a local
replay. The [still reader](https://github.com/JKWTCN/z7ii-extensions/blob/dca7ab525ecb7f94f68f527086f4ba75521adb30/extensions/plugins/movie_open_gate/open_gate_mipu.h#L258-L266)
shifts both planes inside the expanded frame. The [writer](https://github.com/JKWTCN/z7ii-extensions/blob/dca7ab525ecb7f94f68f527086f4ba75521adb30/extensions/plugins/movie_open_gate/open_gate_native_writer.h#L131-L136)
uses separate padded storage. Neither the common input nor the reported
photo fix establishes a common release event or a shared color profile.

**Modified Z6 II.** [xioi](https://github.com/xioi/z6ii-cinematic/blob/c0cde579b9b6b68b4ad73edf1087b3a9c84440b1/docs/research-notes.md#L2450-L2451)
reports Open Gate MOV and extended MOV+ZRV recording, but pink noise
on leaving the mode and a 16:9 thumbnail despite 3:2 playback. Keep
the [earlier negative](https://github.com/xioi/z6ii-cinematic/blob/c0cde579b9b6b68b4ad73edf1087b3a9c84440b1/docs/research-notes.md#L2322):
encoder counters advanced while preview failed, STOP did not respond
and no MOV appeared. The [6774-picture mixed run](https://github.com/xioi/z6ii-cinematic/blob/c0cde579b9b6b68b4ad73edf1087b3a9c84440b1/docs/research-notes.md#L2436-L2439)
was FHD, not proof of Open Gate frame identity. Master remains at the
PolyForm Noncommercial 1.0.0 revision.

**Other changes.** [qemu-expeed](https://github.com/abaeyens/qemu-expeed/blob/9f350dcae34a09c97e4c7d779d8bfd176cbbc71f/docs/z6ii_pins.rst#L1-L5)
documents master pin assignments, including guesses. It adds no video
queue evidence. [Wonder Lantern](https://github.com/WonderLantern/wonder-lantern-z30/blob/d17804c9d81e8b59c9b38392a299e06d1e5c3393/tools/mf_overlay.py#L1-L4)
adds attribution to three MIT MF07 tools; the overlay is a live-view
guide, not a codec input.

**Offline discriminator.** On stock C1.70, hold the source generation
and profile fixed. Compare standby, REC and STOP with and without a
still request where admitted. Track graph creation, binding, teardown
and re-entry separately for preview, still and recording. For each
reader log active rows, Y/C intervals, stride, applied coefficients,
actual reads and completion. Follow AVC enqueue, dequeue, return and
first overwrite across a slot turn. A delayed return distinguishes
independent leases from release on preview completion. Change size and
profile separately; use padding, crop-only and metadata-only controls
against marked pixels. A rejected request is not a second consumer.
Repeat decisive cases on C1.62. The [direct-transfer rejection](../experiments/open-gate-transfer.md#open-gate-transfer)
still stands. Hardware NO-GO.

## Stage 35 · Queue ownership and stop acknowledgements

Read-only review, 2026-12-26 UTC. The [revision ledger](external.json)
records commit times, license blobs and proposed stock controls. No
dependency changes or independent external runs. The following comparisons
are candidates, not evidence that the stock Z6 II shares these mechanisms.

**Z7 II, MIT.** Across [v0.44.0](https://github.com/JKWTCN/z7ii-extensions/releases/tag/v0.44.0),
[17940c783449f382fac959970426ac56851c05e1](https://github.com/JKWTCN/z7ii-extensions/commit/17940c783449f382fac959970426ac56851c05e1)
and [main c25cdce49bbc672c154511508d58d48751ad648e](https://github.com/JKWTCN/z7ii-extensions/commit/c25cdce49bbc672c154511508d58d48751ad648e),
the guide and the MIPU, writer and record files have identical blob IDs.
The still crop, padded movie queue and
[record completion](https://github.com/JKWTCN/z7ii-extensions/blob/c25cdce49bbc672c154511508d58d48751ad648e/extensions/plugins/movie_open_gate/open_gate_native_record.h#L285-L318)
are distinct. Record takes a snapshot of the Y/UV references before
the native task can reuse its descriptor. Only the captured counts are
debited; a zero count can wake a waiting writer. This is source evidence,
not a shared release signal for preview, still and AVC. The author's
v0.44.0 photo result above does not test that distinction.

[PR 50](https://github.com/JKWTCN/z7ii-extensions/commit/5834963fd8d2c384b2c806b0defe90c071b218b1)
retains the self-timer lamp stop and completion even when the light is
suppressed. [PR 51](https://github.com/JKWTCN/z7ii-extensions/commit/c2e25ecd3f359a6aa262c6bf7289caa4072047b1)
defers still release-mode persistence while shooting is busy.
[PR 52](https://github.com/JKWTCN/z7ii-extensions/commit/37ff838470192711b198b4adab450768266f008e)
changes exposure display only. None establishes a movie queue edge.
The endpoint merges #61 and #58 concern AF, not recording.

**Z7 II stills, MIT.** [PR 57](https://github.com/JKWTCN/z7ii-extensions/pull/57)
merged at [7e122a318e514e9971f6d6cbc3fe42e1905f54ce](https://github.com/JKWTCN/z7ii-extensions/commit/7e122a318e514e9971f6d6cbc3fe42e1905f54ce).
The peer checks the mapped window and nonce. The worker seals a strip
after row work and reads back the seal; the master
[invalidates and checks the tail](https://github.com/JKWTCN/z7ii-extensions/blob/7e122a318e514e9971f6d6cbc3fe42e1905f54ce/extensions/plugins/pixel_merge/core/ps_merge_post_master.h#L107-L139).
A bad seal falls back to reading the strip. JPEG uses the old route.
[Whole-band cleaning](https://github.com/JKWTCN/z7ii-extensions/blob/7e122a318e514e9971f6d6cbc3fe42e1905f54ce/extensions/plugins/pixel_merge/post_slave.c#L432-L443)
matters because dirty lines beyond compressed output can overwrite the
next strip. [Peer close](https://github.com/JKWTCN/z7ii-extensions/blob/7e122a318e514e9971f6d6cbc3fe42e1905f54ce/extensions/plugins/pixel_merge/output.c#L935-L950)
returns the inbox only after confirmation; a missing reply keeps it
reserved until power-off. A cancellation request alone is insufficient.

The author reports byte-identical reference output on camera for 4 and
16 shots in four standard formats and fast, plus a cancelled DNG with
no file left. The earlier JPEG/NEFX damage was seen on camera, but its
attribution to v0.44.0 is simulated. A simulator without the slave cache
missed it. Adaptive is **model only**: a stale adjacent 32-byte region
could be written back with an alignment update. With four real NEFs the
corrected dual-processor DNG matched the single-processor result.
Neither this nor simulated late-peer and bad-seal controls proves a
physical cache effect in Z6 II video.

**Z6 II boundary.** The [producer trace](../experiments/nikon-producer.md#producer-owner)
binds CPU0 publication and CPU1 cancellation to the same request and
queue on each master. It does not show a second EXPEED servicing W1.
First map the actual queue, descriptors and Y/C spans to CPU and bus
views; do not transplant the Z7 II window. Compare the matched reason
with a different key, then separate halt, acknowledgement, last reader,
return and first reuse. A coherent memory model cannot exclude dirty
writeback on hardware. The [next W1 FIFO](../experiments/nikon-w1-next.md#nikon-w1-next)
is not itself the earlier AVC receipt.

**Z6 II model.** [qemu-expeed](https://github.com/abaeyens/qemu-expeed/blob/9f350dcae34a09c97e4c7d779d8bfd176cbbc71f/qemu/mipu_model.c#L428-L430)
(GPL-2.0-or-later for this file) writes two Y rows and a C row through
memory callbacks. The [map](https://github.com/abaeyens/qemu-expeed/blob/9f350dcae34a09c97e4c7d779d8bfd176cbbc71f/docs/address_map.rst#L118-L124)
labels a PMU event FIFO, not a video ready queue. Neither source proves
cache visibility or completion order. Join actual plane writes to reads
by generation and contrast a notice without a fresh pair.

**Z30 C1.20.** [Wonder Lantern](https://github.com/WonderLantern/wonder-lantern-z30/blob/d17804c9d81e8b59c9b38392a299e06d1e5c3393/docs/jpeg-precapture-queue.md#L47-L54)
(MIT root, see exceptions in the ledger) reports a JPEG replay with
substituted services. Out-of-order completions are allowed. A stop
request precedes native end; processing waits for all returns, idle
file slots and unchanged media. Timeout does not authorize reuse.
Compare manual and automatic STOP against the final sample, queue
drain and successful close, including a late return. This is not a
hardware movie test.

**Modified Z6 II, PolyForm Noncommercial 1.0.0.** The
[xioi negative](https://github.com/xioi/z6ii-cinematic/blob/c0cde579b9b6b68b4ad73edf1087b3a9c84440b1/docs/research-notes.md#L2322)
reports rising encoder, byte and event counters without a new MOV.
The [mixed run](https://github.com/xioi/z6ii-cinematic/blob/c0cde579b9b6b68b4ad73edf1087b3a9c84440b1/docs/research-notes.md#L2436-L2451)
reports a decodable FHD 60000/1001 MOV alongside ZRV. The authors
distinguish direct writes from file-service contention. This is neither
stock N-Log nor proof of distinct source generations. For stock
30000/1001, separate encoder activity, sample writes and file closure;
require two independent fresh pairs in the same closed MOV, rejecting
a repeated source or a skip even when counts increase.

## Stage 36 · Source identity versus encoder activity

Read-only review, 2026-12-26 UTC. GitHub commit searches for the
[ledger](external.json) repositories returned already listed revisions
apart from the Z7 II update below. The historical xioi name could not
be queried separately; the current z6ii-cinematic master matched its
ledger entry. This is a revision check, not a replay or a new
validation of every historical claim.

**Z7 II extension · static.** [v0.45.0](https://github.com/JKWTCN/z7ii-extensions/releases/tag/v0.45.0)
and main resolved to [9aaa0af20945df3386811500343e7251e611c2ee](https://github.com/JKWTCN/z7ii-extensions/commit/9aaa0af20945df3386811500343e7251e611c2ee)
([MIT](https://github.com/JKWTCN/z7ii-extensions/blob/9aaa0af20945df3386811500343e7251e611c2ee/LICENSE)).
The [comparison with c25cdce4](https://github.com/JKWTCN/z7ii-extensions/compare/c25cdce49bbc672c154511508d58d48751ad648e...9aaa0af20945df3386811500343e7251e611c2ee)
lists 189 changed paths over 26 commits, none in the Open Gate plugin
or guide. Both revisions have record blob
`0c39b8aa85d6fcb1b3176acbd08a06570de870b1` and guide blob
`afbdb76eff7cbef6d166dd5bd8ee76952c19bd20`.

The [record task](https://github.com/JKWTCN/z7ii-extensions/blob/9aaa0af20945df3386811500343e7251e611c2ee/extensions/plugins/movie_open_gate/open_gate_native_record.h#L285-L318)
checks the Y slot, UV displacement and pending count, then retains
per-slot multiplicities across a native call that can refill the
descriptor. Only those counts are debited. This protects a particular
extension queue, not a stock Nikon generation ID. Transfer the timing
of the observation, not the offsets, release policy or slot layout.
The [Z6 II boundary](../experiments/nikon-stream-boundary.md#nikon-stream-boundary)
already distinguishes actual W1 reads from W8 production. Compare
the two W1 interval owners and their generations at enqueue and each
actual read in the same guest. A recycled address with a new owner,
a stale UV plane or a new descriptor for an old pair must fail the
freshness check. A matching pair alone does not explain the
[21→21 preview decision](../experiments/nikon-stream-cfg.md#stream-cfg-same).

**Modified Z6 II · hardware-reported, not independently verified.**
The [xioi notes](https://github.com/xioi/z6ii-cinematic/blob/c0cde579b9b6b68b4ad73edf1087b3a9c84440b1/docs/research-notes.md#L2322)
at master `c0cde579b9b6b68b4ad73edf1087b3a9c84440b1`
([PolyForm Noncommercial 1.0.0](https://github.com/xioi/z6ii-cinematic/blob/c0cde579b9b6b68b4ad73edf1087b3a9c84440b1/LICENSE))
describe two trials of build `f604745`: frame, byte and event counters
rose, but STOP did not respond and no new MOV appeared. A
[different build, dded145](https://github.com/xioi/z6ii-cinematic/blob/c0cde579b9b6b68b4ad73edf1087b3a9c84440b1/docs/research-notes.md#L2436-L2451),
reportedly closed both files and decoded all 6774 FHD H.264 pictures at
60000/1001. ZRV had 6661 valid records, one placeholder and a delayed
start. The counts cannot pair individual images. For stock 30000/1001,
require independent source identities, encoder reads, sample writes
and normal closure in one run. Reject a repeat even in a decodable MOV.

**Nikon · static.** The [Z 7II / Z 6II reference manual, HDMI output](https://onlinemanual.nikonimglib.com/z7II_z6II/ru/11_connecting_to_computers_and_hdmi_devices_02.html)
specifies 10-bit HDMI for N-Log/HDR (HLG), external recording and no
camera-card save for that setting. This is manufacturer documentation,
not a repository revision or a guest trace. Check HDMI depth, W8
representation and the decoded file's bit depth separately. Neither
the modified-camera reports nor the manual establish physical internal
N-Log on a stock Z6 II. Hardware remains NO-GO.

## Stage 37 · What a single IDR can establish

On 2026-12-27 UTC, `git ls-remote` matched all 13 current branch
heads to the last [ledger](external.json) entry per repository and
branch, excluding historical `xioi/z6iifw_patch`. Its old URL now
returns the same master SHA as `xioi/z6ii-cinematic`, not a separate
confirmation of the historical pin. No new revisions or dependencies.

**Author-reported QEMU experiment.** [xioi, experiment 1](https://github.com/xioi/z6ii-cinematic/blob/c0cde579b9b6b68b4ad73edf1087b3a9c84440b1/docs/research-notes.md#L117-L137)
([PolyForm Noncommercial 1.0.0](https://github.com/xioi/z6ii-cinematic/blob/c0cde579b9b6b68b4ad73edf1087b3a9c84440b1/LICENSE))
compares the first complete IDR input with and without a model-side
tone substitution on C1.70. The NV12 hashes differ. The model skipped
P pictures and later inputs included stale or zero data. This tests
propagation to one encoder input, not stock profile selection or
persistence. In our [file control](../experiments/nikon-decision-file.md),
162R presents FE155 repeatedly; the Off controls present two distinct
sources. Count distinct post-START sources read before STOP and visible
after normal closure, not just decoded pictures.

**Static source.** The [Z7 II release check](https://github.com/JKWTCN/z7ii-extensions/blob/9aaa0af20945df3386811500343e7251e611c2ee/extensions/plugins/movie_open_gate/open_gate_native_record.h#L285-L318)
([MIT](https://github.com/JKWTCN/z7ii-extensions/blob/9aaa0af20945df3386811500343e7251e611c2ee/LICENSE))
validates each Y/UV pair and counts references before the native call
can refill the descriptor. For Z6 II compare both plane owners before
reuse with the actual reads, rejecting a repeated source even when the
descriptor changes. The extension's counters are not stock frame IDs.

The [Nikon manual](https://onlinemanual.nikonimglib.com/z7II_z6II/ru/11_connecting_to_computers_and_hdmi_devices_02.html)
still specifies 10-bit HDMI and external-only recording for N-Log/HDR
(HLG). This restriction is independent of W8 stride and the guest MOV
format. No physical recording claim follows.

<a id="panel-sources"></a>
## Stage 38 · Separating a monitor input from a GUI change

Read-only review, 2026-12-27 UTC. No model or dependency update.
The [experiment](../experiments/nikon-panel.md) tests the Z6 II
descriptor and logical output, not the physical labels.

* **Baeyens, documentation.** Unchanged qemu-expeed main
  [9f350dca, Z6 II pin table](https://github.com/abaeyens/qemu-expeed/blob/9f350dcae34a09c97e4c7d779d8bfd176cbbc71f/docs/z6ii_pins.rst#L193-L223)
  ([GPL v2 text](https://github.com/abaeyens/qemu-expeed/blob/9f350dcae34a09c97e4c7d779d8bfd176cbbc71f/COPYING)).
  Candidate 6.2 high with the monitor pulled out vs 6.5 low on eye
  reflection. Change only one in the isolated sampling window. The
  documentation is newer than the test pin, not a local board input.
* **JKWTCN, Z7 II source.** [v0.45.0 to v0.46.0](https://github.com/JKWTCN/z7ii-extensions/compare/9aaa0af20945df3386811500343e7251e611c2ee...0912623e351ef8ea5544fb4469b23a6789803601),
  17 commits, 182 paths. [Display state](https://github.com/JKWTCN/z7ii-extensions/blob/0912623e351ef8ea5544fb4469b23a6789803601/extensions/sdk/display/display_state.h#L8-L68)
  ([MIT](https://github.com/JKWTCN/z7ii-extensions/blob/0912623e351ef8ea5544fb4469b23a6789803601/LICENSE))
  separates output routing and GUI readiness. A released callback need
  not imply a settled scene. [DISP return](https://github.com/JKWTCN/z7ii-extensions/blob/0912623e351ef8ea5544fb4469b23a6789803601/docs/custom-disp.md#L53-L66)
  concerns stills. On Z6 II, keep request, logical change, callback and
  GUI state separate. Do not copy enum values. The [queue excerpt](https://github.com/JKWTCN/z7ii-extensions/blob/0912623e351ef8ea5544fb4469b23a6789803601/extensions/plugins/movie_open_gate/open_gate_native_record.h#L285-L318)
  is unchanged: check Y/C at consumption, not just at slot allocation.
* **xioi, author model report.** [First IDR](https://github.com/xioi/z6ii-cinematic/blob/c0cde579b9b6b68b4ad73edf1087b3a9c84440b1/docs/research-notes.md#L117-L137),
  unchanged master ([PolyForm Noncommercial 1.0.0](https://github.com/xioi/z6ii-cinematic/blob/c0cde579b9b6b68b4ad73edf1087b3a9c84440b1/LICENSE)).
  A tone substitution affecting a first IDR is not fresh delivery at
  PX15. No substitution here. Check both planes, staging and edited
  presentation independently.
* **Nikon manuals**, not code or Git revisions: [10-bit HDMI](https://onlinemanual.nikonimglib.com/z7II_z6II/ru/11_connecting_to_computers_and_hdmi_devices_02.html)
  specifies monitor on, EVF off and external log recording.
  [Monitor modes](https://onlinemanual.nikonimglib.com/z7II_z6II/ru/02_getting_to_know_the_camera_02.html)
  and [C1.60 changes](https://onlinemanual.nikonimglib.com/z7II_z6II/en/17_changes_made_via_firmware_updates_05.html)
  distinguish tilt from eye response in viewfinder-priority modes.
  The manuals do not timestamp release of the display constraint.
  In 162R the low property preceded the worker's request 4; that is
  not an observed physical panel switch.

## Stage 39 · Selection versus applied output

Read-only review of the same three heads as Stage 38. No dependency
change. The two new source locators add checks, not stock results.

* **xioi, Z6 II C1.70 static analysis.** [Property 0x16A5](https://github.com/xioi/z6ii-cinematic/blob/c0cde579b9b6b68b4ad73edf1087b3a9c84440b1/docs/hdmi-nlog-usb.md#L496-L513)
  ([PolyForm Noncommercial 1.0.0](https://github.com/xioi/z6ii-cinematic/blob/c0cde579b9b6b68b4ad73edf1087b3a9c84440b1/LICENSE))
  is read as a 32-bit scalar despite a byte-sized consumer field.
  Unlike the first-IDR report, this is a property lookup method.
  Resolve the full ID, type, storage and writers for 0x0100 per build
  before interpreting the low byte. Neither width nor meaning transfers.
* **JKWTCN, Z7 II v0.46.0 source.** [LCD Hold](https://github.com/JKWTCN/z7ii-extensions/blob/0912623e351ef8ea5544fb4469b23a6789803601/extensions/plugins/lcd_hold/display.c#L14-L26)
  ([MIT](https://github.com/JKWTCN/z7ii-extensions/blob/0912623e351ef8ea5544fb4469b23a6789803601/LICENSE))
  reads mode, configuration, output and GUI source separately. Unlike
  the display-state definitions, this is a concrete check for a stale
  live-view mask. [Its scope](https://github.com/JKWTCN/z7ii-extensions/blob/0912623e351ef8ea5544fb4469b23a6789803601/docs/lcd-hold.md#L18-L27)
  is automatic switching in menus and playback, not movie output.
  On Z6 II compare the saved choice, current read, request and applied
  output across withdrawal. Do not transfer addresses or mode values.
  Keep [GPIO 6.2](https://github.com/abaeyens/qemu-expeed/blob/9f350dcae34a09c97e4c7d779d8bfd176cbbc71f/docs/z6ii_pins.rst#L193-L223)
  fixed and distinguish it from 6.5. The unchanged Z7 II queue check
  still calls for separate Y and C ownership checks at AVC consumption.
* **Nikon manuals.** The [M button](https://onlinemanual.nikonimglib.com/z7II_z6II/en/02_getting_to_know_the_camera_02.html)
  cycles monitor modes. The eye sensor switches output in Auto, not
  the saved selection. [C1.60](https://onlinemanual.nikonimglib.com/z7II_z6II/en/17_changes_made_via_firmware_updates_05.html)
  distinguishes the two viewfinder priorities: only (2) also activates
  briefly at startup, half-press or AF-ON. Tilt inhibits eye activation
  in both. [10-bit HDMI](https://onlinemanual.nikonimglib.com/z7II_z6II/en/11_connecting_to_computers_and_hdmi_devices_02.html)
  overrides the choice. The manuals identify neither a writer of
  0x0100 nor when the choice takes effect again. [Nikon NPS](https://nps.nikonimaging.com/technical_info/technical_solutions/z7_2_z6_2_tips/filming_n-log_footage/)
  lists 1920 × 1080 24p for external N-Log; that setting does not
  establish negotiation of VIC 32.

<a id="mode10-sources"></a>
## Stage 40 · Testing a profile versus seeing a change

Rechecked 2026-12-27 UTC. Same three heads as the registry, no dependency
change or third-party code import. These are comparison methods, not
evidence of an internal N-Log mode on a physical camera.

* Arne Baeyens, qemu-expeed, GPL-2.0 text in COPYING. [Live MIPU changes](https://github.com/abaeyens/qemu-expeed/blob/9f350dcae34a09c97e4c7d779d8bfd176cbbc71f/docs/mipu.rst#L55-L64)
  motivate separating gains from a six-window reload. [Pinned model](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/mipu_model.c#L420-L421)
  indexes Y2C after Y2Y; [newer code](https://github.com/abaeyens/qemu-expeed/blob/9f350dcae34a09c97e4c7d779d8bfd176cbbc71f/qemu/mipu_model.c#L420-L421)
  does it before. [Hardware order is open](https://github.com/abaeyens/qemu-expeed/blob/9f350dcae34a09c97e4c7d779d8bfd176cbbc71f/docs/mipu.rst#L138-L139).
  Local replay source SHA-256 382c2c69925c40a2e9d428a23c6be54e34a926e070869a1eac5fd7301c771e72.
  No change of arithmetic; local guest overlays add tracing, the established
  model encoder and controlled sink. No A/B between revisions is pooled here.
* [xioi curve comparison](https://github.com/xioi/z6ii-cinematic/blob/c0cde579b9b6b68b4ad73edf1087b3a9c84440b1/docs/research-notes.md#L107-L135),
  PolyForm Noncommercial 1.0.0, reports 2,062,728 Y and 893,756 chroma
  bytes changed. RGB-only is a counterexample to identifying log by
  appearance. No intervention replayed. Check matrices, active bank,
  offsets and luma/chroma curves on the consumed generation.
* [JKWTCN Z7 II v0.46.0](https://github.com/JKWTCN/z7ii-extensions/blob/0912623e351ef8ea5544fb4469b23a6789803601/extensions/plugins/movie_open_gate/open_gate_native_record.h#L285-L318),
  MIT: distinguish pending uses from descriptor retirement. Apply only
  that question to Z6 II: check Y and UV, generation, refill and actual
  consumption, not the numerical slot. No port or shared address assumed.
* [Nikon Z6 II HDMI manual](https://onlinemanual.nikonimglib.com/z7II_z6II/ru/11_connecting_to_computers_and_hdmi_devices_02.html):
  N-Log is documented for external recording. A closed file from the
  [offline writer](../experiments/nikon-mode10.md) does not change that scope.

<a id="input-gap-sources"></a>
## Stage 41 · Pairs, consumers and the first missing operation

Rechecked 2026-12-28 UTC. Same three heads as stage 40; no model
update or external code incorporated. Compare with the [Z6 II
input ledger](../experiments/nikon-input-gap.md#input-gap-queues).

* [JKWTCN Z7 II v0.46.0, MIT](https://github.com/JKWTCN/z7ii-extensions/blob/0912623e351ef8ea5544fb4469b23a6789803601/extensions/plugins/movie_open_gate/open_gate_native_record.h#L283-L311)
  checks pending uses and plane identity around refill. In full R,
  one accepted pair occupies up to six unretired positions after
  fallback. Count both planes and occurrences, not pointer novelty.
  No import of Z7 II buffer layout or lifecycle.
* [xioi, PolyForm Noncommercial 1.0.0](https://github.com/xioi/z6ii-cinematic/blob/c0cde579b9b6b68b4ad73edf1087b3a9c84440b1/docs/research-notes.md#L2425-L2428)
  reports 30 frames at 60000/1001 with concurrent ZRV, 27 full-slot
  misses among 104 ZRV frames and a 206.1 ms median ready-to-write
  delay. The author suspects service starvation; the first lost MOV
  operation is not isolated there. R has 15 frames at 30000/1001,
  a failed input pop before result 16, and no competing ZRV writer.
  Equal 0.5005 s lengths are not a shared failure signature.
* [Baeyens, qemu-expeed, GPL-2.0 text in COPYING](https://github.com/abaeyens/qemu-expeed/blob/9f350dcae34a09c97e4c7d779d8bfd176cbbc71f/docs/mipu.rst#L55-L64)
  distinguishes streaming from single-shot processing. Keep the
  tentative register interpretation separate from model measurements:
  last submission, end of MIPU and later PX15 read are three events.
  The pinned 663416a2 comparison stand is unchanged.

## Stage 46 · Width is not precision

Read-only review, 2026-12-30 UTC. Compared the requested commits with the
respective default branch heads: **zero commits ahead or behind** in both
cases. No import, build, hardware run or change to the pinned model.

* xioi/z6ii-cinematic, master `0656b36229ba8d70a3f56c6f6f7e2b0c65b7bf00`
  (PolyForm Noncommercial 1.0.0): the [first IDR experiment](https://github.com/xioi/z6ii-cinematic/blob/0656b36229ba8d70a3f56c6f6f7e2b0c65b7bf00/docs/research-notes.md#L125-L149)
  compares NV12 in the model. Skip pictures do not imply additional reads.
  The author's [2016×1344 OpenGate MOV](https://github.com/xioi/z6ii-cinematic/blob/0656b36229ba8d70a3f56c6f6f7e2b0c65b7bf00/docs/opengate.md#L5-L13)
  is a **separate camera report**, not a precision or N-Log test.
  [Input versus working slots](https://github.com/xioi/z6ii-cinematic/blob/0656b36229ba8d70a3f56c6f6f7e2b0c65b7bf00/docs/research-notes.md#L2272-L2273)
  prompted a separate allocation check here; [FHD60 values](https://github.com/xioi/z6ii-cinematic/blob/0656b36229ba8d70a3f56c6f6f7e2b0c65b7bf00/docs/research-notes.md#L2305-L2307)
  2FD000h and 2F7600h belong to different fields. Do not copy their
  interpretation, addresses or timing into our FHD30 descriptor.
* JKWTCN/z7ii-extensions, main `83b73185aa3d680e2e541e27642f8d8341dd7355`
  (MIT): [reported Z7 II recording](https://github.com/JKWTCN/z7ii-extensions/blob/83b73185aa3d680e2e541e27642f8d8341dd7355/docs/movie-nlog.md#L38-L57)
  without HDMI uses **NLC**, 1080p25 12-bit 4:2:2, not the AVC inlet.
  [Graph 6](https://github.com/JKWTCN/z7ii-extensions/blob/83b73185aa3d680e2e541e27642f8d8341dd7355/extensions/plugins/movie_nlog/capture.c#L24-L35)
  has separate full-height Y and UV with 2880-byte pitch.
  [The capture logic](https://github.com/JKWTCN/z7ii-extensions/blob/83b73185aa3d680e2e541e27642f8d8341dd7355/extensions/plugins/movie_nlog/capture.c#L475-L500)
  skips two, waits for completion of N+1 on a different slot before
  consuming N and stops on lost sequence or address reuse.
  [Y and UV compression](https://github.com/JKWTCN/z7ii-extensions/blob/83b73185aa3d680e2e541e27642f8d8341dd7355/extensions/plugins/movie_nlog/lossless.h#L253-L264)
  is separate. This suggests an ownership test, not a Z6 II lifetime guarantee.

The closest Z6 II candidate **before** W1 is wide W8, not proof of that
Graph 6 route. 2016 × 3/2 = 3024 fits two samples per three bytes just
as 1920 × 3/2 = 2880 does. But [our geometry](
../experiments/nikon-intermediate.md#nikon-intermediate-controls)
is active 2014×1130, two bases 3,417,120 bytes apart. The pinned
[consumer](../experiments/nikon-consumer.md) reads 2014 bytes per row,
1130 Y and **565** distinct C rows; modeled byte lanes are not hardware
component order. The modeled store leaves 1010 bytes untouched. Mode 10
in the paired test uses narrow 2016. Neither slot alternation nor a
complete second field before reuse follows from pitch. [Mixed reads](
../experiments/nikon-menu45.md#menu45-files) preclude assuming even
one more safe turn across windows.

**One distinguishing test, not run:** for an independently observed wide
producer, latch *both* planes at completion and bound them by the first
overlapping write, with sequence and owner. Use an identity ramp with
constant upper eight bits and a permuted low nibble 0–15, staggered by
lane and row for Y, Cb and Cr. Predeclare candidate packing and require
the inverse to recover the permutation on a held-out ordering, including
adjacent chroma rows. Check a known packed fixture, an eight-bit upshift
and identical input with different padding poison. Without an independently
precise producer and pre-reuse bytes, the physical order, low bits,
vertical subsampling and available time remain **UNKNOWN**. No NLC port.
