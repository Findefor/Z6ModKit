<a id="nikon-direct"></a>
# Stage 42 · Can the FHD recorder use Nikon's log transform without HDMI?

**Cold observations PASS on C1.70 and C1.62.** Three distinct
post-START model N-Log sources are visible in **one original MOV
per build**, not pooled across trials. 44 of 59 presentations
attributed in each. This needs the repeated one-byte input (D).
The first two IDRs both qualify only on C1.62. **Continuous
recording FAIL** on both. The old [negative finding](nikon-mode10.md#mode10-movie)
still applies to those stock-transition trials.

**Scope.** `static` + `emulated`. EG1850 master (hashes below), ARM Thumb,
base 10020000h. Addresses below are runtime hex / file offsets. Mode 10
is decimal, not a bit depth. This is a **deliberate volatile color input**
in an isolated QEMU boot, not a discovered menu sequence or an unmodified
camera result. There is no guest code edit. Nikon still controls the
graph, color setup, record admission, queues, banks, file creation and
close. FE scene synthesis, MIPU/IIP, diagnostic AVC and storage devices
are modeled. No second producer or saved picture feeds this recording.
Host replay below is read-only verification, never an input to a guest.

<a id="direct-input"></a>
## Separate the gate from the color constructor

Start from [sham C](nikon-lifecycle.md#nikon-lifecycle), not from
[withdrawal](nikon-mode10.md#nikon-mode10). Cold defaults and fresh
record guests, separate flash and card for each arm. Saved FHD 1/4, 10-bit HDMI request and N-Log in every arm.
No early HPD, only a **low** event at 36 s. No sink classification,
typed 3300 assertion or previous graph 21. Lever 20 s, record keys
35 and 38 s, end 48 s. Same ten initial hashes per build. Live REC
snapshot stays 0/1/0/0 (link, depth, log, HLG); the successful original
gate and phase-2 check are not decisions to allow HDMI log.

Prediction from the [mixed control](nikon-mode-color.md#mode-color-start):
one selector byte can choose the six RGB arrays even with ordinary
Picture Control. This need not select the other stages. **A** observes
only. **B** changes only CFG+46E from 0 to 1 after the factory stores
R6 into [R4+144h]. Check CPU0, R8 and frame type 10, ordinal one, the
live link, +2CE5=1 and +46E/F=0/0 first. Compare the full observed 2F90h
prefix before and after. Neither the 46Ch word nor any display field,
pointer, matrix or table is transplanted.

| Witness | C1.70 | C1.62 |
|---|---|---|
| After frame link | 103217F2 / 3017F2 | 10320E7E / 300E7E |
| First narrow +46E read | 102751F8 / 2551F8 | 102750BC / 2550BC |
| Wide +46E read | 102755FC / 2555FC | 102754C0 / 2554C0 |
| Movie components source | 119F0932 / 19D0932 | 119D7FE2 / 19B7FE2 |

On the separate original-code copy control (`--candidate`, Stage 36 170C /
Stage 37 162R), both conversions read +50B/C/D, +2CE5 and +46E.
They read +46F only for Off.
The cache control byte changes from 1 to 3 with B. The three
STANDARD components 140/136/132 still give 24/28/24. Adding the
build's movie-preset deltas one at a time gives 12/28/24, 12/20/24,
12/20/20. This isolates three contributors, not three separate boots.
These reads are isolated CPU observations; in a boot we bracket
the two actual conversions with the factory, converted words, selected
cache, serialized settings and descriptor, not a watchpoint on every byte.

<a id="direct-rebuild"></a>
## Two different lifetimes

The factory's new F1 configuration is attached in phase 1; refresh
is in **phase 2**, before START returns. Example (170A, seconds,
virtual): F1 refresh 35.756812, one RGB upload 35.858206–35.858306,
job 9 publication 35.861751, accepted 35.944594. The first per-job
load is not the first image used for encoding.

In D there is one registration, job 9 C235F334h / C235C6F4h,
published at 35.827847 / 35.886011 s (170 / 162). The log override
is 11C164AEh / 11BFDB1Eh, compared to a null override in A. The
initialization latch is 1, CPU1 list C2379B9Ch / C2376F1Ch. On D's
next real initialization (F7 / F9), the serialized pair is still
1/0, but the latch is 0 and the list is null. The developer still
sees both log matrices. F numbers are constructor ordinals, not
sensor generations (FE), packets, or IDRs.

* **170B2**: both CPU0 conversions still see STANDARD and 84888Ch. The
  enum at +1508/+1552 is now 1/0. The latched setup copies the log
  descriptor, CPU1 receives a non-null list, and all six RGB windows
  match the ROM. F2–7 have ordinary input but reuse the shadow.
  F8, reusing F1's CFG and cache address, really rebuilds 0/0 and
  clears the descriptor. F8 does **not** reload RGB. On 170B2 the
  clear is bracketed at 35.990807–35.991336 s; the next configuration
  and null list at 35.991336–35.991709. FE4 at 35.992438 is the first
  measured mismatch. Only the two matrices change. This observer
  brackets the overwrite; the individual stores are visible in C.
* **C**: additionally set +50B/C/D to 128/128/128 from this build's
  movie preset **once**, no other difference in the observed prefix.
  Both conversions now see 808080h. F1 selects 12/20/20 but the full
  profile still ends at FE3. F8 selects 24/28/24. On 170C we also
  observe CPU1's ten matrix stores. The initial pair is written at
  35.858594256–35.858594888, the replacement at
  35.991820952–35.991821584 before FE4 at 35.994138.
* **D**: repeat only the single B input, **not** the preset, at each
  new mode-10 factory call. No write to an output or previously
  rendered image. Nikon still computes the matrices. In D
  every measured application keeps the log pair, although the six
  RGB windows are still loaded only once.

The first ordinary rebuild matters even though the next RGB list is
null. In the isolated stock conversion after both selector reads, the
first writes to CFG+BF4/C08 occur on different branches. The cold
matrix observer then matches R1 to those fields on the live frame,
PC, LR, all ten words, and register readback for the developer.

| Witness | C1.70 | C1.62 |
|---|---|---|
| CPU0 Off primary | 103829E6 / 3629E6 | 1038203E / 36203E |
| CPU0 Off YCC | 10381884 / 361884 | 10380EDC / 360EDC |
| CPU0 log primary | 1038217C / 36217C | 103817D4 / 3617D4 |
| CPU0 log YCC | 103821F8 / 3621F8 | 10381850 / 361850 |
| CPU1 BL for matrix pair | 102E77B8 / 2C77B8 | 102E74AC / 2C74AC |
| First B00 store | 1036DCD8 / 34DCD8 | 1036D4DC / 34D4DC |
| First B64 store | 1036E000 / 34E000 | 1036D804 / 34D804 |

Compare the [full fingerprint](nikon-live-color.md#nikon-live-color):
all six padded windows, first RGB bank per channel consumed by the
model, both matrices, RGGB 884/512/512/684, pre/post −1008/+300,
tone offset 270 and both banks of Y2Y and Y2C with weights 256/0.
The primary Q10 first row changes from [1024, 0, 0] to [951, 322, −249],
YCC Q9 from [200, 313, −1] to [153, 301, 58]. All four gain
tables in the log setup are flat at 4096; Off has nontrivial
ranges. See the [complete coefficients](../../scripts/check_nikon_direct_color.py).
Partial 93e54edf… is log RGB and unity gains **with Off matrices**,
not the full 0ecc52bb… log fingerprint. Off is f7ea89cd…. These
hashes do not include exposure or certify the sensor response.

<a id="direct-card"></a>
## Count actual displayed sources

| Guest | MOV SHA-256 prefix | Coded / shown | Verified RAW at IDR 1 / 16 / 31 / 46 | Full log sources / shows |
|---|---|---|---|---|
| 170A | 2e44de1ea711 | 60 / 59 | 13 / 20 / 43 / 58 | 0 / 0 |
| 170B2 | 5b4d863c32b4 | 60 / 59 | 13 / 20 / 43 / 58 | 0 / 0 |
| 170C | 24ccaf71dd96 | 60 / 59 | 13 / 20 / 43 / 58 | 0 / 0 |
| 170D and independent 170D2 | 2be4c7d087de | 60 / 59 | 14 / ? / 36 / 59 | 3 / 44 |
| 162A | 09ed3950e7da | 60 / 59 | 14 / ? / 36 / 59 | 0 / 0 |
| 162B | 6d03023da242 | 60 / 59 | 13 / 20 / 43 / 58 | 0 / 0 |
| 162D | eb05f27d50e3 | 60 / 59 | 4 / 27 / 42 / ? | 3 / 44 |

The original 170B host log ended early after a launcher edit, so
**BLOCKED** for evidence even though the retained guest hashes
agree with the fresh 170B2. Do not combine them.

All recorded FHD 1920×1080 at 30000/1001, High 8-bit 4:2:0,
15-picture groups. Sample 1 is trimmed but its 14 followers remain
visible. Thus 14+15+15+15 shows, four distinct decoded pixel arrays,
55 repeats. Each MOV has 96,096 stereo PCM frames at 48 kHz. No
supplementary host encoding or remux. Host PASS means the two QEMU processes
separately reached paused then exited zero. Input read means actual
IDR consumption, not a command, submission or repeated display.

On 170D, 83 single-byte interventions, **70 before** the manual STOP
key. 68 refreshes through the recording window, 63 initializations,
one CPU1 list followed by 62 null lists. 78/78 model jobs match the
full fingerprint. No direct exposure edit: since FE1 the measured
exposure / green word in D is 2.095 / 4103 versus 16.765 / 4102 for
A, B and C. D FE1 is 84.906 ms **before** accepted START; only
verified sources generated *after* accepted START and read *before*
the stop key count. FE14 and FE59 were newest; FE36 was read with
FE44 already available. In FE14/36/59 order, RAW-to-load ages are
32.901, 299.861 and 32.901 ms. D2 has the same MOV, timings, input deltas
and sources, including the anomaly. Not a second source within D.

The second IDR (packet 18, dev 31) is not blank, but the IIP read
base ED0EAC00h is neither current store EDB82C00h nor EF5A6A00h.
Of the counted bytes, **zero** belong to that developer's MIPU,
3,973,297 to W3 and 1,369,809 have no observed writer. Seven rows
mix identities: four W3/unseen, three between two W3 writers.
Do not credit FE29. This leaves 44 confirmed shows (41 repeats)
and 15 unassigned. **First two IDRs FAIL** despite three proven
sources. The strict advancing-source test fails at sample 3.

On 170A, 170B2 and 170C all 77 RAW digests match by generation,
including the four actual IDRs at identical exposure. From A to B2 at FE13,
599,290 Y samples change, mean absolute
difference 11.483 codes. The B2 and C media payloads are **byte equal**
(59c2f8133cf8…), not the moov boxes. The A vs D side-by-side is
descriptive only: no common RAW and different exposure. Both halves
use limited BT.709 to full RGB for display, no LUT. The graphic is
a synthetic test scene, not camera footage.

On 162D the first two IDRs **PASS**. FE4, FE27 and FE42 are
generated 79.848, 847.358 and 1,347.908 ms after acceptance. At read
they are 298.269, 31.309 and 31.309 ms old; FE12, 27 and 42 are
the latest. Here it is **packet 48**, developer 59, that does not
qualify. CFDD2200h is not either current W8. The 75,090 reads cover
983,694 bytes of W3, 3,111,201 of W4 and 1,248,211 of W2, ten
mixed rows. No FE57 credit. All 76 register snapshots match full log,
83 selector inputs (70 before STOP), 68 refreshes, 61 initializations.
A and D both have exposure 1, but the green word is 4102 vs 4103
and there is no shared RAW digest. The Off control already has an
unassigned second IDR; lost attribution is **not** unique to D.

162B confirms the one-shot boundary with the **same observer as
162A and D**. Directly observed F8 writes at 35.982483000–35.982483632
restore the Off matrices before FE4 at 35.983430. All four IDRs are
partial. Its first 77 RAW digests match 162A by generation, but the
verified displayed generations are disjoint. No matched displayed
A/B comparison on this build. C is a C1.70-only cold control.

**Next discriminator:** trace the ordinary upstream source of the
selector in each new mode-10 configuration, testing a stable color
request against the repeated diagnostic control. Observe the first
subsequent matrix pair and the first two independently attributed
post-START IDRs. No evidence here of a stock way to keep this choice,
physical encoder compatibility, sensor calibration or continuous
card capture.

Marker and pointer agreement alone are insufficient. Match the job-9
installation from F1 through the stream builder and publication, check
the registration until release, and link each actual AVC load to its own
bank, packet and **last complete** W1. Verify the input planes, each
RAW and model Y/C digest by separate replay, the sealed W8 stores
(2 × 1,695 rows, pitch 2,016), 75,090 IIP reads per credited source
and no mixed rows. Bind VCL to the callback, staging, guest file,
FAT bytes, MOV offsets and two independent decode passes with and
without the edit. P_SKIP is not a new input. Audio checks cover the
PCM track, decoder bytes and duration, **not** scene sync or RX freshness.

<a id="direct-replay"></a>
## Recheck

Base 916f325 plus the [direct observer](../../scripts/relink_nikon_direct.py).
Use the [storage contract](../research-storage.md), stage `direct42`,
2 GiB for relink, 12 GiB per serial cold pair of defaults and record
processes, 5 GiB per sequential analysis. For capture specify `--full`
because the pinned row recorder has no event filter; mixed ownership
can only be excluded retrospectively. Never attach a device.
Use the same networkless pinned Linux build and observer inputs as
[mode 10](nikon-mode10.md#nikon-mode10) except:

1. Relink with `python3 scripts/relink_nikon_direct.py`. The stage
   34 observer would assert HPD even for sham. Restore the exact
   [stage 33](../../scripts/relink_nikon_lifecycle.py) HDMI translation
   unit. A and B2 on C1.70 share observer d4300d85…. For C, D,
   D2 and the C1.62 verification use `--matrix` (78e84d37…). This
   adds CPU1 matrix store observation and enables the D option;
   the HDMI unit and model policies are unchanged.
2. On the [stream runner](../../scripts/run_nikon_stream.py), set
   LAB_STREAM=wire, LAB_DUE=37600, LAB_LANE=170 or 162,
   LAB_ROWS, LAB_ROW_PC, LAB_INPUTS, LAB_FIXTURE, LAB_W1, LAB_OWNER,
   LAB_BARS, LAB_BYTES and LAB_QMP_BARRIER to 1. Leave LAB_EARLY_HPD
   unset. Set LAB_DIRECT42=A (default off) or explicitly B, C or D.
   `capture BUILD MASTER VENDOR OUT/replay --arm sham --tone nlog --observer rec --depth 10 --schedule after_wide --end-at 48`.
   Log both guests together as `points.log`; do not concatenate runs.
3. Keep the fixture and stream manifests, record's run and event
   ledgers, original MOV and sparse card at the capture root. Under
   `aux` use [collect](../../scripts/research_artifacts.py) for all
   registers and the W1/input bytes for actual reads. Retain the full
   inventory, gzip each rows file and check every decompressed hash
   before accepting scratch. An exact repeated MOV may use a private
   `identical` text pointer; its own card and VCL are still mandatory.
   Use capture names
   `170A`, `170B2`, `170C`, `170D`, `170D2`, `162A`, `162D`, `162B`.
   Whole-log seals identify these measurements only. A new measurement
   requires separate review and a new seal, not a substituted PASS.
4. With the pinned Python dependencies, C compiler and FFmpeg on PATH,
   inside the host lease with TMPDIR set to scratch:

```sh
python3 scripts/check_nikon_direct_color.py BUILD MASTER ARCHIVE --candidate
python3 scripts/check_nikon_direct.py CAPTURE MASTER MODEL SCENE
python3 scripts/check_nikon_direct.py TREATMENT MASTER MODEL SCENE --against CONTROL --png NEW.png
python3 scripts/check_nikon_direct.py REPEAT MASTER MODEL SCENE --repeat-of TREATMENT
```

MODEL is the pinned QEMU source tree, SCENE the canonical scene input
(the checker reapplies the same markers). [Color](../../scripts/check_nikon_direct_color.py) is reported
separately from [publication](../../scripts/check_nikon_direct_media.py).
The [combined check](../../scripts/check_nikon_direct.py) rejects missed
or extra writes, earlier 21, raised HPD, foreign ledgers or job epochs.
A successful checker may still report partial color or failed continuity.

<details>
<summary>Research graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-direct",
  "label":"Direct sham-HPD mode 10: volatile color inputs, active matrix lifetime, visible card sources",
  "anchor":"nikon-direct",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/relink_nikon_direct.py","scripts/check_nikon_direct.py","scripts/check_nikon_direct_color.py","scripts/check_nikon_direct_media.py","scripts/relink_nikon_mode10.py","scripts/relink_nikon_producer.py","scripts/relink_nikon_lifecycle.py","scripts/run_nikon_stream.py","scripts/run_nikon_ddc.py","scripts/research_artifacts.py","scripts/check_nikon_lifecycle.py","scripts/trace_nikon_mode_color.py","scripts/check_nikon_mode10.py","scripts/check_nikon_display_frames.py","scripts/check_nikon_fidelity.py","scripts/check_nikon_job_route.py","scripts/check_nikon_decision_graph.py","scripts/check_nikon_decision_frames.py","scripts/check_nikon_live_color.py","scripts/check_nikon_producer.py","scripts/check_nikon_lineage.py","scripts/check_nikon_reroute.py","scripts/check_nikon_phase_entry.py","scripts/check_nikon_exposure_profile.py","scripts/w8_recorded_mov.py"],
  "conditions":"Sham HPD, FHD30, saved log, original REC and writer, model AVC. C1.70 A/B/C/D and D repeat, C1.62 A/B/D. Explicit volatile selector input, never a firmware patch.",
  "limits":"Model fingerprint, not calibrated transfer or physical capture. Some IDRs may lack a single verified W8 source; do not skip them in pair or continuity metrics.",
  "nodes":[
    {"id":"object.nikon-direct-frame","label":"Original frame factory after linking the live CFG","space":"runtime-code","anchor":"direct-input","addresses":{"C1.70":"0x103217F2","C1.62":"0x10320E7E"}},
    {"id":"claim.nikon-direct-once","label":"A single first-frame selector input keeps the full model log transform through actual AVC reads.","anchor":"direct-rebuild","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-direct-matrix","label":"The original conversion constructs two matrix sets and CPU1 can write the active pair again without reloading RGB.","anchor":"direct-rebuild","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-direct-card","label":"Repeating the volatile selector at mode-10 factory inputs delivers post-START full model log sources in a closed guest recording.","anchor":"direct-card","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-direct-continuity","label":"Each presentation in the direct D guest movies uses a fresh verified generation.","anchor":"direct-card","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"question.nikon-direct-owner","label":"Can an upstream Nikon input provide the selector at rebuilds while preserving the original recording dispatcher?","anchor":"direct-card","hypothesis":"open","evidence":["unverified"]}
  ],
  "edges":[
    ["exp.nikon-direct","depends_on","exp.nikon-lifecycle"],
    ["exp.nikon-direct","depends_on","exp.nikon-mode-color"],
    ["exp.nikon-direct","depends_on","exp.nikon-mode10"],
    ["exp.nikon-direct","depends_on","exp.nikon-live-color"],
    ["exp.nikon-direct","depends_on","exp.nikon-display-frames"],
    ["claim.nikon-direct-once","depends_on","claim.nikon-mode-color-cache"],
    ["claim.nikon-direct-once","depends_on","claim.nikon-direct-matrix"],
    ["claim.nikon-direct-matrix","depends_on","object.nikon-direct-frame"],
    ["claim.nikon-direct-card","depends_on","claim.nikon-direct-matrix"],
    ["claim.nikon-direct-card","depends_on","claim.mode10-off"],
    ["claim.nikon-direct-continuity","depends_on","claim.nikon-direct-card"],
    ["question.nikon-direct-owner","depends_on","claim.nikon-direct-card"]
  ]
}
```

</details>
