# W1 destination changes while AVC holds the old pair

<a id="nikon-w1-route"></a>
## Question and prediction

At [sample 46](nikon-owner.md#nikon-owner-lifetime), did W1 switch
because of a different register writer, or did the same native job
publish a different card descriptor? The latter predicts the same
publisher, same bank/row, same pointer-array index, different selected
objects, and a still-unchanged AVC input. A fourth-row control changes
only that pointer; changing a different index must not redirect row 3.

**C1.70 PASS; C1.62 PASS (decisive regression).** `static, emulated`.
Same job 9 and same pointer-array field, not a takeover by job 8,
separately from W8 refusal. Both builds use the nonempty list branch in
both target publications; C1.62 regresses its own sample 16, not sample 46.

## Observations

Same cold state replay as [#62](nikon-owner.md#nikon-owner-replay):
marked FHD30, depth request 10, Off; Linux QEMU `663416a2` and original
AVC/START/STOP. C1.70 `eg1850_mas_01700` SHA-256
`bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4`;
C1.62 `eg1850_mas_0162a`
`cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b`.
Original Thumb EG load base `10020000`; subtract it for file offsets
from the listed PCs, never from RAM or MMIO variables. The incremental
model hooks add no guest stops beyond the already marked state run.
Each capture matches its own prior reason-probe control on the complete
initial input hashes, jobs, writes, reads, NALs, MOV and published timeline.

| Observation | C1.70, sample 46 | C1.62, sample 16 |
| --- | --- | --- |
| Same row, consecutive uses | row 7, T48 → T56 | row 3, T20 → T28 |
| List pop call / pool (RAM) | `102CE45A` / `C235EC10` | `102CE0A6` / `C235BFD0` |
| Builder pointer store PC | `10264E98` | `10264D5C` |
| Job 9 pointer field (RAM) | `C235FA78` | `C235CE38` |
| Old → new descriptor (RAM) | `C2D15CA0` → `C2D2DB08` | `C2D0DA78` → `C2D28BC8` |
| Load from each object `+2C` / shadow store | `102BF7CE` / `102BF7D0` | `102BF41A` / `102BF41C` |
| Same RAM shadow word | `C2378220` | `C23755A0` |
| IIP writer PC / target | `103BF8D4` / `201023C4` | `103BEB38` / `201022C4` |
| W1 Y destination | `8E9CC000` → `950FC000` | `90D44800` → `92710800` |
| AVC's earlier descriptor `+18` | `C2D15CB8` | `C2D0DA90` |

The no-stop trace additionally observes the pop call with R0 at
`pool+70` and the returned entries (R5 at `102CE466` / `102CE0B2`)
immediately before the fourth pointer stores. The native alternate
replenish call is `102CE452` / `102CE09E`; each target call goes through
an actual list pop, not that branch. The other three batch
entries do not determine the fourth destination. This is the card
pool, not the packed job-9 W8 source list. The timestamps order
old W1 write → accepted AVC copy → new MMIO target → W1 write to
new target → AVC read of old pair. No overwrite of that cached pair
is implied just because the other W1 transfer succeeded.

### Controls and replay

Use the [row MMIO PC patch and TCG register plugin](nikon-w8-source.md#nikon-w8-source)
after the #62 reason patch. The dependency is instrumentation only.
The unchanged direct inputs used the plugin from `e7c6602` (SHA-256
`9e9690b47812ab783bf33ff148854eb8c31ac03fd3639608c571888fffc1ba25`).
It exposes the `pool+70`/replenish branch checkpoints. C1.70 also had
the single W8 watch, C1.62 did not; neither W1 proof uses CPU-watch events.
Preserve the exact QEMU ELF and plugin digests alongside each private
capture. Do not mix a field run or another guest's row evidence.

```sh
"$py" scripts/check_nikon_w1_route.py "$trace170" "$reason170" --master "$master170" --require-pool-list
"$py" scripts/check_nikon_w1_route.py "$trace162" "$reason162" --master "$master162" --require-pool-list
"$py" -m unittest discover -s tests -p test_nikon_w1_route.py
```

The `--master` controls use original Thumb helpers in Unicorn only.
Supply two synthetic descriptors with distinct `+2C` values in a
four-entry pointer array. Swap only the fourth pointer: row 3 writes
its alternate value. Swap only the first instead: row 3 retains the
old value while the first row is separately eligible. This asserts the
pointer-index route, not a pool lifetime or a guest IDR outcome. The
analyzer also rejects a missing load, missing builder write or changed
pool return.

### Analyzer acceptance correction

Equal pointer and Y addresses are not proof of the same publication.
The old checker could report the preceding nonempty-list route after a
replenish when the new load and shadow store were absent. Pool calls and
returns are now joined on the caller's stack. The builder binds that
return to its pointer field, and a fresh load and shadow store are
required in the job/bank publication consumed at MMIO. The next builder
may interleave after the preceding pointer load or shadow store without
changing that earlier witness. A missing stage, an unpaired row
write or a return on another stack cannot supply it.

Both distinct original capture/control pairs still pass. The analyzer
rejects identical resolved paths and identical log digests, including a
renamed copy. The boundary deletions and valid interleavings are
synthetic analyzer tests, not new guest runs or a changed hardware claim.

**First missing transition:** what chooses the generations enqueued to
`pool+70` in each batch, and whether that source list and AVC input are
intended to share any lifetime rule. The observed list pop and older
AVC triple establish no physical release or hazard; Hardware NO-GO.

<details>
<summary>Evidence graph · W1 row route</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-w1-route",
  "label":"Job 9 W1 pointer rotation and an older AVC input",
  "anchor":"nikon-w1-route",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_w1_route.py","scripts/check_nikon_owner.py","scripts/check_nikon_fidelity.py"],
  "conditions":"Matched cold state direct, separate per-build control; original row helpers under isolated counterfactual pointers. Rechecked against distinct capture/control logs and publication-boundary controls.",
  "limits":"Not a physical lease or a claim that the two schedulers coordinate.",
  "nodes":[
    {"id":"claim.nikon-w1-pointer-rotation","label":"Same job 9 pointer-array index consumed a different descriptor and redirected W1 while AVC read the old pair.","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-w1-native-replenish","label":"A replenish call is necessary for the two measured W1 destination publications.","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"question.nikon-w1-pool-batch","label":"What selects the generation of each +70 entry, and do the IIP and AVC consumers share any lifetime rule?","hypothesis":"open","evidence":["unverified"]}
  ],
  "edges":[["claim.nikon-w1-pointer-rotation","depends_on","claim.nikon-owner-ack"],
           ["question.nikon-w1-pool-batch","depends_on","claim.nikon-w1-pointer-rotation"]]
}
```
</details>
