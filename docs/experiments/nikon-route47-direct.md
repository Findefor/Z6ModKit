# Stage 47 · Direct preview → guest files

<a id="route47-direct"></a>

**Offline diagnostic.** Can we store two different fresh N-Log
images in *one preview session*, without admitting a movie at all?
Yes on both builds with an experimental **volatile** guest and a
separate **model** precision extension. This is neither a stock
recording nor evidence of physical 12-bit packing. No hardware,
camera transport, install image, guest network, HDMI sink, movie
START, AVC payload, host card writer or remux. The [Q18 control](nikon-route47.md)
is independent.

<a id="route47-preview"></a>
## Which graph and why?

[Z7 II controls](https://github.com/JKWTCN/z7ii-extensions/blob/83b73185aa3d680e2e541e27642f8d8341dd7355/extensions/plugins/movie_nlog/controls.h#L91-L114)
take the REC gesture before the standard movie when armed. Its
[capture](https://github.com/JKWTCN/z7ii-extensions/blob/83b73185aa3d680e2e541e27642f8d8341dd7355/extensions/plugins/movie_nlog/capture.c#L414-L450)
checks the output and table, not a simultaneous movie. Compare
[slot checks](https://github.com/JKWTCN/z7ii-extensions/blob/83b73185aa3d680e2e541e27642f8d8341dd7355/extensions/plugins/movie_nlog/capture.c#L475-L500)
and [copy guards](https://github.com/JKWTCN/z7ii-extensions/blob/83b73185aa3d680e2e541e27642f8d8341dd7355/extensions/plugins/movie_nlog/lossless.h#L168-L206)
(MIT; reviewed 2026-12-31 local). Adopt the **separation** and
verify the data, not graph 6, addresses or timings from that camera.
Here requests are test mailbox events, **not** a working REC key
handler. The [Z6 II ROM checks](nikon-route47-side.md) independently
establish J+3F8, stride 68 hex and the conditional W2 assignment.

* C1.70 exploratory, C1.62 confirmation. Same original masters as
  [stage 46](nikon-avc46.md), EG runtime base 10020000. Change only
  synthetic RAM: start with [guest Menu On](nikon-menu45.md),
  FHD25 (C02=5, HPD low, 3300=0). Extend the existing selector
  observation at 10315880 / 10314F0C to test LIVE=1, FHD fields
  +4D5=1 and +4D6=5 and incoming +AC=1. In that case supply +AC=5
  and +46C word 00010000. Resume the displaced byte load. This is
  a preview configuration intervention, **not** a stock HDMI state
  or a bypass of a movie admission result. Original downstream
  code chooses **21**, constructs the batch and programs the ports.
* Pilot C1.70: **128/128** complete N-Log fingerprints but 101
  successful W2 outputs of 1392×784, pitch 2112, only 1392 active
  bytes × 784/392. The constructor uses a nonempty CFG+EC rectangle
  (10308F26, 103FD3AA) rather than the FHD fallback. Three separate
  64-byte filesystem markers from the idle context had zero reported
  transfer and **no FAT files** despite zero return codes. Not
  pixel tests; not proof that idle context was the sole cause.
* In the task experiment also supply (0,0,1920,1080) at +EC before
  construction. Signal from idle, consume in the guest task at the
  guarded selector. In the first triplet, successive requests at
  34.28 / 35.13 / 36.38 s. Verify row counter +44, selected W2
  +2048, window enable, both pitches, dimensions and C−Y=33B900
  hex. Copy Y then UV to a private 6,220,800-byte guest staging
  area; compare counter and pointer before/after. No hold or
  address correction. The actual closed file must match both
  complete expected plane hashes, not just probes inside them.
* Cache operation then original guest open, two writes and close
  (even PCs 105C1716/105B7A86, 105C181A/105B7B8A,
  105C1748/105B7AB8). Register observer, request and return witness,
  3,110,400 bytes **each** reported, original card service and
  independent FAT32 root extraction (both allocation tables,
  unshared exact-length chains). Files FRAME001.BIN etc., not MOV.
  A matching full payload proves this copy's bytes, not a lease
  against every possible writer or the time available on hardware.

<a id="route47-density"></a>
## Where the 12 bits come from

The private compiled stand's iip_model.c SHA-256 is
`91489d27bc439b5842f0842f0499cc29b87b918c0ffa033e4186fcaf2df0b105`.
Its streaming path does **not** enable the one-shot full_c variant.
Compile [the callback probe](../../scripts/check_nikon_route47_resample.c)
against that pinned file and headers, no NDEBUG. Same 2014×1130
input pitch 3024 and 1920×1080 output pitch 2880:

| Device model | Y rows | C rows | active bytes/row | total bytes |
|---|---:|---:|---:|---:|
| Original streaming resample | 1080 | 540 | 1920 | 3,110,400 |
| Isolated full_c destination control | 1080 | 1080 | 1920 | 4,147,200 |
| Separate precision experiment | 1080 | 1080 | 2880 | 6,220,800 |

This confirms the width counterexample even when full height is
requested. Neither row padding nor doubling the old C rows repairs it.
[Model instrumentation](../../scripts/nikon_route47_model.py) uses a
single invalidated-on-next-job tap from actual RAW12, **not** the byte
W8 at pitch 3024. [Arithmetic](../../scripts/nikon_route47_precision.h):
retain each Bayer row's G with shared R/B, apply the observed register
transform through tone tables, YCC and gains, then quantize to 0…4095
(chroma centered at 2048). Center ROI 46,24 in developed coordinates;
one Y value repeated horizontally per pair, one Cb and Cr per pair
on **each** row. Thus 960×1080 distinct luma positions at most,
not full-resolution demosaicing. Tight little-endian
pairs A + 4096 B. A successful current-generation unit 36 hex W2 with
the correct geometry is required. Only its final model store is
replaced with the high-precision planes. This is **not** evidence for
a packed W8 → physical IIP path or for freshness of the bytes at the
programmed W8 address.

The FE chart adds a patch before sensor sampling (rows 600…1199,
columns 300…899; R/B 1600, Gr 1400, Gb 1800). No low-bit injection.
[Independent host replay](../../scripts/check_nikon_route47_samples.py)
regenerates FE and W8 hashes, checks registers against the build's
N-Log reference, calls the pinned point developer with the two
green choices, and compares all 4,147,200 unpacked codes per file.
A STANDARD menu label alone says nothing about applied tables.
Exposure multiplier on FE11: 2.095 (1.70) vs 1 (1.62); no claim of
an externally calibrated HDMI exposure. This checks model arithmetic
with shared upstream code, not an independent optical reference.

<a id="route47-trials"></a>
## Results

| Task trial | Job fingerprints | Full W2 | Distinct files | Request ticks | FE in files | Fresh |
|---|---:|---:|---:|---|---|---:|
| 1.70 | 129/129 | 92 | 3 | 1034,1055,1086 | 11,32,**52** | 2/3 |
| 1.62 | 129/129 | 99 | 3 | 1033,1054,1085 | 11,32,63 | 3/3 |

C1.70 tick 1086 (36.392224216 s): W8 C2D0E599 not aligned,
unit 36 refuses before executing. No new W2. The still-readable
EAA20000/EAD5B900 holds **tick 1075**, develop 54, not 65. Old
payload matches exactly but fails freshness by 11 ticks. The file
is not discarded. On C1.62 the third request gets develop 65.

In these six files 10,000 unequal Gr/Gb pairs, respectively
20,000 / 10,000 / 10,000 differing vertical Y / Cb / Cr pairs
per image. For each channel bits 0…3 each take both states and
match the pre-byte reference. All 16 low nibbles observed per
channel on 1.70. **Not all codes exercised** in 1.62 live data:
Cr lacks 13 in these three files; Y lacks 4 in files 1 and 3.
Requiring 16 live bins failed as a coverage test; it did not
find a single wrong sample. Separately test all 4096 codes in
each packing position and reject shifted bytes, swapped bits,
constant tails, exchanged UV and repeated adjacent rows.

## Burst and counterexamples

Alignment-only 1.70 negative: **25 closed, 23 byte matches, only 19
also in the observed SIDE interval**. Files 3/8/18/22 match bytes
at out-of-pool addresses. File 4, tick 1037: EF5A6A00 aliases W8;
full W2 emit for develop 16 but a develop 17 store at 34.437314136 s
before the FS call, payload mismatches. File 11, tick 1045:
C2D36F80 outside the intended surface pool, software emit but
**zero** completed rows. Bytes mismatch. An emit message,
nonnegative FD or even two exact write counts are not evidence
of input validity. Do not treat the other four aliases as leases.

Require the six **observed** bases EAA20000 + i×677200 hex
(2×33B900; i=0…5, end ED0EAC00), in addition to the W8
plausibility, W2 geometry and stable-copy tests. This is a conservative
bound on this single fixture, **not** a portable pointer map. Reject,
never redirect or retain. Re-arm on the next distinct counter until N
copies. The independent audit enumerates all skipped ticks and checks
them against the guest receipt. Source = invalid W8 base/range/alignment;
destination = W2 gate after source. Ticks are 40,002,224 ns apart.

| Build | Files / distinct fresh | FE first…last | Ticks | Source / dest missed | W8 address in same-develop stores |
|---|---:|---|---:|---:|---:|
| 1.70 | 25 / 25 | 11…47 | 37 | 5 / 7 | 20 |
| 1.70 | 100 / 100 | 11…167 | 157 | 15 / 42 | 82 |
| 1.62 | 25 / 25 | 11…48 | 38 | 3 / 10 | 22 |
| 1.62 | 100 / 100 | 11…167 | 157 | 17 / 40 | 83 |

Both 100-file sessions cover 34.312108568 to 40.552455512 s
(first to last selected output), not four seconds of continuous
imagery. Longest contiguous FE run: **seven** in either series.
Each shorter run is an exact 25-frame prefix of the corresponding
longer run (counter, destinations, FE, timings, file hashes, full
sample and source proofs). No extra independent frames from
counting both prefixes. Per long boot: 279 N-Log jobs, 193 / 180
complete W2 writes across the whole observation including outside
the burst. Every burst file has 20,000 / 10,000 / 10,000 differing
vertical pairs and all four low bits exercised. Across 100 frames
1.70 uses every nibble per component; 1.62 lacks Cr code 13.
All completed boots reached paused with both process exits 0.

**File and model sample proof PASS. Continuous recording FAIL.**
An address match is not a last-reader or lifetime proof. Conversely
a mismatch still permits a correct diagnostic file **because the
model uses the current FE tap instead of W8 data**. This affects
FE17/26/29/37/38 in 1.70's 25-file series and even FE63 in 1.62's
first triplet. The report lists each mismatched FE. Of the three-file
samples, both fresh sources match on 1.70; two of three on 1.62. Do not pool the runs
as one clip. Neither 100 files nor their nominal frame rate measures
card bandwidth. At 25 Hz uncompressed data alone would require
155,520,000 B/s; the guest writes into a virtual medium.
A 1.70 25-file attempt ended before the first request (no exit
proof); one 100-file setup used an invalid input deadline and
stopped before the measurement boot. Both BLOCKED, neither a
zero-frame observation. Keep the original deadline 37600 for
both durations.

<a id="route47-ztools"></a>
## Compatibility boundary

[Z7 II NLC8](https://github.com/JKWTCN/z7ii-extensions/blob/83b73185aa3d680e2e541e27642f8d8341dd7355/docs/movie-nlog.md)
and [ztools parser](https://github.com/JKWTCN/ztools/blob/720a777f9ebb571e01cdcd201f71810626ec4195/src-tauri/src/nlc.rs#L168-L215)
(checked 2026-12-31; ztools Cargo version 0.3.0, no license assumed).
**After** NEF unpack, the same LE12 byte order and planar
yuv422p12le offsets 0, 4147200, 6220800 work. A separate host layout check on the three-file trials and all four
25/100 series reconstructed the expected word hashes. FFmpeg rawvideo
round-tripped the first planar frame in each set, 8,294,400 bytes.
This tests the post-unpack layout, not the ztools application.
**Not an NLC file.** The raw files lack the 64-byte NLC8 header,
sequence, two lossless NEF streams (each limited to 3 MiB), aligned
UV offset, 4096-aligned packet span and source signatures. No
ztools import, Z6 II NEF engine, audio or 25 Hz throughput claim.
A header around raw bytes would fail the decoder. Next test an
original Z6 II two-plane lossless round-trip against the already
verified planes before implementing a container.

**Follow-up:** [stage 48](nikon-nef48.md#nef48-control) tests the two
submissions first, then independent decoding of one guest file.
The original BIN control stays separate. Its series check now also
requires adjacent FE and IIP counts, measured RAW and IIP intervals,
phase and both distinct plane hashes; no saved pass replaces a replay.

## Replay

Under the [stage storage guard](../research-storage.md), one offline
job at a time: 13 GiB peak for triplets, 15 for series (including
virtual media, scratch, model output and host copies); no extra
W1 dumps. Use [the same isolated baseline](nikon-avc46.md#avc46-replay),
build the route47 register plugin, use all D47, R47, FE, VF, TP,
LT, MC40 and guest FS call witnesses in points.log (no ordinal
prefix here). Check masters and fixture inputs **before** replay.
The primary series is reproducible with the following private recipe:

1. Compile [the selector](../../scripts/nikon_route47_selector.S)
   for arm-none-eabi Thumb, define ROUTE47_SYNTHETIC_GUEST and
   LANE=170 / 162, BACK=10315885 / 10314F11 hex. Supply flat .text
   as /ram0/preview2.bin and /ram1/preview2.bin to the
   [separate relinker](../../scripts/relink_nikon_route47_preview.py).
   Only inside the isolated machine; no firmware file output.
   Monitor SHA-256 `b391ea9340189c687f43866381908dbcf39992aa457bf25457152ed146eb0dcf`.
2. Compile [the task](../../scripts/nikon_route47_guest.c) with the
   same lane and synthetic guard, Cortex-A7 Thumb soft-float clang
   -Oz, freestanding, no builtins, unwind tables or stack protector.
   Link entry frame at synthetic D1004000 with arm-none-eabi-ld and
   extract the flat guest object locally. The alignment control is
   **not** the default. Do not mix the three single-request fixtures
   with the burst program. Public-source recompile of both series
   adapters, both selectors and relink compared byte for byte.
3. Isolated menu test, unchanged On keys through m@31.6, no REC
   events. Supply C02=5 in the guest settings request. Use a single
   idle mailbox signal at 34.28 (25 or 100 to synthetic D100F818).
   Guest work runs in task context. End 39 / 45 s respectively,
   snapshot D1007000 for (N+1)×128 bytes as witness.bin, D100F800
   for 128 bytes as receipt.bin at end−0.59. Keep card.img sparse
   and immutable after exit, log, metadata, regs, host status and
   seals under the stage directory, not in Git. Pin the task
   under 170-pool/frame.bin or 162-pool/frame.bin in inputs.sha,
   the receipt by name in boot.sha, and check all local hashes.
   For the negative control use the corresponding burst directory
   instead of pool. A manifest is not a new execution.
4. Verify manifests; run `python3 scripts/check_nikon_route47_direct.py
   FOLDER MASTER --monitor SHA --seals POINTS_SHA WITNESS_SHA
   --model PINNED_UPSTREAM_QEMU --scene SCENE`. For the C1.70
   alignment negative use `--alignment-control`; require FAIL on
   freshness and both specific counterexamples. `--pilot` checks
   only the initial no-file idle control. Compare series counts to
   the guest receipt, and search all card directories for a MOV. The final JSON separates
   closure, observed samples, skipped ticks and freshness. A
   successful audit is not a claim of continuous recording.

<details>
<summary>Evidence graph · Wide W2 and direct guest FAT without a movie</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-route47-direct",
  "label":"Wide W2 and direct guest FAT without a movie",
  "anchor":"route47-direct",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_route47_direct.py","scripts/check_nikon_route47_samples.py","scripts/nikon_route47_model.py","scripts/relink_nikon_route47_preview.py","scripts/check_nikon_direct_color.py","scripts/build_nikon_route47.py","scripts/relink_nikon_route47.py"],
  "conditions":"Cold FHD25 modified preview in synthetic RAM with HPD low. No movie. RAW12 chart, pre-byte model extension, isolated SD and independent host reference.",
  "limits":"No physical packing or service deadline, no inference to arbitrary W8 contents, no continuous movie, compression or stock admission.",
  "nodes":[
    {"id":"claim.nikon-route47-task","label":"A volatile preview can deliver at least two fresh, distinct N-Log model W2 images through the guest file service in one boot.","anchor":"route47-trials","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-route47-wide","label":"Pitch 2880 alone produces complete packed 12-bit 4:2:2 planes in the original stand.","anchor":"route47-density","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-route47-stale","label":"A stable W2 pointer and a closed guest file guarantee a fresh source.","builds":["C1.70"],"anchor":"route47-trials","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-route47-nef","label":"Can an original Z6 II lossless path encode both planes to compatible streams?","anchor":"route47-ztools","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.nikon-route47-direct","depends_on","exp.nikon-route47-side"],
    ["exp.nikon-route47-direct","depends_on","exp.nikon-menu45"],
    ["claim.nikon-route47-task","depends_on","claim.nikon-route47-side"],
    ["claim.nikon-route47-task","depends_on","claim.nikon-live-color-split"],
    ["claim.nikon-route47-wide","depends_on","claim.nikon-route47-archive"],
    ["question.nikon-route47-nef","depends_on","claim.nikon-route47-task"]
  ]
}
```

</details>
