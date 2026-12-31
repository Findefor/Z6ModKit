# Mode 21: who supplies the selected W8 word?

<a id="nikon-w849"></a>
## Question and prediction

**Offline only. Hardware NO-GO.** Isolated mode-21 preview, job 9,
synthetic FHD25 N-Log input. No REC or HDMI. A/B below name separate
boots, not the two banks within each boot.

Is an invalid word assembled by the packer, or is a released object
still queued when its storage is reused? [Earlier allocator
overlap](nikon-w8-source.md#nikon-w8-source) predicts a flagged link
at the original object's +2C, not a bad address synthesized by IIP.
[The two-owner path](nikon-fence.md#nikon-fence) is a separate
prediction, not a premise. The control is the same row of the other
bank and the earlier rotations before the bad word appears.

<a id="w849-archive"></a>
## Register-only archives

Reopened three original [stage 48](nikon-nef48.md#nef48-life) logs.
Every FE11–128 primary selection joins the last preceding ring store,
the matching bank and row, the source array and each callback's
object. A replacement with the same value still ends the old epoch.
Only the two VF stores for that generation count toward a current
address. No ownership or memory read is inferred from this match.

| Log | Eligible rows 0,1,2,3 | Current rows 0,1,2,3 |
| --- | --- | --- |
| C1.70 late | 17,29,30,30 | 2,1,30,30 |
| C1.70 early | 28,28,30,30 | 2,2,30,30 |
| C1.62 long | 28,29,30,30 | 0,4,30,30 |

Denominators are 29,29,30,30. These are counts of selected W8
addresses, not of captured files. In the late C1.70 boot the A0
words at FE17/25 are ED7FAC00/ED0EAC00. All twelve A0 turns
FE33–121 fail alignment. All twelve B0 controls FE37–125 pass.
At FE41 the callback takes C2D37858, not an address computed
backwards from C2D37869. FE49 takes C2D381E8 with C2D381F9.
In the early boot FE41 takes C2D38E20 with ED7FAC00. The first
different published word is FE17, with the **same** callback
object C2D10FB0 and a different value ECA73A00. The first
different object in publication order is FE19, not FE12: the
latter selects the fourth member of the same batch. This is
a comparison of different boots, not yet a controlled effect.

<a id="w849-check"></a>
## Method

The [checker](../../scripts/check_nikon_w849.py) takes the exact
log, build and an independently retained SHA-256, with the original
master supplied via `--master`. Verify EG at load base 10020000
and the unique five-instruction ARM sequence before examining a
log. All sites below are runtime addresses; subtract the base for
code file offsets only. The stage 49 observer
(`scripts/relink_nikon_lifecycle49.py`)
provides the ordered register, RAM and MMIO evidence. No guest
memory writes are added by these probes. Times for FC and RAM events
estimate the end of the current translation block; use line order
for ties. IIP differences count intervening tick records.

| Site | C1.70 | C1.62 |
| --- | --- | --- |
| +90 enqueue / pop | 1034BF9C / 1034C0B2 | 1034B078 / 1034B18E |
| +94 assign / release / clear | 1026454E / 10266EDC / 10266EE0 | 10264412 / 10266DA0 / 10266DA4 |
| Owner BIC / byte store | 10326BEA / 10326BEE | 10326276 / 1032627A |
| ARM flagged link | 10118914 | 101188E0 |
| Callback BLX / 68h-byte tail call | 102CE544 / 102CD760 | 102CE190 / 102CD3AC |
| +2C load / store | 102BF7A4 / 102BF7A6 | 102BF3F0 / 102BF3F2 |
| MMIO | 103BF8D4 | 103BEB38 |

The W8 arrays start at C235F34C/C235C70C. For row r the load
takes array + 68h × r + 2Ch. R6 is the record address before
the load and the payload before the store. The destination is
shadow C237815C/C23754DC + 40h × r + 20h. The next store uses
the independently observed bank and row. The same array and
shadow addresses are reused between banks; a bare address match
cannot identify the generation.

<a id="w849-age"></a>
## Queue and frame lifetime [emulated]

**C1.70 170A and 170B PASS** for the measured path. **C1.62 BLOCKED**
for this extended check: the register archive above lacks the matched
reads, writes and release returns. Do not splice logs by address.
For each sealed log below, FE11–128 is 118 primary selections at
IIP counts 1034–1151. Count only `TP … iip` lines after the unique
`Case: C1.70 record` marker. The defaults boot contributes nothing.
All line references are one-based in the unmodified file.

| FE11–128, by row 0,1,2,3 | 170A | 170B |
|---|---|---|
| +90 enqueue, pop and callback | 29,29,30,30 | 29,29,30,30 |
| Successful parent free and +94 clear before dispatch | 29,29,0,0 | 29,26,0,0 |
| Same base issued again between enqueue and copy | 27,28,0,0 | 25,25,0,0 |
| Eligible (128-aligned in [80000000,F1000000) hex) | 17,29,30,30 | 17,20,30,30 |
| Equal to either current VF Y | 2,1,30,30 | 2,4,30,30 |

Match a tail insertion by node, header and payload after the node's
previous unlink, not by descriptor address alone. In both boots all
118 have a preceding allocation return. Enqueue to dispatch spans
3,2,1,0 IIP ticks by row except for one row-2 interval of zero per
boot. In each boot 116 have both frame+C owner-byte transitions, child
then parent free calls, zero return from the parent service and a
confirmed zero store to frame+94. The sequences 3→2→0 / 3→1→0 occur
75/41 times in 170A and 78/38 times in 170B. Two episodes per boot
(one each in rows 2 and 3) have unknown release order. 170B FE18,
50 and 54 are row-1 exceptions with clearance **after** dispatch.
Absence of a same-base return does not exclude overlapping reuse.

<a id="w849-writer"></a>
## Last observed CPU writer and copy [static, emulated]

For every selection the observed source read, record store, shadow
store and selected MMIO word agree. The packer does not introduce
the invalid value. In 170A all 12 ineligible words are A0, FE33
through FE121 in steps of eight. Each follows +94 clearance, reissue
at the same base and the ARM store at 10118914. The store writes
the flagged header link at R4+4 = old object+2C; the new allocation
returns R4+8 = old object+30. The remaining 106 last CPU stores are
10308A2A (63) and 10308CE4 (43).

**170A FE41, IIP 1064.** Node C2CC60F4 enqueues C2D37858 at line
417582. Frame C2D35F40 takes that pointer at 417638. Owner state
3→2→0 precedes the parent free return at 431378 and +94 clear at
431380. The base reappears at 432368. Line 433328 writes C2D37869
at C2D37884; 433330 returns C2D37888. The node is not unlinked until
448879. The callback at 448893 reads the word at 448915 and copies
it to C235F34C+2C at 448919; the shadow store is 450229. Enqueue
and clearance precede dispatch by 3 / 2 ticks (about 141.29 / 77.26
ms). FE49 repeats this with the opposite owner order, C2D381E8 and
C2D381F9. This supports a queued pointer surviving its allocation.

**Counterexample to a valid-word lease.** 170B FE41 uses the same
node address but object C2D38E18. The parent free returns at 428802,
clear is 428804, the base returns at 431897 and 10308CE4 writes
ED7FAC00 at 431956. The copy reads it at 446195. It is eligible but
not current. The same issue occurs in 170A FE17/25 and the apparently
good other-bank controls FE37/45. Eligibility does not prove that the
enqueued object is still owned.

**170B negative control.** The 97 eligible words divide 66/31
between 10308A2A and 10308CE4. Only 18 of 21 ineligible words have
the flagged-link store (10 row 0, 8 row 1), including FE49:
C2D24010 → C2D24021. The other three also follow clearance but have
different last CPU stores:

| FE | +94 clear line | Store line / PC | Value | Read line |
|---|---|---|---|---|
| 22 | 268672 | 272424 / 10370C42 | C2CC5B58 | 276567 |
| 29 | 327719 | 330968 / 1030915A | 0 | 344102 |
| 57 | 561844 | 566150 / 1035D306 | 0 | 579398 |

The flagged-link mechanism is **supported**, not universal. The
purpose of these three stores and the cause of the A/B distribution
remain unknown. CPU observations in watched ranges do not exclude
DMA, demonstrate a pixel lease, or prove physical recording.

## Recheck

Run `scripts/check_nikon_w849.py LOG C1.70 SHA256 --master EG` under
the host storage guard, with the original EG master and the matching
private `points.log`. Compare the log hash with the independent seal:

- 170A: `f6a6d738106495de05a8a5c7de3bbaf0b517e0fe1d307ef0bf67d83cdbffa084`
- 170B: `1e74091d3ad06beefb5d30cc4d1161b3c7051fd0174a06f91462b54d4f2a1f72`

[Synthetic checks](../../tests/test_nikon_w849.py) cover boot
isolation without renumbering, a shifted array, a wrong bank, a
foreign allocator return and a same-value byte overlap.

<details>
<summary>Evidence graph · W8 queue and source lifetime</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-w849",
  "label":"Mode 21: W8 queue, frame+94 release and word provenance",
  "anchor":"nikon-w849",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"BLOCKED"}},
  "scripts":["scripts/check_nikon_w849.py","scripts/check_nikon_w8_source.py","scripts/check_nikon_nef48_side.py"],
  "conditions":"Isolated preview job 9, synthetic FHD25, mode 21, N-Log, no REC or HDMI; FE11 through FE128 in two separate boots.",
  "limits":"Only monitored CPU stores and callback reads. No DMA exclusion, backing-plane lease or hardware claim. Register archives alone cannot verify the lifecycle.",
  "nodes":[
    {"id":"claim.nikon-w849-retained","label":"A W8 node on +90 can outlive frame+94 release and deliver a later allocator link to the original callback.","anchor":"w849-writer","builds":["C1.70"],"evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-w849-lease","label":"An eligible W8 word proves the original queued allocation survived until dispatch.","anchor":"w849-writer","builds":["C1.70"],"evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-w849-universal","label":"All ineligible W8 values in both boots come from the ARM flagged-link store.","anchor":"w849-writer","builds":["C1.70"],"evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-w849-reuse","label":"Which operations account for the three non-link stores after frame clearance in 170B?","anchor":"w849-writer","builds":["C1.70"],"evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.nikon-w849","depends_on","exp.nikon-nef48"],
    ["claim.nikon-w849-retained","depends_on","claim.nikon-w8-allocator-overlap"],
    ["claim.nikon-w849-lease","depends_on","claim.nikon-w849-retained"],
    ["claim.nikon-w849-universal","depends_on","claim.nikon-w849-retained"],
    ["question.nikon-w849-reuse","depends_on","claim.nikon-w849-universal"]
  ]
}
```

</details>
