<a id="nikon-session"></a>
# Stage 43 · A guest-side switch for mode-10 N-Log

**Function and publication PASS on C1.70 and C1.62 in QEMU.** One
modified Nikon function, legacy CFG injector absent, no HDMI, three
confirmed sources accounting for 44 of 59 presentations per M1 MOV.
**Not continuous. Not stock firmware.** The baseline recording is FHD
1920×1080 at 30000/1001, High, 8-bit 4:2:0. Mode **10** is a graph
number. The [stage-42 D](nikon-direct.md#direct-input) contrast was a
repeated host input. Here the guest itself keeps the measured model
profile through reconstruction. No physical device, firmware file
change, installable output or hardware inference.

<a id="session-branch"></a>
## Separate installation, one user choice and real execution

`static`, `emulated` · private EG1850, Thumb, virtual base 10020000h.
[Original writers and readers](nikon-session-origin.md#origin-path):
the last **observed** writer of the ordinary word at +46Ch is not
always the same. F1 uses history; later factories take the property
path. Intervene **after** both, immediately before R6 becomes the
live frame link at +144h. No frame ordinal, pointer identity, FE,
elapsed time or accepted-START signal participates in the decision.

| One affected function | C1.70 | C1.62 |
|---|---|---|
| Entry / instruction under test (virtual hex) | 103215BC / 103217EA | 10320C48 / 10320E76 |
| Displaced word (file offset) | 3017EA | 300E76 |
| Stock link / following compare | 103217EE / 103217F2 | 10320E7A / 10320E7E |

* [One observer](../../scripts/relink_nikon_session.py), including CPU1
  matrix writes. The old writing block is absent, not a call to D with
  an Off argument. The new observer reads state at instruction boundaries;
  it does not fill configurations or return a forced function value.
  Defaults run stock. Observed defaults factories and refreshes
  use only graph 2, without HPD input. At record boot IN43 checks the master and empty
  synthetic spacer. In M only, it relocates one arithmetic instruction
  to a 132-byte extension in that spacer, redirects four live bytes
  and hashes the entire EG before/after, also excluding exactly those
  four bytes. Compare against separately computed digests in
  [the checker](../../scripts/check_nikon_session.py). No execution is
  inferred from an install hash.
* SW43 sets a byte at 1001F100h once before execution. **K** has
  the same choice set as M1, but no redirect. The guest tests it,
  both mode fields, sink, live 3300/1688/16BF, mask 1, FHD dimensions,
  ordinary +46Ch word and +2CE5 eligibility. Only the matching case
  stores 1 at +46Eh; otherwise **no** selector store. It replays the
  displaced arithmetic; the original link and compare execute.
  In isolation, run the real word, link and compare with and without
  the branch. Both builds pass the positive and 18 negative controls
  each (including HLG, other graphs, active sink, dimensions, nonzero
  log). Compare R0–R12, flags and every write. These are synthetic
  inputs, not full HLG or photo sessions.
* Bind ordered FW43 entry, choice, optional store and continuation
  to CPU0, frame object, ordinal, CFG, mask, dimensions, register
  context, original link and both consumers. Count unconsumed
  constructions, skipped setups and in-flight teardown separately.
  F1 already sets the profile **before** accepted START. The ordinary
  and log reference predictions reused by the checker are the A and D
  *expected words*, not host actions.
* [Independent reference](nikon-direct.md#direct-rebuild): verify each
  register image, all six padded RGB tables against the build's ROM,
  R0/G0/B0 as used by the model, both CPU1 matrix writers and all ten
  words, RGGB, offsets, Y2Y/Y2C and weights (256,0). Re-read the typed
  history, both admission checks, phases, keys, job-9 installation and
  uninterrupted registration. One HPD-low sham, sink zero, effective
  3300/1688/16BF zero; no HPD-high, attach or mode 21 on the recording
  route. Saved HDMI depth 10 / N-Log is constant across the experiment.

<a id="session-card"></a>
## One original closed guest file, not a union of boots

The [media checker](../../scripts/check_nikon_session_media.py) follows
the original command order and bank program times, actual Y and C
loads, VCL hashes, moov and close events, FAT chain, stored samples,
edits and independent FFmpeg NV12 frame hashes with edits both disabled
and enabled. For each credited source: post-admission RAW12, measured
job, exact independent regeneration of RAW and both model planes, both
W8 stores (3,390 rows), 75,090 actual IIP reads with no mixed owner,
matching complete W1 and encoder bytes before the manual STOP. A
recycled address, last W1 candidate, DI tap or valid MOV alone cannot
supply this proof. No replay bytes enter a recording.

| Trial | C1.70 | C1.62 |
|---|---|---|
| A stock, choice 0 | Off 77 jobs, 4 visible sources / 59 shows | Off 78, 3 / 44 |
| K stock, choice 1 | identical to A | identical to A |
| M0 modified, choice 0 | Off 78, 3 / 44 | Off 78, 3 / 44 |
| M1 modified, choice 1 | N-Log 78, **3 / 44** | N-Log 78, **3 / 44** |

Each row per build: separate cold pair, 60 coded / 59 shown, 4 loads
and 56 P_SKIP. Pairs in the table are distinct verified FE sources /
presentations attributed to those sources. A/K MOV and event ledgers
agree byte for byte within a build. **M0 passes the Off control, not
schedule identity.** At equal RAW hashes, both MIPU planes match A on
all 77 common inputs on C1.70 and 78 on C1.62. Relative to A, accepted
START moves +80,744 / −822,216 ns respectively. On C1.70 A has FE13,
20, 43 and 58, while M0 has the same *indices* as M1 and a mixed
second IDR. On C1.62 A and M0 have three byte-identical proven inputs
but different uncredited second IDRs. No claim that extra instructions
are timing-neutral.

Each M1: one redirect, one initial choice, **zero legacy DR42
events** (not an independent count of all possible external writes;
see [meter correction](nikon-ownership44.md#ownership44-meter)), 965 observed guest choice reads (204 mode 2, 678 mode 29,
83 mode 10), 882 no-store branches, 83 stores, 70 before the STOP
key. In M0 the 964 reads all take no-store, including the 83 mode-10
entries. A/K execute neither extension nor store. Mode-2 and mode-29
coverage tests these invocations, not full still capture or every preview
mode. All 83 mode-10 entries in M1 pass the same context test: history
once, 82 property paths, 82 narrow reads, 77 wide, F2–6 narrow
only. F83 not consumed. **Do not cut at STOP or stream_end** when
counting: the last in-flight refresh can finish after release. Through
the original finished event 68 refreshes, 63 initializations including
F1 then F7, with CPU1 matrices matched to each setup. 78 developed jobs
checked, not 78 file sources. Repeating C1.70 M1 from cold reproduces
the entire MOV byte for byte, with its own trace and FAT.

| M1 (either build) | queue packet | load vs latest FE | shows | age ms, 170 / 162 |
|---|---:|---|---:|---|
| sample 1 | 3 | 14 / 14 | 14 | 31.792 / 32.757 |
| 16 | 18 | mixed / 29 | 15 excluded | unknown |
| 31 | 33 | 36 / 44 | 15 | 298.752 / 299.717 |
| 46 | 48 | 59 / 59 | 15 | 31.792 / 32.757 |

The first IDR is hidden but its decoded picture is repeated visibly.
Only **2/4** loads are proven newest. The first continuity failure
is sample 2 (P_SKIP). Baseline video and 96,096 stereo PCM frames
span 2.002 s; PCM bytes verified independently, **scene sync unknown**.
CTTS covers only 20/60 positions with explicit zeros; reported
DTS=PTS elsewhere uses the decoder's zero extension, not stored zeros.
No audio or timing edits.

<a id="session-return"></a>
## Two real START/STOP cycles, one installation

**Changing the wrong copy fails.** M2 changes the boot-window byte
at 41 s after file one closes. SW43 reports 1 → 0 but the next guest
load **still reads 1**. On C1.70 / C1.62 respectively, 56 / 53 new
stores and 50 / 48 N-Log jobs. Both STARTs accepted. C1.70 emits
33 VCLs for clip two but reaches only phase 5, with no second
fs_close, moov or closed FAT entry by 48 s (**BLOCKED**). C1.62
closes 30/29 coded/shown. FE92 accounts for 14 N-Log shows; **15
further shows** use the first movie's mixed W1 (develop 31, written
36.810649632 s, read again 44.825163944 s). No single FE credited
for that IDR. Count both profile and old-surface failures.

**M2L** changes just the choice through the live CPU0 mapping at
the existing phase-7 stop. One 1 → 0 input with readback, after
close and registration release, before the next START. No cache
clear, reboot, reinstall or per-call host write. In particular
on C1.70: close 38.560412696 s → switch 38.737617304 → second
accepted START 43.915210496 → key 45.003576176. All 159 reads
now see zero, including 56 target factories. All 49 jobs are Off
but the same second publication barrier remains. Test **M2E**
with only the second manual STOP moved from 45 to 44.92 s, to
test two complete GOPs without trimming, padding or forcing drain.

On C1.70 **M2E passes the complete two-file test**. Same first
movie, same second START, key 44.920318816, second close 45.521925200.
All 229 later choice reads zero (53 mode-10 entries), zero selector
stores. All 46 jobs Off, both matrices, banks and exposure 16.765,
green 4102. Each of the two second-clip loads is independently owned:
FE82 at 44.299203872 (14 visible shows) and FE105 at 44.799753872
(15). Second file 30 coded / 29 shown, 48,048 stereo frames, no
unattributed image. A contrast in manual key timing, **not** a
general repair of finalization.

C1.62 **M2L**: first close 38.552778888, live switch 38.728232856,
second START 43.939102624, key 45.000653008, close 45.544815376.
228 guest reads of zero, 53 mode-10 entries, no selector store.
48 Off jobs, exposure 1, green 4102. FE92 supplies 14 visible
shows. The load at 44.823540776 no longer matches an old W1: it
matches develop 110 at 44.818405152 in this clip, but **8 mixed
rows** include earlier W3, W4 dev107 and 1,014,012 unseen bytes.
No attribution for the other 15 shows. The profile returns to Off;
absence of carry in every picture is **BLOCKED**, not PASS.

M2E on C1.62 gives the **same second MOV bytes**. Here the last
CPU0 RGB init before finished (44.925810944 vs 44.925904880)
has a CPU1 response just **after** it. Do not lose that response:
bind all ten writes (44.927110408–44.927111040) and the table call
before the next refresh (44.958166744). Keep the original CPU0
cutoff, exact one-to-one pairing and manual STOP exclusion intact.

**M2S**: move both second keys 0.5 s earlier than M2E (41.50,
44.42); preserve the 2.92 s key interval. Does changing the preview
interval change the packet-18 owner without changing the profile?

It changes the **owner**, not the failed proof. Second accepted
START shifts by only −0.297 / −1.429 ms vs M2E, not by half a
second. In both 30/29 second files packet 18 is now submitted in
phase 4 after finished, rather than in phase 3. FE104 / FE98 are
read after the manual key and **excluded**. On C1.70 FE89 gives
14 confirmed Off shows. On C1.62 even sample 1 mixes nine rows,
so zero shows qualify. All 45 / 47 jobs are Off. This control
fails the pre-STOP requirement; neither file qualifies as a clean
M2. No combination of different clips is counted as a pass.

In all eight pairs the first closed file matches M1 byte for byte
within build. The phase-7 runs restore the full Off fingerprint and
the observed Off exposure on **both** builds, not a proof of
an empty pipeline. On each closed second file the PCM clock passes
(48,048 stereo frames); physical audio/scene sync is unverified.
All 21 complete defaults/record pairs have separate host exit 0/0
evidence. The aborted per-input attempt is additional, not a pass.

<a id="session-motion"></a>
## More visible generations, not a continuous sequence

**Do not count DI.** In [the historical controls](nikon-direct.md#direct-card)
the first unresolved load already has mixed provenance at IIP. In
each case 75,090 reads, no matching same-develop store. Bucket sizes
are bytes; the unknown cases are not assigned to a nearby RAW.

| Baseline | Packet / develop | Y base (hex) | Mixed rows | Previous coverage |
|---|---|---|---:|---|
| 170D | 18 / 31 | ED0EAC00 | 7 | W3 including dev29/28; 1,369,809 unseen |
| 162D | 48 / 59 | CFDD2200 | 10 | W4 dev58/56, W2 dev27, W3 |
| 162A Off | 18 / 31 | D00D6600 | 8 | W3, W4 dev28; 1,014,012 unseen |

The new M1 sample 16 also lacks a single owner: packet 18,
develop 31, **8 / 4** mixed rows (170 / 162). Neither the signal
nor the N-Log transform is necessary for this failure. This does
not decide whether descriptor timing or a modeled completion is
at fault.

Change **only** the runtime encoder option from baseline M0/M1 to
V0/V1: [existing per-input encoder](nikon-native-avc.md), no address
correction or other historical timing intervention. Actual paired
loads plus verified VCL and independent decode, **60/60**, no P_SKIP.
Each file: 60 IDRs, STSS still only 1/16/31/46; 59 visible, same
partial CTTS and PCM clock as above. FHD 30000/1001, 8-bit 4:2:0,
but the diagnostic SPS is **244 (High 4:4:4 Intra)**, not the
baseline High target. No new physical codec inference.

| Trial | Verified inputs / 60 | Visible distinct FE / credited shows | Newest RAW / 60 (visible / 59) | Verified RAW age ms | Δ key / finished ns |
|---|---:|---:|---:|---|---|
| 170 V0 Off | 40 | 38 / 39 | 9 (8) | 32.158–1433.646 | +72160 / 0 |
| 170 V1 retry | 40 | **39 / 39** | 10 (9) | 31.779–1333.196 | −5720 / +391088 |
| 162 V0 Off | 41 | 39 / 40 | 9 (8) | 33.169–1434.657 | −94336 / +203256 |
| 162 V1 | 39 | **38 / 38** | 9 (8) | 32.757–1033.857 | +14960 / +191912 |

Per build relative to the corresponding M run, identical accepted
START and first load times, 78 jobs with the expected profile.
C1.70 V1 first attempt **BLOCKED** (wall timeout before final
pause, retained, no credit); V1 retry is a separate cold run.
For all complete arms the coded sequence already reverses at
**sample 2**: packets 3,1,2 begin FE14 (latest 14) → FE4 (latest 15).
The edit hides sample 1. Sample 3 is mixed except on 162 V0, where it
jumps to FE13. Longest consecutive stretch: **2** coded, **2**
presented. More than four distinct visible N-Log sources **PASS**;
strict continuity **FAIL** on both. No sorting into a synthetic film.

One-based coded positions. All loads 52–60 are after the manual key
and excluded **even if** resolved. These categories overlap.

| Trial | Mixed | No W1 writer | Repeated verified FE at sample |
|---|---|---|---|
| 170 V0 | 3,4,11,15,16,23,27,28,35,40,51,59 | — | FE18 at 47 |
| 170 V1 retry | 3,11,15,16,23,28,39,47,51,52,59 | 27,35 | FE14 at 40 (first coded occurrence edited out) |
| 162 V0 | 4,15,27,28,35,51 | 11,16,23,39,52 | FE14 at 40, FE18 at 47 |
| 162 V1 | 3,4,11,15,16,23,27,35,39,40,47,51,52 | — | — |

<a id="session-raw"></a>
## Separate input and processing

Compare M0 → M1. The setting differs before F1, the first targeted
guest-side change is the store before F1's link. The original
consumer goes from clear to copy, changing the first settings pair
from 0/0 to 1/0, table pointer and matrices. Both the upload and
the **first** measured RAW difference precede accepted START. This
is not an experiment holding exposure fixed during recording.

| FE1 | C1.70 M0 → M1 | C1.62 M0 → M1 |
|---|---|---|
| FE time relative to START (ms) | −85.193 → −84.235 | −86.573 → −86.544 |
| Model exposure | 16.765 → 2.095 | 1 → 1 |
| Green pair | 4102/4102 → 4103/4103 | 4102/4102 → 4103/4103 |

No common RAW hash in either M0/M1 pair. [Cross replay](../../scripts/check_nikon_session_compare.py)
uses FE14 from each recording with both measured register images.
Both diagonals reproduce the observed Y and C exactly. Compare
**across each row**, not diagonally, for the effect of processing alone.
Single scale, no LUT, no feedback into a guest. FE14 RAW12 differs
at 2,070,170 sites on C1.70 (max 3362) and 420,856 on C1.62 (max 1).
Mean absolute Y/Cb/Cr differences in 8-bit codes with fixed input:

| Source RAW | C1.70 | C1.62 |
|---|---|---|
| M0 | 13.56 / 3.45 / 4.20 | 22.80 / 24.34 / 18.53 |
| M1 | 24.32 / 18.54 / 11.70 | 22.75 / 24.34 / 18.53 |

On C1.70 with Off processing, Y exceeded 255 before clamp in
405,019 / 66,793 blocks (M0 / M1 RAW); 1,620,260 / 384,028 final
Y samples equal 255. Cb exceeded 255 in 33,796 / 35,066 blocks;
Cr did not. No such overflows with log processing or on C1.62 in
these controls. This does **not** recover clipped sensor data or
establish extra dynamic range.

## Next discriminating observation

Trace the original command's intended presentation identity at
enqueue vs programming and actual read for the **first triple**,
on both builds. Determine whether FE14 → FE4 is deliberate coding
order with an unmodeled reorder step or an earlier ownership error.
Compare the mixed third input with the resolved 162 V0 counterexample.
Do not infer presentation from 3,1,2 alone, or repair addresses.
Check the second clip's packet 18 against the same ownership rule
with earlier W3 coverage retained. These questions are upstream of
another color change.

<a id="session-recheck"></a>
## Recheck without writing a firmware file

Use base 36365ee plus this change, the same pinned networkless build,
[storage contract](../research-storage.md), unchanged scene and
[stage-42 launch settings](nikon-direct.md#direct-input). Use the host
storage wrapper for **each** producer and verifier, stage `session43`,
minimum free reserve 30 GiB. Relink 2 GiB; serial cold defaults + record
14 GiB (M2 23, per-frame 17); sequential analysis 7 GiB (M2 and
per-frame 10), crossing 2. These bounds include transient uncompressed
rows, scratch, flash and possible materialization of sparse media.
Specify `--full` for the unfilterable row journal: only the preceding
writers can exclude mixed owners. No other full captures are needed.

1. In the existing pinned build environment run
   `python3 scripts/relink_nikon_session.py` (matrix always on).
   ELF SHA256 3492c7d4a74f16749eadce693dbcb2087998222fd455de64d2b8625fa2fabcc8.
   Keep the same binary for every arm. Use a fresh sparse card and
   independent scratch for each boot. Create an empty `second`
   directory in the model output root for the second input sequence.
2. Keep LAB_STREAM=wire, LAB_DUE=37600, LAB_LANE=170 or 162,
   and set LAB_ROWS, LAB_ROW_PC, LAB_INPUTS, LAB_FIXTURE, LAB_W1, LAB_OWNER,
   LAB_BARS, LAB_BYTES and LAB_QMP_BARRIER to 1.
   Unset LAB_DIRECT42 and LAB_EARLY_HPD. Set LAB_SESSION43 to
   A, K, M0, M1 or M2. Set LAB_EVERY43=1 **only** for V0/V1
   (M0/M1 with the existing per-input variant). Run
   `python3 scripts/run_nikon_session.py capture BUILD MASTER VENDOR OUT/replay --arm sham --tone nlog --observer rec --depth 10 --schedule after_wide --end-at 48`.
   Log the two guests together. Standard keys v20 r35 r38;
   [M2](../../scripts/run_nikon_session.py) adds r42 r45 after
   the single Off choice at 41 s virtual. For M2L use
   [the live input runner](../../scripts/run_nikon_session_pair.py)
   instead, with LAB_SESSION43=M1 and the same keys as M2.
   M2E changes only the second manual STOP: LAB_SECOND_STOP=44.92.
   M2S uses LAB_SECOND_STOP=44.42 (selects START at 41.50).
3. Retain the SHA256 of `points.log` separately. Folder basename
   = lane + trial (e.g. 170M1, 170M1R, 162V1). Keep fixture.json,
   stream.json, record's ddc.jsonl, events.jsonl, run.json, card.img,
   original DSC MOV(s) and points.log there. Under aux keep
   [inventory](../../scripts/research_artifacts.py) auxiliary.json,
   all regs, W1 and input bytes needed by real reads, gzip rows
   verified against the original inventory; second clip inputs under
   second. Identical MOVs can point at one local file; **each boot**
   still needs its own FAT, ledgers and VCL. Run
   `python3 scripts/check_nikon_session.py FOLDER MASTER MODEL SCENE --boot SHA256`.
   Require a complete validated result, not a saved report.
4. For the calculated grid use
   `python3 scripts/check_nikon_session_compare.py M0_FOLDER M1_FOLDER MASTER MODEL SCENE --off-fe 14 --log-fe 14 --png NEW.png`
   for C1.70. MODEL is the pinned qemu source directory. Use the
   actual credited ordinals of that build, not a cross-build index.

Method checks (28 December 2026; no code or address transfer):
[xioi](https://github.com/xioi/z6ii-cinematic/blob/c0cde579b9b6b68b4ad73edf1087b3a9c84440b1/docs/research-notes.md#L107-L135)
(PolyForm Noncommercial 1.0.0): separate RGB banks from both matrices.
[JKWTCN Z7 II](https://github.com/JKWTCN/z7ii-extensions/blob/0912623e351ef8ea5544fb4469b23a6789803601/extensions/plugins/movie_open_gate/open_gate_native_record.h#L283-L311)
(MIT): preserve group identity before descriptor reuse; then require
actual loads, not pointer equality. [qemu-expeed](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_h264.c#L189-L317)
(GPL-2.0-or-later for this unit) is a software model, not an EXPEED 6 capability statement.

<details>
<summary>Research graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-session",
  "label":"One guest-side mode-10 color decision and unmodified Nikon recording service",
  "anchor":"nikon-session",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/relink_nikon_session.py","scripts/run_nikon_session.py","scripts/run_nikon_session_pair.py","scripts/check_nikon_session.py","scripts/check_nikon_session_media.py","scripts/check_nikon_session_compare.py","scripts/check_nikon_session_origin.py","scripts/check_nikon_direct.py","scripts/check_nikon_direct_media.py","scripts/check_nikon_direct_color.py","scripts/check_nikon_mode10.py","scripts/check_nikon_native_avc.py","scripts/relink_nikon_direct.py","scripts/run_nikon_stream.py"],
  "conditions":"FHD30 direct sham HPD, one networkless matrix observer. Stock A/K, volatile M0/M1/M2. Per-input software AVC tested separately.",
  "limits":"Evidence checks pass, not continuous recording. No hardware test, stock enablement, complete timing table or scene audio proof.",
  "nodes":[
    {"id":"object.nikon-session-factory","label":"Volatile intervention site before original frame link","space":"runtime-code","anchor":"session-branch","addresses":{"C1.70":"0x103217EA","C1.62":"0x10320E76"}},
    {"id":"claim.nikon-session-guest","label":"The modified guest factory chooses the full log profile on F1 and rebuilds without the external selector writer.","anchor":"session-branch","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-session-card","label":"Each M1 closed guest MOV has three verified visible N-Log generations accounting for 44 of 59 presentations.","anchor":"session-card","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-session-motion","label":"Per-input diagnostic encoding gives more than four distinct visible N-Log generations without redirecting the chosen buffers.","anchor":"session-motion","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-session-continuous","label":"Reading every AVC input gives 60 consecutive, new, fully owned RAW generations.","anchor":"session-motion","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-session-signal","label":"A write to the original boot-window setting alone selects Off for the second recording.","anchor":"session-return","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-session-return","label":"A single live choice after the first closure restores Off tables, both matrices and exposure during the next recording.","anchor":"session-return","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-session-color","label":"Processing changes both output planes even when the FE14 input is held fixed in offline cross replay.","anchor":"session-raw","hypothesis":"supported","evidence":["emulated"]}
  ],
  "edges":[
    ["exp.nikon-session","depends_on","exp.nikon-session-origin"],
    ["exp.nikon-session","depends_on","exp.nikon-direct"],
    ["exp.nikon-session","depends_on","exp.nikon-native-avc"],
    ["claim.nikon-session-guest","depends_on","object.nikon-session-factory"],
    ["claim.nikon-session-guest","depends_on","claim.nikon-session-readers"],
    ["claim.nikon-session-guest","depends_on","claim.nikon-direct-matrix"],
    ["claim.nikon-session-card","depends_on","claim.nikon-session-guest"],
    ["claim.nikon-session-motion","depends_on","claim.nikon-session-card"],
    ["claim.nikon-session-continuous","depends_on","claim.nikon-session-motion"],
    ["claim.nikon-session-signal","depends_on","claim.nikon-session-guest"],
    ["claim.nikon-session-return","depends_on","claim.nikon-session-card"],
    ["claim.nikon-session-color","depends_on","claim.nikon-session-guest"]
  ]
}
```

</details>
