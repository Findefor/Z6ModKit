<a id="nikon-decision-frames"></a>
# What survives the queue: addresses or a picture?

**Run PASS, both masters. Continuous N-Log at PX15: FAIL in these
captures.** A copied Y/C pair can point to an older log image at enqueue
and to an ordinary image by the time AVC actually reads it. Conversely,
a log picture can remain readable after its producer has stopped.

## Test and provenance

If enqueue freezes the picture, the last W1 generation on **both** planes
must agree at enqueue, slot programming and the IDR load. If a surviving
W1 means that its producer survived, the producing stream must not end
before that load. Controls: a repeated destination without refresh,
unwritten Y/C, a completed W1 on a different member of the same triplet,
and manual Off with STOP before versus after the second load.

Offline Z6 II EG1850, base revision `32563a70`, pinned environment and
[producer setup](nikon-producer.md), [stream recipes](nikon-stream-boundary.md#stream-two).
See the graph below for master hashes. Original Thumb runtime addresses,
file offset = PC − 10020000h. Check each embedded master, trace, ledger
and QEMU exit separately. FE, IIP, AVC and timing are modeled. No
hardware, forced retention, queue edits, inserted frames or substituted
encoder. HDMI setting 10 is neither the W8 pitch nor file bit depth.

**Static.** C1.70 / C1.62: 10488CDC / 10487E0C clears 32 bytes,
10488CF0 / 10487E20 copies 28, 10488D06 / 10487E36 calls the queue,
10488D0A / 10487E3A tests its return. At that stop, compare all seven
source words to the first seven stack words, require the eighth zero
and success. Words 5/6 are addresses, not pixel data. In the
[refill worker](nikon-stream-boundary.md#stream-worker) the three
12-byte records rotate at 104A47BA / 104A38EA when the halfword is 3;
104A47E6 / 104A3916 calls 104D9CC4 / 104D63D4. The latter copies triples
to the group, not the planes. The checker verifies the worker slices and
five more call targets before comparing normalized code. No runtime
underrun is inferred from this static correspondence.

**Emulated.** One trace per invocation. Bind all six ordered MMIO words
per bank and the last programming of each actual read by timestamp, not
just address. A repeated tail pair by itself does not identify a failed
pop. For PX0/15/30 where present, verify marked sources against the
sealed row journal, including earlier matched owners, the other
sixth-triplet candidates and the last matched log W1 in each run.
Each **matched** source checked has 3,390 active W8 stores,
75,090 IIP reads through W3/2D and one developer. Trace the latest
observed non-overwritten W1 separately at queue and bank time; neither is
a memory tap at that instant. Check actual Y and C hashes, W1 bytes and
input dump for the marked reads. Reject intervening observed writes,
including 1508×846. Do not assign an FE number to a partial, unmatched
or wrapped marker. `last_matched` means the last scope-matched marker,
not necessarily the last RAW. No claim about unobserved bus masters.

<a id="decision-queued"></a>
## C1.70 · an old log destination, a new Off read

G2 and its separate cold repeat B (log SHA-256 prefixes
`f1590d4290e8` / `c55948b76a70`) agree on the measured fields below:
241 enqueues, 79 programmed triplets and 16 actual loads to 48 s.
The passive R repeat (log `79d740c7edc4`, observer `aafa5d67a95b`)
also agrees on all reported fields except log and observer hashes.
The log epoch ends at 36.126753880 after FE128 and last matched W1
FE127 (develop 130, 36.086070736).
START 39.828068176 precedes the **Off** restart at 39.895279000.
The 243 subsequent FHD jobs have Off registers. No intervening smaller
render or STOP. Times in seconds, ages in ms, packet numbers one-based.

| PX / packet | Y / C | FE at enqueue → bank → load | Latest RAW | Load | RAW / W1 age |
|---|---|---|---:|---:|---:|
| 0 / 3 | 8D673000 / 8D872E00 | 131 → 131 → 139 | 139 | 40.262131616 | 33.153 / 6.182 |
| 15 / 18 | 906D1800 / 908D1600 | 68 → 68 → 154 | 154 | 40.762681616 | 33.153 / 6.182 |
| 30 / 33 | 8D9AC800 / 8DBAC600 | 132 → 132 → 132 | 169 | 41.263231616 | 1267.843 / 1240.872 |

At 40.531747192 packet 18 still names the W1 whose last observed
writer was log FE68 (develop 71, pitch 3024) at 34.117436576. Even
slots 32/33 at 40.629359816/936 precede the new RAW. Off FE154
(develop 157, pitch 2016) starts at 40.729529000 and replaces both
planes at 40.756499856. PX15 reads that replacement. The 224.753 ms
enqueue-to-write delay is not the age of the image at consumption.

<a id="decision-stale"></a>
### A backwards step without a second channel end

Packet 33 reuses packet 4's pair. At 41.064283520 row 0 receives the
same Y, 512 ns later W8 receives C2D1C2B9. Turn 41 at 41.257049856
selects that row with low seven bits of W8 nonzero and **no W1 write**.
The actual input still matches develop 135 at 40.022359856, despite
FE169 and a newer W1 elsewhere. This reproduces the
[missed refresh pattern](nikon-owner.md#nikon-owner-lifetime) in a
different session. S also reads FE139 → 154 → 132. No guest file closure
by 48 s in S/G2/B/R, and no implication that a viewer saw these reads.

<a id="decision-cross"></a>
## C1.62 · cross preview: a filled W1 with no unique RAW

**Archived L** (cross, 36.086/42, log `47fa6a16edda`), not O.
[Preview release](nikon-stream-cfg.md#stream-cfg-preview) separates
the original N-Log producer from the later START. Three MIPU epochs:

1. Last matched log W1 FE164 at 37.344730736. The later W1 evaluation
   at 37.378100736 has no matching store from its developer. FE166
   at 37.385252208 is the last log job; end 37.418609152.
2. Off starts at 39.887341000, writes both 1508×846 rings at
   39.920711000, ends at 42.089761000. No FHD W1.
3. Off FHD restarts at 43.856285000, **before** START 43.942959832.
   Packet 3 still points to a prior log W1 FE136 at slot programming;
   PX0 at 44.323624688 reads Off FE180, latest FE181.

PX15 at 44.824174688 really reads packet 18, 9107E000 / 9127DE00.
Both nonblank planes agree with W1 develop 199 from 6.078 ms earlier.
Nevertheless **FE195 attribution is refuted**. Turn 29 selected
D00D6600, not either measured W8 base. Of 5,343,106 input bytes
counted with repetitions, the sealed journal attributes 3,078,356
to W3, 1,250,738 to W4, 731,774 to other windows, 282,238 to
unseen writers and **zero to MIPU**. Across 75,090 reads, 262 rows
have multiple owners. Latest RAW 196; no single RAW age to report.
Triplet seven still gets the three distinct queued pairs 21,19,20.
That is an MMIO witness, not a transfer of W's worker observations.
PX30's Off FE202 cannot repair this gap. No STOP or closure by 48 s.
The analysis does not infer a color profile for the mixed image.

<a id="decision-sixth"></a>
## C1.62 · the sixth triplet is not a second GOP

**O and W:** START 36.675315032. Packet 3 enqueued at 36.819978752
without a prior W1; slots at 37.018298128/248 still precede the write
at 37.044426848. PX0 reads FE155; latest RAW 156. The first loss at
an actual IDR load is PX15, not the first empty P_SKIP destination.

* Packet 16 already had FE160 (37.211263792) when enqueued at
  37.252580448. Neither 17 nor 18 has a W1. Packet 18 is accepted
  at 37.321776688. Its [row is assigned but never taken](nikon-stream-boundary.md#stream-slot).
  Last matched W1 FE164 at 37.344730736, last RAW FE165 at 37.351895264,
  MIPU end 37.385265264. Slots 32/33, 36/37 and 40/41 get **18,16,17**.
  PX15 reads both planes of 18 as zeros at 37.552130536. No FE age
  exists for blank input. It did not consume 16 as an alternative.
* **W only:** independently recheck all 19 successful pops. Between
  ACK15 and the next bank write (37.518807552–37.519093080), 19
  succeeds, attempts 20/21 miss, both signal 200h. The next bank is
  19,19,19. Mask 240h first services the prior result, completing
  15 staged entries. State 7 at 104A41F8 is bracketed by
  37.519093904–37.544898512, **before** PX15. The VCL matches result
  slot 16 at 104A3DE0 in 37.552130536–37.578255456. State 7 bypasses
  staging. These are order bounds, not timestamps of unclocked probes.
  206 callback VCLs match; only 15 staged and 15 submitted to the file.
* O/X/W/E do restart after STOP. Off upload, reduced FE input
  at 38.065237000, both 1508×846 outputs at 38.098607000 (pitch
  1520, 846/423 rows) but no new FHD. D has the same first two reads
  and no smaller restart by 48 s. A file result is not imported from O.

**G and T separately:** only 16 enqueues. All six words of the sixth
bank name 16,16,16. Unlike W there are no inner pop witnesses here.
FE160 was complete 40.217 / 40.211 ms before enqueue. It survives through
PX15; that does not make it live. The latest RAW is FE162 at
37.251785264. G has a W1 evaluation at turn 161 without a store from
the same developer; T has zero W8 at that turn and no W1. The last
matched W1 in both is FE160. Both end at 37.285142208 with no smaller
or full restart. Every later IDR read through PX315 still names 16;
PX30 is already after STOP. No close by 48 s.

| Run | PX0 RAW / W1 age (ms) | PX15 RAW / W1 age (ms) | PX15 after end (ms) |
|---|---:|---:|---:|
| O and W | 33.437 / 7.232 | no writer | 166.865 |
| G | 31.047 / 4.841 | 364.629 / 338.424 | 264.545 |
| T | 31.762 / 5.556 | 365.331 / 339.126 | 265.247 |

See [pixel and file checks](nikon-stream-boundary.md#stream-two)
for the independently replayed bars and missing closure. A second
completed input and a successful stock refill are different tests.

<a id="decision-manual"></a>
## Manual Off control

The [brief control](nikon-stream-boundary.md#stream-off) on both masters
already had FE228 at packet 3 enqueue. Packet 18 had an earlier W1
without same-developer proof; only **after STOP** did FE251 produce
the replacement read at PX15. Do not count this drain as a strict pair.

**H, two_gops (39/40.30), not brief.** Both RAWs and both reads now
precede manual STOP in each independent boot. The later STOP did not
require selecting different images. Compared with each build's brief
control, both read times and both Y/C hashes agree. The slot writes
for packet 18 moved by +187,264 ns on C1.70 and −16,864 ns on C1.62.
In every case this bank is programmed **before** the second RAW.

| Time (s) or observation | C1.70 H | C1.62 H |
|---|---:|---:|
| Log SHA-256 prefix | `c0d9fa03bd3e` | `6130236e4454` |
| START | 39.331803576 | 39.331036400 |
| FE228 RAW → W1 | 39.429022424 → 39.456101280 | 39.428936368 → 39.456101280 |
| PX0 (packet 3) / latest RAW | 39.762585888 / 237 | 39.728325456 / 236 |
| PX0 RAW / W1 age (ms) | 333.563 / 306.485 | 299.389 / 272.224 |
| Packet 18 enqueue | 39.996576376 | 39.996826128 |
| Slots 32/33 | 40.130119104/224 | 40.095535080/200 |
| FE251 RAW → W1 | 40.196467144 → 40.223546000 | 40.196381088 → 40.223546000 |
| PX15 (packet 18) / latest RAW | 40.263083664 / 252 | 40.228836288 / 251 |
| PX15 RAW / W1 age (ms) | 66.617 / 39.538 | 32.455 / 5.290 |
| STOP | 40.301540136 | 40.301768456 |
| MIPU end | 40.897158808 | 40.863702752 |
| FHD jobs / W1 writes to end | 271 / 260 | 270 / 256 |

Both program 18,16,17 then 21,19,20. Each has one fewer W1 write
before end than its brief control. Both selected generations precede
marker wrap; subsequent unassigned ordinals cannot replace them.
This is a before-STOP control, not an N-Log source or file verdict.

## Reproduction and limits

Run separately for each private capture, with its adjacent log and
original fixture, input dumps, W1, register files and cumulative row
journal. For the repeat B use the [G2 schedule](nikon-stream-cfg.md#stream-cfg-same)
and the same observer. R uses the pinned passive decision ELF.
The archived L is the [cross schedule](nikon-stream-order.md#order-archive).
The [cadence witnesses](nikon-decision-graph.md#decision-rate) give
three more independent checks: 170C vs 170R, 162R vs O and 162L vs
the archived cross run. For each pair the entire frame report agrees
except the observer and log hashes; compare within a boot before
comparing reports. No generations are joined between captures.
For H use late, Off, two_gops with the same
stop observer as brief. O/X/W/E/D and G/T follow the
[stream recipes](nikon-stream-boundary.md). No new guest is needed
for a regression replay.

```sh
"$py" scripts/check_nikon_decision_frames.py "$capture"
"$py" -m unittest discover -s tests -p test_nikon_decision_frames.py
```

The checker's success means a consistent observation, **not** a
successful recording. Host pause and process exits (defaults and
record both 0) are independent of guest closure. Public negatives
alter a single slot, plane, deadline or writer; introduce overlap;
or reuse a marker or stale bank. Next test: under a retained
recording graph, does a second fresh log W1 replace the first member
of triplet six **before** its read while 19–21 are also available?

<details>
<summary>Research graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-decision-frames",
  "label":"Compare copied Y/C addresses with their W1 owners at programming and consumption",
  "anchor":"nikon-decision-frames",
  "runs":{"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"},"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}},
  "conditions":"Independent stock C1.70 G2/B/R and S, C1.62 archived L, O and passive repeats, D, G/T, manual Off controls. First IDRs, not arbitrary later substitutions.",
  "limits":"Modeled production and consumption to 48 s. Passing replay does not establish a closed MOV, continuous log recording or hardware behavior.",
  "scripts":["scripts/check_nikon_decision_frames.py","scripts/check_nikon_owner.py","scripts/check_nikon_stream.py","scripts/check_nikon_stream_boundary.py","scripts/check_nikon_stream_cfg.py","scripts/check_nikon_stream_order.py","scripts/check_nikon_producer.py","scripts/check_nikon_fidelity.py","scripts/check_nikon_lineage.py","scripts/trace_nikon_stream_worker.py","scripts/run_w8_full_movie.py","scripts/check_w8_row_selection.py"],
  "nodes":[
    {"id":"claim.nikon-decision-queued","builds":["C1.70"],"label":"In G2 and B packet 18 names a prior log W1 at enqueue and slot programming but PX15 consumes the later Off replacement.","anchor":"decision-queued","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-decision-stale","builds":["C1.70"],"label":"In G2 and B the running Off stream still gives FE132 after FE154 when packet 33 reuses packet 4 and turn 41 does not write W1.","anchor":"decision-stale","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-decision-cross","builds":["C1.62"],"label":"In archived cross L the nonblank second AVC input is attributable to a single current RAW generation.","anchor":"decision-cross","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-decision-sixth","builds":["C1.62"],"label":"W puts an unwritten pair first in triplet six. G and T each put the same completed packet 16 in all three positions after MIPU ends.","anchor":"decision-sixth","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-decision-manual","label":"On both masters the two_gops Off control consumes FE228 and FE251 after START and before manual STOP.","anchor":"decision-manual","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-decision-frozen","label":"A successful queue copy freezes the image that the next corresponding IDR will consume.","anchor":"nikon-decision-frames","hypothesis":"refuted","evidence":["static","emulated"]}
  ],
  "edges":[
    ["exp.nikon-decision-frames","depends_on","exp.nikon-stream-boundary"],
    ["claim.nikon-decision-queued","depends_on","claim.nikon-stream-same"],
    ["claim.nikon-decision-queued","depends_on","claim.nikon-decision-command"],
    ["claim.nikon-decision-stale","depends_on","claim.nikon-owner-reuse"],
    ["claim.nikon-decision-cross","depends_on","claim.nikon-stream-preview"],
    ["claim.nikon-decision-sixth","depends_on","claim.nikon-stream-blank"],
    ["claim.nikon-decision-sixth","depends_on","claim.nikon-stream-underrun"],
    ["claim.nikon-decision-sixth","depends_on","claim.nikon-stream-second"],
    ["claim.nikon-decision-manual","depends_on","claim.nikon-stream-off"],
    ["claim.nikon-decision-queued","refutes","claim.nikon-decision-frozen"]
  ]
}
```
</details>
