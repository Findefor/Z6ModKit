# Independent host AVC with padded input planes

<a id="nikon-codec-question"></a>
## Question and prediction

Can a separate host diagnostic preserve every changing 8-bit 4:2:0 source
crop in matching AVC and MOV geometry, including the geometry where the
stock guest produced a misleading sample entry? A pass requires all decoded
Y, Cb and Cr bytes (including edges) to match the corresponding independent
source reference, not merely playback, an IDR or a sample count. A fixed FHD
SPS under a UHD sample entry must still fail. This does not replace the
[pinned I_PCM / all-skip model](avc-skip-model.md#skip-bench).

<a id="nikon-codec-host"></a>
## Host-only result: PASS

On arm64 macOS, with local FFmpeg 6.0 (arm64, libx264) and ffprobe
4.4-tessus (x86_64), feed 25 synthetic source tuples per geometry. The source rectangle is 8 pixels wider and 12
rows taller than the output. Crop at `(4,6)` in source pixels; each plane has
row pitch greater than active width and poison in margins and padding. The
independent tight reference has distinct per-plane edges and changing interior
marks; no firmware or guest model runs. Compare every cropped and decoded
frame's packed planar SHA-256 with that reference, packet DTS/PTS and duration
against the exact CFR, and MOV `avc1`, `avcC` SPS and FFprobe dimensions and
SAR/DAR. QP 0, ultrafast, four encoder threads, GOP 12, no scene cuts or B
pictures. Every geometry yielded three key packets and 25 distinct correct
pictures, including all 22 non-key pictures. Full proxy is the photo-size
comparison in the [Open Gate card](nikon-documented-behavior.md#nikon-geometry),
not a supported sensor mode.

| Visible | Input layout | SPS coded | SAR / DAR | CFR | Exact decoded | Feed + encode fps | Through verify fps |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: |
| 1920×1080 | NV12 | 1920×1088 | 1:1 / 16:9 | 30000/1001 | 25/25 | 107.81 | 41.28 |
| 3840×2160 | planar | 3840×2160 | 1:1 / 16:9 | 25 | 25/25 | 36.10 | 14.05 |
| 1920×1280 | planar | 1920×1280 | 1:1 / 3:2 | 25 | 25/25 | 111.78 | 43.24 |
| 3008×2000 | NV12 | 3008×2000 | 1:1 / 188:125 | 25 | 25/25 | 41.39 | 17.57 |
| 6048×4024 | NV12 | 6048×4032 | 1:1 / 756:503 | 25 | 25/25 | 10.34 | 4.35 |

Throughput is one short local measurement with highly compressible fixtures.
Feed + encode includes fixture generation, packing, source hash checks, pipe
writes and FFmpeg finalization. Through verify adds the internal complete
packet/decode verification and excludes the independent second verifier pass.
Neither column is a camera timing claim or a guarantee for arbitrary content.
Additional unit controls: non-square SAR, odd and out-of-bounds crop, short
pitch and plane, wrong layout/count, premature EOF, extra frame, interruption,
retry, no overwrite and wrong expected second picture. Interruption and invalid
inputs leave no published file.

<a id="nikon-codec-uhd"></a>
## Existing guest UHD8 rejection: C1.70 PASS; C1.62 PASS

These runs only **read** prior guest files; PASS means the negative was
rejected, not that the guest correctly encoded UHD. The MOV's visual sample
entry is 3840×2160 and its actual SPS visible raster is 1920×1080 on both
builds. See [prior cold result](nikon-documented-behavior.md#nikon-cold) for
stock run provenance and original independent decoder evidence.

| Existing clip | MOV SHA-256 | Geometry |
| --- | --- | --- |
| C1.70 low HPD | `8134c446b2c3d0ea226f488621ba9c0a3a46079637ea00960931e44201f2590a` | FAIL |
| C1.62 regression | `1f57b6e136043b7fa847ded3bd63e23a203bf25f643569bf9c914c8c5d48b3dd` | FAIL |

## Reproduction and plane-dump interface

```sh
python3 -m unittest discover -s tests -p test_nikon_codec.py
mkdir -p work/codec14
python3 scripts/check_nikon_codec.py --scratch work/codec14 \
  --uhd-162 work/integration/u8reg/replay/record/DSC_0001.MOV \
  --uhd-170 work/integration/u8low/replay/record/DSC_0001.MOV
python3 scripts/nikon_codec.py manifest.json diagnostic.mov
```

The manifest supplies `geometry` (`source_width`, `source_height`,
`crop: [left, top, width, height]`, `layout: "nv12"` or `"yuv420p"`,
`pitches` in bytes), `frame_count`, optional rational-string `fps` and `sar`,
and `frames` (ordered arrays of local plane paths in Y/UV or Y/U/V order,
relative to the manifest directory). Each plane starts at its first source
row and has at least pitch × source plane height bytes. The same contract is
available as `Geometry` + `encode_movie` in [the host tool](../../scripts/nikon_codec.py),
with a streaming iterable of buffer tuples instead of paths. One geometry
and rational CFR per file; no inferred pitch, geometry or source timestamps.

Host-fixture hypothesis supported. The existing model's matching-UHD
hypothesis remains refuted by the two **emulated** files (`static` comparison
of their atoms and SPS). The host-only fixture is not a firmware run.
No physical DMA, fresh cold-start source, native P encoding, audio,
10-bit, color transfer, log mode, HDMI or Open Gate sensor claim.
The [separate FHD W1 replay](nikon-fidelity.md#nikon-lineage) checks observed
writes, not an uninterrupted input cadence. Next: acquire original UHD Y/C with
verified pitch/aperture and ordinal lineage; do not infer fresh pixels from
compressibility or from a new container. An incomplete capture should stay
blocked, rather than substitute the synthetic fixture for cold source pixels.

<details>
<summary>Evidence graph · existing guest negatives and separate host witness</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-codec",
  "label":"Independent padded-source AVC and strict guest UHD8 mismatch control",
  "anchor":"nikon-codec-question",
  "runs":{
    "C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},
    "C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}
  },
  "scripts":["scripts/nikon_codec.py","scripts/check_nikon_codec.py","scripts/analyze_video_path.py","scripts/verify_movie_file.py"],
  "conditions":"Per-build statuses are rejection controls on pre-existing pinned guest UHD8 files. The host positive is a separate synthetic test with no firmware run.",
  "limits":"8-bit 4:2:0 host crop and exact CFR only. No native codec substitution, fresh cold source, physical sensor readout, timing, HDMI or log mode proof.",
  "nodes":[
    {"id":"condition.nikon-codec-separate","label":"Lossless libx264 runs independently on synthetic padded buffers. Existing UHD8 guests are read only."},
    {"id":"claim.nikon-codec-guest-geometry","label":"The selected UHD8 guest media on both builds have a 3840x2160 avc1 entry and a 1920x1080 SPS and are rejected by the geometry check.","anchor":"nikon-codec-uhd","evidence":["static"],"hypothesis":"supported"},
    {"id":"question.nikon-codec-cold-planes","label":"Can an ordered set of contemporaneous cold pre-AVC Y/C inputs be captured with verified pitch, crop and generation provenance?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.nikon-codec","depends_on","exp.avc-skip-model"],
    ["claim.nikon-codec-guest-geometry","depends_on","claim.nikon-uhd-mismatch"],
    ["claim.nikon-codec-guest-geometry","limited_by","condition.nikon-codec-separate"]
  ]
}
```

</details>
