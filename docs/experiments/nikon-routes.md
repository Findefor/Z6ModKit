<a id="nikon-routes"></a>
# Which normal input preserves the original log producer across START?

Stage 39 · offline only · original EG1850 instructions, synthesized sink
and saved settings, passive observation. **No two visible N-Log images.**
The strongest new distinction on C1.70 is between surviving **intent**
and surviving **START**. On C1.62 changing the saved choice itself
changes which side of the button the property event lands on.

Predictions before cold execution:

* [A](nikon-output.md): replace saved 0 by 1, keep the panel fixed.
  Expect a real change, not the false positive from 2. Test the captured
  flag and a separate status before attributing protection to a switch.
* [B](nikon-display.md#display-rate): keep the camera setting, swap only
  the receiver. A negotiated 32 should eliminate the **rate** difference.
  No prediction of equal color or a working recording follows from this.
  The first 30p control isolated the rate test, unlike 24p; therefore run
  the same sink contrast at 30p. Verify in the C1.62 R schedule.
* [C](nikon-reroute.md): if a new graph can take over, require an applied
  log profile and fresh, owned Y and C planes at the **actual read**. Off
  H is positive for publication, negative for color. Stop at replacement
  color, loss of W1 or publication. Never splice footage or event ledgers.

<a id="routes-choice"></a>
## A · From saved word to consumed command

**Static + emulated.** See the [complete switch](nikon-output.md#output-cycle)
for the descriptor, five values, both force predicates, writers, and
requests 0, 3 and 4. A0 → A1 → A0r is three fresh starts from the same
factory input, changing only the 0100 journal word, not a physical UI
cycle. R0 → R1 checks the same contrast in the previous 162R schedule.
No live setting, GPIO, command or property override. Saved panel byte
2 and config byte 0 at the decisions. No claim about panel angle or
which finder priority a numeric option denotes.

| Saved / builds | Connected request 3 | Low 3300 request 4 | Verified removal of 04 |
|---|---|---|---|
| 0 / both | +4=0, first true, 2→2 | predicates 0/1, +4=0, 2→2, return 0 | late 2, 5→1 |
| 1 / both | +4=0, first true, 1→2 | predicates 0/0, +4=1, 2→1, change 1 | synchronous 3, 5→4→0 |

On the changed withdrawal the +1 getter returns 0. At 10542A50 /
1053EED8 the byte is **already 1** but R6 is still zero. The second
status is 2, not +4=1. The sender reads 3300 low, passes (1,1,0) and
puts 3 on the stack. CPU1 callback → CPU0 packet → update → both
template stores → readback. The synchronous call returns 1. In both
guests the next low read and the call with argument 2 at 10542A98 /
1053EF20 are observed. **No following return site through 48 s**, hence
no evidence of the later class reconciliation or a final caller return
on this withdrawal. No second late disable required. This is not a
diagnosis of why that callee did not return. Do not import the extra
class-1 send from [isolated postwork](nikon-output.md#output-return).
The registration can still be present at the switch but be gone at the
actual store. In A1 and R1 the rate comparison has already requested
teardown before the composite mask is consumed.

<a id="routes-vic"></a>
## B · Announced, negotiated, written and compared are different

C1.70 matcher at 10657D00 (file 637D00): the **outer** loop walks
priority words, the inner loop walks twenty descriptor pointers and
skips disabled entries. On copies with the 24p list at 1093B594,
no enabled entry exhausts 16 positions; 34 alone matches index 8;
32 alone or both match index 0. With FHD30 the observed priority list
is 1093B214: 34 at index 0, 32 at 9. With **both** entries enabled
on copies, the original 30p matchers on both builds select 34, not 32;
with 32 alone both select 32. This is the advertised-but-not-selected
negative control, not a dual-VIC cold guest. These indices are **not**
EDID offsets.
The sink contrast changes CTA byte 133 (decimal) and checksum 255 only.
Rebuilding 34 without new observation sites reproduces the pinned
display ELF and HDMI object byte for byte.

At 10657D1E / 1065AA6E check enabled descriptor and actual equal
values; 10657D7C / 1065AACC and 1063A336 / 1063E85E carry the result.
Check **again** at the connected 3300 caller 10632BCA / 1063482E,
conversion 1063A38E / 1063E8B6 and template setter. The fallback skips
this conversion. Check candidate and history separately. No relaxation
of the original 170F rate validator.

| C1.70 | Camera / counted RAW in (32,36) s | Actual VIC → nominal | Prior → new D4 | First comparison setting R6 |
|---|---|---|---|---|
| F34 | 24 / 96 | 34 → 30 | 4→6 | component, 46E, D4 |
| F32 | 24 / 96 | 32 → 24 | 6→6 | component, 46E |
| A0, A0r | 30 / 120 | 34 → 30 | 4→6 | D4 only |
| A1 | 30 / 65 | 34 → 30 | 4→6 | D4 only |
| V32 | 30 / 120 | 32 → 24 | 6→6 | component, 46E |

SIF periods 41699444/41712500 or 33356944/33370000 ns respectively;
the saved choice changes startup timing, **not** a measured rate from
30 to 65/4. The last connected N-Log upload begins at 33.822027296
in A1 versus 31.820934056 in A0. The later upload on its own does not
explain the entire startup interval.

**Isolated original comparator** 103220A6 / file 3020A6 and 10321732 /
301732. Match the complete observed instruction and register sequence
before changing one byte on copies. In A0/A1 first comparison, introducing
D4 alone gives 1; matching it gives 0. In F34 matching D4 still gives 1.
In F32 and V32 there is no 103221E0 set. 10322104 and 103221BC still set
the result. Independently introduce each changed byte 50B, 50C, 50D or
46E into an otherwise equal pair: **each suffices**. Matching all five
fields on the measured blocks gives zero, changing the unused last byte
does nothing. This does not claim each byte is read on a short circuit.

<a id="routes-components"></a>
## B · Why waiting for the lane is already too late

**New producer observations** (Thumb PCs C1.70 / C1.62, base 10020000h;
subtract that base for other file offsets). The special movie component
copy at 103D9424 / 103D85F4 (file 3B9424 / 3B85F4) has count 18
decimal, R1=R4+2 at 119F0932 / 119D7FE2, and writes 80 80 80 80
to C2990C56 / C298DF96. In the later STANDARD branch the E01 request
at 103D8F9A / 103D816A supplies the stack slot. The result at
103D8FA4 / 103D8174 selects slot 33h. At 103D8EAC / 103D807C the
18-byte copy from stack+1A replaces the **movie** cache with
80 8C 88 84 (first four bytes); read back immediately. Reject the
nearby photo destination carrying 80 90 88 84.

CPU0 sees +174=1 at 1035514A / 1035420E. The 2A4h transfer at
103D91B2 / 103D8382 to new+4F0 carries movie+1A to CFG+50A.
Read back at return and 10355A04 / 10354AC8. At 10315F70 /
103155FC the +68C control is zero; no later +50C/D stores in
the observed path. Verify all three bytes again at the actual comparison
input. Independent +46C and +46E stores at 10355838/4A and
103548FC/490E supply 1 and 0 for the same candidate. This is a
**candidate**, not evidence that the hardware has already consumed it.

* A0, A0r, A1 and R1 encounter the first rate-only change in preview.
  The next component contrast comes in phase 1. In V32 on C1.70 the
  fresh ordinary candidate arrives in phase **0**, even though +AC is
  still 5. Format returns 1 (10322352), D+14=0, service result 0
  (1032236C), phase <2 (10322374). No new-to-history transfer. The
  service after the unequal comparison accepts a rebuild. The outgoing
  producer is lost **22.846640 ms after intent**, before the lane clears
  or START is accepted. RGB upload switches to Off at 37.826385320.
  Phase 2 inheritance is seen later on **mode 10**; it is not a rescue.
* R0 phase 3: see [directions and ranges](nikon-stream-cfg.md) and
  [complete comparison](nikon-decision-compare.md#decision-compare-record).
  The 17 fresh STANDARD candidates would all compare unequal in isolated
  replays of the **pre-merge** pairs. Actual partial transfer carries
  D4 (initially 4→6) and AC into history, but excludes 46E and 50B–D.
  The reverse copy restores log parameters. All 17 real comparisons
  return zero; 16 select 21. Last AC 5→1, selected 10. Only an **active**
  example on C1.62, not a way to enter it on C1.70.
* 162V32 confirms 30p selection of 32 (index 9, table 10938684) and
  6→6. The same schedule **does not reproduce** the active R0 overlap.
  Here the display has already consumed late 2 before intent. The
  phase-0 comparison sees AC 5→1, 46E 1→0 and the STANDARD difference;
  result 1 at 10321790 and 10321848, not the D4 set. Losing the lane
  first is therefore not a universal ordering. The original registration
  survives intent on both V32 boots, but neither START.
  On both, F132/F133 refresh after the old stream-end marker; neither
  is a new F1 or a new registration. The next F1 has mode 10.

<a id="routes-record"></a>
## Button, upper gate, file and limits

Guest seconds, rounded. Lower test is shown as verdict(s); an extra key
does not imply another test. Upper is the second check, commit and admit
for the phase-2 request, not the first key. All listed upper checks
admit; show the time of admit. 3300 publication is distinct from HPD
at 36 s. 1688 is the live clear, **not** an RGB observation.

| Guest | 3300 / 1688 | Lower | Intent | Upper | START | Old 9 end | MOV |
|---|---|---|---|---|---|---|---|
| 170F34 | 36.066017 / 36.069875 | 1 | 36.103520 | 39.709426 | 39.933065 | 36.078988 | BLOCKED |
| 170F32 | 36.066922 / 36.070897 | 1 | 36.105479 | 39.709607 | 39.931002 | 36.079101 | BLOCKED |
| 170A0, A0r | 36.083583 / 36.089657 | 1 | 36.099641 | 39.602484 | 39.828068 | 36.090362 | BLOCKED |
| 170A1 | 36.082592 / 36.091547 | 1 | 36.099148 | 39.601877 | 39.829887 | 36.089647 | BLOCKED |
| 170V32 | 36.083784 / 36.098452 | 1 | 36.100243 | 37.725785 | 37.945485 | 36.123090 | BLOCKED |
| 162R0 | 36.125184 / 36.805798 | 0,1 | 36.369201 | 36.454198 | 36.675315 | 37.348173 | PASS |
| 162R1 | 36.073004 / 36.079712 | 1 | 36.090761 | 39.602108 | 39.823679 | 36.081746 | BLOCKED |
| 162V32 | 36.073480 / 36.081748 | 1 | 36.091783 | 39.717661 | 39.939244 | 36.114328 | BLOCKED |

A1 and 170V32 have live **and** cached tone 1 at the accepted lower
test, both zero by the upper decision. A0 and 162V32 have live 0, cached 1 at
the lower test. R1 is **not** an active version of A1: the identical
wire schedule no longer reaches the old R0 window. No inference that
the choice alone changes the REC predicate. Separate task timing matters.
All guests reached 48 s, paused and exited 0/0. BLOCKED means no
confirmed guest close there. The changed-output and V32 preview
failures are not encoder rejections. Fresh mode-10 refreshes and Off
uploads precede the reads. The pilot has separate earlier RGB evidence,
not a new RGB capture. The 24p read indices are 0 and 12, not 0 and 15.

[C · other owners and the two real submit families](nikon-reroute.md)
tests accepted copies, both planes, tone and exposure independently.
[Reference 162R](nikon-panel.md#panel-record), log prefix 7c74a70e7a0a:
one verified post-START FE155 at PX0; 33.437 ms old, not newest.
PX15 blank despite packet 18 acceptance. Separately only 19 of 19–21
pops succeeds, state 7 before PX15, ring 16 not staged. Worker error
and internal [2,5] precede STOP (not a third user press). FAT, VCL and
decode with/without edits: 15 coded, 14 shown, 13 repeats after first
visible, 24024 stereo PCM frames, both coded tracks 0.5005 s. Off H
on both: 30/29, two sources. No new positive pair, no reason to extend
to a third group. The guest runs Nikon control, packet processing, MOV
writer and filesystem. Synthetic scene, image processing, AVC High
8-bit 4:2:0 and card are modeled. Neither W8 pitch nor 10-bit HDMI
proves physical encoder precision. Hardware NO-GO.

<a id="routes-controls"></a>
## Reproduce the contrast, not an outcome

C1.70 is the exploratory master, C1.62 the verification. Full master hashes
below, runtime addresses above. Follow [storage admission](../research-storage.md)
on the host, stage routes39. From the pinned display environment, use the
[existing relink](nikon-display.md) with `relink_nikon_routes.py control`,
then modes 34, 32, source, source32 in independent scratch builds (2 GiB).
Check control identity and object differences before use. The latter pair
adds passive upstream sites, not changes to the selector. No GDB stops
added. Replay with a **fresh** output folder and device fixtures; inner
commands inside admission, not instructions to edit a reference:

```sh
# F34/F32 use 34/32, input 6, saved 0. A/R use source, 4, saved 0/1.
# V32 uses source32, 4, saved 0. C1.70 cfg/same_pair; C1.62 wire/single_162.
# Set the pinned master, vendor, QEMU, LAB_LANE, LAB_STREAM, LAB_DUE=37600,
# LAB_OWNER=LAB_BARS=LAB_BYTES=LAB_QMP_BARRIER=1, FHD_INPUT, SAVED_OUTPUT.
set -o pipefail
python3 scripts/run_nikon_routes.py capture "$build" "$master" "$vendor" "$scratch/replay" \
  --arm drop --tone nlog --observer rec --depth 10 --schedule "$schedule" --end-at 48 \
  2>&1 | python3 scripts/collect_nikon_routes.py "$fresh"
# Recheck the sealed compact set, not any other movie:
python3 scripts/check_nikon_routes.py C1.70 "$master170" "$routes"
python3 scripts/check_nikon_routes.py C1.62 "$master162" "$routes"
```

The filter hashes common DC36/DH36, EV37, SC35, IN35, VC35, IF35 records
in order and retains the branch window [35.9,37.8) plus targeted witnesses.
F34 pilot lacks LN and RGB33. No full frame/input dump. Reserve 7 GiB per
guest including the mandatory transient row output from this pinned byte
observer; use explicit full reason for this scratch stream. Seal via
research_artifacts before accepting scratch. Keep each fixture, stream
schedule, events, DDC and run ledgers and actual observations together.
The expected log hashes identify **these** observations only. Fresh
runs require their own provenance; no using saved hashes as pixel proof.

**Observer and repeat controls.** 170F34 reproduces 1,085,502 common
records; 162R0 reproduces 931,883 and the exact closed MOV. For both,
TP/PX, events, run and DDC (excluding added 0100 field) match the
originals. A0r matches 170C on these last four checks. A0 matches the
withdrawal and both initial read windows, but TP/PX record 20,415
differs at 41.726794616 vs 41.726814784 s. A0 and A0r therefore
**do not** prove complete determinism. Preserve the earlier
[170C1 changed order](nikon-panel.md#panel-replay). The full plane
proof belongs to 162R, not a reconstruction from new compact observations.

**Next discriminator:** trace the scheduling of the original profile
reload versus the phase transition in the C1.70 30p VIC32 contrast.
Is there a normal entry to phase ≥2 before the first STANDARD candidate,
with service and D+14 allowing the reverse copy and the display bit
still set? Test this order first; matching rate or delaying one output
alone does not protect the color.

<details>
<summary>Evidence graph · saved choice, negotiated sink and actual comparison</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-routes",
  "label":"Which ordinary inputs preserve the stock log producer past intent and START?",
  "anchor":"nikon-routes",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_routes.py","scripts/run_nikon_routes.py","scripts/collect_nikon_routes.py","scripts/relink_nikon_routes.py","scripts/trace_nikon_decision.py","scripts/check_nikon_decision_graph.py","scripts/check_nikon_stream_order.py","scripts/check_nikon_producer.py","scripts/check_nikon_lifecycle.py","scripts/run_nikon_ddc.py","scripts/relink_nikon_display.py"],
  "conditions":"Isolated matcher and comparator; fixed panel cold journal or sink contrasts, 36 s withdrawal, separate preview and active tests. PASS is a mechanism recheck, not a recording verdict.",
  "limits":"Only the listed offline inputs. New compact traces do not replace original plane evidence. No physical control mapping, hardware support or continuous log result.",
  "nodes":[
    {"id":"object.nikon-routes-match","label":"Original HDMI priority match","anchor":"routes-vic","space":"runtime-code","addresses":{"C1.70":"0x10657D1E","C1.62":"0x1065AA6E"}},
    {"id":"claim.nikon-routes-early","label":"At fixed panel, saved one changes 2 to 1 after withdrawal and consumes mask three; saved zero instead consumes late two.","anchor":"routes-choice","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-routes-vic","label":"With only VIC 32 in the receiver block, both 24p and 30p camera requests actually select 32 and match fallback 6.","builds":["C1.70"],"anchor":"routes-vic","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-routes-priority","label":"With both descriptors enabled on copies, the FHD30 matcher chooses 34; 32 alone matches at index nine.","anchor":"routes-vic","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-routes-verify","label":"The 30p C1.62 VIC 32 verification reaches intent before teardown, but the lane clears before intent and the first mismatch remains in phase zero.","builds":["C1.62"],"anchor":"routes-components","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-routes-owner","label":"The movie STANDARD cache, not the adjacent photo cache, supplies candidate 50B through 50D before the partial decision.","anchor":"routes-components","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-routes-intent","label":"30p VIC 32 keeps the original producer through intent but not START; component and 46E differ before lane loss.","builds":["C1.70"],"anchor":"routes-components","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-routes-pair","label":"The tested saved-output and sink contrasts establish two distinct visible post-START N-Log sources in one closed MOV.","anchor":"routes-record","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-routes-phase","label":"Can an ordinary C1.70 entry reach inheritance before the first STANDARD candidate?","builds":["C1.70"],"anchor":"routes-controls","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.nikon-routes","depends_on","exp.nikon-output-choice"],
    ["exp.nikon-routes","depends_on","exp.nikon-reroute"],
    ["exp.nikon-routes","depends_on","exp.nikon-display"],
    ["exp.nikon-routes","depends_on","exp.nikon-decision-compare"],
    ["claim.nikon-routes-early","depends_on","claim.nikon-choice-early"],
    ["claim.nikon-routes-vic","depends_on","object.nikon-routes-match"],
    ["claim.nikon-routes-vic","depends_on","claim.nikon-display-24"],
    ["claim.nikon-routes-priority","depends_on","object.nikon-routes-match"],
    ["claim.nikon-routes-verify","depends_on","object.nikon-routes-match"],
    ["claim.nikon-routes-owner","depends_on","claim.nikon-decision-record"],
    ["claim.nikon-routes-intent","depends_on","claim.nikon-routes-owner"],
    ["claim.nikon-routes-intent","depends_on","claim.nikon-routes-vic"],
    ["claim.nikon-routes-pair","depends_on","claim.nikon-routes-early"],
    ["claim.nikon-routes-pair","depends_on","claim.nikon-reroute-retain"],
    ["question.nikon-routes-phase","depends_on","claim.nikon-routes-intent"]
  ]
}
```

</details>
