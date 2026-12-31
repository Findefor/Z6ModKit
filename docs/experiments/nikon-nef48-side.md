<a id="nef48-side"></a>
# Stage 48 · Which wide W2 assignments survive the Direct guards?

**Historical audit PASS · C1.70 then C1.62.** No new execution. The
hypothesis that all missed turns have exactly one bad pointer is
**refuted**. An independent owner or safe lifetime for an additional
allocation remains **BLOCKED**. Do not enlarge the allowlist.

Use the two [stage 47 Direct series](nikon-route47-direct.md#route47-direct)
at `c4e61fc05bcdde027e1b8c28d1cd27905235176d`. Same EG masters
(graph below; runtime base 10020000, subtract for file offsets),
Thumb code, isolated guest preview, RAM selector and chart, no HDMI,
REC or AVC. The pinned monitor adds a current RAW12 tap and replaces
the final W2 stores. This measures **model** output, not the physical
depth or the content of a real W8 read. All addresses below are hex,
counts and time in ns decimal.

<a id="nef48-gates"></a>
## Separate the two gates from the model refusal

[Guest](../../scripts/nikon_route47_guest.c): on a new IIP counter,
test W8 in [80000000,F1000000) and aligned to 128. Only then check
W2 membership in the six-slot set, pitch, dimensions, delta and
enable. Reconstruct both pointer predicates even where the guest
short-circuited. This does **not** imply a second guest read.
The rejected turns have no individual guest snapshot: first causes
are reconstructed from the selected rows, checked against aggregate
guest counters and all actual copy records.

| Build | FE | IIP | Passed | W8 only | W2 only | Both | First W8 / W2 |
|---|---|---|---:|---:|---:|---:|---:|
| C1.70 | 11…167 | 1034…1190 | 100 | 10 | 42 | 5 | 15 / 42 |
| C1.62 | 11…167 | 1033…1189 | 100 | 11 | 40 | 6 | 17 / 40 |

W8 out of range / in range but misaligned: 5 / 10 and 5 / 12.
The *model* independently refuses W2 at window 2 on 27 / 30
turns, at window 8 on 11 / 12, and completes W2 on 119 / 115.
Of the joint failures it reports window 2 first on 4 / 5,
window 8 on one each. **19 / 15** out-of-set rows complete both
planes despite guest refusal. Neither successful rows nor a
plausible address alone justifies copying.

An actual VF store of the current develop uses the selected W8
base on 82 / 83 of 100 copied turns and 4 / 5 of the 57 skipped
turns. This is address equality, not a byte read, ownership or
proof of last writer. Every turn has both VF stores in the trace.
The only seven-turn runs have FE/IIP increments of one and
40,002,224 ns intervals:

| Build | FE | IIP | W2 slot indices | W8 misses (FE) |
|---|---|---|---|---|
| C1.70 | 23…29 | 1046…1052 | 2,3,4,5,0,1,2 | 26,29 |
| C1.62 | 146…152 | 1168…1174 | 2,1,2,3,4,5,0 | 146,150 |

No adjacent nonzero W2 repeats across the 157 turns. C1.62 FE
113→114 repeats **zero**, not a slot. Consecutive *copies* of the
same W2 base occur only on C1.70, FE 17→19, 145→147, 157→159;
each skips one turn. Do not renumber the sequence or compare
only consecutive files.

<a id="nef48-origin"></a>
## What was published, and by whom?

The [SIDE path](nikon-route47-side.md#route47-job) identifies
the field and call convention. In these mode-21 logs, every selected
word has a preceding same-CPU `FC side47` for the corresponding
record, then a four-byte `R47 set` and adjacent `cpu` witness.
Use only the primary `take` with masks 2001C7E0 / 84000,
not the eight evaluation sweeps. The first two selections use CPU0
publications; the other 155 use CPU1. The selected row is
`20102200 + 40h × ((FE−1) mod 8)`; W2 is +8, W8 +20h.
The address assignment lasts from that store **until the next
store to that word**, even if the value repeats. A later descriptor
batch can precede consumption of the older bank. Do not use the
latest batch at take time to identify the publishing record.

| Build | SIDE pool | Job 9 J | W2 record | Ring store PC |
|---|---|---|---|---|
| C1.70 | C235E300 | C235F334 | J+3F8+68×i | 103BF8D4 |
| C1.62 | C235B6C0 | C235C6F4 | J+3F8+68×i | 103BEB38 |

Here i is the row index modulo four. Example: C1.70 FE14,
slot 20102348, EF5A6A00, publication 34,176,972,776, selection
34,432,115,240, replacement 34,542,273,240. The matching W8
word at 20102360 selects the same base. These are **word epochs**,
not pixel leases. No pop return, object-to-record copy register or
release witness joins this Direct series. The observed SIDE pool
is the producing descriptor pool; the allocation owner underneath
each address cannot be recovered by treating the record as a pixel
pointer.

The complete out-of-set inventory below includes failures at the
earlier W8 gate. Address families indicate other roles, **not**
which allocator supplied the bytes. The counterexamples do not
license any additional range.

| W2 base class | C1.70 FE | C1.62 FE |
|---|---|---|
| Zero | 21,45,49,57,73,81,89,97,105,117,137,161 | 17,33,65,81,97,105,113,114,129 |
| In range, unaligned | 53,54,58,61,74,82,93,94,106,121,125,134,138,141,149 | 25,34,37,42,57,73,90,121,125,133,138,141,142,145,157,158,162,166 |
| Outside range | — | 117,134,153 |
| W1 card grid | 41,65,113,129 | 41,49,89,137,161 |
| W3 grid | 22,66,146 | — |
| W4/5 bases | 13,18,42,85,90,98,122,133,153,154,158,165 | 18,21,26,29,50,58,66,93,106 |
| VF1 | 14 | 61,98 |

The card grid matches [stage 46 geometry](nikon-avc46-layout.md#layout46-pools),
8D000000 + 339800×index, indices 72,102,162,182 and
72,81,132,192,221 respectively. In this series, index 72 appears as
W1 at FE116 on both builds, index 81 at FE133 on C1.62; other
grid positions lack W1 matches in this interval. A nominal W2 span
crosses the next card slot. The W3 addresses ED636C00, ED9BEC00,
ED2AEC00 and the W4/5 bases CFDD2200, CFF54400, D00D6600
also occur in their respective channels in the same interval.
W2 equals channel 5 on FE98,122,165 / 26,50. The EF5A6A00
cases match the second VF store base, but only FE14 also selects it
as W8. The nonzero misaligned and below-range words are not validated
pixel addresses. No evidence that they are object pointers or that
the code should round them.

<a id="nef48-life"></a>
## What the overlap journal excludes

Use half-open active intervals [Y,Y+3110400) and
[Y+33B900,Y+33B900+3110400), not two contiguous planes.
[The observer](../../scripts/relink_nikon_route47.py) checks
contiguous successful output rows; VF pitch includes padding.
Count only active bytes. Search every later recorded W1–W4 output
and VF store by **line order**, including the same timestamp.
For each copy, the guest witness brackets both copies with equal
counter and pointer; the first matching guest open follows the copy.
No tracked overlap occurs between W2 completion and this open in
any of the 100 copies on either build.

First later Y hit: W2/W3/W4 = 71/19/10 and 68/23/9.
W3 or W4 replaces only 884,736 bytes. First later UV hit is W2
in all 200 cases. The minimum delay to either hit in the copied
set is 80,004,448 ns on both builds. The earliest partial hit
is W4 at +160,008,896 on C1.70 FE62, W3 at +120,006,672 on
C1.62 FE154. These are first **observed** overlaps, not a deadline.
Outside the set, C1.62 FE161 has W4 replacing 876,288 UV bytes
in the very same tick after W2. The VF1 cases have a later VF1
store touching 2,072,120 Y and 1,156,036 UV active bytes at
+5,198,896 / +4,958,896 ns. A test that only watches full W2
republication would miss all these partial writes.

No all-CPU or arbitrary DMA journal, no per-plane copy timestamps
or NEF reads in the archive. This is not a proof of uninterrupted
ownership, a measured copy duration or a throughput bound. Next,
capture actual object dequeue, record transfer, reuse and release,
and intersect every CPU/DMA writer with separate copy intervals
before considering any extra allocation.

## Recheck

Run [the audit](../../scripts/check_nikon_nef48_side.py) with
`FOLDER MASTER` for each corresponding 100-file stage-47 series,
under the [host guard](../research-storage.md), 1 GiB peak, no
image writes. The pinned trace, witness, master, monitor, guest
recipe and receipt must agree. The audit uses the original
[frame reader](../../scripts/check_nikon_route47_direct.py) for
profile, FE, precision plane and gate checks; it does not reread FAT
or use the previous report. JSON lists each selected word, source
and destination epochs, individual causes, other channel matches,
overlap and open lines. Add `line_offset` to one-based record-case
lines for original log locations. Run
`python -B -m unittest discover -s tests -p test_check_nikon_nef48_side.py`
for row padding, a same-timestamp partial UV overlap and replacement
of the same word including a wrong MMIO address control.

<details>
<summary>Evidence graph · wide W2 selection and first overlap</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-nef48-side",
  "label":"Direct mode 21: selected W2 epochs, joint rejections and first later writes",
  "anchor":"nef48-side",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_nef48_side.py","scripts/check_nikon_route47_direct.py","scripts/relink_nikon_route47.py"],
  "conditions":"Reopened both 100-file Direct traces, isolated volatile preview and pre-byte model tap, no new guest execution.",
  "limits":"Publication epochs are not allocation leases. Only modeled output and VF stores, no all-CPU or DMA coverage. No NEF or hardware claim.",
  "nodes":[
    {"id":"claim.nikon-nef48-single","label":"Each skipped Direct tick has exactly one bad pointer predicate.","anchor":"nef48-gates","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-nef48-ring","label":"All selected W2 words bind to a SIDE call and a specific publication epoch in both Direct series.","anchor":"nef48-origin","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-nef48-overlap","label":"The first later observed overlap of a copied W2 plane is always another W2 write.","anchor":"nef48-life","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-nef48-owner","label":"What object and allocation lease back each nonstandard SIDE assignment?","anchor":"nef48-origin","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.nikon-nef48-side","depends_on","exp.nikon-route47-direct"],
    ["claim.nikon-nef48-ring","depends_on","claim.nikon-route47-side"],
    ["claim.nikon-nef48-overlap","depends_on","claim.nikon-nef48-ring"],
    ["question.nikon-nef48-owner","depends_on","claim.nikon-nef48-ring"]
  ]
}
```

</details>
