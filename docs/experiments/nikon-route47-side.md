<a id="nikon-route47-side"></a>
# Stage 47 · SIDE records, channel identity and reuse

C1.70 exploratory **PASS**; C1.62 decisive **PASS** for the paired
ROM, historical and passive checks. Base 29e14d2. Hardware NO-GO. This card
tests a second *output*, not a second recording or a connected display.
Does job 9 publish its own series of FHD output descriptors, and does
the previous image survive the next turn? A positive identification
requires the record, port, selected channel, current table generation
and actual rows. Neither Y alone nor C−Y is a key.

<a id="route47-job"></a>
## From selector to two tables — [static] [emulated]

Thumb runtime PCs below are **C1.70 / C1.62**, hex; subtract 10020000
for code offsets, never for RAM or MMIO. The checker verifies both EG
hashes, uses the [stream builder](nikon-job-route.md#job-route-guest),
and runs bounded original instructions in Unicorn. Pointers, allocations,
tile, card and input fixtures, selector inputs, asynchronous property
persistence, queue service, locks, memory primitives and register RAM
are supplied. This is neither a fresh boot nor a timing simulation.

| Stage | PC or VA | Role in this experiment |
|---|---|---|
| Snapshot | 10355830 / 103548F4 | Normal 126D callback proposal to 16A5; effective depth goes to CFG+46C, log/HLG to +46E/F. |
| Mode → job | 10315A2C / 103150B8 → 10264962 / 10264826 | FHD mode uses CFG+AC bit 2 and depth, among other inputs. Frame+0D selects J+7CC, STR r0,[r4=J,+7CC] at 10264B72 / 10264A36. |
| Port control | 10264BF2 / 10264AB6 versus 10264C44 / 10264B08 | Startup r8 nonzero stores r3=1 to J+7F4; ordinary path stores the gate result from 102649D2 / 10264896 (bit 2 and CFG+471 zero). CFG+2795 can subsequently inhibit. |
| Batch | 10264CFC / 10264BC0 → 10264DCE / 10264C92 | At the SIDE call r5=J+4, r0=CFG, r1=pool C235E300 / C235B6C0, r2=r5+3F4+68×r7, r7=0…3. Thus **J+3F8**, not J+3FC. |
| Constructor | 10308EDA / 103086A2 | r0=object, r1=CFG. Object+18/+19 formats, +1A/+1C pitches, +2C/+30 Y/C; depth load 10308FA2 / 1030876A behind bit 2. |
| Dequeue/copy | 102CE4A0 / 102CE0EC | Pool+70 pop or replenish if empty. BLX r2 with r0=object, r1=record; callback 102CD758 / 102CD3A4 copies 68 hex bytes, **not pixels**. |
| Registration | 102BD486 / 102BD0D2 → 102BCBD0 / 102BC81C | r0=J on builder entry. Twenty nodes at C2BBCEB8 / C2BBCD10, not the other dispatcher's graph. |
| Output | 102BCC30 / 102BC87C → 102BF6F4 / 102BF340 | r0=J+410 (first record+18); staged terminal has zero Y, relative C=33B900. Terminal control 09000201 / 09010001 for narrow / wide, pitch Y=C=1920 / 2880 decimal, 1920×1080 active. |
| Port | 102BCEE0 / 102BCB2C; parser 103B6308 / 103B55AC | J+7CC sets range, not a byte count. Node 14 (decimal) unit 36 hex → terminal 17. Port C2BBCB80 / C2BBC9D8 is posted at 201009F0; +0C low nibble selects output. |
| Publication | 102BF070 / 102BECBC → 102BF7A4 / 102BF3F0 | r0=job 9,r1=bank,r3=J at entry. At LDR r0=channel, r1=array, r4=row+1, r6=record; at PC+2 r6=Y. STR to r5+4×channel, r5=shadow+40×row. |
| Table | 103BF8D4 / 103BEB38 | CPU writes 20102200 or 20102300 + 40×row + 4×channel. Four rows, 16 channels. The table stores Y, **not** an object or C pointer. |

The alternate consumer at 102CE544 / 102CE190 pops from
pool+90+20×subscriber. The [W8 queues](nikon-w8-lifetime.md)
can contain references to the same object. The SIDE batch above takes
the +70 branch; neither a +90 pop nor a successful structure copy proves
exclusive ownership, completion, or an available subscriber on this path.

Fixed selector fixture: CFG+4D4 bytes 0,1,5,4,1; +471=0, dispatcher+12=1,
HLG=0, synthetic FHD crop 1920×1080. The selector seam is **not**
a measurement of negotiated frame rate. Values below are decimal.

| Flags | Depth code | Log | Special input | Mode | J+7CC | J+7F4 | Pitch | Window |
|---|---|---|---|---|---|---|---|---|
| 1 | 0 | 0 or 1 | — | 10 | 0 | 0 | 1920 | W2 |
| 1 | 1 | 0 | startup | 10 | 0 | 1 | 1920 | W2 |
| 5 | 1 | 0 | — | 10 | 0 | 1 | 1920 | W2 |
| 5 | 0 | 0 | — | 11 | 1 | 1 | 2880 | W2 |
| 5 | 0 | 1 | — | 21 | 1 | 1 | 2880 | W2 |
| 5 | 0 | 1 | +2795=1 | 21 | 1 | 0 | 2880 | W2 |
| 5 | 0 | 1 | channel 2 occupied | 21 | 1 | 1 | 2880 | W3 |

Eight fixtures per build. J+7CC changes node 14 limits +58/+60
FF→FFF and node 5 midpoint +34 80→800; node 14 +68[7:4] stays zero.
J+7F4 changes **port** +1C mask 300 (200 when clear, zero when set),
not the terminal's enable bit. A zero steady-state gate does not imply
the registered stream is absent. Neither gate proves significant bits.
The [lane source](nikon-lane.md#nikon-lane-sites) uses a filtered
snapshot. A saved request alone is insufficient: the four stage-46
START/STOP sidecars show sink=0, 16A5=1 and snapshot 1,0,0.
See also the [crossed FHD descriptor](nikon-documented-behavior.md):
the same active geometry can have C−Y=C70E00 in a different pool.

<a id="route47-archive"></a>
## Separate positive controls — [emulated]

Reopened two **different** late modeled HPD, Off, FHD30 archives per
build. Neither is HPD-low Direct preview.

* [Before REC](nikon-live-color.md#live-color-boundary), FE55/develop
  58 at 33674409360 / 33683678800 ns precedes even the key. W8 feeds
  unit 2D; W1 continues via 48→35 to 8E359000/8E558E00, pitch 1920.
  The other tree uses 3D→14, then 29→36 for W2, 2A→31 for W3,
  2B→37 for W4 (unit numbers hex). The evaluator's asterisk denotes
  reuse; join the earlier path rather than inventing another W8 load.
  W2 EC3FC800/EC738100, pitch 2880: seal 58 **precedes** the writes.
  The verified cumulative journal through seal 73 has exactly 1080 Y
  and 540 C distinct rows of **1920** bytes, 3,110,400 active bytes.
  No packed 12-bit or full-height chroma proof.
* [Restart](nikon-active-w8.md#nikon-active-w8-native): accepted
  25934635272 / 25933053000 ns, finished 28000979360 / 28000786512 ns.
  Narrow W2 in REC, then mode 10→11, flags 1→5, depth code 0.
  First configured pitch 2880 on turn 1 at 31914 / 31715 ms, **after**
  STOP. This PX observation alone does not count stores.
* Negative control: stage-45 interclip records at 46738076824,
  47538878488 / 39020667976, 56328522360 ns have the same 33B900
  separation with 1920-byte rows, but raw journal kind **W3**,
  develop=turn=0. No inferred port from that journal alone.

<a id="route47-reuse"></a>
## Reuse in stage 46 — [emulated]

HPD low, mode 10, 30000/1001. Decompressed the original row journals
and verified byte lengths and SHA-256 against each local manifest.
The [stage-46](nikon-avc46.md) event index supplies time bounds and
develop/FE association, **not** row contents; no repeated full-log scan.
Use all 1,620 successful ordered stores per qualifying W2, C−Y=33B900,
pitch 1920. Count only consecutive turn numbers where **both** were
recorded in REC. A hit is the first later byte overlap, including partial
writes by any watched window, through the last store of N+1. Journal
order breaks equal-time ties.

| Arm | Complete W2 pre / REC / post | Pairs | Same Y | Y hits / C hits | T8 time ns |
|---|---|---|---|---|---|
| C1.70 On | 1 / 53 / 14 | 44 | 4 | 5 / 5 | 36127631032 |
| C1.70 Off | 2 / 52 / 14 | 43 | 5 | 6 / 5 | 36094261032 |
| C1.62 On | 1 / 53 / 13 | 45 | 5 | 7 / 7 | 36151004648 |
| C1.62 Off | 0 / 52 / 11 | 43 | 4 | 4 / 4 | 36184361592 |

All four: T8–10 (develops 11–13) have same-develop W1 matches.
T8 EAA20000/EAD5B900 is entirely rewritten by T9 **33.370 ms** later.
T10 uses EB097200, no watched hit on T9 through T10. First subsequent
Y hit on T9: T13 W3 (C1.62 On: W4); C hit: T16 W2. A generic wait for
N+1 is **refuted** as a preservation guarantee. A possible observation
interval opens only after the last C store and ends before the first
overlap. These are modeled row callbacks in [CF000000,F1000000), not
a CPU watchpoint or arbitrary DMA coverage. Missing turns are unknown,
not zeroes. A hit may write the same values. No timing margin for a full
copy, guest release protocol, or safe read outside the aperture is proved.

<a id="route47-passive"></a>
## Four independent passive joins — [emulated]

HPD low. This is the movie graph already installed **before** START
and still registered **after** STOP, not Direct preview. DDC stops
matched to TP stop clocks delimit [accepted,finished). All four use
job 9, J=C235F334 / C235C6F4. The 85 / 82 mode-10 refreshes in
**each** On and Off capture read CFG+AC=1, +4D8=1 and +46C word
00010001 On, 00000001 Off. Thus +46E changes but bit 2 of +AC is
clear and the effective depth byte is 1. The first discriminating
constructor test is at 10308F9A / 10308762: it skips the depth load
when bit 2 is clear. No width47 load, no ordinary-dispatch
range47/unit47 hits; one depth47=0 with r8=1 before the **stream**
builder, then zero ordinary port and depth stores. This register
evidence does not measure port RAM continuously. The original-code
controls above separate the two tests without forcing guest flags.

20 / 19 alternating A/B batches per arm. Each has four SIDE calls,
each matched to its +70 callback arguments, descriptor row, before/after
Y load and CPU table write. Only the **first four** in each launch
show a matching constructor **between** call and callback. No freshness
inference for the others. The per-capture JSON lists every publication
and every evaluator result with the selected table word, publication
ordinal and virtual time. The primary take (not the eight encoder
sweeps) has masks 2001C7E0 / 84000, W8 **input**, 36 hex (54 decimal)
**output port** to W2. W2 is enabled with 33B900 separation and
1920-byte pitches on all these takes.

| Arm | Accepted / finished ns | Takes | W2 run | Journal Y+C | Current FE + full Y+C |
|---|---|---|---|---|---|
| C1.70 On | 35919062784 / 38005868752 | 1/63/15 | 1/56/14 | 1/53/14 | 0/49/11 |
| C1.70 Off | 35919009176 / 38002200248 | 2/63/15 | 2/55/14 | 2/52/14 | 1/46/12 |
| C1.62 On | 35941757768 / 38001023808 | 1/62/13 | 1/56/13 | 1/53/13 | 0/48/11 |
| C1.62 Off | 35944049288 / 38001579288 | 0/62/13 | 0/55/11 | 0/52/11 | 0/45/11 |

Triples are **before / REC / after**. T5–7 still read the previous
epoch's B rows 8AF14400/8AF21C00/8AF2F400. The evaluator reports success
but these destinations are below the journal aperture. The other
successes have all 1080+540 rows, 1920 bytes each; overlapping Y/C
from another turn cannot supply a missing row. Recomputed cumulative
JR seals matched, and the complete uncompressed journal was checked
against the auxiliary manifest including the tail after the last seal.
The result is a narrow byte output. The independently supplied W8
**input** pitch is 2016, not the wide 3024 seen elsewhere.

| Arm | Before window assignment: W2 invalid | After assignment: W8 invalid | Current consecutive REC pairs |
|---|---|---|---|
| C1.70 On | 33,49,57,65 | 25,41,45,61 | 36 |
| C1.70 Off | 29,37,41,61,77 | 21,25,57,65 | 31 |
| C1.62 On | 25,29,37,41 | 33,57 | 35 |
| C1.62 Off | 29,37,41,73 | 33,45,49,61,65 | 30 |

Entries are turn numbers, not counts. Neither failure gets a successful
run. The first failure class has Y=object+11 hex or zero **already at
the descriptor load**; in C1.70 Off T29 it is C2D26CE1 even though W8
is also zero. No inference that an ABI object pointer is a pixel address.
Before and after job 9, mask 200087E0/88000 shows the **same**
EAA20000/EAD5B900 from unit 36 as W3 via 15→29, not W2 via 14→29.
First matching controls at 22039028560 / 22029058288 ns;
post controls at 38897184360 ns on C1.70, 38820474088 On and
38820461032 Off on C1.62. A port, a gap and even a matching Y/C
pair do not identify the output across graph epochs.

### Generation and observation boundary

The checker projects TP/PX/VF/BY events from each launch, validates the
four FE mirrors and actual RAW reader, distinct generation hashes, the
consumed 24 KiB register image against its VF digest and the full ROM
profile fingerprint including weights 256/0. On matches N-Log; Off
matches Off. This is a MIPU register classification, **not** a decoded
W2 profile test. Join the R47 run to its exact JR run, turn, develop,
selected W8 and upstream evaluator path. Normally W3 computes through
W8, W1 reuses 2D and W2 reuses 14. C1.70 On T69 and C1.62 Off T5 have
a different valid cache path: W1 reaches W8 first and W2 reuses 2D.
The output FE association additionally requires the same-develop W8
store, 5,343,106 current input bytes and matching marker on the shared
pass. It does not invert the W2 pixels or assert an independent W2 tap.

The JSON `pairs` maps every successful turn to source FE and profile,
pass FE, RAW address/hash, marker, W8 byte categories, Y/C addresses
and row coverage. In table order 9/10/9/8 runs lack a same-develop
store at the W8 address actually selected. Keep `source_fe` and
`source_profile` null there, even though `pass_profile` is known.
No missing turn is silently reindexed.

Among the last column's consecutive confirmed pairs, all four arms
overwrite **both** planes by N+1 for N=8,18,38,58. T8→9 uses distinct
FE hashes in the **same** physical RAW slot within each arm and
EF5A6A00→EDB82C00 W8, yet W2 reuses EAA20000/EAD5B900. In C1.70 Off
T8 reads B3 (201023C8, written 36068990168 ns, object C2D03970);
T9 reads **older** A0 (20102208, 35802827200 ns, object C2D23EB0).

| Arm | T8 last Y / C | First Y / C overwrite by T9 | T9 last Y / C | T9 first later Y / C overlap |
|---|---|---|---|---|
| C1.70 On | 131321 / 131861 | 136980 / 138060 | 138059 / 138599 | 163068 / 185226 |
| C1.70 Off | 131429 / 131969 | 137088 / 138168 | 138167 / 138707 | 163176 / 185334 |
| C1.62 On | 124841 / 125381 | 130500 / 131580 | 131579 / 132119 | 159072 / 178746 |
| C1.62 Off | 126353 / 126893 | 132012 / 133092 | 133091 / 133631 | 158100 / 180258 |

Zero-based **store** ordinal, excluding reads and seals; the virtual
clock is constant within one turn. T8 Y and C are both lost by T9
completion. For T9 the measured lower bounds through T10 apply to
the watched callbacks only. The first later Y overlap is +133.480 ms,
C +233.590 ms relative to T9. All-writer survival is **BLOCKED** for
either plane without CPU and arbitrary DMA coverage; a snapshot, even
with the same address before and after a copy, would not establish an
unchanged generation. No consumer added or buffer held.

## Reproduction and limits

Use the host [storage wrapper](../research-storage.md), stage route47,
1 GiB for these read-only analysis commands and the project verifier.
Supply private master, archive directories, stage-45 auxiliary directory
and stage-46 index root. The optional passive argument names the directory
containing boot.sha, points.log and route.log for the **same launch**.

```sh
.venv/bin/python -B scripts/check_nikon_route47_side.py C1.70 "$EG170" \
  --live "$LIVE/live170off" --layout "$LAYOUT/layout170" \
  --gap-aux "$MENU/170Guest/aux" --avc46 "$AVC" \
  --passive "$ROUTE/170On" --passive "$ROUTE/170Off"
.venv/bin/python -B scripts/check_nikon_route47_side.py C1.62 "$EG162" \
  --live "$LIVE/live162off" --layout "$LAYOUT/layout162" \
  --gap-aux "$MENU/162Guest/aux" --avc46 "$AVC" \
  --passive "$ROUTE/162On" --passive "$ROUTE/162Off"
.venv/bin/python -B -m unittest discover -s tests -p test_nikon_route47_side.py
```

Both commands and ten tests passed. No primary journals or firmware
included. Next question: can a separate HPD-low preview select the
wide descriptor and deliver more than the modeled active bytes?

<!-- research-graph -->
```json
{
  "id":"exp.nikon-route47-side",
  "label":"Stage 47: job 9 SIDE descriptor, channel assignment and row lifetime",
  "anchor":"nikon-route47-side",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_route47_side.py","scripts/analyze_frame_producer.py","scripts/avc_producer_config.py","scripts/check_nikon_cold.py","scripts/check_nikon_job_route.py","scripts/check_nikon_fidelity.py","scripts/check_nikon_direct.py","scripts/check_nikon_direct_color.py","scripts/check_nikon_lifecycle.py","scripts/check_nikon_live_color.py","scripts/check_nikon_iip_nibble.py","scripts/check_nikon_lineage.py","scripts/check_nikon_w1_route.py","scripts/check_nikon_w8_transition.py","scripts/compare_hdmi_card.py","scripts/trace_card_format.py","scripts/trace_mipu_wait.py"],
  "conditions":"Bounded job 9 stream replay; separate late HPD Off archives and HPD-low mode 10 historical row controls. Four passive first-take On/Off joins without HPD.",
  "limits":"Not a Direct boot, physical packing, guest ownership, all-bus watch or guarantee of safe copy.",
  "nodes":[
    {"id":"condition.nikon-route47-side","label":"Original code with supplied selector and pool inputs; limited journal aperture, historical FE labels."},
    {"id":"claim.nikon-route47-side","label":"Job 9 publishes J+3F8 records through unit 36 hex; terminal assignment, pitch and port control are separable.","anchor":"route47-job","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-route47-archive","label":"The wide late-HPD preview W2 stores 1920 active bytes per row; the other wide restart control follows STOP.","anchor":"route47-archive","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-route47-passive","label":"The four mode 10 arms have narrow W2 during recording with confirmed current FE and full row runs, but some successful runs lack a current W8 source.","anchor":"route47-passive","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-route47-reuse","label":"A completed mode 10 W2 remains intact through the next observed turn in every stage-46 arm.","anchor":"route47-reuse","evidence":["emulated"],"hypothesis":"refuted"}
  ],
  "edges":[
    ["claim.nikon-route47-side","depends_on","claim.nikon-job-stream"],
    ["claim.nikon-route47-side","depends_on","claim.nikon-lane-origin"],
    ["claim.nikon-route47-side","limited_by","condition.nikon-route47-side"],
    ["claim.nikon-route47-archive","depends_on","claim.nikon-live-color-split"],
    ["claim.nikon-route47-archive","depends_on","claim.nikon-active-w8-gate"],
    ["claim.nikon-route47-passive","depends_on","claim.nikon-route47-side"],
    ["claim.nikon-route47-passive","limited_by","condition.nikon-route47-side"],
    ["claim.nikon-route47-reuse","depends_on","claim.nikon-route47-passive"],
    ["claim.nikon-route47-reuse","depends_on","claim.nikon-avc46-carry"],
    ["claim.nikon-route47-reuse","limited_by","condition.nikon-route47-side"]
  ]
}
```
