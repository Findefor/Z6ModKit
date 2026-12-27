<a id="display-dispatch"></a>
# When does the display worker learn about an HDMI removal?

**Stage 37 · Offline Z6 II · C1.70 discovery, C1.62 verification.**
A falling pin is not a property write. A property write is not a wake.
A wake with bit 13 is not necessarily an immediate output rebuild.

**Discriminant.** If the [second defer](nikon-output-request.md#request-connection)
explains the delay, a nonzero read of app+D7 must lead to a new 2000h
post before a later attempt. If the task is already busy, look for the
bit in the kernel while an earlier turn runs. A third possibility is
that the channel itself still rejects the request: the slot will be
armed but 3300 will not have changed. The stable-HPD arm distinguishes
an edge from a normal REC/STOP cycle.

<a id="display-queues"></a>
## Which request is pending?

**Static + emulated.** Hexadecimal runtime addresses throughout; subtract
10020000 for ROM file offsets only. Word counts and times are decimal.
Payload pointers are local to one boot and one send/receive interval.

| Runtime point or object | C1.70 | C1.62 |
|---|---|---|
| Sample / debounced store | 10471C38 / 10471C4A | 10470D64 / 10470D76 |
| Report queue / submission / receiver | C1D02074 / 104DB27A / 104DAC72 | C1CFF5F4 / 104D798A / 104D7382 |
| 4206101E handler / byte store / subscriber | 104DFB4A / 104DFB06 / 1042FA24 | 104DC25A / 104DC216 / 1042EB3C |
| Command queue / controller | C209FA58 / 1042FA6E | C209CE18 / 1042EB86 |
| Channel / ROM method row / selected index-4 row | C20986A0 / 118B6010 / C1819614 | C2095A60 / 1189D758 / C18193B4 |
| Disconnect guard / result / submit | 10246F0E / 1042FC8C / 1042FCFC | 10246DD2 / 1042EDA4 / 1042EE14 |
| Retry slot / indirect call / retry entry | C209892C / 1043143C / 1042FB78 | C2095CEC / 10430554 / 1042EC90 |
| 3300 cell / status subscriber | C256142C / 104AD842 | C255E780 / 1063818A |

1. Read bit 1 of 2016C010 via the original load (register readback,
   not another peripheral read). Four successive mismatches with the
   debounced value pass the strict greater-than test against 3. The
   producer passes a **pointer** to the state in report+14.
2. Follow the first packet through the mailbox and matrix, the write
   to display+2D4 and its +2D0 subscriber. 42061200(0) selects a **new**
   packet (2D,0), versus (2C,0) on rise. The queue handle lives at +20.
   Mailboxes are 24h apart; +8 is the handle, +14 the pending message
   head. The kernel can bypass that chain and write directly through
   the blocked task's +44 pointer. A zero pending head by itself does
   not mean the send failed. The earlier [report](avc-profile-state.md#state-method)
   and [subscriber](avc-display-notice.md#notice-path) slices manually
   joined sends to receives. The [late-HPD guest](nikon-lifecycle.md#lifecycle-requests)
   covered the opposite direction.
3. **Slot 5 serves both directions.** 2D sets channel+20 to 2. State
   (channel+21) advances 4→6. The ROM row selects +8 (permission)
   and +10 (action), not the connection's +C/+14. Device +50 reaches
   the selected row's +38 method, **not** +34. For index 4 that
   method returns 0 on +108 = 5, 6 or 7 before the lower service.
   Command 45 invokes the same channel callback; state 6 goes back
   to the permission check, not another 2D. Row 0 only removes this
   veto. On success the typed store changes 3300, status 4 is sent,
   state advances 6→7→1, and status **5**, not 4, selects the signal.
   On connection the corresponding status is 2.

<a id="display-worker"></a>
## One flag word, several owners

| Runtime point or object | C1.70 | C1.62 |
|---|---|---|
| Signal object / kernel OR / clear AND | C181C584 / 101111C4 / 101113F4 | C181C324 / 10111190 / 101113C0 |
| Park / deliver to waiter / already ready | 10111678 / 10111218 / 10111640 | 10111644 / 101111E4 / 1011160C |
| Wait / returned word / clear | 1054004A / 1054004E / 10540058 | 1053C53A / 1053C53E / 1053C548 |
| Event 9 / bit test / event 6 | 1053FF90 / 1053FFCC / 1053FFD6 | 1053C480 / 1053C4BC / 1053C4C6 |
| App / vector tail / event 6 handler | C181D9E4 / 106E0F24 / 10543C1A | C181D784 / 106E2B98 / 105400A2 |
| D7 store / read / branch / repost | 106232B4 / 106232BC / 10543C44 / 10543C52 | 10623764 / 1062376C / 105400CC / 105400DA |
| Latch array / scheduler inhibit mask | C201BEA0 / C1869838 | C20192C4 / C18693B8 |

**Static.** The app's signal object points to a handle cell. Its kernel
flag record (stride 20h) carries the same handle at +8 and bits at +14.
Wait mode 1 accepts any bit of FFBBFFFF. The result is a snapshot, not
a FIFO. The caller separately clears the masked returned bits, processes
event **9** unconditionally, then checks bit 13 of R4 before **6**.
Other processing can add bits 1 and 2, not bit 13. START/STOP
0410003C/3F set indexed words 3/5 and signal 80h. Their reader returns
the old word and clears it. Neither movie latch 5 nor the separate
[scheduler veto 80h](nikon-lifecycle.md#lifecycle-gate) is controller
slot 5. The latter mask belongs to a different object from worker flags.

<a id="display-side"></a>
## Does the stable control test the connected handler?

**Static.** The app's byte +6C selects a vector at +70 + 4 × index.
In the CRT vector, index 0 ignores 6. Index 1 branches through
1054524E / 10541696; indices 2 and 3 share 10545300 / 10541748.
Index 4 can repost 2000h for input 6, independently of the D7 branch.
A 2000h mask on another signal object is not evidence of this path.

There is also a **different call**, not a bit-13 dispatch. In vector 1,
event 5 can reach 105440EE / 10540576. The take-and-clear at
104AD672 / 10637FBA supplies byte index 110h to [SP+150h]. The
original CRT entry at 10034020 copies 12451A80 / 124365C0 to C2B91080;
its key map has **2014→110**, whereas **3300→D3**. A pending 110,
low byte of 201C zero and 168C=1 admit the local path through
1054482A / 10540CB2. The secondary test instead requires nonzero
1062330E / 106237BE, low byte of 2014 zero and 168C=1. These are
local predicates, not proof that the subscription, pending byte and
upstream conditions coexist during recording. Do not equate every
entry with a physical edge, or a connected idle call with active REC.

<a id="display-b"></a>
## Off, falling edge during REC

**C1.70 · 170B, emulated.** Time is guest seconds. Stops have exact TP
times. For EV37, ranges are outward-rounded bounds from preceding and
following TP lines, not interpolated timestamps. Order inside one range
comes from the single-thread TCG log, not the clock precision.

* At 22 s the first handoff wakes a parked worker with **2000**; by the
  time the task returns from the wait, a later set has made the object
  **2004**. The separate clear leaves **4**. On this high edge the getter
  reads zero, matching the CRT initializer (123BF6CF / 123A6A2F); no
  earlier store through the setter is observed. The handler later sets
  D7 to 1 (saved LR 10543DD3). The event-9 path through latch 4A reads
  1, then clears it via LR 1054183F in 32.2980–32.3156.
* START notification 0410003C precedes admission. Index 3 is consumed in
  a turn with word 184; dispatch at **35.046254672** is in phase 1.
  Admission follows at **35.327989528**, then phase 3. The falling edge
  at 36 s and its report at **36.082795248** are both in that phase.
  TCB C2C19F58 hands packet C2D0D1E8 directly to C2C19E80 on handle
  100001B. That task sends C209FDF4 to C2C16B08 on handle 1000003,
  again directly. Controller entry: **36.082900424**.
* Initial guard plus 54 retries: 40 reads of row value 6 in phase 3,
  14 of 7 (phases 4/6/7/0: 9/3/1/1), one successful read of 0.
  STOP is accepted at **38.001303624**. The 0410003F latch is posted
  in phase 5 and consumed in phase 6 (word 80). At its dispatch at
  **38.446349712** the separate scheduler mask still has bit 80 set,
  the slot is active, and 3300 is still 1. The scheduler clears its bit
  in 38.6268–38.6371, the row becomes zero in 38.6537–38.6538,
  and 3300 changes at **38.685448456**. Slot 5 is cleared before
  the final status.
* Status (4,5) posts 2000 in 38.68559–38.68602 while a previous turn
  (word 4) is busy. The OR makes **2184**. The next outer wait finds
  it already ready in 38.94203–38.94911. Event 9 returns by 38.94922;
  bits 2 and 8 also select events 5 and 8 before event 6. The test
  and handler follow in 39.44254–39.44755, **phase 0**. D7 is still
  zero, with the 4A clear the last observed writer. No repost.
  The display dispatch at **39.447549720** returns to the caller
  in 39.44890–39.44912. Only afterwards does the setter write 2
  (LR 10543E69) and later 0 (105453F1).

The waiting intervals are nested within these spans. Two waits on
1000157:1 straddle or follow the post before the outer wait; more waits
on 1000157:1 and 1000158:2 occur between event 9 and the bit test.
The edge was handled by the controller during REC, **not** by the
event-6 rebuild during REC.

**C1.62 · 162B, emulated verification.** The falling report at
36.084389928 again reaches the controller in phase 3. There are
**56** slot retries (40 reads of 6, 16 of 7, then one of 0).
STOP dispatch at 38.582245024 precedes the 3300 write at
38.784782976. Status (4,5) posts in 38.78492–38.78534 during
a turn with word 4. The next outer wait returns **2184** in
39.00864–39.00982. D7 reads zero after LR 1053DD2F cleared it
at 32.19805–32.21542. Display dispatch at **39.680447192** is
again in phase 0. No second 2D and no D7 repost on either build.

**Controls 170A and 162A, emulated.** Keeping HPD high through
the same keys yields the high-edge event 6 only. START and STOP
still dispatch: 35.046254672 and 38.548149704 on C1.70,
35.041079744 and 38.478677712 on C1.62. No second property
write, slot retry or display handler. These controls support
stability, not execution of an alternate high-result branch in REC.

<a id="display-active-worker"></a>
## C1.62 · 162R: where the 1.186 seconds went

**Emulated · N-Log · new cold run.** The [previous 162R](nikon-decision-graph.md#decision-active)
identified two causes; the following events are all from the new **same**
boot. The companion stage-37 display decision card continues
this trace through the rate query, second 3300 test, mask and release.

| Time (guest s) | Observation |
|---|---|
| 36.087281512–36.092903616 | Worker C2C21728 takes **4**, finishes polling event 9 and starts other work. |
| 36.124831016 | Report at the handler. C2C19F58 → C2C19E80, handle 100001B, packet C2CF8068. |
| 36.125076760 | 2D at the controller. C2C19E80 → C2C16B08, handle 1000003, packet C209D198. Both deliveries use waiting TCBs, not an enqueued backlog. |
| **36.125183952** | Typed 3300 store, phase 0, index 4 row value 0. No slot retry. |
| 36.125283688–36.126580112 | Status (4,5) → OR **0→2000** on flag 10001C1. The previous turn is running. |
| 36.395478320–36.399529216 | START notification, latch 3 and OR 80. Distinct states of the flag after the display post: **2000→2004→2104→2106→2186**. |
| **36.675315032** | REC accepted, followed by phase 3. Another 80 leaves 2186 unchanged. |
| 36.793535496–36.803100432 | Earlier turn tests its **old 4** and exits. New outer wait immediately ready with **2186**. Clear leaves 0. Event 9 takes latch 3. |
| **36.803100432** | START dispatch (saved LR 1053E155). |
| 36.804115800–36.804373328 | START returns; event 9 finishes. R4=2186 selects 3, 5 and 8 before 6 by the original instruction sequence. |
| 37.294006840–37.310929104 | R4 still 2186; test → event 6 → vector 10541649 → handler 105400A2. D7 reads **0**, branch taken to 105400DE. No repost. |
| **37.310929104** | Display dispatch (saved LR 1054019D), phase 3. |
| 37.323274504–37.327109960 | Return from the display rebuild, then D7 set to 2 (LR 105402F1). |
| 37.652201368–37.678326288 | Event 6 finishes. Next turn 184 reaches event 9, D7 is cleared (LR 10541837). |

**Accounting.** Exact stop-to-stop differences: 677.916480 ms from
the typed store to START dispatch, then 507.828672 ms to display
dispatch, total **1185.745152 ms**. Within the first span the store to
wake is 668.351544–677.916480 ms. Within the second, event 9 ends
1.015368–1.272896 ms after START dispatch. The remaining
506.555776–506.813304 ms include work *between* polls and the display
call; they are not the duration of the rebuild. The display dispatch
itself to return takes **12.345400–16.180856 ms**, outside the total.
The handler including subsequent work lasts longer still.

The service trace pairs ARM SVC6 entry/return by worker TCB, saved
frame, selector and caller. For just two other event waits, 1000157:1
and 1000158:2 (selector 80300500, LR 1035C4C1, mode 0, result 0):

| Window | Calls respectively | Time provably inside these services |
|---|---:|---:|
| Display post → outer wake | 118 + 75 | ≥267.712864 ms |
| Return from 9 → bit-13 test | 118 + 65 | ≥104.677696 ms |

Each bound sums non-overlapping intervals using the latest possible
entry and earliest possible return, clamped to zero. This includes
scheduler time, is not a measure of sleep alone, and is **inside** the
two spans above. The checker also reports individual completed service
brackets with lower bound ≥1 ms. The active SVC at the post (1000092:10)
is not the later outer wait. The observer excludes unrelated tasks
and selector 802A0100. Remaining time is not classified as CPU work
or assigned to a single timeout.

**Last writer.** The high-edge handler sets D7 to 1 via LR 1054025B
at 31.028023904–31.028196464. Its **last observed setter store before
the falling-edge read** is the event-9 latch-4A path via 1053DD2F
at 32.346800000–32.355627040: 1→0. This is the value at the later
branch, not the subsequent 2. Thus the isolated forced-D7 repost
is **refuted as the explanation of this delay**, not as a possible
program path. Probes observe the common byte store and readback,
not every possible alias throughout RAM.

**Pending STOP.** The next event-9 pass sends **42061001**, distinct
from 4206101E. A wait on **1000160:40** (mode 0, LR 1035C4C1)
begins in 37.652201368–37.678326288 with no matching return through
the 48 s run. STOP 0410003F publishes latch 5 and signals 80 at
37.692826336–37.692967472. Scheduler inhibit 80 clears in
37.856447656–37.868306168. The last EV37 sample at
44.258821624–44.284946544 still sees latch 5 set. No take of 5,
return from that poll or STOP rebuild was observed. This is not a
claim that the latch was sampled at 48 s or that a file cannot close.

<a id="display-identity"></a>
## Can an unrelated task or object pass as the cause?

**Emulated, negative control.** The first checker accepted four
independent changes to copies of parsed 162R events: a foreign direct
handoff task, a complete post sequence moved to another task, a
different flag throughout the receiving turn, and a START call and
return moved together. Local ordering, arguments and the returned word
alone did not identify this chain. These cases are now rejected, as
are a missing wake and a START on the wrong CPU.

After 20 s each sampled flag resolves to cell C181C580 / C181C320,
handle 10001C1, kernel entry C2C3B008 and the same ID at +8. Bind
the direct handoff to the sender TCB and R4 mailbox, the status
sequence and bit-13 post to the controller receiver, and both movie
and display dispatches to the outer waiter. In these five separate
guests the latter two TCBs are C2C16B08 and C2C21728. They are
derived per boot; CPU number is not used as a task identifier.
Compare the reported log and observer hashes to the corresponding
frame and decision reports. The original measurements are unchanged.

<a id="display-method"></a>
## Reproduction and limits

Base f514dff, pinned dependencies, QEMU source
663416a2eebf9ea67c6e4fd3bfe5e05606525975, display observer ELF
644328271cda0595b41c49b17335784e75b1dc4f4323935fcec38393d781dd54.
Use the [cold recipe](nikon-stream-boundary.md#reproduction-and-controls)
with the stage-37 display relink and the original Thumb-2 masters,
ARM kernel, synthetic sensor, card, display and manual keys. FHD
30000/1001, 10-bit HDMI request, LAB_STREAM=wire, LAB_DUE=37600,
observer rec. A/B: Off, after_wide, late/drop, keys 20/35/38 s.
162R: N-Log, single_162, drop, keys 20/36.086/36.35 s. HPD high
at 22 s; retain in A, drop at 36 s otherwise.

EV37 samples registers and guarded RAM **before** the selected
instructions without a guest call, new clock read or stop. It checks
kernel handles against the task's current object and links calls to
the pre-existing stopped ledger by PC, CPU, stack, registers and
time. End-of-run and source identity checks are separate from movie
publication. The checker does not authenticate private logs or
evaluate file contents. Test controls reject an incorrect packet,
reader, slot veto, vector, post, snapshot, caller or clock order.

Run from the integrated checkout with each original guest directory
beside its unedited sibling log:

```sh
python3 scripts/check_nikon_display_dispatch.py "$stage/170B" "$stage/170A"
python3 scripts/check_nikon_display_dispatch.py "$stage/162R" "$stage/162B" "$stage/162A"
python3 -m unittest discover -s tests -p test_nikon_display_dispatch.py
```

**Witness checks:** PASS on C1.70 (170B, 170A) and C1.62 (162R,
162B, 162A). Respectively 260, 881, 200, 265 and 843 completed
outer turns starting after 20 s; an in-flight turn is not counted
as complete. The controls support a channel veto during active Off
and a distinct busy-worker explanation for 162R. No general timing
or physical-camera guarantee follows. Next: distinguish which
producer can satisfy the late 1000160:40 wait after 42061001.

<details>
<summary>Evidence graph — display queue identity and worker ordering</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-display-dispatch",
  "label":"HPD removal, disconnect veto and display-task dispatch in a single guest",
  "anchor":"display-dispatch",
  "runs":{
    "C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},
    "C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}
  },
  "scripts":["scripts/check_nikon_display_dispatch.py","scripts/nikon_display_events.py","scripts/check_nikon_producer.py","scripts/check_nikon_stream_wire.py","scripts/check_nikon_lifecycle.py","scripts/check_nikon_fidelity.py","scripts/run_nikon_stream.py"],
  "conditions":"Full offline FHD guests; modeled display, manual keys, unchanged card and code. Per-guest kernel and Thumb observers with adjacent TP bounds.",
  "limits":"Only the observed queue deliveries, waits, vectors and schedules. No general exclusion of other callers; neither file continuity nor hardware inferred.",
  "nodes":[
    {"id":"claim.nikon-display-identity","label":"The sampled post, wait and dispatch share a flag; the controller posts and the outer waiter owns the movie and display dispatches.","anchor":"display-identity","hypothesis":"supported","evidence":["emulated"]},
    {"id":"object.nikon-display-flag","label":"Display signal object, not the scheduler-inhibit mask","anchor":"display-worker","space":"runtime-ram","addresses":{"C1.70":"0xC181C584","C1.62":"0xC181C324"}},
    {"id":"claim.nikon-display-disconnect","label":"With Off and an active REC the 2D command reuses slot 5 while the separate disconnect guard vetoes index 4. The 3300 write follows STOP.","anchor":"display-b","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-display-worker","builds":["C1.62"],"label":"The active N-Log withdrawal is coalesced with START in wake 2186. Event 9 runs first, then event 6 reads D7 zero and proceeds without repost.","anchor":"display-active-worker","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-display-control","label":"Keeping HDMI connected through REC in A does not by itself trigger a second display event 6.","anchor":"display-side","hypothesis":"supported","evidence":["static","emulated"]}
  ],
  "edges":[
    ["claim.nikon-display-identity","depends_on","object.nikon-display-flag"],
    ["claim.nikon-display-worker","depends_on","claim.nikon-display-identity"],
    ["claim.nikon-display-disconnect","depends_on","claim.nikon-display-identity"],
    ["exp.nikon-display-dispatch","depends_on","exp.nikon-lifecycle"],
    ["claim.nikon-display-disconnect","depends_on","claim.nikon-lifecycle-retry"],
    ["claim.nikon-display-disconnect","depends_on","claim.nikon-output-request"],
    ["claim.nikon-display-worker","depends_on","object.nikon-display-flag"],
    ["claim.nikon-display-worker","depends_on","claim.nikon-decision-record"],
    ["claim.nikon-display-control","depends_on","object.nikon-display-flag"]
  ]
}
```

</details>
