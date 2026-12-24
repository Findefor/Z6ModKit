<a id="nikon-ledger"></a>
# One cold boot: original W1 owners and the last CPU writer of W8

**C1.70 PASS; C1.62 verification PASS. Recording criterion FAIL.**
Private emulation with stock modules at runtime base 0x10020000; all PCs
below are runtime addresses. Hardware NO-GO. Each guest is a separate
witness, never a cross-boot address join.

## Question and prediction

Does the encoder get the wrong surface because an ACK is missing or DMA
is late, or are the two command streams already ordering *different
owners*? If DMA alone is at fault, a failed take still names the correct
queue object. If a stale W8 list entry is the cause, a release can precede
the corresponding copy even though the same list node is retained. A
pointer or numeric Y match alone cannot prove either hypothesis.
Compare the same row on successful and unsuccessful turns. Follow
[the original pool](nikon-w8-lifetime.md), [shadow](nikon-w8-shadow.md)
and [AVC](nikon-owner.md) protocols under the #101 **color** arm; no
W8 selection, W1 binding, second developer or read override.

## Two branches, one frame

The tracer records instruction registers, not a reconstruction from the
final movie. For the 60 samples per build, all 120 joints bind the **same
frame pointer** from the +94 (W8) and +A8 (W1) assignments, within the
same overlapping assignment/clear intervals. The identity key is object
plus the observed pool +10 removal episode, not just its heap address.

* W1 pool **C235EC10 / C235BFD0**. At the Y/C constructor
  **103098B6 / 1030907E**, the two operands supply +2C/+30. Track
  membership by header and node through the +50 frame and +70 builder
  lists. The frame stores +A8 at **102645B2 / 10264476**. For the
  scheduled outputs, +70 pop → pointer store **10264E98 / 10264D5C**
  into job+738+4r → indirect +2C load → shadow store
  **102BF7D0 / 102BF41C**. MMIO **103BF8D4 / 103BEB38** publishes
  the Y word at 20102204+40h×row. Check the actual DMA pair and
  separately allow no completed DMA on an ineligible W8.
* Enqueue uses the *object +18h*, not the start of the object. Its
  copied words 5/6 are the pair. Join at the queue return while +A8
  still refers to this object, then the grouped descriptor, six MMIO
  words, synchronous Y/C read, joint digest, IDR, original MOV and bank
  W1C. The clear at **10266F3E / 10266E02** is **before** the encoder
  read on all 120 targets. It is not a last-use fence: in every case the
  next observed +10 removal of that object is **after** the group ACK.
  Do not call re-insertion into +10 a new use: it can happen immediately
  during creation of the preceding episode. No early re-rotation is needed.
* W8 pool **C235EA40 / C235BE00**. Bind the initial +2C store
  **10308A2A / 103081F2** and the enqueued +90 node separately from
  +50. At frame release **10266EDC / 10266DA0** the frame pointer
  and descriptor match; observe common free entry and the return to
  the immediately following frame-slot clear, not a guessed allocator
  outcome. A zero clear is not a typed success return. At +90 removal
  require the same node episode, stack, CPU copy dispatch
  **102CE544 / 102CE190**, last original +2C CPU overlap, memcpy to
  job+18+68h×r+2C, final shadow store **102BF7A6 / 102BF3F2** and
  actual W8 MMIO word and take. The stamp is the last overlapping
  EG CPU store before dispatch, not a DMA watch or a hardware assertion.

### Original address results (60, each build)

| Observation | C1.70 | C1.62 |
|---|---:|---:|
| Same W1 object episode as programmed AVC input | 18 | 15 |
| Same and W8 in the two current model stores | 13 | 10 |
| Same and W8 copied before its observed free | **11** | **10** |
| W8 free before list pop | 23 | 15 |
| Changed +2C value relative to its original shape | 21 | 15 |
| Foreign (neither current store) | 19 | 15 |
| Actual W1 completions / missing | 55 / 5 | 58 / 2 |
| Current / older / foreign W8 read / before REC | 13 / 30 / 14 / 3 | 10 / 37 / 12 / 1 |
| Distinct decoded / coded | 58 / 60 | 59 / 60 |

Both runs start at IIP turn 14. For one-based sample **s** the selected
Y belongs to submission **s+2** (55 / 45 times) or **s+10** (5 / 15
times). The AVC group is already programmed in **3,1,2** order: at
the first sample of a triple it wants **s+2**, at the others **s−1**.
These are measured identities, not a rule for choosing a buffer. The
additional eight is a new publication on the same row before use.
The destination difference therefore exists before IIP issues a write,
not because the later read was early or because DMA changed addresses.

For example, row 5 at samples 1, 9 and 25 on **both** builds:
submission 3 → target 3, 11 → 8, 27 → 27. The first and third read
current data, the second is older. On C1.70 sample 9 the target packet
was queued at 40,228,909,584 ns. Submission 11 arrived at 40,328,758,640;
the row was published at 40,330,074,968; target slot programming began
at 40,363,019,264. At 40,556,867,376 the row was taken and at
40,563,130,760 the encoder read the other pair. Sample 3 selects 13
rather than the preceding command for 5; neither is target 2.
These are two different mechanisms. The command latch is tested separately.

### Foreign source classes

All foreign words follow a frame release while the original +90 node
remains enrolled. In C1.70 **14** are new aligned alternate-shape stores
at **10308CE4**, including D00D6600 twice, and **5** are allocator
links at **10118914**. In C1.62 **13** are alternate stores at
**103084AC** (D00D6600 once), one is an allocator link at **101188E0**,
and sample 20 supplies **C2C37430** from descriptor **C2D1C8A0** +2C.
Its exact final four-byte CPU0 store is ARM **10117090** (list unlink).
This last site has a PC/address/width witness and a later packed value,
**not** independent live register data. It is rejected by the alignment
gate like the allocator link. For the other short-run sites require the actual
register operand. An eligible alternate address does not turn a previous
surface into the current generation.

The original W8 assignments alternate the two registered addresses
30/30 on both boots. MIPU instead stores **both** every selected
period. On C1.70 samples 8 and 20 the descriptor changes from EDB82C00
to EF5A6A00 after release, and still hits a current model store. Samples
28 and 49 retain the same numeric word through early release. Hence
current pixels prove neither an intact lease nor exclusive producer
ownership. This refines, not reverses, the [source-phase](nikon-source-phase.md)
and [allocator observations](nikon-w8-source.md). No assertion about
physical multi-destination DMA follows.

### 300-picture holdouts without address changes

Prediction before the longer runs: ordinal differences +2 or +10,
no foreign +2C before release. Additionally freeze the C1.70 timing
observation before reading the long C1.62 ledger: from selected +A8
assignment to +94 release expect **two intervening TP iip ticks**, not
a fixed number of RAW edges. To +90 pop expect 3–4 ticks on relative
row 0 and 2–3 on row 1; no early release on 2 and 3. Count events in
trace order, not rounded frame periods. Test with the live300 key
schedule, new cold boots, same plugin and no short baseline argument.

| 300 coded, including the picture hidden by the edit | C1.70 | C1.62 |
|---|---:|---:|
| Same W1 object episode | 98 | 94 |
| Above plus current W8 store and exact read | 61 | 56 |
| Above plus original +2C value | 56 | 51 |
| Above plus no early W8 release | **51** | **51** |
| Above plus newest RAW at sync | 51 | 0 |
| W1 selection +2 / +10 versus sample index | 295 / 5 | 282 / 18 |
| W8 freed before pop, relative rows 0 / 1 / 2 / 3 | 75 / 68 / 0 / 0 | 75 / 55 / 0 / 0 |
| Foreign / changed to other live address / same word after release | 123 / 14 / 6 | 119 / 11 / 0 |
| Actually written W1 rows / absent | 270 / 30 | 280 / 20 |
| Read current / older / foreign / before START / unbound | 61 / 125 / 95 / 8 / 11 | 56 / 134 / 101 / 3 / 6 |
| Distinct decoded pictures, not proof of owner | 279 | 284 |

All **600** objects have the common frame join, clear before read and
next +10 rotation after group ACK. Both initial W8 assignments alternate
150/150. The release prediction holds on all four boots (720 samples
including overlapping short scenarios, not 720 independent trials).
Two or three RAW edges intervene; **three** on 298 / 249 long samples.
Rows 2 and 3 pop after 1–2 and 0–1 IIP ticks respectively. All 242
foreign words in the long runs have a final CPU overlap **after** free.
Of these, 93 / 99 are alternate shapes and 29 / 16 allocator words.
The remainder have exact CPU word stamps but no live store operand:
C1.70 #197 zero at 103086A2; C1.62 #20 as above, #132 and #272
zero at 10307E6A, #185 C2CC5BC0 at 10370446. The count of bad
scheduled sources need not equal that of bad encoder reads. Some
have no DMA; some reads use old data. Never remove these from the
denominator. All current pictures have distinct input hashes, but only
C1.70 has no newer RAW at sync. Even the conservative 51/300 are
**not** a stock N-Log recording: the color hold, model timing,
double MIPU output and diagnostic codec remain.

## Release context recheck after #102

**C1.70 and C1.62 host replay PASS; the old context check is refuted.**
Keep the descriptor, frame, instruction sites and expected LR, but put
REL94 on CPU1 and the descriptor FREE and CLR94 on CPU0. Separately
move just the clear, change the entry SP, change the caller SP, or
change the descriptor FREE LR. Test a release on each side of the
consumer pop in each original short guest. The verifier at af00189
accepted **18/20** changes without a different result. Only the two
early LR changes failed. The revised join rejects all 20.

The wrapper at 102CE6B2 / 102CE2FE saves R4 and LR, calls common
free on the child (+4) with SP−8 and LR 102CE6C5 / 102CE311, then
restores the stack and tail-calls it on the descriptor. Match those
entries to the original object, saved registers and frame. The first
instruction back at the +94 clear must have the original SP and the
same Thumb return link as the descriptor free. The observer sees the
clear instruction **before** its store. This proves a return to the
caller, not successful heap reclamation. A changed overlapping word
after return is a CPU store, not proof of an allocation or a new
descriptor. Use a new pool acquisition to distinguish a new episode.

Require one CPU inside this witnessed call. There is no scheduler
handoff proof in these logs; reject an apparent migration inside this
short span as **unproven**, not impossible. Do not equate assignment,
release and copy tasks: for the original 300 turns, release differs
from W1 assignment CPU on 148 / 147 and from copy CPU on 152 / 153.
There is no observed CPU change inside the selected calls.

Recheck both 60 and 300 ledgers and both 60-picture grouped arms
(+440 and CMD) of the [command test](nikon-model.md) on each build:
eight unmodified logs, 960 at-sync checks plus 240 chronological
checks of overlapping windows. No reported row changes. For early
returns the original field `source_free` marks **entry**, and
`source_freed` now requires the return before pop. For the other order
require the staged +2C word written by the copy before REL94, not
just dispatch. This bounds consumption of that word, not last access
to all pixels. Neither window proves continuous data until AVC.

## Original writer recheck after #104

On the saved short runs (C1.70 / C1.62), substitute the unlink PC
101170C4 / 10117090 for the final +2C stamp wherever the original
stream shape still supplies that word. Keep the sequence, CPU, span
and value. The old join accepted 39 / 45 substitutions. The revised
writer check rejects all 84 on the saved row witnesses. For a stamp at
shape sequence + 1, match the shape PC and CPU before classifying the
store. An overlap after the caller return can still have only a PC
witness; it does not prove register data or allocation.

The 60 and 300 ledgers and both grouped command reports retain their
prior fields. The six [fence](nikon-fence.md) arms retain all 360
joined rows against the #104 code. Host checks only, no guest rerun.

## Controls and reproduction

Repeat [active capture](nikon-active.md#reproduce-privately) on the same
pinned model and ELF, LAB_ACTIVE=color, without new guest stops.
Build the read-only plugin against that QEMU 9.1.0 tree, using the same
single-threaded icount execution and compiler as the row probe:

```sh
cc -Wall -Werror -fPIC -shared -O2 $(pkg-config --cflags glib-2.0) \
  -I"$qemu_src/include" scripts/nikon_ledger.c -o "$private/ledger.so" \
  $(pkg-config --libs glib-2.0)
```

Set QEMU to scripts/nikon_row_qemu.sh (inside the isolated container),
LAB_ROW_ELF to the original active ELF, LAB_ROW_PLUGIN to the plugin
and LAB_ROW_BUILD to the exact build, no explicit word watch.
Pin plugin SHA-256 `aea346490892cfa92fcd267cc78305707ffe3e561809577fcbe2df277498f724`;
the fixture hashes the launcher, **not** the mounted files. Record their
hashes separately. Check each guest with:

```sh
"$py" scripts/check_nikon_ledger.py "$guest" --elf "$elf" --plugin "$plugin" \
  --model "$qemu" --iip "$iip" --tape "$tape" --baseline "$color60"
"$py" -m unittest discover -s tests -p test_nikon_ledger.py
```

Against #101 color, initial hashes, **19,325 / 19,525** ordered record
events (TP/RS/RP/OW/BY/VF/AC/PX) and whole MOV bytes agree. Both
hosts paused and exited 0; PCM length is not scene synchronization.
Remove the table store, W1 assignment, W1 clear, free, +94 clear, +90 pop,
copy or original writer, or shrink the original CPU overlap to a byte:
all nine in-memory changes reject on each build. No changes to originals.

Next: is the two-tick release tied to a completion indication or
another consumer? Distinguish model timing from actual firmware
on a different schedule; never substitute the previously observed address.

<details>
<summary>Evidence graph · Original W1 owner and W8 release timeline in one guest</summary>

<!-- research-graph -->
```json
{
  "id": "exp.nikon-ledger",
  "label": "Original W1 owner and W8 release timeline in one guest",
  "anchor": "nikon-ledger",
  "runs": {"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts": ["scripts/check_nikon_ledger.py","scripts/check_nikon_active.py","scripts/check_nikon_owner.py","scripts/check_nikon_w8_source.py","scripts/check_nikon_w8_lifetime.py","scripts/check_nikon_w8_shadow.py"],
  "conditions": "Cold 60 and 300 unredirected FHD captures on both builds with read-only pool, CPU, MMIO and group observations.",
  "limits": "Emulated diagnostic color and AVC. PC-only heap overlaps lack live register data. No physical lifetime inference.",
  "nodes": [
    {"id":"claim.nikon-ledger-original-writer","label":"A PC-only overlap can replace the original stream writer at the same sequence in the revised check.","evidence":["static"],"hypothesis":"refuted"},
    {"id":"claim.nikon-ledger-context","label":"The two common-free entries and caller continuation match one stack and CPU per observed release.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-ledger-orders","label":"Linear W1 submissions, occasional later publication and 3,1,2 grouped targets already differ before the DMA.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-ledger-release","label":"Every foreign scheduled W8 in these active runs follows +94 release while the original +90 membership remains.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-ledger-early","label":"The target W1 object starts another pool rotation before the programmed read.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-ledger-fence","label":"What input causes the two-tick release before the four-row consumer is finished?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["claim.nikon-ledger-release","depends_on","claim.nikon-ledger-original-writer"],
    ["claim.nikon-ledger-release","depends_on","claim.nikon-ledger-context"],
    ["claim.nikon-ledger-orders","depends_on","claim.nikon-active-bank-dma"],
    ["claim.nikon-ledger-orders","depends_on","claim.nikon-handoff-lag"],
    ["claim.nikon-ledger-orders","supports","question.nikon-handoff-owner"],
    ["claim.nikon-ledger-release","depends_on","claim.nikon-w8-retained-node"],
    ["claim.nikon-ledger-release","supports","question.nikon-w8-release-frame"],
    ["claim.nikon-ledger-early","depends_on","claim.nikon-owner-ack"],
    ["question.nikon-ledger-fence","depends_on","claim.nikon-ledger-release"]
  ]
}
```
</details>
