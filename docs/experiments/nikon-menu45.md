# Stage 45 · An internal N-Log choice in the running Movie menu

<a id="nikon-menu45"></a>

**Scope.** Volatile experiment on the isolated Z6 II guest. HPD low from
boot, FHD 1920×1080 at 30000/1001. Mode 10, High 8-bit 4:2:0,
the basic diagnostic AVC (an IDR every fifteen samples; skips elsewhere).
Not a new stock setting, a persistent preference, native ASIC encoding
or an installation procedure. No hardware experiment.

**Result: guest control and three-file test PASS, continuity FAIL,
strict whole-file purity BLOCKED.** One On confirmation supplies
two recordings; one Off confirmation supplies the third. On each
build there is at least one post-START, pre-key, strictly owned
source of the selected profile in each edited file. This is a
modified guest and an observed model transform, not native internal
N-Log with unchanged firmware. No HDMI connection or host color
selection in the recording sequence.

<a id="menu45-command"></a>
## Which command, which copy?

The [stock control](../../scripts/nikon_option45.py) checks each EG1850
at virtual base 10020000h (subtract for file offsets). Movie (2,FD)
row 14, Diffraction compensation, opens page 135h. IDs 1B2F/30
on C1.70 and 1B1D/1E on C1.62 select On/Off. Both use C25h,
**not** the new switch. Fourteen event records including the terminator:
Right and OK can commit on this stock page; Left backs out. Native
return is 436h / 42Dh respectively, not a portable constant. See
the checker for the page records, text and executable assertions.

| Original operation (Thumb PC, even) | C1.70 | C1.62 |
|---|---|---|
| page / present | 10620CCE / 1063DD8A | 1062118E / 106422A8 |
| dispatch / indirect call | 10450DCA / 10450D9A | 1044FF0A / 1044FEDA |
| stock selection init | 1059CFCA | 10597796 |
| stock On / Off | 1059D016 / 1059D020 | 105977E2 / 105977EC |
| parent status lookup / setter | 10599414 / 10639420 | 10593BE0 / 1063D948 |
| color link, mode 10 | 103217EA | 10320E76 |

On both unmodified builds the 14-down control opened On. Down, Left,
reopen still On. Down, OK, reopen showed Off. After adding one
row, the same control one step farther down still changes C25's
own displayed state; the child after Off agrees byte for byte with
the stock screenshot. No reuse of an HDMI, HLG, View Assist or Picture
Control setting. This is not a regression test of every menu item.

The [guest adapter](../../scripts/nikon_guest_menu.c) prepends
**Internal N-Log** (English) without changing the existing row IDs,
maps, availability table or callbacks. Cold Off. Slot (2,0) must be
unused; share the original (2,1) sidebar, clone the two-choice layout
with the stock localized On/Off texts. Its title strip is blank.
The new page does not inherit the diffraction setter or lens guard.
Only its **OK** (27Eh) callbacks can commit; the marker captures
the actual dispatcher argument, old value, readback, phase, job 9
and status. Left (257h) cancels. Initialization reads the live byte
for cursor and check mark. During REC or drain a nonzero phase or
job-9 registration refuses a change. Failed readback restores the
previous byte and status. An isolated branch test is **not** an
observation of UI input or a power-failure simulation.

Two useful negative controls:

* The first lean prototype changed the live byte correctly but
  showed the opposite parent value. The original C25 handler branches
  on **zero to D1 (OFF)**; D2 is ON. A guest marker alone was a false
  positive. The corrected lean reference checks parent, child, pending
  vs committed highlight, cancellation, re-entry and repeat OK.
* MENU from this new first row moved focus to the sidebar. At 33 s
  its page was still 10002h. REC at 35 s dismissed it, **not** a
  START. The 38 s press led to START at
  39.939612272. Two closed files, then another START with no final
  STOP in scope, are not a three-file pass. While the second clip
  was active (START 45.941502192, manual STOP key 55.005056320)
  the actual MENU and Off key sequence did not even open the page:
  phase 3, registration 1, seven unchanged guest markers, On. All
  476 observed mode-10 factory words over this negative boot were
  10001h. This tests UI exclusion, not entry into the save routine
  while recording. The 41.5 and 47.8 s
  idle checks reject this run. Use **Left then MENU** to exit, not
  a time correction, injected admission or forced close.

At 21 s the harness loads a single executable into synthetic RAM
(D1000000h); at 22 s it runs the initializer once, not the selection
callback. The executable ends before the cold zero byte D100F000h.
The [linker](../../scripts/relink_nikon_menu.py) retains the guarded
[stage 43 function](nikon-session.md#session-branch); only its
choice-address literal changes. The QEMU install has one legal arm
(M0), no initial selection write or timed Off. Changing only 1001F100h
to On with live Off does not activate the branch, separately tested
in isolation. Flash inputs and master files remain stock. The active
copy, not the unused boot spacer, governs F1 and subsequent factories.

The host still provisions the synthetic settings, scene, card, event
schedule, machine, RAM module and passive probes. Thereafter the inputs
are virtual buttons. Screen barriers read RAM, active page and the QMP
panel. In the main runs, each raw RGB and sidecar hash is in the sealed
record log; decode the PNG and compare **pixels**, not just filenames.
Match the dispatcher log to all button edges and FW43 reads, including
non-record factories. Reject an ambiguous choice interval. No observed
DR42 or phase-7 external switch. This is not a universal counter of
external memory writes. The only AVC source change is a third namespace
for input **dumps**; reads, picture production, queues and clocks are
not repaired.

A third negative distinguishes the release from readiness to record.
On C1.70, with the corrected exits but an early third button press,
both first recordings completed and Off was confirmed. At 55.000326240 s
the original key handler ran; result 1, but the test at 103F17A4h
returned 0. No intent followed. The panel at 54 s was still dark.
Only the next press at 57.920726056 s passed that test, produced
intent and led to START 59.930095960 s. No third close within this
63 s observation. Do not combine clips across these boots. In the
decisive test wait for live view (57.6 s checkpoint) and press REC
at 57.92 and 61.92 s instead. Only the user actions and observation
window change; no change to the sensor or service schedule.

<a id="menu45-profile"></a>
## The command reaches three different registrations

From cold Movie mode: MENU, Left, Down twice, Right to enter the
Movie list. Right, Up, **Left**; reopen, still Off. Up, **OK** at
30.4 s, parent shows ON. Left, MENU to leave. REC at 35/38 and
42/44.92 s, without another menu action. At 48 s MENU, Left, Right,
Right to reopen the still-On choice. Down, **OK** at 51 s,
parent shows OFF. Left, MENU to leave and record the last clip.
The recording guest sees one initialization, one cancel, two saves
and ten guest records total. At the two idle boundaries (41.5 and
47.8 s) the preceding job is no longer registered. No address-only
join: require each 0…7 phase cycle, stock dispatch, recheck, start,
manual stop, close, job registration and release in order.

**Acceptance rule.** A color pass requires the F1 decision before
registration, the serialized settings on every refresh, the original
RGB load on CPU1, and every measured job snapshot matching the
build's full profile. Test all six RGB tables, bank and weights
(256,0), both matrices, RGGB, offsets and Y2Y/Y2C separately from
exposure and gain. A CPU0 initialization does not imply CPU1 updated
the matrices. In the second C1.70 recording, F13/15/20/30/31 have
a CPU0 init but neither CPU1 call nor any of the ten measured matrix
writes. Keep all those CPU0 events. The menu-only projection requires
the first two transfers, rejects half a pair, checks all observed
calls and every matrix word against its writer, and tests the most
recent complete values against each job's register dump. It does
not assert the cause of the missing pairs. The historical checker
still requires its original one-to-one pairing.

The old 48 s last-guard bound cannot cover the third movie. Use
the measured exit from phase 6 for the menu run only. The final
offer can follow job release (C1.70: all three, guard 3 **rejected**).
Every successful enqueue must precede release. Late consumption
during drain is never an active input. No video cut is moved.

| Guest | Job 9 | F1 / publish (s) | START / manual STOP (s) | Release / close (s) | Factory / store | Refresh / init / CPU1 | Full jobs |
|---|---|---|---|---|---|---|---|
| C1.70 #1 | 0xc235f334 | 35.731788 / 35.836312 | 35.919063 / 38.005633 | 38.517593 / 38.628586 | 86 / 86 | 69 / 63 / 63 | 80 nlog |
| C1.70 #2 | 0xc235f334 | 43.737659 / 43.878239 | 43.922725 / 44.923375 | 45.421593 / 45.527417 | 53 / 53 | 36 / 29 / 24 | 46 nlog |
| C1.70 #3 | 0xc235f334 | 59.746561 / 59.817153 | 59.930732 / 61.920558 | 62.431133 / 62.548526 | 83 / 0 | 66 / 61 / 61 | 78 off |
| C1.62 #1 | 0xc235c6f4 | 35.753401 / 35.859768 | 35.941758 / 38.000584 | 38.439893 / 38.559240 | 83 / 83 | 68 / 62 / 62 | 77 nlog |
| C1.62 #2 | 0xc235c6f4 | 43.729970 / 43.801296 | 43.913858 / 44.920312 | 45.411862 / 45.517869 | 53 / 53 | 36 / 31 / 31 | 48 nlog |
| C1.62 #3 | 0xc235c6f4 | 59.736382 / 59.808411 | 59.919877 / 61.921121 | 62.420069 / 62.538673 | 83 / 0 | 66 / 61 / 61 | 78 off |

The guest reads the live switch on all factory links including
other modes (C1.70 491/140/271, C1.62 489/140/269 reads). Only the
eligible 10/1/1 FHD case stores the extra bit. On maps 1 → 10001h,
enum/bank 1/0; Off leaves 1, enum/bank 0/0. Job 9's **address is
reused** within each build. F1, registration publication, accepted
START and the first creditable generation are distinct events.
No job with a partial or wrong profile among 204 / 203 jobs. The
five missing CPU1 pairs above did not recur on C1.62.

Exposure observations (not a calibrated transfer function):
C1.70 On 2.095 in both clips, Off 16.765. C1.62 stays at 1 in
all three. On both, the four sensor gains read 4103/4096,
4103/4096, 4102/4096 respectively and stay constant within the
recording. Do not equate this with the MIPU CFA gains
884/512/512/684 (Q8), site offsets −1008/+300 or tone offset 270,
which were the same here. Off is a comparison of the whole
configuration, not a pixel match at fixed exposure.

<a id="menu45-files"></a>
## Which pictures reached FAT?

Read each of the three separate directory entries and disjoint
cluster chains from one virtual card. Require the exact guest MOV
bytes, not a reconstruction. Rebuild both encoder banks from FIFO
events for each recording. For an image claim, bind the actual PX
read (not DI) to W1 and both planes, reproduce the RAW, measured
MIPU registers, both W8 plane hashes and row path offline, require
the expected profile, accepted START < generation ≤ W1 < read <
manual STOP, then check VCL, DTS, PTS, POC, CTTS, sync table,
edit list and independent decode both with and without edits.
For mixed inputs check actual W1 bytes and count all logged read
origins rather than crediting the last develop or selecting an
image by appearance. See [the definitions](nikon-ownership44.md#ownership44-meter).

**Strict FE** is the intersection of visible verified sources with
a match to the requested chronological turn, an intact original
W8 operand at copy, use of that publication and no W1 object
rotation before bank acknowledgment. Latest FE is separate.
Ownership is for the whole clip. A failure at one IDR does not
invalidate another IDR or the menu. A missing ownership link is
not proof that a foreign frame appeared. **Purity** here requires
the strict test for every image, not just verified pixel identity.
A proven previous W1 fails; incomplete attribution blocks it.
Pixel repeats count all presentations beyond the first of each
distinct decoded image, including images without a RAW credit.

| Guest | Coded / shown | Shown pixel repeats | Verified FE (visible) | Strict FE | Latest / loads | Unknown shows | Ownership / purity | PCM Δ (frames) |
|---|---|---|---|---|---|---|---|---|
| C1.70 #1 | 63 / 62 | 57 | 20, 43, 58 | 43, 58 | 2 / 5 | 17 | FAIL / BLOCKED | -24/5 |
| C1.70 #2 | 30 / 29 | 27 | 84, 107 | 107 | 1 / 2 | 0 | BLOCKED / BLOCKED | 0 |
| C1.70 #3 | 60 / 59 | 55 | 140, 162, 185 | 140, 185 | 2 / 4 | 15 | FAIL / BLOCKED | 0 |
| C1.62 #1 | 60 / 59 | 55 | 13, 20, 43, 58 | 43, 58 | 3 / 4 | 0 | FAIL / BLOCKED | 0 |
| C1.62 #2 | 30 / 29 | 27 | 91 | 91 | 1 / 2 | 15 | FAIL / BLOCKED | 0 |
| C1.62 #3 | 60 / 59 | 55 | 139, 161, 184 | 139, 184 | 2 / 4 | 15 | FAIL / BLOCKED | 0 |

| Guest | IDR loads (1-based) | FE read (– unverified) | Requested / actual turns | Age at load, ms¹ | Equal window s | Now / M1 |
|---|---|---|---|---|---|---|
| C1.70 #1 | 1, 16, 31, 46, 61 | –, 20, 43, 58, – | 13/13, 28/20, 43/43, 58/58, 73/73 | –, 299.82, 32.86, 32.86, – | 2.057040 | 3 / 3 |
| C1.70 #2 | 1, 16 | 84, 107 | 12/4, 27/27 | 297.86, 30.90 | 1.000650 | 2 / 1 |
| C1.70 #3 | 1, 16, 31, 46 | 140, –, 162, 185 | 14/14, 29/29, 44/36, 59/59 | 33.00, –, 299.96, 33.00 | 1.989826 | 3 / 3 |
| C1.62 #1 | 1, 16, 31, 46 | 13, 20, 43, 58 | 13/13, 28/20, 43/43, 58/58 | 33.23, 300.19, 33.23, 33.23 | 2.058826 | 4 / 3 |
| C1.62 #2 | 1, 16 | 91, – | 14/14, 29/29 | 32.55, – | 1.006455 | 1 / 1 |
| C1.62 #3 | 1, 16, 31, 46 | 139, –, 161, 184 | 14/14, 29/29, 44/36, 59/59 | 31.40, –, 298.36, 31.40 | 2.001245 | 3 / 3 |

¹ Age includes only credited loads, from FE time to AVC. An IDR
removed by the edit still supplies a visible P_SKIP. Compare visible
verified FE at reads within the shorter of the two accepted
START-to-key durations against the original M1 on that same build.
These windows are not equal playback lengths. M1 did not have this
passive CPU evidence. No inference of improvement from absolute
counts, different phases or the N-Log vs Off comparison.

**Continuity FAIL** throughout. The first shown sample is a skip
of edited-out IDR 1. The longest uninterrupted fresh chain is
at most one presentation. A short sequence is INSUFFICIENT for a
60-frame window, not a 60-frame success. The diagnostic base codec
is itself a major source of repeats. The earlier unmodified VA
control already reproduced ownership and ordering failures; no VA
CPU lease is inferred from this experiment. Nothing here establishes
a hardware defect or requires repairing all model discrepancies to
continue developing the color feature.

All six show at least one **strict** new source, without credit
for a lost lease or different completed turn. The two #1 turn-13
reads illustrate why a count alone is unsafe. Both are relative
row zero, with release before the quartet. On C1.70 the copy saw
another writer; on C1.62 it still saw the original word and FE13
is independently visible, **not** continuously owned. C1.70 #2
read turn 4 at the requested turn 12; the CPU publication link is
missing, not a proven bad copy. The other four eight-turn mismatches
also recover an earlier W1 from **this** recording, not its newest
write. W1 rotation after acknowledgment was observed at all 21
IDR reads. C1.70 #1 load 61 is after the manual key during drain:
published and shown three times, never credited. Do not extrapolate
these samples to every IIP turn.

**Previous-clip check.** No whole prior W1 or exact cross-file IDR
input repeat. For every unverified IDR below, the journal contains
75,090 read ranges (5,343,106 byte reads including repeats). Group
all writers, not just the largest four, against the three separate
accepted START…file-close windows.

| Guest / sample | Since START | Before START outside earlier recording windows | Directly in an earlier window | Unseen / changed |
|---|---:|---:|---:|---:|
| C1.70 #1 / 1 and 61, each | 2,703,639 | 1,422,777 | 0 | 1,216,690 |
| C1.70 #3 / 16 | 4,159,538 | 1,183,568 | 0 | 0 |
| C1.62 #2 / 16 | 2,968,308 | 1,360,786 | 0 | 1,014,012 |
| C1.62 #3 / 16 | 3,124,177 | 2,218,929 | 0 | 0 |

For example, C1.70 #3 reads W3 from 47.5389 s, and C1.62 #3
reads W3 from 39.0207 s: after earlier closure but before the
current START. These are **mixed inputs**, not proof of an earlier
movie's visible pixels or of their absence. Repeated reads are not
unique bytes, let alone final pixel counts. There is no complete
recursive attribution of the inter-clip writers. C1.70 #2 and
C1.62 #1 have a verified profile for every visible image by pixel
identity but not a full ownership pass.

**Time and sound.** Original guest files, 30,000 timebase, 1,001
ticks/sample. The edit removes sample 1 in every clip. Sync samples
are exactly the listed IDRs. Only one third of CTTS offsets are
assigned (all zero); the remainder has no stored PTS offset. Do
not relabel zero extension as an explicit zero. Picture and PCM
decodes match the tracked bytes with and without the edit. The
strict duration check **fails** on C1.70 #1 (100,896 stereo frames
at 48 kHz, −4.8 frames vs the coded duration). The other five
have exact sample duration. Scene synchronization is unverified.
QEMU termination is independent: exit 0 for defaults and record
on both, not the reason for guest closure.

**Next discriminator.** On sealed data first, resolve which
inter-clip W3/W5 writes feed the third clip's mixed input and
test for a prior recording's actual pixel contribution. A separate
matched-button Off control would be needed for any claim about
a change of cadence *caused* by the UI. No such inference here.
Persistence and physical encoder compatibility remain open.

## Controls and checks

* On both builds the second OK while On reads back On, updates
  the parent and adds a real callback, unlike the passive second
  REC. After Off, the ordinary diffraction page still opens On,
  accepts Off and then On. The internal setting stays Off through
  both stock operations. Parent and child pixels are checked
  separately, including the pending but not committed choice.
* Additional C1.62 REC lock control: same triple prefix through
  REC at 35 s. Instead of the rest, use MENU 36.6, Left 37.2,
  Right 37.8 and 38.4, Down 39, OK 39.6, REC 40.2, MENU 43,
  Left 43.6 and Right 44.2 and 44.8 (end 46 s). Minimal
  observation only, no video dumps. START 35.941757768,
  STOP key 40.200372096. At every 0.6 s checkpoint from 36.5
  through 40.1: phase 3, job 9 registered, no active menu,
  seven records and On. 149/149 mode-10 factory words 10001h.
  At 42.9 idle; parent at 44.7 and child at 45.3 reproduce
  the post-recording On screens. Like the C1.70 negative,
  this is a UI exclusion test, not a counted extra movie.
* Separate cold boots with the same image on each lane show **Off**.
  After On, the virtual photo/movie selector reports
  1 → 0 → 1 at 20, 34 and 37 s. The live byte stays 1. At 41.7
  and 42.3 s the parent and reopened child match the On reference
  pixels, without a second save. Left twice, sidebar, MENU, closed.
  These boot tests are independent controls, not additional files
  in the main session. No claim about nonvolatile settings.
* In the isolated compiled-callback controls both builds pass 24
  cases each and 19 route guards each. The rejected-save test
  simulates a failed readback with a stubbed widget path. It checks
  the new byte and row state, not a physical storage failure.
* Historical VA, M0, M1, M2E and VL replayed on each build without
  reacquisition. Eight reports identical. The archived VA reports
  predate the additional stage-44 intervals: require those derived
  values to agree with the archived packets and every other byte
  to match. The historical defaults (including the old final-guard
  deadline and four-writer display limit) are unchanged.
* The decisive recordings carry event-bound panel hashes. Earlier
  lean C1.70 pilots recorded panel length and a separate PNG seal,
  not the later in-log sidecar digests. They are controls, not a
  replacement for a missing screenshot of the current session.
  See [negative tests](../../tests/test_nikon_menu_control.py),
  [file controls](../../tests/test_nikon_menu_media.py) and
  [lifetime tests](../../tests/test_nikon_menu_ownership.py).

<a id="menu45-replay"></a>
## Reproduction and limits

Keep the existing isolated guest and dependencies. See
[the original capture](nikon-session.md#session-branch) and
[the storage rules](../research-storage.md); wrap every producer
and verifier on the host. One heavy process tree at a time. 30 GiB
untouchable reserve. Budget 2 GiB relink, 1 GiB module, 8 GiB
lean observation, 36 GiB per full capture (three namespaces,
uncompressed rows, sparse expansion, logs, retained copies and
margin), 5 GiB per sequential check. Targeted UI runs need no
video dumps. Use full only for the interleaved W8/W1 writer
history; check the decompressed gzip size and SHA256 against the
original rows before retiring scratch.

1. In the pinned build environment run
   `python3 scripts/relink_nikon_menu.py`. Expected monitor
   9e15ba3a1f83e0c28e84841f02f2e686f0ed4b1e85719edc667b66db980b0afd.
   Run `scripts/nikon_option45.py BUILD MASTER` with the analysis
   interpreter. Only the exact stock inputs below are in scope.
2. Build the [adapter](../../scripts/nikon_guest_menu.c) using
   `clang -target arm-none-eabi -mcpu=cortex-a7 -mthumb -mfloat-abi=soft -ffreestanding -fno-builtin -fno-unwind-tables -fno-stack-protector -Oz -DLANE=170 -c scripts/nikon_guest_menu.c -o menu.o`
   (162 separately). In the isolated cross tools:
   `arm-none-eabi-ld -T scripts/nikon_guest_menu.ld -o guest.elf menu.o`,
   `arm-none-eabi-objcopy -O binary guest.elf menu.bin`,
   `arm-none-eabi-nm -n guest.elf > symbols`.
   [Expected executable identities](../../scripts/check_nikon_menu.py)
   are independent per build. Use
   [controls(directory, build, MODULE[build])](../../scripts/check_nikon_guest_option.py)
   to exercise the exact compiled callback entries including
   registration, phases 1–7, cancellation, wrong event and simulated
   readback failure. Only the synthetic page lookup is stubbed.
3. Give the guest runner the same input fixture and environment as
   M0 (never M1/M2), `LAB_UI45=triple`, the verified module read-only
   at `/menu.bin`, and the same [stage 44 passive observer](nikon-ownership44.md#ownership44-live)
   at `/observer.so`. Use a fresh sparse card; create empty second
   and third directories under the mounted output. In the isolated
   container, no network:
   `python3 scripts/run_nikon_menu.py capture BUILD MASTER VENDOR /out/replay --arm sham --tone nlog --observer rec --depth 10 --schedule after_wide --end-at 66`.
   No LAB_EVERY43. The EX schedule repeats unmodified: only the
   manifest extends past 48. See [button schedules](../../scripts/run_nikon_menu.py).
   The two earlier negatives use sidebar or early at 63 s.
   For the lean `verify` (45 s), `restart` (46 s) or unmodified
   `native` (39 s, stock stage-43 monitor A) unset dump flags
   LAB_INPUTS, LAB_W1, LAB_ROWS, LAB_ROW_PC. The defaults guest
   provisions the initial fixture only. All three recordings must
   be in the **one** subsequent record guest.
4. Save the original FAT bytes and files, log and separate log SHA,
   panel sidecars, losslessly encoded PNGs, ledgers and auxiliary
   hierarchy as in stage 43, with third alongside second. In the
   host analysis environment run `python3 scripts/check_nikon_menu.py
   LANE_TRIAL MASTER MODEL SCENE VERIFIED_M1_JSON --boot SHA256`.
   The folder starts with the lane number. Regenerate the M1
   reference first with the stage-43 checker. Both the unmodified
   log and the exact non-CPU projection are required. The CPU
   observer assesses the chronological requested descriptor; image
   verification assesses the **actually read** surface. A prior
   W1 is not rehabilitated by a fresh registration or by a matching
   address. See [media](../../scripts/check_nikon_menu_media.py)
   and [ownership](../../scripts/check_nikon_menu_ownership.py).
   No remux, external frame source or post-processing.

References used as methods only:
[xioi, Z6 II](https://github.com/xioi/z6ii-cinematic/blob/7cc7612a5185c979eb9b6073b9ed0cf9bf922f66/docs/menu-refresh-qemu.md#L53-L77)
(PolyForm Noncommercial, different input hash: native container,
focus and refresh as tests, not addresses) and
[JKWTCN, Z7 II](https://github.com/JKWTCN/z7ii-extensions/blob/6f328165fd8bd75e6264e6904000208bd959bf0b/docs/my-menu.md#L5-L15)
(MIT, transactional OK/cancel/error tests, no cross-model inference).
No source or binary from either extension is incorporated.

<details>
<summary>Research graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-menu45",
  "label":"Volatile guest Movie menu, three independent mode-10 recordings and visible sources",
  "anchor":"nikon-menu45",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/nikon_option45.py","scripts/check_nikon_guest_option.py","scripts/relink_nikon_menu.py","scripts/run_nikon_menu.py","scripts/check_nikon_menu.py","scripts/check_nikon_menu_media.py","scripts/check_nikon_menu_ownership.py","scripts/check_nikon_session.py","scripts/check_nikon_packet_order.py","scripts/check_nikon_reroute.py","scripts/check_nikon_display_frames.py","scripts/check_nikon_quartet44.py","scripts/check_nikon_session_media.py"],
  "conditions":"Modified volatile guest only, no sink, ordinary Nikon recording and basic software AVC. One cold recording guest per triple. Separate menu-only controls.",
  "limits":"Run PASS is a verified observation, not uninterrupted recording, persistence or a hardware test. Missing ownership never proves purity.",
  "nodes":[
    {"id":"claim.nikon-menu45-choice","label":"The new Movie row uses OK, not a launch parameter, to commit a distinct live choice; Left cancels.","anchor":"menu45-command","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-menu45-profile","label":"The confirmed On survives STOP and the second registration, then explicit Off restores the complete model profile across the third recording.","anchor":"menu45-profile","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-menu45-files","label":"Each guest closes three independent FAT movies with visible post-START sources in the requested profiles without reopening the menu between the first two.","anchor":"menu45-files","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-menu45-continuous","label":"The three files present only consecutive fresh verified sources.","anchor":"menu45-files","hypothesis":"refuted","evidence":["emulated"]}
  ],
  "edges":[
    ["exp.nikon-menu45","depends_on","exp.nikon-session"],
    ["exp.nikon-menu45","depends_on","exp.nikon-ownership44"],
    ["claim.nikon-menu45-choice","depends_on","claim.nikon-session-signal"],
    ["claim.nikon-menu45-profile","depends_on","claim.nikon-menu45-choice"],
    ["claim.nikon-menu45-profile","depends_on","claim.nikon-session-guest"],
    ["claim.nikon-menu45-files","depends_on","claim.nikon-menu45-profile"],
    ["claim.nikon-menu45-files","depends_on","claim.nikon-ownership44-return"],
    ["claim.nikon-menu45-continuous","depends_on","claim.nikon-menu45-files"],
    ["claim.nikon-menu45-continuous","depends_on","claim.nikon-ownership44-meter"]
  ]
}
```

</details>
