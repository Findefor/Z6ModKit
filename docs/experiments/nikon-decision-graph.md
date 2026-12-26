<a id="nikon-decision-graph"></a>
# Keeping the number is not keeping the stream

**Run scope:** Nikon Z6 II EG1850; unchanged masters, load base
10020000h (subtract for file offsets), runtime Thumb PCs, seconds on
each guest's own clock. [Last stage](nikon-stream-cfg.md#stream-cfg-same)
inferred a branch from what was missing. Here we observe it. We
distinguish the comparison, its caller, the posted target, and the next
actual frame. No camera, changed guest code or changed model behavior.

## Prediction and controls

If loss of the lane explains every retirement, the first rebuild must
have +AC=1. If retaining mode 21 is enough, a second request for 21
must not retire the existing job. Test both against a same-boot KEEP,
then change only HPD. Require a producer activation, no deregistration
or second init in between, and a new FHD job after KEEP. A successful
compare, matching address or W1 remaining in a queue is insufficient.
For the [closed REC](nikon-overlap.md) predict a **different** exit:
restore log but select 10 with lane 2 disabled. Do not equate phase 0
with phase 3, or the handler clock with a button press.

<a id="decision-life"></a>
## C1.70 · same caller, same live registration

**Emulated.** G2 → B is a separate cold repetition with the unextended
observer. B → R adds instruction witnesses, no new GDB stops. The
initial hashes, final ledgers, register events and all 58,413 common
record-case lines agree (exclude only passive additions, host elapsed
time and the separately compared fixture). Same 128 wide and 243
ordinary FHD jobs, 16 AVC loads, 232 emitted samples, no STOP or closed
file at 48 s. S has no stack proof of the target and G has no usable
log. Neither substitutes for this pair.

At 31.821896656 the original code initializes job 9 at C235F334.
The builder and publish at 31.824572792 bind this instance to F1,
mode 21. The six RGB windows match the master and the producer starts
at 31.855655000. Check each RAW's tone, gain, matrix and table register
image, not the typed menu. Registration at C23780C8+4 stays one in
69,440 passive observations from publication to release, with 125 GDB
refill gates, no intervening init/release and no intervening MIPU
stop. The two incoming calls have LR 103160A5, SP C51C1F28, phase 0,
same dispatcher and prior C3C57040, different candidate blocks.

| Guest time | Witness |
|---:|---|
| 36.055148976 → .055275160 | C3C60080 → comparison 0 → recheck 21, KEEP |
| 36.056999840 → .059652704 | F130 refresh → refill, frame C2D12B00, work C2CF86C0 |
| 36.060013880 | New N-Log FE127, develop 130. The setup already existed before KEEP. |
| 36.083413880 → .083583040 | Falling report → property 3300=0 |
| 36.086070736 | FE127 Y/C in W1 93DA3000/93FA2E00, 3,390 stores and 75,090 reads, not an AVC load |
| 36.089376768 → .089488432 | C3C5A040 → comparison 1, service accepts, REBUILD selector 21 |
| 36.089652672 → .089657344 | 16A5=1, 1688=0. Neither is the comparison. |
| 36.090213472 → .090302240 | post 8000h → take, then teardown at .090355048 |
| 36.090362120 | Entry to release job 9, still registered |
| 36.091891264 → .092246384 | First key → positive condition (live 1688=0; cached snapshot still 1) |
| 36.093383880 | Final new RAW FE128 / develop 131, **not** another matched W1 |
| 36.094032376 → .094085376 → .094106544 | cancel put → get → match |
| 36.094135512 | MIPU +84 off |
| 36.098394856–.099199120 | First display disable API bracket; at least 8.032736 ms after release entry |
| 36.099641472 | REC intent, not START |
| 36.126753880 | Channel end, then ack, drain and reset at .126805048 |

Follow **one** original request, C2379568, on queue C1D52938 for
device C1801EDC. The stack and the consumer's matching registers,
40h/80h wakes and +84 writer exclude an unrelated cancellation in
the same window. End is neither entry to release nor the last RAW.
The earlier frame's CFG address C3C5A040 recurs in the next update;
the input bytes are sampled again, not deduced from that address.

<a id="decision-command"></a>
## Why the next running stream is 10

**Static + emulated, C1.70 R.** See the
[executed predicates and one-byte trials](nikon-decision-compare.md).
103226AC calls 10321E20. 10321E46 receives 21, not 10. The target
passes through R6 to [SP] at 10321F02 before 10321F16 calls 103D2F1E.
At the latter's table branch (103D2F4A) state 2 leads through
103D3040 to the post at 103D2ED4. Stack words 9/19 are 103D3045
and 10321F1B, word 10 is C3C5A040 and words 12/20 are both 21.
Control [state,mode,command,old] goes [2,21,2,21] → [4,21,2,21].
The command is consumed, not silently replaced or cancelled.
After end, 10000h at 36.127129960 shows [4,21,0,0]; 2000h at
36.138528752 shows [1,21,0,0]. No job 9 has restarted.

The template change 5→1 is bracketed at 37.587159328–37.601590424.
At 37.722419600 a **different** CFG C3C5D040 enters in phase 1.
Prior and new +D4 now agree at 6. +AC differs 5/1 and tone differs
10000h/1. This comparison sets the change flag at 10322104 and
103221BC; service accepts. At 37.722510464 the selector is called
again; 10321E46 receives 10. This time the table sees **state 1**,
branches to 103D3050, then 103D312E writes 10 to C1864CD0+2
([1,21,0,0] → [1,10,0,0]). No competing 8000h post or intervening
launch. D+3 can still read 21 during this store. Do not identify it
with manager mode.

The first real F1 refresh is mode 10 at 39.760613888 (phase 2).
The upper commit at 39.602476536 had admitted Off. START 39.828068176,
Off RGB upload complete 39.861366304, fresh job 9 init 39.862141872,
publication 39.864697240, stream start 39.895279000. FE129 has no W8
store; FE130 does. No 1508×846 render in this gap.
[Packet ownership](nikon-decision-frames.md#decision-queued) separately
checks actual consumption.

### Mode selection is not the rebuild predicate

Outside the guest, run the original selector on copies of the input
and dispatcher. Vary phase, lane word, tone word and code; repeat
on the later request. Each entry below gives the same answer for
+D4=4 and 6. This is a local sufficiency test, not a way to keep
a graph running in a guest.

| +AC | +46C word | Phase 0 | Phase 1 | Phase 3 |
|---:|---:|---:|---:|---:|
| 5 | 10000h | 21 | 21 | 21 |
| 5 | 1 | 10 | 10 | 10 |
| 1 | 10000h | 29 | 10 | 10 |
| 1 | 1 | 29 | 10 | 10 |

With +AC bit 2 absent the FHD path tests the recording phase instead
of log. With it present, the log byte matters. Thus changing only
the rate code can force a rebuild without changing the route, and
restoring tone alone need not preserve 21.

<a id="decision-held"></a>
## Cold one-input control: hold HDMI

**Emulated.** 170L repeats R's exact ELF, initial images, settings and
two REC keys. The first 599,965 record-case lines match, up to HPD
at 36 seconds. Compare the third update after that edge. Same registers
at the partial BL, addresses, D bytes and old block. The two candidate
blocks differ at +D4, +1988, +1998 and +1999. Of these only +D4 is
read in the comparator. 4/4 → zero, recheck 21. All **359** observed
post-edge comparisons KEEP; 482 total refill gates, 261,531 passive
registration samples, 484 log FHD RAW jobs through 47.971889672,
no end by 48. FE here is a full producer ordinal, **not** promotion of
an eight-bit marker to W1 evidence.

This is not a recording. The two conditions at 36.092522816 and
36.350555136 both return zero, before intent. No internal load or
emitted sample. Conversely, in R the source retires before the
successful first key. Holding the sink reproduces retention in
preview only. Earlier [170M and P](nikon-stream-order.md#order-archive)
also exclude using a first refusal to bridge the upper check on those
schedules. No delay sweep. This does not exclude other native orders.

<a id="decision-rate"></a>
## Where 6 comes from

**Static + emulated.** A second observation pass (170C) tests a
specific distinction: did a new frame-rate query actually return 24,
or did the disconnected fallback choose the same code **without**
consulting the rate? The branch, not the numerical interpretation
of the byte, distinguishes them.
The new pass repeats all 58,413 common lines of B, with 72,841
registration witnesses; its ownership report matches R apart from
observer and log IDs. R and C log SHA-256 prefixes: 79d740c7edc4
and 2c929739ea7e. Held L: f2ea19025a0a.

| Thumb site / RAM field | C1.70 | C1.62 |
|---|---|---|
| Caller → test 3300 / return | 10632BCA / 10632BCE | 1063482E / 10634832 |
| Property getter BL / compare with 1 | 10635676 / 1063567A | 10639BFA / 10639BFE |
| Connected rate result / code 4 | 10632BD6 / 10632C7C | 1063483A / 106348E0 |
| Zero branch / code 6 | 10632C4C / 10632C84 | 106348B0 / 106348E8 |
| Element 1 byte store / loop BL | 10632C0C / 10632C3E | 10634870 / 106348A2 |
| Mapper / mapped BL | 106BF140 / 106BF17A | 106C1E5C / 106C1E96 |
| Setter / STRB / readback | 1035630E / 10356344 / 10356348 | 103553D2 / 10355408 / 1035540C |
| Template / byte +28h | C23B8E94 / C23B8EBC | C23B6214 / C23B623C |
| 428h copy / after / return | 10355804 / 10355808 / 103559EA | 103548C8 / 103548CC / 10354AAE |
| Before selection | 10315FE8 | 10315674 |

On C1.70 the connected control reads 3300=1. The rate call returns
1Eh (30), which selects code 4, written in [22.295105120,
22.295119280]. The last KEEP's 428h transfer still carries 4 into
C3C60080+AC+28h. After 3300 falls to zero the word comparison fails;
CBZ takes 10632C4C directly to 10632C84. **The rate call is skipped.**
The earlier format schedule and file timebase have not been shown to
change. The word before the byte store is 07800004h, then 07800006h.
The write is bracketed at [36.084763248, 36.084872024], before the
new copy [36.086225288, 36.088746800] and well before lane withdrawal.

Check the caller's second element, not all three as if they were
interchangeable: index 1, code 6, non-null dimensions → table entry
2, same code and pointer → setter(2,6,pointer). The other elements
don't execute that STRB. The observed R1 base and R6 low byte identify
the last setter. SC36 reads the code again from the template, then
from destination C3C5A114 just after the copy, after the filter and
before selection. It is still 6 at the partial call and at the actual
comparison. This explains the preview rebuild; it does not by itself
explain the admitted REC arm or establish a physical HDMI clock.

<a id="decision-active"></a>
## C1.62 · what survives REC

**Emulated.** 162R vs O: 47,960 common record lines identical; no
change in final ledgers, file, enqueue, bank or read results. New log
492340d20b45. The decision trace uses the original breakpoints of
O, not the extra GDB stops of G/T. In this execution the **same
change in the template does not cause the same exit.**

| Time | Firmware or modeled observation |
|---:|---|
| 36.086451944 → .086603832 | First button → refusal, before falling report |
| 36.124831016 → .125183952 | Handler → 3300=0 |
| 36.353055072 → .353190640 | Second button → positive condition, 1688=1 |
| 36.369200824 → .454172456 | Intent → upper commit with log still live |
| 36.675315032 | START, log active |
| 36.803100440–.803206784 | START recalculation: bypass rate query and write 6 over 4 |
| 36.805772408 → .805797888 | 16A5=1 → 1688=0 |
| 36.810862960–.813961280 | First post-clear copy to C3C5A040, still +AC=5 |
| 36.814004064 | Fresh selector input, then partial updates **old** +D4 to 6 |
| 37.018221376 → .044426848 → .051658872 | FE155 → W1 → actual PX0, before any stop |
| 37.310929112–.311058624 | Display recalculation writes 6 over 6 |
| 37.314246984 | Last KEEP in phase 3 |
| 37.323274504–.327109960 | Lane mask 5→1 |
| 37.344730736 | Last matched W1, FE164 / develop 167 |
| 37.346858760 → .347027224 | Next input → selector recheck: lane 1, restored log, now 10 |
| 37.347094888 → .348172752 | Rebuild path → job 9 release |
| 37.351895264 → .352486192 → .385265264 | Final RAW FE165 → halt → end |
| 37.552130536 | PX15 reads both planes as zeros, not FE164 |
| 37.692604248 → .795125648 | Guest STOP → close |
| 38.000920976 → .065237000 → .098607000 | Off upload → restart → 1508×846 store, no new FHD by 48 s |

The partial path is not a guess from the unchanged mode. See the
[original helper tests](nikon-decision-compare.md#decision-compare-record). Candidate
+50B/C/D differ from history; the format helper reports a difference
even while both lane masks are 5. In this phase the partial path
copies the rate code into history before comparison. The reverse
transfer restores log to the new input. The first comparator thus
sees 6/6, **not** the initially supplied 4/6. After each of the 17
comparisons the old block agrees byte for byte with the next observed
prior where there is one. All 17 comparison returns are zero. The
first 16 rechecks choose 21; the last partial carries +AC=1 into
history, so restoring log does not restore the lost lane. This time
10321D32 writes 10 and the subsequent manager post, despite the
same [2,21,2,21] bytes, has 10 at stack words 12/20. Take sees
[4,10,2,21]. Same original request through cancellation. See the
[earlier lane trace](nikon-stream-cfg.md#stream-cfg-lane).

**Interpretation.** Mode 21 can supply a real stock-initiated AVC
read *in the model* after START and after the property clear. It even
produces additional matched W1 output after PX0. The destination of
packet 18, however, has no completed writer. A newer W1 on another
pair is not the requested buffer. Separately, [the two failed
refills](nikon-stream-boundary.md) and [the non-closing guests](nikon-decision-frames.md#decision-sixth)
preclude inferring a second published group from two completed
images. The image engines and encoder are not physical measurements.

<a id="decision-preview62"></a>
## C1.62 · phase-matched control, not a second recording

**Emulated.** The new 162L (log c4896140967f) matches all 51,070
common record lines of the archived cross control. The original slot
C235C6F4 has 163 refill gates and 88,948 registration observations.
The first key is refused at 36.086603832.
3300 falls at 36.125183952, but the display update comes much
later. The immediately preceding KEEP at 37.314494816 still sends
FE164 (37.318525264) through a verified W1 at 37.344730736.
The **last** KEEP at 37.347168424 has a live refill and new FE165
but no same-developer store for the W1 evaluation. Do not silently
promote FE165 or replace it with FE164.

The 4→6 setter runs in [37.377529120, 37.377763144] and the copy
in [37.378100736, 37.378953496]. The comparison at 10321732
now takes the nonzero path (1032186C sets the flag), service 1,
exit 10321D38. No partial transfer. The manager consumes a request
for 21 before job 9 release at 37.381387952. This precedes the
lane disable request [37.388704456, 37.389696752] and property
clear 37.389710056. Thus the active and preview mechanisms differ
even **on one master**. Key schedules and timing differ; this is
not an isolated intervention on the phase byte.

FE166 is the last new log job; end 37.418609152. The later
1508×846 render is Off, not FHD, and a distinct ordinary FHD
stream starts before START. [Both planes at PX15](nikon-decision-frames.md)
are nonempty but the input is mixed, not a proven log generation.

**Next discriminator:** on the original display worker, establish
whether any normal admitted state omits the lane-disable request
while retaining processing, without editing the requested mode or
guest. Require a live registration and new W1 for packet 18, then
successful supply of packets 19–21 and actual group publication.

## Reproduction and limits

Base 32563a70, pinned packages, QEMU source
663416a2eebf9ea67c6e4fd3bfe5e05606525975.
Use the [cold input and observer recipe](nikon-stream-boundary.md#reproduction-and-controls).
Standard, FHD 1920×1080 at 30000/1001, requested HDMI depth 10,
N-Log, bars plus generation marker; end at 48 s. Job 9, pitch 3024
and the synthetic sensor are not a physical packing or depth result.
The guest controls START/STOP, queue, writer and FAT. The image
engines, AVC (8-bit 4:2:0), card and HDMI peer are models. No
forced retain, remap, color replay, altered interrupt or extra
encoder. No editing, injected samples or host remux.

Build in separate empty output mounts with the existing offline
link setup. B uses the original producer observer. For R and held L
on C1.70 substitute `relink_nikon_decision.py`; for C on C1.70 and
R/L on C1.62 use `relink_nikon_cadence.py`. These add ARM instruction
witnesses only. Pinned ELF prefixes respectively f06b134e, aafa5d67,
a49440c5. DC36 records PC, CPU, R0–R14, status and 24 stack words;
DH36 reads dispatcher, history, task and registration fields. CF36
captures D and both CFGs at four BL boundaries. SC36 samples the
template and destination. Treat probe brackets, not host wall time,
as the timing evidence. Do not mix same-letter guests across stages.
Witness checks PASS on both builds; final pause and both process
exits (0) are separate from recording. Publication is BLOCKED in
the still-open G2 repeats at 48 s, not a closed empty MOV. The
[closed 162R replay](nikon-decision-file.md#n-log-regressions)
fails the two-visible-source target despite successful closure.

| Guest | LAB_STREAM | Schedule | Arm | Separate baseline |
|---|---|---|---|---|
| 170B | cfg | same_pair | drop | stage 35 G2 |
| 170R | cfg | same_pair | drop | 170B |
| 170L | cfg | same_pair | late | 170R (only HPD differs) |
| 170C | cfg | same_pair | drop | 170B |
| 162R | wire | single_162 | drop | stage 35 O |
| 162L | wire | cross | drop | stage 34 L |

Use `run_nikon_stream.py capture` with the corresponding lane, observer
rec and LAB_DUE=37600 (normal input schedule, **not** the delayed D
control). Each output directory has a sibling .log. Use literal absolute
paths for the private variables in this example.

```sh
python3 scripts/check_nikon_decision_graph.py "$stage/170R" "$stage/170B"
python3 scripts/check_nikon_decision_graph.py "$stage/170L" "$stage/170R"
python3 scripts/check_nikon_decision_graph.py "$stage/170C" "$stage/170B"
python3 scripts/check_nikon_decision_graph.py "$stage/162R" "$old35/162O"
python3 scripts/check_nikon_decision_graph.py "$stage/162L" "$old34/162L"
python3 -m unittest discover -s tests -p test_nikon_decision_graph.py
```

Negative controls: changing a saved return, target, CFG or CPU, a
second init at the same slot number or another run's ledger must fail.
On a private copy of R, substituting the preceding CF36, removing the
compare entry, changing the entry CPU, or omitting the rebuild exit
failed binding in four separate trials. The result is scoped to the
recorded call paths. Neither a full-chip capability nor absence of
all other native recording orders follows from these controls.

<details>
<summary>Evidence graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-decision-graph",
  "label":"Same-number retirement, dispatch producer and recording compatibility",
  "anchor":"nikon-decision-graph",
  "runs":{
    "C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},
    "C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}
  },
  "scripts":[
    "scripts/check_nikon_decision_graph.py",
    "scripts/trace_nikon_decision.py",
    "scripts/relink_nikon_decision.py",
    "scripts/relink_nikon_cadence.py",
    "scripts/run_nikon_stream.py",
    "scripts/check_nikon_producer.py",
    "scripts/check_nikon_job_route.py",
    "scripts/check_nikon_stream_cfg.py",
    "scripts/check_nikon_stream_order.py"
  ],
  "conditions":"Cold FHD30 with saved HDMI 10 N-Log; C1.70 same_pair drop/held, C1.62 single_162 and cross; private stock inputs and independent replay on copies.",
  "limits":"Same-mode preview is not REC; only observed CPU paths and modeled images. No camera, altered admission, physical W8 packing or physical encoder claim.",
  "nodes":[
    {"id":"claim.nikon-decision-life","builds":["C1.70"],"anchor":"decision-life","label":"The last preview KEEP continues one registration through FE127 and W1; the next update cancels its original request.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-decision-command","builds":["C1.70"],"anchor":"decision-command","label":"Mode 21 was consumed. A later phase-1 request from idle selects 10 before the new FHD launch.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-decision-held","builds":["C1.70"],"anchor":"decision-held","label":"Keeping HDMI retains the producer through FE484 but neither button request reaches intent.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-decision-rate","anchor":"decision-rate","label":"After 3300 falls, the disconnected path supplies code 6 to template+28 and the next preview comparison sees it at CFG+D4.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-decision-active","builds":["C1.62"],"anchor":"decision-active","label":"The active recording retires via the same nonzero D4 comparison as preview.","evidence":["emulated"],"hypothesis":"refuted"}
  ],
  "edges":[
    ["exp.nikon-decision-graph","depends_on","exp.nikon-decision-compare"],
    ["exp.nikon-decision-graph","depends_on","exp.nikon-stream-order"],
    ["claim.nikon-decision-life","depends_on","claim.nikon-decision-branch"],
    ["claim.nikon-decision-command","depends_on","claim.nikon-decision-life"],
    ["claim.nikon-decision-command","supports","claim.nikon-stream-same"],
    ["claim.nikon-decision-held","depends_on","claim.nikon-decision-life"],
    ["claim.nikon-decision-active","depends_on","claim.nikon-decision-record"],
    ["claim.nikon-decision-active","depends_on","claim.nikon-decision-rate"]
  ]
}
```

</details>
