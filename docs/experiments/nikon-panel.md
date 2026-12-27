<a id="nikon-panel"></a>
# Which display signal can change the second predicate?

27 December 2026 · offline Nikon Z6 II · baseline 7a864c5. **Two distinct
visible N-Log images in one closed guest MOV: FAIL in the tested schedules.**
One verified source on C1.62. No N-Log recording on C1.70. This is not a
claim about what the physical camera can or cannot do.

**Question.** Could a normal change of monitor state avoid the
[late withdrawal](nikon-display.md#display-gate) while the log producer
is still registered? Predictions before the boots:

| Input or decision | Prediction | Result |
|---|---|---|
| Change 6.5 only at fixed 6.2 | No change of DisSvC state | PASS, isolated |
| One new 6.2 level, then agreement | Keep previous byte; cancel mismatch | PASS, isolated |
| Two consecutive new levels | Update before notification; getter changes without waiting for GUI | PASS up to queue submission boundary, isolated |
| High through HPD loss | Request 4 loses its first reason for 2, not the second. Unchanged output reaches late zero | PASS on the observed calls |
| Real output change, saved flag clear, second status 2, fresh 3300 low | Earlier mask 3 or 6, **not** protection by skipping the late test | PASS conditional logic; real changed call BLOCKED |
| Fixed/automatic, signal before/after START | Needs a controllable ordinary input | BLOCKED, no such tilt input on this pin of the pinned board |

<a id="panel-input"></a>
## Descriptor, polarity and lifetime

**Static + emulated.** Original EG1850 master, load base 10020000h;
runtime Thumb sites below (subtract base for file offsets). Master hashes
in the graph. CPU RAM addresses are not master offsets.

| Witness | C1.70 | C1.62 |
|---|---|---|
| 10200EAC result / bind / lookup | 120763E0 / 1036AC14 / 1036AC1A | 1205DA50 / 1036A418 / 1036A41E |
| CRT source / descriptor in ROM | 123A1C14 / 123A5578 | 123891D4 / 1238CB38 |
| Registration loop / register / resolve | 1038809C / 103A286E / 103A2884 | 10387388 / 103A1B42 / 103A1B58 |
| Registry / DisSvC init | C18AEDC8 / 1047372A | C18AC348 / 10472856 |
| GPIO read / polarity | 1038817E / 10473768 | 1038746A / 10472894 |
| Seed store / mismatch commit / notify | 104736CE / 104736F8 / 10473702 | 104727FA / 10472824 / 1047282E |
| Subscriber / queue boundary | 1044CABE / 10448FC0 | 1044BBFE / 10448100 |
| Decoder / matrix / consumer | 10447AEE / 107A6C5C / 1044CDD8 | 10446C2E / 107A40DC / 1044BF18 |
| Byte getter / mapped getter / table | 10473758 / 1057E690 / 108B099C | 10472884 / 10578EB0 / 108ADE1C |
| Test for 3 / second predicate | 1063ADAA / 1063477C | 1063F2D2 / 10638D0C |

CRT copy 10034000 starts at C1800000. From C180249C, 232 rows of
38h bytes, indexed by **row ID**, not by a guessed pin formula. Lookup
of logical 5Fh through C1800008 gives 5Fh. Its unique descriptor
C1803964 gives shift 2, data 04282018 and direction 04282118. ID 62h
shares the port but uses shift 5. The reader loads the word, shifts
and masks 1. No inversion. The [external pin names](../nikon/native-comparison.md#panel-sources)
are hypotheses about the physical parts.

DisSvC at C1808910: byte saved, byte mismatch count, halfword index,
listener at +4, descriptor at +8. Seed immediately; on later wakes
compare a **new sample with the saved byte**. At the second consecutive
mismatch reset the count, store the new byte and only then test the
listener. Equality clears the count. The getter reads that byte directly,
not the pin, the queued payload, an LCD acknowledgment or the GUI.
Original table [0,1,3]. Isolated input word, saved, count, event and getter:

```text
24h → 2 0 - 3     04h → 2 0 - 3    (bit 5 only)
00h → 2 1 - 3     04h → 2 0 - 3    (cancelled)
00h → 2 1 - 3     00h → 1 0 1 1
04h → 1 1 - 1     04h → 2 0 2 3
```

The subscriber builds 42060016 at packet+10h and value at +14h,
C1D0E1D0 / C1D0B750. **Separate** decode of the packet gives family 1,
column 15 (decimal); all five state rows select the same consumer.
It can forward 42060200 with the low payload byte through the optional
callback at [C1808554+34h]+1CCCh. We stop before invoking that callback.
No accepted event, callback completion or GUI change is inferred from
packet construction. No changed-state notification was observed in the
direct record guest. The light probe samples RAM, not every wake.

**Input boundary.** At the experiment pin
`663416a2eebf9ea67c6e4fd3bfe5e05606525975`, qemu/expeed6_gpio.c
combines direction-gated output and input, default high. The input
overrides at 14h and 28h do not select 18h bit 2; LLI's 18h signal
is bit 3. ExMCU DISP is a key, not this switch. No existing scenario
control drives this bit. No GPIO write, invented eye event, board
extension, transfer from Z7 II or delay sweep. Monitor priority and
eye-only tests would not isolate this input.

<a id="panel-switch"></a>
## Why neither observed request changed output

**Static + emulated.** Do not equate logical output 2 with an LCD, EVF,
GUI completion, video mode 21 or the lane itself.

| Witness | C1.70 | C1.62 |
|---|---|---|
| Output base / distinct status | C181B47C / C181C9C4 | C181B21C / C181C764 |
| Resolve old / first predicate | 10634754 / 106347AE | 10638CE4 / 10638D3E |
| Connected 168C / 126D results | 106347E6 / 106347F2 | 10638D76 / 10638D82 |
| Candidate / bounded +4 setter | 10634FAA / 10634FA0 | 10639530 / 10639526 |
| Second call / compare | 106348F2 / 10634902 | 10638E82 / 10638E92 |
| Previous +1C / +1 test / status test | 10634B9A / 10634E98 / 10635176 | 1063912A / 10639418 / 106396FA |
| Own property BL / synchronous BL | 10542A64 / 10542A7C | 1053EEEC / 1053EF04 |
| Late property BL / normal disable BL | 10543D9E / 10543E5E | 10540226 / 105402E6 |

1. Read the **old logical output** into R8: nonzero +20h wins as 2,
   then +24h as 1, then config 124h equal to 3 as 0, otherwise +4.
   This is not the outer caller's earlier **word +1Ch**.
2. First predicate can short-circuit on earlier mode tests, +18h,
   connected 126A/126B (low bytes 1/0), or three nonzero alternatives
   (any of the three suffices). The connected request 3 in the direct
   probe reached the 3300, 168C=1, low8(126D)=0 arm. Other exits include
   config 124h=2 and a further mode test. Failing those, 4 exits false;
   3 can also test the **previous** +4 through the same guard. Do not
   infer the specific arm solely from a true first result.
3. Save first truth in R7 and +20h. Request 3 supplies 0. For 4,
   config 124h=3 gives 0; otherwise read low8(property 0100h).
   Only 0..4 are stored. On 170B and 162R the latter route had
   config 0 and value 0. The setter precedes the second test.
4. Second predicate samples +4 **before** calling the getter. True iff
   +4 in {0,3,4} **and** mapped getter 3. Across +4=0..4 we obtained
   10011 with a saved 2, 00000 with a saved 1. These are isolated
   branch windows, excluding an intervening side-effect call whose
   return is not used by the membership test. Either predicate forces
   R5=2. The two measured tuples (request, first, second, underlying
   candidate, old, selected) were (3,1,1,0,2,2) and (4,0,1,0,2,2).
   A +4-only difference counts as a change only for request 0.
5. **Initially low versus newly low, PASS on isolated copies.** A separate
   low seed (20h) immediately gives saved 1, getter 1, without a post.
   At 106348F6 / 10638E86 hold the measured first predicates, old 2
   and underlying candidate 0 fixed. Execute through the original compare
   to 10634914 / 10638EA4. For request 3 the result (selected, changed)
   remains (2,0). For request 4 it becomes **(0,1)** both on initial
   low and after two consecutive lows. One low after a high seed still
   yields (2,0). Thus this comparison needs the saved state, not a new
   transition event. Whether the other inputs coexist in a complete
   guest with a differently seeded panel remains BLOCKED.
6. The status has other producers. Dispatch 104ACCCC / 10637614 indexes
   event minus 04100001: suffixes 0B/0D/0E write 1/2/3; 0F payload
   3/2 gives 4/0. A **separate** 04100012 callback calls the setter
   at 10636106 / 1063A62E with 4. Do not count the 04100011 completion
   as that write. Direct C1.70 observed 0B→1, then five 0D→2 stores
   at 104ACD7C. The service had seeded before the first. Both light
   guests sampled status 2, +4=0, +1=0, +1C=1 around admission and
   withdrawal. No evidence that writing +4 writes status. Sparse samples
   do not exclude an intervening change inside unexecuted preparation.

<a id="panel-early"></a>
## Does skipping the final call save the lane?

**Not by itself.** The ten original request-3/4 calls in stage 37
(170A/B/F, 162A/B/R) show +1C=1 and 2→2. No synchronous call there.
For a real switch, the +1==1 test is **captured before** preparation;
the timer path can later set +1=1 (10634E18 / 10639396) and its callback
2 (10634D9E / 1063931C). The first status test can skip preparation.
The **second** test at 10542A52 / 1053EEDA matters for sending. It
admits values outside {0,3,4}. Status 0..4 gave 01100 on each build.

**Isolated original caller, not a live transition.** Start at 10542A50 /
1053EED8 with the saved flag and word from their actual getters, caller
option 1. Execute the real status and typed 3300 reads using local RAM.
24 combinations per build: (flag,status) = (0,2),(1,2),(2,2),(0,0),
(0,3),(0,4); old word 1/4; live high/low. Eight reach the sender,
sixteen skip. With an admitted send:

| Old +1C | Fresh 3300 | Arguments | Packet | Isolated template from 5 |
|---|---|---|---|---|
| 1 | 1 | 1,0,0 | 1 | 4 |
| 1 | 0 | 1,1,0 | **3** | **4→0** |
| 4 | 1 | 0,0,1 | 4 | 5 |
| 4 | 0 | 0,1,1 | **6** | **1→1** |
| Normal late control | low | 0,1,0 | **2** | **1** |

Sender 1063630E / 1063A836 builds the mask before the wait. Static route:
103F371C / 103F4E40 → CPU1 103F04D2 / 103F1BF6 → 10325036 /
103246C2 → CPU0 1031FC2A / 1031F2B6 loads the word at +8 and calls
10356350 / 10355414 with direction zero. Consumer bit tests applied
to copies: command bits 1,2,4 clear template bits 1,4,2 respectively.
The two store windows omit the 40000114 helper; they do not simulate
inter-CPU transport, return, completion or a subsequent selector.
The [actual packet and readback](nikon-display.md#display-active)
are for the **normal late 2** only. Stable low plus the sampled gates
therefore predicts loss on either route, not a proof of universal loss.

Further recheck after synchronous send: 10542A82 / 1053EF0A, then
possible postwork 10542AA4 / 1053EF2C. On C1.70, 10623508 compares
desired with active classes 1/4. The off arm at 106234FA sends
(class1,0,class4), **not** a lane-04 withdrawal. The on arm rechecks
classes via 1062348E → 1062345C. A nonzero class here can reach
10623458 → 1062338E; false on 1062330E gives another (0,1,0) at
10623440 / 106238F0. With stable class reads a desired-on mismatch
started with neither class active, so re-entry through that arm needs
a changed read. In the wire records this distinct LR appears at startup,
not again after the falling-edge late call. A repost, early return,
changed output, lack of an observed BL and a verified KEEP are not equivalent.

<a id="panel-record"></a>
## Same recording, separate gates

**Emulated.** HDMI request 10 bits, N-Log requested, FHD 1920×1080
30000/1001, guest H.264 High 8-bit 4:2:0 when present. [Original
dispatch](nikon-display-dispatch.md#display-b) explains the Off control:
2D reached the controller in REC but row +108 vetoes 5/6/7. In B, 54/56
retries (170/162) precede row 0 and the fall only **after STOP**.
A has no such fall. B reuses a slot with distinct init/publication.
For the tested log admission the fall must already have happened:
with high 3300 the held control denies both keys. A deferral **of that
fall** through START cannot explain the log recording. It is the display
work, not the low property, that is deferred in 162R.

* **170C:** 3300 low 36.083583040, fallback +D4 4→6 and rebuild 21,
  1688 clear 36.089657344 and job-9 release 36.090362120 **before**
  first key 36.091891264. Condition positive with 1688=0, intent
  36.099641472, upper Off commit 39.602476536, START 39.828068176.
  The second press did not produce another admission check. The
  [rate fallback](nikon-decision-graph.md#decision-rate) precedes
  withdrawal: fixing a late display call alone cannot save this instance.
* **162R:** first check high, denied; second low with 1688=1, accepted.
  HPD drop at 36, keys at 36.086/36.350 **both before** START
  36.675315032. Event 9 clears 1688 but restores the applied log state;
  +D4 is carried into history. The [busy worker](nikon-display-dispatch.md#display-worker)
  processes event 6 in the 2186h turn, D7 zero. Dispatch 37.310929104,
  phase 3, 21, original registration. Switch returns zero; final zero
  at 10540226, not the rate read or a synchronous send. CPU1 C23E0F5C,
  CPU0 C23D756C, C23B6214 5→1, no later enable. Next copy puts 1 in
  CFG+AC. Recheck 17 selects 10 despite restored log; release
  37.348172752. [Registration and command](nikon-display.md#display-active).

| Same-boot criterion | C1.70 170C | C1.62 display-37 162R |
|---|---|---|
| Two post-START applied log sources delivered | FAIL: Off restart, 243 Off jobs | FAIL: more RAWs, only FE155 delivered |
| Original job 9 / packet 3 and 18 | FAIL: retired before START, PX0/15 now Off FE139/154 | FAIL: PX0 FE155, no W1 for 18 |
| Refill and second log group | BLOCKED as log; Off loads are not evidence | FAIL: 19 only; ring 16, no stage |
| Closed file / two visible log sources | BLOCKED at 48 s / FAIL, 0 verified | PASS closure / FAIL pair, 1 verified |
| Exit / continuous fresh log | PASS paused 0/0 / FAIL | PASS paused 0/0 / FAIL from shown sample 3 (coded numbering) |

[Rechecked historical evidence](nikon-display-frames.md#display-log):
RGB tables against ROM, matrix/gain/tone fingerprints log `0ecc52bbef9a`
vs Off `f7ea89cd595a`, FE greens 4103 vs 4102. Modeled exposure 1/1
on C1.62, 2.095/16.765 on C1.70; not a universal exposure scale.
FE155 (develop 158) through both W8 rings, 3,390 row stores and 75,090
IIP reads → W1 → PX0, RAW/W1 ages 33.437/7.232 ms, newest RAW 156.
Row 1 got the address for packet 18 but the last matched turn wrote
row 3. FE165 before halt does not supply that W1. PX15 at 37.552131
reads two zero planes, no age. Separately 20/21 miss, fallback
19/19/19, state 7 before PX15 bypasses staging. 206 callback VCLs
do not mean 206 published samples. Worker error precedes owner 4 and
internal [2,5], STOP 37.692604248, close 37.795125648. Not a manual
STOP; no assertion that a single message sufficed.

Both FATs, writer, VCL, tables and independent decode before and after
the edit: 15 coded, hidden first IDR, 14 shown skips referencing one
image (13 repeats after first visible), 24,024 stereo PCM frames at
48 kHz, 0.5005 s equal to coded video. Off H on each build: 30/29,
FE228 then FE251, 27 repeats, 48,048 PCM frames. In 170H FE251 precedes
pop 21; in 162H it follows. [Control details and A/B media failures](nikon-display-frames.md#display-manual).
Neither pair proves continuity. No duration extension. Original decisions,
packet worker, guest writer and filesystem; synthetic scene, modeled
image processing, AVC and storage. Hardware NO-GO.

<a id="panel-replay"></a>
## Reproduction and observer effect

Use the [storage contract](../research-storage.md) on the host for every
job, stage `display38`. Fresh scratch and verifier, no edits to historical
runs. Rerun the stage-37 display, dispatch and frames recipes including
their controls; 53 temporary paths from 39 compressed streams, 18 reports
byte-identical. Two additional 170C decision reports identical. The
15-report join below checks identities and negative assertions, **not**
a substitute for rebuilding the reports or a new RAW measurement.

```sh
python3 scripts/trace_nikon_panel.py C1.70 "$master170"
python3 scripts/trace_nikon_panel.py C1.62 "$master162"
python3 scripts/check_nikon_panel_evidence.py "$gold37" --replay "$fresh37"
python3 scripts/check_nikon_panel.py "$stage" "$clock170" "$wire162"
```

Minimal capture: replace only the launcher of the [170C](nikon-decision-graph.md#decision-rate)
or [162R](nikon-display-dispatch.md) recipe with `run_nikon_panel_light.py`.
Original clock ELF `a49440c55774c1266dc4b127319f50666c2fefb6db111f1abf89282f43ef4449`
or wire ELF `644328271cda0595b41c49b17335784e75b1dc4f4323935fcec38393d781dd54`,
cfg/same_pair or wire/single_162, respectively; drop, nlog, REC, depth
10, original EDID/VIC 34 and bars, due 37600, stop observation at 48 s.
Owner, lane, bytes and QMP barrier enabled, no full input, W1, register
or row dumps. Store the five compact witnesses checked by `identity`:
fixture, stream, panel changes and anchors at DDC byte offsets, count
and SHA-256 of ordered common log families, selected DC36 sites and
35–40.5 s TP/PX lines prefixed by line index. Seals identify the original
observations only; verify guest files against their recorded hashes before
discarding any new scratch. Use the existing sparse media and isolated
networkless container. No new firmware, model, hooks in guest code or codec.

* **170C1 negative control:** `run_nikon_panel.py` adds GDB stops. 496
  record samples returned 1 with shift 2 and port address, seed 2, no
  commit. Request 4 took the second guard alone. **Neutrality FAIL**:
  1,083,000 vs 1,081,432 common records, first DDC difference at zero-based
  row 36. After the fall the first key preceded release, then 1688 cleared.
  Do not import its ordering or times into 170C. The input dumps were also
  reduced vs historical, not vs 170C2. The failed control is retained.
* **170C2 / 162R light:** no added stops. 44 / 46 RAM records, including
  service binding, current byte and output fields. 1,081,432 / 931,883
  ordered common records, 2,790 / 4,832 targeted lines and guest ledgers
  match each original. The 162R MOV also matches `dc6b3cdc4b3e`; original
  log `7c74a70e7a0a`, not the earlier decision run. Both QEMU exits 0/0,
  both paused barriers on each boot. Equality in the measured scope does
  not supply missing plane histories to a light run.
* Reject combined mask with a retained bit, a reused job with a new epoch,
  one missing plane, a ring-only result, an edited-out source and mixed
  boots. The original strict file and continuity checks are unchanged.

**Next discriminator:** trace the stock producers of the saved +1 window
and the second status at real changed calls in existing logs. Does any
ordinary request 4 reach preparation while 3300 is low and close the
early gate **without** a later withdrawal or a new job? Until a reachable
transition is identified, do not manufacture one.

<details>
<summary>Evidence graph · input, conditional mask and surviving pictures</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-panel",
  "label":"Does an output change protect the running log producer from withdrawal?",
  "anchor":"nikon-panel",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/trace_nikon_panel.py","scripts/run_nikon_panel.py","scripts/run_nikon_panel_light.py","scripts/check_nikon_panel.py","scripts/check_nikon_panel_evidence.py","scripts/check_nikon_display.py","scripts/check_nikon_display_dispatch.py","scripts/check_nikon_display_frames.py","scripts/check_nikon_decision_graph.py","scripts/check_nikon_decision_frames.py"],
  "conditions":"Stock isolated windows with local inputs; separate cold observations under fixed port input. Card verdicts require full within-boot evidence, not the light replays.",
  "limits":"No supported panel change stimulus. No observed synchronous send in the target switches. Timing-sensitive direct probe on C1.70. One presented log source on C1.62 only.",
  "nodes":[
    {"id":"object.nikon-panel-test","label":"Outer output guard reading the saved panel state","anchor":"panel-switch","space":"runtime-code","addresses":{"C1.70":"0x1063477C","C1.62":"0x10638D0C"}},
    {"id":"claim.nikon-panel-input","label":"DisSvC selects port 6 bit 2; two consecutive mismatches change the saved value before notification.","anchor":"panel-input","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-panel-guard","label":"The second predicate needs the mapped saved value 3 and candidate 0, 3 or 4; it independently forces 2 on the observed withdrawal.","anchor":"panel-switch","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-panel-seed","label":"With measured first inputs fixed, a low seed and two confirmed lows both yield a changed request 4 in the isolated comparison; a single mismatch does not.","anchor":"panel-switch","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-panel-mask","label":"If the change reaches the synchronous send with option 1 and low 3300, either composite mask clears lane 04 on consumption.","anchor":"panel-early","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-panel-neutral","label":"The extra direct breakpoints preserve the historical clock trace.","builds":["C1.70"],"anchor":"panel-replay","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-panel-light","label":"Without new stops, measured common events and guest ledgers match each original.","anchor":"panel-replay","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"question.nikon-panel-change","label":"Can an ordinary changed output close the early gate and avoid subsequent withdrawal with the same live job?","anchor":"panel-record","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.nikon-panel","depends_on","exp.nikon-display"],
    ["exp.nikon-panel","depends_on","exp.nikon-display-dispatch"],
    ["exp.nikon-panel","depends_on","exp.nikon-display-frames"],
    ["exp.nikon-panel","depends_on","exp.avc-w8-selector-input"],
    ["claim.nikon-panel-guard","depends_on","object.nikon-panel-test"],
    ["claim.nikon-panel-guard","depends_on","claim.nikon-panel-input"],
    ["claim.nikon-panel-seed","depends_on","claim.nikon-panel-guard"],
    ["claim.nikon-panel-guard","supports","claim.nikon-display-active"],
    ["claim.nikon-panel-mask","depends_on","claim.nikon-stream-lane"],
    ["claim.nikon-panel-light","depends_on","claim.nikon-panel-input"],
    ["claim.nikon-panel-neutral","depends_on","claim.nikon-panel-light"],
    ["question.nikon-panel-change","depends_on","claim.nikon-panel-mask"],
    ["question.nikon-panel-change","depends_on","claim.nikon-panel-seed"],
    ["question.nikon-panel-change","depends_on","claim.nikon-panel-guard"],
    ["question.nikon-panel-change","depends_on","claim.nikon-display-underrun"]
  ]
}
```

</details>
