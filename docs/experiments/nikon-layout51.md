# Which address rule reaches W8? · stage 51

<a id="layout51"></a>
**Answer on C1.70 and C1.62: +2 bytes per x+2, and 1,130 UV rows
in Nikon's generic address/extent arithmetic for (tag, fmt)=(1,2).**
Not a decoding rule for EXPEED 6. The actual job-9 caller uses a
different interface: relative planes, pitch and format sent to channel
8. The recorder consumes **W2**, not a CPU crop of W8. On this bench
W8 still has only 565 active byte-chroma rows. The initially set
MIPU +E14 is explicitly rewritten, not permanently clear in mode 21.

Offline, Hardware NO-GO. Stock EG routines on copies plus observation
of the [stage 50](nikon-source50.md) modified mode-21/job-9 preview:
FHD25, no HDMI, existing guest value queues and pre-byte diagnostic
tap. Not a stock recording, a new file result, a timing repair or a new
packing model. Master load base **10020000**; hex addresses below are
runtime addresses unless stated. For ROM file offsets subtract that
base; not applicable to RAM or MMIO. Build hashes in the graph below.

<a id="layout51-arithmetic"></a>
## Three independent predictions [static, emulated]

Does a change in **fmt** make x+2 advance three bytes instead of two?
Does **tag** choose one or two UV strides per y+2? Does the end
exclusive move from 5,125,680 to 6,834,240? Before running, keep these
tests separate from the port code. Run the existing four constructor
controls unchanged, then the whole constructor per real base with a
zeroed object, resource reference and isolated CFG. Return all 104 bytes;
compare +18 through +67 inclusive against the actual 26-word copy.
The first 24 bytes include managed fields, not interchangeable pointers.

| Original operation | C1.70 | C1.62 |
|---|---|---|
| Constructor | 10308690 | 10307E58 |
| Y / UV origin | 103A5668 / 103A568C | 103A493C / 103A4960 |
| +94 span / separate span slice | 1026A164 / 1026A1DC | 1026A028 / 1026A0A0 |
| Port call → wrapper → builder | 102BCC1E → 102BF6F4 → 102B8648 | 102BC86A → 102BF340 → 102B8294 |
| IIP packer → channel 8 | 103C014A → 20100600 | 103BF3AE → 20100600 |

Keep the measured A/B bases, both pitches and the C−Y gap fixed for
the first four arms. The narrow constructor is a separate matched
control. All five accepted by the isolated slices. Mixed inputs are
**never** published. Four records × five arms × 19 origins = 380
paired Y/C measurements per build outside the unchanged controls.

| tag,fmt | pitch | x+2, Y / UV | y+2, UV | C−Y | span | word 0 |
|---|---:|---|---:|---:|---:|---|
| 1,2 measured | 3024 | 2 / 2 | 6048 | 3417120 | 6834240 | 09010001 |
| 2,0 | 3024 | 2 / 2 | 3024 | 3417120 | 5125680 | 09000201 |
| 1,0 | 3024 | 2 / 2 | 6048 | 3417120 | 6834240 | 09000001 |
| 2,2 | 3024 | 2 / 2 | 3024 | 3417120 | 5125680 | 09010201 |
| 2,0 narrow | 2016 | 2 / 2 | 2016 | 2278080 | 3417120 | 09000201 |

For the even x in {0,2,4,16}, y in {0,1,2,3}, set a valid 2×2
rectangle. Also test (2012,0), (0,1128), (2012,1128). Odd y tests
arithmetic only. With P=pitch and y starting at zero, Y delta is
P×y+x and UV delta is P×floor(y/tag)+x for these arms. At y=0…3
the UV row multipliers are 0,1,2,3 or 0,0,1,1. Last pair origin for
wide A: EDEC405C / EE20647C; B: EF8E7E5C / EFC2A27C. No plane data
is fetched by these helper tests.

Read hooks relative to the record (hex, descriptor D=record+18):
Y reads +18 byte, +1A/+26/+28 halfwords and +2C word. UV substitutes
+1C and +30. Each extent reads +18, +1A, +20 and +2C/+30; neither
origin nor span reads +19. For tag 1 the span is C−Y + height×P.
The window path **does** read +19 and +18, pitches +1A/+1C,
dimensions +22/+24 and bases +2C/+30 (UV twice). It does not read the
two origin offsets. This refutes a three-byte x increment **in these
helpers**, not packed storage. Byte origins in an API need not be bus
byte positions.

<a id="layout51-caller"></a>
## Which copies actually run? [static, emulated]

Two address pairs, not four buffers. A=EDB82C00/EDEC5020,
B=EF5A6A00/EF8E8E20. Both builds: A, B, A, B. Each constructor
object's +04 ultimately points at its own resource pair at object+70.

| Build | Four source records in order | MIPU request → copies | Job descriptor D → window |
|---|---|---|---|
| 1.70 | C2D0B478, C2D0B500, C2D216B8, C2D21740 | C235EF94 → C235F140, C235F1A8, C235F210, C235F278 | C235F364 → C2BBC558 |
| 1.62 | C2D16758, C2D167E0, C2D086A0, C2D08728 | C235C354 → C235C500, C235C568, C235C5D0, C235C638 | C235C724 → C2BBC3B0 |

* MIPU: request+1AC+68×i, original loads and matching stores on CPU0.
  Two halfword clears at 102BFD86/8A or 102BF9D2/D6 change +26/+28
  from (4,4) to (0,0) before START. At A, applying the isolated helpers
  would change EDB85B44/EDEC7F64 to EDB82C00/EDEC5020. This does **not**
  establish physical cropping. The RAW input (4,4) is another interface.
* IIP: offer of the first constructor record → value FIFO → J+18,
  D=J+30. In the report, record=J+18+68×row and descriptor=record+18.
  N101 lines 119390 → 120858/60 → START 124361 → delta
  124387; 104644 → 106420/22 → 109881 → 109907. The queue's final
  copy is a **shim**. In the new observation immediately before the
  actual Nikon wrapper, the seven D words match the original offer
  including (4,4). The wrapper programs Y relative 0, C relative
  342420 hex. Both offset variants produce the same 13 channel words:
  `09010001 15500 0 0 BD0 BD0 0 0 046A07DE 0 342420 0 0`.
  Preserve the initialized flags from the master's scatter entry;
  zero-initializing the window loses 15500.
* Publication: 102BF7A4 / 102BF3F0 loads Y from the selected record
  J+18+68×row at +2C, not an absolute C address from every row.
  Verify the published value, ordinal, slot, matching memory and
  IIP reads separately. An old address can have fresh contents.

| Build FE/dev | IIP/request | bank.row, publication | D for that row | age of address ns | selection ns | W8 → W2 | first read |
|---|---|---|---|---:|---:|---|---|
| 1.70 75/77 | 1097/348 | 0.2, 67 | C235F434 | 287783232 | 36872237848 | A → EAA20000 | W3 |
| 1.70 76/78 | 1098/349 | 0.3, 76 | C235F49C | 8014184 | 36912240072 | B → EBD85600 | W3 |
| 1.62 74/76 | 1098/349 | 0.1, 66 | C235C78C | 247754936 | 36872237848 | B → ECA73A00 | W1 |
| 1.62 76/78 | 1100/351 | 0.3, 76 | C235C85C | 7460456 | 36952242296 | B → EBD85600 | W3 |

No direct branch or Thumb pointer hit for either origin in the checked
master search; not proof against indirect use. For the conditional
publisher 1026A122 / 10269FE6, the actual 0x413 result was 0, not 1
or 2, in 140/140 and 139/139 job-9 calls,
including the two selected per build. Thus **neither** isolated length
slice is evidence of a current transfer. The other size stores at
1026A7BA/804 or 1026A67E/6C8 carry 638900 or 1BD400 hex, not the
measured W8 extents. No independent live CPU copy or cache range
resolves packing.

<a id="layout51-config"></a>
## Why +E14 differs [static, emulated]

**Prediction:** a static mode selector, a missing write and a later
explicit overwrite produce different histories at the same MIPU
instance (develop, channel 0, 20380000). M51 and F51 identify the
develop instance and channel; CPU1 comes from the paired instruction
and memory events. A late register snapshot
cannot distinguish them. Repeat only for the missing writer/reader
events, span gate and expanded write predicate.

The [6/7 experiment](nikon-intermediate.md) ends at the original START,
not the fourth image. Count from one: mode 7 writes 1 at store 412/429;
mode 6 explicitly writes 0 at 415/432. No RGB table upload or DMA job
in that isolated fixture. At its **first CONFIG** the live mode 21
also writes 1. Its controls +404/+408/+410/+42C are 2/0/0/2 with pitch
3024 both before and after the change. The earlier snapshot 0 was
correct for the selected late jobs, **not** evidence of different
initial selectors. No inference that mode 7 later does or does not reset.

| Stock PC, same role | C1.70 | C1.62 |
|---|---|---|
| Header → request+384=2 | 10264FCC | 10264E90 |
| Bind worker+A0 to section | 102C06DC | 102C0328 |
| Selector helper / byte setter | 102C1C88 / 102C1C9C | 102C18D4 / 102C18E8 |
| CONFIG / load section | 102E750E / 102E7946 | 102E7202 / 102E763A |
| LDRB → store 20380E14 | 102E81BA → 1036EA46 | 102E7EAE → 1036E24A |
| START store 20380008 | 1036C108 | 1036B90C |
| Covering zero stores | 1035D2EC/F0 | 1035C394/98 |
| Refresh prefix | 102C1EA4 | 102C1AF0 |

The original header sets +384=2 for 7, 11 and 21; 0 for 6 and
10 in the controls. Request+35C holds the parameter pointer, initially
CFG+93C. Its section +380, byte +EA is parameter+46A, initially
CFG+DA6 (C3C5ADE6). The setup helper writes **1 for 2, 0 for 0**;
1/3/255 leave a sentinel untouched. Null section does not alter it.
The refresh path rebinds the section without reapplying this setter.
The isolated refresh control stops before an optional calibration
service; the following data come from full guest execution.

| Mode 21 · virtual ns | C1.70 | C1.62 |
|---|---:|---:|
| Initial parameter binding | 33835633256 | 33875883056 |
| Six RGB uploads start…end | 33835964888…33836053016 | 33876161392…33876249512 |
| CPU1 reads 1 → MMIO 1 | 33836453672 → 33836453712 | 33876634840 → 33876634880 |
| START → first job | 33875959944 → 33876959000 | 33915782624 → 33916782000 |
| CPU0 clears word, then clears again | 33912408072, 33912718080 | 33952522200, 33952824080 |
| CPU1 reads 0 → MMIO 0 | 33975959712 → 33975959752 | 34015780136 → 34015780176 |
| Fourth job | 33996965672 | 34036788672 |
| +E14 writes / jobs | 140 / 141 | 139 / 140 |

First change observed in RAM: two word stores over C3C5ADE4 from a
generic zero-fill routine. The first already clears the byte; the
second writes the same value. Neither is a specific decision to
change W8 precision. The calling context of that clear is not captured.
Request +384 stays 2; only the initial table call has a non-null
upload source. The first refresh still reads the same byte address,
then writes 0 explicitly. Jobs 1–3 (develop 3–5) retain the original
1; **job 4 onward sees 0**. Repeated zeros count as writes. The
fixed-address store probe does not establish last writers for later
different section addresses. The register history is not a measurement
of its silicon meaning.

<a id="layout51-ports"></a>
## What mode does the recorder see? [static, emulated]

Reuse the [job 9 builder](nikon-route47-side.md), FHD, same W8
2014×1130. Compare 10/11 Off and 21 N-Log; 11→21 changes the log
selection, **not** the measured reader settings. Do not equate this
with equal exposure, color tables or pixels. The historic Off transition
independently yields 78→64 jobs on 1.70 and 80→69 on 1.62,
path/flags/depth 0/1/0→0/5/0, pitch 2016→3024 and corresponding
plane pairs. Those logs do not establish later mode-11 +E14 writes.

| Builder output | 10 | 11 | 21 |
|---|---|---|---|
| tag,fmt / W8 word | 2,0 / 09000201 | 1,2 / 09010001 | 1,2 / 09010001 |
| J+7CC / node 9 +29 | 0 / 0 | 1 / 1 | 1 / 1 |
| reader 2 +160,+16C,+178 (rows each) | 158 | 104 | 104 |
| reader +16A,+176 (width each) | 2048 | 2048 | 2048 |
| limit / midpoint | 255 / 128 | 4095 / 2048 | 4095 / 2048 |
| +68[7:4] nodes 6/14/15/16 | 0/0/0/0 | 4/0/4/4 | 4/0/4/4 |
| W2 output pitch | 1920 | 2880 | 2880 |

Cross **one field** on separate copies, keeping 3024 and geometry.
J+7CC=0 gives 158, 255 and all nibbles zero while +29 stays 1.
fmt=0 clears +29 but retains 104, 4095 and 4/0/4/4. tag=2 changes
the input command byte without clearing +29. No evidence that a
[shift of a command field](nikon-iip-nibble.md) shifts a pixel.
The selected channel-8 input and W2/SIDE output share word 09010001
but W2 is 1920×1080 at 2880 with C delta 33B900 hex. The presence
of the word does not prove which samples supply the output.

[JKWTCN capture.c](https://github.com/JKWTCN/z7ii-extensions/blob/74659343614cae0ae1377fb802076b9488a52cfe/extensions/plugins/movie_nlog/capture.c#L174-L221)
(MIT, checked 2026-12-31) also adjusts line packing, limits and
writer nibbles. Its HD condition is **1372×770**, aligned 1408,
ring 92, not these dimensions. Its [two-plane check](https://github.com/JKWTCN/z7ii-extensions/blob/74659343614cae0ae1377fb802076b9488a52cfe/extensions/plugins/movie_nlog/capture.c#L279-L377)
is a capacity test. All seven plugin blobs match revision
[83b73185](https://github.com/JKWTCN/z7ii-extensions/tree/83b73185aa3d680e2e541e27642f8d8341dd7355/extensions/plugins/movie_nlog)
and the supplied lab. Repeated the supplied synthetic descriptor
check: 4/4 rows, 20/20 rejected changes, 16/16 old overlap boundaries.
Not a Z7 II admission, image or firmware result. No dependency update.

<a id="layout51-extent"></a>
## Is a residual outside the old snapshot observable? [emulated]

First inspect the **complete** historical guest R/W stream, not just
the old RAM snapshot or the W2 counters. Check payloads, active masks,
command order, terminal stamp, cache provenance, tap writes and last
publication with the existing checks. No change to their limits.

**Bound first.** In both N101 record boots the allocator's record
pointers/counts/chunk sizes match the selector-4 ROM table
119938F4 / 1197AFAC for 1B, 1A, 1F. Resource 1A row 119938C4 /
1197AF7C (allocation lines 67164 / 46733); 1B ends at EDB82C00.
The two 1A slots are [EDB82C00,EF5A6A00) and [EF5A6A00,F0FCA800),
each **27,409,920 bytes**. Resource 1F starts at F0FCA800. Selector
5 instead returns F2D98C00 for 1A; neither a mode number nor an
unrelated register value establishes ownership. Check actual base/size
stores at 10308BB4 / 1030837C and owner link at 102CD78E / 102CD3DA.
This proves capacity and address bounds, **not** payload length,
current validity of a freed object, or exclusive ownership in hardware.

Only then widen the address predicates of the translated CPU-store
and address_space_write observers from 1,695 to 2,260 rows for A/B.
No extra RAM read or pixel dump. Enable from the first develop inside
[36.65,37.03) s until the first develop outside. Compare the selected
RAW → next RAW intervals to N101 by clocks, plane hashes, register
bytes, full selected and sweep rows, routes and transaction counts,
not merely FE ordinal. No new IIP tape needed: all four historical
jobs already logged every guest R/W through the instrumented evaluator,
including dry reads. The repeat is a **separate** producer observation.

| Per selected job | row writes per slot / bytes | IIP reads / total bytes | distinct read bytes |
|---|---:|---:|---:|
| Y | 1130 / 2275820 | 46020 / 3222934 | 2275820 |
| UV | 565 / 1137910 | 29070 / 2120172 | 1137910 |
| gaps, UV 565…1129 | 0 / 0 | 0 / 0 | 0 |

Each develop writes **both** A and B once each (interleaved rows,
2,014 bytes per write, success); no additional or translated CPU store
in either watched interval for that frame. The first uncached output
reads only the selected pair. Repeated reads explain 5,343,106 vs
3,413,730 bytes. W3 first except C1.62 FE74: W3 C2D02E61 rejected,
W1 first, no correction. W2 then reads 11/300 or 17/440 **command**
calls/bytes respectively, not another W8 plane. The dry reads, other
surfaces and host cache events are not attributed to W8. No attempt
to monitor arbitrary host writes or every CPU read.

UV row 564 byte 2013 is EE065E3D / EFA89C3D. At +5,125,680 UV row
565 begins at EE066230 / EFA8A030. The last hypothetical byte
(+6,834,239) is EE20743F / EFC2B23F. No reads or writes even
partly overlapping this additional 1,708,560-byte interval in the
respective probes. Unobserved RAM contents are **not** assumed zero.
A dense 12-bit row would need 3021+3; an adjacent split would need
2014+1007+3. Instead 2014+1010 untouched: neither a dense transfer
nor such an in-row residual transfer here. This does not exclude an
unidentified separate lane. The known [direct47 tap](nikon-source50.md#source50-causal)
is not evidence for one.

**Negative controls:** on copies of each of the four observed jobs,
14/14 rejected: tag, fmt, pitch, Y, C, bank, generation, two write
lengths, wrong destination, repeated same write, unknown CPU alias,
write to the final hypothetical byte and smaller resource size.
Also test exact endpoints, straddling accesses, changed owner and PC,
and missing rows on synthetic inputs. No weakened baseline.

<a id="layout51-hardware"></a>
## Physical claim and next discriminator

**UNKNOWN.** No authorized matched pre-IIP hardware capture identified
in the local evidence, external registry or targeted public search.
[Baeyens' MIPU notes](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/docs/mipu.rst#L28-L34)
report a wide capability, not a row-level transaction witness;
[RAW study](https://arnebaeyens.com/blog/2026/how-raw-are-nikon-raw-files/)
does not provide this paired trace. Finished NLC/NEF and the Z7 II
plugin are downstream or cross-camera evidence. Do not generate another
clip to answer this question.

The useful independent input would be a **previously authorized** matched
trace or documented reader: identified build, mode, owner and generation,
producer writes and actual channel-8 reads on known low-bit and alternating
chroma input. Discriminate byte 2013/2014, 3020/3021 and UV rows 564/565
and 1129; look for a separate range if neither active range changes.
Compare like CONFIG epochs before attributing anything to +E14.
No hardware activity or new serializer follows from this result.

## Reproduce and scope

Baseline [PR #125](https://github.com/Findefor/Z6ModKit/commit/e01328c608ae8e9833bb752d8b4e48843e1f544b).
No shared analyzer, golden, guest, model arithmetic or dependency change.
Use [source50](nikon-source50.md#reproduce--provenance) N101, not a
long or light control. Existing scripts pinned by that commit.
The separate observer `relink_nikon_layout51.py` extends the lifecycle49
all-slot build with stock call PCs, CONFIG byte reads/writes, MMIO,
develop snapshots of one word, a 28-byte window input and overlapping
store addresses. No guest API or packing patch. QEMU and plugin SHA-256:

- `1a814328b4715a200de9c3b91b722303d72554e2fa531b667851b9435faa10f3`
- `1482cd77625da0758782fa83a205d51e9630a09cc62615378cf7f950947f9f0d`

One fresh sparse defaults/record pair per build (both host exits
0/0), same N101 guest, scene, menu, 37,600 ms due, 46 s stop of
observation. No time, pointer or ownership edits. Separate guarded
jobs, reserve 30 GiB; build 4 GiB, replay 5–6 GiB, cold peak budget
20 GiB (18 legacy transient replay + 2 logging/temporary margin).
Full legacy intermediates only to keep the launch identical; retain
filtered events and two register snapshots per build, not images.
Use the private recipe and hashes for exact filters. The primary
evidence stays local; run **BLOCKED** if a required input is missing.

| build | N101 seals.sha SHA-256 | new seals.sha SHA-256 |
|---|---|---|
| C1.70 | `89d7000a158a539e2acd16b6ad2fab15e917ea55932ad8500aef88fda5bbd671` | `4f57be04a79656369f12f6e4bdf9c1e989d386edc5898a3f643f1b6b8436b67f` |
| C1.62 | `915007a8e0f65b08a198f6c5638a10f37a8ef913d1bcc4851bb6fb38c3cb56f9` | `e9f761bbeaa214e2a14bb9416348b9ba92e05c4d0863476c2516c8cd3766b938` |

For each row, set BUILD, MASTER, N101, CFG_RUN, SEAL (new) and
OFF_LAYOUT (the original layout run prefix). Run serially on the
host. Use an empty-scratch verifier for read-only stdout checks;
if persisting output, also verify it against the primary inputs.

```sh
.venv/bin/python -B scripts/research_storage.py --stage layout51 --peak-gib 6 \
  --accept "$VERIFY" -- .venv/bin/python -B scripts/check_nikon_layout51.py \
  "$BUILD" "$MASTER" "$N101" --live "$CFG_RUN" "$SEAL"
.venv/bin/python -B scripts/research_storage.py --stage layout51 --peak-gib 5 \
  --accept "$VERIFY" -- .venv/bin/python -B scripts/check_nikon_config51.py \
  "$BUILD" "$MASTER" --capture "$CFG_RUN" --seal "$SEAL" --layout "$OFF_LAYOUT"
```

The first command includes the caller proof, returns complete objects,
before/after images of descriptor copies, integer pointers, every crop,
PC/offset/width reads, register words, allocation bounds and per-output
access groups. Do not equate omission of optional evidence arguments
with a full result. **Run PASS** for the measured questions on both
builds. **Hardware interpretation OPEN.**

<details>
<summary>Evidence graph · Wide W8 addressing, live window and MIPU refresh</summary>

<!-- research-graph -->
```json
{
  "id": "exp.nikon-layout51",
  "label": "Wide W8 addressing, live window and MIPU refresh",
  "anchor": "layout51",
  "runs": {
    "C1.70": {
      "module": "eg1850_mas_01700",
      "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4",
      "status": "PASS"
    },
    "C1.62": {
      "module": "eg1850_mas_0162a",
      "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b",
      "status": "PASS"
    }
  },
  "scripts": [
    "scripts/check_nikon_layout51.py",
    "scripts/check_nikon_caller51.py",
    "scripts/check_nikon_config51.py",
    "scripts/relink_nikon_layout51.py",
    "scripts/check_nikon_producer50.py",
    "scripts/check_nikon_source50.py",
    "scripts/check_nikon_movie49_epochs.py",
    "scripts/analyze_frame_producer.py",
    "scripts/movie_chroma_stock.py",
    "scripts/movie_worker_resources.py",
    "scripts/check_nikon_route47_side.py",
    "scripts/check_nikon_packing.py",
    "scripts/check_nikon_iip_nibble.py",
    "scripts/relink_nikon_source50.py",
    "scripts/relink_nikon_lifecycle49.py"
  ],
  "conditions": "Stock Thumb functions on copies; two N101 jobs and a matching clock-preserving offline 21/9 preview observation per build. Diagnostic guest value FIFO and pre-byte tap retained.",
  "limits": "Generic origin and span are not implemented hardware reads. Producer observation covers targeted translated stores and address_space_write only. No physical format or N-Log precision claim.",
  "nodes": [
    {
      "id": "claim.nikon-layout51-arithmetic",
      "label": "On the measured (1,2) W8, Nikon origin adds two bytes per x+2 and span includes 1130 UV rows; fmt does not select that arithmetic.",
      "anchor": "layout51-arithmetic",
      "evidence": [
        "static",
        "emulated"
      ],
      "hypothesis": "supported"
    },
    {
      "id": "claim.nikon-layout51-caller",
      "label": "Job 9 passes the uncleared first descriptor to a relative channel-8 window, then publishes Y per row. The 0x413 span gate returns zero in the measured calls.",
      "anchor": "layout51-caller",
      "evidence": [
        "static",
        "emulated"
      ],
      "hypothesis": "supported"
    },
    {
      "id": "claim.nikon-layout51-config",
      "label": "The first three mode-21 develops see +E14=1; following a parameter clear the refresh explicitly writes zero despite unchanged request +384=2.",
      "anchor": "layout51-config",
      "evidence": [
        "static",
        "emulated"
      ],
      "hypothesis": "supported"
    },
    {
      "id": "claim.nikon-layout51-ports",
      "label": "The checked 11 and 21 job-9 builders share the wide reader, line buffer, limits and output nibbles, unlike the narrow 10 control.",
      "anchor": "layout51-ports",
      "evidence": [
        "static",
        "emulated"
      ],
      "hypothesis": "supported"
    },
    {
      "id": "claim.nikon-layout51-extent",
      "label": "The targeted model jobs also transfer W8 bytes in the 1010-byte gaps or UV rows 565 through 1129.",
      "anchor": "layout51-extent",
      "evidence": [
        "emulated"
      ],
      "hypothesis": "refuted"
    },
    {
      "id": "question.nikon-layout51-hardware",
      "label": "Where, if anywhere, does the physical W8 producer put additional bits and which bytes does channel 8 consume?",
      "anchor": "layout51-hardware",
      "evidence": [
        "unverified"
      ],
      "hypothesis": "open"
    }
  ],
  "edges": [
    [
      "exp.nikon-layout51",
      "depends_on",
      "exp.nikon-source50"
    ],
    [
      "claim.nikon-layout51-arithmetic",
      "depends_on",
      "claim.nikon-source50-shape"
    ],
    [
      "claim.nikon-layout51-caller",
      "depends_on",
      "claim.nikon-layout51-arithmetic"
    ],
    [
      "claim.nikon-layout51-extent",
      "depends_on",
      "claim.nikon-layout51-caller"
    ],
    [
      "claim.nikon-layout51-extent",
      "depends_on",
      "claim.nikon-source50-read"
    ],
    [
      "claim.nikon-layout51-config",
      "depends_on",
      "claim.nikon-source50-shape"
    ],
    [
      "claim.nikon-layout51-ports",
      "depends_on",
      "claim.nikon-iip-nibble-shared"
    ],
    [
      "question.nikon-layout51-hardware",
      "depends_on",
      "question.nikon-source50-bus"
    ],
    [
      "question.nikon-layout51-hardware",
      "depends_on",
      "claim.nikon-layout51-extent"
    ],
    [
      "question.nikon-layout51-hardware",
      "depends_on",
      "claim.nikon-layout51-ports"
    ]
  ]
}
```

</details>
