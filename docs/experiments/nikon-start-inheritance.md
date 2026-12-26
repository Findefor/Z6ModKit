# START after a settled wide Off preview

<a id="nikon-start-inheritance"></a>
## Question and prediction

Does the original FHD30 START replace an already configured W8, or
do the live frame paths continue to use it? A compulsory narrow restart
predicts a new pool or channel-8 commit, then narrow descriptors or jobs.
A compulsory START-only RGB initialization predicts no identical calls in
preview. A full-context copy alone would not demonstrate either operation.

**C1.70 PASS; C1.62 PASS** for the bounded offline checks below.
No physical test. The wide Off path continues with its configured pool;
frame-level preparation repeats. A later channel commit is not a START
commit. No admitted effective N-Log guest is established.

<a id="nikon-start-copy"></a>
## What the recording controller builds

**Static.** Runtime addresses in hex, C1.70 first; subtract 10020000
for EG file offsets. RAM, virtual time and bus words are not offsets.
Read both Thumb sites and the native ARM copying helper separately.

| Original operation | C1.70 | C1.62 |
|---|---|---|
| Request / admission observation | 1045A618 / 1045A69E | 10459744 / 104597CA |
| Seed stores a pointer, signals mask 10h | 1045B984 | 1045AAB0 |
| Post-admission context copy / link replacement | 1045A6F2 / 1045A714 | 1045981E / 10459840 |
| 33E8h BLX / ARM copy helper | 1045A710 / 1035D1EC | 1045983C / 1035C294 |
| Record +4 / pointed-to destination (RAM) | C296E77C / C29717A0 | C296BABC / C296EAE0 |
| Local format check call / entry | 1045A73C / 1045A4E4 | 10459868 / 10459610 |
| Lower call / packet builder | 1045A880 / 10492892 | 104599AC / 104919C2 |
| Submit thunk / packet copy & signal | 10487500 / 104893E4 | 10486630 / 10488514 |
| Success byte store / accepted PC | 1045A896 / 1045A89A | 104599C2 / 104599C6 |
| STOP signal entry / target | 1045B990 / 1035C98C | 1045AABC / 1035BA38 |

The success observation is **after** the lower call, not the beginning
of the operation. On the non-null branch, copy 90h bytes from the
pointed-to record to the controller record at +4, follow its first word
and copy 33E8h bytes, then repoint the local word to the copy. A second
branch for request byte +2 equal to 1 or 2 also mirrors two fields
+527/+528 to +550/+551 on another object. This is the
[metadata context](../../scripts/movie_jpeg_consumer.py) used by
the movie path, **not the 2F90h live frame configuration**. A RAM slot
can be reused. Do not assign the semantics of live CFG+AC or +46E to
these byte positions in the larger object.

The local checker compares format fields. Further checks can still
abort. The lower builder clears 80h bytes on the stack, builds a request,
including the preset bytes +66..+68, and calls the thunk. The receiver
copies 80h bytes, bounds the count to ten, prepares 140h bytes of records
and signals mask 1. STOP here signals 20h; it is not proof of completed
teardown or even a STOP return. No direct call to RGB initialization in
the observed controller copy or lower packet constructor. Asynchronous
effects are a separate question.

**Emulated control, not a second admission test.** On each stock EG,
run the post-admission slice through the local format check return at
1045A740 / 1045986C (before the conditional branch). Supply a synthetic
non-null pointer chain, request byte +2=0, format bytes +4..6=1,2,4,
record +5,+6,+9=1,4,1, other fields zero. The 33E8h payload uses
index modulo 251 except for the first 20h bytes (zero except +0=2)
and the probes below. Compare every copied byte, the new pointer and
the remaining 8Ch bytes of the outer copy. No replacement for the
ARM helper. Vary bytes at +AC,+46C,+46E,+46F as
(5,0,0,0), (1,1,0,0), (5,0,1,0), (5,0,0,1); +4D4..+4D8=4,1,4,4,1.
The local result is **1 in all four cases**. The checker reads none
of the four probe offsets or +4D8. Change only record +5 to 2 on
the first case: **0**. The probe bytes are arbitrary metadata,
not log activation. No conclusion about the upstream profile gate.

**Observation control.** The first verifier stopped at the return and
filtered out the callee by PC, so its empty read set was not evidence.
On both masters the corrected hook spans the BL through its return,
without a PC filter. All five calls per build read format +4 and the
copied outer record +5; none reads the five inner probes. An empty set,
either missing witness or any injected probe read fails the check.

<a id="nikon-start-selector"></a>
## Independent live-format selectors

| Role | C1.70 | C1.62 |
|---|---|---|
| Mode entry / FHD branch | 10315A2C / 1031587E | 103150B8 / 10314F0A |
| W8 constructor / flags check | 10308690 / 10308894 | 10307E58 / 1030805C |
| Job selector / return 9 | 10264962 / 102649A4 | 10264826 / 10264868 |
| IIP dispatcher / job-9 build call | 102BB45C / 102BB52A | 102BB0A8 / 102BB176 |
| Job-9 builder / channel writer | 102BA3DE / 103C014A | 102BA02A / 103BF3AE |
| Frame refresh / indirect caller | 102686B6 / 1029A77C | 1026857A / 1029A550 |
| Refresh invokes producer / RGB initialization BL | 10268872 / 102D491C | 10268736 / 102D4568 |
| RGB initialization / chooser / upload store | 10362802 / 1036DD70 / 1036EBD2 | 10361D2A / 1036D574 / 1036E3D6 |

**Static and emulated.** Separate synthetic CFG, not the metadata block.
Set family 1, subfamily 0, +107=0, +4D4..+4D8=4,1,4,4,1,
other fields zero except those shown. Supply a backing word 60000001h
and constructor argument 1Ah. Set dispatcher D+12 (D at mode entry
minus 108h) and leave D+14 and D+148 zero. Read both pitch halfwords
at surface +1A, invoke mode then job selector. Both masters agree:

| +AC / +46C / +46E / +46F | D+12 | Mode / job / pitch (decimal) |
|---|---|---|
| 5 / 0 / 0 / 0 | 0 and 3 | 11 / 9 / 3024 |
| 5 / 1 / 0 / 0 | 3 | 10 / 9 / 2016 |
| 5 / 0 / 1 / 0 | 3 | 21 / 9 / 3024 |
| 5 / 0 / 0 / 1 | 3 | 25 / 9 / 3024 |
| 1 / 0 / 0 / 0 | 0 | 29 / 6 / 2016 |
| 1 / 0 / 0 / 0 | 3 | 10 / 9 / 2016 |

Bit 2 of +AC decides which branch consults the phase. The wide case
uses depth and tone, not D+12. Changing the phase alone does not force
narrow W8 in that case. The constructor also checks bit 2 and depth;
the job selector maps the resulting mode, not the cable status. The
mode result is compared to the prior mode at 1032269E / 10321D2A.
An equal result skips the changed-mode path. The IIP job builder is a
**different** dispatch, with a job-indexed table. A job-selector hit
does not by itself prove a new graph, producer or programmed card slot.
See [route controls](nikon-route-scope.md) for lower-only execution.

The frame refresh passes a +3C28 record and the +21C table destination
to the producer path. The RGB initializer has conditional computation
(e.g. 103628D2..103628DC / 10361DFA..10361E04). The worker checks
non-null table pointers before choosing a bank. The last of six chooser
paths is a tail branch. Neither entry nor a preset proves a 618-store
upload. That full check belongs to the separate
[lower delivery](nikon-delivery.md), with supplied OPEN and phase.

<a id="nikon-start-archive"></a>
## Independent archived guests

Verify the original [late](nikon-late-rec.md) and [early](nikon-lane.md)
evidence without importing one guest's observation into another. Use
the shipped envelopes, initial input hashes, embedded EG, complete
TP/DDC correlation for the admitted edges, file-flow checks,
channel-8 descriptor and staged ring checks. The primary schedules
have lever 20 s, HPD 22 s, 35/38 s keys. The 8-bit negative control
uses lever and HPD both at 22 s, so not a one-variable depth experiment.
All use STANDARD, Off, 30000/1001, modeled card, DDC, sensor, clocks,
codec and video blocks. No hardware and no forced OPEN.

| Build | Arm | Log SHA-256 prefix | Channel-8 commits (virtual ns) | Active jobs |
|---|---|---|---|---|
| C1.70 | 10 late | d14d6d09be10 | 31855633200, 38907553360 | 80 × 3024 |
| C1.62 | 10 late | 85c4b8c66fb3 | 31856320360, 38908417840 | 80 × 3024 |
| C1.70 | 8 simultaneous | a7578e0bbe07 | 33891618184, 38941803528 | 80 × 2016 |
| C1.62 | 8 simultaneous | 7588a0d56f0b | 33891591472, 38908022728 | 80 × 2016 |
| C1.70 | 10 early, keys 25/28 | c388996ce320 | 25883830728, 31822169328 | 62 × 2016 |
| C1.62 | 10 early, keys 25/28 | 6d4598491a4f | 25849335656, 31636665992 | 62 × 2016 |
| C1.70 | 10 preview | c6a0ffd33431 | 31855633200 | no REC |
| C1.62 | 10 preview | d2908b3eeaca | 31856320360 | no REC |

The late 10-bit admission / accepted / STOP PCs occur at
35094056864 / 35327221192 / 38000878736 ns on C1.70 and
35093424472 / 35328294552 / 38000846568 on C1.62.
In the wide and 8-bit recording arms a full Y/C store precedes
admission. Count only LN events whose entire virtual-clock bracket
fits the interval. From admission to accepted, then accepted to STOP:
**7 and 80** template copies with matching pre/post-filter records
and **14 and 160** constructor gates. No pool, full 2F90h bridge
or bus commit observed in these intervals. The separate developer counts
are 7 and 80, not a per-event identity claim. Both profiles have
160 CPU0 STANDARD conversion observations inside the accepted window;
the probe is inside the converter, not its final return. Full MIPU
register hashes vary (40/64 distinct sets in the wide arms); identical
pitch is not equality of all processing parameters.

For the 10-bit pair, 16 jobs remain between STOP and a new commit
after ending AVC sync. A new copy and descriptor staging use the
prior pool and the same two ring pairs. The 8-bit control also reuses
its pool but the pair list changes. This is not a general buffer
lifetime guarantee. In the early controls the first narrow commit
falls **between admission and accepted**; the wide one is after STOP.
These are not tests of narrowing an already settled route.

The 48 s C1.70 preview has the same 7/80 windows at the late arm's
absolute boundaries, but no request, AVC sync or movie. The C1.62
preview ends at 34 s, so confirms only the precondition; do not extend
it to 38 s. The two preview guests use the lane ELF, not the converter
overlay. The fresh matched control below addresses this difference.

<a id="nikon-start-live"></a>
## Matched caller control

**Follow-up:** [stage 34 identifies the other streaming dispatcher](nikon-job-route.md#job-route-stream).
The zero count below is for a different builder, not a bypass of IIP.

W: Off, HDMI 10, lever 20 s, HPD 22 s, REC 35/38 s. X: same
fixture and observation horizon with no REC keys. Two independent
cold 48 s guests per build. Use the stage-33 lifecycle observer with
LAB_START_TRACE and LAB_EARLY_HPD, the pinned board binary SHA-256
ed359ed1831477e93af4594c6526adaf9076607bc51c9f9d2d69ab08e2092238
and the stage-33 offline runner. Recover the ordered PC and CPU timeline
from TP, ignoring single steps. Match every selected DDC probe to
that timeline and its recorded PC; use the W times only as absolute
boundaries for X. Do not join the two executions.

For W and X on both builds the two paused barriers and two normal
process exits pass independently of guest results. Checking resets
alone formerly accepted a nonzero record exit. In-memory replays now
classify that exit as FAIL and absent exit evidence as BLOCKED.

The copy input and output hashes match over the complete 33E8h
payload; the observed bytes +0,+1,+107,+AC,+46C,+46E,+46F,+4D8
are 2,0,0,0,0,0,0,0. A live mode input separately reads
1,0,0,5,0,0,0,1. The lower opener sees 1,2,0 at +66..+68.
These are different objects and different sites.

| Guest | Log SHA-256 prefix | First / second channel-8 commit, ns |
|---|---|---|
| C1.70 W | 95df87dc3bdb | 31856058776 / 38907948656 |
| C1.70 X | c86f84619e9d | 31856058776 / — |
| C1.62 W | a20e96d90d72 | 31822434552 / 38974929392 |
| C1.62 X | 74ab537c0c18 | 31822434552 / — |

W timestamps (virtual ns), distinct from those of the archive:

| Site | C1.70 | C1.62 |
|---|---:|---:|
| Admission | 35094130000 | 35091551896 |
| Copy input | 35094158176 | 35091567432 |
| Copy output | 35094241424 | 35091642776 |
| Lower call | 35095009024 | 35092459464 |
| AVC opener | 35225361800 | 35225840712 |
| Accepted | 35327437008 | 35327973576 |
| STOP signal | 38000855232 | 38000935376 |

Split the interval into 32 s to admission, admission to accepted,
accepted to STOP, STOP to 40 s. All intervals are half-open. Numbers
are **entry counts**, not unique frames. In each row the columns are
model developers, refresh, RGB initializer, mode selector, job selector
and the specific job-9 builder. Require the original callback LR and
Thumb target, same CPU0, initializer LR and refresh R0+3C28 equal to
initializer R3. Check all observed mode and job inputs and their caller
sites. The selector receives mode 11 on CPU0 and CPU1.

| Guest | Window | Jobs | Refresh | Init | Mode | Job | Builder |
|---|---|---:|---:|---:|---:|---:|---:|
| C1.70 W | Before | 93 | 93 | 93 | 186 | 278 | 0 |
| C1.70 W | Setup | 7 | 7 | 7 | 14 | 21 | 0 |
| C1.70 W | Active | 80 | 80 | 80 | 160 | 240 | 0 |
| C1.70 W | After | 48 | 53 | 48 | 108 | 152 | 0 |
| C1.70 X | Before | 93 | 93 | 93 | 186 | 278 | 0 |
| C1.70 X | Setup | 7 | 7 | 7 | 14 | 21 | 0 |
| C1.70 X | Active | 80 | 80 | 80 | 160 | 240 | 0 |
| C1.70 X | After | 60 | 60 | 60 | 120 | 180 | 0 |
| C1.62 W | Before | 92 | 93 | 93 | 186 | 276 | 0 |
| C1.62 W | Setup | 8 | 7 | 7 | 14 | 23 | 0 |
| C1.62 W | Active | 80 | 80 | 80 | 160 | 240 | 0 |
| C1.62 W | After | 46 | 53 | 46 | 108 | 148 | 0 |
| C1.62 X | Before | 92 | 93 | 93 | 186 | 277 | 0 |
| C1.62 X | Setup | 8 | 7 | 7 | 14 | 22 | 0 |
| C1.62 X | Active | 80 | 80 | 80 | 160 | 240 | 0 |
| C1.62 X | After | 60 | 60 | 60 | 120 | 180 | 0 |

A repeated initializer is present **without recording**. In the admitted
window it is not evidence of a separate START-only operation. C1.62
moves one modeled developer across the admission boundary without moving
the corresponding count of initializers. Do not equate equal counts to
a causal per-frame join. Extra post-STOP refresh entries lack a paired
initializer in this window. A refresh entry alone does not determine
which branch executed. The first missing transition is from selector
entry to the measured job-9 builder in the cold guest: **zero hits**
within these intervals, not a claim that IIP was idle. The lower-only
builder execution does not supply a missing hit. An existing graph,
a different dispatch or a different execution path remains possible.

## Reproduce privately

Base f7b889d; Python 3.9.6, Unicorn 2.1.4 and Capstone 5.0.9.
Read only hash-checked original modules. The isolated slices run on
native arm64; local sandbox execution raised SIGILL. The host checks
do not launch a guest. Use the private trees and sibling logs described
above (full archived digests in the script, W/X digests in the output),
not a newly converted MOV.

```sh
"$py" scripts/check_nikon_start_inheritance.py C1.70 "$master" \
  "$profile170" "$simul8" "$early170" "$view170" --live "$W" "$X"
"$py" scripts/check_nikon_start_inheritance.py C1.62 "$master" \
  "$profile162" "$sim8reg162" "$rec162" "$view162" --live "$W" "$X"
"$py" -m unittest discover -s tests -p test_nikon_start_inheritance.py
```

Use the per-build master and W/X directories in each command. A changed
master, repeated pre-filter instead of post-filter, unexpected pool,
bridge or bus, partial interval coverage, missing callback, wrong CPU,
mismatched initializer argument, different context hash or a displaced
acceptance fails the corresponding check. These are host
counterexamples, not new camera runs.

**Next.** Bind the active job-9 invocation to the observed mode and
IIP destination, and the six bank writes to the same current source.
An admitted Off run cannot test a hypothetical log reset. Do not infer
preservation or clearing of an effective log profile across START from
a saved selection, a wide pitch or a metadata copy.

<!-- research-graph -->
```json
{
  "id":"exp.nikon-start-inheritance",
  "label":"Post-admission metadata, wide frame preparation and IIP selection across START",
  "anchor":"nikon-start-inheritance",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/run_nikon_lifecycle.py","scripts/run_nikon_ddc.py","scripts/check_nikon_start_inheritance.py","scripts/check_nikon_late_rec.py","scripts/check_nikon_lane.py","scripts/check_nikon_fidelity.py","scripts/check_nikon_w8_transition.py","scripts/check_nikon_cold.py","scripts/compare_hdmi_card.py","scripts/run_w8_full_movie.py","scripts/movie_jpeg_consumer.py"],
  "conditions":"Independent FHD30 Off cold guests with modeled HPD, card, sensor and codec, and separate stock post-admission copy and selector slices with synthetic RAM.",
  "limits":"The metadata copy is not the live frame configuration. No admitted effective N-Log START, physical signal, complete RGB upload or job-9 execution inferred from selector entries.",
  "nodes":[
    {"id":"object.nikon-start-copy","label":"Original 33E8h recording context copy call","anchor":"nikon-start-copy","space":"runtime-code","addresses":{"C1.70":"0x1045A710","C1.62":"0x1045983C"}},
    {"id":"object.nikon-start-format","label":"Local format and family checker after the metadata copy","anchor":"nikon-start-copy","space":"runtime-code","addresses":{"C1.70":"0x1045A4E4","C1.62":"0x10459610"}},
    {"id":"claim.nikon-start-context","label":"The post-admission path copies and relinks the metadata context, then the local format check rejects a changed family but not the tested metadata probe bytes.","anchor":"nikon-start-copy","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-start-phase","label":"In the isolated FHD wide Off selector with +4D8=1, phase 0 and 3 both give mode 11, job 9 and pitch 3024.","anchor":"nikon-start-selector","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-start-replace","label":"An accepted START after a settled wide Off preview necessarily replaces the observed W8 pool or commits a new channel-8 layout by STOP.","anchor":"nikon-start-archive","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-start-init","label":"The observed RGB initialization entry is specific to START or active recording, absent from the matched wide preview.","anchor":"nikon-start-live","hypothesis":"refuted","evidence":["static","emulated"]},
    {"id":"question.nikon-start-job9","label":"Which active IIP dispatch actually consumes the selected mode in the wide Off guest? No measured job-9 builder entry in the tested interval.","anchor":"nikon-start-live","hypothesis":"open","evidence":["unverified"]},
    {"id":"question.nikon-start-log","label":"Would an already effective N-Log configuration survive an admitted START? No such stock execution has been observed.","hypothesis":"open","evidence":["unverified"]}
  ],
  "edges":[
    ["exp.nikon-start-inheritance","depends_on","exp.nikon-late-rec"],
    ["claim.nikon-start-context","depends_on","object.nikon-start-copy"],
    ["claim.nikon-start-context","depends_on","object.nikon-start-format"],
    ["claim.nikon-start-phase","depends_on","claim.nikon-route-phase"],
    ["claim.nikon-start-replace","depends_on","claim.nikon-late-retain"],
    ["claim.nikon-start-init","depends_on","claim.nikon-start-replace"],
    ["question.nikon-start-job9","depends_on","claim.nikon-start-phase"],
    ["question.nikon-start-job9","depends_on","claim.nikon-route-quartet"],
    ["question.nikon-start-log","depends_on","claim.nikon-rec-state-overlap"],
    ["question.nikon-start-log","depends_on","claim.nikon-delivery-setup"]
  ]
}
```
