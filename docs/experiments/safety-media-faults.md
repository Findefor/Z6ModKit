# Can an acknowledged 1,024-byte update leave a decodable, stale MOV?

17 December 2026 · Z6 II · L1 only · [Results](safety-media-faults.json)
· [Checker](../../scripts/check_safety_media_faults.py) · [Tests](../../tests/test_safety_media_faults.py)

<a id="media-fault-question"></a>
## Question and prediction

**PASS on two C1.70 virtual media and 14 synthetic trials.** Does a
successful write and close, matching FAT copies, expected file length
and a clean 51-picture decode identify the intended generation? If not,
a stale 1,024-byte region inside IDR 49 can pass all five checks but
change 49 and the two following skips. Conversely, **all 51 correct
pictures** may still conceal a short file.

The [#47 refusal](safety-post-roll.md#post-result) was an IIP W4
request in a **different guest**, not an observed filesystem write,
file close or media failure. Only the request size and distinction
between a reported and a completed operation carry over. Unlike the
[earlier host MOV cuts](safety-recovery-validation.md#safety-movie-integrity),
these derivatives change **copies of closed FAT32 images** from the
[direct and inverse runs of #50](avc-w8-unshifted.md#unshifted-result).
No new guest, patched firmware, physical medium or camera operation.

<a id="media-fault-method"></a>
## Inputs and host model

Base `fecdbb97563d5ed1d241bc97895e6ab6e9f64805`. C1.70 provenance only:
[original guest and model pins](avc-w8-unshifted.md#unshifted-method),
EG master `eg1850_mas_01700` at `0x10020000`,
SHA-256 `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4`.
This checker reads no firmware. C1.62 has no matching pair of marked
controls in that experiment. All offsets below are **decimal bytes**.

| Role in this host test | Full 1 GiB card SHA-256 | Original MOV SHA-256 |
| --- | --- | --- |
| Previous (direct) | `4ee04092c7091f2681f69f59e1959505e6bd77ac3f1f7050182603cc67da2725` | `af8e678f97a386a13258a33266dd681cf7c5081c05e9042f74061451a79f2831` |
| Target (inverse) | `abcf8f146afbc99acbfdb921dbc15cb9f5b830eb0f188b5c57b0c103488b1289` | `559fde0ed7f7d5c2143c8e1c79a3a6b124a6c8bab9d13b0a068a88120541b93c` |

These are separate, completed captures, **not** successive writes
observed on a reused card. Both files are 16,235,601 bytes long.
The entire previous file is a retained-generation control. To isolate
one update, prepare a copy of the target image with just the marked
block from the previous movie (`seed`). Copy 0, 512 or 1,024 bytes from
the target block into that copy. The requested byte count is 1,024.
Reported count, flush order and close status are **inputs**; the actual
host file is closed normally before each observation. A retry reopens
the preceding trial's exact image, verifies its full digest and initial
block, then reissues the request without resetting the medium.

* IDR 49 spans file bytes [13,062,749, 16,212,525). Its first differing
  byte is 14,179,704. Select the aligned block [14,179,328, 14,180,352).
  It occupies the last two sectors of one 4,096-byte cluster, starting
  at **image** byte 20,409,344. Only 16 bytes in each sector differ.
  Equal byte values cannot prove that the others were transferred.
* On **every** control and trial, reopen the copy and walk the 8.3 path
  and all 3,964 file clusters independently through FAT1 and FAT2.
  Compare complete FAT hashes, length and allocation contents. Run
  `mcopy` separately in a network-disabled container with only the
  temporary image directory mounted read-only. Compare its entire
  output with the visible bytes from both walks. Classify bytes before
  comparing with the expected trial outcome.
* Hash the entire image. For a changed image, also undo **only** the
  specified block, size field or FAT word in the input to a second
  hash; require the full target digest. Recheck both original cards
  and companion files after the run. No host status supplies the digest.
* For each distinct `mcopy` SHA-256, decode unedited video with FFmpeg
  `-xerror` and compare every YUV420p frame hash. For complete files
  also require the [independent MOV/I_PCM parser](../../scripts/w8_recorded_mov.py)
  to reconstruct the same 51 pictures, five IDRs and 46 skips.
  Separately extract frame 49, and demux the available untrimmed
  stereo PCM bytes. The JSON's `chain` hashes the target-length prefix
  of the allocated bytes, even beyond a shortened EOF. `video_sha256`
  hashes the 51 ordered lowercase frame digests concatenated as ASCII.

<a id="media-fault-result"></a>
## Observed outcomes

`static` · Readback of synthetic host derivatives. **Refuted** for the
combined success, mirrored-FAT, length and decoder criterion. All 16
readbacks agree between both walks and `mcopy` on visible bytes.
All six distinct image states give 51 decodable pictures. This is
not evidence for 51 fresh source reads or a clean presentation timeline.

| Synthetic trial(s) | Reported / copied bytes | Close | Reopened state |
| --- | --- | --- | --- |
| Retain whole previous file | 1,024 / 0 | OK | Direct; all 51 pictures differ |
| Refusal; false success | error / 0; 1,024 / 0 | OK | Stale block |
| Short; short reported as full | 512 / 512; 1,024 / 512 | OK | Mixed block |
| Commit control | 1,024 / 1,024 | OK | Exact target image |
| Close before flush → retry without transfer | 1,024 / 0 → 1,024 / 0 | error → OK | Stale → stale |
| Close during flush → full retry | 1,024 / 512 → 1,024 / 1,024 | error → OK | Mixed → exact target |
| Close after flush → repeat full | 1,024 / 1,024 both | error → OK | Exact target both times |
| Directory length cut | 1,024 / 1,024 | OK | Complete allocation, short visible file |
| Alternate FAT2 end marker | 1,024 / 1,024 | OK | Correct file, unequal FAT copies |

**Stale or mixed.** First 48 pictures unchanged. In decoded picture 49
only Y row 399 differs: zero-based x=208…239 for the stale block,
224…239 for the mixed block. Those 32 or 16 bytes equal the direct
picture. Cb and Cr match the target. Pictures 50 and 51 repeat the same
error. The three distinct IDR hashes appear under `stale`, `mixed` and
`inverse`. Neither the same close error nor a later successful return
determines which bytes survived.

**Directory.** Reduce only the file length at image byte 6,320,220 by
1,024. The complete allocation still contains the target payload.
The native parser rejects the `mdat` extent beyond EOF. All 51 video
hashes **still match**. The demuxed PCM falls from 391,680 to 390,656
bytes, an exact prefix missing 256 stereo sample frames.

**FAT.** At image byte 5,270,960 only, change FAT2's final chain marker
from `0x0FFFFFFF` to `0x0FFFFFFE`. Both values terminate this chain.
The MOV and all audio/video bytes are exact. A byte-for-byte mirror
check fails; this is **not** a broken chain or lost content.

<a id="media-fault-replay"></a>
## Reproduce and continue

macOS arm64, Python 3.9.6, FFmpeg 6.0, GNU mtools 4.0.43 in the existing
local image `z6modkit-qemu-run:663416a2` (only `mcopy` is run). No pull.
The first two commands use only the public witness and miniature fixtures.
For private replay, point `direct` and `inverse` to the respective
[record/nlog_requested directories](avc-w8-unshifted.md#unshifted-replay)
containing `card.img` and `DSC_0001.MOV`. Exact closed images are
required; another capture with the same MOV need not match all card bytes.

```sh
"$py" scripts/check_safety_media_faults.py
"$py" -m unittest discover -s tests -p test_safety_media_faults.py
"$py" scripts/check_safety_media_faults.py --direct "$direct" --inverse "$inverse"
```

**Next:** can one uninterrupted offline guest associate a particular
writer acknowledgement, flush, directory update and reopen with an
independent media witness? These schedules do not establish guest
failure handling, write ordering, power-loss durability, or a recovery
path. Hardware remains **NO-GO**.

<details>
<summary>Evidence graph — host media fault controls</summary>

<!-- research-graph -->
```json
{
  "id":"exp.safety-media-faults",
  "label":"Host-only 1,024-byte update and close faults on copies of the two C1.70 marked virtual cards",
  "anchor":"media-fault-question",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}},
  "scripts":["scripts/check_safety_media_faults.py","scripts/w8_recorded_mov.py","scripts/verify_movie_file.py"],
  "conditions":"Two closed #50 card images, synthetic host writes and close outcomes, repeated FAT1/FAT2 walks and read-only mcopy. Build identifies source provenance only.",
  "limits":"No new guest or camera. No W4 to filesystem link. No physical durability, real close fault or emergency recovery claim.",
  "nodes":[
    {"id":"condition.safety-media-host","label":"The model supplies transfer and close outcomes on copies only. Reopen is a new host handle, not a guest reset.","anchor":"media-fault-method"},
    {"id":"claim.safety-media-success","label":"An acknowledged write and close, expected file length, matching FAT copies and 51 decoded frames guarantee a current file.","anchor":"media-fault-result","evidence":["static"],"hypothesis":"refuted"},
    {"id":"claim.safety-media-audio","label":"Shortening only the directory length by 1,024 bytes preserves all decoded video hashes but hides 256 stereo sample frames.","anchor":"media-fault-result","evidence":["static"],"hypothesis":"supported"},
    {"id":"question.safety-media-flush","label":"Can an uninterrupted offline guest connect writer acknowledgement, flush and close to independently observed persisted bytes?","anchor":"media-fault-replay","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.safety-media-faults","depends_on","exp.avc-w8-unshifted"],
    ["exp.safety-media-faults","depends_on","exp.safety-movie-integrity"],
    ["claim.safety-media-success","limited_by","condition.safety-media-host"],
    ["claim.safety-media-audio","limited_by","condition.safety-media-host"],
    ["question.safety-media-flush","depends_on","exp.safety-media-faults"]
  ]
}
```

</details>
