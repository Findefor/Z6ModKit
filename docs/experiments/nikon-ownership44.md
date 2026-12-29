<a id="nikon-ownership44"></a>
# Stage 44 · Mode 10: what reached the encoder, and when?

**Offline only.** FHD 1920×1080 at 30000/1001, 8-bit 4:2:0,
HPD low from boot. EG1850 loaded at 10020000h (subtract for file
offsets). See [the guest switch](nikon-session.md#session-branch).
No new firmware change, address substitution, buffer hold, external
frame source or remux. A bad picture in these files is not evidence
that a physical Z6 II drops frames.

<a id="ownership44-meter"></a>
## Separate meter, image identity, currency and ownership

* On the PR #118 tree a perfect 59, 60 or 61 returned FAIL, PASS,
  FAIL, all without a break. Keep that **exact** test as `strict_60`.
  [Continuity](../../scripts/check_nikon_session_media.py) now checks
  the nonempty entire sequence separately. Prefix and anywhere ≥60
  return INSUFFICIENT below 60. A skipped picture, unknown, repeated
  generation, gap or reversal is not removed to get a longer streak.
  Test the first two actual presentations and first adjacent verified
  decrease, not just the first two loads. A base-codec skip can show
  the edited-out IDR. Never reorder the file to fit enqueue order.
* 21 original session checks repeated from the sealed source runs,
  **not** 21 more boots. All old fields agree after mapping the old
  continuity verdict to strict_60 and accounting for the new pair
  witnesses and the old hard-coded external_cfg=0. That zero was
  **not a measurement**. The build removes the old host path; DR42
  events are counted and forbidden. External CFG writes by an
  arbitrary writer are not independently counted (null). FW43,
  the factory link and later consumers are separate observations.
  Negative controls include exchanged clip inputs, one-plane changes,
  bank and pointer reuse, missing rows, zero or stale contents, changes
  across STOP, repeats, gaps and a hidden IDR. Missing evidence is not
  upgraded to a source by the meter change.
* **Verified** below means a measured FE source and complete profile,
  both surface/plane checks and input bytes, after accepted START and
  before the manual STOP key. It does not imply that the frame was
  requested at that position, latest, or continuously owned. A read
  from an old completed W1 may be verified. **Same** = verified and
  the actual W1 write occurred on the separately tested chronological
  turn. **Latest** = verified and newest FE at DI. **Last W1** is
  independent: most recent completed output, even when mixed.
  **Visible** counts distinct verified generations in that single
  edited movie, not number of different decoded hashes.

<a id="ownership44-order"></a>
## Derive the order before testing a permutation

[Binder](../../scripts/check_nikon_packet_order.py) · `static`,
`emulated`. Follow job-9 registration and each frame's own factory,
work and CFG through node 77, not F1's CFG forever. Check offer,
guard, enqueue and ring snapshots, complete packet, successful FIFO
pops, builder stack and controller, six slot writes per bank, actual
DI, VCL and W1C. At the builder match the three **whole** Y/C pairs,
not a predicted order or a reused address. Original virtual PCs:

| Boundary | C1.70 | C1.62 |
|---|---|---|
| Guard → accepted copy | 10488CA4 → 10488D0A | 10487DD4 → 10487E3A |
| Pop → rotation site → builder | 104A473A → 104A47BA → 104A47E6 | 104A386A → 104A38EA → 104A3916 |
| W8 copy dispatch → command → MMIO | 102CE544 → 102BF7A6 → 103BF8D4 | 102CE190 → 102BF3F2 → 103BEB38 |
| +94 release call → continuation | 10266EDC → 10266EE0 | 10266DA0 → 10266DA4 |

[Static branch and isolated execution](nikon-codec-order.md) are
distinct from observed stack order. No breakpoint on the rotation
instruction is inferred. In each archived V, 74 submits, 69 accepted,
66 popped, 22 programmed triples, 20 retired, two extra programmed
banks. All 240 observed loads match 3,1,2 **after** binding. A
synthetic 1,2,3 passes binding but fails that prediction. Changing
the guard or exchanging only C fails binding. C1.62 q61 starts setup
in phase 3 and refreshes in 4 across an observed transition, not an
extra active input.

<a id="ownership44-archive"></a>
## The original four per-input sessions

[Joint check](../../scripts/check_nikon_ownership44.py). One-based
coded n, accepted enqueue q. The manual key splits each file into 51
and 9 loads. n=3,4,11 per twelve maps to q=2 mod 4. **44/52**
unverified there, **0/152** elsewhere. All four fail at
11,15,16,23,27,35,51. Each has one hidden sample and longest coded
and shown streaks of two. Raw ages below are ms at actual load.

| Boot | Mixed / no writer | Verified / 51 | Same | Latest | Last W1 | Visible | First shown reversal n: FE | Age range |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 170 V0 Off | 11 / 0 | 40 | 26 | 9 | 13 | 38 | 5→6: 15→8 | 32.16–1433.65 |
| 170 V1R log | 9 / 2 | 40 | 26 | 10 | 12 | 39 | 4→5: 17→15 | 31.78–1333.20 |
| 162 V0 Off | 6 / 4 | 41 | 26 | 9 | 11 | 39 | 5→6: 15→8 | 33.17–1434.66 |
| 162 V1 log | 12 / 0 | 39 | 25 | 9 | 12 | 38 | 5→6: 15→8 | 32.76–1033.86 |

1. **Eight exceptions are not eight successes of the same kind.**
   Three read the write of that turn: 170 V0 n39 q38 FE49,
   170 V1R n4 q6 FE17, 162 V0 n3 q2 FE13. On 170 n4 V0
   the W8 word is ED0EAC00, V1R EF5A6A00; on 162 n3 V0
   EDB82C00, V1 ED472C00. Only EF5A6A00 and EDB82C00 are
   current stores here. Only FE17 is also newest at DI among these
   three. The other five read **earlier contents**: n47 FE18 on
   170 V0 and 162 V0, n40 FE14 on 170 V1R and 162 V0, n28
   FE11 on 162 V1. Do not infer descriptor lifetime from surviving
   pixels. The archives contain no LE/LS observations.
2. **Why no W1?** On the chronological turn of all 52, the W1
   destination agrees with the packet. Three current W8, 38 foreign
   but accepted addresses (the row census shows material from other
   outputs or unobserved regions), **11 rejected**. Independent
   isolated C replay of pinned `ev_window` at window 8 with
   2014×1130, pitches 2016, C offset 22C2C0h and each observed word
   reproduces eligibility vs completion **204/204**. Positive aligned
   EDB82C00, negative +1 and 1000h. Ten misaligned, one below DRAM
   (162 V0 n23). No new path or complete W1 on those eleven turns.
   Five old images above; six have **no earlier completed overlapping
   W1** and entirely zero Y and C at DI: 170 V1R n27,35;
   162 V0 n11,16,23,39. Not a lost DI. The archived runs lack an
   error-string trace; this is a sufficient model rejection, not
   direct observation of which dry-trace check ran first.
3. **Another mechanism even on good inputs.** Compare against the
   chronological prediction first sync's latest IIP turn minus two,
   then advance per enqueue. Never assign a generation this way.
   In all four V boots q1's pair 8D9AC800/8DBAC600 was written
   on turn 4 before enqueue. The live row-3 command changes inside
   its group before turn 12; 8F378800 replaces 8D9AC800. q3 instead
   receives its first W1 **after** slot programming and before DI.
   Thus FE14→FE4 at AVC is not a visible reversal. Actual first
   shown pair is FE4→FE13 only on 162 V0, FE4→unknown elsewhere.
   Even 162 V0 reordered to q would start 4,13,14, still a gap.
   On all 52 q=1 mod 4, the group-entry destination matches, the
   live destination differs. Holding the four command words at group
   entry in a register replay predicts a change there but **no W8
   base change on the 52 problem turns**. No live redirection,
   simulated pixel credit or claim that hardware latches this way.
4. **After key**, n52–60, readable FE candidates only, no credit:
   170 V0: 65 63 56 60 66 67 71 ? 70; 170 V1R: ? 63 56 60 66
   67 71 ? 70; both 162: ? 63 56 60 66 67 71 12 70.
   Each actual file has 60/59 coded/shown. All samples intra, not
   base P_SKIP. STSS still indexes GOP heads. 20 explicit zero CTTS
   entries, **40 unassigned**, not forty stored zeros. Decoder
   zero-extension gives PTS=DTS, step 1001/30000, edit skips the
   first tick. PCM 96,096 stereo frames at 48 kHz agrees with coded
   duration; scene synchrony is not proved.

<a id="ownership44-stock"></a>
## Remove the switch entirely, not just its store

One new stock **VA** recording per build. Same stage-43 executable
and LAB_EVERY43, same observation, controls, scene and START/STOP as
V0/V1; only the guest installation arm changes from M0 to A. Complete
EG pre/post hashes identical on each build; 83 stock mode-10 factory
entries each, no guest choice reads or selector stores. All 77 / 78
observed processing jobs are Off. No HDMI link. Both close 60/59,
PCM duration PASS, QEMU 0/0. As above 51 before the key; first-60
and window-60 on those active inputs and 50 shows are INSUFFICIENT.
Neither archived nor control file reaches a streak of three.

| Stock VA | Mixed / no writer | Verified / 51 | Same | Latest | Last W1 | Visible | First shown reversal n: FE | Age range ms |
|---|---:|---:|---:|---:|---:|---:|---|---|
| C1.70 | 5 / 3 | 43 | 29 | 10 | 11 | 41 | 2→3: 11→4 | 32.56–1434.06 |
| C1.62 | 8 / 1 | 42 | 26 | 9 | 11 | 40 | 5→6: 15→8 | 32.40–1433.89 |

**The fixed coded phase is not portable.** Before running VA we
also tested the clock prediction against archival A (High, not
per-input). The last take before first sync was 13 on 170 A, 14 on
162 A, versus 14 in all four archived V. Predicted consequence if
preserved: relative row zero moves to q=3 mod 4 on 170 VA (n=1,8,12
per cycle); q=2 remains the risk class on 162 VA. Both held:

* 170 VA: **0/13** failures in the original q=2 class. All 13
  actually read eight-turn-old writes. **8/13** in q=3:
  n8,12,20,25,32,36,37,49. None of the eight have the same coded
  index as a V1R failure, but seven of the eleven V1R failures
  coincide by chronological IIP turn (50 common turns). This is
  descriptive overlap, not shared object identity. Four of those
  seven also agree on failure type (mixed on turns 29,41,49;
  empty on 37).
* 162 VA: **9/13** in q=2, all at the same indices as nine of
  twelve V1 failures: n4,11,15,16,23,27,35,39,51. The first
  eight match the mixed outcome; n51 is blank in VA. Zero outside.
* Both stock arms: **17/102** without a verified input, versus
  21/102 V0, 23/102 V1. Only 9/23 V1 failures overlap by
  coded position, 16/23 by turn, 12/23 by turn **and** kind. Each arm has 26 cases on relative row
  zero and no attribution failures outside it. Both stock boots
  also reproduce reversals and old surfaces. Not an estimate that
  17 specific V1 failures are caused by hardware or six by color.
  With even M0 affecting scheduling, no such subtraction is valid.
  This is a **stand limitation / unresolved model discrepancy**, not
  a reason to block further guest N-Log development until every
  peripheral matches a camera.
* Different continuity defects also persist. VA has 30 verified
  reads of older W1 completions and 66 verified but not newest RAW
  (V1: 28 and 60, overlapping predicates). In the 50 visible pre-key
  positions per run there are 12+9 adjacent verified decreases in
  VA vs 9+8 in V1, including decreases to a repeated FE even if
  the meter classifies that break as repeat. Only 9+8 visible
  presentations in **either** pair are the newest FE at the load.
* VA n52–60 after key: 170: 56 62 63 67 ? 66 70 60 12;
  162: ? 63 56 68 66 67 71 ? 70. No credit.
* In paired A/VA, M0/V0, M1/V1, all 306 pre-key DI tap **addresses**
  agree within pairs. Respectively 2,3,4 (170) and 4,4,3 (162)
  joint DI hashes differ by sample, despite identical initial
  fixtures. In High these are diagnostic taps, not extra encoder
  loads. M0/M1 IDR n16 q18: 170 both mixed (D00D6600);
  162 no W1 (C2CC5BE0) vs mixed (EB097200). Three verified
  sources in each M1, not 44 separate images.

<a id="ownership44-live"></a>
## Separate the source lease from the command and its destination

**Prediction before capture:** the first row loses its descriptor
before the fourth arrives. Rows 1 and 2 should keep the original
through copy. Row 3 may keep the descriptor through copy but lose
its command before consumption. Changing only the STOP key to 38.50 s
should give 66 pre-key loads, **not** fix the first 51. Based on
the first V1 loads at 36.325 / 36.316 s and observed 33.370 ms step.
Repeat V1 once per build (**VL**), collecting the already existing
passive CPU ledger in these same boots. No new firmware or peripheral
treatment. This is not a two-factor estimate of probe and key effects.

Before 38 s, 1,016,472 / 761,598 records of the historical projection
up to the cutoff match the VL prefix in order (TP, RP, RS take,
DI, VF, PX, BY, JR, SC35, FW43, MC40, IN35, OW, DC36, DH36).
VL then has 6 / 88 extra records before the cutoff. The first 51
bound packet records on **each** lane match exactly, excluding new
ownership fields. No improvement on that interval. Evidence below
is from VL itself, not pasted into old boots.

| Relative row | Through-copy W8, C1.70 / C1.62 | At chronological take |
|---|---|---|
| 0 | 17 / 17 released before full quartet | 34 changed words selected |
| 1 | 15 / 16 original | 31 same command, current W1 |
| 2 | 16 / 16 original | 32 same command, current W1 |
| 3 | 16 / 16 original | 32 already replaced, older W1 read |

* 132 enqueue episodes. **129** complete joins to W8. Both initial
  q1 lack the scheduled shadow join, and 170 q35 has the right W1
  operand but not an adjacent stamp (12458532 → 12458559). Leave
  all three unknown, not intact. On the common 51 the split is
  13 / 13 early releases, 36 / 37 intact, 2 / 1 unknown. The first number
  is always C1.70. Only **24 / 25** here have an intact copy and a
  live selected command. No CPU lifetime probe on VA or V0.
* As in the [two-owner check](nikon-fence.md), follow the two
  completions from mask 3 to 0, last-owner backlog, dispose and
  destructor. Both final owners occur in the bad row (last mask
  1 on 9 / 6, mask 2 on 8 / 11). The first observed break is **not**
  bank refill. On all 34 the +94 release call, nested free, parent
  free entry and caller continuation precede completion of the +90
  quartet. Depth at clear is three. The original code requires
  four. One more IIP tick intervenes before pop and copy.
  Relative to release tick the copy differences in rows 0,1,2,3
  are +1,0,−1,−2. This does not distinguish early completion from
  late supply in the physical device.
* In those 34, original word EDB82C00. Last overlapping CPU stamp
  after clear and before dispatch, copied command and published
  word disagree with the original in **all 34**. 13 / 15 alternate
  stores (10308CE4/103084AC), 2 / 2 allocator (10118914/101188E0).
  On C1.70 n4 a **different** stream store at 10308A2A supplies
  EF5A6A00, a real second surface of FE17. It rescues the pixels,
  not the lease. At n40, 10370C42 is a four-byte list store
  (counterpart of 10370446), **PC only**, not a known source
  operand. The published word C2CC5BF0 is ineligible; DI gets FE14.
  On C1.62 n28 and n59 likewise retain FE11 and FE12 after
  allocator overwrites. Do not extrapolate exact CPU writers to
  the uninstrumented exceptions.
* The descriptor is **not the pixels**. Every joined +94 clear
  precedes its chronological take, even for correct output. Test
  actual stores, channel-zero takes, both planes and row reads
  separately. For the 28 mixed VL loads the census identifies W2,
  W3 and/or W4, sometimes unobserved areas, not a complete store
  from that develop. For matched outputs require both regenerated
  MIPU plane digests, the read intervals through IIP and the last
  non-overlapped W1 bytes including C at DI. All 132 +A8 clears
  precede the encoder read but the next rotation of the W1 object
  is after bank ACK. Neither a cleared slot nor surviving pixels
  prove buffer ownership up to the consumer.

### Longer N-Log files, no trimming

| VL | Load 61 / key, seconds | Verified / 66 | Same | Latest at DI / visible | Last W1 | Unique shown / verified shows | FE age ms |
|---|---|---:|---:|---:|---:|---:|---|
| C1.70 | 38.327 / 38.500480 | 51 | 33 | 12 / 11 | 16 | 50 / 50 | 31.77–1333.20 |
| C1.62 | 38.318 / 38.500350 | 51 | 32 | 11 / 10 | 16 | 49 / 50 | 32.76–2034.89 |

* Full N-Log on 93/93 processing jobs per lane, 98 mode-10 guest
  stores. 75 coded, 74 shown, 66 pre-key loads (65 shown), 25
  explicit zero CTTS offsets, 50 unspecified, STSS 1,16,31,46,61.
  Original closed FAT files and decode PASS. PCM 120,120 stereo
  frames = 2.5025 s PASS, scene sync UNVERIFIED. QEMU 0/0 on both.
  Longest consecutive run **two**, first 60 and any 60 **FAIL** on
  coded and shown active intervals. Of 65 shown, only ten per build
  combine newest RAW, verified pixels and an intact selected W8 copy.
  Extra sources come from duration, not a repair.
* 170: 13 mixed and two missing. 162: 15 mixed. First reversals
  unchanged. Pre-key verified W1 lags in turns: 170 33×0, 17×8,
  1×39; 162 32×0, 17×8, 1×30, 1×57. Drain n67–75:
  170: 72 78 79 83 81 82 86 76 ?; 162: 72 78 79 83 ? 82 86 76 ?.
  No credit for drain.

<a id="ownership44-return"></a>
### Does the second High clip still contain N-Log?

* **C1.70 M2E** archived positive control: FE82 and FE105, 29/29
  shown Off. Second IDR n16, enqueue 18, turn 27 relative row 2
  reads EDB82C00. This is pixel proof, not a CPU ledger.
* **C1.62 M2E**. Turn 29 relative row 0 and D00D6600 in the archive
  predicted the same early return. Repeat once with the passive
  observer and unchanged keys. Both guest MOVs byte-identical to
  the originals. No transfer of witnesses across boots.
  Profile Off on 48 jobs, no selector stores; **14/29** shown
  verified Off (FE92), full second clip **BLOCKED**. No earlier
  W1 carried into this input. Last owner mask 1, +94 returned at
  depth three, CPU0 103084AC replaced EDB82C00 with D00D6600
  before the first copy. The scheduled publication is selected.
  Develop 110 completes W1 at 44.818405152 s; 5.135624 ms later
  the second IDR reads it. It is not a single FE107 image: among
  the W8 reads are W3 writes **between** clips, W4 from develop
  107 and 1,014,012 unobserved. None establishes N-Log leakage.
  That IDR and its skips account for 15 unresolved presentations.
  PCM duration PASS (48,048 stereo frames), scene sync unverified.

**Interpretation.** Original guest code controls the frame and list
lifetime, order of whole descriptors, STOP, writer and FAT. The
timing of completions, register consumption, window evaluation,
pixel operations and software AVC are modeled. The guest color
switch is a separate stage-43 change, absent in VA. The causal
control removes that change, not the diagnosis. No evidence singles
out a defective guest operation to patch or a unique physical
peripheral correction. Preserve the observed failures as regressions.
Next test a guest-controlled choice and its reset across two starts
against the stock schedule, independently of fixing this stand.
Neither a physical card recording nor a production modification.
<a id="ownership44-setup"></a>
## Reproduce and delimit

Use the [session recipe](nikon-session.md#nikon-session), same
masters, scene, default boot, keys, observer, synthetic peripherals
and per-input software codec. Verify digests independently. Use the
[host guard](../research-storage.md) for every producer, one heavy
task at a time; budget 19 GiB for VA, 23 GiB with the passive probe,
7 GiB for a full recheck, preserve 30 GiB. Unfiltered rows are needed
for earlier writers. Verify uncompressed sizes and SHA256 before
discarding scratch. No prior card or mutable surface as input.

* VA: same [runner](../../scripts/run_nikon_session.py) as V0/V1,
  LAB_SESSION43=A and LAB_EVERY43=1. Verify IN43 A 0 1, equal
  before/after hashes of the complete original module, zero extension
  block, choice off, stock path actually taken. V0/M0 is **not**
  stock. Compare the module, not a purported unmodified physical
  camera: synthetic defaults, modeled peripherals, passive observation
  and a software AVC all remain.
* [Passive experiment](../../scripts/run_nikon_ownership44.py):
  existing [fence](nikon-fence.md) TCG observer on record only,
  [same plugin hash](../../scripts/check_nikon_fence.py) mounted
  read-only at /observer.so. VL uses LAB_SESSION43=M1,
  LAB_EVERY43=1, v20 r35 r38.50. M2E uses the existing pair recipe,
  no LAB_EVERY43, LAB_SECOND_STOP=44.92. No guest address changes
  beyond the original stage-43 switch. Keep all earlier observations
  for the two-clip check. Never transfer an ownership event to a
  different boot, even when a pair or the MOV matches.
* Name the retained directory by lane and arm, e.g. 170VA. Use
  `python3 scripts/check_nikon_ownership44.py FOLDER MASTER MODEL SCENE --boot SHA256`.
  It reruns the session proof before joining packets. Historical
  reports are comparison outputs, not inputs to this command.
  For each build apply `stock_overlap` to the freshly verified
  `evidence` fields of VA and its original V1(R). Intersect failures
  by n, by chronological turn and by (turn, status) separately.
  [Passive CPU joins](../../scripts/check_nikon_quartet44.py) require
  live object episodes; null means unavailable, not intact. For the
  isolated IIP control include the unmodified model's iip_model.c
  (SHA256 66d7c4844ba12ac59b34656c729aae11bb53f262ff8c49187e236c35b06c6541)
  in a local C translation unit, initialize a fresh IipEval with the
  window enabled, geometry above and slots[8] set to the observed
  W8 word. Compare ev_window return and reason with each actual
  completion. This is a gate test, not a reconstruction of other
  live register state.

External checks, 29 December 2026, method only:

* [JKWTCN Z7 II v0.47.0](https://github.com/JKWTCN/z7ii-extensions/blob/6f328165fd8bd75e6264e6904000208bd959bf0b/extensions/plugins/movie_open_gate/open_gate_native_record.h#L283-L311)
  (MIT): capture both planes and outstanding uses before refill.
  Here the observed bank cannot be refilled until its three loads
  and W1C. That does not fence an independent source list.
* [xioi Z6 II](https://github.com/xioi/z6ii-cinematic/blob/7cc7612a5185c979eb9b6073b9ed0cf9bf922f66/z62_extensions/plugins/raw12_video.h#L221-L229)
  (PolyForm Noncommercial 1.0.0): compare source and generation
  across use, not RAW ring geometry. The [field note](https://github.com/xioi/z6ii-cinematic/blob/7cc7612a5185c979eb9b6073b9ed0cf9bf922f66/docs/research-notes.md#L2641-L2646)
  on RAW LOG waveform, Open Gate and 1080p30 is not native internal
  Nikon N-Log evidence.
* [Baeyens H.264 model](https://github.com/abaeyens/qemu-expeed/blob/6782fe28b42cbac4bb94fda9c6f0476f76263737/qemu/expeed6_h264.c#L274-L316)
  (GPL-2.0-or-later): a programmed address is not a load. In the
  base encoder count only actual IDR reads; V uses the separately
  verified per-input path. No dependency update.

<details>
<summary>Research graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-ownership44",
  "label":"Unmodified mode-10 control and per-input ownership in closed guest movies",
  "anchor":"nikon-ownership44",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_packet_order.py","scripts/check_nikon_ownership44.py","scripts/check_nikon_quartet44.py","scripts/run_nikon_ownership44.py","scripts/check_nikon_session.py","scripts/check_nikon_session_media.py","scripts/check_nikon_lifecycle.py","scripts/check_nikon_ledger.py","scripts/check_nikon_fence.py","scripts/check_nikon_supply.py"],
  "conditions":"No HDMI from boot, FHD30; VA stock EG, V0 guest no-store, V1 guest log. Independent queue and presentation checks. VL later STOP and passive ledger, M2E High return.",
  "limits":"Observation pass, not continuous recording. No physical encoding or native card support inference.",
  "nodes":[
    {"id":"claim.nikon-ownership44-meter","label":"The old exact-60 flag alone measures continuity at arbitrary length.","anchor":"ownership44-meter","hypothesis":"refuted","evidence":["static"]},
    {"id":"claim.nikon-ownership44-order","label":"The independent builder and load join agrees with 3,1,2 in all four archived per-input runs.","anchor":"ownership44-order","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-ownership44-risk","label":"On the four archived V runs 44 of 52 q=2 mod 4 and none of the other 152 pre-key inputs lack credit.","anchor":"ownership44-archive","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-ownership44-exception","label":"All eight verified exceptions received their chronological W1 write.","anchor":"ownership44-archive","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-ownership44-stock","label":"The guest color modification is required to reproduce mixed inputs and ordering failures.","anchor":"ownership44-stock","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-ownership44-lease","label":"In VL every first-row descriptor loses its original CPU word after return and before the count-gated copy.","anchor":"ownership44-live","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-ownership44-continuous","label":"Extending N-Log past 61 active loads restores a 60-frame consecutive presentation window.","anchor":"ownership44-live","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-ownership44-return","label":"The second M2E clip confirms an Off image at every presentation on both builds.","anchor":"ownership44-return","hypothesis":"refuted","evidence":["emulated"]}
  ],
  "edges":[
    ["exp.nikon-ownership44","depends_on","exp.nikon-session"],
    ["exp.nikon-ownership44","depends_on","exp.nikon-codec-order"],
    ["exp.nikon-ownership44","depends_on","exp.nikon-command-order"],
    ["exp.nikon-ownership44","depends_on","exp.nikon-fence"],
    ["claim.nikon-ownership44-meter","depends_on","claim.nikon-session-continuous"],
    ["claim.nikon-ownership44-order","depends_on","claim.nikon-session-motion"],
    ["claim.nikon-ownership44-risk","depends_on","claim.nikon-ownership44-order"],
    ["claim.nikon-ownership44-exception","depends_on","claim.nikon-ownership44-risk"],
    ["claim.nikon-ownership44-stock","depends_on","claim.nikon-ownership44-risk"],
    ["claim.nikon-ownership44-lease","depends_on","claim.nikon-ownership44-risk"],
    ["claim.nikon-ownership44-continuous","depends_on","claim.nikon-ownership44-lease"],
    ["exp.nikon-ownership44","depends_on","exp.nikon-supply"],
    ["claim.nikon-ownership44-return","depends_on","claim.nikon-ownership44-lease"]
  ]
}
```

</details>
