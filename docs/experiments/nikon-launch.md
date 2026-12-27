<a id="nikon-launch"></a>
# Stage 40 · When does a selected mode become a producer?

**Recheck PASS on both builds. A running mode 10 with inherited log
in 162R: refuted.** It gets farther than a request: the frame pool
reads 10 before STOP. But no node-1 preparation or refresh follows for
that mode. The same addresses next produce a mode-29 refresh. Separate
X and W records show the log word on the unconsumed mode-10 F1 itself.
A prepared frame is not an applied transform.

Prediction: if the new graph starts, its own F1 must reach node 1,
the job selector and a fresh 0→1 registration before retirement.
Test both successful paths against the interrupted case. These are
rechecks of separate original FHD30 guests at base revision 30b3adc,
not cold repeats, replacements of missing evidence or hardware results.

<a id="launch-selector"></a>
## Two real inputs to 10

**Static / isolated emulated.** Original EG1850 Thumb, base 10020000h.
Runtime PC / file offset; subtract the base for other ROM PCs, not RAM.

| Site | C1.70 | C1.62 |
|---|---|---|
| Selector | 10315A2C / 2F5A2C | 103150B8 / 2F50B8 |
| Copy wrapper | 1030676E / 2E676E | 10305F36 / 2E5F36 |
| Store R8 to frame+D | 10321700 / 301700 | 10320D8C / 300D8C |
| Store R6 to frame+144 | 103217EE / 3017EE | 10320E7A / 300E7A |
| Pool readback | 10266D00 / 246D00 | 10266BC4 / 246BC4 |

Use each V32 first unequal pair, selector arguments, dispatcher copy
and empty stack, no stubs. Family 1. Mutate only copies. With +AC=5
the selector reads the **byte** +46E first (1031589C / 10314F28).
Word 00010001h still gives 21, as does 00010000h. With both override
bytes zero, low byte 1 gives 10 (phases 0 and 3), zero gives 11
(phase 3). No phase read. With +AC=1, D+12/+14/+148 are read, no
depth or tone read: words 1 and 10000h both give 10 in phase 3;
the latter gives 29 in phase 0. Selection does not set the color.

**Emulated observations.** In [170V32](nikon-routes.md#routes-components)
the phase-0 candidate C3C63080 is already STANDARD (50B–D = 8C 88 84,
46C word 1), still +AC=5. Selector return 10, manager R0=1. The
8000h post carries old 21; take sees [state,mode,command,old] =
[4,10,2,21]. The copy at 1032205C saves the request into C3C57040
(history). The 1032257C copy takes history to C3C5A040 in phase 1.
The wrapper copies 2F90h bytes with destination linkage preserved,
not an assertion that every byte stays unchanged thereafter. Factory
frame C2D1B500 and the pool precede the next phase-1 candidate with
+AC=1. **F1 refresh still reads 5**, F2 reads 1 after publication
without a second setup. A later CFG cannot explain F1 by proximity.

162V32 is not an identical sequence. +AC=1 already, same STANDARD
difference. First command 29 accepted; same request address C3C5D040
reappears for a second, phase-1 command 10. Pool 29 but no 29 refresh
between release and 10. Second manager return 1, [4,10,0,0].
Instruction coverage ends at 37.8 s: the second history copy is
**BLOCKED**. F1 and F2 both read 1. No transfer from 170V32 is assumed.

<a id="launch-running"></a>
## Which F1 runs?

**Emulated.** Times in guest seconds. Pair R4 frame / R5 work at
node-1 preparation with refresh frame and R0 work, then the same
frame and work at setup, job-9 arguments, second builder and initial
publication. Require registration 0/0/1, not a familiar job address.

| Guest | Pool mode 10 | Node 1 prep | Refresh | Job 9 publish | First FHD W8 store on return |
|---|---:|---:|---:|---:|---|
| 170V32 | 37.695524144 | 37.736610704 | 37.757023368 | 37.829297000 | not retained |
| 162V32 | 39.686393752 | 39.728996984 | 39.750258384 | 39.822868256 | not retained |
| 170C (stage 36) | 39.694607832 | 39.738010976 | 39.760613888 | 39.864697240 | Off FE130, 39.928649000 |
| 162C (stage 34) | 39.687082144 | 39.729213088 | 39.751233328 | 39.889878160 | Off FE128, 39.987407000 |

The two V32 Off uploads finish at 37.826485936 / 39.818642632,
before their builders. Their compact logs do not prove the individual
W8 stores. In C the first returning RAW FE129 / FE127 has **no**
store; the next writes both rings. For full color and packet ownership
see [the original audit](nikon-reroute.md#reroute-color).

**Refinement of that audit.** In 170C, after the accepted same-number
rebuild, the factory actually prepares another **21 F1** at 37.687720464
(C2D12E80, CFG C3C5A040, 5/10000h) but it never refreshes. The
phase-1 command 10 replaces that candidate before the next running
registration. Request C3C5D040 → history → C3C63080, factory C2D10440.
There are **two** F1 STANDARD conversions on C3C63570, not just
the last one paired by the earlier checker: 39.725603512–39.738010976
and 39.738010984–39.755399856. These are TP bounds, not timestamps.
In 162C, after a real 29 registration and releases of 6 and 8,
F1 C2D06400 has two such calls on C3C5A530 at 39.719696408–39.729213088
and 39.729213096–39.746665712. That earlier observer has no passive
manager/copy records; these steps are **BLOCKED** there.

<a id="launch-interrupt"></a>
## 162R · inherited candidate, interrupted launch

**Emulated, stage 37 full record 7c74a70e7a0a only.** Recheck
[pair 17](nikon-decision-compare.md#decision-compare-record) including
the isolated comparator and effective selector. The partial transfer and
reverse copy leave C3C5D040 with +AC=1, word 10000h and log components.
Selector 10 again at 103214D2, 103215A6 returns 1. Not a cancelled post:

1. 8000h is consumed with [4,10,2,21]. Release of old 9 at
   37.348172752, channel end 37.385265264. At 103CE27C, 10000h
   sees [4,10,0,0], 2000h sees [1,10,0,0]. This PC samples **after**
   service of those bits. The two trailing refreshes are 21, not 10.
2. C3C5D040 → C3C57040 at 103216E8, then C3C57040 → C3C5A040
   at 10321C08. Factory at 10320E7E, R4=C2D22300, R6=C3C5A040,
   R8=10, between 37.678326288 and 37.683588416. Pool reads actual
   frame+D=10 at 37.687877728. Two 2016×1130 constructors, **not**
   pixel writes. One 1000h observation, [1,10,0,0], phase 3.
3. [Worker failure and internal STOP](nikon-display-frames.md#display-log):
   owner 4 at 37.692122048, key [2,5] at 37.692150416, phase handler
   37.692567488, STOP 37.692604248, just **4.726520 ms** after pool.
   No mode-10 job selection, CPU0 profile conversion for this preparation,
   refresh, new registration or channel run before STOP. The old channel
   was already drained. No intervening selection of 29 caused the loss.
4. Only **after** STOP does 2000h see [5,10,0,0] in phase 6.
   The 1031E4E8 selector call and 1031E4EE store explain D+3=29
   observed at 10318BC2 from LR 1031E535 while manager mode still
   reads 10. First new refresh at 37.918559952 is 29, not 10.

**Independent stage-35 controls**, X (24e5bd717e0d) and W
(37b2c9078cc1). In each, CG35 at 10320E7E reads the actual frame
number, mode, CFG pointer and words. Same frame C2D22300 and same
CFG C3C5A040, three generations: 21 F170 (5/10000h), **10 F1
(1/10000h)** at 37.678326288–37.683588416, 29 F1 (1/1) after STOP.
No 10 refresh in either. This supplies direct word readback in X/W,
not a new probe in R or its light repeat. The first applied color of
a running producer on this interrupted path remains unverified. Next
discriminator: can a native request reach node 1 with the inherited
word **before** an internal stop, and what does that conversion use?

## Reproduce

Use the [host storage guard](../research-storage.md), pinned environment,
original master and private stage directories (parent directory W).
Read-only checks, 1 GiB disk reservation; no guest, no restored rows.
The checker verifies whole-log seals, embedded fixtures and event/CPU
ledgers separately. X and W are not substitutes for R.

~~~sh
.venv/bin/python -B scripts/check_nikon_launch.py C1.70 "$M170" "$W"
.venv/bin/python -B scripts/check_nikon_launch.py C1.62 "$M162" "$W"
.venv/bin/python -B -m unittest discover -s tests -p test_nikon_launch.py
~~~

<details>
<summary>Evidence graph · launch versus preparation</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-launch",
  "label":"Does a selected mode 10 reach node 1 and a new registration before STOP?",
  "anchor":"nikon-launch",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_launch.py","scripts/check_nikon_reroute.py","scripts/check_nikon_routes.py","scripts/check_nikon_decision_graph.py","scripts/trace_nikon_decision.py","scripts/check_nikon_job_route.py","scripts/check_nikon_stream_cfg.py","scripts/check_nikon_producer.py","scripts/check_nikon_display_frames.py"],
  "conditions":"Original stage 39 V32, stage 36 170C and stage 34 162C. C1.62 full stage 37 R and separate stage 35 X/W. Isolated selector on copies.",
  "limits":"No V32 store witnesses, no late second V32 copy on C1.62 and no 162C manager instruction trace. X/W frame words are not R readbacks. Hardware untested.",
  "nodes":[
    {"id":"object.nikon-launch-frame","label":"Factory frame+D mode store","anchor":"launch-selector","space":"runtime-code","addresses":{"C1.70":"0x10321700","C1.62":"0x10320D8C"}},
    {"id":"claim.nikon-launch-lane","label":"170V32 launches mode 10 with lane 5 on F1 and lane 1 on F2, with Off upload.","builds":["C1.70"],"anchor":"launch-selector","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-launch-start","label":"In both C controls node-1 work matches the published mode-10 frame and the first returning RAW lacks a W8 store.","anchor":"launch-running","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-launch-interrupt","label":"The mode-10 pool readback in full 162R results in a running job 9 before STOP.","builds":["C1.62"],"anchor":"launch-interrupt","hypothesis":"refuted","evidence":["static","emulated"]},
    {"id":"claim.nikon-launch-word","label":"X and W directly read a prepared mode-10 F1 with lane 1 and word 10000h without a matching refresh.","builds":["C1.62"],"anchor":"launch-interrupt","hypothesis":"supported","evidence":["emulated"]}
  ],
  "edges":[
    ["exp.nikon-launch","depends_on","exp.nikon-reroute"],
    ["exp.nikon-launch","depends_on","exp.nikon-routes"],
    ["exp.nikon-launch","depends_on","exp.nikon-decision-compare"],
    ["exp.nikon-launch","depends_on","exp.nikon-stream-cfg"],
    ["exp.nikon-launch","depends_on","exp.nikon-start-inheritance"],
    ["claim.nikon-launch-lane","depends_on","object.nikon-launch-frame"],
    ["claim.nikon-launch-start","depends_on","object.nikon-launch-frame"],
    ["claim.nikon-launch-interrupt","depends_on","object.nikon-launch-frame"],
    ["claim.nikon-launch-word","depends_on","object.nikon-launch-frame"]
  ]
}
```

</details>
