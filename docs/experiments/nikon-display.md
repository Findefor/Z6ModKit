<a id="nikon-display"></a>
# Which display decision actually withdraws the wide lane?

**Scope.** Stock EG1850 instructions in an offline board, not a sensor
or hardware AVC test. Runtime addresses in hex; subtract 10020000 for
master offsets. The graph block below pins both master hashes. Evidence
from different record guests is never treated as a single chronology.

**Follow-up:** [DisSvC input and synchronous masks](nikon-panel.md)
identifies the descriptor and tests changed-output branches on isolated
copies. It does not turn the unchanged-output observation into a changed one.

<a id="display-gate"></a>
## A late property test, not the rate test

**Static, emulated.** In both masters the display worker has multiple
calls to the same property wrapper. [Rate](nikon-decision-graph.md#decision-rate)
uses a return to 10632BCE / 10634832. The call **after** the output
switch instead returns to 10543DA2 / 1054022A. We check the BL, typed
3300 read, saved Thumb LR, SP before and inside the wrapper, return,
phase and branch. Pairing the nearest 3300 in the log would be wrong.

| Runtime Thumb site | C1.70 | C1.62 |
|---|---|---|
| Event worker / builder BL | 10543C1A / 10543D10 | 105400A2 / 10540198 |
| Output-switch BL / possible skip | 10543D90 / 10543D94 | 10540218 / 1054021C |
| Final test / wrapper / typed read BL | 10543D9E / 10635670 / 10635676 | 10540226 / 10639BF4 / 10639BFA |
| Connected request BL / enable API | 10543DB6 / 10636256 | 1054023E / 1063A77E |
| Disconnected BL / disable API | 10543E5E / 106362C0 | 105402E6 / 1063A7E8 |
| CPU1 callbacks, on / off | 103F04C2 / 103F04D2 | 103F1BE6 / 103F1BF6 |
| CPU0 consumers, on / off | 1031FB46 / 1031FC2A | 1031F1D2 / 1031F2B6 |
| Set / clear / template | 1035638E / 10356398 / C23B8E94 | 10355452 / 1035545C / C23B6214 |

Local paths on normal returns (offsets from the final test):

* **3300 != 1.** The wrapper returns zero. CBZ at +4 goes to +78,
  an unconditional branch to +BA. Three moves and the BL at +C0.
  There is **no further condition**, including no REC exception.
  The continuation supplies 2 to the state setter and 3 to the
  shared notification at +AC (a PC offset, **not** CFG+AC).
* **3300 == 1.** Fall through to +6: use 11C2, request connection,
  then test 1062330E / 106237BE. Nonzero writes 3301=0 and supplies
  state 1, zero writes 3301=1. The repeated 181C reads compare to
  1,2,3,4,5,7,8; a hit or a zero fallback result calls the shared
  notification with 6, otherwise skip it. No path here reaches +C0.
  Both arms use byte +1A7 to choose 0/1 for the common tail call
  (argument 15h). Connected operation is not a no-op or proof of
  preserved registration: the observed rising call precedes START.
* **Earlier exits.** Before the builder, any true initial predicate
  followed by both class checks (1,4) false can return via 10543D3A /
  105401C2. A nonzero D7 reposts rather than deciding. Neither is a
  successful lane test. After the builder, request 3 or 4 follows
  another 3300 read. If the check at final-test minus 30h gives 5,
  the direct state update falls through regardless of its return.
  Otherwise a nonzero output-switch return branches around the late
  test to the common tail. This is not a proven KEEP: the switch
  itself can reach 10542A7C / 1053EF04 and the synchronous sender,
  which shares the disable endpoint. This call was absent in our
  observed switches. See the [event and wake audit](nikon-display-dispatch.md).

The decisive earlier comparison for requests 3 and 4 is R8 vs R5 at
10634902 / 10638E92; a change at byte +4 alone only qualifies for
request 0. There are **two** ways to force 2. At 106347AE /
10638D3E the first predicate (carried in R7) gives **1 for request
3, 0 for 4** in these traces. The second guard at 1063477C /
10638D0C gives **1 for both**. R5 changes from 0 to 2, the old output is already 2,
the change flag stays zero, and so does the switch return. These
are output codes, not the 11/21 image mode or the final 3300 value.
For request 4 it is the second condition, not the first, that
overrides the zero candidate. The unmodified callers take the
short branch at 10542A02 / 1053EE8A. A changed output has not
been demonstrated to be available in this combination of states.

**Static boundary of the second guard.** It requires byte +4 at C181B47C /
C181B21C in {0,3,4} and the result of 1057E690 / 10578EB0 equal to 3.
The latter reaches a byte getter 10473758 / 10472884 and table
108B099C / 108ADE1C (indices 1,2 give 1,3). The DisSvC loop stores
the source byte C1808910, compares subsequent samples and reports
42060016 on change after two mismatches. The sampler reads a separate
one-bit input through a descriptor. This is an upstream dependency,
**not** identification of a physical control or evidence that it can
be independently selected with effective N-Log and accepted REC.

**If the output actually changes** (static, not taken here), the
early synchronous call has its own gates. The flag at output base+1
must **not** equal 1 (10634E98 / 10639418), and the later test
10635176 / 106396FA must accept a [status byte](avc-w8-selector-input.md#input-path)
outside {0,3,4}. In this caller the second argument of the switch
is 1. If its own new 3300 query also returns zero, the sender
1063630E / 1063A836 includes **packet mask 0x02** (possibly
combined with 1 or 4). A changed output alone
thus does not predict survival. The old status-byte experiment
identifies that getter but cannot supply its value in these guests.

The two API calls both use (0,1,0). Their original LRs are
10623409 / 106238B9 (on), 10543E63 / 105402EB (off). The sender
passes a stack word 2 to different endpoints (106361AB vs 10636203;
1063A6D3 vs 1063A72B). We require the unique outstanding operation,
CPU1 callback and CPU0 packet with the same direction and mask,
the correct consumer, actual template store and readback. The two
message pointers are **different**; no equality join. Mask 2 in
the packet changes bit **04** in the template. The next 428h copy
into a new candidate and the history transition are separate checks.


<a id="display-off"></a>
## Off is a control for the edge, not for an active N-Log withdrawal

**Prediction.** If the physical edge immediately invokes the display
decision, B should lose 04 during phase 3 and A should not. If the
device refuses the change while busy, the connected value should
remain live and a later request should be distinguishable from STOP.
If only the selector matters, the previous word-1 result would suggest
mode 10 for either mask.

**Emulated.** The two Off arms use the ten initial file hashes of the
corresponding [33W](nikon-lifecycle.md) setup, including scene, flash,
medium and factory, the same saved settings, CTA payload and buttons
(20/35/38 s). Check the property and RGB exposures separately from
HDMI depth. 33W used different observation stops and had no second
HPD line: its clock and file are not our control for probe neutrality.
A sends high again at 36 s; B sends low. In both, 3300 is still 1 in
phase 3. The next display-worker decision in B occurs in phase **0**,
after STOP. A has no equivalent invocation during REC. It is not a
positive observation of the other branch. Nor does an unplug with
active REC test what happens at an already published zero.

**Static + emulated.** Resolve the earlier [matrix](nikon-decision-graph.md#decision-rate)
ambiguity with the actual mode-11 input. On copies only, use the
original phase-3 selector with the captured dispatcher and candidate.
The word at +46C actually seen in wide Off is **0**, not 1:

| +46C | +AC=5 | +AC=1 |
|---:|---:|---:|
| 0 | 11 | 10 |
| 1 | 10 | 10 |
| 10000h | 21 | 10 |

This is a local selector result. It does not show that the matched
Off guest ever lost the lane in phase 3. Both real Off arms keep
mode 11 for the entire accepted phase. Both release it **after STOP**
and re-register at the same slot. B then loses the bit while a
**different** mode-11 instance is registered. In its final preview
comparison +AC, +46C and +D4 differ together. The original comparator
returns 1; matching +D4 alone makes it return 0, introducing that
byte on equal inputs makes it return 1, and a change to an unread
byte has no effect. Service type 4 accepts. The manager consumes a
request for 29, not 11. Thus the loss of this *second* instance is not
evidence of an active-REC selector acting on a cleared mask.

| Guest | Accepted | STOP | First release | Re-init | Template 5→1 |
|---|---:|---:|---:|---:|---|
| 170A | 35.327990 | 38.001007 | 38.530437 | 38.973700 | absent |
| 170B | 35.327990 | 38.001304 | 38.431297 | 38.840216 | 39.472525–39.475022 |
| 162A | 35.327429 | 38.001029 | 38.462935 | 38.840257 | absent |
| 162B | 35.327429 | 38.001029 | 38.562824 | 38.906726 | 39.706174–39.708290 |

Seconds in each guest; bounds rounded outwards. All four active
series have 80 KEEP decisions. In B, 3300 first falls at 38.685448456 /
38.784782976 **between** first release and re-init. The replacement
has 19 / 24 preview KEEP decisions, then release at 39.505495512 /
39.739238408. [Mailbox and retry evidence](nikon-display-dispatch.md#display-b)
accounts for why the original sees no falling decision in phase 3.

<a id="display-active"></a>
## C1.62, one 162R from the falling edge to the manager

**Emulated.** This new cold repetition, not the earlier 162W, supplies
both the [worker audit](nikon-display-dispatch.md) and the
[frame audit](nikon-display-frames.md). Against the preceding
[162R](nikon-decision-graph.md#decision-active) all 840,554 common
record lines match in order, as do the guest input and final hashes
apart from observer identity. This includes the earlier PC, stack and
configuration snapshots. We do not splice timestamps across observers.

1. Falling report 36.124831016, 3300=0 at 36.125183952. The second
   button is admitted, START at 36.675315032. START's **own** builder
   supplies +D4=6 at 36.803100440–36.803206784. The falling-display
   recalculation is later and writes 6 **over 6**. Both rate queries
   take the fallback, not the connected conversion.
2. With the **original** job 9 still registered, mode 21, phase 3,
   the output request is 4. The earlier switch returns 0. BL 10540226
   sees 3300=0. In [37.323274504,37.327109960] CPU0 calls 1063A7E8,
   CPU1 sees message C23E0F5C, CPU0 receives C23D756C. The store
   changes 5 to 1. This is neither a missing call nor an old pending
   packet. No new enable follows. There are 90,097 registration
   witnesses from publication to release without re-initialisation.
3. The last KEEP uses the previous mask. The subsequent fresh copy to
   C3C5D040+AC is bracketed at [37.344730736,37.346858760].
   All 17 partial transfers and reverse copies are checked against
   history C3C57040, as are all 17 zero comparison results. On the
   last recheck, restored 10000h and mask 1 select 10, not 21.
   Command 10 is consumed while the outgoing mode is 21.
   Release at 37.348172752 precedes the final RAW FE165 and the
   identified MIPU cancellation. A late RAW does not imply a
   completed W1 for packet 18.

**Inference and limits.** In this observed late test with 3300 low the
disable call is obligatory. A high result is reachable in preview;
in the stable Off REC controls the corresponding handler is *absent*.
The linked log [denial](nikon-decision-graph.md#decision-held), not
a generic hardware prohibition, blocks the obvious high-input case.
An independent worker entry, a different output transition, a repost,
a later enable and continuing the *same* registration would be
different claims. None of those alternatives was observed to sustain
an admitted log recording. Physical recording remains unverified.


<a id="display-rate"></a>
## C1.70 only: could ordinary FHD 24p remove the 4-to-6 distinction?

**Prediction and negative control.** The [Nikon frame-rate list](https://onlinemanual.nikonimglib.com/z7II_z6II/ru/specifications_271.html)
makes 24p a candidate, not an EDID claim. First execute the original
lookup and nominal-rate switch separately: 1063A38E and 10632BD6
through the store at 10632C0C (verification on C1.62: 1063E8B6,
1063483A, 10634870). On both masters VIC 32/33/34/16 gives nominal
24/25/30/60 and code 6/5/4/2. If the **saved** rate drives this field,
a 24p request should leave 6 in the **connected** candidate. If the
HDMI lookup drives it, a sink still advertising only VIC 34 may not.

**Emulated, run PASS; hypothesis refuted for this sink.** 170F changes
the single saved FHD input C02 before cold boot, not a live property.
Compare 170C's same_pair schedule and original CTA; the observation
ELFs differ, so use each guest's own values, not the difference between
their event times. Both base and CTA parser input hashes match the
checked EDID. The connected VIC argument is observed directly in 170F.

| Record guest | Saved C02 / live 1620 | SIF periods, ns | RAW in [32,36) | +D4 copies |
|---|---|---|---:|---|
| 170C (preceding control) | 4 / 4 | 33356944, 33370000 | 120 | 4 → 6 |
| 170F | 6 / 6 | 41699444, 41712500 | 96 | 4 → 6 |

170F: 10632BD2 calls the lookup with 22h (34), returns 1Eh (30),
stores 4. The last connected copy starts in [36.034798568,
36.036422648]. After the falling report the lookup is bypassed,
6 is written in [36.067094240,36.067096400]. The late disable call
is already in phase 0, the bit has cleared by 36.072155024 and
the preview job ends at 36.078987768. START at 39.933065192 is
later with 1688=0. No closed movie by 48 s (**closure BLOCKED**;
both host exits zero). No connected 6 in this test, so no 6→6
registration experiment and no inference about the MOV rate.

<a id="display-replay"></a>
## Reproduction and observer controls

Use the [cold offline recipe](nikon-stream-boundary.md#reproduction-and-controls)
with immutable dependencies, one empty directory per run. Same base
f514dff as the [prior captures](nikon-decision-graph.md#reproduction-and-limits),
QEMU source 663416a2eebf9ea67c6e4fd3bfe5e05606525975.
Use `relink_nikon_display.py` instead of the earlier relinker (same
build inputs, no added stop or peripheral read). Pinned display ELF:
`644328271cda0595b41c49b17335784e75b1dc4f4323935fcec38393d781dd54`.
In addition to the prior decision snapshots, EV37 reads app and kernel
state, SC35/IN35/IF35/VC35 read packet and worker state. Use the same
synthetic RAW scene, storage and HDMI sink, LAB_DUE=37600, depth 10,
observer rec, end at 48. No changes to guest decisions or image data.

| Guests | Runner | LAB_STREAM | Schedule | Arm, tone |
|---|---|---|---|---|
| 170A, 162A | run_nikon_stream.py | wire | after_wide | late, off |
| 170B, 162B | run_nikon_stream.py | wire | after_wide | drop, off |
| 162R | run_nikon_stream.py | wire | single_162 | drop, nlog |
| 170F | run_nikon_display24.py | cfg | same_pair | drop, nlog |
| 170H, 162H | run_nikon_decision.py | stop | two_gops | late, off |

Suffix 0: repeat A, B and F with original producer ELF f06b134e
and **identical** GDB stops. For R compare with the stage-36
cadence guest (a49440c5); H against the two earlier H guests.
For 170F0 and 162A0 the host used a memory-backed output mount
and a higher container memory limit for the duplicate arrays.
The guest settings and QEMU arguments are unchanged. Compare
the independent array sizes and hashes after exit; do not use
the reference as input to either guest. Only `rows-<pid>.bin`
filenames change (extra host wrapper process, PID +1); compare
their payloads, not host process numbers.
Compare the original fixture, host end state, actual guest ledgers,
final hashes including the movie if present and the entire ordered
common log. Exclude host wall-time text, duplicated JSON summary
and added witnesses. For R use the **full original probe set**,
not the intersection of executed PCs. The A/B logs also agree
up to the second HPD stimulus (701,370 / 663,422 lines). This
controls for changes from these observers on these inputs, not
arbitrary breakpoints or the fidelity of the model.

```sh
python3 scripts/trace_nikon_display.py C1.70 "$master170"
python3 scripts/trace_nikon_display.py C1.62 "$master162"
for b in 170 162; do
    python3 scripts/check_nikon_display.py off "C1.${b#1}" \
      "$stage/${b}A" "$stage/${b}B" "$old33/${b}W" \
      --controls "$stage/${b}A0" "$stage/${b}B0"
done
python3 scripts/check_nikon_display.py recovery "$stage/162R" "$old36/162R"
python3 scripts/check_nikon_display.py rate "$stage/170F" "$old36/170C" --control "$stage/170F0"
python3 -m unittest discover -s tests -p 'test_nikon_display*.py'
```

See the [dispatcher](nikon-display-dispatch.md) and [frame](nikon-display-frames.md)
cards for their separate checks. Run PASS denotes completed measurements,
not the recording objective. Negative controls on copies of 170B and
162R reject a foreign getter or caller, wrong stack, core or property,
wrong direction or callback, wrong template and readback, and a
re-initialisation at the same slot. Physical capture and hardware
AVC compatibility are **unverified**, not inferred silicon limits.

| Guest | Trace SHA-256 prefix | Compared to | Ordered records | MOV SHA-256 prefix |
|---|---|---|---:|---|
| 170A | e9a393e9d700 | 170A0 | 60,101 | ee118337dd5f |
| 170B | a9d8c23a3080 | 170B0 | 54,958 | 09e3da61c39b |
| 162R | 7c74a70e7a0a | stage 36 R | 840,554 | dc6b3cdc4b3e |
| 170F | d18512d176c7 | 170F0 | 48,962 | closure BLOCKED |
| 162B | e8686e8b2322 | 162B0 | 52,481 | efcb23a34d37 |
| 162A | a6f0936bf2e9 | 162A0 | 60,017 | 9e7e785ce4d9 |
| 170H | 6ee894b5df79 | stage 36 H | 66,556 | f903b08317ba |
| 162H | 067cdfcd9083 | stage 36 H | 66,435 | 5f77ff54cbaa |

All 13 new boots reached paused, with both QEMU processes exiting
zero. The two 170F variants did not yield a guest closure. For
170F0 / 162A0 all 760 / 1,000 auxiliary payloads matched by SHA-256.

**Next discriminant.** Trace the input to the second output guard
and the two gates of the synchronous sender. Is a real output change
during accepted REC reachable with no disable packet, the same
registration and two different N-Log images read and presented?
Do not treat a skipped late call alone as evidence of that route.

<details>
<summary>Evidence graph · late output test versus lane command</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-display",
  "label":"Which output decision actually withdraws bit 04 from a running N-Log source?",
  "anchor":"nikon-display",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_display.py","scripts/trace_nikon_display.py","scripts/run_nikon_display24.py","scripts/relink_nikon_display.py","scripts/nikon_display_events.py","scripts/nikon_display_packets.py","scripts/check_nikon_decision_graph.py","scripts/check_nikon_lane.py","scripts/check_nikon_stream_cfg.py","scripts/trace_nikon_decision.py","scripts/check_nikon_producer.py","scripts/run_nikon_stream.py"],
  "conditions":"Offline stock FHD HDMI 10-bit Off A/B, accepted START then maintained/falling HPD. Active N-Log withdrawal is 162R only. C1.70 has a separate saved-rate control.",
  "limits":"The late read is conditional on reaching it. No hardware test. A stable REC does not prove a connected worker invocation; repeated addresses do not prove a continuing registration.",
  "nodes":[
    {"id":"object.nikon-display-test","label":"Display worker final call of the 3300 wrapper","anchor":"display-gate","space":"runtime-code","addresses":{"C1.70":"0x10543D9E","C1.62":"0x10540226"}},
    {"id":"claim.nikon-display-zero","label":"Once the worker reaches the late test, the zero result leads directly to disable without another REC test.","anchor":"display-gate","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-display-off","label":"The matched Off withdrawal clears the lane in phase 3 of the original recording instance.","anchor":"display-off","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-display-replacement","label":"Off loses the lane in a new registration after STOP. Its final preview comparison switches on the rate byte; the manager receives 29.","anchor":"display-off","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-display-route","label":"The captured wide Off word is zero, not one. Its phase-three selector returns 11 at mask 5 and 10 at mask 1 on copies.","anchor":"display-off","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-display-active","label":"In 162R the unchanged output code takes the late zero test in phase three. The disable reaches the template and seventeenth merge before command 10.","anchor":"display-active","builds":["C1.62"],"evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-display-24","label":"With only VIC 34 advertised, a saved 24p request does not give connected code 6 on this FHD fixture.","anchor":"display-rate","builds":["C1.70"],"evidence":["emulated"],"hypothesis":"supported"}
  ],
  "edges":[
    ["exp.nikon-display","depends_on","exp.nikon-decision-graph"],
    ["exp.nikon-display","depends_on","exp.nikon-display-dispatch"],
    ["exp.nikon-display","depends_on","exp.avc-w8-selector-input"],
    ["claim.nikon-display-active","depends_on","claim.nikon-display-worker"],
    ["exp.nikon-display","depends_on","exp.nikon-display-frames"],
    ["claim.nikon-display-off","depends_on","claim.nikon-display-disconnect"],
    ["claim.nikon-display-replacement","depends_on","claim.nikon-display-disconnect"],
    ["claim.nikon-display-zero","depends_on","object.nikon-display-test"],
    ["claim.nikon-display-zero","depends_on","claim.nikon-stream-lane"],
    ["claim.nikon-display-replacement","refutes","claim.nikon-display-off"],
    ["claim.nikon-display-replacement","depends_on","claim.nikon-display-zero"],
    ["claim.nikon-display-route","depends_on","claim.nikon-decision-rate"],
    ["claim.nikon-display-active","depends_on","claim.nikon-decision-record"],
    ["claim.nikon-display-active","depends_on","claim.nikon-display-zero"],
    ["claim.nikon-display-active","supports","claim.nikon-decision-active"],
    ["claim.nikon-display-24","depends_on","claim.nikon-decision-rate"]
  ]
}
```

</details>
