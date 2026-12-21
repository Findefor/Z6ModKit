# Which descriptor reaches the next W1 publication?

<a id="nikon-w1-next"></a>

**C1.70 PASS; C1.62 PASS** for the selected queue histories and the
unchanged same-build W1/AVC trajectory. Evidence: `static, emulated`.
The next W1 row takes the fourth descriptor removed from the prepared
card queue, not the descriptor kept in the earlier AVC receipt.

## Prediction and observations

If the change comes from the source rotation and FIFO staging, the
replacement must be visible first on the source list, then find its
own committed tail insertion at `pool+0x70`. Its node should survive
until the matching native pop, then flow through the same job, bank,
row and pointer field to the changed W1 destination. Equal descriptor
addresses alone do not prove this chain. A new refill in the consumer,
a head insertion, a different row writer, or a stale receipt would
make a different trace.

| Build and sample | Turn | Actual +70 enqueue and dequeue order from empty | Fourth node | Source node taken → rotated to |
| --- | ---: | --- | --- | --- |
| C1.70, 46 | 48 | `C2D2D940 C2D2D9C8 C2D2DA50 C2D15CA0` | `C2CC854C` | `C2CC63B0 → C2CC6764` |
| C1.70, 46 | 56 | `C2D2E698 C2D162D8 C2D16348 C2D2DB08` | `C2CC85AC` | `C2CC6410 → C2CC683C` |
| C1.62, 16 | 20 | `C2D0D8E0 C2D0D968 C2D0D9F0 C2D0DA78` | `C2CC83FC` | `C2CC6254 → C2CC6524` |
| C1.62, 16 | 28 | `C2D28A30 C2D28AB8 C2D28B40 C2D28BC8` | `C2CC845C` | `C2CC62B4 → C2CC65FC` |

For each selected descriptor the producer consumes the source
`+0x10` node, rotates the same **descriptor** to that source list's
tail using another **node**, and stages it on `+0x50` and `+0x70`.
The replay checks that node change and the source count delta from drop
through rotation, including intervening committed changes on other CPUs.
It pops the companion `+0x50` node and stores the descriptor in
`frame+0xA8`. Job 9 then pops the distinct `+0x70` node. In every
selected cohort, the fourth entry arrives at count four and is
removed at count zero. The targets are removals 44→52 on C1.70 and
16→24 on C1.62. This is the live card pool, distinct from the primary
fixture pool in [pool-origin](pool-origin.md#pool-registration) and
the W8 packed-copy list. The timing/AVC join remains the
[W1 route](nikon-w1-route.md#nikon-w1-route) one: W1 writes to the
new pair between the accepted AVC copy and AVC reading the old pair.

C1.70 T48's source node came from a previous rotation rather than an
initial insertion. The same descriptor `C2D15CA0` already passed
through the ready list on node `C2CC8378`; the actual T48 publication
takes it again on `C2CC854C`. The T56 source node and both C1.62 target
source nodes, by contrast, are traced back to the source insertion
caller, not a prior observed rotation of those nodes.

| Landmark | C1.70 | C1.62 |
| --- | --- | --- |
| Card pool / ready header (RAM) | `C235EC10 / C235EC80` | `C235BFD0 / C235C040` |
| Source insertion caller return LR | `102CCC6F` | `102CC8BB` |
| Return LR of source rotation / companion append | `102CE411 / 102CE41B` | `102CE05D / 102CE067` |
| Return LR of ready append | `102CE4DD` | `102CE129` |
| `STR.W R0,[R4,#0xA8]` | `102645B2` | `10264476` |
| Ready tail count store / removal / pop witness | `1034BF9C / 1034C05C / 1034C0B2` | `1034B078 / 1034B138 / 1034B18E` |

Original EG runtime base: `0x10020000`. Listed code sites are runtime
addresses; subtract the base for master offsets after clearing the
Thumb bit in an odd LR. RAM addresses are not file offsets.

## Replay and controls

Use the cold FHD30 state-direct run, 10-bit request, Off and original
START/STOP from [W1 route](nikon-w1-route.md#nikon-w1-route). Use the
read-only PB plugin and launcher recipe from
[#72, commit 49e7a7e](https://github.com/Findefor/Z6ModKit/blob/49e7a7eef8aadfe615875dd310925a554fb28344/docs/experiments/nikon-w8-lifetime.md),
no network and no extra guest stops. Extract only its source locally:
`git show 49e7a7eef8aadfe615875dd310925a554fb28344:scripts/nikon_pool_witness.c > "$private/nikon_pool_witness.c"`.
Leave `LAB_ROW_WATCH` unset. Set `LAB_POOL_ARGS` to
`build=C1.70,pool=c235ec10,objects=c2d15ca0:c2d2db08` or
`build=C1.62,pool=c235bfd0,objects=c2d0da78:c2d28bc8`.
Pool observer source SHA-256:
`68ffc84c84eefb9f56adc448a4acd23e40fb2ef75045810fbc5a4596ed6f4eef`;
pool observer ELF SHA-256:
`6178fa744881aa113355835ef715472ce5a77ac78b414338e482867b1edc8535`.
Master and model identity come from the capture envelope and graph
below; the guest output and all input/trajectory ledgers must match
the distinct same-build reason run.

| Build | Capture log SHA-256 | Reason log SHA-256 |
| --- | --- | --- |
| C1.70 | `f5f3215615f04c28d395a3dc114415af5c9ee82b03b9d8e12fa7c22754737f76` | `7a9c0905ccbb54d12830cf162dc429048e04a3e43ea0ffe2fe2b52a6b68be4b3` |
| C1.62 | `2b46467ec71538d04cab7f163dcb9bb3aeecca8349591ec828dc9d92240d048f` | `a5cccb967018c2ce0a1c7fd1f9fcd2a78b5fa9593c2192b0193c1afc91028eb0` |

```sh
"$py" scripts/check_nikon_w1_next.py "$next170" "$reason170"
"$py" scripts/check_nikon_w1_next.py "$next162" "$reason162"
"$py" -m unittest discover -s tests -p 'test_nikon_w1*.py'
```

The parser joins the actual counter stores and returned descriptor
on CPU, stack, header and node; it binds that pop to the exact RU
call consumed by the accepted W1 route, rather than a nearby pop or
an earlier reuse. The tests exercise node reuse, FIFO and prepend,
wrong order/count/CPU/stack, truncated stages, and a missing source or
companion event. These are host-only counterexamples, not new guest
experiments.

**Acceptance correction.** Matching a call stack did not establish
unbroken membership in the companion list. In the regression, insert
copies of events 10, 11, 6, 7 before 8 on CPU1, with SP +0x2000.
The old upstream join incorrectly accepted 7→15. Reconstructing the
shared +50 queue yields 7→9 and 11→15. Require the exact call,
insertion, removal and pop from one visit, counting mutations on all
CPUs. An unrelated head insertion and pop can interleave if counts
remain correct. Both original replays above still pass (140/150
companion removals, 131/140 ready removals respectively); the
selected +50 insertion→pop indices are 13178→13182, 13767→13771
and 11156→11160, 11745→11749 in the respective case blocks.

**Limit and next question:** The tested ready cohorts follow the
source producer's chosen order. This does not identify a physical
exposure or prove that the pool has a common ownership agreement with
the AVC scheduler. Determine the lifetime or release condition for
the published pair while AVC retains it. Hardware remains NO-GO.

<details>
<summary>Evidence graph · W1 queue history</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-w1-next",
  "label":"Native W1 source rotation and ready FIFO before the next row publication",
  "anchor":"nikon-w1-next",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_w1_next.py","scripts/check_nikon_w1_route.py"],
  "conditions":"Distinct cold marked state-direct captures and same-build reason controls. Global +50 and +70 queue memberships and counts, with per-call CPU and stack binding, joined to a fresh W1 row publication.",
  "limits":"The selected software queue history does not prove a physical exposure, pixel freshness or a shared AVC lease.",
  "nodes":[
    {"id":"claim.nikon-w1-next-fifo","label":"The observed next W1 row consumes the fourth staged descriptor in the +0x70 FIFO after source rotation.","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"question.nikon-w1-avc-lease","label":"What releases the old W1 pair while AVC keeps its earlier receipt?","hypothesis":"open","evidence":["unverified"]}
  ],
  "edges":[["exp.nikon-w1-next","depends_on","exp.nikon-w1-route"],
           ["exp.nikon-w1-next","depends_on","exp.pool-origin"],
           ["claim.nikon-w1-next-fifo","depends_on","claim.nikon-w1-pointer-rotation"],
           ["question.nikon-w1-avc-lease","depends_on","claim.nikon-w1-next-fifo"]]
}
```
</details>
