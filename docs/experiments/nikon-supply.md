<a id="nikon-supply"></a>
# When can the native builder pop the four W8 inputs?

**Historical audit PASS: C1.70 and C1.62. Continuous recording remains
FAIL.** No new execution of camera code or new guest. This refines the
[original W8 release timeline](nikon-ledger.md): the first two positions
can miss their lease for different reasons. The four-entry count test
[already has a separate three-versus-four control](safety-ring.md#ring-refill);
that control supplies no trace events for these captures.

## Prediction and method

If insufficient list supply explains all premature clears, every early
`frame+94` clear will precede the fourth actual `pool+90` enrollment of
its eventual builder. The competing prediction is that position 0 lacks
the fourth node, but some clears of position 1 occur with all four nodes
already at the FIFO head. A count of four objects drawn from different
rotations cannot distinguish the two.

The stock Thumb instructions below are runtime PCs. The `eg1850_mas`
masters are loaded at `0x10020000`; subtract this base for file offsets.
Module hashes are registered below. The helper loads the count at
`pool+90h+8`; at the comparison, R4 is the requested number of rows.
At each selected successful builder the entry supplies R1=4, and the
zeroing call retains the count test's Thumb return address in LR. This
selects the count-checked path, not a separate cached path through the
same function. Less than four returns zero on this path. Enrollment is
the commit at the list count store, not merely an attempted insertion.

| Stock evidence | C1.70 | C1.62 |
|---|---:|---:|
| W8 pool | `C235EA40` | `C235BE00` |
| Head / tail insertion count store | `1034BF6A` / `1034BF9C` | `1034B046` / `1034B078` |
| Count helper call / compare | `10264D1E` / `10264D22` | `10264BE2` / `10264BE6` |
| Builder entry / successful zeroing call | `10264CFC` / `10264D30` | `10264BC0` / `10264BF4` |
| W8 copy dispatch / frame +94 clear instruction | `102CE544` / `10266EE0` | `102CE190` / `10266DA4` |

Use the #102 source pairs from the `ledger`, `long`, `group` (+440) and
`boot` (CMD 0x800) arms per build. Check the exact archived log and JSON
hashes and the queue event file against the log's fixture hash; no
replacement logs, regenerated reports or cross-boot events. The
checker independently follows original queue receipt, sync, row takes,
and each selected W8 MMIO write to its CPU shadow, copy and FIFO pop.
It replays list count and membership changes, matching all four
contiguous builder positions against four distinct original pool+10
acquisition episodes. The simultaneous FIFO prefix at the first unlink
must contain precisely those four enrollments. In each selected quartet
that prefix existed continuously from its fourth enrollment to the
first unlink. All four copies are checked against the exact stage,
shadow and MMIO chain, including the initial setup quartet when selected.
The nested free, outer free and first returned +94 clear instruction
must be from the same frame activation; free entry is not the return.

`Before quartet`: clear before the latest enrollment among those four.
`Ready but late`: all four already present, clear before selected pop.
`Intact`: pop and copy of the specific W8 word complete before release
entry. This is not a lease through IIP DMA or a pixel freshness result.
All order predicates use combined log order, not elapsed time inferred
from line counts.

## Results

The positions below are relative to the builder, not absolute ring
rows. Counts are **before quartet / ready but late / intact** per take.

| Historical selection | Build | Position 0 | Position 1 | Position 2 | Position 3 |
|---|---|---:|---:|---:|---:|
| `ledger` · 60, at sync | C1.70 | 15/0/0 | 0/8/7 | 0/0/15 | 0/0/15 |
| | C1.62 | 15/0/0 | 0/0/15 | 0/0/15 | 0/0/15 |
| `long` · 300, at sync | C1.70 | 75/0/0 | 0/68/7 | 0/0/75 | 0/0/75 |
| | C1.62 | 75/0/0 | 0/55/20 | 0/0/75 | 0/0/75 |
| `group` · 60 per view | C1.70 | 15/0/0 | 0/8/7 | 0/0/15 | 0/0/15 |
| | C1.62 | 15/0/0 | 0/0/15 | 0/0/15 | 0/0/15 |
| `boot` · 60 per view | both | 15/0/0 | 0/0/15 | 0/0/15 | 0/0/15 |

The gated `owners` (last take before sync) and `ordered` (original
chronological submission) views select the **same 15 position-1 episodes
within each arm and build**, not 30. Some position-3 takes reuse one
pop: two each in `ledger170`, `long170` and `long162`, and one in each
`group` ordered view. The take counts keep these reads. The same-run
union over views instead counts 479 / 481 distinct pops across the four
archives per build; the per-position totals are 122 / 120 / 120 / 117
on C1.70 and 122 / 120 / 120 / 119 on C1.62. No edit-list or pixel
filter was applied. Short and long boots can share a trajectory prefix;
these are not independent statistical trials.

**Position 0:** every selected clear has exactly three live +90 entries.
A builder cannot consume its eventual quartet yet. **Position 1:** all
120 distinct selected episodes per build have their quartet supplied
before clear. On C1.70 **84** clear before pop; on C1.62 **55** do.
For these late episodes the actual count is four at clear, and no
builder entry or IIP tick is observed between the fourth enrollment and
clear. The successful builder enters after clear. In the 300-picture
arms a RAW edge does occur in 67 of 68 / 51 of 55 such intervals; it is
not evidence of an intervening builder attempt. A separate boot with
the earlier command latch has intact position 1 on both builds, not a
universal startup failure or a proven effect of the latch alone.

For example, the C1.70 `long` turns **41/42** share one quartet: clear
of position 0 at log index 80579 → fourth enrollment 80674 → clear of
position 1 at 80698 → builder entry 80797 → pops at 80800 and 80806.
On C1.62 the `long` turns **93/94** give the same order: 89830 → 89927
→ 89947 → 90067 → 90070 and 90075. Indices are zero-based from the
record-case marker. A successful count-path attempt with that prefix
was no longer excluded by W8 supply, but no attempt was observed in the
window. The trace does not show that the full builder was runnable, or
that an earlier attempt under a different schedule would be safe.

## Controls, reproduction and limit

From the repository root with the pinned analysis environment (`$py`),
point `$archive` at the private #102 folder, `$master170` / `$master162`
at the pinned modules. The checker reads each archived report/log pair and its queue
file as detailed in its manifest; output includes
all four members for each selected builder. Keep the output private.

```sh
"$py" scripts/check_nikon_supply.py "$archive" --build C1.70 --master "$master170"
"$py" scripts/check_nikon_supply.py "$archive" --build C1.62 --master "$master162"
"$py" -m unittest discover -s tests -p test_nikon_supply.py
```

The adjacent positions in the two examples discriminate before-quartet
from ready-but-late without changing a scheduler or address. Positions
2/3 are same-builder intact controls. Both builds reject in-memory
removal of the fourth enrollment, a sibling copy sent to the wrong
stage, a substituted count-gate return, an altered archived clear, and
an ordered take replaced with the at-sync take. Synthetic controls also
reject a wrong FIFO episode and copy completion during release. Inputs
remain unmodified; no W8/W1 address correction or encoder override. The
archives still have synthetic input, a model FE55 color hold, emulated
peripherals/IIP timing, and diagnostic AVC. The two latch arms retain
commands in the model. There is no physical ownership, scheduler,
firmware change, or camera recording claim.

**Next:** identify which event permits the +94 return while a fully
supplied quartet is awaiting the next original builder opportunity. A
later IIP invocation alone does not identify that event.

<details>
<summary>Evidence graph · W8 quartet supply before frame release</summary>

<!-- research-graph -->
```json
{
  "id": "exp.nikon-supply",
  "label": "W8 quartet supply before the original frame release",
  "anchor": "nikon-supply",
  "runs": {"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts": ["scripts/check_nikon_supply.py","scripts/check_nikon_ledger.py","scripts/check_nikon_active.py","scripts/check_nikon_avc_inputs.py","scripts/check_nikon_owner.py"],
  "conditions": "Eight #102 archival runs, original W8/W1 addresses, record-case logs with their hashed queue events, active and command-latched arms.",
  "limits": "FIFO and builder opportunities in archived guest traces, not hardware scheduling, full runnable state, continued DMA lease or stock N-Log recording.",
  "nodes": [
    {"id":"claim.nikon-supply-zero","label":"Every selected relative position-zero clear precedes the fourth enrollment with exactly three W8 +90 entries live.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-supply-all-short","label":"Insufficient W8 list supply accounts for all early +94 clears.","evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-supply-no-attempt","label":"Late position-one clears occur with the exact quartet at the FIFO head and no observed intervening builder entry.","evidence":["emulated"],"hypothesis":"supported"}
  ],
  "edges": [
    ["claim.nikon-supply-zero","depends_on","claim.nikon-ledger-release"],
    ["claim.nikon-supply-zero","depends_on","claim.safety-ring-refill"],
    ["claim.nikon-supply-all-short","depends_on","claim.nikon-supply-no-attempt"],
    ["claim.nikon-supply-no-attempt","depends_on","claim.nikon-model-coded"],
    ["claim.nikon-supply-no-attempt","supports","question.nikon-ledger-fence"]
  ]
}
```
</details>
