<a id="nikon-depthwriter"></a>
# Current RAW → separate 10-bit developer → AVC → original MOV writer

**C1.70 and C1.62, 60/60 and 300/300 PASS.** This is a true software precision
test, **not** an EXPEED packing result or native internal N-Log.
Hardware NO-GO. [Physical W8 remains separate](nikon-w8-shadow.md).

## Prediction and controls

If the separate [pre-clamp developer](nikon-precision10.md) can supply
the synchronous diagnostic AVC and original guest writer, the complete
decoded word planes must match the developer on each current FE. A
10-bit SPS, nonzero suffixes or a playable file alone would not prove
this. In particular the 8-bit-upshift control has a 10-bit SPS too.
The paired one-RAW-bit contrast, synthetic ramp and color chart on
that card establish a pre-byte low-bit source independently of the MOV.
No synthetic output frame file is mounted by this guest.

Start from the [current-RAW calibration, scene and queue](nikon-live-recording.md).
The **parallel byte control** still matches scoped FE55 Y/C and W1
before disconnection; it remains active for comparison but never feeds
AVC in this variant. The same FE55 N-Log registers and **current**
Off-exposed RAW are inputs to a namespaced MIPU copy. Before any
byte clamp it quantizes floating Y, Cb and Cr directly to 10-bit
samples in 16-bit words. Its separate integer box scaler is a software
IIP substitute, **not** a higher-depth replay of the observed W3/W1
filter chain. Planar little-endian 4:2:0, Y 1920×1080, Cb then Cr
960×540, 6,220,800 bytes total, low ten bits significant. No NV12
promotion or P010 interpretation.

The QEMU `D10 stage` observation accompanies the synchronous develop.
Require ordered sync → byte-control tap → `D10 take` → IDR digest.
The selected pointer and **full** word length go to the #95 lossless
FFmpeg/libx264 helper as yuv420p10le. Nikon still controls admission
(Off), input cadence, buffer service, closure and MOV publication.
The rerender checks all word surfaces, including discarded stages, and
the original byte callback against the separate tight Y/C control.
Check sample offsets, sizes, headers, payloads, timing, media coverage
and both FAT copies; independent FFmpeg frame hashes must match the
input word hash for **every** coded picture, including the edit-hidden
one. Reject an unpaired/late word read, missing low-bit class, wrong
SPS depth or a byte-control substitution.

## Measured

FHD 30000/1001. `avcC` SPS / PPS lengths 21 / 5 instead of 20 / 5;
profile_idc 244 in **both** variants. Separate SPS parse: chroma_format_idc
1, luma **10**, chroma **10**. Each short run publishes 60 distinct
IDRs, 59 presented, 96,096 stereo PCM frames, zero coded-duration
error. CTTS covers 20/60, not a full presentation proof. Same observed
RAW, byte-control frame and encoder timestamp on **60/60** corresponding
short samples vs the 8-bit arm per build. Upper STOP notification is 400,000 ns
later on C1.70 and 692,512 ns later on C1.62; not identical guest timing.
Short runs have no recorded quit reset, but no complete process witness
(host **BLOCKED**). See the [independent host and timing checks](nikon-live-verifier-gates.md). No source audio timing claim.

| Build | Selected FE | MOV SHA-256 |
|---|---|---|
| C1.70 | 146–205 | dd1595c1e90eb1cae75955063f1b9a72455d94bb5f75281f9ee1979c2cf43a7f |
| C1.62 | 152–211 | c718fe4252267031ac090c46e24fb71fdd595ad4cd5336d814f145006fff79e6 |

Counts of `word & 3` over **all** selected samples. Whole-frame equality
preserves the suffix on every plane, not only the histogram.

| Build / plane | 0 | 1 | 2 | 3 |
|---|---:|---:|---:|---:|
| C1.70 Y | 88577280 | 18361038 | 16020 | 17461662 |
| C1.70 Cb | 17190 | 4311264 | 24942576 | 1832970 |
| C1.70 Cr | 32580 | 26774826 | 28800 | 4267794 |
| C1.62 Y | 29441752 | 44149520 | 26045864 | 24778864 |
| C1.62 Cb | 10571538 | 7526418 | 2958096 | 10047948 |
| C1.62 Cr | 9450104 | 3239448 | 7678114 | 10736334 |

**C1.70 extension PASS** with the same ELF, schedule live300, end at
56 s and the post-run QMP barrier. FE146–445: 300 fresh, unique,
published and bit-exact decoded word frames (299 presented), 480,480
PCM frames, 10.010 coded seconds. SHA-256
`bbf3728561469f76f4a04c62f3cbe161e978e433396d9ebca9dd8366b9ee54a5`.
All 300 RAW and parallel byte-control hashes match the corresponding
8-bit run. 268 RAW timestamps and 71 syncs are time-identical. Of the other
syncs, 171 are later by 13,056 ns and
58 later by 26,112 ns. Age 31.933432–31.972600 ms. STOP notification
3.190656 ms later; eight selected FE follow it. Ten initial active FE
are not selected. Both QMP status replies say paused, no quit reset;
this first barrier revision did not record process return codes (host **BLOCKED**).
The longer clip is not a claim of real-time throughput.

Regression: the [#95 repeated-header negative](nikon-native-avc.md)
still has 75 malformed samples; both normal codec controls retain
78/78 valid framing and their existing PCM clock failure. The default
geometry/parser path still requires eight bits. A parameter-set
boundary must not reuse the media-span cursor.

**C1.62 decisive extension PASS** under the same schedule and model.
FE152–451, 300/300 exact and distinct, 299 presented, 480,480 PCM
frames. All three planes exhibit all four low-bit classes. Eleven
initial active FE were not selected; nine selected FE during drain.
Age 0.261608 ms. The same 300 RAW and byte-control hashes, but only
110 RAW times and 177 sync times equal the paired 8-bit run; the
other 123 syncs are 13,056 ns later, STOP notification 1,152 ns
earlier. Both post-run checks saw paused and both QEMU exit codes
were zero (host **PASS**). MOV SHA-256
`6d0842f082a104e9ec3316b9aef350984f9ba6cb0951818fb90d4071b2d3ab58`.

## Reproduction and limits

Same masters and load base 0x10020000 (only master addresses subtract
this for file offsets), offline Linux build, fresh /out, no /feed.
No new guest addresses. On the host, create a private directory for
the locally generated C and its include. Mount it read-only at
/precision for linking only. ELF SHA-256
`99a7aa1a3443b6f90436e1317ecc425b660f21ea85492abd9c62a013ef626ada`.

```sh
"$py" scripts/check_nikon_precision10.py emit-c "$model" "$private/develop10.c"
cp scripts/nikon_precision10.c "$private/"
# Linux build and guest as in the live card, with this ELF at /monitor
python3 /tools/relink_nikon_depthwriter.py
python3 /tools/run_nikon_live.py capture "$build" /master /vendor /out/replay \
  --arm late --observer rec --tone nlog --schedule preroll_early --end-at 48
# Long control: LAB_QMP_BARRIER=1, --schedule live300 --end-at 56
# Host with pinned upstream model and separately pinned linked IIP sources
"$py" scripts/check_nikon_depthwriter.py "$capture" --model "$model" --iip "$iip"
"$py" -m unittest discover -s tests -p test_nikon_depthwriter.py
```

Open: isolate filter differences using the same pre-clamp intermediates
and a higher-precision implementation of the observed IIP stages.

<details>
<summary>Evidence graph · Live pre-clamp 10-bit model through the guest writer</summary>

<!-- research-graph -->
```json
{
  "id": "exp.nikon-depthwriter",
  "label": "Live pre-clamp 10-bit model through the guest writer",
  "anchor": "nikon-depthwriter",
  "runs": {"C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"}, "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"}},
  "scripts": ["scripts/check_nikon_depthwriter.py", "scripts/relink_nikon_depthwriter.py", "scripts/check_nikon_precision10.py", "scripts/check_nikon_live.py", "scripts/relink_nikon_live.py", "scripts/run_nikon_live.py", "scripts/check_nikon_native_avc.py", "scripts/check_nikon_lineage.py", "scripts/nikon_codec.py", "scripts/check_avc_sample_depth.py"],
  "conditions": "Off guest, same current RAW and N-Log register snapshot, separate high-precision developer and box scaler, all-intra lossless diagnostic AVC.",
  "limits": "No hardware or physical pitch inference. Synthetic model. Not native N-Log, nor a high-depth implementation of the stock IIP. Partial CTTS and first picture hidden.",
  "nodes": [
    {"id":"claim.nikon-depthwriter-long","label":"The diagnostic word path also yields 300 unique exact pictures in one MOV.","builds":["C1.70","C1.62"],"evidence":["emulated"],"hypothesis":"supported"},
    {"id": "claim.nikon-depthwriter-current", "label": "A guest MOV carries all 60 consecutive high-precision current-RAW pictures. The 10-bit SPS and all decoded planar words match, including low bits on Y, Cb and Cr.", "builds": ["C1.70", "C1.62"], "evidence": ["emulated"], "hypothesis": "supported"},
    {"id": "question.nikon-depthwriter-filter", "label": "How would a high-precision model of the observed IIP filters differ from this separate integer area scaler?", "builds": ["C1.70", "C1.62"], "evidence": ["unverified"], "hypothesis": "open"}
  ],
  "edges": [
    ["claim.nikon-depthwriter-long","depends_on","claim.nikon-depthwriter-current"],
    ["claim.nikon-depthwriter-current", "depends_on", "claim.nikon-live-continuity"],
    ["claim.nikon-depthwriter-current", "depends_on", "claim.nikon-precision10-raw-low"],
    ["claim.nikon-depthwriter-current", "depends_on", "claim.nikon-precision10-roundtrip"],
    ["claim.nikon-depthwriter-current", "supports", "question.nikon-precision10-guest"],
    ["question.nikon-depthwriter-filter", "depends_on", "claim.nikon-depthwriter-current"]
  ]
}
```
</details>
