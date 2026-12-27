<a id="nikon-reroute"></a>
# Which graph actually supplies a successful card enqueue?

**Static and emulated checks PASS on C1.70 and C1.62. A replacement
producer with two presented N-Log images: FAIL in these observations.**
The new FHD registration in each C boot really supplies fresh images,
but both are Off. The C1.62 active overlap is a different case: **19
successful queue copies** from mode 21, only one visible N-Log source.
No new guest, hardware, override or claim of exhaustiveness.

Prediction: if a replacement path works, the first recording producer
after teardown must retain the applied log transform and its own Y/C
writes must reach the internal queue and AVC. H is the positive queue
and negative color control; R supplies a positive color control. Stop
at missing registration, changed color or missing W1. A successful
send cannot repair any of these.

<a id="reroute-rom"></a>
## Three submit calls, not three interchangeable video paths

Unmodified EG masters, Thumb, load base 10020000h. Hex runtime PC /
file offset below. Elsewhere subtract the base for ROM only. Pointers
in RAM have no such file offset. Mode, node and job numbers are decimal.

| Site | C1.70 | C1.62 |
|---|---|---|
| Frame mode → graph | 103D4D20 / 3B4D20 | 103D3EF0 / 3B3EF0 |
| Mode → IIP job | 10264962 / 244962 | 10264826 / 244826 |
| Submit from +A8 | 1026B232 / 24B232 | 1026B0F6 / 24B0F6 |
| Submit from +408 | 102C940C / 2A940C | 102C9058 / 2A9058 |
| Submit from +440 | 102C944A / 2A944A | 102C9096 / 2A9096 |
| CPU0 converted profile tap | 10274B4A / 254B4A | 10274A0E / 254A0E |
| Clear ordinary override block | 103628A8 / 3428A8 | 10361DD0 / 341DD0 |
| Inlet state / return from queue | 10488CA4 / 468CA4, 10488D0A / 468D0A | 10487DD4 / 467DD4, 10487E3A / 467E3A |

Scan halfword-aligned Thumb BL and B.W candidates to the submission
veneer 10487514 / 10486644 and its target 10488C96 / 10487DC6.
Three BLs to the veneer, one tail branch from it to the target.
This does not rule out indirect transfers. Follow the startup copy
descriptor at 10034020, then table[node] → node+14 → operations.
Each callback pointer includes the Thumb bit. The offsets +A8, +408
and +440 refer to fields in the respective work[+C] **objects**.
Do not reinterpret one object as another.

* The frame+D branch covers indices 0–44 (0, 30, 43 return zero),
  ten different non-null graph tables. Four tables contain the +A8
  callback at ops+20, entry 1026B1E0 / 1026B0A4. Modes 6–9, 29
  use node 77 of the basic table; 10–17, 19–28, 31–32 use node 77
  of the extended table. Mode 18 uses **node 5**, modes 33–38
  **node 62**. A node number has meaning only within its table.
* Job 9 indices are 6–13, 21, 22, 25, 26, 33–36. In particular
  10/11/21/25 share the extended table, not a color identity.
  Its node 1 refresh, node 77 wait and node 62 refill are matched
  to ordered frame/work arguments for each selected packet.
  The actual stream selector indexes 9−4, reaching 102BCBD0 /
  102BC81C. [Original setup and release](nikon-job-route.md#job-route-stream).
* The first dispatcher indexes 9 directly, reaching 102BA3DE /
  102BA02A. Can another graph simply use that builder via the
  per-work mode selector? The callback 1026A490 / 1026A354 calls
  that selector then the first dispatcher. Its five table occurrences
  cover modes 3, 4–5, 18, 39–42 and 44. **None selects 9.**
  In particular mode 18 selects job 10, not job 9. This is a result
  for that call chain, not every user of the first dispatcher.
* The other two [known callers](../RESEARCH.md#who-supplies-the-4k-frame-planes)
  belong to **node 6, ops+8** in C2BD2A94 / C2BD28EC and C2BD3EA8 /
  C2BD3D00 respectively. Neither table occurs among the ten. A separate
  selector at 103D04F2 / 103CF6C2 must first pass earlier tests.
  At 103D05A8 / 103CF778 it tests Q = object[+4F4], byte Q+98
  nonzero and word Q+FC zero. The +408 callback checks this again.
  The next selector test at 103D05B8 / 103CF788 needs Q+FC nonzero;
  the +440 callback needs that and a non-null +440. Both use slot+18.
  No such producer is needed to account for **any** accepted packet
  below. Activating those graphs under normal FHD REC remains unverified.

<a id="reroute-queue"></a>
## Which marked frames actually entered the queue?

In the [mode-zero field rule](avc-stop-pending.md#avc-w8-frame30),
phase 3 arms D+114, phase 5 disarms it. The helper also needs the
initial +270 mark or an existing count. +30 is eligibility, +34 the
counter, **not** an accepted-packet number. This is a ROM interpretation
of the observed phase and frame fields, not a new D+114 memory probe.
The +A8 callback also checks work+4/+74, CFG+2795, frame+10 and,
for mode 18, an extra rate predicate. Inlet states 0 and 3 both
return before copying. The measured guard at C181177C is either 1
or 3. Match each BL to its guard before the next BL. For state 1
require a successful return and the original stack, descriptor,
seven copied words and zero tail in that same interval.

| Boot · mode | +30=1 frames | BLs / accepted | State 3 | Packets 3 / 18: F (+34) | AVC PX0 / PX15 |
|---|---|---:|---:|---|---|
| 170H · 11 | 231–274 | 44 / 40 | 4 | 233 (3) / 248 (18) | Off FE228 / 251 |
| 162H · 11 | 231–273 | 43 / 39 | 4 | 233 (3) / 248 (18) | Off FE228 / 251 |
| 170C · 10 | 6–247 | 241 / 241 | 0 | **9 (4) / 24 (19)** | Off FE139 / 154 |
| 162C · 10 | 9–82 | 74 / 69 | 5 | 11 (3) / 26 (18) | Off FE137 / 152 |
| 162R · 21 | 151–170 | 19 / 19 | 0 | 153 (3) / 168 (18) | N-Log FE155 / blank |

All state-3 rejections are trailing calls. **170C F6** and **162R
F170** have eligibility but no matching submit BL, not a rejection
by the queue. The earlier guard responsible for each absence is not
identified here. All ten selected offers use the phase-3 extended
work sequence. The first C1.70 key pair does not close 170C by 48 s;
its file verdict is BLOCKED. 162C is the separate stage-34 resume
control with a mode-29 interval, **not** a matching-timing repeat of
170C or a substitute for 162R.

<a id="reroute-color"></a>
## Where the log identity ends

* **Same registration, 162R.** All 170 mode-21 refreshes, even the
  marked tail after the live 1688 clear, have +AC=5, +46C word
  10000h, converted CPU0 pointer 119D59E8 and bytes 80 80 80.
  Release is between PX0 and PX15. Packet 18 is accepted but no
  completed W1 supplies A1C22800/A1E22600; both actual input planes
  are zero. The next Off upload starts at 38.000832848 s, not the
  cause of that earlier blank. [Worker and file](nikon-display-frames.md).
* **Requested 21→21, 170C.** This is a real teardown, **not a
  re-registration of 21**. The first 132 mode-21 refreshes see
  119EE338 and 80 80 80. The old registration ends in preview.
  There is neither a second mode-21 F1 nor a second log upload.
  The [manager's later command](nikon-decision-graph.md#decision-command)
  selects 10 before the next actual launch. A new 21 during REC
  is BLOCKED, not tested as a running producer.
* **New registration, 170C.** The earliest matched color evidence
  for its F1 is already ordinary: CPU0 profile conversion on C3C63570
  (= F1 CFG+4F0), 119EF678, 8C 88 84, between TP observations at
  39.738010984 and 39.755399856 s. Refresh 39.760613888 sees
  +AC=1, +46C word 1. RGB init 39.760653296, START 39.828068176.
  The [original initializer](nikon-documented-behavior.md#nikon-ramp)
  clears 40h bytes at context+3DA0 for serialized +8=0 instead of
  copying an override. The clear is static; **not** a directly
  sampled instruction or a conclusion inferred solely from the mode.
  At 39.861240304 the CPU1 call from 102E77C0 sees six F1 work-backed
  410-byte payloads, each matching ordinary ROM before upload.
  All six padded windows match Off at 39.861272120–39.861366304,
  before the new job-9 init at 39.862141872. FE129 has no W8 store;
  FE130 does. All 247 new refreshes and 243 narrow-pitch RAW jobs
  remain ordinary.
* **162C verification.** The original 133 log refreshes precede a
  mode-29 return and a new 10. All 82 mode-10 refreshes have pointer
  119D6D28, bytes 8C 88 84. The six Off windows finish at
  39.886695552, before the second builder at 39.887275600. All
  75 narrow-pitch RAW jobs are Off. No separate pre-upload payload
  probe is claimed in this older capture.

The comparison consumes a CPU0 conversion for the matching CFG+4F0
once, not by global pointer membership. The full per-RAW register
fingerprint independently checks RGB, four gain windows, both
matrices, CFA gains, site terms and tone offset. Off retains CFA Q8
884/512/512/684 and tone offset 270 from the log case, **not** the
log RGB and gain tables or either matrix. The Q10 primary matrix
returns to identity. H confirms Off can also have W8 pitch 3024.
Neither pitch nor a 10-bit HDMI request implies internal 10-bit video.

**Counterexample on both C boots.** For packet 18 the last W1 at
enqueue in 906D1800/908D1600 is pre-START log FE68. The actual
AVC bytes are later **Off** FE154 / FE152. Conversely 162R packet
3 has no W1 yet at enqueue, then receives FE155. Recheck both
address spans, intervening stores, slot order and separate input Y/C
hashes plus exact W1 bytes at consumption. See the [earlier lifetime
test](nikon-decision-frames.md) and [full readback](nikon-display-frames.md)
for independent row, publication and edit-list criteria. This audit
adds neither a row reconstruction nor a new MOV.

## Reproduce

From the checkout with pinned packages and original private masters.
Read-only stdout; no recovered rows required. Use the original
stage-36 170C, stage-37 H and R, stage-34 162C. Full log hashes are
pinned in the checker; verify the embedded fixture and its two sealed
ledgers before joining time, stack, frame, slot or color.

```sh
.venv/bin/python -B scripts/check_nikon_reroute.py C1.70 "$M170" "$display37/170H" "$decision36/170C"
.venv/bin/python -B scripts/check_nikon_reroute.py C1.62 "$M162" "$display37/162H" "$display37/162R" "$producer34/162C"
.venv/bin/python -B -m unittest discover -s tests -p test_nikon_reroute.py
```

Next discriminator: a stock **new** F1 with an effective log override
and registered publishing after REC admission. Check the first
conversion and six applied windows before pursuing packet 18.

<details>
<summary>Evidence graph · producer and successful queue copies</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-reroute",
  "label":"Which graph supplies the accepted card packets after a registration change?",
  "anchor":"nikon-reroute",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_reroute.py","scripts/check_nikon_decision_frames.py","scripts/check_nikon_owner.py","scripts/check_nikon_job_route.py","scripts/check_nikon_producer.py","scripts/check_nikon_stream.py","scripts/check_nikon_stream_stop.py","scripts/check_nikon_fidelity.py"],
  "conditions":"Original FHD 30000/1001 captures: stage 37 H on both builds, 162R, stage 36 170C and stage 34 162C. Stock EG tables; no additional guest stops.",
  "limits":"The two C schedules differ. No running second 21 or live alternate node 6 observed. Static direct references do not exclude indirect calls; no hardware claim.",
  "nodes":[
    {"id":"object.nikon-reroute-guard","label":"Original pre-copy state guard","anchor":"reroute-rom","space":"runtime-code","addresses":{"C1.70":"0x10488CA4","C1.62":"0x10487DD4"}},
    {"id":"claim.nikon-reroute-ops","label":"The +408 and +440 submit callbacks are at node 6 of two tables outside the ten selected by the frame mode switch.","anchor":"reroute-rom","evidence":["static"],"hypothesis":"supported"},
    {"id":"claim.nikon-reroute-queue","label":"All observed accepted packets match the +A8 callback; four trailing calls per H reach guard state 3 without enqueue.","anchor":"reroute-queue","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-reroute-shift","label":"170C packet 3 corresponds to F9 with +34 equal to 4, not 3.","builds":["C1.70"],"anchor":"reroute-queue","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-reroute-retain","label":"The new mode-10 recording producer in each C boot retains the old log transform at AVC consumption.","anchor":"reroute-color","evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-reroute-new","label":"Can an ordinary setting launch a new registered F1 with applied log tables and accepted recording?","anchor":"reroute-color","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.nikon-reroute","depends_on","exp.nikon-job-route"],
    ["exp.nikon-reroute","depends_on","exp.nikon-decision-graph"],
    ["exp.nikon-reroute","depends_on","exp.nikon-display-frames"],
    ["exp.nikon-reroute","depends_on","exp.nikon-decision-frames"],
    ["exp.nikon-reroute","depends_on","exp.nikon-ramp"],
    ["claim.nikon-reroute-queue","depends_on","object.nikon-reroute-guard"],
    ["claim.nikon-reroute-queue","depends_on","claim.nikon-reroute-ops"],
    ["claim.nikon-reroute-shift","depends_on","claim.nikon-reroute-queue"],
    ["claim.nikon-reroute-retain","depends_on","claim.nikon-reroute-queue"],
    ["claim.nikon-reroute-retain","depends_on","claim.nikon-decision-frozen"],
    ["question.nikon-reroute-new","depends_on","claim.nikon-reroute-retain"]
  ]
}
```

</details>
