<a id="avc-sample-depth"></a>
# Which sample bits survive standalone AVC?

**Standalone fixture PASS. Nikon run: C1.70 BLOCKED; C1.62 BLOCKED.**
BLOCKED refers to a native high-precision input-to-recording witness, not
to FFmpeg. Neither Nikon master nor any guest was run for this card.

## Question and prediction

Can the Linux encoder already used by [#95](nikon-native-avc.md#nikon-native-avc)
preserve the two low bits of 10-bit Y, Cb and Cr without rounding or
exchanging the chroma planes? Can a 12-bit input pass the same encoder
unchanged? An SPS or a profile name alone cannot distinguish exact sample
preservation from coding an already-quantized source.

The [synthetic tool](../../scripts/check_avc_sample_depth.py) uses tight
32×32 progressive 4:2:0, with a separate non-neutral pattern per plane
and both low bits exercised. Seven frames are the base and six variants:
flip bit 0 or 1 in exactly one plane, at every sample, without changing
its upper eight bits. Compare all decoded samples with the original
planar integers, not decoded hashes against each other. Read both depth
fields and chroma format from Annex B SPS independently of FFprobe.
Require the natural decoded format and dimensions, and disable automatic
pixel-format conversion at both encode and decode. Use FFmpeg/libx264,
one encoder thread, veryfast, QP 0, all-intra, 30000/1001 source rate.

## Observed controls

| Standalone input | SPS profile_idc / luma:chroma bits | Natural decode | Outcome |
| --- | --- | --- | --- |
| Explicit upper-eight-bit projection, interleaved NV12 | 244 / 8:8 | yuv420p | 7/7 exact to projected reference; all six low-bit variants collapse to the base in all planes |
| Tight planar 10-bit LE | 244 / 10:10 | yuv420p10le | 7/7 exact to original; both bits survive independently in Y, Cb and Cr |
| Tight planar 12-bit LE with conversion disabled | No SPS or coded bytes | None | Correct rejection; encoder and input have no common pixel format |
| Explicit 12→10 projection, then tight planar 10-bit LE | 244 / 10:10 | yuv420p10le | 4/4 exact to projected reference, **not** to 12-bit input |

All emitted streams have SPS chroma_format_idc 1. Each seven-picture
arm compares 7,168 luma and 1,792 samples of each chroma plane. In the
12-bit arm, retain the same upper ten bits and cycle all four two-bit
suffixes at every sample over four frames. The explicit unsigned
right-shift by two maps them to the same 10-bit picture every time.
This is a stated synthetic integer projection, not a measured Nikon or
FFmpeg color conversion. The identical profile ID in the two exact
arms is itself a warning against inferring depth from the label.

An EOF one byte short in either the first or the second 10-bit input
frame fails with a corrupt-packet diagnostic. The tool publishes no
files and does not accept any partial stream. Unit controls reject a
decoded low-bit loss in each plane, swapped Cb/Cr, truncated or extra
decoded bytes, and inconsistent or truncated SPS format fields.

## Source, scope and next check

- **Stock firmware in the pinned model, earlier result:** the [RAW precision
  card](nikon-raw-precision.md#nikon-precision-observations) records changed
  W8 pitch but byte-wide modeled stores and 8-bit AVC on both builds.
  Source RAW bit sensitivity can survive *as changes in 8-bit codes*;
  this is not evidence of extra output bits or physical EXPEED behavior.
- **#95 model integration, inspected source:** [patch](../../patches/nikon-native-avc.patch)
  at [9f4168d](https://github.com/Findefor/Z6ModKit/commit/9f4168defcfb04f4e4eaccdf632c2b6ba472404f)
  takes contiguous 1920×1080 NV12 (8-bit) at the DI tap and invokes
  FFmpeg inside the sync callback. It does not pass a 10-bit source
  to the library. Do not reinterpret a successful guest MOV as a
  10-bit test.
- **This card, standalone software only:** the same Linux user-space
  stack preserves 10-bit synthetic Y/Cb/Cr when explicitly supplied
  with that format. Direct 12-bit input is unsupported by that encoder
  configuration, not ruled out for AVC in general or for another
  library. Static evidence: #95 contract and parsed SPS. The host
  comparison executes software on a synthetic fixture, not Nikon code.

No test of native plane packing, continuous frames, native codec behavior,
N-Log transfer or LUT, guest MOV framing or timing, camera, card or HDMI.
The supported hypothesis is exact standalone 10-bit preservation under
these conditions. Native high-precision recording stays open. Next,
establish contemporaneous, format-tagged native Y/C sample provenance
before attempting a widened model input contract; a successful host
re-encode is not that evidence. No guest or hardware run is implied.

## Reproduce offline

Use the **already local** Linux arm64 image from the [#95 environment](nikon-native-avc.md#reproduce-offline).
This is the Docker image ID, not a registry manifest/tag. FFmpeg
6.1.1-3ubuntu5, Ubuntu packages `ffmpeg 7:6.1.1-3ubuntu5` and
`libx264-164 2:0.164.3108+git31e19f9-1`, Python 3.12.3.
No network, USB, guest, firmware, or writable host output mount.

```sh
image=sha256:9139f87c8734f72d697bbc37503d32ddb73496a4680dd0bb58f8533a491747ce
docker run --rm --network none --pull never \
  --mount "type=bind,src=$PWD/scripts,dst=/tools,readonly" \
  "$image" python3 -B /tools/check_avc_sample_depth.py
python3 -m unittest discover -s tests -p test_avc_sample_depth.py
```

<details>
<summary>Evidence graph · native inputs remain unverified</summary>

<!-- research-graph -->
```json
{
  "id": "exp.avc-sample-depth",
  "label": "Standalone AVC sample precision and the untested native recording boundary",
  "anchor": "avc-sample-depth",
  "runs": {
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"BLOCKED"},
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"BLOCKED"}
  },
  "scripts": ["scripts/check_avc_sample_depth.py"],
  "conditions": "Standalone Linux arm64 FFmpeg/libx264 fixture PASS. Both firmware entries mark the blocked native witness, not runs of Nikon code.",
  "limits": "Synthetic tight Y/C only. No native plane packing, guest recording, timing, log transfer or hardware claim.",
  "nodes": [
    {"id":"condition.avc-sample-depth-host","label":"Separate QP0 all-intra host encode/decode on pinned Linux tools, with no firmware or guest inputs."},
    {"id":"question.avc-sample-depth-native","label":"Is there a contemporaneous measured high-precision Y/C source and format binding at the native recording boundary?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["exp.avc-sample-depth","depends_on","exp.nikon-native-avc"],
    ["exp.avc-sample-depth","depends_on","exp.nikon-raw-precision"],
    ["question.avc-sample-depth-native","limited_by","condition.avc-sample-depth-host"]
  ]
}
```

</details>
