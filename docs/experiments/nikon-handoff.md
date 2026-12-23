<a id="nikon-handoff"></a>
# Use the actual programmed AVC pair without an encoder address override

**C1.70 and C1.62, 300/300 each: PASS** for the measured two-boundary
stream and original programmed read. **Unmodified handoff: not shown.**
The [active route](nikon-active.md) changes two selectors. Can the
address override at sync be removed without reinstating a separate
developer, pixel copy or playback queue?

## Controlled change

Start with the exact same cold-boot controls, retained FE55 color,
stream development, W8 resolution, synthetic input and timers. Compile
the latest-address override **out** of the diagnostic AVC. In the model
only, before IIP runs, bind its W1 destination to the currently live
programmed pair for the upcoming sync. Require the active timer,
the observed frame index, the matching slot and plane separation.
The guest's original IIP row and AVC table are not rewritten.
There is no second store to fix up a stale frame after development.

Join each bind to its original RS row, after both bank plane programs
and the preceding sync, before the next sync, and at that same
generation's actual W1 write. Verify every plane read, complete buffer
and publication as in the active card. Reject missing, duplicate,
reordered, late, wrong-address or other-generation witnesses. Use
color only and W8 only as negative controls; neither delivered a
continuous current stream. The programmed table is the control for
**where** the model must read; it is not evidence that Nikon intended
the corresponding IIP destination change.

## Results

A C1.70 60-picture pilot used FE146–205 (12 W8 and 45 W1 changes);
60/60 distinct, byte-exact inputs and VCLs against the read-override arm.
The matching C1.62 verification used FE151–210, 17 W8 and 43 W1
changes, also 60/60 with the same comparison. The strict one-period
age test fails on every C1.62 sample including the short run.
Both long runs also match their corresponding 8-bit route **per sample**
on RAW, selected W8 address, complete encoder input and VCL SHA-256.
The MOVs as files differ; do not infer container identity. All 300
pictures per file are coded and decode exactly, including the first
picture hidden by the edit. Only 299 are presented with edits. Host
paused/exit, guest FAT, coded PCM and two-boundary continuity PASS.

| Build | FE | W8 changed | W1 changed before IIP | Neither changed | Read overrides |
|---|---|---:|---:|---:|---:|
| C1.70 | 146–445 | 93 | 215 | 52 | 0 |
| C1.62 | 151–450 | 130 | 203 | 53 | 0 |

Counts of changes overlap. "Neither" describes individual address
comparisons within the modified run, not a second untouched experiment.
As before, ten active FEs at startup are not selected, 9 / 8 selected
FEs are in drain. The fixed age limit, recorded RAW period and newest
RAW at sync [checks](nikon-active-validator-order.md) agree: PASS on
C1.70 and **FAIL** on all 300 C1.62 samples (one newer FE at sync).

### Does the ring just have a single lag?

Test every nonnegative lag 0–7 in the eight-row cycle on the **same**
293 targets, ordinals 8–300. Compare the observed original Y of row
i−lag with the programmed Y of target i; also require the original
source to be in its own current W8 pair. An address match is only a
necessary condition, never a successful pixel replay. No phase is
chosen for the actual pipeline.

| Build | Lag 0 Y / also W8 | Lag 3 Y / also W8 | Each other lag |
|---|---:|---:|---:|
| C1.70 | 83 / 51 | 167 / 108 | 0 |
| C1.62 | 95 / 52 | 190 / 105 | 0 |

A fixed lag cannot explain these rows. This does not identify a
firmware fault or exclude a different counter, descriptor lifetime or
buffer-owner model. Next: trace why the original producer and consumer
choose those specific slots, without redirecting either.

## Reproduce privately

Use the [active mounts and schedule](nikon-active.md#reproduce-privately),
same verified masters (load base 0x10020000), pins and checks. No new
firmware addresses, hardware access or change to the original modules.
Replace the relinker with `scripts/relink_nikon_handoff.py`, use
`LAB_ACTIVE=handoff`, and run `scripts/check_nikon_handoff.py` with
the same arguments as the active checker **except** --mode.
Compare equal build and length by joining the JSON frames in sample
order on raw, w8, diagnostic_sha256 and vcl_sha256. Check lengths first.
ELF: `e3f202ba521b3b31c48f3464fb428534508989b1c9b763eff40ec20164ed9629`.

<details>
<summary>Evidence graph · Bind IIP output before the programmed AVC read</summary>

<!-- research-graph -->
```json
{
  "id": "exp.nikon-handoff",
  "label": "Bind IIP output before the programmed AVC read",
  "anchor": "nikon-handoff",
  "runs": {"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts": ["scripts/check_nikon_handoff.py","scripts/relink_nikon_handoff.py","scripts/check_nikon_active.py","scripts/relink_nikon_active.py","scripts/run_nikon_active.py"],
  "conditions": "Active 8-bit, FE55 color hold, W8 selection and W1 destination binding; no AVC read override.",
  "limits": "Programmed reads do not imply unmodified writes. Synthetic scene, software AVC and modeled IIP timing. Not stock N-Log admission.",
  "nodes": [
    {"id":"claim.nikon-handoff-programmed","label":"Binding W1 at IIP before sync permits unmodified programmed address reads for all 300 unique samples, reproducing the earlier route VCLs.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-handoff-lag","label":"A single fixed delay of zero to seven observed rows aligns all original W1 addresses to the programmed targets on their common support.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-handoff-owner","label":"What determines the inconsistent one- and two-sided address choices before execution, and can their real ownership be modeled without either intervention?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["claim.nikon-handoff-programmed","depends_on","claim.nikon-active-route"],
    ["claim.nikon-handoff-programmed","supports","question.nikon-active-pair"],
    ["claim.nikon-handoff-lag","depends_on","claim.nikon-handoff-programmed"],
    ["question.nikon-handoff-owner","depends_on","claim.nikon-handoff-lag"]
  ]
}
```
</details>
