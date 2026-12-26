<a id="nikon-stream-cfg"></a>
# Which update actually retires mode 21?

**C1.62 O: the display worker withdraws lane mask 2.** START's
recalculation has already changed the properties. It did **not** clear
the lane. An observed template write subsequently removes bit 2 of
CFG+AC. The next comparison cannot select 21 even with the *prior*
log byte restored. In the L and C1.70 S preview controls, job 9
retires **before** the same lane request. There is no single universal
“HDMI fell ⇒ +AC changed ⇒ stop” rule.

## Prediction and scope

If the typed clear itself drops the lane, the first subsequent template
copy must carry 1. If retaining tone suffices, the last restored block
must still take the unchanged path. Test both predictions on the
[original positive O](nikon-overlap.md); don't substitute the
[earlier J cancellation](nikon-producer.md), or infer an active image
from the [selector alone](nikon-job-route.md#job-route-overlap).
Controls: C1.62 L (single early unsuccessful key, next press at 42 s),
C1.70 S (same key times as O), and independent original-code slices.
All clocks below are guest nanoseconds; addresses are runtime hex,
ARM Thumb (LR includes bit 0), EG mapped at 10020000. RAM addresses
are not offsets in the master.

<a id="stream-cfg-lane"></a>
## Separate the source blocks

`static`, `emulated` · runtime sites, C1.62 / C1.70:

| Owner / read or write | C1.62 | C1.70 |
|---|---|---|
| Display call to property-3300 test / disable BL | 10540226 / 105402E6 | 10543D9E / 10543E5E |
| Disable API / CPU1 callback / CPU0 packet handler | 1063A7E8 / 103F1BF6 / 1031F2B6 | 106362C0 / 103F04D2 / 1031FC2A |
| Template BIC / store / readback | 10355458 / 1035545C / 1035545E | 10356394 / 10356398 / 1035639A |
| Shared template / bulk property values in RAM | C23B6214 / C23BFA34 | C23B8E94 / C23C26D4 |
| 428h copy to candidate+AC / after | 103548C8 / 103548CC | 10355804 / 10355808 |
| Byte stores to CFG+46C / +46E | 103548FC / 1035490E | 10355838 / 1035584A |
| Dispatcher D / history H = D+80h | C18685F0 / C1868670 | C1868A70 / C1868AF0 |
| New +AC → prior +AC / reverse full-copy call | 10321918 / 10321CE4 | 1032228C / 10322658 |
| Full copy BLX / readback | 10305F52 / 10305F56 | 1030678A / 1030678E |
| Compare BL / changed D+3 store | 10321D26 / 10321D32 | 1032269A / 103226A6 |

1. In O, REC is accepted at 36675315032. The START worker return
   1053E155 on the stack at 36803100432 identifies the first rebuild.
   Its resolver takes 40000113 and 40010000. The collector produces
   (16A5,1), (1688,0); CPU1 publishes at 36805772408 and 36805797888.
   The cached REC snapshot still has the old tone at the second write.
   This is neither the 33E8h [REC metadata](nikon-start-inheritance.md)
   copy nor a write of the active MIPU tables.
2. The display rebuild at 37310929104 has a different stack return
   (1054019D, wake includes 2000h). Only 40010000 goes to its resolver.
   The later property test at 10639BF4 / 10635670 compares 3300 with
   1. The zero-return branch reaches disable(0,1,0); the observed LR
   is 105402EB / 10543E63. Single outstanding disable, not equality of
   queue addresses: O CPU1 reads mask 2 at C23E0F5C, CPU0 dequeues
   C23D756C (handler 1031F2B7, mask at +8), calls update(2,0), clears
   4 from 5, reads back **1**. Clock bracket 37323274504–37327109960
   from neighboring TP events, not an exact store timestamp.
3. The next 428h transfer writes that 1 to C3C5D040+AC. Both sides
   of the filter still show 1; path 0, format word 04040104, height
   1080. The depth byte comes from the 16A5 getter; the log byte
   from +234h of a 222-word property block (key 1688, then 16BF).
   These field stores follow the initial block copy. No inference
   from similarly numbered offsets in unrelated structures.

<a id="stream-cfg-merge"></a>
## Why sixteen comparisons survive

`static`, `emulated` · **O, C1.62**. There are 35 selector entries
between the live clear and release. A pair means **two calls on the
same block**, not consecutive frames. Each initial call returns to
10315731, the decision call to 10321D2B (SP increases A8h). The last
block has a third call with LR 103214D3 on the changed path.

| Step | Pairs 1–16 | Pair 17 |
|---|---|---|
| New block after filter, (+AC, +46C byte, +46E byte) | 5, 1, 0 | 1, 1, 0 |
| Source of full transfer, H[+8] = C3C57040 | 5, 0, 1 | 1, 0, 1 |
| New block after transfer, same address as initial call | 5, 0, 1 | 1, 0, 1 |
| Decision | retains 21, feeds F155–F170 | leaves 21; no such refresh |

- 10321C56 checks H+10h and H+Ch for an existing frame. The fresh
  path allocates a CFG at 10305EB6 and fills it with 10315354. At
  10321C76 the two inputs to 103218E2 are **prior**, **new**.
  Selected fields go **new → prior**: 10321912 reads R4+AC, 10321918
  writes R5+AC. Other ranges include +B4 and +458 but *exclude*
  +46C/+46E. Thus even the new mask 1 can coexist with the old tone.
- The second direction is **prior → new**, size 2F90h. O's lane
  trace gives the actual source, destination, length, pre-copy source
  fields and post-copy destination fields. The post-copy SP is
  decision SP minus 20h. This is not a hypothetical copy inferred
  just from the two selector values. Full refers to the copy **length**,
  not byte-for-byte identity after the wrapper: e.g. it saves and
  reinstates destination +2BE4/+2BE8 around the BLX.
- `inferred` in O: **H+C was zero at the restore test**. Within this
  path 10321CD8 reads H+C and 10321CDC skips 10321CE4 for nonzero.
  10321CD2 takes the opposite direction; 10321D1A would bypass the
  observed decision call altogether. The branch from 10321CF4 to
  10321D24 also requires the 10321732 comparison to return zero.
  This is a path constraint, not an archived RAM sample.
- 10314F12 / 10315886 and following test bit 2 of +AC for this
  format. With the bit set, +471 not 1, +46E=1 and this format,
  1031503E returns 21 (+471 branch inferred from the result, not
  a sampled byte). With bit 2 clear the path at 10315088 tests
  recording state (phase 3 qualifies); +4D8=1, +4D6=4 and the format
  check lead to 1031506A returning 10 **without consulting log**.
  10321D2C compares with D+3; on inequality the firmware writes
  old → D+4 then new → D+3. This refutes retention by +46E alone.

### Timing and the two outstanding frames

`emulated` · **O only**. Starting the 1.145528 ms clock at
37347027224 means **selector entry**, not the later CMP instruction.
No TCG-only readback in another guest narrows these boundaries.

| Guest ns | O witness |
|---:|---|
| 37327109960 | F169 preparation starts with old CFG C3C60080 |
| 37344730736 | last W1 Y/C, A2295800/A2495600, matched scope dev167 / FE164 |
| 37346858760 | last new block C3C5D040 at initial selector |
| 37347027224 | decision entry on that block, 1 and restored 00010000h |
| 37347094888 | changed path already evaluating the same block |
| 37348030936 | SIF +5504h write 8000h (not a RAW frame) |
| 37348147016 | old mode job selector LR 10266019 |
| 37348172752 | release entry, mode 21, job 9 still registered |
| 37348752736 / 37348789624 | F169 refresh #19 / RGB init, work C2D22A00, frame C2D334C0 |
| 37349150104 / 37349782240 | CPU1 node-77 wait / submit call, same frame |
| 37350182272 | refill gate now sees zero registration |
| 37351895264 | final active N-Log develop 168 / FE165, not another W1 |
| 37352486192 / 37385265264 | MIPU +84h clear / final tick and end |
| 37388048232 | F170 refresh #20, work C2D2E680, frame C2D22300, CFG C3C5A040 |
| 37692604248 | STOP handler, 307.338984 ms after MIPU end |

Both frames have +AC=5, +46C word 00010000h. Trace the setup,
refresh, RGB work offsets and frame identity, not just reused pool
addresses. F170 has an RGB initializer but no corresponding wait or
submit. O did **not** probe the entry of that callback. The missing
wait does not show that the scheduler skipped the callback. Nor is
a submitted frame number the FE generation used by AVC.

The register check is per *executed* develop: verify each dump against
its event hash, the ROM tone and the full matrix/gain fingerprint;
check rendered exposure 1 (C1.62) or 2.095 (C1.70 N-Log) and both
green values 4103. This covers the actual last job after release;
RGB init alone proves none of it. No further W1 was seen before
restart, which says nothing by itself about reads of retained planes.

<a id="stream-cfg-preview"></a>
## Counterexamples to a universal order

`emulated` · The O live clear precedes L's by **583.912168 ms**.
In both preview controls the initial selector is followed by the
changed path in phase 0, with live 1688=1, +AC=5 and +46E=1. The
428h copy and filter agree, without O's intervening restore and
decision call. Thus the later disable **cannot** explain that first
retirement. This does not isolate which other input differed.

| Guest ns | C1.62 L | C1.70 S |
|---|---:|---:|
| Changed path | 37380845616 | 36089479272 |
| Live clear | 37389710056 | 36089746960 |
| Release entry | 37381387952 | 36090753000 |
| Disable request bracket | 37388704456–37389696752 | 36098893976–36100089432 |
| Template readback bracket | 37578242400–37611599344 | 37587159328–37601705048 |
| Final active N-Log FE / last matched W1 FE | 166 / 164 | 128 / 127 |

L's final W1 (dev168, 37378100736) has no same-develop store.
Do not promote its candidate FE165 to a verified new source.
These are independent controls, not two more positive O runs.

<a id="stream-cfg-observer"></a>
## Which observations survive instrumentation?

`emulated` · **C1.62 G**, same key schedule, extra GDB stops
activated at the 3300 fall. This is a **different guest**. Its
36800 ms neighborhood cannot be spliced into O: the clear at
36638219960 is already before acceptance at 36675986048.
There are 18 retained pairs and a nineteenth changed pair. Direct
reads at the merge and restore agree on H+8=C3C57040, H+C=H+10=0
and D+0D/+1B/+1C/+29=0. The last prior +AC changes 5→1 between
these probes while its tone stays 00010000h. The next comparison
has the restored tone and the post-store probe at 37246879640
reads D+3/+4 = 10/21 instead of 21/21. The factory probes bind
F150–167 to their blocks, not to the changed candidate.

G releases at 37248511912. At node 77 (1026AED6) F166 #16 has
work+4=0 and +74=0, then submits at 37251416608. F167 #17 reaches
the same callback at 37287535936 with **work+4=1**, +74=0.
1026AEEE branches via 1026AF86 to 1026B01A, before the wait.
This is direct entry state in G, not the unobserved O value.

**C1.70 G: BLOCKED.** The extra observer's launcher lost its stdout
log. Its fixture cannot bind guest stops and model events without
that log. Do not treat those counters or an unfinished inspection
as a control. The archived S audit above is independent.

<a id="stream-cfg-same"></a>
### G2: preview rebuild without a mode-number change

`static`, `emulated` · **C1.70 G2** (log f1590d4290e8) has its own
complete observer log. With the extra CFG probes, will the old job
retire only after switching 21→10, as it did in **C1.62 G**? **No.**
The manager takes a rebuild request for 21 while still in preview.
This is the target of **that request**, not the next running stream.

| Guest ns | C1.70 S | C1.70 G2 |
|---|---:|---:|
| Initial selector on C3C5A040 | 36089376768 | 36089376768 |
| Rebuild path, LR 10321E47 | 36089479272 | 36089488432 |
| Live 1688 clear | 36089746960 | 36089657344 |
| Release entry | 36090753000 | 36090362120 |
| Final N-Log FE128 / develop 131 | 36093383880 | 36093383880 |
| First disable request bracket | 36098893976–36100089432 | 36098394856–36099199120 |
| MIPU end | 36126753880 | 36126753880 |
| Next refresh sequence begins in mode 10 | 39760442080 | 39760613888 |

G2 at 103225EA (36089422896) reads H+C=H+10=0, prior C3C57040
and new C3C5A040 **both** 5/10000h, D+3/+4=21/21, live 1688=1.
There is no restore, no 1032269A mode decision call or 103226A8
readback. `inferred`: the nonzero branch after 103220A6 and the
nonzero result at 10322674 lead via 10322684 to 103226AC. Neither
the first difference among fields compared by 103220A6 nor its
producer was sampled. An empty H+C does not force restoration.

At post both G2 and C1.62 G show [state,mode,command,old]=[2,21,2,21].
That is **not** enough to identify the target. Check the post stack
with its CFG at word 10, saved returns at 9 and 19, and matching
target at 12 and 20, then the consumer through teardown:

| Independent guest | Post → take | Stack CFG / target | Manager state at take |
|---|---|---|---|
| C1.70 G2, phase 0 | 36090213472 → 36090302240 | C3C5A040 / 21 | [4,21,2,21] |
| C1.62 G, phase 3 | 37247372128 → 37248253528 | C3C5D040 / 10 | [4,10,2,21] |

S and G2 each have two trailing **unmarked** mode-21 previews,
F131 and F132, without a card submit. Only F131 has the corresponding
node-77 wait. G2 directly sees work+4=0 then 1 at 1026B012, +74=0
both times; the S archive lacks that entry probe and the manager
stack. Neither is the marked recording tail of C1.62 G/O.

G2 retires 390880 ns earlier than S, with 243 rather than 244 later
Off develops by 48 s. The last active log job, last matched W1
(FE127) and end time agree. The checked model exposure is 2.095
on S/G2 N-Log and about 16.765 on subsequent Off jobs, versus 1 on
C1.62 G/O. This is not a matched-exposure test; no causal timing
effect of exposure or hardware difference follows from the order.

### X: order-only probes

**C1.62 X** (24e5bd717e0d) reproduces O's checked chronology,
including all 17 pairs, F169 and F170. Unlike G it keeps the original
CPU stop sites. CG35 reads are ordered **between** TP markers. These
are measurements in X; matching O's clocks does not turn them into
new probes in the archive.

1. All 17 merges have H+C=H+10=0, D+29=0. For the last, between
   37346858768 and 37347027224, CPU0 reaches 10321918 with
   R0=1, R4=C3C5D040, R5=C3C57040, prior +AC still 5. At
   10321CE4 the prior +AC is now 1. R0=prior, R1=new; their +46C
   words are 10000h and 1 respectively. At 10321D34, bracketed by
   37347027232–37347094888, **both** words are 10000h, D+3/+4 have
   changed to 10/21, R0/R1=10/21. The factory store readbacks at
   10320E7E match the 16 earlier blocks and actual frames F155–170.
2. On F151–169 both node-77 callbacks (1026AED6, 1026B0A4)
   receive work+4=+74=0. Each first callback precedes the matched
   wait, each second one precedes the actual submit site. The F169
   brackets are 37348789632–37349150104 and 37349150112–37349782240.
3. **F170 is not missing from the scheduler.** Between 37388058072
   and 37389756872, CPU1 reaches 1026A8E4 with R0=A0400000,
   R6=1, R5=C2D2E680, work+4 still zero. It stores 1 there.
   Both callbacks then enter on the same frame and work with
   +4=1, +74=0. The first takes the branch described for G; the
   second takes 1026B0B2 → 1026B0D0. No new submit is possible on
   that path, despite frame+30=1 and +34=20 (decimal).
4. **Why the negative word?** 1026A81C initializes [SP+430] to
   **zero**. 1026A8BC waits on the event at C1864360 (mask
   82000000h, timeout argument 1000), then clears bit 25 of the
   event. 1026A8DC reloads the returned word, not the current
   event object. The high bit in A0400000h is set, bit 25 is not.
   A timeout merely leaving the initial zero cannot explain the
   store. This is not a measurement of the timeout return code.
5. `inferred` source: after MIPU end and CPU1 drain with manager
   command/old = 2/21, before F170 refresh, X has a CPU0
   103CE27C sample with R4=10000h, LR=103CD95F, command/old
   now 0/0. This probe is **after** 103CE270 services bit 16.
   With the command pending, 103CD87E calls 10266108, which clears
   its previous mask and at 10266126 sets **80000000h** at
   C1864344+1C, exactly the wait object. 103CD884/6 clear the two
   command bytes. Consistent handoff, not a direct observation of
   the set call, a unique history of every event bit, or a cache
   visibility result on hardware.

<a id="stream-cfg-handle"></a>
### W: same event handle, successful waits, opposite outcomes

`static`, `emulated` · **C1.62 W** (log 37b2c9078cc1, INNER observer
74cc297736d8). This independent cold guest repeats the checked O/X
chronology and closes X's gap at the event API. Predict that a
timeout would return zero from the wait wrapper. A different event
would instead break the handle match. Neither occurs.

| CPU1 at 1026A8BC / C0 / DC | F169 #19 | F170 #20 |
|---|---|---|
| Frame / work | C2D334C0 / C2D22A00 | C2D22300 / C2D2E680 |
| Manager command / old mode | 2 / 21 | 0 / 0 |
| Event address → handle | C1864360 → 01000184 | C1864360 → 01000184 |
| Wrapper R0 on return | 1 | 1 |
| Output immediately / after event clear | 22C00000 / 22C00000 | A0400000 / A0400000 |
| Bit 25 / bit 31 | 1 / 0 | 0 / 1 |
| Work+4 at both callbacks | 0, submits | 1, skips |

The wait mask is 82000000h with a 1000-tick argument. Both calls
pass R2=SP+430h=C54187B8. This reused address **does not** identify
a frame: the verifier joins R4/R5 to the frame and work for each
refresh and follows each wait through its own return and reload.
The wrapper returns 1 for kernel success (1035C47C–84). Clearing
bit 25 in the event does not rewrite the saved output word. The
subsequent signed test, not a failed wait, sets work+4 on F170.

Between those calls, **after** the MIPU terminal tick and CPU1 drain,
the TP bracket 37385332760–37388048232 contains the CPU0 manager
bit-16 call (103CE270, R4=10000h), the 10266108 entry from 103CD883
and **10266126 calling SET with R0=C1864360, R1=80000000h and
[R0]=01000184**. At the following 103CE27C sample the manager's
command and old mode are zero. No blend of O, G, X and W timestamps
is needed. This is the SET call site on the same handle, not a trace
of every kernel writer, the SET service's own return, or physical
cross-CPU visibility. The bit-31 elimination control below is isolated
from these cold guests.

## Reproduction and limits

The O, L, S, C1.62 G, X, W and C1.70 G2 host audits and both ROM
checks **PASS**. The first C1.70 G audit remains **BLOCKED**.
These are host audit outcomes, not claims about file closure or two
pictures. Use intact private guest folders with the sibling .log from
the same launch. Log SHA-256 prefixes: O c26fd9690ad4, repeat
1641c25e1b77 (same checked chronology), L 47fa6a16edda, S
680aab6047b9, G 22b2a0cb8366. The G launch adds the five named sites
in nikon_stream_cfg_probe plus OWNER and TASK to the producer observer.
X and W use passive CG35 sites in translated code on C1.62.
Only W has the additional event setter and wait probes.
Do not enable both observers to try to recreate either timing.

```sh
"$py" scripts/check_nikon_stream_cfg.py O "$archive/162O" --rom
"$py" scripts/check_nikon_stream_cfg.py L "$archive/162L"
"$py" scripts/check_nikon_stream_cfg.py S "$archive/170S" --rom
"$py" scripts/check_nikon_stream_cfg.py O "$stage/162O"
"$py" scripts/check_nikon_stream_cfg.py O "$stage/162G" --instrumented
"$py" scripts/check_nikon_stream_cfg.py S "$stage/170G2" --instrumented
"$py" scripts/check_nikon_stream_cfg.py X "$stage/162X"
"$py" scripts/check_nikon_stream_cfg.py W "$stage/162W"
"$py" -m unittest discover -s tests -p test_nikon_stream_cfg.py
```

`emulated` · Synthetic controls, **not guest runs**. On both masters
start with D+29=0, D+3/+4=21/21, equal compared format fields
and old/new tone words 10000h/1. Before the service check,
10326E48 / 103277BC returns 0 for 5→5 and 1 for 5→1 (+AC bit 2).
This establishes sufficiency for that predicate, not the first
difference among all fields of the actual blocks. Separately, repeat
the [historical control](nikon-job-route.md#job-route-overlap) with
synthetic D+29=5, observe both transfer sites and check the selected
mode. New +AC=5, H+C=0 restores tone and selects 21; +AC=1,
H+C=0 restores tone but selects 10. For +AC=5 with pending H+C
nonzero, no restore, mode 10. No guest state was edited.

Second isolated control: native event creation, set, wait and clear
using the single-task kernel fixture from trace_mipu_wait. The
manager set and wait-mask call sites are 10266126 / 1026A8BC on
C1.62 and 10266262 / 1026A9F8 on C1.70. Each trial starts with
a fresh object and work area, synthetic ready bits and mode 21.
For **both** masters 22400000h leaves work+4=0; adding just bit 31
through the original manager yields A2400000h and work+4=1.
A0400000h (as in X) also gives 1. Verify the actual wait result
buffer and both original callback branches. This checks sufficiency;
it does not recreate the scheduling or a second positive guest.

Public negative tests discriminate mask, packet handler, competing
update, stack, missing return, swapped fields and pointers. In memory,
the O repeat and G each rejected edits to the template source,
pre-filter flags, restore source and size. C1.62 G also rejected
nonzero H+C, different prior +AC and wrong factory CFG. In X, edits
to the field owner, pending pointer, mode, factory backing, wait
word, either callback or terminal manager bit were all rejected.
W rejected 11 in-memory edits to the manager branch and LR, SET mask
and handle, both wait handles and return statuses, result words and
output pointer. G2 rejected ten edits to the target stack, manager,
history, mode, new CFG or either trailing callback. Real archives
were not modified. **Hardware NO-GO.**
Next: isolate the first differing field in the preview rebuild; a
same-handle handoff in W does not explain that earlier decision.

<details>
<summary>Evidence graph · lane, configuration history and frame tail</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-stream-cfg",
  "label":"Which source changes the active graph after withdrawal?",
  "anchor":"nikon-stream-cfg",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_stream_cfg.py","scripts/nikon_stream_cfg_probe.py","scripts/check_nikon_job_route.py","scripts/check_nikon_producer.py","scripts/check_nikon_lane.py","scripts/check_nikon_output.py","scripts/run_nikon_producer.py","scripts/relink_nikon_producer.py","scripts/check_nikon_lifecycle.py","scripts/check_nikon_fidelity.py","scripts/trace_mipu_wait.py","scripts/analyze_frame_producer.py","scripts/run_nikon_stream.py","scripts/relink_nikon_stream.py","scripts/check_nikon_stream.py"],
  "conditions":"Offline FHD STANDARD; original O, cold repeat, independent extra witnesses G, X and W on C1.62. Preview L, S and extended C1.70 G2 controls and isolated stock Thumb controls by master.",
  "limits":"The sole O release is not a universal stop mechanism. Observer-specific witnesses are not samples in another guest. This audit makes no file, pixel delivery or hardware claim.",
  "nodes":[
    {"id":"object.nikon-stream-history","label":"Dispatcher history H, prior CFG at +8","anchor":"stream-cfg-lane","space":"runtime-ram","addresses":{"C1.62":"0xC1868670","C1.70":"0xC1868AF0"}},
    {"id":"claim.nikon-stream-lane","label":"The display disable withdraws mask 2, clearing bit 2 of the shared template from 5 to 1.","anchor":"stream-cfg-lane","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-stream-merge","label":"O restores the old tone on 17 post-clear blocks, but the last carries the new lane flag through restoration and exits mode 21.","anchor":"stream-cfg-merge","builds":["C1.62"],"evidence":["static","emulated","inferred"],"hypothesis":"supported"},
    {"id":"claim.nikon-stream-preview","label":"L and S enter job 9 release in preview before the lane disable request.","anchor":"stream-cfg-preview","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-stream-same","label":"In C1.70 G2 the preview rebuild targets 21 at teardown, before lane disable. The next running refresh sequence starts in mode 10.","anchor":"stream-cfg-same","builds":["C1.70"],"evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-stream-event","label":"Setting event bit 31 is sufficient to suppress both callback bodies in isolated stock mode-21 controls.","anchor":"stream-cfg-observer","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-stream-handle","label":"In W manager SET bit 31 and both F169/F170 waits use one handle; both waits succeed but only the latter reads the high bit and skips.","anchor":"stream-cfg-handle","builds":["C1.62"],"evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-stream-tail","label":"In the extra C1.62 observations the final marked frame reaches node 77 with nonzero work+4; the preceding frame submits.","anchor":"stream-cfg-observer","builds":["C1.62"],"evidence":["static","emulated"],"hypothesis":"supported"}
  ],
  "edges":[
    ["exp.nikon-stream-cfg","depends_on","exp.nikon-job-route"],
    ["claim.nikon-stream-merge","depends_on","object.nikon-stream-history"],
    ["claim.nikon-stream-merge","depends_on","claim.nikon-stream-lane"],
    ["claim.nikon-stream-merge","depends_on","claim.nikon-job-overlap"],
    ["claim.nikon-stream-merge","supports","claim.nikon-job-history"],
    ["claim.nikon-stream-preview","depends_on","claim.nikon-stream-lane"],
    ["claim.nikon-stream-same","depends_on","claim.nikon-stream-preview"],
    ["claim.nikon-stream-same","depends_on","object.nikon-stream-history"],
    ["claim.nikon-stream-handle","depends_on","claim.nikon-stream-tail"],
    ["claim.nikon-stream-handle","supports","claim.nikon-stream-event"],
    ["claim.nikon-stream-tail","depends_on","claim.nikon-stream-event"],
    ["claim.nikon-stream-tail","depends_on","claim.nikon-job-work"]
  ]
}
```

</details>
