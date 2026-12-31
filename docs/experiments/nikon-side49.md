<a id="side49"></a>
# Stage 49 · Which allocation reaches the SIDE copy?

**Offline only. Hardware NO-GO.** Mode 21, preview job 9, synthetic
FHD25, N-Log, no REC/HDMI. The [stage 48 constructor probes](nikon-nef48.md#nef48-life)
show an address twice, not its lease. The [historical word epochs](nikon-nef48-side.md#nef48-origin)
do not include node histories. Do **not** join those runs to another
boot by object address.

**Prediction.** If the older members of a batch are consumed after
frame teardown, an unchanged queue node should bracket the release,
possibly a new allocation and a new writer, before the original pop.
A wrong producer instead predicts a different enqueue or an already
small descriptor at insertion. A late overwrite predicts a different
source at the callback or a later write to the job record.

<a id="side49-path"></a>
## From a pool reference to an output word [static]

Runtime Thumb PCs in hex, C1.70 / C1.62, EG base 10020000; subtract
the base for file offsets, **not** for RAM or MMIO. Use each build's
own literals and trace. The release service switches into ARM state.

| Site | Operation |
|---|---|
| 102664EA / 102663AE | Request 68 bytes, copy an existing descriptor, allocate its eight-byte companion, then seed via 10266514 / 102663D8. The first allocation ID below is the corresponding observed return, not the next constructor. |
| 10264480 / 10264344 | Pool literal 102647E4 / 102646A8 = C235E300 / C235B6C0. Return to frame+A0 at 10264484 / 10264348, **not** +94. |
| 102CE4AC / 102CE0F8 | If +50 is empty, replenish through 102CE3DE / 102CE02A. Pop +10. On unequal callback result set original+10 to 1 at 102CE408 / 102CE054; put the returned pointer on +10, original on +50 and each subscriber queue. |
| 102CE4D8 / 102CE124 | Also append original to +70. At tail commit 1034BF9C / 1034B078 R4=node, R5=header, R6=object. Pop +50 for the frame. |
| 10266F22 / 10266DE6 | Release frame+A0 via 102CE6B2 / 102CE2FE. On nonzero object+10 free the pointer from +4 and then the object. Return to clear frame+A0. |
| 1034C30C → 1034C322 / 1034B3E8 → 1034B3FE | Allocation request length in R1 and returned R0. Separate from allocator header store 10118914 / 101188E0 (ARM). For free, pair 1010481C → 1010483C / 101047E8 → 10104808 by CPU, SP, LR; require zero status. |
| 102CE492 / 102CE0DE | Pop +70; the alternate fill path has no +70 age. Join the committed node to removal and return, not just the same address. |
| 102CD760 / 102CD3AC | Callback tail branch, R0=record, R1=source, R2=68 hex. Compare all 104 source and destination bytes. The [job layout](nikon-route47-side.md#route47-job) gives record = J+3F8+68×row. |
| 102BF708 / 102BF354 | Terminal uses R5=first record+18 and R1=UV−Y, while the subsequent channel-2 load uses **only Y** at record+2C. This is not a new subtraction on each row. |

<a id="side49-age"></a>
## Age and reissue [emulated]

**C1.70 A / B PASS** for the measured path; the claim that a
valid-looking W2 implies a valid lease is **refuted**. In FE11–128
each arm has 117 +70 pops and one fill (FE11). At every observed pop
the node still contains the original pointer; at insertion all refer
to a wide descriptor in the six-slot set. Count release only upon
the original successful frame+A0 free return before copy. Count
reissue only for a later observed allocation at the **exact same**
address. The two counts need not agree.

| Arm / position | Pops | IIP ticks in queue | Released | Reissued | Out of set |
|---|---:|---:|---:|---:|---:|
| A / 0 | 29 | 3 | 29 | 29 | 3 |
| A / 1 | 29 | 2 | 29 | 29 | 4 |
| A / 2 | 29 | 1 | 0 | 0 | 0 |
| A / 3 | 30 | 0 | 0 | 0 | 0 |
| B / 0 | 29 | 3 | 29 | 27 | 6 |
| B / 1 | 29 | 2 | 26 | 26 | 6 |
| B / 2 | 29 | 1 | 0 | 0 | 0 |
| B / 3 | 30 | 0 | 0 | 0 | 0 |

Age explains the **opportunity**, not the resulting word. A: 51
of 58 first-pair pops return in-set Y despite reissue. B: 43 of 55
released first-pair references return in-set Y. In B, FE18 copies
before release; FE21 is already released with Y still unchanged;
FE57 has no observed same-base reissue but a zero write at 10309844
to C2D03FBC. Missing same-base return does not exclude other overlaps.

One full group from **C1.70 A**. Positions are rows of the **same**
four-record CPU1 batch, not four consecutive selections. B3 was used
on FE8, **before** the other three. All four entries came from CPU0;
all 104 bytes matched at each copy. Units are **intervening IIP
ticks / virtual µs**. “Last” includes a later release of a different
allocation at the same address. A dash means no preceding free
observed in the measured window; do not substitute a zero interval.

| Row / FE | Enqueue → copy | Original free return → copy | Last free return → copy | Enqueued → copied Y |
|---|---:|---:|---:|---|
| B0 / 13 | 3 / 141243.280 | 2 / 71575.600 | 1 / 45678.712 | EC3FC800 → CFF54400 |
| B1 / 14 | 2 / 101554.144 | 1 / 37886.896 | 1 / 37886.896 | ECA73A00 → EF5A6A00 |
| B2 / 15 | 1 / 61356.376 | — | — | EAA20000 unchanged |
| B3 / 8 | 0 / 21426.728 | — | — | EB097200 unchanged |

In the next batch A0 / FE17 and A1 / FE18 look **valid** but
EB70E400 → EC3FC800 and EBD85600 → ECA73A00 come from **different**
allocations. Queue ages 3 / 141526.960 and 2 / 101647.120; last
free ages 2 / 77992.696 and 1 / 38472.728. The same producer and
startup phase do not guarantee retention.

<a id="side49-writer"></a>
## First divergence [emulated]

**C1.70 A, FE13.** Allocation return line 95086, task stack
C51C1EA0, LR 102664EF. CPU0 programs C2D11038, EC3FC800 / EC738100.
The callback returns C2D16470. The original gets the release mark,
then node C2CC51B8 at C235E370 (line 180810, 34.035516056 s).
The +50 pop puts the original in C2D35F40+A0. After the owner
mask goes 3→1→0, CPU1 releases the companion and **returns zero**
for the descriptor at 34.105183736, line 195148. The +70 node
is **still pending**. The first later write to +2C is 10117020,
C2D16A90, line 197598. There are **two** later allocations, not
one continuous lease: 28 decimal bytes (line 197609), freed at
200754, then 104 (204284, LR 102CD9E1). CPU0 programs 1024×576,
CFF54400 / D0015400, at 10308CE4 / 10308D04. CPU1 removes the
same node and copies into C235F72C at 34.176759336; the new Y
reaches 20102308 at 34.176971624 and FE13 at 34.392113016.

Why **D028FD00**, not D0015400? On CPU0 line 142892 the terminal
used C235F744 and EAD5B900−EAA20000 = 33B900. The Y-only publication
does not replace this delta. The model reports 1080/1080 rows for
FE13 despite an out-of-set Y. Model row completion is not validation
of a frame for recording. Separate full-transfer witnesses cover the
wide six-slot range, not arbitrary out-of-set addresses.

**C1.70 A, FE14** instead reissues C2D110C0 to the VF constructor
(LR 102CD795); 10308A2A / 10308A44 write EF5A6A00 / EF8E8E20,
2014×1130. That path is absent from the stage-48 constructor pair.
Do not silently assign this boot's events to the old trace.

**C1.70 B, exceptions matching the earlier values.** The current
trace supplies the actual later writers, not retrospective allocation
evidence for the archive:

| FE | SIDE object | Last Y writer before copy |
|---|---|---|
| 14 / 25 | C2D110C0 / C2D02E90 | VF constructor 10308A2A, EF5A6A00 / EDB82C00. |
| 17 | C2D11258 | The eight-byte allocation C2D11280 (return line 236603) receives D00D6600, 00182200 from STRD 103092FA. Its **second** word at C2D11284 aliases the old +2C. |
| 26 | C2D02F18 | ARM 10118914 stores C2D02F29 at C2D02F44 with R4=C2D02F40. The allocator returns C2D02F48, **not** the old descriptor. |

<a id="side49-archive"></a>
## C1.62 archival control, not a new lifetime measurement

Rechecked [the original stage-48 owner audit](../../scripts/check_nikon_nef48_owner.py)
on the early 25-target log SHA-256
`eb66d90513a760ad0cc7ed5ac05cf68c43209f271f88d5e5ac9b97cd243f2f63`.
Same boot, CPU1, +70 pop and record C235CAEC, same MMIO word
20102308. FE13: C2D16EB8 → EC3FC800, set 34.177048952;
W8 ED0EAC00 is not a W2 failure. FE21: C2D172F8 programmed
EAA20000 / EAD5B900 then CFDD2200 / CFE93200; replacement set
34.500133480, selected 34.712130808. Wide model output uses
D010DB00. FE33: C2CFC928 programmed ECA73A00 but selected
046A07DC, window 2 refused. Last writer, queue age, release and
allocation epochs are **UNKNOWN** on this archive; C1.62 verification
of those mechanisms is **BLOCKED** without a new observation.

<a id="side49-read"></a>
## Recheck

Run [the checker](../../scripts/check_nikon_side49.py) with
`FOLDER MASTER --log-sha256 EXPECTED` under the
[host guard](../research-storage.md), 1 GiB. Input is the original
record case, not an earlier report. The output uses absolute one-based
log lines. Separate the primary take from evaluation sweeps. Count
`TP iip` events strictly between probe lines; use line order within
equal timestamps. Microseconds are virtual translated-block estimates,
not instruction-exact times or real camera latency.

Expected log SHA-256, C1.70 A then B:

* `f6a6d738106495de05a8a5c7de3bbaf0b517e0fe1d307ef0bf67d83cdbffa084`
* `1e74091d3ad06beefb5d30cc4d1161b3c7051fd0174a06f91462b54d4f2a1f72`

The checker reconstructs each original allocation from the request,
header store, allocator return and caller return. It records CPU, stack
and return address as **task context**, not symbolic RTOS task names.
For each pop compare actual node payload, list commit/removal, release
status and subsequent byte writers in trace order, even at equal times.
Counters include primary FE11–128 only; the detailed JSON starts at
FE8 to retain the B3 companion and initial terminal. FE9–11 are fills,
not inferred queue entries. Synthetic tests in
[test_nikon_side49.py](../../tests/test_nikon_side49.py) challenge a
new issue at the same address, node reuse, a straddling halfword and
a late single-byte overwrite with unchanged value.

<details>
<summary>Evidence graph · SIDE descriptor lifecycle</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-side49",
  "label":"Mode 21: SIDE queue age, frame+A0 release and descriptor reissue",
  "anchor":"side49",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"BLOCKED"}},
  "scripts":["scripts/check_nikon_side49.py","scripts/check_nikon_nef48_owner.py","scripts/check_nikon_nef48_side.py"],
  "conditions":"Isolated preview, volatile two-session recorder, chart, original +70 pop and frame+A0 path, model pre-byte output, no HDMI or movie.",
  "limits":"CPU stores in watched ranges only. No full DMA exclusion, backing-pixel ownership, physical throughput or stock recording claim.",
  "nodes":[
    {"id":"claim.nikon-side49-stale","label":"A retained SIDE node can outlive a successful free of its frame+A0 descriptor and deliver a different allocation to the record.","anchor":"side49-writer","builds":["C1.70"],"evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-side49-valid","label":"A W2 Y in the six-slot set proves that the enqueued descriptor allocation survived until its callback.","anchor":"side49-age","builds":["C1.70"],"evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-side49-backing","label":"Can an independent record lifetime also preserve the actual backing plane generations through consumption?","anchor":"side49-age","builds":["C1.70"],"evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.nikon-side49","depends_on","exp.nikon-nef48"],
    ["claim.nikon-side49-stale","depends_on","claim.nikon-nef48-rebuild"],
    ["claim.nikon-side49-valid","depends_on","claim.nikon-side49-stale"],
    ["question.nikon-side49-backing","depends_on","claim.nikon-side49-stale"]
  ]
}
```

</details>
