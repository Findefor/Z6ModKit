<a id="nikon-manager-gap"></a>
# Stage 41 · What runs between channel end and the next graph?

**Recheck PASS on both builds.** Admission during manager state 4:
**refuted** on this path. In full 162R the AVC misses occur while the
dispatcher is still inside a call made **before release**. The manager
has already returned to state 1. Its teardown does not occupy 303 ms.
There is no running 10 here and no measured time of first input from 10.

Prediction: an overlap through the stock factory must pass the frame
admission check with the old command outstanding. Test matching and
mismatched modes in all seven manager states and perturb the lists
individually at the drain checks. Re-read each sealed guest separately.
No new guest, patched decisions or device access. Hardware NO-GO.

<a id="manager-serial"></a>
## Three lists and the old command

**Static / isolated emulated.** Original EG1850 Thumb. C1.70 / C1.62
runtime hex; subtract 10020000 for file offsets, not for RAM. Modes
and ordinals decimal. M = C1864CD0 / C1864858; D = C1868A70 / C18685F0.

| Original operation | C1.70 PC / offset | C1.62 PC / offset |
|---|---|---|
| Frame admission | 103D34A0 / 3B34A0 | 103D2670 / 3B2670 |
| First list insert | 103D3622 / 3B3622 | 103D27F2 / 3B27F2 |
| First-pool call | 103D3686 / 3B3686 | 103D2856 / 3B2856 |
| Dispatcher's outstanding BL | 10321FAE / 301FAE | 1032163A / 30163A |
| State-6 early exit | 10322558 / 302558 | 10321BE4 / 301BE4 |
| Setup list walk | 102CE574 / 2AE574 | 102CE1C0 / 2AE1C0 |

* The factory calls the manager at 10321CE6 / 10321372. Run the
  admission fragment with R6=M+3C, R4 pointing to a private frame,
  M+1=0…6 and (M+2,frame+D) = (10,10), (10,21), (21,21),
  (21,10), (10,29). Stop on refusal or reaching allocation; **4/35**
  pass: matching mode in state **1 or 2**. A request may be queued
  while 21 runs. A prepared candidate is not the same as admission.
  Once [the request](nikon-launch.md#launch-interrupt) changes M to
  [4,10,2,21], **neither 21 nor 10** may enter by this route.
  Already admitted 21 work can still run.
* Original list headers Q = C237A874 / C2377BF4, Q+20, Q+40.
  Three local tests start at 103D2EE8 / 103D20B8 (request tail),
  103CE6C0 / 103CD890 (bit 16 service), 103D33FE / 103D25CE
  (completion tail). Start **inside** the lock with R4=M. Vary each
  count at header+8 independently between 0 and 1 and command M+4
  between 0 and 2. Run the original empty helpers. Stop before SET
  or at the bypass. **1/16 at each site** reaches SET of 2000h on
  C237A754 / C2377AD4: all lists empty **and** command zero.
  This is not the AVC queue. It does not measure live list counts
  or identify which site actually produced R's 2000h.
* 10000h calls the terminal helper at 103CE6AE / 103CD87E before
  clearing M+4/+5. 2000h in state 4 can issue teardown operations
  and, conditionally, wait (103CE550 / 103CD720, timeout argument
  1000). It clears M+40/+44/+48 and writes state 1 at 103CE574 /
  103CD744. No duration or even entry into that conditional wait
  follows from a post-service sample. Manager flag samples at
  103CF0AC / 103CE27C are **after** the inspected services.

<a id="manager-time"></a>
## Full 162R, not the lightweight repeat

**Emulated.** Original stage-37 log 7c74a70e7a0a. Times in integer
virtual ns. Adjacent TP marks bound unclocked instructions; ordering
inside one bracket comes from log order. Do not add overlapping spans.

| Event | Time or bounds |
|---|---:|
| Last 21 factory (frame C2D22300, registered), prior manager state 2 | 37314246992–37316250040 |
| Last CPU1 job-9 publisher entry | 37323274496 |
| Last FHD W1, turn 164 | 37344730736 |
| BL 1032163A on request C3C5D040; 8000h sees [4,10,2,21] | 37347094896–37348147016 |
| Registration release entry | 37348172752 |
| Last submit BL, F169; node-62 gate now unregistered | 37349782240; 37350182272 |
| Final model RAW FE165 and develop 168; **not** another W1 | 37351895264 |
| F170 node-1 preparation | 37379993584 |
| Halt tick and channel end | 37385265264 |
| 10000h sees [4,10,0,0]; F170 refresh still on 21 | 37385332760–37388048232; 37388048232 |
| 2000h sees [1,10,0,0] | 37389756896–37411470736 |
| Return 0 from 10233B4C; history save; transition event 11h | 37585487480–37611612400 |
| Tenth state-6 early exit | 37644969344–37652201368 |
| Restore C3C57040 → C3C5A040 in state 8; factory F1 mode 10 | 37678326288–37683588416 |
| Pool **readback**, not start of allocation | 37687877728 |
| Transition event 10h from state 8 | 37688012144–37692103360 |
| 1000h sees [1,10,0,0] and D+1=9 | 37692122056–37692150416 |
| STOP; later 2000h sees [5,10,0,0] in phase 6 | 37692604248; 37692967480–37711683232 |

The overlap is **teardown with the dispatcher's outstanding call**,
not two producing registrations. The same SP C51C1EF0, request and
stack arguments bracket that call. Of 302612464 ns from channel end
to pool, the first state-1 sample is just 4491632–26205472 ns after
end. Another **174016744–221855504 ns** separates it from the return
sample. [Refill failure, state 7 and blank PX15](nikon-display-frames.md#display-log)
all precede that return. The call's interior is not continuously
sampled: elapsed time includes other tasks. Assigning this to an
individual sleep, peripheral or lock is **BLOCKED**.

**Negative timing control.** The apparent 200-unit wait at 10238804 /
10238744 is tempting but on the wrong side of a real observation.
In R, *after* the dispatcher's BL and *before* the 8000h sample,
IO34 sees nine CPU0 SIF writes at 1020A82E to 2006800C,
37347830240–37347833456. The first has LR 1023C517 and SP C51C1C80.
This matches the nested route 10233EF8 → 1022FF4A, 1022FF6C →
1023875E, 102387DE → 1023C4E6: stack change 220+10+30+10 = 270h.
The conditional mask wait through 102387B0 → 102386F6 precedes
102387DE. **Inferred:** that invocation cannot account for elapsed
time *after* channel end. Not a sampled wait result or a full stack
trace. The last SIF write also tightens the lower bound on 8000h
service readback; the intervening 5504h observation is at 37348030936.

On return, save to history precedes the dispatcher transition. ROM
table 1190A57C / 118F1CC4, stride 20 decimal: (9,11h)→6,
(6,0Ch)→8, (8,10h)→9. D+1=6 exits before the factory, even though
M+1=1. Eight such exits share the first bracket, not eight frame
periods. Two more follow. 0Ch is the only **direct** 6→8 event.
[The callback](nikon-stage-grid.md) at 10316370 / 103159FC can issue
it when OR with 2 makes the word 3. R does not independently trace
that callback or exclude every intermediate state. D+1 is neither
REC phase D+12 nor M+1.

The last old work is already in flight; no F171 factory, replacement
job-9 publication or further FHD W1 appears before STOP. A hypothetical
submit of F170 would not establish new pixels. **Separate 162W**:
recheck [SET and both waits](nikon-stream-cfg.md) on handle 01000184,
22C00000h then A0400000h. SET bracket 37385332760–37388048232;
terminal skip 37388058072–37389756872. These saved words are **not**
measurements from R. R's first subsequent refresh is 29 at 37918559952,
not 10, despite reused frame and CFG addresses.

<a id="manager-start"></a>
## What else a running F1 needs

**Static.** For 10, insertion into Q and setting work+6C bit 0 precede
the M+40 first-pool test. 1000h is posted at 103D37EC / 103D29BC.
Its nonempty path pops Q, clears that bit, inserts into Q+40, sets
bit 2 and calls graph dispatch (103CF020 / 103CE1F0). A post-service
mask alone does **not** witness each pointer, nor entry into node 1.
Node 1 uses extended ops+14 for preparation and +44 for refresh.
At the latter entry the same work still links the same F1 in the
[successful controls](nikon-launch.md#launch-running).

Node-1 ops+50 (10268DD4 / 10268C98) checks work+4, setup flags,
work+74 in {1,2} and frame+64. It polls work+3CE0 and the count
from frame+12C, channel zero, with a threshold of four. Bit 31 and
bounded loops give other exits; this is **not** an unconditional
four-frame wait. Its callback argument 041B0080 matches the manager's
store to M+54/+58 and post of 40000h. That service checks M+1=1
and calls setup at 103CEC1E / 103CDDEE. A zero result allows a
one-unit delay and re-post; not an AVC pause.

**Isolated emulated.** Setup tests the list at [frame+12C]+90 for
frame+68, **not** the AVC inlet. The original walk searches for
two occurrences, with a separate fallback. Run from 102CE590 /
102CE1DC after lock to 102CE6A4 / 102CE2F0 before unlock with
channel 0, target token A, stack arguments lead and 4, circular
private nodes in traversal order. Distinct letters are distinct
opaque values; no pixels or live guest state. Signed returns on both:

| lead | ABC | ABCD | BCDA | BCDEA | ABCA | ABCDA | ABCDABCD |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0 | −1 | −1 | 0 | — | 0 | — | 3 |
| 1 | — | — | −1 | 1 | −1 | 1 | — |

Negative returns abort setup before job selection. Nonnegative returns
allow that many paired advances, not proof of registration. For 10,
setup selects 9 and calls the streaming builder. The flag-2 wait
before initial publication is followed by a clear without a success
branch there. A separate wait **after** publication contributes the
setup return. Enable (4000h) and manager state 2 are later still.

**Emulated, independent controls.** All three have two 1000h samples
before node-1 preparation, not proof of a universal requirement for
two frames. Only one in interrupted R; no 40000h service or 10
refresh before STOP. Times ns. Counts of bit 40000h include combined
41000h, from F1 refresh to initial publisher, **not** counts of
individual sleeps, failed list walks or fresh frames.

| Guest / preceding command | D+1=6 exits | Pool | Node-1 preparation | 40000h | Job 9 publication | 4000h sees state 2 |
|---|---:|---:|---:|---:|---:|---:|
| 170V32 / 21 | 47 | 37695524144 | 37736610704 | incomplete | 37829297000 | incomplete |
| 170T / command already clear after unlaunched 21 | 56 | 39694607832 | 39738010976 | 48 | 39864697240 | 39894412088–39894412096 |
| 162U / 29 | 19 | 39687276232 | 39729214824 | 32 | 39822602616 | 39852012192–39853265000 |

The controls do not measure a successful handoff during active REC.
The 162U [mixed second input](nikon-mode10.md#mode10-movie) stays
mixed. Live list values, exact retry causes and hypothetical latency
in R remain unknown. No valid overlap through state 4; no alternate
manager path or pause demonstrated. Next discriminator: bracket the
nested calls of 10233C0C / 10233B4C and trace actual return and wake
sources before changing an input. An earlier STOP alone cannot test
whether F1 can supply the missing entries.

## Recheck

From the repository root, under the [host storage contract](../research-storage.md),
with the original retained guests and masters; stdout only:

~~~sh
"$PY" -B scripts/check_nikon_manager_gap.py C1.70 "$M170" work
"$PY" -B scripts/check_nikon_manager_gap.py C1.62 "$M162" work
"$PY" -B -m unittest discover -s tests -p test_nikon_manager_gap.py
~~~

<details>
<summary>Evidence graph · manager admission</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-manager-gap",
  "label":"Can mode 10 enter while manager state 4 drains 21?",
  "anchor":"nikon-manager-gap",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_manager_gap.py","scripts/check_nikon_launch.py","scripts/check_nikon_phase_entry.py","scripts/check_nikon_decision_graph.py","scripts/check_nikon_stream_cfg.py","scripts/check_nikon_routes.py","scripts/check_nikon_job_route.py","scripts/check_nikon_reroute.py"],
  "conditions":"Original isolated admission, list and drain predicates, stage 39 170V32 and stage 40 170T and 162U; full stage 37 162R and separate stage 35 162W.",
  "limits":"No continuous trace of the dispatcher subcall or live list contents. No cold handoff success or hardware observation.",
  "nodes":[
    {"id":"object.nikon-manager-admission","label":"Frame mode and manager state gate","anchor":"manager-serial","space":"runtime-code","addresses":{"C1.70":"0x103D34A0","C1.62":"0x103D2670"}},
    {"id":"claim.nikon-manager-overlap","label":"Mode 10 can enter the tested allocator in manager state 4.","anchor":"manager-serial","hypothesis":"refuted","evidence":["static","emulated"]},
    {"id":"claim.nikon-manager-delay","label":"In full 162R the dispatcher subcall returns after the refill failure, despite earlier manager state 1.","builds":["C1.62"],"anchor":"manager-time","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-manager-depth","label":"Four entries alone suffice for the setup list check regardless of target position.","anchor":"manager-start","hypothesis":"refuted","evidence":["static","emulated"]}
  ],
  "edges":[
    ["exp.nikon-manager-gap","depends_on","exp.nikon-launch"],
    ["exp.nikon-manager-gap","depends_on","exp.nikon-mode10"],
    ["exp.nikon-manager-gap","depends_on","exp.nikon-stage-grid"],
    ["exp.nikon-manager-gap","depends_on","exp.nikon-display-frames"],
    ["exp.nikon-manager-gap","depends_on","exp.nikon-stream-cfg"],
    ["claim.nikon-manager-overlap","depends_on","object.nikon-manager-admission"],
    ["claim.nikon-manager-delay","depends_on","claim.nikon-launch-interrupt"],
    ["claim.nikon-manager-depth","depends_on","object.nikon-manager-admission"]
  ]
}
```

</details>
