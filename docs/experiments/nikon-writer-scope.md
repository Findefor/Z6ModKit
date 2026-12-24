<a id="nikon-writer-scope"></a>
# Which color and AVC headers reach the movie writer?

**C1.70 and C1.62: PASS for the bounded tests.** A color label in a
closed file does not establish a pixel transform. A valid input SPS
does not guarantee a valid output SPS on the tested replacement branch.
Neither finding establishes internal N-Log admission.

## Question and controls

Does the writer always carry the supplied parameter sets, and does the
container obtain its color description from them? Hold the input fixed,
change only the two writer settings, then compare the stored byte counts
with the actual bytes copied. Separately change the FS mode with no
encoder input. If the sources are independent, the container can supply
a color description even when the SPS carries none.

The [earlier selector trace](../RESEARCH.md#avc-configuration-sps-templates-and-derived-video-state)
identified three embedded pairs on C1.70. It did not execute the enclosing
copy, compare the lengths passed forward, or establish that a normal
recording uses this branch. This experiment extends that result.

## Inputs and method

Nikon Z6 II [stock masters and extraction provenance](mipu-avc-frame-identity.md#inputs-and-method),
SHA-256 checked against the graph record below. Runtime addresses in
C1.70 / C1.62 order; ARM Thumb, base `0x10020000`. Subtract the base
for code and embedded data offsets, not for RAM. Analysis revision
`6b50c4b1547b39c6dbf40e60d5d986e92f4178fd`. macOS arm64, Python 3.9.6,
Unicorn 2.1.4, Capstone 5.0.7, FFmpeg and ffprobe 6.0. The sandbox
interrupted Unicorn at memory mapping (SIGILL); the local offline
rerun outside it completed. No device or network access.

Use the closed `replay/record/DSC_0001.MOV` from the [Off control](nikon-active.md#discriminating-arms),
[base, edge and run](nikon-fence.md#timing-intervention-and-negative-recording-result)
and [short depth experiment](nikon-depthwriter.md#measured). These are
separate modeled captures, not live samples from a camera. Off has no
held color; the three timing arms have diagnostic color hold. Depth uses
a separate 10-bit developer and scaler. The guest admits Off in all cases;
host libx264 supplies the diagnostic AVC. No host remux.

| Fixture | C1.70 MOV SHA-256 | C1.62 MOV SHA-256 |
| --- | --- | --- |
| Off | `76809cd6f8d7da9a96edc7e69a6ad61efe6127cfaf40381f9a032d75346fb079` | `3d68f315c449fde98681fe013a3544a16ce7c28f5f2f00565453baac8fa14344` |
| Base | `3764a21ade7d2f67628a69da748b75a915d8dbbfca9d594490336b265cb38f41` | `24708e1be3dd0ea5dc5db7556ba9ee1e6d29ba44e2c6ec369a119883375bc767` |
| Edge | `60d69cb369e9bd43786d7c040d204717456f8af902dff47410e2807780cc72ab` | `af4151e31484e4e1aec16e5c301637dcfccb0629483597ee966b5ec16c362236` |
| Run | `aeeb7a24bc6a451442054473ce34529166c1dee685868da1ee787d5ef6571960` | `dacba3c5a6e7adb98e472d998105c56c35d8db914f55447e7ea4611a901331a6` |
| Depth | `dd1595c1e90eb1cae75955063f1b9a72455d94bb5f75281f9ee1979c2cf43a7f` | `c718fe4252267031ac090c46e24fb71fdd595ad4cd5336d814f145006fff79e6` |

## Closed files

**Static readback of emulated media.** From the repository root, set
`movie` to each hashed file and `depth` to 10 only for Depth, otherwise 8.

```sh
shasum -a 256 "$movie"
PYTHONPATH=scripts .venv/bin/python - "$movie" "$depth" <<'PY'
from pathlib import Path
import sys
from check_nikon_native_avc import tracks, sample_tables, video_tables, mov
path = Path(sys.argv[1])
data = path.read_bytes()
packets, pcm = tracks(path, True)
marks, sps, pps, timing = sample_tables(data, packets, pcm, depth=int(sys.argv[2]))
tables, _ = video_tables(data)
entry = mov._child(data, mov.one(tables, 'stsd'), 'avc1', skip=8)
for box in mov.boxes(data, entry.body + 78, entry.end):
    print(box.kind, data[box.body:box.end].hex())
udta = mov._child(data, mov.one(mov.boxes(data), 'moov'), 'udta')
print([b.kind for b in mov.boxes(data, udta.body, udta.end)], udta.end - udta.body)
sizes = [int(p['size']) for p in packets]
print(len(data), len(packets), sum(sizes), max(sizes), pcm, marks, timing)
PY
ffmpeg -loglevel info -i "$movie" -map 0:v:0 -c copy \
  -bsf:v trace_headers -frames:v 1 -f null -
```

All ten: FHD, 30000/1001, 60 coded samples, 96,096 stereo PCM frames
at 48 kHz. `stsc/stco/stsz` agree with unedited packet positions, and
video plus audio spans cover `mdat` exactly. Every sample contains an
AUD and IDR (types 9,5) with exact length boundaries. Only 1,16,31,46
are marked sync. The first picture is hidden by the edit; only 20/60
have explicit composition offsets. This is not a continuous-generation
or scene-sync test.

The only `avc1` children are `colr` and `avcC`. The former is always
`nclc` with primaries, transfer and matrix **1/1/1**, no range byte.
The latter matches the exact diagnostic parameter sets. SPS profile
244, chroma 1, luma/chroma depth 8/8 or 10/10; VUI present but
`video_signal_type_present_flag=0`. Thus the BT.709 triplet has a
container source, not a corresponding explicit SPS color description.
The same tag on Off and held-color media cannot distinguish those
pixels. `udta` contains one `NCDT` box, not a second video track.
No inference about all private tags from its presence.

| Fixture | File bytes | Video bytes | Largest sample | `udta` payload bytes |
| --- | ---: | ---: | ---: | ---: |
| Off | 1,626,427 / 5,040,556 | 1,147,827 / 4,520,996 | 195,631 / 432,039 | 91,507 / 131,848 |
| Base | 2,545,293 / 4,031,331 | 2,066,693 / 3,524,059 | 265,986 / 399,759 | 90,504 / 117,471 |
| Edge | 1,339,717 / 3,051,348 | 861,117 / 2,544,076 | 173,935 / 399,759 | 90,504 / 117,471 |
| Run | 2,552,665 / 3,332,230 | 2,074,065 / 2,824,958 | 437,915 / 399,759 | 90,504 / 117,471 |
| Depth | 631,457 / 775,724 | 152,857 / 256,164 | 2,726 / 4,457 | 91,507 / 131,848 |

These sizes depend on diagnostic input and encoding. They do not measure
the camera's bitrate, required write speed or maximum buffer occupancy.

## Original code: separate header paths

**Static and emulated.** Execute the following fragments on the same
master in Unicorn; each entry starts with a fresh stack pointer and
explicit inputs. The local harness uses the [SPS parser](../../scripts/analyze_video_path.py)
and the readback above. It is not a guest boot. The only skipped call
is the cache operation at `1034BE1C / 1034AEF8` in the FS copies
(return to LR, no cache model). The writer's ARM copy itself runs.

| Fragment | C1.70 | C1.62 |
| --- | --- | --- |
| Parameter extraction | `104A7C60` | `104A6D90` |
| Writer RAM record G | `C1F59978` | `C1F56EF8` |
| Selector call | `104A7D02` | `104A6E32` |
| Copy pointers and sizes to request, stop before next instruction | `104A7E9A..104A7EB0` | `104A6FCA..104A6FE0` |
| FS mode to color copy, stop before result branch | `104E1B1E..104E1B6A` | `104DE22E..104DE27A` |
| Color storage helper | `10523758` | `1051FDFC` |
| Sample-entry builder, context byte 0 | `105238E2` | `1051FF86` |

1. Map the master, two pages at the page containing G and zeroed
   `90000000..9000FFFF`. Use SP `90002000`, packet P `90003000`,
   destination D `90004000`, context C `90005000`, output O
   `90006000`. For complete calls use LR `90000001`, stop at
   `90000000`. At P+800 and P+900 write a four-byte start code
   followed by the Off or Depth SPS and PPS. At P+3D4 supply eight
   little-endian words: the first address, length including prefix,
   0, 0, second address, length including prefix, 0, 0. Offsets are
   hexadecimal. Call extraction with R0=P.
2. Reset D to zero and G to `[D, capacity, 0, D+0x200, 1024, 0]`
   per trial. Set bytes `G−0xB0+0x66/+0x67` to (0,7), (1,6),
   (1,7), (1,8), (1,9), (1,10). Use capacity 1024. Inspect G and both destination spans independently.
3. For each success start the request fragment with R6=G. Compare
   four words at SP+3F8 with G offsets 0,8,C,14. Supply those exact
   values to the sample-entry builder as R1,R2,R3,[SP], with R0=C,
   [SP+4]=P+400, [C+1F0]=O and four zero words at C+4A0.
   Read the resulting `avcC` in O, including its length fields and
   both bodies. This reconnects the observed request fields directly;
   it does not execute the intervening queue or FS dispatch.
4. Separately use R8=C, R4=P, SL=0, [C]=C+1000, [P+2C]=C,
   [C+4A0..4AC]=[O,0,O+100,0]. Change only the word at C+1000+3DC
   between 0 and 1. Run the FS fragment and inspect return status,
   both lengths and the stored bytes. The field's upstream source is
   not supplied by an actual REC here.

**Result on both builds.** Extraction strips four bytes and checks the
supplied lengths against G+4 and G+10 before replacement. The 0/7,
1/6 and 1/10 controls return 1, preserving the input pair and exact
`avcC`. For 1/7, 1/8 and 1/9 the selected templates are High profile
100, 8-bit 4:2:0, full range, VUI 1/1/1. Their complete SPS lengths
are 24, 25 and 24, timing pairs (1001,60000), (1,50), (1001,48000);
each PPS is four bytes. The copies use these new lengths, but the
record and request keep the **original** lengths:

| Input | Actual copy, SPS/PPS | Request and constructed `avcC`, SPS/PPS |
| --- | --- | --- |
| Off | 24/4, 25/4, 24/4 | 20/5 in all three |
| Depth | 24/4, 25/4, 24/4 | 21/5 in all three |

The bounded parser rejects every shortened SPS as truncated. The fifth
PPS byte is the initialized zero after the copy, not part of the template.
No tested closed file shows this substitution. Do not equate this branch with an active N-Log mode.

The FS fragment returns 0 for both modes. Mode 0 copies
`6e636c63000100010001` (`nclc`); mode 1 copies
`6e636c7800010001000180` (`nclx`, full-range bit set). Both have
the same 1/1/1 triplet and zero second length. The helper limits
the two non-null spans to 64 and 16 bytes. The closed files match
the first constant; byte equality does not prove which caller ran.

## Recording and storage boundary

The [group trace](avc-stop-pending.md#avc-output-lane0) and
[file replay](avc-stop-pending.md#movie-file-backend) are earlier
separate controls. A modeled codec callback groups 15 results under
`0x420C0003`. Output has two lanes of 20 × `0x3F0` bytes; writer
has three of 20 × `0x3F8`. These are queue records, not frame
surfaces. The writer repacks NAL lengths in place and passes a handle,
parameter-set pair, count and 24-byte sample descriptors to FS.
A null container can refuse the first sample after enqueue.
Credit can return before the first write. The successful modeled
backend drains media, patches `mdat`, switches extent and finalizes
the prefix. Omitting SWITCH can leave a zero status and invalid file.
The [metadata path](avc-stop-pending.md#movie-jpeg-consumer) separately
passes a span for `udta` on FS bit `0x20`.

**Open:** trace the actual REC-to-writer settings and FS mode in one
guest, including both lengths at FS dispatch. A profile change would
need a measured encoder/pixel path and consistent metadata, not just
a tag. The first missing storage transition beyond modeled FAT is
submission to a real media driver and observed completion. No SD,
XQD or CFexpress bandwidth, sustained rate, physical memory budget,
power-loss behavior or hardware recording is established here.

<details>
<summary>Evidence graph · Writer parameter sets and container color</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-writer-scope",
  "label":"Writer header replacement, FS color constants and closed diagnostic MOVs",
  "anchor":"nikon-writer-scope",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/analyze_video_path.py","scripts/check_nikon_native_avc.py","scripts/w8_recorded_mov.py","scripts/check_nikon_active.py","scripts/check_nikon_fence.py","scripts/check_nikon_depthwriter.py"],
  "conditions":"Five closed diagnostic MOVs per build. Isolated original Thumb fragments with synthetic writer flags, capacities and FS mode; cache operation skipped.",
  "limits":"Direct request-to-builder handoff, not a joined REC or a card driver run. No physical allocation, pixel accuracy or throughput claim.",
  "nodes":[
    {"id":"object.nikon-writer-headers","label":"Writer parameter-set extraction","space":"runtime-code","addresses":{"C1.70":"0x104A7C60","C1.62":"0x104A6D90"}},
    {"id":"object.nikon-writer-color","label":"FS mode branch before color copy","space":"runtime-code","addresses":{"C1.70":"0x104E1B1E","C1.62":"0x104DE22E"}},
    {"id":"condition.nikon-writer-fragments","label":"Synthetic settings and declared capacities, separate caller fragments, no observed live branch selection."},
    {"id":"claim.nikon-writer-lengths","label":"With settings 1 and 7–9 the writer copies 24 or 25 SPS bytes and four PPS bytes but forwards the original 20/5 or 21/5 lengths. The isolated builder emits a truncated SPS.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-writer-color","label":"FS modes 0 and 1 copy nclc and nclx constants with the same 1/1/1 triplet independently of SPS input in the tested fragment.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-writer-label","label":"The color tag distinguishes Off from the held-color controls in these files.","evidence":["static"],"hypothesis":"refuted"},
    {"id":"question.nikon-writer-mode","label":"Which settings, capacities and FS mode actually reach the writer on a single REC path?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["question.nikon-writer-mode","depends_on","claim.nikon-route-commands"],
    ["question.nikon-writer-mode","depends_on","claim.nikon-command-order-pts-alias"],
    ["claim.nikon-writer-lengths","depends_on","object.nikon-writer-headers"],
    ["claim.nikon-writer-lengths","limited_by","condition.nikon-writer-fragments"],
    ["claim.nikon-writer-color","depends_on","object.nikon-writer-color"],
    ["claim.nikon-writer-color","limited_by","condition.nikon-writer-fragments"],
    ["claim.nikon-writer-label","depends_on","claim.nikon-active-color"],
    ["claim.nikon-writer-label","depends_on","claim.nikon-depthwriter-current"],
    ["question.nikon-writer-mode","depends_on","claim.nikon-writer-lengths"],
    ["question.nikon-writer-mode","depends_on","claim.nikon-writer-color"],
    ["question.nikon-writer-mode","depends_on","claim.avc-output-writer"],
    ["question.nikon-writer-mode","depends_on","claim.movie-file-saved"]
  ]
}
```
</details>
