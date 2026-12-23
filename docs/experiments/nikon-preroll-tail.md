<a id="nikon-preroll-tail"></a>
# The final pre-roll triple is acknowledged but not published

**C1.70 exploratory measurement PASS; C1.62 decisive regression PASS.**
For each build, STOP 41.96 s publishes 60/60 diagnostic IDRs; STOP
42.00 s publishes 60/63 (**publication FAIL**), with a byte-identical
same-build MOV. Host quit at 42.00 s fails on C1.70, passes on C1.62.
Guest closure and strict **coded** PCM duration pass independently.
Source-scene A/V synchronization is **BLOCKED**. The first audit reuses
archived guests; the readback follow-up below uses new offline guests,
not hardware.

## Question and prediction

The [pre-roll result](nikon-preroll.md#publication-and-the-missing-final-bank)
bounded the lost 61–63 tail between VCL emission and file publication.
If the input triple never drained or the model never signaled completion,
its queue group, modeled bank receipt or subsequent reuse would be
absent. If the receipt is not a file-delivery witness, the clocked
triple may have all three observations and still be absent from `mdat`.
The earlier STOP is the positive publication control; a closed, exact
same-build MOV after later STOP is the negative control. The C1.62
pair tests whether a host quit reset is necessary for the loss.

## Inputs and method

Original ARM/Thumb masters at runtime base `0x10020000` (subtract only
for master code file offsets); see per-build hashes below and the
[original setup](nikon-preroll.md#private-reproduction). Source commits,
read-only reproduction recipe and model inputs are unchanged from `2e71a16`.
The pinned Linux arm64 QEMU 9.1.0 pre-roll ELF is
`4d02b9ccd991ba8e298c662a13f6a97c190822e7f2d4de83f16af5765f6c3d81`.
The [model codec change](nikon-native-avc.md#inputs-and-boundary) uses
synchronous FFmpeg/libx264 for 8-bit IDRs on each sync; the stock guest
still runs the input queue, STOP and movie writer. Inputs are sealed
saved N-Log W1, **not** the programmed native Y/C pair and **not** live
N-Log output after START. Match initial manifests within each build.
Read the pinned master from each archived flash image, rejoin recorded
REC/cache decisions and key windows, verify W1 dump hashes against the
archived plane ledger, and join VCL hashes to extracts from both FAT
copies and to the full FFmpeg NV12 decode including the edit-hidden
first sample. Full FE/MIPU replay remains the prior card's test; this
checker does not rerun it or transfer pixels from a control guest.

## First missing witness

Virtual seconds, same guest per column. STOP is the native notification
entry (R0 = 0), **not** proof of drain. Closure is observed as `fs_close →
switch → moov → join → joined(0) → close(0)` after the ending sync.

| Observation | C1.70 early | C1.70 late | C1.62 early | C1.62 late |
| --- | ---: | ---: | ---: | ---: |
| Native STOP | 41.965265176 | 42.001157720 | 41.967513312 | 42.002121664 |
| Input copies / programmed triples / acknowledged triples | 69 / 22 / 20 | 72 / 23 / 21 | 69 / 22 / 20 | 72 / 23 / 21 |
| Group 21 first slot write | 42.164293312 | 42.164791008 | 42.165254112 | 42.165752416 |
| Group 20 ACK | 42.264124560 | 42.264117848 | 42.264785608 | 42.264788960 |
| Group 21 last VCL | — | 42.364207040 | — | 42.364865104 |
| Group 21 W1C ACK (`0x11080`) | — | 42.364216352 | — | 42.364888576 |
| First same-bank refill (group 23) | — | 42.364321192 | — | 42.365793704 |
| `+0xC00 ← 0x2000` / terminal sync | 42.281817704 / 42.282817704 | 42.381904776 / 42.382904776 | 42.281959920 / 42.282959920 | 42.381991808 / 42.382991808 |
| `fs_close` / `moov` | 42.516555336 / 42.519610856 | 45.398503312 / 45.401675792 | 42.515194016 / 42.518469440 | 45.397798976 / 45.400953992 |
| First successful close after join | 42.523709504 | 45.405729336 | 42.522987080 | 45.405552856 |

On both late arms, input copies 61–63 reside in the 30-entry ring. Its
read cursor reaches index 3 with that record cleared by copy 67; the
observed grouped descriptor matches slots 0/4/8 in order **63/61/62**.
The [queue observer](nikon-owner.md#provenance-and-boundaries) captures
input descriptors, not readback of compressed output. Group 21's
non-ending syncs produce three VCL records (FE103/104/105 on C1.70;
FE103/104/104 on C1.62), then the guest reads/clears the bank-0 status
bit `0x10000` and programs that bank again. Group 21 was programmed but
never encoded in the earlier STOP control. Both schedules end with two
programmed but unsynced groups and one more accepted but unprogrammed
triple. Do not equate any of these input ordinals with source FE or
published pictures. The slot pairs are not the diagnostic pixel source.

In the [pinned model path](../../patches/nikon-native-avc.patch),
`VF nal` precedes the output-bank and NAL descriptor-ring write attempts;
the status for the third picture follows those calls. The model helper
`expeed6_h264_put` does not report `address_space_write` results back to
the caller. Neither the W1C word nor the input read cursor proves
successful output DMA, a per-NAL descriptor read or file-worker submit.
The missing tail is localized to **after the modeled triple completes
and is acknowledged, before inclusion in the closed file**, in the sense
that these are the last positive and first missing witnesses. A failed
output write that still allows the ACK, or a later guest-side drop, is
not distinguished. A roughly three-second later file close is observed;
that alone does not identify a timeout, discard instruction, or writer
queue at fault. That is the limit of the original captures; see the
[new readback control](#nikon-preroll-drain). No physical last-use guarantee.

## Presentation, duration and original scene

The same 60 VCLs match across schedules within a build; the two later
files contain no additional sample or unclaimed `mdat` bytes. Each file
has 60 valid IDRs with alternating `idr_pic_id` 0/1; its stored SPS uses
POC type 2 and every published IDR has `frame_num=0`, POC 0 in its own
reset epoch. No inter-picture POC reordering. `stss` contains only
1, 16, 31, 46, not every IDR. The `stts` interval is 1,001 ticks at
30,000, so unedited DTS is 0 through 59,059; media duration is 60,060.
The 20 CTTS pairs `(0,3003),(1,0)` explicitly assign zero to **samples
1–20 only**, not every third picture. Stored PTS for 21–60 is unknown.
FFprobe's linear unedited PTS and edited 59-frame view (PTS 0–58,058)
are consistent with extending zeros, not proof of a complete container
composition clock. The video edit starts at media tick 1,001 and has
length 60,060 movie ticks, so the first sample is excluded even though
it decodes when edits are ignored.

There are four 24,024-frame PCM chunks (96,096 stereo frames, 16-bit,
48 kHz, no audio edit), with **all-zero payloads** on both builds.
Strict duration compares actual PCM `stsz`/`stts` against coded video
`stts` exactly: `96096/48000 = 60060/30000 = 2.002 s` (**PASS** in
all four files). Comparing instead with the late *emitted* 63 would
leave **−24,024/5 stereo sample frames** (−100.1 ms); this is a negative
control, not a 63-frame file or a native PCM sizing-site observation.
The closing count and PCM agreement cannot prove completeness, and
PCM duration cannot validate the original scene clock. The pinned
`NKSCENE1` fixture is a Bayer image without audio. The first stored W1
was saved at 33.283251856 s and is emitted at 40.295384544 s (C1.70) or
40.296042608 s (C1.62); the last published W1 save was at 35.251912128 s
or 35.185172128 s, respectively, including explicit earlier-generation
holds. These are source/model virtual timestamps, not movie PTS. There
is no same-source audio marker or soundtrack to match.

## Reproduce from archived inputs

Run offline with Python 3.9.6, FFmpeg 6.0 and FFprobe 4.4 on macOS arm64
(the replay also uses the repository's existing dependencies). `$data`
holds the original capture folders and their sibling `.log` files as
in the [pre-roll card](nikon-preroll.md#private-reproduction). No compiler,
model root or new emulator run is needed. The replay exits **1** after
reporting the expected publication FAIL and exits **2** if the audited
control pair is not established; neither should be counted as a
positive late recording. `measurement: PASS` means the differential
was measured, not that every stage passed.

```sh
"$py" scripts/check_nikon_preroll_tail.py "$data/e170" "$data/p170"
"$py" scripts/check_nikon_preroll_tail.py "$data/e162" "$data/p162"
"$py" -m unittest discover -s tests -p test_nikon_preroll_tail.py
```

The original combined log SHA-256s identify the inputs:

| Build | 41.96 s log | 42.00 s log | Both same-build MOVs |
| --- | --- | --- | --- |
| C1.70 | `9df1504e565c13dde34aef5efa6467c9d7169017c597bf5eb399b3a96e9980c1` | `c64347f7b4a6a610076bb79f75d0e2486d7d1185a3194d2cb473ff32d82b5efa` | `c4631938f1cdcf89f657d5d99b6eefad5561154cf46bd39598c2ad776ad5667f` |
| C1.62 | `999e18b44bd5308a4874034ddea1c205131ac21adaacef5d0d7a25f74e6cd4fc` | `1fac4b9ac825d41547f18569b0490d28dee429901f8fee9add23f5f9b3ad2be4` | `fb8639a4d7bde1f37320846c5862f9eb06bf42f8c1790a293e40d10d4dbd995e` |

On each late log, delete the group-21 ACK, change only its bank bit,
change only the ending timer deadline by 1 ns, or replace both Y/C
addresses for input 63 in both packet copies. Each is rejected. A
nonmatching VCL digest is rejected against the original sample bytes.
Unit controls also reject a startup-only close, conflicting or missing
probe times, absent terminal command, mixed MOVs, missing/borrowed frame
identity and a false PASS for byte-identical negative publication.

<a id="nikon-preroll-drain"></a>
## Readback-only follow-up: the missing bytes are present at terminal

**C1.70 primary and C1.62 decisive regression: PASS for DMA/readback,
FAIL for complete publication.** The new observers reproduce the same
archived late guest timing, slot/ACK history, saved W1 selections, all
63 emitted VCLs and byte-identical 60-sample FAT MOVs. The archived
41.96 s controls are rechecked independently. The 42 s C1.70 observer
now quits normally; its missing triple is unchanged.

The [relink](../../scripts/relink_nikon_drain.py) applies to the exact
pre-roll C source after the #99 patches, then records `MemTxResult` for
every existing `expeed6_h264_put` output-bank or output-descriptor
write. It reads back the identical extent in the same model DMA address
space and compares *all* bytes with `memcmp`. It keeps records for the
last three frames (11 writes in the final triple), resampling each
write before the matching guest W1C and again
at the ending one-shot before the ending status is set. No new native
probe, mode, write or decision controls delivery. Two independent
relinks from the same read-only Linux ARM64/QEMU 9.1.0 tree gave ELF
SHA-256 `26553154c74465f8550f25c5d5c53252feff9ba531258799e4d7375b961659ef`.

The [checker](../../scripts/check_nikon_drain.py) binds every record in
log order to its sync, emitted VCL, W1C or ending event. It independently
reconstructs the exact Annex B AU from the corresponding same-build
[separate writer MOV](nikon-movie-bridge.md#private-reproduction), first
matching its VCL digest to this guest. Each bank part must match that
byte slice, and each 8-byte descriptor must reference the correct NAL
start, exact length and type (AUD+IDR, with SPS/PPS at the GOP head).
This compressed-byte comparison does **not** transfer source frame
provenance across guests. Both writes and reads report `MEMTX_OK` and
exact equality in all 199 immediate records, all 199 pre-W1C records,
and all 11 terminal records on each build. Published samples 58–60
are the same-guest positive control (9 write/read records and 9 W1C
readbacks, matched to actual FAT samples); omitted samples 61–63 have
11 of each and all 11 stay exact at terminal. The surviving last
triple includes 3 bank writes and 8 descriptors.

| Build | 61 / 62 / 63 Annex B bytes | New log SHA-256 |
| --- | ---: | --- |
| C1.70 | 4,194 / 4,218 / 4,293 | `dc23d44dd48b90135dd4cda104886fb22bb0b0b8b02ff4c4777569382c97088f` |
| C1.62 | 3,897 / 3,915 / 3,915 | `2bb60cccde2a96afc063006786e1cfc4ff57716bc8cce6da31c52acebfe0989e` |

This refutes output-DMA failure or a missing/changed payload at these
three observation points **for the new guests**. It does not exclude
a transient change between probes, prove CPU-cache visibility, prove
that the guest consumed a NAL descriptor, or identify the native drop.
The independent [staging-tail control](avc-w8-finalization.md#final-result)
on a different 25p fixture shows that the native finalizer compares
the *staged* result count with three, not the number of device syncs.
There is no basis to transfer that count or say that the same branch
dropped the #99 output. The next discriminator is native type-4
callback → stage-copy → tail count → output notice and file submit.

Reproduce with the [existing offline pre-roll harness](nikon-preroll.md#private-reproduction)
and `relink_nikon_drain.py` replacing the prior relinker. Capture the
`preroll` schedule at 42 s in a fresh directory per build, no `/feed`.
Check it against both archived schedules plus the separate writer file:

```sh
"$py" scripts/check_nikon_drain.py "$data/e170" "$data/p170" "$live/drain170" \
  "$data/w170nlog/replay/record/DSC_0001.MOV"
"$py" scripts/check_nikon_drain.py "$data/e162" "$data/p162" "$live/drain162" \
  "$data/w162nlog/replay/record/DSC_0001.MOV"
"$py" -m unittest discover -s tests -p test_nikon_drain.py
```

The successful readback audit exits 1 because publication still fails;
exit 2 means an observed readback failed (`measurement: FAIL`) or the
matched observation was not established. Controls
reject a common forged bank digest in all three phases, an adjacent
AUD/IDR descriptor boundary altered without changing total length,
a missing, shifted or reordered phase, and non-successful transactions
or unequal data. Hardware remains NO-GO.

<details>
<summary>Evidence graph · pre-roll STOP differential</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-preroll-tail",
  "label":"Pre-roll final triple: input queue, modeled ACK and absent MOV samples",
  "anchor":"nikon-preroll-tail",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_preroll_tail.py","scripts/check_nikon_preroll.py","scripts/check_nikon_avc_inputs.py","scripts/check_nikon_owner.py","scripts/check_nikon_native_avc.py","scripts/check_nikon_mov_presentation.py","scripts/w8_recorded_mov.py"],
  "conditions":"Matched same-build archived pre-roll controls at STOP 41.96 and 42.00 s; C1.70 primary and C1.62 decisive replay. PASS measures an expected late publication FAIL.",
  "limits":"Input queue and model W1C are not compressed output DMA, native sample submit, physical behavior or scene sync. PCM is zero and CTTS only partially assigns video samples.",
  "nodes":[
    {"id":"claim.nikon-preroll-tail-ack","label":"The omitted 61–63 triple has a matching drained input group, modeled syncs, bank W1C and reuse, but no additional coded sample in the closed FAT file.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-preroll-tail-clock","label":"Exact coded PCM duration or byte-identical decoded MOV implies complete VCL publication across STOP schedules.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-preroll-tail-presentation","label":"All published IDRs have independent POC reset epochs, while the MOV only marks every 15th sample in stss and leaves 40 PTS offsets unassigned.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"question.nikon-preroll-tail-submit","label":"Do the final three output descriptors reach the native sample submit and consume sites before STOP finalization?", "evidence":["unverified"],"hypothesis":"open"},
    {"id":"question.nikon-preroll-tail-source-audio","label":"How would original-scene audio markers align to held W1 generations? The Bayer fixture has no source audio witness.","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.nikon-preroll-tail-ack","depends_on","claim.nikon-preroll-tail"],
    ["claim.nikon-preroll-tail-ack","depends_on","claim.nikon-owner-ack"],
    ["claim.nikon-preroll-tail-clock","depends_on","claim.nikon-preroll-tail-ack"],
    ["claim.nikon-preroll-tail-presentation","depends_on","claim.nikon-native-avc-ctts"],
    ["question.nikon-preroll-tail-submit","depends_on","question.nikon-preroll-tail"],
    ["question.nikon-preroll-tail-submit","depends_on","claim.nikon-preroll-tail-ack"],
    ["question.nikon-preroll-tail-source-audio","depends_on","claim.nikon-preroll-tail-clock"]
  ]
}
```
</details>

<details>
<summary>Evidence graph · output DMA readback follow-up</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-preroll-drain",
  "label":"Final pre-roll triple retains exact output-bank bytes and descriptors through terminal",
  "anchor":"nikon-preroll-drain",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_drain.py","scripts/relink_nikon_drain.py","scripts/check_nikon_preroll_tail.py","scripts/relink_nikon_preroll.py","scripts/check_nikon_native_avc.py"],
  "conditions":"Same-build STOP 42 s readback-only guests versus archived STOP 41.96/42 s; independent same-build MOV provides compressed bytes, not source lineage.",
  "limits":"Readback in modeled DMA address space at three observed points. No native descriptor read or file-submit evidence, continuous survival guarantee, or physical inference.",
  "nodes":[
    {"id":"claim.nikon-preroll-drain-bytes","label":"All final three AU bank writes and eight NAL descriptors return MEMTX_OK and match at emission, W1C and terminal, but none reaches the closed MOV.","evidence":["emulated"],"hypothesis":"supported"}
  ],
  "edges":[
    ["claim.nikon-preroll-drain-bytes","depends_on","claim.nikon-preroll-tail-ack"],
    ["claim.nikon-preroll-drain-bytes","depends_on","exp.nikon-preroll-tail"]
  ]
}
```
</details>

<a id="nikon-preroll-native-staging"></a>
## Native follow-up: the final bundle is queued but never requested from FS

**C1.70 measurement PASS; C1.62 decisive regression PASS.** Both
native observer guests preserve the same 63 emitted AUs, source
selections, exact output-DMA readbacks and byte-identical 60-sample
FAT MOV. The additional breakpoints shift some virtual timestamps;
only within-guest observations are joined below. Both host QMP quits
reset **after** the 48 s marker (**host FAIL**), independently of the
successful guest closure and continuing **publication FAIL**.

The [capture wrapper](../../scripts/run_nikon_drain_stage.py) adds the
existing [read-only #41 native probes](avc-w8-finalization.md#final-method)
to the same pre-roll recorder and readback ELF. This leaves the stock
worker choices unchanged. Use separate trace files; the extra GDB
probes read the type-4 callback descriptors/AUs, the staging copy,
the staging threshold and end path, the output notice/accept, writer
enqueue/return, FS request/return and container request/return.
The [checker](../../scripts/check_nikon_drain_stage.py) binds every
callback's original type/length/address records to the verified device
writes and compares actual `stage.264` bytes against independently
reconstructed Annex B AUs. It then joins the native copy destination
and descriptor bytes, configured count, notices, writer groups,
FS pointers and lengths, return values, container payload descriptors,
and FAT samples in causal order. A byte count alone does not qualify
as a callback match.

On both builds the final 61–63 are **all** present at the callback and
copied to the first three slots of the native staging array. Native
signals **7 and 8 each see count 3**. The tail compare sees **3**, formats
**3**, sends the fifth output notice with the three exact AU spans,
gets a successful return, and returns with count **0**. The writer
then sees the identical three spans after lifecycle notice `0x420C0001`
and its fifth enqueue returns **1** (success). That tail is not
rejected by the earlier `n<3` staging test observed in the separate
25p control. All four earlier notices, writer enqueues, and FS requests
cover 15 samples apiece; FS and container return success for each
of samples 1–60. Two earlier groups still issue their FS requests after
the fifth writer enqueue on each build; **no request for group 5** is
observed before close. The first missing witness is after the successful
writer enqueue and before the first FS sample request for that bundle.
No dequeue was observed; do not identify a discard instruction or
assume the fifth bundle was released, overwritten, or ever consumed.

| Timed witness (virtual s) | C1.70 | C1.62 |
| --- | ---: | ---: |
| Last native type-4 callback / staging copy | 42.364303256 / 42.364476128 | 42.364989000 / 42.365858032 |
| Tail compare / format | 42.383089808 / 42.383107296 | 42.383167936 / 42.383185088 |
| Fifth output notice / tail return | 42.383120048 / 42.383282408 | 42.383197672 / 42.383289536 |
| Fifth writer entry / enqueue return | 42.383408952 / 42.383449392 | 42.383392608 / 42.383456376 |
| Last request for an earlier FS group | 42.510896816 | 42.510793248 |

Capture with the same `preroll` schedule and readback ELF as above,
replacing `run_nikon_preroll.py` with `run_nikon_drain_stage.py` for one
fresh output per build. Compare with the readback-only negative:

```sh
"$py" scripts/check_nikon_drain_stage.py "$live/drain170" "$live/stage170" \
  "$data/w170nlog/replay/record/DSC_0001.MOV"
"$py" scripts/check_nikon_drain_stage.py "$live/drain162" "$live/stage162" \
  "$data/w162nlog/replay/record/DSC_0001.MOV"
"$py" -m unittest discover -s tests -p test_nikon_drain_stage.py
```

As above, exit 1 is the measured publication FAIL; exit 2 means the
comparison or witness failed. Combined log SHA-256s: C1.70
`df0966cf9c516e90c2e928214102a423431a43ccc5566cc6a91ba07fdf23e434`,
C1.62 `6da78bf419cdb673356779c0ed123f8f0f7e17a082190eefde02c036aa5dfb2f`.
Raw `stage.264` SHA-256s: C1.70
`604657fcfe3e405128ca2ad823817bd626c377cfd8014f9a4bdf610b6ca9785e`,
C1.62 `01cd376d2b88071dab3d2b8c96b5ffad9425acc35a2a8dd701247d1f7ff2e097`.
The analyzer rejects a wrong staging destination, changed threshold or
tail count, failed final enqueue, shifted notice/FS/container pointer, and
same-length altered callback data. No camera, publication or hardware
behavior inferred. The [writer closure follow-up](nikon-writer-closure.md)
observes the file worker's dequeue independently of this staging capture.

<details>
<summary>Evidence graph · staging through the file worker inlet</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-preroll-native-staging",
  "label":"Final pre-roll bundle reaches a successful writer enqueue but no FS sample request",
  "anchor":"nikon-preroll-native-staging",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_drain_stage.py","scripts/run_nikon_drain_stage.py","scripts/run_w8_finalization.py","scripts/check_nikon_drain.py","scripts/check_nikon_preroll_tail.py"],
  "conditions":"Same P4 STOP 42 s readback ELF, plus read-only native staging/writer/FS probes in independent C1.70 and C1.62 guests. Same AU bytes and FAT file; both QMP quits reset after guest completion.",
  "limits":"Writer enqueue return is not dequeue or FS completion. No later guest or hardware behavior inference.",
  "nodes":[
    {"id":"claim.nikon-preroll-native-stage-enqueue","label":"All three missing AUs reach native recording staging, tail format and successful writer enqueue; no fifth FS sample request is observed and only the four earlier groups reach the container.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"question.nikon-preroll-file-dequeue","label":"Does the file worker dequeue the successful final writer bundle, and why is there no FS request for it?", "evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.nikon-preroll-native-stage-enqueue","depends_on","claim.nikon-preroll-drain-bytes"],
    ["question.nikon-preroll-file-dequeue","depends_on","claim.nikon-preroll-native-stage-enqueue"]
  ]
}
```
</details>
