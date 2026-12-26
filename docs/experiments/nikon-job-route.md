<a id="nikon-job-route"></a>
# Which IIP builder runs, and what actually changes at START?

**C1.70 PASS · C1.62 PASS · FHD 30000/1001 STANDARD · offline.**
The streaming dispatcher builds job 9 before settled wide Off recording.
That registration survives START. After N-Log withdrawal in C the guest
instead builds a new stream for mode 10 before accepting START.
The hypothesis that every accepted START needs fresh job-9 setup
is **refuted** in these controls. In [O on C1.62](#job-route-overlap),
two mode-21 submissions precede the live 1688 clear.

[Stage 33](nikon-start-inheritance.md#nikon-start-live) saw 240 selector
entries but zero entries to the measured job-9 builder in each active
window. Does the producer bypass IIP? Or does the stream use the
[second dispatcher](nikon-iip-nibble.md), with separate per-frame work?
A new graph at every START predicts a second setup before or during a
settled wide recording. Reuse predicts no such setup, even when the
first submission for the card appears.

Distinguish three things: the **ROM-defined operation table** selected
for a frame, the **registered IIP stream** with a mutable block and
published banks, and **eligibility to submit** a particular frame.
The same table can serve different modes. The same RAM address can
hold a newly built stream.

<a id="job-route-selection"></a>
## From profile to graph and recording eligibility

**Static + emulated.** Original EG Thumb runtime addresses, hex;
subtract 10020000 for file offsets, not for RAM. Modes, job IDs and
node indices are decimal. D = C1868A70 / C18685F0. The selector at
10315A2C / 103150B8 takes the live configuration, not the START
metadata copy. In the tested family, bit 2 of +AC selects the
depth/tone arm. With the bit clear the alternate path tests phases
1–5, with overrides D+14=3 or nonzero D+148. In particular phase 1
can already change the mode. **This is not yet a card submit.**

| Instruction or entry | C1.70 | C1.62 |
|---|---|---|
| Phase predicate / mode comparison call | 1031584C / 1032269A | 10314ED8 / 10321D26 |
| Initial / changed-mode store to D+3 | 1031EE62 / 103226A6 | 1031E4EE / 10321D32 |
| Changed path calls the mode selector again | 10321E42 | 103214CE |
| Factory reads D+3 / stores frame+D | 10321676 / 10321700 | 10320D02 / 10320D8C |
| Graph selector / store to graph+4 | 103D4D20 / 103D35A6 | 103D3EF0 / 103D2776 |
| Basic / extended graph table, RAM | C2BAF7D4 / C2BB12DC | C2BAF628 / C2BB1130 |
| Job selector / setup call to it | 10264962 / 10265D2E | 10264826 / 10265BF2 |
| Phase 3 arm / phase 5 disarm D+114 | 103199D2 / 10319A08 | 1031905E / 10319094 |
| Eligibility helper / node 77 submit BL | 1032139C / 1026B232 | 10320A28 / 1026B0F6 |

Fresh CPU per build, original startup copies. Synthetic family 1,
+107=0, +4D4..8 = 4,1,4,4,1 except for the option-0 control.
Run mode-zero phase slices to the relevant stores, omit subsequent
services. Start with the initial selector/store; on later inputs run
the comparison and stop either at the equal exit or just after
updating D+4 (previous mode) and D+3. Use the actual factory load,
then the original mode store, mark and eligibility fragments on a
supplied first frame (ordinal 1, frame+144 → CFG). Omit intervening
allocation and processing. Execute graph selection and check the
frame link and callback pointers at nodes 1, 77 and 62.

| Synthetic input, in execution order | Phase | Mode / job | Graph | Frame +30 / +34 |
|---|---|---|---|---|
| +AC=1, Off, +46C=1 | 0 → 1 → 3 → 5 → 0 | 29/6 → 10/9 → 10/9 → 10/9 → 29/6 | basic → extended → extended → extended → basic | 1/1 only at 3; else 0/0 |
| +AC=5, Off, +46C=0, option 0 | 0 | 7/9 | basic | 0/0 |
| +AC=5, Off, +46C=1 | 0 | 10/9 | extended | 0/0 |
| +AC=1, +46C=0, N-Log | 0 | 29/6 | basic | 0/0 |
| +AC=5, +46C=0, N-Log then HLG | 0 | 21/9 then 25/9 | extended | 0/0 |
| +AC=5, Off, +46C=0 | 0 → 3 → 5 | 11/9 throughout | extended | 0/0 → 1/1 → 0/0 |

For modes 10 and 11 the node-77 card callback returns early when
unarmed; only at 3 does it reach the load of frame+A8. Stop **before**
that load. No address substituted. This is a marked first-frame
control, not a prediction that every already issued frame acquires
eligibility when phase 3 begins. See the [original field rule](avc-stop-pending.md#avc-w8-frame30).

<a id="job-route-stream"></a>
## Why the first builder was silent

| Streaming path | C1.70 | C1.62 |
|---|---|---|
| Caller BL / dispatcher | 10265D3A / 102BD486 | 10265BFE / 102BD0D2 |
| Job-9 BL / second builder | 102BD534 / 102BCBD0 | 102BD180 / 102BC81C |
| Input block / stream record S, RAM | C235F334 / C23780C8 | C235C6F4 / C2375448 |
| Registration store / first publisher BL | 102BD5E6 / 10265D62 | 102BD232 / 10265C26 |
| Refill gate / guarded publisher BL | 1026A456 / 102BF310 | 1026A31A / 102BEF5C |
| Publisher / 20 entries, RAM | 102BF070 / C2BBCEB8 | 102BECBC / C2BBCD10 |
| Release entry / clear S+4 | 102BEFE4 / 102BF00A | 102BEC30 / 102BEC56 |

Run from the setup load of frame+D through selection and **this**
dispatch. Job 9 indexes the second table at 9−4, not 9. The
builder links S+84 to S+88 and writes the same 20-node table the
publisher reads. Stop before copying descriptors. The other dispatcher
(102BB45C / 102BB0A8), separately invoked with the same index, reaches
the **first** builder (102BA3DE / 102BA02A). It is not defective as
a probe; it measures a different call chain.

Separate slices: resume at the instruction after the AUX-send call
with R4=S. The original store enables S+4; the guarded publisher now
reaches job 9 with the input block. Enter release, stop just after
the clear, repeat the guard: no publication. Lock services return
immediately. No mailbox delivery, IRQ, successful hardware binding or
pixel traffic inferred from these slices.

<a id="job-route-work"></a>
## Archived W/X: actual callers, not just counts

W accepted → STOP and the same absolute interval in X (no keys),
[original schedules and identities](nikon-start-inheritance.md#nikon-start-live).
**80 ordered groups in each guest on each build.** Phase 3 in W,
0 in X. At each job-selector entry R0=11. The three per-work
callers are not setup, enable or release.

| Observation | CPU | Identity | C1.70 / C1.62 LR |
|---|---:|---|---|
| Node 1 preparation, local job class | 0 | R4 frame / R5 work | 10268D53 / 10268C17 |
| Refresh | 0 | R0 work, R2 node 1 ops | 1029A77F / 1029A553 |
| RGB initializer | 0 | R3 work+3C28, R12 work+21C | 102D4921 / 102D456D |
| Node 77 wait-mask selection | 1 | R5 frame / R6 work | 1026B0A1 / 1026AF65 |
| Node 62 refill selection | 1 | R6 frame / R4 work | 1026A325 / 1026A1E9 |

The extended graph gives R2 operation tables at nodes 1, 77, 62:
C2BB0904, C2BB10AC, C2BB0F94 / C2BB0758, C2BB0F00, C2BB0DE8.
R1 matches each of the three indirect callbacks. Refresh uses
ops+44, versus +38 in the basic graph. At 1026883A / 102686FE the
refresh path reads frame+144 from the frame linked by work+C.
**Only 32/44 different frame-work pairs in W and 37/33 in X.**
Reuse makes an unordered pointer join unsafe. This checks callback
arguments, not equality of generated RGB tables, RAW generations or
a per-frame completion.

Separate mode-11 selector LRs for setup, enable and release:
10265D33, 10265ECF, 10266155 / 10265BF7, 10265D93, 10266019.
The first two bracket the settled channel-8 commit, before admission.
Only W sees release (38.530604952 / 38.528715728 s, phase 6), then
another setup after STOP. No release in X up to the 48 s horizon.
Those guests did **not** probe the second builder directly.

<a id="job-route-guest"></a>
## New cold controls: stream registration and card consumer

**Emulated.** Independent 48 s executions, lever at 20 s, modeled HDMI
10 at 22 s, retained or removed at 36 s. REC keys at 39/42 s in C,
39/40 s in H1. Inspect events from 30 s onward. Check stream setup using
F1's frame and work pointers at node 1, refresh, RGB argument offsets,
the caller's mode, the job block and S. At the second builder check
R0/R1/R2 = input/S+88/S+48, R9=9 and the caller LR. Require registration
0 at dispatcher and builder, 1 at initial publication. Distinguish the
CPU0 initial publication from CPU1 guarded refills. A refill gate
observation alone is not a publication.

In A, B and C on both builds, the first refresh at or after 30 s
already sees the N-Log byte (+46C word 00010000), **but** +AC=1,
mode 29, basic operations, no card eligibility. Mode 21 F1 has the
same +46C word and +AC=5. The byte alone does not identify a live
log graph.

**A, N-Log held without REC.** One mode-21 setup, no job-9 release.
120 CPU1 job-9 publisher entries on each build; no eligible frame or
submit BL. **B, N-Log removed without REC.** The log stream is released.
The first new preview uses mode 29 (job 6); the same frame starts
job 8 first via the explicit mode list at 10265C50 / 10265B14 and
BL 10265CB8 / 10265B7C. This is not a second job selected by the
mode-to-job function. No eligible frame or submit BL. A final mode-21
refill gate after release sees S+4=0 in B and C, but the local refill
flag is 0 in B on C1.62, 1 in the other three. This is a gate probe,
not evidence of an attempted refill in all four cases.

**H1, HDMI held, Off, 39/40 s.** The longer 39/42 s H captures
were incomplete on both builds: the diagnostic rejected input at
sync 63. Excluded, not a firmware refusal. The shorter recording is
a separate control, not a continuation of H.

| Event, virtual ns unless noted | C1.70 | C1.62 |
|---|---:|---:|
| Mode 11 F1 | 31752881696 | 31753905128 |
| Job 9, second builder | 31820960872 | 31821948888 |
| Admission / accepted START | 39096141960 / 39331803576 | 39097764456 / 39330346616 |
| First eligible refresh | 39428780200 | 39429615832 |
| Eligible frame ordinals | 231–273 | 231–273 |
| Attempts before / after STOP | 18 / 25 | 18 / 25 |
| Last card submit BL | 40830240304 | 40829762720 |
| Release entry | 40833006816 | 40832322648 |
| Next job 9, second builder | 41142339984 | 41142352104 |

There is no second setup between admission and the last submission.
Refresh numbering is continuous from F1. The two refreshes just
before the first eligible one already see phase 3, but +30/+34 = 0/0.
Three distinct frame+144 pointers recur in order across the boundary
(three refreshes before, three from the first eligible). Mode 11,
extended node 1 operations and +AC/+46C/+4D8 = 5/0/1 persist through
this first stream. This supports reuse of the **registration**, not
a frozen context, reuse of all MIPU coefficients or identity of all
IIP descriptors. The first refresh of the next stream is numbered 1 again.

**C, N-Log → disconnect → REC.** Within each guest:

| Event, virtual ns | C1.70 | C1.62 |
|---|---:|---:|
| Mode 21, second builder | 31821900528 | 31879028512 |
| Job 9 release entry, S+4 still 1 | 36090322712 | 36114775656 |
| Old mode 21 refill gate armed, S+4 now 0 | 36095717592 | 36116299896 |
| First mode comparison after phase-1 request | 39690382320 | 39048656304 |
| Admission | 41695123536 | 39718693136 |
| First mode-10 refresh, frame ordinal 1 | 41728267136 | 39751233328 |
| New job 9 dispatcher → second builder | 41796520856 → 41796534376 | 39887252568 → 39887275600 |
| Initial publication | 41799158104 | 39889878160 |
| Accepted START | 41914912456 | 39941894528 |
| First card submit BL (F9) | 41995828320 | 40021864424 |
| STOP signal | 42001007056 | 42003463432 |
| Job 9 release entry | 43411607672 | 42439367408 |
| Last card submit BL | 43429243624 | 42453365624 |

The gap is not identical. On C1.62 a basic mode-29 preview already
returns before the recording request: F1 at 37750254864, job 8 and
6 setup at 37849692024 and 37853311856. The phase-1 comparison is
followed by the changed path; 6 and 8 release at 39050214040 and
39053397696. C1.70 has **no intervening stream setup** before mode
10 in C. Do not treat either interval as a build-independent timeout.

Both rechecks see family 1, +107=0, +AC=1, +46C=1, +46E/F=0 and
+4D8=1, and reach the changed path. F1 uses +AC=1, word +46C=1,
+4D8=1. These are measurements of **fields**, not a persistent object
identity between the mode comparison and F1. The F1 work argument
is linked to RGB initialization **before** the new IIP stream setup.
Mode 21 and mode 10 use the same extended graph template, but the
registration sequence and different working configuration contradict
continued use of the old log stream.

The first eight mode-10 refreshes have +30/+34 = 0/0. Then F9–52
/ F9–82 have 1 and ordinals 1–44 / 1–74. At every measured submit
BL check the same frame and ordinal, node 77 ops, and the stack packet
(frame[A8]+18,1,0) with a non-null slot. **1 / 60** attempts in phase 3
before STOP, **42 / 13** in phase 4 after it, **one each** in phase 6
even after the job-9 release entry. The latter is not evidence that
the stream is still registered. A pre-existing eligible frame can
reach a later callback. No claim about its enqueue result.

<a id="job-route-overlap"></a>
## C1.62 only: which stream reaches the card call during the overlap?

**O, PASS, emulated.** Same observer, N-Log and HPD withdrawal as C,
but the REC presses are at 36.086 and 36.350 s; both releases are
before acceptance. No later button press. The incomplete M pilot,
which scheduled another press at 41 s, suggested this window; it is
not the verification run. Do **not** extend this result to C1.70 or
to an arbitrary disconnected state.

If admission alone requires a fresh setup, the old mode-21 registration
will end or another builder will run before the first eligible call.
Instead O has one setup at F1 (second builder at 31846001600 ns),
and runs through F170 with the same mode, extended node 1 operations
and +AC / word +46C / +4D8 = 5 / 00010000 / 1. No mode-10 setup in O.
Admission 36454198280, accepted 36675315032, live 1688 clear
36805797888: **130.482856 ms** from acceptance to the clear. Five
CPU1 job-9 publisher entries between acceptance and STOP: one before
the clear, four afterwards, all before release and registered.

| F | Refresh ns | +30 / +34 (decimal) | Submit BL ns | Slot RAM | Live 1688 |
|---|---:|---|---:|---|---|
| 149, 150 | 36682992880, 36715354536 | 0 / 0 | none | — | 1 |
| 151 | 36750290296 | 1 / 1 | 36750819064 | C2D006F0 | 1 |
| 152 | 36783259456 | 1 / 2 | 36783814528 | C2D00760 | 1 |
| 153 | 36813961280 | 1 / 3 | 36819903928 | C2D007D0 | 0 |
| 169 | 37348752736 | 1 / 19 | 37349782240 | C2CFD4D8 | 0 |
| 170 | 37388048232 | 1 / 20 | none | — | 0 |

All these refreshes are in phase 3. **Two** calls before the clear;
**17** afterwards. Match each of the 19 calls to its ordered
preparation, refresh, RGB initializer, wait and refill by frame and
work, and check the same ordinal and slot+18 in the stack packet.
F169 starts preparation before job-9 release entry (37348172752,
S+4=1), reaches refresh and submit afterwards, then reaches the
refill gate at 37350182272 with S+4=0. F170 still has preparation,
refresh and RGB, but **no matching node-77 wait or submit**. A live
cell, frame eligibility and a submit attempt have distinct lifetimes.
None identifies pixels or proves a successful card enqueue.

**Where does mode 21 persist?** Between the clear and release, the
two selector calls at LRs 10315731 and 10321D2B show a change at the
**same pointer within each pair**. For 16 pairs, (+AC, +46C, +46E)
bytes change (5,1,0) → (5,0,1). The final pair changes
(1,1,0) → (1,0,1); the comparison at 37347027224 is followed by
the changed path (LR 103214D3). Bit 2 of +AC is now clear. This
explains why a log byte can coexist with a change away from mode 21.
Do not assign a selector pair to a specific refresh just by proximity.

**Conditional ROM mechanism.** Run 10321C76 through the original
comparison, stopping at 10321D52 (equal) or 10321D34 (changed).
Synthetic R4 history, R5 D, R7 new CFG; D+D, +1B, +1C are zero,
+29=5, phase 3, previous mode 21. History+8 points to the prior
family-1 CFG (5,00010000), new CFG has (5,1), shown as +AC and
word +46C. With history+C zero, 103218E2 copies selected new fields
including +AC to the prior block, **not** +46C. The opposite copy
at 10321CE4 → 10305F36 (2F90 bytes, with pointer handling) restores
the prior tone to the new CFG. Result (5,00010000), mode 21. Change
only new +AC to 1: (1,00010000), mode 10. Instead change only
history+C to 1: (5,1), mode 10. This reproduces the observed field
pattern, not proof of those synthetic branch inputs in O.

**STOP boundary.** After F170 the pool probe sees mode 10, then
103EED8A sees R0=4. The same key handler 10247232 that saw [0,1]
twice now gets [2,5] at 37692150416; 10247242 sees zero. The phase
probe follows, then finished at 37692604248 in phase 4. No third
modeled button press. At 10247292 the handler tests object+118:
if nonzero, [2,5] routes to 10246EB6 with R1=5; if zero it can
return without that call. The field and originating sender are not
observed. Neither the decision value nor timing alone proves the
cause of STOP. F1 of mode 29 follows at 37918559952, then jobs 8, 6.

### Reproduction and limits

Use the [stock master extraction](mipu-avc-frame-identity.md#inputs-and-method)
and pinned requirements from the repository. Read-only stage-34
observer, modeled card, DDC, sensor, clocks, MIPU, IIP and codec.
No changes to firmware, addresses, admission or producer state in
the cold guests. Use the private directories with adjacent .log
files and replay/fixture.json, not concatenated logs. The original
master hashes are below. Observer ELF SHA-256
f06b134e575180e53e8fb24ec1a679c39acb8ced64e258a45464b12e0ede71dc.
The checker verifies actual probe PCs and order against TP through the existing envelope readers.

```sh
python3 scripts/check_nikon_job_route.py C1.70 "$M170" "$P33/170W" "$P33/170X" \
  --guests "$P/170A" "$P/170B" "$P/170C1" "$P/170H1"
python3 scripts/check_nikon_job_route.py C1.62 "$M162" "$P33/162W" "$P33/162X" \
  --guests "$P/162A" "$P/162B" "$P/162C" "$P/162H1" --overlap "$P/162O"
python3 -m unittest discover -s tests -p test_nikon_job_route.py
```

Public negatives change identity, order, CPU, operation pointers,
registration evidence and slot/ordinal agreement. No guest firmware
or image data in the fixtures. Neither a stream publish entry nor a
submit BL establishes card-plane writes, a successful enqueue, AVC
consumption, effective bit depth or physical recording. **Hardware
NO-GO.** Next: distinguish the sender of [2,5] and the object+118 branch
from a parallel stop request; separately trace submitted slot data
through both plane writes and reads before reuse.

<details>
<summary>Evidence graph · streaming vs active work</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-job-route",
  "label":"Stock streaming dispatch, graph selection and frame eligibility across START",
  "anchor":"nikon-job-route",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_job_route.py","scripts/check_nikon_producer.py","scripts/run_nikon_producer.py","scripts/relink_nikon_producer.py","scripts/check_nikon_start_inheritance.py","scripts/check_nikon_route_scope.py","scripts/avc_producer_config.py","scripts/avc_w8_frame.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_mipu_image_wait.py","scripts/trace_mipu_wait.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/compare_hdmi_card.py","scripts/check_nikon_cold.py","scripts/run_nikon_ddc.py","scripts/check_nikon_lifecycle.py","scripts/run_nikon_lifecycle.py"],
  "conditions":"Offline stock Thumb slices, synthetic FHD controls and independent cold W/X and A/B/C/H1 guests, plus O on C1.62 only. Matched CPU, time, operation pointers, registration probes and submitted slot arguments.",
  "limits":"The stream is not the graph template or the recording consumer. No pixel or hardware inference from publication and submit call sites. Live 1688 and a mode-21 submit in O do not prove active RGB output or successful recording.",
  "nodes":[
    {"id":"object.nikon-job-stream","label":"Original streaming dispatcher","anchor":"job-route-stream","space":"runtime-code","addresses":{"C1.70":"0x102BD486","C1.62":"0x102BD0D2"}},
    {"id":"object.nikon-job-registration","label":"Job 9 stream record, registration word at +4","anchor":"job-route-stream","space":"runtime-ram","addresses":{"C1.70":"0xC23780C8","C1.62":"0xC2375448"}},
    {"id":"claim.nikon-job-phase","label":"In the unqualified FHD control, phase 1 changes mode 29 to 10 before phase 3 arms recording eligibility. For wide Off, mode 11 persists across the arm.","anchor":"job-route-selection","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-job-work","label":"Each W/X interval has 80 ordered frame-work associations linking the extended graph, refresh, RGB initializer, wait and refill selector calls.","anchor":"job-route-work","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-job-stream","label":"Cold wide Off uses the second job-9 builder at stream setup. The first dispatcher's zero hits do not mean IIP was bypassed.","anchor":"job-route-guest","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-job-rebuild","label":"A settled wide Off stream must be rebuilt to start submitting eligible card frames.","anchor":"job-route-guest","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-job-overlap","label":"In O, one mode-21 stream spans START. Two card submit calls precede the live 1688 clear, 17 follow. The final marked refresh has no submit.","anchor":"job-route-overlap","builds":["C1.62"],"hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-job-history","label":"A stock conditional history copy can retain tone across an Off update until the +AC change selects mode 10, without a new job 9.","anchor":"job-route-overlap","builds":["C1.62"],"hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-job-restart","label":"After loss of qualification in C, a new mode-10 job-9 stream is built before accepted START. This is not retention of the mode-21 stream.","anchor":"job-route-guest","hypothesis":"supported","evidence":["static","emulated"]}
  ],
  "edges":[
    ["exp.nikon-job-route","depends_on","exp.nikon-start-inheritance"],
    ["exp.nikon-job-route","depends_on","exp.nikon-producer"],
    ["claim.nikon-job-restart","depends_on","claim.nikon-producer-drop"],
    ["claim.nikon-job-overlap","depends_on","claim.nikon-overlap-start"],
    ["claim.nikon-job-phase","depends_on","claim.nikon-start-phase"],
    ["claim.nikon-job-phase","depends_on","claim.avc-w8-rec-fields"],
    ["claim.nikon-job-work","depends_on","claim.nikon-start-init"],
    ["claim.nikon-job-stream","depends_on","object.nikon-job-stream"],
    ["claim.nikon-job-stream","depends_on","claim.nikon-job-work"],
    ["claim.nikon-job-stream","depends_on","claim.nikon-iip-nibble-shared"],
    ["claim.nikon-job-stream","supports","question.nikon-start-job9"],
    ["claim.nikon-job-stream","refutes","claim.nikon-job-rebuild"],
    ["claim.nikon-job-overlap","depends_on","claim.nikon-job-work"],
    ["claim.nikon-job-overlap","depends_on","object.nikon-job-registration"],
    ["claim.nikon-job-overlap","supports","question.nikon-lifecycle-overlap"],
    ["claim.nikon-job-history","depends_on","claim.nikon-job-phase"],
    ["claim.nikon-job-restart","depends_on","claim.nikon-job-phase"],
    ["claim.nikon-job-restart","depends_on","object.nikon-job-registration"],
    ["claim.nikon-job-restart","depends_on","claim.nikon-job-stream"]
  ]
}
```

</details>
