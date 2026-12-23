<a id="nikon-phase"></a>
# Which clock crosses the next RAW edge?

**C1.70 PASS; C1.62 verification PASS.** Newest-RAW recovery on
the bound control **supported**. Recovery on the unredirected path
**refuted**. Offline only; no physical timer or sensor claim.

## Prediction and controls

At 30000/1001 FHD, the [bound control](nikon-handoff.md) arrived
about 0.75 ms before the next RAW on C1.70 but 1.14 ms after it
on C1.62. Preselect **−2 ms and +2 ms**, opposite sides for both.
Change only the start deadline at AVC +440, not the next reload,
TG, stop timer, queue order, clocks per frame or address rules.
Run both the #101 color-only (no address changes) and bound controls.
Zero uses each original binary. All 12 cold guests produced 60 coded
frames and passed independent host and MOV-duration checks. Initial
arm and each subsequent deadline are checked against the TG registers,
including the 33,356,944 vs 33,370,000 ns periods. No constant is
added to all sync intervals. See [separate freshness gates](nikon-active-validator-order.md).

## Observations

RAW and developer begin at the same virtual timestamp; that is a
synchronous model event, not zero physical development cost. For each
sync take the last **IIP tick**, and only then the preceding RAW. Its
age is the pipeline opportunity, **not** necessarily the age at the
actual encoder input. Signed slack = next RAW minus sync. Current
requires the actual programmed read and valid W8/W1 generation;
newest additionally requires no later RAW by sync.

| Build / arm | First offset ms | Pipeline age ns | Slack ns | Current / also newest, of 60 |
|---|---:|---:|---:|---:|
| C1.70 bound | −2 | 30582824–30621992 | 2748008–2774120 | 60 / 60 |
| | 0 | 32608936–32621992 | 748008 | 60 / 60 |
| | +2 | 34608936–34621992 | −1251992 | 60 / 0 |
| C1.62 bound | −2 | 32501056–32514112 | 855888 | 60 / 60 |
| | 0 | 34501056–34514112 | −1144112 | 60 / 0 |
| | +2 | 36501056–36514112 | −3144112 | 60 / 0 |
| C1.70 color | −2 | 30745760–30758816 | 2598128–2624240 | 10 / 10 |
| | 0 | 32732704–32745760 | 624240 | 13 / 13 |
| | +2 | 34732704–34745760 | −1375760 | 11 / 0 |
| C1.62 color | −2 | 31905032–31944200 | 1425800–1451912 | 11 / 11 |
| | 0 | 33905032–33918088 | −548088 | 10 / 0 |
| | +2 | 35905032–35931144 | −2561144…−2548088 | 10 / 0 |

At zero offset the bound FE → IIP delay is **26,482,376 / 27,535,544**
ns. IIP → sync adds **6,126,560–6,139,616 / 6,965,512–6,978,568** ns.
Thus both intervals contribute to the build difference. In each build
all bound arms use exactly the same FE ordinals (146–205 / 151–210),
RAW hashes, programmed Y/C pairs, W1 timestamps, actual pixel hashes,
VCLs and complete MOV bytes. The earlier C1.62 arm does change
27 RAW timestamps and five original Y words; its FE → IIP delay reaches
27,548,600 ns. Original W8 differs at 8 / 9 positions under −2 / +2
on each build. The stronger prediction of a fully invariant upstream
trace is therefore false. A constant **policy** is not a constant trace.
The positive control still uses both address interventions and the
FE55 color hold; all-IDR software AVC is not a native codec.
The unchanged 8-bit original-destination experiment is a negative
control, not a way to acquire 60 fresh pictures.

## Reproduce

Use the [active mounts and calibration](nikon-active.md#reproduce-privately),
same original masters at 0x10020000 and cold schedule preroll_early.
Pass LAB_ACTIVE=color or handoff **at build and run**. Relink with
scripts/relink_nikon_phase.py, then set LAB_EARLY=1 for −2 ms or
leave it **unset** for +2 ms. Use the #101 binary for 0. Two builds of
each new ELF agreed (SHA-256 in the relinker). In each case run
scripts/run_nikon_active.py with the original 48 s end. Verify privately:

```sh
"$py" scripts/check_nikon_phase.py "$guest" --mode "$mode" --phase-ms "$ms" \
  --model "$qemu" --iip "$iip" --tape "$tape"
"$py" -m unittest discover -s tests -p test_nikon_phase.py
```

A missing phase marker, opposite sign, a second skew on reload, and
an off-cadence sync fail. An older actual read never inherits pipeline
freshness. Next: isolate which release and publication events change
with phase even though the delivered bound movie does not.

<details>
<summary>Evidence graph · Independent first-arm AVC phase and the next RAW boundary</summary>

<!-- research-graph -->
```json
{
  "id": "exp.nikon-phase",
  "label": "Independent first-arm AVC phase and the next RAW boundary",
  "anchor": "nikon-phase",
  "runs": {"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts": ["scripts/relink_nikon_phase.py","scripts/check_nikon_phase.py","scripts/check_nikon_live.py","scripts/check_nikon_active.py","scripts/check_nikon_handoff.py","scripts/run_nikon_active.py"],
  "conditions": "Two 60-picture FHD30 arms, initial AVC timer -2, 0, +2 ms on each build; never change reload or selection policy.",
  "limits": "Diagnostic clock and all-IDR writer source. Bound still repairs addresses. No hardware deadline inference.",
  "nodes": [
    {"id":"claim.nikon-phase-bound","label":"A single 2 ms advance restores newest RAW on both bound controls without changing source order or the MOV.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-phase-color","label":"A clock advance alone recovers consecutive current inputs in the color-only arm.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-phase-irq","label":"Which upstream release or publication events respond to an independently shifted first AVC timer?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["claim.nikon-phase-bound","depends_on","claim.nikon-active-validator-age"],
    ["claim.nikon-phase-bound","depends_on","claim.nikon-handoff-programmed"],
    ["claim.nikon-phase-color","depends_on","claim.nikon-active-color"],
    ["question.nikon-phase-irq","depends_on","claim.nikon-phase-bound"]
  ]
}
```
</details>
