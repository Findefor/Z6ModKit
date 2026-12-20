# Late REC: which bytes reached a decoded picture?

<a id="nikon-lineage"></a>

**C1.70 exploratory PASS, C1.62 decisive regression PASS** for the
observation and replay, not an all-fresh result. Hardware NO-GO.
The [late controls](nikon-late-rec.md#nikon-late-pixels) left several
loads without a matching same-job store. Test the alternatives:
(1) a marker-only failure on current W8, (2) residual rows from other
outputs, or (3) a complete but old W1. A direct load, an IIP unit reuse,
and an AVC reference repeat are different events.

## Four independent 48 s cold boots

FHD30, 10-bit request, Off, STANDARD, HPD 22, REC 35/38. No lower OPEN.
Each guest has its own RAW, register and developed plane replay, actual
store journal, IIP reads, W1 dumps, AVC slot writes and loads, guest NALs,
file and FFmpeg decode. Baseline only tests instrumentation sensitivity.
All four preserve events, DDC, trajectories including BY buckets and
LT probes, initial hashes and MOV bytes vs their respective profile
controls. Each retains independent active ring stores on 80/80 jobs.
No guest fills a gap in another.

| Build | Lever | IDR 1 / 16 / 31 / 46 / 61 / 76: confirmed FE, or — | Latest W1 selected | Decoded=reference W1 | P_SKIP |
|---|---:|---|---:|---:|---:|
| C1.70 | 20 | 115 / — / — / 160 / 175 / — | 6/6 | 81/81 | 75 |
| C1.62 | 20 | 115 / — / **55** / 160 / 175 / — | 5/6 | 81/81 | 75 |
| C1.70 | 22 | 56 / 71 / — / — / 116 / 131 | 6/6 | 78/78 | 72 |
| C1.62 | 22 | **48** / 71 / 86 / — / **108** / 131 | 4/6 | 78/78 | 72 |

Bold = not the latest completed W1. “Latest W1” is not “latest RAW”.
All six IDRs per guest decode to the planes actually loaded, including
the first sample hidden by the edit. P_SKIP takes the previous IDR,
not a new plane read. The strict PCM checks still **FAIL** by 1.6
(lever 20) and 4.8 (lever 22) stereo frames.

On C1.62 lever 20 the sampled FE55 job at 33.690136888 s writes
W1 `8E359000/8E558E00` at 33.717035744, before START 35.328294552.
AVC reads it at 36.725578552 (age **3.008542808 s**), with W1 144
ready and RAW 145 observed. The complete same-developer footprint
belongs to that *older* write. On C1.62 lever 22, samples 1 and 61
select 48 and 108 with W1 56 and 116 ready and RAW 57 and 117
observed (both ages 274.404944 ms, both writes after START).

<a id="nikon-lineage-rows"></a>
## Last observed writer before actual read

Every IDR has 5,343,106 in-scope byte reads including repeats across
1130 Y and 565 C rows. The 16 scoped matches each have 1695 complete
2014-byte row stores on the selected ring, a single developer tag and
a matching generation marker. The following **eight** do not. Units:
read bytes, not unique addresses. Zero turn/developer is unbound;
`changed` discards attribution when the observed value no longer agrees.
Mixed rows have more than one (class, developer, turn, time) group,
including changed or unseen groups.

| Build / lever | IDR | candidate FE | IIP base | W3 | W4 | W2 or W5 | unseen | changed | mixed rows |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|
| 170 / 20 | 16 | 130 | ED0EAC00 | 5064630 | 0 | W5 278476 | 0 | 0 | 11 |
| 170 / 20 | 31 | 145 | ED636C00 | 3361714 | 185879 | W2 1795513 | 0 | 0 | 854 |
| 170 / 20 | 76 | 190 | ED0EAC00 | 5064630 | 0 | W5 278476 | 0 | 0 | 11 |
| 162 / 20 | 16 | 130 | ED0EAC00 | 4433711 | 0 | 0 | 909395 | 0 | 9 |
| 162 / 20 | 76 | 190 | ED0EAC00 | 3244169 | 0 | W2 1795513 | 303424 | 0 | 854 |
| 170 / 22 | 31 | 86 | ED636C00 | 3481720 | 91488 | W2 1004466 | 765432 | 0 | 536 |
| 170 / 22 | 46 | 101 | D00D6600 | 291204 | 828727 | W2 3325802 | 592770 | 304603 | 1334 |
| 162 / 22 | 46 | 101 | ED0EAC00 | 4693296 | 121264 | W2 528546 | 0 | 0 | 221 |

Guest RAM, not master offsets: the base series ED0EAC00, ED2AEC00,
ED472C00, ED636C00, ED7FAC00, ED9BEC00, EDB82C00 steps by 0x1C4000.
A 3024 × 1695 footprint spans nearly three steps, **not** three
independently proven allocations. On C1.70 lever 20 IDR31 the IIP
pass uses ED636C00 while the actual MIPU rings use EDB82C00 and
EF5A6A00. Earlier W3 passes T136/143/144 to ED636C00/ED7FAC00/ED9BEC00
supply 835903/833878/969986 reads. Earlier W4 T7/5 accounts for
94402/91477, and W2 T13 for 1795513. Other W3 bytes lack a marked
turn. These are surviving output regions, not FE provenance for every
transformed pixel. Equal values cannot exclude uninstrumented same-byte
writes. The first unproven link here is **current MIPU output → actual
IIP input**, not W1 → AVC or container decode.

### One step further back

Join the marked last writers to the W3 execution and cached W1
evaluation **of that earlier pass**, by developer, turn, time and FE
candidate. At C1.70 lever 20 IDR31 the six marked passes account
for 4,621,159 reads. Their W1 evaluations carry matching scoped
markers 136/143/144 (W3), 7/5 (W4) and 13 (W2). In contrast,
C1.70 lever 22 IDR46's W2 contributions from T89/94/90 total
3,325,802 reads and **all three prior passes themselves lack a
same-developer store**. The W4 T98 context matches (828,727).
On C1.62 lever 22 IDR46 the corresponding split is 1,498,532
without that store and 1,791,045 with matching context.
The host report retains the earlier base and marker, never promotes
a neighboring W1 marker into an earlier W2/W3/W4 pixel value,
and does not impute generations at unmarked turns. The 16/24
IDR result is unchanged.

### Two cache mechanisms

The callback is observed while rendering W3 for 23/24 IDRs;
`iip_model.c:render` reuses the already computed 2d unit in the same
evaluation (`2d*`) for W1. W3's guest write comes *after* the reads.
It is not the source of its own pass. C1.70 lever 20 IDR16 instead
reads directly as W1. The outside-scope counters are 164696 and
164256 respectively, not attributed to pixel generations here.
The LV destination cache can also suppress an output entirely:
`JR hit` is not a completed writer. Pre-run PX path declarations alone
are insufficient. For marked prior outputs require their successful
`JR run` invocation, matching the first stored address and every
store clock for that group. Substituting EDB82C00 for ED636C00 at
T136 fails. Use only actual store transactions for
coverage. Unmarked earlier W3/W5 writes, unobserved writers and changed
bytes bound the reconstruction. Next: isolate the D00D6600 changes
with a wider writer census and tag unmarked output contexts, without
assuming a single input generation.

## Private reproduction

Follow the [late observer recipe](nikon-late-rec.md#nikon-late-rec)
through `nikon-late-rec.patch` on the pinned model. Keep this ELF for
each control. On another copy apply [the journal overlay](../../patches/nikon-lineage.patch)
with `patch -F0 -p1` (instead of the selected-dump overlay), rebuild
as there; journal ELF SHA-256
`e5544d171e522f6a27751c879c17253cf46c3adaa51108aaaee1dcbf15c92760`.
Use fresh empty private /out, the same offline flags and launcher
including LAB_FIXTURE, LAB_W1, LAB_BYTES, LAB_BARS=1, and both
`after_wide` and `simultaneous` per build. Preserve the sibling log.
Do not concatenate the defaults and record transactions. Host:

```sh
"$py" scripts/check_nikon_lineage.py "$capture" --baseline "$profile" \
  --master "$master" --developer "$board/qemu" --rows >"$private/report.json"
"$py" -m unittest discover -s tests -p 'test_nikon_lineage.py'
"$py" scripts/nikon_behavior.py matrix --build "$build"
```

Record log SHA-256 (entire sibling file, including launch envelope):

| build / lever | SHA-256 |
|---|---|
| 170 / 20 | 0f864b1ec707c4236283d32c19622d37abba032383f50585cf4ab7595430ecfe |
| 162 / 20 | 19180ea4059d6ebe7f868f9279ea57ac23c27ac02576775e2e54b86b7873295e |
| 170 / 22 | 5898e8bae30065aaf66e12d0081d07264b811747fc2973673c98172375bae206 |
| 162 / 22 | 83c0169568ef880aa068f0a93a9d865497ae2caff912b27d0d3b40b357135a91 |

The 32-byte LE events adapt [safety-w3-last-read: LastWrites](https://github.com/Findefor/Z6ModKit/blob/aebc03ce5fce78eea3f00d6acfe8fd09aa8e04ac/scripts/check_safety_w3_last_read.py#L158-L192).
Retain half-open surviving byte ranges in journal order, including ties
at the same virtual clock. Only the exact cumulative prefixes sealed
in this run are eligible. No suffix after the last seal is used. Each
selected read batch must be contiguous. `--rows` emits developer,
zero-based row (C starts at 1130), and writer groups with byte counts.
Store capture covers successful modeled MIPU/IIP rows intersecting
[CF000000,F1000000); W1 separately uses ordered full-plane hashes.
FE dump ordinals and developer IDs are **different** sets, joined
through that guest's jobs; 15 raw/register replays per guest include
negative and next-input controls. The FHD decoded NV12 comparison
uses FFmpeg with edit-list suppression and no frame duplication.
Controls reject altered, missing, ambiguous or out-of-order journals,
partial row coverage, a cache hit as producer and a changed P_SKIP
picture. A checksum binds bytes, not the completeness of instrumentation.

<!-- research-graph -->
```json
{
  "id":"exp.nikon-lineage",
  "label":"Late REC row transactions, IIP unit reuse and decoded frame identity",
  "anchor":"nikon-lineage",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_lineage.py","scripts/check_nikon_late_rec.py","scripts/check_nikon_fidelity.py","scripts/check_nikon_color_fidelity.py","scripts/nikon_behavior.py"],
  "conditions":"Per-build 48 s cold state-direct FHD30 10-bit Off guests; lever 20 or 22, HPD 22, keys 35/38, separate compared profile controls.",
  "limits":"Synthetic input; successful observed writes and scoped reads only. Complete decoded identity does not establish a fresh or unique RAW ancestor, physical format or clock correctness.",
  "nodes":[
    {"id":"claim.nikon-lineage-decoded","label":"All coded pictures decode to the loaded W1 or its P_SKIP reference in each of four late guests.","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-lineage-single","anchor":"nikon-lineage-rows","label":"Every published IDR has one contemporaneous matching MIPU generation at the observed input reads.","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-lineage-fe55","builds":["C1.62"],"label":"An intact pre-START FE55 W1 pair is selected for IDR31 with W1 144 ready in the lever-20 regression.","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-lineage-prior","label":"Even an identified prior IIP output can come from an evaluation with no same-developer store in the simultaneous IDR46 input history.","hypothesis":"supported","evidence":["emulated"]},
    {"id":"question.nikon-lineage-unseen","label":"Which unmarked or unobserved writers change the partial input footprints, especially D00D6600?","hypothesis":"open","evidence":["unverified"]}
  ],
  "edges":[["exp.nikon-lineage","depends_on","exp.nikon-late-rec"],
           ["claim.nikon-lineage-single","depends_on","claim.nikon-late-all-idrs"],
           ["claim.nikon-lineage-fe55","depends_on","claim.nikon-lineage-decoded"],
           ["claim.nikon-lineage-prior","depends_on","claim.nikon-lineage-single"],
           ["question.nikon-lineage-unseen","depends_on","claim.nikon-lineage-single"]]
}
```
