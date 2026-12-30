# Stage 46 · What the original MOV signals

<a id="avc46-tags"></a>
**Question.** Does the menu choice label the video as N-Log? A
discriminator must change with On vs Off, not merely with recording
length, time, exposure or build. **Run PASS** on C1.70 then C1.62.
**Refuted** for the signaling fields below. The third clip is a return
control. The matched first takes below test the same question at
clip 1 in separate cold boots.

<a id="avc46-file"></a>
## File and writer

Use the [six stage 45 files](nikon-menu45.md#menu45-files), one
On → On → Off recording boot per build. No HDMI, volatile guest,
mode 10, basic software AVC, no remux. Use the already checked FAT,
PX and producer ledger, not the separate diagnostic encoder. The
[checker](../../scripts/check_nikon_avc46_tags.py) verifies the master,
boot log seal, original MOV hash against both ledger and fixture,
each VCL digest, IDR input bytes, recording interval and reference
mapping. It does not rerun the producer or authenticate a substituted
ledger. Run with assertions enabled, Python 3.9.6, FFmpeg and ffprobe
6.0, once per build:

```sh
python3 -B scripts/check_nikon_avc46_tags.py "$triple" "$master" --boot "$log_sha256"
python3 -B -m unittest discover -s tests -p test_nikon_avc46_tags.py
```

All six `avc1` entries have just `colr` and `avcC`. The latter
is exactly `01640028ffe1000c67640028acca80780227e54001000468ce3c80`:
version 1, High 100, compatibility 0, level 40, four-byte NAL lengths.
One 12-byte SPS and one four-byte PPS, both ID 0, PPS references
SPS 0, CAVLC, one slice group. The SPS gives 8/8-bit 4:2:0,
1920×1088, bottom crop four chroma units to 1080. **VUI absent**:
no video signal type, range flag, color description or timing.
These are the basic IDR/skip files, not the [separate per-input
diagnostic](nikon-session.md) with an IDR for each picture and
profile 244. The [writer-scope diagnostic](nikon-writer-scope.md)
had VUI without a video signal type; do not transfer that finding
to the basic SPS.
The [model configuration](../../scripts/w8_recorded_mov.py) supplies
these parameter sets and I_PCM/skip slices. The [writer controls](nikon-writer-scope.md)
show extraction and construction separately, not the live selector.
No exact model SPS occurs in either master.

The `colr` payload is `6e636c63000100010001`: **nclc 1/1/1**
(primaries, transfer, matrix: BT.709), no range byte. Not nclx.
The two stock FS mode controls copy nclc or nclx with the same
triplet; the latter includes 0x80 (full). Each constant occurs
once per verified master. Runtime addresses, Thumb/data base
0x10020000; subtract base for file offsets:

| Build | Parameter extraction | FS branch | nclc | nclx | NCDT composer |
| --- | --- | --- | --- | --- | --- |
| C1.70 | 104A7C60 | 104E1B1E | 1091D488 | 1091D492 | 104B236E |
| C1.62 | 104A6D90 | 104DE22E | 1091A908 | 1091A912 | 104AEB72 |

The matches support a container source, not a live trace of the
FS mode word. The [Nikon composer control](avc-stop-pending.md#movie-jpeg-consumer)
assigns the private metadata and view boxes to the writer, not the
AVC model. Each `udta/NCDT` has NCHD, NCTG, NCTH, NCVW, NCM1,
NCM2 and NCDB. NCM2 and NCDB are empty here. View sizes vary;
they are not color flags. NCTG is 3150 bytes, 66 typed fields.
Compare the complete raw values, type and count by key. Only
0x13 changes within either build: two 32-bit words, coded count
and zero. Between builds 0x03 also changes (version string).
0x16 and 0x17 store 30000/1001, 0x22/23 give 1920/1080,
0x32/33/34 give 2/16/48000, 0x02000023 contains STANDARD
in both profiles. No change in the other private fields, including
the date strings. This does not decode all their semantics.

### Matched first takes

The stage 46 guest tests use the same menu sequence except the
29.8 s selection (Up vs Right), OK at 30.4 s and REC at 35/38 s.
These are matched button times, not identical internal event times.
For each build, the main stage 46 check called `first_take` on both
original FAT files, with separate boot seals, confirmed panels, PX
reads, VCL and independent decode. Compare the resulting records
without a second decode: `compare([report["on"], report["off"]])`
from the tag checker. On each build the first On metadata also
matches that build’s stage 45 first On metadata.

| Build | On and Off, coded / shown | CTTS each | PCM Δ each | NCTG differences |
| --- | ---: | ---: | ---: | --- |
| C1.70 | 63/62 | 21 | −24/5 | None |
| C1.62 | 60/59 | 20 | 0 | None |

Both pairs retain identical `avcC`, `colr` and all 66 typed NCTG
values, including 0x13. ffprobe reports the same BT.709 triplet and
no range field. The first-take check binds AVC inputs, not RAW
ownership. In particular C1.70 Off sample 16 has all three planes
zero; that observation is not a measured Off transfer curve.

The private previews do differ in size. Payload bytes, On → Off:

| Build | NCTH | NCVW | NCM1 |
| --- | ---: | ---: | ---: |
| C1.70 | 7480 → 5440 | 89455 → 67205 | 21326 → 14350 |
| C1.62 | 7245 → 7833 | 86520 → 97950 | 20188 → 23817 |

These sizes even move in opposite directions between builds.
The comparison covers typed NCTG fields and the stated signaling,
not a semantic decode of every private byte or preview image.
It rules out a varying label there, not a way to infer the profile
from image content or an untested private payload.

<a id="avc46-pixels"></a>
## What was decoded

Compare the retained active NV12 bytes with native I_PCM reconstruction
and FFmpeg planar output without LUT, resize or RGB conversion.
Y is 2,073,600 bytes; deinterleave even C bytes to Cb and odd to Cr,
518,400 each. All 21 IDRs have distinct Cb and Cr planes and match
byte for byte. Every coded and shown frame matches its reference.
Sample 1 is hidden by the edit in each file, but feeds samples 2–15.
Count its source once when verified, not fourteen times. Tests reject
a hidden-reference mismatch, swapped chroma, a foreign boot or
registration, duplicate tags and truncated data.

| Build / clip | Coded / shown | CTTS assigned | PCM Δ frames | Verified visible IDRs | Y | Cb | Cr |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- |
| C1.70 On 1 | 63/62 | 21 | −24/5 | 3 | 49–250 | 129–217 | 113–176 |
| C1.70 On 2 | 30/29 | 10 | 0 | 2 | 49–250 | 129–217 | 113–176 |
| C1.70 Off 3 | 60/59 | 20 | 0 | 3 | 14–255 | 130–255 | 131–169 |
| C1.62 On 1 | 60/59 | 20 | 0 | 4 | 46–228 | 129–203 | 116–165 |
| C1.62 On 2 | 30/29 | 10 | 0 | 1 | 46–228 | 129–203 | 116–165 |
| C1.62 Off 3 | 60/59 | 20 | 0 | 3 | 3–247 | 128–237 | 128–169 |

Min–max over verified visible sources only, not a strict ownership
or whole-file purity claim. Unverified IDRs include zero values
and are excluded. C1.70 exposure changes from 2.095 to 16.765;
C1.62 reports 1.0 throughout but the RAW hashes differ. These
extrema do not establish a transfer curve or full-range encoding.

ffprobe reports BT.709 for all three color components and no
range field. A reader treating the pictures as ordinary BT.709
or clipping to nominal 16–235/16–240 could misinterpret the
profile or lose levels. Actual editor behavior is unknown.

Time is separate: 1001 ticks per coded sample on a 30000 clock.
Only the assigned CTTS entries are zero; missing offsets remain
unknown. The observed edit playback uses zero extension. Compare
stereo PCM frame count to coded duration × 48000, not the
shorter edited count. C1.70 #1 fails exact duration by 4.8
stereo frames (100 µs); the other five stage 45 files agree. Scene sync unverified.
No change to the continuity failure, purity blocker or Hardware NO-GO.

<details>
<summary>Research graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-avc46-tags",
  "label":"Stage 46 modeled AVC and original Nikon MOV signaling",
  "anchor":"avc46-tags",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_avc46_tags.py","scripts/w8_recorded_mov.py","scripts/verify_movie_file.py"],
  "conditions":"Stage 45 menu guest triples and stage 46 matched first takes, basic software AVC, no HDMI, original MOV and checked input ledger.",
  "limits":"No live FS selector trace, private preview semantic decode, physical encoder, editor or scene synchronization inference. RAW credit limited to the stage 45 ledger.",
  "nodes":[
    {"id":"claim.nikon-avc46-tags","label":"The AVC parameters, colr and typed NCTG fields distinguish On from Off in matched first takes.","anchor":"avc46-file","hypothesis":"refuted","evidence":["static","emulated"]},
    {"id":"claim.nikon-avc46-pixels","label":"The six stage 45 files preserve the sampled NV12 values, including the hidden reference feeding skips.","anchor":"avc46-pixels","hypothesis":"supported","evidence":["emulated"]}
  ],
  "edges":[
    ["claim.nikon-avc46-tags","depends_on","claim.nikon-menu45-files"],
    ["claim.nikon-avc46-tags","depends_on","claim.nikon-writer-color"],
    ["claim.nikon-avc46-pixels","depends_on","claim.nikon-menu45-files"]
  ]
}
```

</details>
