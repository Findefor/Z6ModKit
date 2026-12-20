# Video pipeline fidelity and stock recording transitions

<a id="nikon-fidelity"></a>
## Question, controls and scope

Does every published slice come from the newest completed W1 output?
Does a connected 10-bit request itself veto internal recording, or does
the selected tone reach an earlier, distinct decision? Predict an actual
read from the newest writer **and** the corresponding inverted generation
mark if fresh. Predict equal REC conditions for Off, N-Log and HLG if
only depth and sink matter. Both predictions fail in the tested model.

Offline only, unmodified EG at runtime base `10020000` (subtract for
file offsets), synthetic defaults, input keys, EDID and media as on the
[cold board](nikon-documented-behavior.md#nikon-cold). Same exclusions:
no camera, lower OPEN, forced admission, clock override, patched guest
returns or hardware conclusion. Exact masters below. Record the guest,
host teardown, media checks and hypotheses independently. No concatenation
of traces. The separate defaults guest creates inputs; only the second
guest can supply the evidence for its own recording.

Starting from `b4f4902` and reviewing main `b07f946`, use
[#50](avc-w8-unshifted.md) (`fecdbb9`) for FE polarity and real reads,
[#51](avc-skip-model.md) (`11e589b`) for model vs stock GOP and skip,
[#59](https://github.com/Findefor/Z6ModKit/blob/cb735a1b05850d4de58f5d4edcc0d32163ded541/docs/experiments/avc-observer-phase.md)
for scheduling controls, and #54 for the late edge, joint states and FAT.
Their older runs are not inputs to this timeline. The previously constant
scene could not distinguish a stale read from new, equal-valued pixels.

<a id="nikon-lineage"></a>
## One recording at a time: RAW12 → MIPU → W8 → IIP → W1 → AVC → MOV

FHD30 / HDMI depth 10 request / Off / STANDARD fixture. STANDARD here
is an input, not a converted preset observed by `state` or `plain`.
Only `fields` can verify both the live pointer and triplet. Movie lever at 20,
HPD at 22, REC buttons at 25 and 28 virtual seconds. The existing
[chart overlay](../../patches/iip-663416a2-bars.patch) encodes the FE ordinal
in eight 600-column bars in the 6064×4040 scene (1012/1480, second arm
XOR 255). Never use the developer counter, owner tag or reused address as
a substitute for the RAW ordinal. In the first C1.70 state run FE 1 is
develop 4. All 140 FE digests differ. Per FE: 3,459,520 bytes rendered;
all four mirror writes, one selected mirror, 3,435,200 read bytes compared,
no mismatch. Job: RAW12, pitch 3040, (4,4), 2014×1130. Hash register state
and both developer planes. MIPU logs successful 2014-byte row counts
(1130 Y, 565 C), base, ring and pitch. The model writes a byte prefix,
not a new 10- or 12-bit layout.

`check_nikon_fidelity.py` retains nanosecond events, addresses, last
observed writers, write/read digests, slice ordinal, PTS and edit visibility.
A full W1 write needs 1920-byte rows, 2,073,600 Y and 1,036,800 C.
Decode taps at (260+200i,525) with two separated levels, not a threshold
borrowed from another build. Blank or ambiguous is unknown. A last partial
overlap invalidates a match. Check slot writes before sync, successful AVC
plane reads, hashes of the actual slice bytes against the guest sample,
decoded I_PCM Y and interleaved C, complete skip/reference structure,
both FATs and FFmpeg output with and without the edit. PTS is in track
ticks, not virtual ns. These are model callback observations, not proof
of a complete physical DMA ownership protocol.

**C1.70, state, direct.** Times in virtual ns. Latest means latest observed
at the read. The selected writer must precede the read, not necessarily
the slot programming. Generation is independently marked.

| Sample | Latest FE / latest W1 | FE used | FE + develop | W8 Y | W1 Y/C | W1 completed | AVC read | Age ms |
| ---: | --- | ---: | ---: | --- | --- | ---: | ---: | ---: |
| 1 | 11 / 11 | 11 | 26282921000 | edb82c00 | 8d673000 / 8d872e00 | 26309287424 | 26315484152 | 6.197 |
| 16 | 26 / 26 | 26 | 26783471000 | ef5a6a00 | 906d1800 / 908d1600 | 26809837424 | 26816034152 | 6.197 |
| 31 | 41 / 40 | **4** | 26049331000 | ef5a6a00 | 8d9ac800 / 8dbac600 | 26075697424 | 27316584152 | 1240.887 |
| 46 | 56 / 56 | **48** | 27517597944 | ef5a6a00 | 8e9cc000 / 8ebcbe00 | 27543964368 | 27817094984 | 273.131 |

First coverage gap: turn 1 lacks a matching W8 store; during the coded
interval FE 17 is the first such W1 candidate in this run. Neither is
an identified repeat. First repeated decoded content: sample 2, **no**
AVC plane read, P_SKIP of sample 1. First demonstrated old IDR input
in this run: sample 31, already old at the slot→read boundary. Slot Y
was programmed at 27183423472; the last matching W1 was much earlier.
This does not isolate a defect to a producer, buffer manager or clock.
No additional repetition introduced by decoding. The 10-bit selector
does not establish the active W8 stride: 75 jobs at 2016, then 65 at
3024 after the stop/end sync. The first 3024 job is at 31854493000,
not in the 60 samples.

**Independent arms.** Each movie: 60 coded / 59 presented (sample 1
excluded), four distinct IDRs, 56 full skips, 96,096 stereo PCM frames.
Twelve published IDR pairs pass the polarity contrast, not just a file
hash change. W1 counts below are successful observed writes between the
first and last non-ending AVC sync; each was also fed to the separate
[host diagnostic](nikon-codec.md) and recovered exactly. Parentheses
count only the narrower same-generation attribution. No synthetic gap
filling or reconstruction of guest time. 339/339 verified host pictures;
this does not turn unassigned W1 inputs into fresh images.

| Build / stops | Published FE, direct and inverse | W1 direct / inverse (attributed) | Unpublished AVC outputs per arm |
| --- | --- | --- | --- |
| C1.70 state | 11, 26, 4, 48 | 54 (47) / 51 (45) | 0 |
| C1.70 plain | 13, 20, 43, 58 | 56 (49) / 58 (48) | 3 |
| C1.62 state | 13, 20, 43, 58 | 60 (54) / 60 (54) | 3 |
| C1.62 plain | No marked activity or extracted movie: direct twice, inverse once | — | unknown |

C1.70 state direct repeated with identical jobs, writes, reads, slice and
movie timeline, MOV SHA-256 `7793a635846dbb5d8c11e6b8d21ba9c6d028fc04e01b77699160a4e9cf981a95`.
In the plain C1.70 pair the fifth read is FE 16 versus unknown; it is
**not published**, nor are the next two skips. In the state C1.62 pair the
unpublished fifth read is FE 73. The plain observer still logs model events;
it has no extra state breakpoints. Same ELF, ten initial digests per pair,
same key schedule, HPD and 32 EDID reads. **Observer neutrality refuted.**
No REC diagnosis from the plain C1.62 negatives. Per-arm guest and host
checks PASS for the stated positives; complete frame provenance in the
unobserved intervals remains BLOCKED.

<a id="nikon-fields"></a>
### Denser observation: bind the selected preset without borrowing an earlier trace

Separate marked `fields` guests. This adds conversion stops to `state`.
C1.70 direct and inverse: **122** active conversions each with the actual
ordinary STANDARD pointer and converted 140/136/132. The same guest
passes stock intent→START→STOP, FAT, 60/59 and decoded slice checks.
Published generations **11, 26, unknown, 56**. Although W1 finishes only
6.111 ms before read 31, the W8 source is ED2AEC00, not either current
store (EDB82C00 or EF5A6A00). The observer attributes 2,703,639 bytes
to W3, 420,538 to W4 and 2,218,929 to unknown; **zero** to that
developer. Taps all zero in both polarities despite differing plane
hashes. This localizes an earlier gap at the W8 source selection in
these runs, not a generic explanation for the old IDR in `state`.

C1.62 direct and inverse: **124** active STANDARD conversions each, 60/59. Published
generations **14, unknown, 36, 59**. Read 16 of 9107E000 / 9127DE00
at 26,816 virtual ms (inverse 26,815) is all-zero Y and C and has **no previous measured
W1 writer**. A later write at 28,511 ms cannot explain it. The default
lineage check rejects it. Only the specific `--blank-control` checks
both zero hashes and absence of an overlapping writer and preserves
null generation, writer and age. Each dense pair passes inversion on the
other **three** published IDRs; this is not four successes. Host teardown **FAIL** (QMP reset
after VTIME-END) in these dense arms, separate from guest results.
No promotion of a missing writer to camera behavior.

`--developer` runs the [independent cold replay](nikon-color-fidelity.md#nikon-color-cold-replay)
on the very same log, job, register, RAW and developed plane digests;
the coefficient and adjacent-RAW negative controls must both discriminate.
C1.70 `state` direct and inverse: FE 4/11/26/48 → developer 7/14/29/51 → published
samples 31/1/16/46. In each C1.70 `fields` arm the very same **ordinal
selection** reaches only 1 and 16 via FE 11 and 26 respectively; no
substitution for an unobserved generation. This does not establish that
a named color preset caused all of those coefficients.

C1.62: the initial FE sample selection misses all four IDRs. In a separate
call-site build change **only the dump predicate** in `expeed6_mipu.c`
to 13/20/43/58 instead of 4/11/26/48. ELF SHA-256
`9e219c0e73ab3e62a1762dca9dd3413efaaee38cba57e962d7f8a0b2ee0c14ea`.
In the new `state` direct and inverse runs, FE 13/20/43/58 →
developer 16/23/46/61 → published 1/16/31/46. Each independently
replayed Y and C, both negatives discriminated, all four polarity
contrasts passed, and the jobs, W1 observations, reads and movie
match the corresponding original state arm. This is coverage of selected
IDRs, not proof of an exposure scale or a live log profile.

<a id="nikon-read-scope"></a>
### Which reads are outside the observer?

The original 4 MiB window accounts for 5,343,106 current tagged bytes
per published load but **not** 164,696 more. Do not equate W1's final
writer with the first consumer. In separate direct state runs, the
[call-site overlay](../../patches/nikon-read-scope.patch) assigns all nine
`iip_model.c` read sites to pixels, scale descriptor, grid or unit commands.
It counts host scratch copies separately. No additional read or changed
return value. On each build this second ELF reproduced its own base run's
jobs, write/read sequence, movie and slice timeline. All four published
IDRs in **each new run**: 5,343,106 guest pixel bytes inside, zero guest
pixel bytes outside; 32 scale + 163,864 grid + 800 command bytes outside.
5,442,816 successful scratch bytes before W1 and 3,110,400 during W1,
no invalid scratch read. The W3 evaluation populated a cached unit
(`w1<35<48<2d*`); W1 does not consume the W3 destination plane. Counts
are accesses, not unique bytes. This classification does not retroactively
instrument any older run.

Negative control: after STOP at pitch 3024, **1,157,452 actual pixel
accesses** per observed W1 evaluation escape the 4 MiB window. A marker
alone is insufficient. In two further direct runs widen **only**
`WATCH_SIZE` from 4u to 6u MiB in the call-site build. ELF
`0f095be73c0fd02fa72e57e7dc0796dae30509853a08f9fbba9a98fe4e2345e9`.
Outside pixel count drops to zero on all 128 / 123 observed W1 turns;
jobs, AVC reads, NALs, timeline and movie are unchanged per build. Of
the 59 / 46 extended turns, 45 / 28 meet the strict same-store, traffic
and marker check. 14 / 15 lack that store. The remaining three on
C1.62 (FE 107, 123, 147) are direct, not cached, with 164,256 outside
control bytes rather than 164,696. The strict cached signature does
not accept them. No claim that every address between row starts was
read, or that W8 carries additional bits. See also the independent
[IIP/JPEG packing controls](nikon-consumer.md); the physical format remains
unknown. No extrapolation to 10-bit AVC.

<a id="nikon-rec"></a>
## REC: earliest observed profile decision, not an upper admission denial

Separate original edge ELF, no bar or pixel overlay. Start at the classified
sink, not at a later missing MOV. On C1.70 all three `decision` boots have
sink class 1, 168C=1, ready virtual card (slot 5, 1,065,025,536 free),
live depth 16A5=0. Distinguish the requested profile itself from the first
downstream decision. After the report, message +8/+12 supplies key/value:
16A5→0, then 1688→1 for N-Log or 16BF→1 for HLG. Snapshot +3D/+3E/+3F;
the record's +1C prefix yields +2C/+30/+34 = 1/log/hlg.
Immediately before the tone branch R4:R5 is 1:0 for each. The first
observed change of that pair survives the +A8 check (zero) and STRD.
Live 1906 and snapshot+168 are both zero, **not** the profile mask.

| Runtime Thumb point / RAM | C1.70 | C1.62 |
| --- | --- | --- |
| Test / after masks | 10459bb2 / 10459bd4 | 10458cde / 10458d00 |
| Commit pair / data | 10459e28 / c188aba8 | 10458f54 / c188a708 |
| After LDRB / REC condition return | 1045b8d2 / 1024727e | 1045a9fe / 10247142 |
| Command / queue / callback | 10247314 / 103f40de / 103f176a | 102471d8 / 103f5802 / 103f2e8e |
| Intent / transition | 103ec07c / 103ec0ac | 103ed7a0 / 103ed7d0 |

At the REC key, busy=0, derived, permission and allowed each 1, precheck
0. Match the committed address and pair to the **probe** at the REC
read. The guest uses `LDRB R0,[R4]` (1045b8d0 / 1045a9fc). The
caller (10247270 / 10247134) passes R3=0, takes only the scalar from
[SP]. The separate +4 read is conditional on a non-null second output.
Off has cache **(1,0)**, REC result **1**, executes
the command, queues the Thumb callback, reaches intent and transition 1,
upper request, admission 1, successful START and STOP, closed and checked
60/59 MOV. N-Log cache **(0,0x200)**, HLG **(0,0x400)**;
REC result **0** at both presses for each profile;
no command, intent, upper request or file. The masks are the second word,
not a return status from START. A separate C1.70 `rec` tripod on the
fidelity ELF without scene tags agrees. It is not a one-factor comparison
against the edge ELF.

C1.62 full decision: Off and HLG PASS. N-Log producer PASS (two
commits of 0/512), REC-consumer join **BLOCKED**: both scheduled presses
and releases but no observed stock key/condition/result. Same negative
on repeat and with presses delayed to 26/29. The strict route rejects
these traces. On the **same edge ELF with fewer stops**, a distinct
`rec` N-Log guest returns scalar 0 with observed cache 0:512 at both keys. Matching reduced Off
and HLG guests show 1:0 with 60/59 closure and 0:1024 twice with no
intent, respectively. No cross-run join.
Isolated original Thumb block on each master, separately seeded 1:0,
+A8=0: log/hlg 0/0→1:0, 1/0→0:512, 0/1→0:1024, 1/1→0:512;
2/0 and 0/2 keep 1:0. These six controls per build test equality and
precedence, not UI legality or a boot. A further isolated replay on
each build counts original reads for each of those three ordinary
pairs plus 256:512 and 1:1024. With R5 null, read just byte 0 (256
therefore yields 0); with the optional output address, also read the
word at +4. The extra mask never changes the scalar in these controls.

<a id="nikon-rec-timing"></a>
### Timing, card and clocks (C1.70 unless marked)

Unmarked fidelity ELF, `rec` observer. All guests keep HPD at 22.
Stock event prefix → result; absence of the next callback is not an
explicit error. No claim that every tested input is a supported mode.

| Lever / REC s | One change or contrast | Observation |
| --- | --- | --- |
| 20 / 25,28 | 8-bit Off instead of 10 | same 1:0, closed 60 |
| 20 / 25,28 | absent card, 10 Off | slot 1/zero free, two 0:1, no intent |
| 21 / 25,28 | move the lever by +1 s; still **before** HPD | no observed key or intent |
| 23 / 25,28 | HPD now before lever, Off and separate N-Log | no observed key or intent |
| 23 / 26,29 | delay REC after the late lever, Off | still no observed key or intent |
| 20 / 26,29 | later REC pair, Off | closed 30 |
| 20 / 21,28 | earlier first REC, Off | request through STOP; completion unobserved by 34 and separately by 42 s |
| 18 / 21,28 | earlier lever vs preceding arm | intent before sink classification, closed 180 |
| 16,18,20 / 25,28 | two extra lever changes | closed 63/62, **clock FAIL** |
| 16,18,20 / 25,28.5 | STOP +0.5 s | closed 78/77, **clock FAIL** |
| 20 / 25,28.5 | same buttons without extra lever cycle | closed 75/74, clock PASS |
| 16,18,20 / 25,29 | only STOP one second later | closed 93/92, **clock FAIL** |

Lever order alone cannot explain this: a 1 s lead did not reproduce
the 2 s lead. The 63-sample movie and video report 63063/30000 s, sound is
100896/48000 s. With 93 samples: 93093/30000 vs 148944/48000 s.
At 78 samples, 78078/30000 vs 124920/48000 s. Exact delta
**−24/5 PCM frames** in each. The `sowt` sample-to-chunk tables have
4, 5 or 6 full chunks of 24,024 frames and a final **4,800**, not
4,804.8. The 75-sample contrast has exactly five full chunks. A
separate C1.62 cycle at 25/28 closes 60/59 with 96,096 frames, PASS. No clock rounding
waiver. Not the [Dec 18 host ZRV timeline issue](zrv-export-manifest.md#local-fix-for-the-dec-18-streaming-pcm-timeline).
No inference about real audio sync from synthetic silence.

Single-lever C1.70 controls, moving **only** the second REC:
28.12 and 28.17→60, 28.42→75, exact. 28.23→69, 110,504 PCM frames
including 14,408 in the last chunk instead of 14,414.4 (**FAIL**).
At 28.33→72 the final chunk has 19,216, not 19,219.2 (115,312
total, **FAIL**). C1.62 at 28.23 also yields 69/68 with 110,504 and
14,408 in the last chunk (**FAIL**, −6.4). The check uses exact rational
ticks, not a rounded duration reported by a player.
Thus the extra lever changes are not necessary for a clock mismatch,
nor does the tail always use a flat 1,600 frames per picture.
For remainder r after groups of 15, one competing model consistent
with these observations is `8 × floor((r × 1001 × 48000 / 30000) / 8)`.
This is a numerical discriminator, not a proven rounding operation.
It predicts 9,608 (not 9,600) for a six-picture remainder.
An attempted six-picture control at 28.63 yields 81 non-ending
AVC syncs on **both** builds, but only 75 published pictures and
120,120 PCM frames, PASS. Likewise, C1.70 28.17 produces 66 syncs
but 60 samples. A counter difference of six is not a six-picture
last chunk. These unmarked timing runs do not identify omitted slices.

The prospective test with lever changes at 16/18/20 and REC at
25/28.12 (`cycle_12`) does have a six-picture remainder. Independently
on **each build**: 66 non-ending syncs, 66 coded, 65 presented,
`stsc` = (1,24024,1), (5,9608,1). Total 105,704 vs 105,705.6 PCM
frames (strict clock **FAIL**, −8/5; host PASS). The measured 9,608
supports the prediction over 9,600; it does not identify the code
that sizes the final chunk.

<a id="nikon-acceptance"></a>
## Acceptance correction against `ed0ad8e`

The old checks did **not** by themselves establish complete coverage.
In the public N-Log fixture, deleting the first zero return before the
next press still yielded two decisions: the validator compared the value
of the next event without distinguishing its tag. A state pair missing
the second arm's generation at sample 31 still reported three matches.
An empty developer fixture list with a matching log digest returned an
empty join. These are validator failures, not new camera observations.

- REC now binds each condition to one matching integer result before
  the next key or end, rejecting orphan, repeated and out-of-order events.
  A STOP key without a condition does not require an invented result.
  Both probe sets use the same check. All 39 archived decision sequences
  under test agree with the prior code on intact inputs. Replaying the original captures:
  C1.70 full and reduced, C1.62 reduced, each Off/N-Log/HLG tripod PASS
  (one 1, two 0s, two 0s respectively). C1.62 full Off/HLG PASS;
  original N-Log, repeat and delayed keys still **producer only**.
- State polarity and developer checks independently require 60 ordered
  samples, four distinct attributed IDRs at 1/16/31/46, and complete
  matches. `--strict-state` requires **both** checks on both guests.
  PASS for the original C1.70 pair and the C1.62 alternate dump pair:
  4/4 inversions per pair and 4/4 developer replays per arm. The first
  C1.62 dump selection passes inversion alone but fails strict replay,
  as predicted. Never supply a different guest's snapshots.
- Separate `fields` pairs: 3/4 inversions on each build; developer joins
  2/4 on C1.70 and 0/4 on C1.62 with the explicit blank control.
  Partial coverage is not a state PASS. The host quit failures stand.

Independent Astra xHigh acceptance: PASS for this correction on both builds.
The corrected checks preserve the scope of the original evidence.

<a id="nikon-replay"></a>
## Reproduce privately

Use the [pinned Linux recipe and capture mounts](nikon-documented-behavior.md#nikon-cold)
(410-package list digest reproduced). Keep the original edge volume.
For the pixel variant start from a **fresh** `board --edge` export of
[abaeyens main at 663416a2](https://github.com/abaeyens/qemu-expeed/tree/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu)
and the same QEMU 9.1.0 tree. The [fidelity](../../patches/nikon-fidelity.patch)
and [read-site](../../patches/nikon-read-scope.patch) model patches
(Z6ModKit, 20 December 2026) retain the upstream copyright (c) 2026
Arne Baeyens and [GPL-2.0-or-later](../../patches/COPYING) terms.
No guest code included.

```sh
for suffix in phase-y chroma live-row w8-row bars input; do
  patch -F0 -p1 -d "$board" < "patches/iip-663416a2-$suffix.patch"
done
git show cb735a1b05850d4de58f5d4edcc0d32163ded541:patches/qemu-9.1-avc-observer.patch > "$board/observer.patch"
# Install board sources in a separate QEMU build as in the cold recipe.
# In that Linux build, after apply_and_build.sh, with /board and /patches read-only:
cd /opt/qemu-9.1.0
patch -F0 -p1 < /board/observer.patch
patch -F0 -p1 < /patches/nikon-fidelity.patch
# Only in an additional independent build:
# patch -F0 -p1 < /patches/nikon-read-scope.patch
ninja -C build -j5 qemu-system-arm
sha256sum build/qemu-system-arm
```

Measured ELF SHA-256 (record actual local hashes even for a fresh build):
edge `bfbfbd9359a644a5002ddf566ef23bb47f8c2f90740c72bd4cb3898c8a39530a`;
fidelity `bf7d0e2dd8a624f0c53dbf3acff18011e93f180e7bbe999e3fcdcf283a8de5ae`;
site census `0253a5b0ee4d5f69d61d7eec00344284656ae07f198a932c1ed0b27e41d61e29`.
Keep the model clock unchanged; do not set LAB_LATE_CLOCK.
Use the isolated cold capture command with a **new** out directory and
redirect to sibling `"$out.log"` instead of inside the guest. Keep the
capture exit status. For A add Docker environment
`-e LAB_BARS=1 -e LAB_BYTES=1 -e LAB_FIXTURE=1 -e LAB_W1=1`,
or replace 1 with invert **only** on LAB_BARS. Use `--arm late --observer state`
or `plain` (use `fields` for the extra preset probes). For D omit those variables, use `--arm late --observer decision`
or `rec`, `--tone off|nlog|hlg`, optionally `--medium absent`, `--depth 8`
or a named `--schedule` from the launcher. Only the extended `rec_21`
replicate uses `--end-at 42`.

```sh
"$py" scripts/check_nikon_fidelity.py "$direct" --pair "$inverse" --developer "$board/qemu" --strict-state
"$py" scripts/check_nikon_fidelity.py "$direct" --pair "$inverse" --diagnostic "$new_host_mov"
"$py" scripts/check_nikon_fidelity.py "$direct" --pair "$plain"
"$py" scripts/check_nikon_fidelity.py "$scoped" --require-scope
"$py" scripts/check_nikon_fidelity.py "$dense170" --developer "$board/qemu" --pair "$dense170_inverse"
"$py" scripts/check_nikon_fidelity.py "$dense162" --developer "$board/qemu" --blank-control
"$py" scripts/check_nikon_rec.py "$decision" --tripod "$log_arm" "$hlg_arm" --master "$master"
"$py" scripts/check_nikon_rec.py "$no_key_log_162" --no-key-control
```

The documentary differentials expose two partial `hdmi.log` arms per
build. The fingerprint and graph claim must match. Only the card
effect is compared: not ISO, routing, physical sink behavior or a
new exact rule confirmation. The checkers output private JSON, including unsuccessful conditions. Require
the requested route and inspect the nested media status. Do not publish
captures, inputs, register dumps, decoded images or local logs. Next:
identify the programmed slot's queue owner, distinguish lost key delivery
from a failed condition, and trace the native final chunk size calculation.

Independent Astra xHigh review of the scoped findings passed after
correcting the scalar REC interpretation and unsigned post offset.
It does not turn the blocked observations or negative media controls
into positive results. Hardware NO-GO; no PR merge.

<details>
<summary>Evidence graph · cold frame identity and stock REC control</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-fidelity",
  "label":"Same-guest generation, published slices and stock REC profile masks",
  "anchor":"nikon-fidelity",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_fidelity.py","scripts/check_nikon_rec.py","scripts/check_nikon_color_fidelity.py","scripts/nikon_differentials.py","scripts/run_nikon_ddc.py","scripts/check_nikon_cold.py","scripts/check_w8_input_bytes.py","scripts/check_w8_pixel_audit.py","scripts/w8_recorded_mov.py","scripts/nikon_codec.py","scripts/nikon_behavior.py"],
  "conditions":"PASS for marked state-pair publication and the isolated original tone branch per master. Separate reduced, timing, call-site and host controls; never join partial traces.",
  "limits":"Observer sensitive. C1.62 full N-Log REC key absent. PCM mismatch on both builds with 66 and 69 coded samples. No continuous generation coverage, physical timing, 10-bit encoding, or proof of a whole manual rule.",
  "nodes":[
    {"id":"condition.nikon-capture-scope","label":"Synthetic FE and sink; instrumented model counts last observed writes and callback reads only."},
    {"id":"condition.nikon-strict-acceptance","anchor":"nikon-acceptance","label":"Require per-key typed returns; state polarity and same-guest developer joins each cover all four published IDRs per arm. Partial fields traces are not state passes."},
    {"id":"object.nikon-rec-test","label":"Original profile test before mask materialization","space":"runtime-code","addresses":{"C1.70":"0x10459BB2","C1.62":"0x10458CDE"}},
    {"id":"object.nikon-rec-return","label":"REC condition after cache read","space":"runtime-code","addresses":{"C1.70":"0x1024727E","C1.62":"0x10247142"}},
    {"id":"claim.nikon-fidelity","label":"In each marked state run all four published IDRs have contemporaneous read witnesses, including at least one older W1 generation. P_SKIP performs no plane read.","anchor":"nikon-lineage","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-read-scope","label":"Separate call-site runs classify all 164696 outside bytes at published IDR writers as scale, grid and commands, not pixel rows.","anchor":"nikon-read-scope","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-idr-replay","label":"A selected state pair per build replays the developer Y and C of each published IDR from same-run RAW and register inputs.","anchor":"nikon-fields","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-fields-lineage","label":"A marked fields guest observes the ordinary STANDARD preset during recording but a published IDR lacks same-generation input attribution.","anchor":"nikon-fields","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-rec-mask","label":"The original profile block maps Off, N-Log and HLG flags to 1:0, 0:512 and 0:1024. C1.70 full REC join; C1.62 full N-Log producer only, separate reduced consumer.","anchor":"nikon-rec","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-cycle-exact","label":"A closed recorded movie implies identical PCM and video duration in the lever and STOP timing controls.","anchor":"nikon-rec-timing","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-w1-age","label":"Which slot owner and refill event select the old W1 pair at a later IDR?","evidence":["unverified"],"hypothesis":"open"},
    {"id":"question.nikon-rec-delivery","label":"Which input path suppresses the key handler when the REC condition is never evaluated?","evidence":["unverified"],"hypothesis":"open"},
    {"id":"question.nikon-cycle-clock","label":"Where is the last PCM chunk length chosen for a partial 15-picture group?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.nikon-fidelity","depends_on","claim.nikon-cold-join"],
    ["claim.nikon-fidelity","depends_on","claim.avc-skip-published"],
    ["claim.nikon-fidelity","depends_on","claim.avc-w8-cached-reader"],
    ["claim.nikon-idr-replay","depends_on","claim.nikon-fidelity"],
    ["claim.nikon-idr-replay","depends_on","claim.nikon-cold-develop-replay"],
    ["claim.nikon-idr-replay","limited_by","condition.nikon-capture-scope"],
    ["claim.nikon-fields-lineage","depends_on","claim.nikon-cold-develop-replay"],
    ["claim.nikon-fields-lineage","limited_by","condition.nikon-capture-scope"],
    ["claim.nikon-read-scope","depends_on","claim.nikon-fidelity"],
    ["claim.nikon-read-scope","limited_by","condition.nikon-capture-scope"],
    ["claim.nikon-fidelity","limited_by","condition.nikon-capture-scope"],
    ["claim.nikon-fidelity","limited_by","condition.nikon-strict-acceptance"],
    ["claim.nikon-idr-replay","limited_by","condition.nikon-strict-acceptance"],
    ["claim.nikon-rec-mask","limited_by","condition.nikon-strict-acceptance"],
    ["claim.nikon-rec-mask","depends_on","object.nikon-rec-test"],
    ["claim.nikon-rec-mask","depends_on","object.nikon-rec-return"],
    ["claim.nikon-rec-mask","depends_on","claim.nikon-ddc"],
    ["claim.nikon-rec-mask","limited_by","condition.nikon-capture-scope"],
    ["claim.nikon-cycle-exact","depends_on","claim.nikon-cold-file"],
    ["question.nikon-cycle-clock","depends_on","claim.nikon-cycle-exact"],
    ["question.nikon-w1-age","depends_on","claim.nikon-fidelity"],
    ["question.nikon-w1-age","depends_on","question.avc-w8-row-selection"],
    ["question.nikon-rec-delivery","depends_on","claim.nikon-rec-mask"]
  ]
}
```

</details>
