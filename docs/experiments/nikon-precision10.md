<a id="nikon-precision10"></a>
# From pre-clamp MIPU samples to exact 10-bit AVC on the host

**C1.70 PASS; C1.62 decisive verification PASS** for the separate
software prototype with build-bound FE55 RAW12 and register snapshots.
The host runs no Nikon code or guest. **Native W8 packing, continuous
source ownership and internal 10-bit recording remain unverified.**

## Prediction and method

A 10-bit container or SPS does not restore the bits lost at `clamp8`.
Compare two full synthetic color charts whose input differs **only**
by RAW12 bit 0. Require sample positions in **each** output plane
where the ordinary 8-bit develop and box result agree, the upper eight
bits of the 10-bit result agree, and either of the two lower bits changes.
Use all positions, not a chosen good pixel. Also exercise a gray ramp.
The three synthetic frames must be distinct and exact after decode. In
an explicit negative, shift the 8-bit box samples left by two and encode
as 10-bit: its SPS must still say 10-bit and decode exactly, but the
lower bits remain zero and the result differs from the pre-clamp output.

The [pinned MIPU model](nikon-intermediate.md#sources-and-scope) at
`663416a2eebf9ea67c6e4fd3bfe5e05606525975` unpacks RAW12 and applies
its own CFA gains, matrix, RGB tone and Y-to-Y/C gains unchanged. A
single callback captures Y/Cb/Cr **before** its `clamp8` stores, not
before all rounding in the upstream model. Define a diagnostic full
range mapping, round half up and clip to 0–1023:

```text
Y10 = 1023 * Y
Cb10 = 512 + 1023 * Cb
Cr10 = 512 + 1023 * Cr
```

The added callback produces a separate 16-bit intermediate while the
original byte callbacks still run. A software IIP **box** stage maps
2014×1130 to 1920×1080 with integer sums and one rounding per output
sample. It uses the simple model's horizontal bins, `floor(x*dw/sw)`;
vertical coverage is `[floor(dy*sh/dh), floor((dy+1)*sh/dh))`.
Each chroma plane has half dimensions at both boundaries. This does
not implement the recorded multistage W3→0x2D→W1 route or infer its
physical layout. The [#77 tap](nikon-raw-precision.md) and an independent
NumPy quantizer/box predict every output. The reference tap forms
8-bit *floating* code values before `clamp8`, introducing a small
float32 rounding difference from the earlier callback. Only ties in
±0.0001 of a 10-bit half-code are allowed before the box. Both FE55
frames match the central predictor exactly; the ramp and first chart
have 128 and 70 Cb samples respectively in the tie intervals, and the
modified chart matches centrally. Neither byte baseline changes.

The FE55 archives are the original [#96](nikon-live-color.md) cold N-Log
source snapshots, `develop-55.bin` and their sibling run logs; the
analyzer hashes the embedded master, binds the whole RAW12/register/Y/C
fixture to the matching log job and verifies all six N-Log RGB windows.
The preserved tight 8-bit W8 output (3,413,730 bytes) agrees byte for
byte with the instrumented producer on each build. The new 10-bit FE55
frames are **host-derived from archived inputs**, never observed guest
10-bit planes. Both master modules use base `0x10020000`; this host
experiment adds no new program addresses or file offsets.

## Observed

On both builds the three synthetic FHD frames and Annex B are byte
identical. Independent SPS parsing reports profile_idc **244**,
chroma_format_idc **1** and **10:10** sample bits. FFprobe reports native
`yuv420p10le` at 1920×1080. `libx264` QP 0, all-intra, one encoder thread;
no automatic format conversion during encoding or decode. All
**6,220,800 Y + 1,555,200 Cb + 1,555,200 Cr** decoded samples in the
three-frame group equal their corresponding source integers. The
separate FE55 frame for each build also decodes exactly.

| Plane | Distinct ramp / chart codes | RAW bit-0 contrast: bit 0 changes | RAW bit-0 contrast: bit 1 changes |
| --- | ---: | ---: | ---: |
| Y | 696 / 578 | 177,564 | 84,314 |
| Cb | 32 / 649 | 51,433 | 15,958 |
| Cr | 46 / 303 | 28,597 | 10,120 |

Only positions with equal 8-bit box output and equal upper eight
10-bit codes enter the contrast columns. The columns count each bit
independently, so a change in both contributes to both; neither column
claims no cross-plane change. The chart has nonzero counts in all four
low-two-bit residues in all three planes. Byte promotion also produces
10:10 SPS and exact decode to *its own* samples, confirming that the
SPS on its own cannot prove precision. Tests reject a single lost bit
0 or 1 in each of Y/Cb/Cr, swapped chroma, illegal high container bits
and wrong byte count. The C ABI rejects altered geometry without
populating the caller's output.

| Build | Original FE55 fixture SHA-256 | Prototype FE55 frame SHA-256 |
| --- | --- | --- |
| C1.70 | `da0a449e0e72ebb0f6417a1c934c3e821fcaa4ba2ff7281e4d03b3f24fab3c9e` | `f473f98ecbf353e6d9ca35f43e784c3d563565eea047eb751d25fec3f37d5283` |
| C1.62 | `20b914c41e453a30a5c7c078be16f4f928efb268922991a2ce3099a060bbc438` | `c3a37b4e5cb1e265ea216ba800832312ec44fe9b6465d60147eaa5d877599d68` |

## C ABI and the guest writer boundary

The generated private translation unit pins all source inputs and
renames the model's five external symbols. It includes the
[C adapter](../../scripts/nikon_precision10.c). The two objects linked
side-by-side on arm64 without overriding the original MIPU developer.
The new callable interface has no file, guest-memory or codec access:

```c
int develop10_checked(const void *regs, const void *raw, void *out);
void develop10(const void *regs, const void *raw, void *out);
```

Pass `0x6000` little-endian register bytes and a full `3040*1138` byte
RAW12 raster. Input geometry is the build-checked FHD wide job: crop
origin 4,4; developed width 2014, height 1130, input pitch 3040 and
programmed output pitch 3024. `out` needs exactly 6,220,800 bytes:
Y 1920×1080 then Cb 960×540 then Cr 960×540, 16-bit little-endian,
upper six bits zero. The checked interface returns zero or a positive
`errno` code; the `void` wrapper sets `errno`. The output is not
populated on a checked failure. No lock or global mutable frame is
required by this standalone function; a caller must still bind the
correct contemporaneous registers and RAW before calling it.

[#95's actual path](../../patches/nikon-native-avc.patch) reads an 8-bit
NV12 pair and forwards 3,110,400 bytes to FFmpeg on the sync. Feeding
these larger planes through that interface would truncate or translate
the input. At the #99 baseline the [verifier](../../scripts/check_nikon_native_avc.py)
also required the exact 8-bit `avcC`, and its geometry helper rejected
nonzero depth-minus-eight fields. A separate model backend can pass
these samples as `yuv420p10le`; to test the guest MOV, it must preserve
the actual 10-bit SPS/PPS into `avcC`, budget the measured AU sizes,
verify framing and emitted versus FAT-published samples, and decode
without converting to 8-bit. An 8-bit stock DI remains an observation,
not the source of the new payload. That full writer test, timing, PCM,
real-time performance, sensor fidelity and hardware are outside this
prototype. This card supplies an input and a discriminator, not a
new REC route, 10-bit firmware switch, or native lease.

**Follow-up:** [live diagnostic guest MOV](nikon-depthwriter.md)
tests this boundary with an explicit 10-bit path. The default 8-bit
checks remain strict. This does not change the scope of the host run.

## Reproduce locally

Baseline `2e71a16`; arm64 Darwin, Apple clang 21.0.0, Python 3.9.6,
NumPy 2.0.2, FFmpeg 6.0 with libx264 `yuv420p10le` support. The
existing dependency environment and read-only input fixtures suffice.
No external source fetch, new QEMU execution, or hardware connection.

```sh
"$py" scripts/check_nikon_precision10.py audit "$model" "$reference/live170nlog" \
  --build C1.70 --output-dir "$private_frames"
"$py" scripts/check_nikon_precision10.py audit "$model" "$reference/live162nlog" --build C1.62
"$py" -m unittest discover -s tests -p test_nikon_precision10.py

"$py" scripts/check_nikon_precision10.py emit-c "$model" "$scratch/develop10.c"
cc -std=c11 -O2 -fPIC -I "$model" -I scripts -c "$scratch/develop10.c" -o "$scratch/develop10.o"
# Link the object into the separate model backend with -lm.
```

`$model` is the directory with pinned `mipu_model.c` and headers;
`$reference` is the original #96 capture root. `emit-c` writes a local
translation unit incorporating the upstream GPL source with its notice;
it is not a file to add to Git. `--output-dir` emits only the three
verified synthetic frames and their SHA256SUMS:

| File | SHA-256 |
| --- | --- |
| `frame-0.yuv` | `36dbe7105fc495e291f0d985908c9826dd7dc6cf665b792671adf16c8d4ccb54` |
| `frame-1.yuv` | `f94d111b421e0b8c59e63971747aef16723ca68b8e97dd7602e6a3725bccec4a` |
| `frame-2.yuv` | `8d6db7d233cdfd96e703249240aee75bc75d72e2aaaaeb14c17be7ac09177e2e` |

The three-frame Annex B SHA-256 is
`31107c9d8d7ff3fc228593845d749391209dbc30c74d2204cd929f6c8fd03ca3`
in the tested host stack. Encoder version changes may alter the
bitstream without changing a decoded integer.

<details>
<summary>Evidence graph · host 10-bit producer and consumer</summary>

<!-- research-graph -->
```json
{
  "id": "exp.nikon-precision10",
  "label": "Host pre-clamp MIPU, software IIP and exact 10-bit AVC",
  "anchor": "nikon-precision10",
  "runs": {
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"},
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"}
  },
  "scripts": ["scripts/check_nikon_precision10.py", "scripts/check_nikon_raw_precision.py", "scripts/check_avc_sample_depth.py"],
  "conditions": "Pinned pre-clamp host model and separate integer box downsample; build-bound #96 FE55 bytes plus three synthetic full-size inputs; lossless FFmpeg/libx264.",
  "limits": "Not the stock IIP evaluation chain, captured 10-bit guest output, native Y/C packing, continuous REC, timing or hardware.",
  "nodes": [
    {"id": "claim.nikon-precision10-raw-low", "label": "A RAW bit-0-only contrast changes each low bit of each 10-bit component at positions where the upper eight code bits and the ordinary 8-bit box output agree.", "evidence": ["emulated"], "hypothesis": "supported"},
    {"id": "claim.nikon-precision10-roundtrip", "label": "The synthetic FHD 10-bit sequence and each host-derived FE55 frame decode exactly per sample with independently verified 10:10 SPS.", "evidence": ["emulated"], "hypothesis": "supported"},
    {"id": "claim.nikon-precision10-sps-alone", "label": "10:10 SPS and exact decode establish that an input's low bits survived upstream developer byte storage.", "evidence": ["emulated"], "hypothesis": "refuted"},
    {"id": "question.nikon-precision10-guest", "label": "Can a separate model backend bind current RAW and registers to 10-bit input and preserve that payload in the guest-published MOV?", "evidence": ["unverified"], "hypothesis": "open"}
  ],
  "edges": [
    ["exp.nikon-precision10", "depends_on", "exp.nikon-raw-precision"],
    ["exp.nikon-precision10", "depends_on", "exp.nikon-w8-codebook"],
    ["exp.nikon-precision10", "depends_on", "exp.nikon-live-color"],
    ["exp.nikon-precision10", "depends_on", "exp.avc-sample-depth"],
    ["claim.nikon-precision10-roundtrip", "depends_on", "claim.nikon-precision10-raw-low"],
    ["question.nikon-precision10-guest", "depends_on", "claim.nikon-precision10-roundtrip"],
    ["question.nikon-precision10-guest", "depends_on", "exp.nikon-native-avc"]
  ]
}
```
</details>
