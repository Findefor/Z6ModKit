# Late REC: does stock START narrow an already wide W8?

<a id="nikon-late-rec"></a>
## Question and scope

If active internal recording forces a narrow W8, requesting START **after**
a 3024 channel-8 commit and full Y/C row writes should either refuse START
or switch to 2016. **Refuted in this model.** C1.70 primary and C1.62
regression **PASS for observing the transition**. File closure, signal
accuracy, source attribution and clock validity have separate verdicts.
This extends [#64 early REC](nikon-active-w8.md#nikon-active-w8-result)
and [#66 native lane](nikon-lane.md#nikon-lane-origin); it does not
revise those early observations. No lower OPEN, forced lane call,
patched guest code or hardware. **Hardware NO-GO.**

Each of the 30 captures (23 primary, 7 regression, including observer
controls) is a separate cold guest, 48 virtual seconds, FHD 30000/1001,
Off, virtual FAT and stock recording path. Unless specified, lever at
20 s, modeled HPD at 22 s. Also test **both at 22 s** below. HDMI depth
is a saved request plus an observed class-1 report and live selector,
not a measured cable signal. EG masters at runtime base 0x10020000;
subtract the base only from runtime code addresses for file offsets.

## First settled START

| Exact virtual ns, 10-bit request | C1.70 | C1.62 |
| --- | ---: | ---: |
| 3024 channel-8 write | 31855633200 | 31856320360 |
| First matching full store at committed Y/C | 31921722000 | 31921553000 |
| First REC key | 35000000000 | 35000000000 |
| Intent | 35012121808 | 35005590424 |
| Upper request | 35093641168 | 35091223320 |
| Admission probe | 35094056864 | 35093424472 |
| Accepted START | 35327221192 | 35328294552 |
| STOP return | 38000878736 | 38000846568 |
| Ending AVC sync | 38396234408 | 38396589832 |
| Second 3024 commit (same pool) | 38907553360 | 38908417840 |

Each: 104 pre-START, **80 active**, 288 post-STOP developer jobs, all
3024. No pitch inference from an HDMI setting: check the stock 1→5
template change, snapshots, matching pool / descriptor / IIP channel-8
words, bus clock and full 1130/565 row stores. All 80 active jobs have
both ring 0 and 1, each with Y and C. The second commit has a new
configuration handoff but no new pool requirement. No claim that all
3024 bytes per row are written. CPU0 at the original converter return
(10274B4A / 10274A0E) observes two matching STANDARD records before each
active job, choice 1, pointer 119EF678 / 119D6D28, bytes 140/136/132.
CPU1 records are not the movie witness. These are ordered observations,
not proof of physical color or causal use by every pixel operation.

<a id="nikon-late-matrix"></a>
## Evidence matrix

**Acceptance correction.** Four distinct bases do not prove four
independent planes. At pitch 3024 the old check accepted Y at
100000 and 100200 hex, each C at Y + 1130 × pitch. Reject overlap
of any two active half-open rows, including C versus the other Y,
and 32-bit wrap. Accept an exact end/start boundary. The pinned
model successfully writes 2014 bytes per row here; padding is not
counted. Bind rings in order to the two alternating pairs in the
four initial CPU0 transfer slots (stride 0x68), constructor returns
and the active channel commit. Ring 0 is EDB82C00 and ring 1
EF5A6A00 in the 35/38 and 35/37.8 guests. This checks the selected
descriptor epoch, not physical allocation or a lifetime guarantee.
All four distinct constructor objects must trace to the current
copy and relocation trail. Moving ring 1's equal gate/descriptor
before that copy or reversing store times across a commit fails.
`independent_ring_jobs` is separate from the pitch outcome; null
means no full late-pair test. Replaying both builds did not change
the recorded pitch, clocks or IDR conclusions.

Times below are **requested** REC key times; the validator uses actual
return PCs and does not infer a STOP from the second press. Active jobs
are counted before STOP, not through the AVC drain. Log SHA-256 prefixes
identify independent private captures. Coded/presented counts include
the edit-list distinction. Δ is PCM stereo sample frames minus the exact
video duration at 48 kHz; a nonzero Δ is a strict media-clock **FAIL**.

| Build / depth | REC keys s | Result | Active W8 jobs | Coded / presented | Δ | Log |
| --- | --- | --- | --- | --- | --- | --- |
| 1.70 / 10 | 25,28 | closed; wide only later | 62 × 2016 | 60 / 59 | 0 | 89dfb995e478 |
| 1.70 / 10 | 35,38 | closed | 80 × 3024 | 81 / 80 | −8/5 | d14d6d09be10 |
| 1.62 / 10 | 35,38 | closed | 80 × 3024 | 81 / 80 | −8/5 | 85c4b8c66fb3 |
| 1.70 / 10 | 35,37.8 | closed | 74 × 3024 | 75 / 74 | 0 | bae6bd351073 |
| 1.62 / 10 | 35,37.8 | closed | 74 × 3024 | 75 / 74 | 0 | 4355c554e26e |
| 1.70 / 10 | 25,38 | STOP early, not closed | 153 × 2016 | — | — | a75a04af16e8 |
| 1.62 / 10 | 25,38 | STOP early, not closed | 153 × 2016 | — | — | c0ba4b98b9c9 |
| 1.70 / 10 | none | preview 3024 | — | — | — | c6a0ffd33431 |
| 1.70 / 8 | 25,28 | closed | 62 × 2016 | 60 / 59 | 0 | 378ac91e1d39 |
| 1.70 / 8 | 35,38 | closed | 80 × 2016 | 78 / 77 | −24/5 | 7d728446782e |
| 1.70 / 8 | 25,38 | closed | 362 × 2016 | 360 / 359 | 0 | 53219c6c2ad0 |
| 1.70 / 8 | none | preview 2016 | — | — | — | 32adc2eb194d |

Change **only** the second key from 38 to 37.8 s to test a shorter
final group. Both 10-bit guests now close with 75 pictures (five whole
GOPs) and 120,120 PCM frames, satisfying the strict clock comparison.
At 81 pictures the final group of six has 9,608 instead of 9,609.6
PCM frames. This does not distinguish an eight-frame policy from 32-byte
alignment. The shorter runs still only join 3/5 and 4/5 IDRs. No media
repair or inference from ZRV.

**Long hold is not a successful overlap.** At 10 bits the template
changes during accepted REC, but the final marked jobs occur at
31.021069320 / 31.020473432 s. STOP returns at 31.600851016 /
31.600942520 s, *before* the 38 s key. No wide commit, join, moov,
ending sync or extracted MOV by 48 s. Both have 651 non-end syncs.
The 8-bit hold instead reaches STOP at 38.000807592 and closes.
No timeout or physical prohibition follows. Not all early jobs have a
full pair of stores. A missing START, a refused admission, a failed
START and missing completion are different outcomes.

<a id="nikon-late-simultaneous"></a>
## Simultaneous lever and HPD

C1.70, lever and HPD both at 22 s. No intent observed at 25/28 s for
either depth (5655fd8a73dc / c1ec615e021f). With keys at 25/38 s the
first intent occurs **after the second key**: START 38.319709032 /
38.316483872 s, no STOP by 48 s (88c8d93cb272 / 2414a4713b0a).
This is not a first-key hold. Add just a **third key at 41 s** on
C1.70 10-bit (eb748e67b9cc): the same 38.319709032 s START now reaches
STOP at 41.000572168 s and closes, 81 active jobs at 3024, 81/80,
Δ −8/5. Only 160 STANDARD returns for 81 jobs: not complete per-job
profile coverage. The later 41.814036120 s commit uses a new snapshot
slot C3C5D040, not pool-init C3C5A040. Both original and relocated
template paths are checked separately, including the same programmed
Y/C addresses. This does not prove a continuing buffer lease.

With both inputs at 22 s and REC keys at **35/38 s**, all four
guests accept and close. Times in virtual seconds. Each shows 80
active jobs, 160 complete ring stores and 160 matching STANDARD
returns. None passes the exact PCM duration check.

| Build / depth | Commit → full store | START → STOP | Active pitch | Coded / presented | Δ | Scoped IDRs | Log |
| --- | --- | --- | ---: | --- | --- | --- | --- |
| 1.70 / 10 | 33.824902928 → 33.889855000 | 35.328133040 → 38.000970280 | 3024 | 78 / 77 | −24/5 | 4/6 | abcb0e1a323e |
| 1.62 / 10 | 33.824035624 → 33.890584000 | 35.327530384 → 38.000814048 | 3024 | 78 / 77 | −24/5 | 5/6 | 173df3a1007d |
| 1.70 / 8 | 33.891618184 → 33.957272000 | 35.327690488 → 38.000755112 | 2016 | 81 / 80 | −8/5 | 4/6 | a7578e0bbe07 |
| 1.62 / 8 | 33.891591472 → 33.957395000 | 35.327729960 → 38.000761792 | 2016 | 81 / 80 | −8/5 | 5/6 | 7588a0d56f0b |

Neither the shorter movie nor the clock difference alone identifies a
depth: compare against the lever-20 results. Before the last two C1.62
controls the Linux image tag was absent; rebuilding the pinned recipe
reproduced the package-list digest in the [Linux recipe](nikon-documented-behavior.md)
and the board ELF was hash-checked unchanged. C1.70 no-key controls
produce 3024/2016 preview, no AVC or MOV
(2ebcf6977859 / 81ea721d2c0d).

<a id="nikon-late-pixels"></a>
## W1 and AVC evidence

The 35/38 s, lever-20 **published** IDRs are not six fresh exposures.
The table reports the joined FE ordinal only where the store, marker,
byte accounting and W1/AVC loads agree; “—” is unresolved, not zero.
The number in parentheses is the latest W1 candidate at the read.

| Sample | C1.70 | C1.62 |
| ---: | ---: | ---: |
| 1 | 115 (115) | 115 (115) |
| 16 | — (130) | — (130) |
| 31 | — (145) | **55 (144)** |
| 46 | 160 (160) | 160 (160) |
| 61 | 175 (175) | 175 (175) |
| 76 | — (190) | — (190) |

Sample 1 is coded but trimmed. At C1.62 sample 31, FE 55 precedes
START (33.690136888 s); IIP/W1 turn 55 writes at 33.717035744 s
and AVC reads that pair at 36.725578552 s, **3.008542808 s later**.
On C1.70 the corresponding W1 → AVC delay is only 5.449512 ms,
but a recent W1 write alone does not establish a fresh W8 source.
Sample 76 reads after STOP in both builds. At the unresolved reads
the IIP base is ED0EAC00 (16 and 76), also ED636C00 for C1.70 sample
31, without the corresponding current W8 store. The six actual IDR
plane reads match the MOV's decoded IDR content and the remaining 75
samples are P_SKIP, not new image reads. **Scoped attribution only
3/6 and 4/6**, not full image provenance. The matched byte vector has
5,343,106 current and 164,696 outside; no new site census here assigns
those outside bytes. The earlier 4 MiB observer could leave 1,322,148
outside on wide inputs; this changes *coverage*, not the simulated data.

Windowing by **IIP/W1 write time** instead of developer start gives
70 and 74 active W1 writes, respectively. One in each guest comes from
a job already in flight at START. Of these, 40 and 44 have a scoped
match; **30 per guest** lack a full store at the selected base in the
same job. The first such active turns are 106 (ED0EAC00) and 105
(ED9BEC00), not necessarily the turns selected by AVC. See
`active_w1` and per-read `iip_turn`, `programmed`, `age_ns` in the
private JSON. Missing attribution is not proof of an invalid address.

The 8-bit source code wraps every 256 FE ordinals; 255/zero collapse
to a single level. Report ambiguity, never unwrap it into a fresh frame.
The long 8-bit control confirms 12/24 published IDRs in this scope;
the first load has zero planes without a prior writer. An independent
W1 dump is required for every measured writer actually read.
Unobserved nonblank inputs and partial overwrites are not blank controls.

## Reproduce privately

Use the [lane recipe](nikon-lane.md#reproduce-privately), pinned
[QEMU upstream](https://github.com/abaeyens/qemu-expeed/tree/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu)
and the existing [external register](../nikon/external.json).
Keep the original lane ELF as control. On an independent copy apply
[the observation overlay](../../patches/nikon-late-rec.patch) after
the lane patch via `patch -F0 -p1`, then `ninja -C build -j4 qemu-system-arm`.
It extends only host-side attribution storage to 6 MiB and adds a
read-only TCG conversion probe. ELF SHA-256:
`02c7a61a58dcd266907faab8cf06c26fa192210769b514061808978c63b41066`.
Use the same offline Linux fixture, stock masters, no networking,
`LAB_LANE=170` or `162`, and `LAB_BARS=1 LAB_BYTES=1 LAB_FIXTURE=1 LAB_W1=1`.
Store a fresh name and sibling log for each run. Keep all media,
ROM, logs, images and dumps private.

```sh
python3 /tools/run_nikon_ddc.py capture "$build" /master /vendor /out/replay \
  --arm late --observer state --end-at 48 --depth 10 --schedule after_wide >"$log" 2>&1
"$py" scripts/check_nikon_late_rec.py "$capture" --master "$master" --baseline "$control"
"$py" -m unittest discover -s tests -p test_nikon_late_rec.py
"$py" scripts/nikon_behavior.py matrix --build "$build"
```

Other schedules: normal, hold_wide, preview, late_short; simultaneous,
simultaneous_early, simultaneous_hold, simultaneous_preview and
simultaneous_third. Change depth to 8 independently. Omit baseline
for unpaired arms. The launcher includes a separate defaults guest;
the analyzer consumes only the subsequent record section. Compare
independent observer ELFs on initial hashes, schedule, DDC/event bytes,
TP, LN, PX, VF, FE, total classified bytes, consumer counts, status
and MOV bytes. The BY attribution split is intentionally not equal.
The 35/38 s pairs on both builds, C1.70 normal and hold at 10 and
35/38 at 8 match. No blanket claim of observer neutrality.

The documentary matrix exposes graph IDs under `model_compare_only`.
No permission or PC result is inferred from silence. Sibling cards
enter the rule map only when their graph nodes exist. No external
device report is used as execution evidence.

For the independent developer replays apply
[the selected-dump overlay](../../patches/nikon-late-dumps.patch)
after the observation overlay. Same build procedure, ELF SHA-256
`db585a7c29f67814b2e55c74473e92233f0e276ebc8c7e4b94e92353c8fd50e0`.
The change samples the union of the two published IDR candidate sets
(55, 115, 130, 145, 160, 175, 190); it does not change processing.
Repeat the 35/38 case, add `--developer "$board/qemu"` to the host check
and compare to the unextended lane observer. Each guest must replay
its own register/RAW fixtures, Y and C output hashes, and discriminate
the coefficient and swapped-RAW controls. A replay of an unrelated
developer output cannot supply a missing IIP read. The separate
60-sample [strict acceptance](nikon-fidelity.md#nikon-acceptance)
remains unchanged.

Both replay guests (9e807ca49bed / 9fb03d0ad0e4) match their respective
lane controls, including MOV hashes dee077301e2a / 4956904e2b6c.
All seven developer fixtures per guest reproduce with discriminating
controls. Only IDRs 1, 46, 61 (C1.70) and 1, 31, 46, 61 (C1.62)
join through to the published result. Both report `complete: false`.
The 3024 → 2016 counterfactual is tested with a second, witnessed
mask-2 clear, new snapshot, constructor, commit and stores; remove
any clear witness and the validator rejects it. It is not a guest result.

**Next discriminator:** identify the first missing frame-completion
event in the 10-bit hold between the last marked job and early STOP;
separately resolve which IIP input supplied the unjoined IDRs. No
inference of physical 10-bit encoding, actual N-Log or camera safety.

<!-- research-graph -->
```json
{
  "id":"exp.nikon-late-rec",
  "label":"Start after channel-8 commit and both modeled W8 planes",
  "anchor":"nikon-late-rec",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_late_rec.py","scripts/check_nikon_lane.py","scripts/check_nikon_w8_transition.py","scripts/check_nikon_fidelity.py","scripts/run_nikon_ddc.py","scripts/check_nikon_rec.py","scripts/check_nikon_color_fidelity.py","scripts/nikon_behavior.py"],
  "conditions":"Independent cold guests, 48 s, FHD30 Off, state plus read-only observers. Late simultaneous 8/10-bit controls on both builds; 8-bit hold on C1.70.",
  "limits":"Run status measures observation. Held 10-bit recording does not close; partial FE attribution; 81-coded MOV clock fails. No physical mode proof.",
  "nodes":[
    {"id":"condition.nikon-late-rec","label":"Synthetic card, HDMI sink and clocks. Actual state edges. Late closed arms require both staged ring pairs and disjoint active Y/C row spans, independently of pitch."},
    {"id":"claim.nikon-late-retain","label":"After 3024 commit and full Y/C writes, the 35 s stock START with STANDARD survives 80 active wide jobs and closes a MOV at 38 s, without exact PCM duration.","anchor":"nikon-late-matrix","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-late-simultaneous","label":"With lever and HPD at 22 s and keys at 35/38, both depths close a MOV: 80 active jobs at 3024 for 10-bit request and 2016 for 8-bit request.","anchor":"nikon-late-simultaneous","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-late-hold","label":"Early START held to a scheduled 38 s STOP remains active through a wide W8 commit and closes a MOV.","anchor":"nikon-late-matrix","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-late-eight","label":"In the 8-bit controls both late and held recordings stay narrow and close.","anchor":"nikon-late-matrix","builds":["C1.70"],"hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-late-all-idrs","label":"All six published IDR reads in the 35/38 s primary guests have matching contemporaneous W8 source attribution.","anchor":"nikon-late-pixels","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"question.nikon-late-drain","label":"What blocks further marked jobs and file completion in the 10-bit hold?","hypothesis":"open","evidence":["unverified"]}
  ],
  "edges":[
    ["claim.nikon-late-retain","depends_on","claim.nikon-lane-origin"],
    ["claim.nikon-late-simultaneous","limited_by","condition.nikon-late-rec"],
    ["claim.nikon-late-simultaneous","supports","claim.nikon-late-retain"],
    ["claim.nikon-late-retain","limited_by","condition.nikon-late-rec"],
    ["claim.nikon-late-retain","supports","question.nikon-active-w8-arbitration"],
    ["claim.nikon-late-hold","limited_by","condition.nikon-late-rec"],
    ["claim.nikon-late-eight","limited_by","condition.nikon-late-rec"],
    ["claim.nikon-late-all-idrs","depends_on","claim.nikon-late-retain"],
    ["question.nikon-late-drain","depends_on","claim.nikon-late-hold"]
  ]
}
```
