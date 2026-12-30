# Stage 46 · Does Internal N-Log require another AVC configuration?

<a id="avc46"></a>

**No reason found to change the Nikon W1 → AVC interface in these tests.**
This is **not** bit identity of every register write, continuity, approval
for hardware or proof the silicon accepts the stream. Offline, cold mode
10, HPD low, 1920×1080 at 30000/1001. Original Nikon REC, queue, AVC driver,
movie and file services on top of a [volatile guest menu](nikon-menu45.md)
and color change. FE, pixel arithmetic, IIP execution, device responses,
the actual H.264 payload and card are models. No new firmware, codec,
buffer ownership, address, timing, HDMI or model change.

<a id="avc46-inputs"></a>
## Which observations can answer this?

Prediction: a different image, but the **same programming contract** for
the same preset. A bit, width, address outside the allocation, different
format, order, missing completion or failed publication is a discriminator.
An address change is real: explain it by its own owner or leave it open.
The [178 isolated writes](nikon-route-scope.md) and [34 isolated modes](
nikon-encoder-capability.md) do not observe service in REC; the preset
sweep ends at the first wait.

| Per build, each row a separate cold recording unless noted | Observation, not interchangeable evidence |
|---|---|
| [43](nikon-session.md#session-card) A (stock Off), M0 (modified Off), M1 (modified On), take 1 | Same basic model, same saved setup and keys. No menu. 60 coded, four PX loads each. No complete CPU register stream. |
| [44](nikon-ownership44.md#ownership44-stock) VA (stock Off), 43 V0 (modified Off), V1R / V1 (On), take 1 | Separate per-input model. 60 taps **used**, not four PX events. VL has a later stop, 75 coded; not the equal-duration contrast. |
| [45](nikon-menu45.md#menu45-files) Guest #1 On, #2 On, #3 Off | Basic diagnostic model. Actual profile, row journal, CPU and lifetime; no complete AVC register values. Different initial conditions across clips. |
| 46 On and Off #1 | Same modified guest on both sides. Same model as 45. New **passive** AVC bus, constructor and allocation observations. No W1 dumps, IIP ring log or per-matrix store trace: compare actual register snapshots, not a second attribution of matrix instructions. |

In each older A/M0 and VA/V0 comparison, 180 projected events per take:
seven arms (offset/value), 133 slot records (one GOP and 132 input
words, 22 triples), 20 bank reads and 20 receipts. No equality claim
for clocks or other registers. C1.70: **110** differing input words in
each contrast, beginning with index 0. C1.62: **0**. Stock A versus
M1 and VA versus V1R/V1 give the same counts. These controls exclude a
unique N-Log interpretation of shifted addresses. The older extension
is not the later menu. A and M0 have different timings even with Off.

Only one new pair per build. Use [the same button sequence](
../../scripts/run_nikon_avc46.py) as 45 up to the idle barrier at 41.5 s.
The first pending On is cancelled. Only 29.8 s differs: Up selects On;
Right leaves Off. OK 30.4, button START 35, manual STOP 38, end 42.
Read back the choice, menu page and active then idle locks. Require the
guest branch and six padded RGB tables, both matrices, other profile
fields, active weights and register snapshot at each actual develop.
Not an equal-exposure test. Two paused/zero exits per pair member, distinct
from FAT closure. Compare the reduced On against the prior instrumented
first take through the last pre-41.5 barrier: 23,786 / 22,367 projected lines and the MOV itself match byte-for-byte
within C1.70 / C1.62 (TP/OW/VF/DI/PX, keys, panels, MC40/FW43/SC35).
This controls added observation, not every possible schedule.
No trace from another boot completes a missing observation here.

<a id="avc46-stores"></a>
## Live original instructions and actual transactions

EG1850 Thumb, virtual base 10020000h (subtract for file offsets). Compare
ordered (CPU, PC, offset, width, value), not register images. A [passive
extension](../../scripts/build_nikon_avc46.py) records EG stores after
execution. Pair those with QEMU dispatcher transactions on the h264
region at 24070000h; CPU1, width four throughout. Check register
arguments before the ordinary store. A model reply is not a CPU command. OS pointers naming the host
region are checked for consistency within a run, not compared as guest
addresses. Results below include unknown and transient words.

| Function / data | C1.70 | C1.62 |
|---|---|---|
| 32-byte preset copy / ROM row 14 | 10523E22 / 1091D754 | 105204C6 / 1091ABD4 |
| Setup / constructor | 104A4CD0 / 104BE39A | 104A3E00 / 104BA8DE |
| Triple builder / configuration | 104D9CC4 / 104BE748 | 104D63D4 / 104BAC8C |
| General STR R1,[R0,R2] / direct W1C STR R1,[R0] | 1051F25C / 1051F270 | 1051B900 / 1051B914 |

Observed opener [1,2,0], row 14 (FHD30 quality 0), triplets, GOP 15.
Peak/target 28/24 decimal Mb/s → target and peak shifted right by ten
at A80/A84 and A88/A8C. This is **not** the diagnostic payload rate.
E00/E04 = 8780/438h; E0C = 29 decimal, E10/E14 = 200F/Fh. Pitch
480 = 40000780h. E30/E34 = 100/41 **decimal** (High, level-like
4.1); E48 = 400h, E68/E6C = 3701/101h consistent with 8-bit 4:2:0,
not independent physical format evidence. The model's actual SPS is
High **4.0**, not 4.1. All 158 startup writes and 17 reads before
the first 438 index agree within build. Across builds the sole different
value there is +4B8 = C1CF1880 / C1CEEE00, not an input. Load context
+48h at 104D9D30 / 104D6440, writer LR 104D9D3B / 104D644B; value
equals observed R4+190h. Further use unresolved.

The [allocation audit](nikon-avc46-layout.md) separates W1 input, setup
and possible reconstruction. Output banks +470/+474 point at F1425000
and F9425000 (+494/+49C sizes 08000000/04000000), NAL rings +4B0/+4B4
at FE11C000/FE120000 (+4C4/+4C8 sizes 4000), not W1. Each +438
selects a slot for the next +43C value. Two initial triples, then for
**each** sync read C28, mirror to C30, read EA4 (4 NALs for the
IDR, 2 for a skip), write C30 again. Every third result includes
10000h then 20000h alternating over 1080h. ACK precedes +464=10h
and the twelve index/data writes for the next triple. Two programmed
triples remain unused. C00=2000h and a separate terminal sync give
8080h, direct receipt, +4AC/+4A4, second receipt and +4F0 shutdown
F→7→5→4→0. No extra coded frame at that sync. Within this window,
the modeled final bank offset equals the sum of MOV sample sizes plus
24 bytes per IDR (two four-byte prefixes, 12-byte SPS and 4-byte PPS
absent from MOV samples). Check the last VCL and the entire chain,
including file close, join and phase release, not just the first wait.

<a id="avc46-pair"></a>
## First difference and its consumer

| First take | Jobs / all W1 | Q / programmed | CPU writes / replies | Actual IDRs / pre-key | Coded / shown / repeats¹ | FE markers, IDRs 1,16,… |
|---|---:|---:|---:|---:|---:|---|
| C1.70 On | 80 / 74 | 72 / 69 | 594 / 150 | 5 / 4 | 63 / 62 / 57 | –,20,43,58,– |
| C1.70 Off | 81 / 74 | 72 / 69 | 594 / 150 | 5 / 4 | 63 / 62 / 57 | 14,blank,36,59,74 |
| C1.62 On | 77 / 73 | 69 / 66 | 575 / 144 | 4 / 4 | 60 / 59 / 55 | 13,20,43,58 |
| C1.62 Off | 76 / 69 | 69 / 66 | 575 / 144 | 4 / 4 | 60 / 59 / 55 | 4,27,42,– |

¹ Repeats = presentations beyond the first of each distinct decoded
input in that file. There are 58 / 56 skip samples per file, since
the first one presents the otherwise hidden IDR. Shows by source:
14,15,15,15[,3]. A dash is a W1 with no same-develop store, **not**
a skipped read. Matched markers are not a full W8 proof. Among reads
before manual STOP the markers coincide with the latest FE at
**2, 2, 3, 2** positions respectively. The non-latest matches in
each file lag by eight FE generations (~272 ms since W1); all listed
markers are post-START, but C1.70 Off FE74 is consumed in drain.
All 18 actual reads have no further observed W1 overlap before their ACK;
this does not rule out a write **before** the load or establish the
lifetime of earlier W8 data. No equal RAW hashes between On and Off.

| Build / choice | Accepted START / manual key / STOP (ns) | FS close (ns) | Final +4AC |
|---|---|---:|---:|
| C1.70 On | 35919062784 / 38005633368 / 38005868752 | 38620282624 | 17091917 |
| C1.70 Off | 35919009176 / 38001837288 / 38002200248 | 38619627824 | 17316760 |
| C1.62 On | 35941757768 / 38000583960 / 38001023808 | 38550626808 | 12600205 |
| C1.62 Off | 35944049288 / 38000679488 / 38001579288 | 38548553456 | 12798058 |

Within **each** pair exactly 110 CPU values change, all +43C, and no
change of CPU, store PC, width, offset, transaction order or count.
First difference at bus transaction 177, CPU write 160. Only read
145 / 139 differs, the terminal modeled +4AC byte count. Exactly
5 / 4 different VCL digests (all IDRs); all sync timestamps differ.
All 72 / 69 raw queue records and 69 / 66 bindings differ, counting
object pointers. The normalized CPU command difference is zero.
The acceptance claim concerns roles and geometry only: **not** identical
addresses, timestamps, generations, object identities or data.

On C1.70 the #1 RAW event already shifts (35.866467 vs 35.833185 s)
and so does the first W1 completion (35.894041032 vs 35.860671032 s).
Not proof that the transfer curve alone moves a clock. The queue begins
with card indices **2,3,4** vs **3,4,5**. Q3 is first in coded order.
Store **160** at +43C, index 0: Y **8DCE6000 vs 8E01F800**; index 1:
C **8DEE5E00 vs 8E21F600**. Confirmed by the first real PX read in
each boot. Coded sample 1 itself is edited out but supplies shows 2–15.
Within this build the first 66 programmed pairs exactly reproduce the address sequences
of **43 A** and **43 M0** respectively, with different content. Do
not subtract a constant: Off−On slot differences are +1 (52), 0 (14),
−29, +27 and −35 (one each). No order, stride or coding-mode change.
Across both arms every selected pair must match the two bases in its
constructor, node-77 submission, accepted packet, five-word pop and
builder. A fresh registration scopes the program. Split residence at
every actual overlapping W1 through ACK and bank replacement, not at
pointer inequality. In the structural comparison only, replace 43C data
by (triple, slot, accepted ordinal, submission ordinal, plane) after
those checks; keep every raw address, object, counter, writer interval,
tap, reply and difference. Never normalize actual pixels or freshness.

C1.62 repeats the first divergence, **opposite sign**. First RAW
35.890352 vs 35.924758 s; W1 35.917414648 vs 35.950771592 s.
Card indices **2,3,4** vs **1,2,3**. First programmed On Y/C as
above; Off 8D9AC800/8DBAC600. Differences −1 (52), 0 (11), +29,
−27 and +35 (one each). Neither side equals 43 A or M0. The first
On model slot is the same on both builds but C1.62 has a marker
where C1.70 lacks one. This is not a fixed extra displacement in
the N-Log adapter. The choice precedes the timing and allocation
differences; the earliest scheduler cause is not isolated.

For example, C1.70 On Q3 frame C2D0AFC0 / descriptor C2D26D78 vs
Off C2D0CF40 / C2D07350. The producer selects a different pooled
object **before** the builder reorders it. On: both planes programmed
by 36.267261384 s, W1 develop 16 at 36.294481032, IDR at
36.299766176, ACK at 36.366550936. Off: programmed by
36.266036312, W1 develop 17 at 36.294481032, IDR at 36.299393040,
ACK at 36.366141920. Loading a complete W1 alone does not establish
a single FE source.

C1.70 Off **sample 16** is an explicit negative. Q18 goes to slot 32,
Y 9107E000 at 36.667586792 s. The actual load at 36.799943040 s is
all-zero Y and C; no prior completed W1 to that area. The receipt is
at 36.866691920 s. A later write at 38.496783528 s is not its producer.
A zero NV12 plane is not a neutral black image. The MOV preserves the
bad input. This is a failure of input provenance, not a missing slice
or evidence to change the AVC format. More generally, degraded inputs
exist even on [unmodified Nikon](nikon-ownership44.md#ownership44-stock).

Q18 selects card slot 19 on **both** On runs, W1 turn 20,
develop 23. C1.62 Off selects slot 18, W1 turn 27, develop 30.
C1.70 Off selects **20**, not 19, even though its turn 20 also
produced slot 19. At 36.767545000 s develop 32 writes both W8
mirrors. At 36.795031032 s the channel-0 IIP counter reaches
28 before increment (turn 29, row 4). No observed scheduled
`PX path` for **any** window that turn, then the load 4.912008 ms
later. Turn 30 writes slot 21. In C1.70 On, turn 29 **does**
write slot 20 at 36.828401032 s, but *after* its IDR 16 and
to a different destination than its Q18. Neither C1.62 case has
a scheduled path on turn 29 either; both actually load prior W1.
Compare the [timer counter](../../patches/qemu-9.1-avc-observer.patch)
and [path probe](../../patches/iip-663416a2-bars.patch) between
`TP ... iip 28 0` and `TP ... iip 29 0`. Absence of that observation
does not say whether the row lacked a valid route or the model
could not trace it. Do not equate an IIP tick or W8 store to W1.

<a id="avc46-carry"></a>
## Source credit and the third file

Rechecked each original 45 cold triple against the two respective
masters. Count **251 On jobs + 156 Off jobs**, not 407 pictures.
[Six files](nikon-avc46-tags.md) contain 303 coded, 297 shown, **21**
actual reads and 282 skips. Six first samples are not shown directly.
16 verified visible sources; stricter credit requires FE after accepted
START, consumed configuration, W8 ownership, IIP, **both** W1 planes,
actual pre-key PX read, lifetime to ACK, VCL, original FAT and independent
edit-aware decode. Only ten pass:

| Build | On #1 | On #2 | Off #3 |
|---|---|---|---|
| C1.70 | FE43,58 | FE107 | FE140,185 |
| C1.62 | FE43,58 | FE91 | FE139,184 |

This is 6 On and 4 Off. Do not add a cold
repeat of #1. The reduced pair separately observes markers and bytes,
not a new full W8 lease. Purity **BLOCKED**, continuity **FAIL**.

All ten also happen to be newest at the load. Eleven verified sources
are newest by FE alone: C1.62 #1 FE13 loses the lease despite surviving
pixels. Missing or mixed inputs are not fresh by default.

[Replay](../../scripts/check_nikon_avc46_carry.py) #3 sample 16 in each
archived triple: W3 read of W8 at ED9BEC00 / ED0EAC00, develop
161 / 160, turn 29. At 60.809406776 / 60.799449560 s, each reads
75,090 ranges, writes 864 rows of 1024 bytes **after** the reads,
then seals. Never retroactively credit these stores. Each reader
touches 3,413,730 distinct active addresses (2014 × 1695, pitch 2016;
two trailing bytes per row untouched), 5,343,106 byte reads including
repeats, of which 2,120,172 on the receiving C side. Count the last
actual writer per byte using half-open row spans, not the latest object
whose allocation spans the address.

| Build / writer between clips | ns | Bytes read incl. repeats | Distinct | Of reads: into consumer C | Origin in prior writer |
|---|---:|---:|---:|---:|---|
| C1.70 W3 | 46738076824 | 16 | 8 | 16 | Y |
| W3 | 47538878488 | 760520 | 537322 | 0 | Y |
| W4 | 47538878488 | 6 | 6 | 4 | 4 Y + 2 C |
| MIPU 132 | 55878045000 | 2488 | 1536 | 1918 | 1508-byte stores |
| W5 | 56939139576 | 420538 | 294620 | 0 | C |
| C1.62 W3 | 39020667976 | 949271 | 671076 | 0 | Y |
| W3 | 56328522360 | 1269658 | 680314 | 1269658 | Y |

Gap totals **1,183,568 / 2,218,929** reads, **833,492 / 1,351,390**
distinct. C1.62's first contribution is after file one closes and
before the second START; the others follow closure of file two.
All W3 hits are inside 1920×1080 luma stores (1,316,096 bytes
between active Y end and C start); W4/W5 are 1024×576, with
644,096 / 200,704 byte gaps. Not reads of writer padding. In
particular, **W5 chroma is read as luma** at the same address.
Zero direct last writers in either prior START…close window, no
unseen or changed ranges for these two reads. The inter-clip W3/W5
stores have no usable develop/turn ID (both zero); their earlier
inputs and what survives scaling cannot be traced recursively.
**BLOCKED** for earlier movie pixels or their absence. Not a count
of distinct decoded pixels; both IDRs have 15 presentations.

The [file analysis](nikon-avc46-tags.md) distinguishes actual samples
from signaling. No profile discriminator established. Do not infer
the editor's behavior or a transfer function from ranges on different
RAW. [External comparison](../nikon/native-comparison.md#stage-46--width-is-not-precision):
the Z7 II report is a different pre-AVC output and container. A 12-bit
Z6 II counterpart is **UNKNOWN**.

<a id="avc46-replay"></a>
## Scope and reproduction

Reproduction uses the host [storage contract](../research-storage.md),
one heavy tree at a time. Same EG masters, tools and guest b module
as 45, pinned QEMU 663416a2eebf9ea67c6e4fd3bfe5e05606525975 derivative
(binary SHA256 9e15ba3a1f83e0c28e84841f02f2e686f0ed4b1e85719edc667b66db980b0afd).
The observer is not a replacement binary. Use the same offline compiler,
read-only mounts, no network and the 45 acquisition recipe with:

* Build [the probe](../../scripts/build_nikon_avc46.py) instead of the
  fence alone. Mount its avc46.so read-only as /observer.so.
* [First take](../../scripts/run_nikon_avc46.py): LAB_UI45=On or Off,
  LAB_SESSION43=M0, end-at 42. Retain LAB_INPUTS, LAB_OWNER, LAB_BYTES;
  no LAB_ROWS, LAB_ROW_PC, LAB_W1, DIRECT or EVERY mode. Use full
  admission (12 GiB; reason: legacy LAB_BYTES, all IDR and AVC bus
  records through drain). Stream-filter only non-h264 memory_region_ops
  lines, not guest or producer observations. Use fresh sparse cards,
  retain FAT and verify the exit, sidecars and MOV before scratch removal.
* Keep the separately sealed record case, guest hash, events, fixture,
  input and register dumps and button captures. Run
  `python3 scripts/check_nikon_avc46.py MASTER LANEOn LANEOff --boots HASH_ON HASH_OFF`
  with lane 170 then 162, independent point-log hashes and the exact
  per-build files. [Compare](../../scripts/check_nikon_avc46.py)
  `archive(path, seal, every)` via `contrast` only within model and
  build. Compare `prefix` only to the same build's first On. Replay
  [menu45](nikon-menu45.md) in full and then
  `python3 scripts/check_nikon_avc46_carry.py TRIPLE RECOMPUTED_REPORT --boot HASH`.
  Preserve the 45 acceptance criteria; no archived success as a substitute.
* Fast negatives cover omitted register evidence, width and order, bank
  identity, stale owners, repeated reads, padding, Y/C exchange, wrong
  pitch or pool, hidden IDR and a foreign session. No camera access.

**Decision:** leave the descriptor adapter, 3/1/2 builder, driver,
bank service and guest file path alone for this FHD preset. This does
not certify a physical DMA layout, level, actual hardware encoding,
broad recording reliability or 10-bit support. **Next experiment:** pair the failing C1.70 Off Q18 with On Q18
at the original IIP row programming, commit and completion. Trace
only the owners of those two destination pairs, including retained
rows from before registration. A different selected row despite a
matching committed pair points to model selection; absence of the
matching commit before consumption points upstream. Do not repair
either by rewriting AVC addresses.

<details>
<summary>Evidence graph · actual REC AVC contract</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-avc46",
  "label":"Matched menu first takes: actual EG stores, resident inputs, terminal status and guest MOV",
  "anchor":"avc46",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/build_nikon_avc46.py","scripts/run_nikon_avc46.py","scripts/check_nikon_avc46.py","scripts/check_nikon_avc46_carry.py","scripts/check_nikon_session.py","scripts/check_nikon_menu.py","scripts/check_nikon_menu_ownership.py","scripts/check_nikon_avc_inputs.py","scripts/check_nikon_avc46_layout.py","scripts/check_nikon_avc46_tags.py","scripts/check_nikon_lineage.py"],
  "conditions":"Cold first REC via volatile menu On vs Off, no HDMI, mode 10 FHD 30000/1001 with IDR/skip model. Separate prior triples and stock controls.",
  "limits":"Supports a compatible programming contract, not raw identity, W8 purity, continuous recording or physical EXPEED capability.",
  "nodes":[
    {"id":"claim.nikon-avc46-contract","label":"The two guest choices use the same FHD programming and service contract after matching actual input roles through terminal status.","anchor":"avc46-stores","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-avc46-identical","label":"All CPU writes including the programmed W1 addresses are bit identical for the two menu choices.","anchor":"avc46-pair","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-avc46-blank","label":"A returned bank guarantees a preceding completed W1 for every actual load in the matched Off file.","anchor":"avc46-pair","builds":["C1.70"],"evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-avc46-carry","label":"Third-take sample 16 includes pre-START active byte reads from gap writers, not just row padding.","anchor":"avc46-carry","evidence":["emulated"],"hypothesis":"supported"}
  ],
  "edges":[
    ["exp.nikon-avc46","depends_on","exp.nikon-menu45"],
    ["exp.nikon-avc46","depends_on","exp.nikon-avc46-layout"],
    ["exp.nikon-avc46","depends_on","exp.nikon-avc46-tags"],
    ["claim.nikon-avc46-contract","depends_on","claim.nikon-menu45-choice"],
    ["claim.nikon-avc46-contract","depends_on","claim.nikon-avc46-slot"],
    ["claim.nikon-avc46-contract","depends_on","claim.nikon-encoder-fields"],
    ["claim.nikon-avc46-contract","depends_on","claim.nikon-avc46-pixels"],
    ["claim.nikon-avc46-identical","depends_on","claim.nikon-avc46-geometry"],
    ["claim.nikon-avc46-blank","depends_on","claim.nikon-avc46-pixels"],
    ["claim.nikon-avc46-carry","depends_on","claim.nikon-menu45-files"]
  ]
}
```

</details>
