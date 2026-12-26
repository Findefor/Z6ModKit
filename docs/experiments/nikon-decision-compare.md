<a id="nikon-decision-compare"></a>
# What the dispatcher actually compared

**Question.** Does the [G2 preview path](nikon-stream-cfg.md#stream-cfg-same)
reach its rebuild because the original configuration comparator returns
one, or does another caller bypass that test? If the former, a matched
input should clear the return, one discriminating field should restore
it on otherwise equal copies, and an unread byte should not matter.
A nonzero comparison alone cannot establish what the manager did.

Nikon Z6 II EG1850, offline FHD 30000/1001 STANDARD. See
[master extraction](mipu-avc-frame-identity.md#inputs-and-method);
module digests in the graph below. Hex addresses are Thumb runtime PCs
(file offsets subtract 10020000), RAM addresses or field offsets as
indicated. An odd saved link includes the Thumb bit. The model uses a
synthetic sensor, HDMI peer, image engines and AVC. Hardware **NO-GO**.

<a id="decision-compare-path"></a>
## Which caller?

**Static.** Verify each hash, both dispatcher literals and the BL
targets, rather than assuming a common relocation.

| Runtime site | C1.70 | C1.62 |
|---|---|---|
| D (H = D+80); other global base | C1868A70; C1868B70 | C18685F0; C18686F0 |
| Other BL, no partial call; excluded | 103225A6 | 10321C32 |
| Partial BL → entry | 103225F0 → 10322256 | 10321C7C → 103218E2 |
| Format helper | 103277BC | 10326E48 |
| Compare BL → entry | 10322664 → 103220A6 | 10321CF0 → 10321732 |
| Component / detail helper | 103162DE / 10319536 | 1031596A / 10318BC2 |
| Nonzero service / nested check | 103157FE / 10303BE8 | 10314E8A / 103033B0 |
| Rebuild / continue | 103226AC / 103226C6 | 10321D38 / 10321D52 |

<a id="decision-compare-pair"></a>
## C1.70 170R: continue versus rebuild

**Emulated.** Two adjacent CPU0 calls from the same cold record case,
phase 0, D+3/+4 = 21/21, live preview. These are **not** recording
comparisons or new probes inside the archived G2 log. The labels here
refer only to caller exits, not proof of graph identity or a fresh frame.

| 170R, decimal counts and log lines | Continue | Rebuild |
|---|---:|---:|
| BL line (preceding TP, ns; not an exact PC timestamp) | 817275 (36055148984) | 818489 (36089422904) |
| [H+8] / new R7 | C3C57040 / C3C60080 | C3C57040 / C3C5A040 |
| SP at caller / LR inside compare | C51C1FD0 / 10322669 | C51C1FD0 / 10322669 |
| SHA-256 prefixes, old / new | 3823e8ea4e65 / e8047c7213dc | 3823e8ea4e65 / e1cc2cf4b4e1 |
| Unequal old/new bytes at each snapshot | 66 | 64 |
| First byte difference / second | +63: 06/0B; +B0: 1/0 | +63: 06/0B; +B0: 1/0 |
| First unequal byte *read by compare* | none | **+D4: 04/06** |
| Compared instructions / data loads excluding stack and ROM | 186 / 69 | 192 / 71 |
| Return / caller test | 0 / selector 21 equals D+3 | 1 / service 1 |
| Actual destination | 103226C6 | 103226AC |

The old block is byte-identical across calls. Between the two new
blocks, the first difference is +D4. D itself changes at +60 and +64;
neither is read by this comparator. C3C5A040 had already been used
at line 814974; bind R0/R1, H+8, SP, LR and all four same-call
snapshots, not the address alone. Both 2F90-byte blocks are disjoint.
For example +2BE8 points at different locations (C3C59FD0 versus
C3C63010 or C3C5CFD0); neither the field nor its target is used here.
All non-stack data reads outside ROM resolve directly to the two CFGs
or D. +AC=5, +46C word=00010000h in all four blocks.

### No merge on either preview path

The first 149 sampled PCs through the compare BL agree. 103225F0
calls the partial helper with **old, new**. Its possible stores include
1032228C (new +AC → old +AC) and 103222A6 (new +D4..+F3 → old);
neither runs. The following branches are common to both calls. Hex
values, byte FF mask unless noted; each named PC is the branch.

| Test and operands | Observed successor(s) |
|---|---|
| 1032226A D+D=0; 2274 D+29=0 vs 5; 227A old+0=1 vs 1; 2348 new+0=1 vs 1 | 10322270, 2276, 2344, 234A |
| 1032781E/24 old/new +4D5 each 1 vs 2; 7834 +4D6 4/4; 783E +4D4 4/4 | 10327820, 7826, 7838, 784E |
| 10327850/52 old/new +AC bit 2 (mask 04) each 1 vs 0; 785C/62 +478 words each 0 vs 0; 7868 +2CCE 20/20 | 10327852, 7854, 7862, 7866, 788C |
| 10322352 format result 0; 2388 lock return 1 vs 1 (both words); 2398 D+14=0 vs 3; 23AA D+15=0 | 10322378, 238A, 23A6, 23C6 |
| 103223CA/D2 D+1B/+1C each 0 vs 0 | 103223CC, 233E → return 0 |
| 103225FE H+C word=0; 2618/1C D+1B/+1C each 0 vs 1; 261E partial return 0; 262C pending word 0 | 1032260E, 261A, 261E, 2628, 265C |

The component helper in the format test takes the same 103162EC–10316326
branches listed below. Both H+C and H+10 are zero. Neither full transfer
(10322646 new → old, 10322658 old → new) runs. Both CFGs remain unchanged
from 103225F0 through 103225F4, 10322664 and 10322668. This differs
from the [C1.62 recording merge](nikon-stream-cfg.md#stream-cfg-merge).

<a id="decision-compare-predicates"></a>
### Every executed predicate inside 103220A6 and its callees

**Emulated.** Hex operands (old/new for a plain offset) and next PC.
T = taken, N = fall-through. Full-width masks FF, FFFF, FFFFFFFF for
8, 16, 32 bits respectively. The CLI also emits the separate flag-setting
PC, each load PC, base, offset, width and value. The detail helper runs
twice at the same PCs, first on old and then on new.

| Branch | Input | Bits | Continue | Rebuild |
|---|---|---:|---|---|
| 103220BE bne | +0 | 8 | 1/1 → 103220C0 (N) | 1/1 → 103220C0 (N) |
| 103220C6 bne | +1 | 8 | 0/0 → 103220C8 (N) | 0/0 → 103220C8 (N) |
| 103220CE bne | +c | 8 | 0/0 → 103220D0 (N) | 0/0 → 103220D0 (N) |
| 103220DA bne | +4d4 | 8 | 4/4 → 103220DC (N) | 4/4 → 103220DC (N) |
| 103220E6 bne | +1689 | 8 | 0/0 → 103220E8 (N) | 0/0 → 103220E8 (N) |
| 103220F2 beq | +124 | 32 | 0/0 → 103220F6 (T) | 0/0 → 103220F6 (T) |
| 103162EC bne | +540 | 16 | 1/1 → 103162EE (N) | 1/1 → 103162EE (N) |
| 103162F4 beq | +54c | 32 | 0/0 → 103162F8 (T) | 0/0 → 103162F8 (T) |
| 103162FE bne | +50a | 8 | 80/80 → 10316300 (N) | 80/80 → 10316300 (N) |
| 10316306 bne | +50b | 8 | 80/80 → 10316308 (N) | 80/80 → 10316308 (N) |
| 1031630E bne | +50f | 8 | 80/80 → 10316310 (N) | 80/80 → 10316310 (N) |
| 10316316 bne | +50c | 8 | 80/80 → 10316318 (N) | 80/80 → 10316318 (N) |
| 1031631E bne | +50d | 8 | 80/80 → 10316320 (N) | 80/80 → 10316320 (N) |
| 10316326 beq | +50e | 8 | 80/80 → 1031632A (T) | 80/80 → 1031632A (T) |
| 10322102 cbz | r0 / #0 | 32 | 0/0 → 10322106 (T) | 0/0 → 10322106 (T) |
| 10322110 bne | +7e4 | 8 | 0/0 → 10322112 (N) | 0/0 → 10322112 (N) |
| 1032211C beq | +7e5 | 8 | 1/1 → 10322120 (T) | 1/1 → 10322120 (T) |
| 10322122 cbnz | new+0 / #0 | 8 | 1/0 → 10322142 (T) | 1/0 → 10322142 (T) |
| 10322146 bne | old+0 / #1 | 8 | 1/1 → 10322148 (N) | 1/1 → 10322148 (N) |
| 1032214C cbz | new+107 / #0 | 8 | 0/0 → 10322156 (T) | 0/0 → 10322156 (T) |
| 10322160 bne | +4d5 | 8 | 1/1 → 10322162 (N) | 1/1 → 10322162 (N) |
| 1032216C bne | +4d6 | 8 | 4/4 → 1032216E (N) | 4/4 → 1032216E (N) |
| 10319538 beq | r0 / #0 | 32 | C3C57040/0 → 1031953A (N) | C3C57040/0 → 1031953A (N) |
| 10319540 beq | old+4ed / #1 | 8 | 0/1 → 10319542 (N) | 0/1 → 10319542 (N) |
| 1031954C bne | old+0 / #1 | 8 | 1/1 → 1031954E (N) | 1/1 → 1031954E (N) |
| 10319554 bne | old+4d5 / #2 | 8 | 1/2 → 1031956A (T) | 1/2 → 1031956A (T) |
| 1031956C bne | old+471 / #1 | 8 | 0/1 → 10319570 (T) | 0/1 → 10319570 (T) |
| 10319538 beq | r0 / #0 | 32 | C3C60080/0 → 1031953A (N) | C3C5A040/0 → 1031953A (N) |
| 10319540 beq | new+4ed / #1 | 8 | 0/1 → 10319542 (N) | 0/1 → 10319542 (N) |
| 1031954C bne | new+0 / #1 | 8 | 1/1 → 1031954E (N) | 1/1 → 1031954E (N) |
| 10319554 bne | new+4d5 / #2 | 8 | 1/2 → 1031956A (T) | 1/2 → 1031956A (T) |
| 1031956C bne | new+471 / #1 | 8 | 0/1 → 10319570 (T) | 0/1 → 10319570 (T) |
| 10322194 bne | r7 / r0 | 32 | 0/0 → 10322196 (N) | 0/0 → 10322196 (N) |
| 103221A0 beq | +165c | 8 | 0/0 → 103221A4 (T) | 0/0 → 103221A4 (T) |
| 103221AE bne | +46e | 8 | 1/1 → 103221B0 (N) | 1/1 → 103221B0 (N) |
| 103221BA beq | +46f | 8 | 0/0 → 103221BE (T) | 0/0 → 103221BE (T) |
| 103221C4 bne | D+12 / #1 | 8 | 0/1 → 103221D4 (T) | 0/1 → 103221D4 (T) |
| 103221DE beq | +d4 | 8 | 4/4 → 103221E2 (T) | 4/6 → 103221E0 (N) |
| 103221EC beq | +4ec | 8 | 0/0 → 103221F0 (T) | 0/0 → 103221F0 (T) |
| 103221FA beq | D+30 / D+2f | 8 | 0/0 → 103221FE (T) | 0/0 → 103221FE (T) |
| 10322204 bne | D+1c / #7 | 8 | 0/7 → 1032220C (T) | 0/7 → 1032220C (T) |
| 10322212 beq | +38 | 32 | 0/0 → 10322216 (T) | 0/0 → 10322216 (T) |
| 10322220 bne | +16c0 | 8 | 0/0 → 10322222 (N) | 0/0 → 10322222 (N) |
| 1032222C bne | +16c1 | 8 | 6/6 → 1032222E (N) | 6/6 → 1032222E (N) |
| 10322238 beq | +16c2 | 8 | 6/6 → 1032223E (T) | 6/6 → 1032223E (T) |
| 1032223E cbz | r6 / #0 | 32 | 0/0 → 10322250 (T) | 1/0 → 10322240 (N) |
| 10322242 cbz | D+148 / #0 | 32 | — | 0/0 → 10322246 (T) |
| 1032224C bne | D+29 / #5 | 8 | — | 0/5 → 10322250 (T) |

**First decision-changing branch.** 103221D4 and D8 load bytes into
R1/R2. 103221DC compares them. At **103221DE** equality skips the
only observed set of R6; inequality executes 103221E0. Neither
D+148 word nor D+29 byte subsequently clears it. 10322250 returns
that bit. The disassembly on C1.62 gives loads 10321860/64, compare
10321868, branch 1032186A, set 1032186C.

**Caller, C1.70.** At 10322668 the zero arm goes to 10322698;
1032269A returns 21. 103226A2 compares 21/21, goes to 103226C6.
On the nonzero arm 10322668 → 1032266A. 10322670 calls the
service with the new CFG. 10315818 tests 4 vs 7 → 1031581A;
10303BF4/F6 sees byte 4 vs 4 → 10303BF8 (the scan is skipped).
10315828 receives 1, 1031582A falls through to 1031582C;
10315834 takes zero to 10315848, returning 1 at 1031584A.
10322674 therefore falls through to 10322676. D+1C byte 0 vs
7 at 1032267A takes 10322680, copies D+3 to D+4 and branches
**10322684 → 103226AC**. Except for the noted bytes these are
full-register tests. This directly supports the path previously
inferred in G2 for this separate repeat. It does not show that the
service must return one in other states.

<a id="decision-compare-controls"></a>
## Is +D4 enough?

**Emulated · supported in the original comparator, not sufficient
evidence of a manager or file outcome.** Unicorn runs the pinned
Thumb function and helpers unmodified, with no stubs. Private copies
at the sampled addresses, sampled R0–R14 and 17Ch of D, empty scratch
stack, no peripherals. The complete PC and R0–R14 sequences, result
and CFG contents after return agree with both 170R observations.
No guest was edited. The unused-byte control XORs one bit of new
+2F8F, checks that byte was unread and requires identical execution.

| Inputs | Baseline | New +D4=4 | New +D4=6 | Unread byte only | New identical to old |
|---|---:|---:|---:|---:|---:|
| 170R continue | 0 | 0 | 1 | 0 | 0 |
| 170R rebuild | 1 | 0 | 1 | 1 | 0 |
| Synthetic, each master | 1 | 0 | 1 | 1 | 0 |

For the rebuild, matching +D4 alone clears the return. Introducing
just the 6 on an otherwise equal pair restores 1. The synthetic
inputs set both mode bytes to 21, CFG[0]=1, +AC=5, +46E=1,
+4D4..8=4,1,4,4,1 and +D4=4/6, all other compared state zero.
No cross-build RAM snapshot is needed. **PASS** on C1.70 and
C1.62 for this isolated control; **PASS** on C1.70 for the
two complete guest comparisons. A C1.62 preview event is not
inferred from matching instruction behavior.

<a id="decision-compare-record"></a>
## C1.62 162R: why the same +D4 update survives REC

**Emulated · PASS · supported.** The preview explanation alone does **not**
explain the [O recording exit](nikon-stream-cfg.md#stream-cfg-merge).
Here the first post-clear candidate does contain 6 instead of 4. But
the dispatcher **updates the prior block before comparing**. The first
phase-3 comparison below is the control immediately before that change.
The others are post-clear calls 1, 16 and 17. All belong to 162R only.

| First BL line | New CFG | +D4 old/new before → at compare | +AC old/new before → at compare | Partial / compare / selected mode (decimal) |
|---:|---|---|---|---|
| 625710 | C3C60080 | 4/4 → 4/4 | 5/5 → 5/5 | 0 / 0 / 21 |
| 627682 | C3C5A040 | **4/6 → 6/6** | 5/5 → 5/5 | 1 / 0 / 21 |
| 646907 | C3C5A040 | 6/6 → 6/6 | 5/5 → 5/5 | 1 / 0 / 21 |
| 648479 | C3C5D040 | 6/6 → 6/6 | **5/1 → 1/1** | 1 / 0 / 10 |

**Why the partial copy runs even though D+29=0.** At 10321900
the shortcut for 5 is *not* taken. For both CFG[0] bytes equal to 1,
103219DA calls 10326E48. Its component check 1031596A compares
+540 (16 bits), +54C (32), +50A (8) then **+50B (8)**. At
10315990/92 the control sees 80/80h; the three post-clear calls see
80/8Ch and branch to 103159B4. The helper returns one at 10326EA6.
At 10326EDE, old and new +AC bit 2 are 1/1, 1/1 and 1/0; only the last
takes 10326EE4, setting an already positive result. +D4 is not read.

* Control: 103219DE sees zero → 10321A04. D+14=0 and D+15=0,
  no transfer, despite phase 3. **Phase alone is not sufficient.**
* Three post-clear calls: 103219DE sees one → 103219E0.
  D+14 byte zero takes 103219E6 → 103219F4. 1031F10A returns zero
  at 103219F8; 103219FA falls through to 103219FC. The D+12 byte
  is 3, unsigned ≥2, so 10321A00 takes 10321910. Neither a forced
  state nor a positive service return is needed on this path.
* 10321918 writes new +AC into prior C3C57040; 10321932 copies
  20h bytes starting at new +D4 to prior +D4. Check every partial
  range against the complete prior and candidate snapshots: 21, 0,
  1 old bytes change respectively, no new bytes change. A copy need
  not produce a difference. All three exclude +46C and +50B..+50D.
* 10321C80 returns 1. D+1B/+1C and D+D are zero; 10321CB2 goes to
  10321CD8. H+C is **observed** zero at 10321CDC, not just inferred.
  10321CE4 calls 10305F36(prior,new); after the reverse copy the new
  tone word is 00010000h instead of 1. The block matches the updated
  prior except for the preserved destination pointer byte at +2BE9
  (wrapper saves +2BE4/+2BE8). The isolated comparison never reads it.
* All three 10321732 executions match the guest PC and R0–R14 at
  every instruction (186 each). All 46 predicates follow the equal
  route, including +D4=6/6 at 10321868 → 1032186A → 1032186E.
  10321CF4 takes 10321D24; no nonzero service path. In the last call
  10321D2C compares 21 against 10. 10321D2E falls through, 10321D32
  writes 10 to D+3 and 10321D38 takes the rebuild path.

**Isolated controls on the three actual pairs.** At the *format*
helper, matching +50B alone still returns 1. Each of +50B/C/D
(80h → 8C/88/84h respectively) suffices on an otherwise equal pair.
Matching all three on the actual inputs yields 0/0/1; also matching
+AC yields 0/0/0. At the *main comparison*, changing only the effective
new +D4 from 6 back to 4 yields 1/1/1 against prior 6. Thus equality,
not the absolute value 4 or 6, matters. At the *selector*, toggling
only +AC bit 2 yields 10/10/21 instead of 21/21/10. Changing +D4
or the unread +2F8F leaves both format and selector paths unchanged.

**Static / emulated limits.** Format-helper execution is matched in
full. For 103150B8 only the guest prefix through 10315130 and caller
return are checked against the isolated selector. In the isolated
tail, 10314F20 branches on bit 2 of +AC: set takes the +46E test
leading to 1031503E; clear branches via 10315002 → 10315088,
where phase 3 qualifies, then +4D8=1, +4D6=4 and +4D4=4 lead to
1031506A **without testing +46E**. These tail PCs are not additional
guest probes. The earlier component bytes have a static candidate:
10354A54/10354AC4 pass CFG+4F0 to 103541F2, and 1035421C →
103D8366 copies 2A4h bytes from C298DF7C at 103D8382, placing
C298DF97 at +50B. +50C/D have possible later stores at 10315622/3E.
The final producer of this component block was not sampled; the
field-level result does not assign a physical meaning to the bytes.

## Reproduction and limits

Base 32563a70 plus this change and the stage 36 DC36/CF36 observer,
pinned Capstone 5.0.9 and Unicorn 2.1.4. 170R: cold drop, same_pair,
10-bit HDMI request, N-Log, end 48 s. Private log SHA-256
`79d740c7edc45c860f44c3cb3adea5bb2666793e862d7024ecd4dc596fc1ac01`.
162R: cold drop, single_162, same output request, end 48 s. Private log SHA-256
`492340d20b45ff21c5354fdc1a25c14555c511d7390c4ec14bf023b439c50fc4`.
Use the recorded lines only with their exact logs. Omit the line filters
and pair option to list calls in another run. This script checks the
comparison, not the provenance of a whole guest or its file.

```sh
python3 scripts/trace_nikon_decision.py C1.70 "$M170" "$stage/170R.log" \
  --preview-pair --line 817275 --line 818489
python3 scripts/trace_nikon_decision.py C1.62 "$M162" "$stage/162R.log" --line 625710
python3 scripts/trace_nikon_decision.py C1.62 "$M162" "$stage/162R.log" \
  --record --line 627682 --line 646907 --line 648479
python3 scripts/trace_nikon_decision.py C1.70 "$M170"
python3 scripts/trace_nikon_decision.py C1.62 "$M162"
python3 -m unittest discover -s tests -p test_nikon_decision_compare.py
```

**Next boundary:** bind the pre-merge +50B change to a sampled producer.
A changed byte cannot by itself identify an HDMI event, ongoing job
registration, the next running mode or an AVC consumer.

<details>
<summary>Evidence graph · configuration comparator</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-decision-compare",
  "label":"Which comparison changes the preview caller exit?",
  "anchor":"nikon-decision-compare",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/trace_nikon_decision.py","scripts/analyze_frame_producer.py","scripts/check_nikon_producer.py"],
  "conditions":"Isolated Thumb comparison on both masters. Cold FHD STANDARD withdrawal: C1.70 170R preview and C1.62 162R recording, not the same phase.",
  "limits":"The caller exit is not proof of graph identity, fresh frames or recording. No inference of a C1.62 preview event from synthetic controls.",
  "nodes":[
    {"id":"object.nikon-decision-compare","label":"Original configuration comparison","anchor":"decision-compare-path","space":"runtime-code","addresses":{"C1.70":"0x103220A6","C1.62":"0x10321732"}},
    {"id":"claim.nikon-decision-d4","label":"An isolated new +D4 change from 4 to 6 suffices for comparison result one on the matched synthetic inputs.","anchor":"decision-compare-controls","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-decision-record","label":"In 162R the phase-three merge carries +D4 into history before comparison. The later +AC change selects mode 10 despite restored tone.","anchor":"decision-compare-record","builds":["C1.62"],"evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-decision-branch","label":"In 170R preview +D4 is the first differing predicate. The service accepts the rebuild while the mode byte stays 21.","anchor":"decision-compare-pair","builds":["C1.70"],"evidence":["static","emulated"],"hypothesis":"supported"}
  ],
  "edges":[
    ["exp.nikon-decision-compare","depends_on","exp.nikon-stream-cfg"],
    ["claim.nikon-decision-d4","depends_on","object.nikon-decision-compare"],
    ["claim.nikon-decision-record","depends_on","claim.nikon-decision-d4"],
    ["claim.nikon-decision-record","supports","claim.nikon-stream-merge"],
    ["claim.nikon-decision-branch","depends_on","claim.nikon-decision-d4"],
    ["claim.nikon-decision-branch","supports","claim.nikon-stream-same"]
  ]
}
```

</details>
