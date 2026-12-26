<a id="nikon-rec-state"></a>
# Which profile does the recording controller see after START?

**C1.70 primary, C1.62 confirmation. Offline only.** Is the upper
request the last check, or does the same REC evaluator run again?
An effective log profile surviving into admitted recording would need
a successful START followed by both N-Log RGB loads and the active
recording path, not just a saved setting. A periodic recheck predicts
evaluator entry between successful START and STOP. A post-STOP worker
instead predicts a later call with a different caller and arguments.

**Follow-up:** the [matched experiment](nikon-lifecycle.md#lifecycle-gate)
identifies the separate STOP request, pending list and scheduler veto.
It does not repair the historical host failures below.

## One boot per arm, no cross-run pixel claims

FHD 30000/1001, STANDARD, saved HDMI 10 N-Log, modeled connected
sink and writable virtual card, lever 20 s, keys 35/38 s, observe
through 48 s. Compare the [W1 series](nikon-movie-bridge.md) ELF
(HPD 22 s) to the [reverse HPD](nikon-reverse-hpd.md) ELF (HPD 36 s).
The existing binaries differ also in their dump horizons. The first
arm tests rejection and the second tests whether the override can
become active *during* recording. The [late 10 Off](nikon-late-rec.md#nikon-late-simultaneous)
control proves wide W8 need not prevent REC; it is not these boots.
Do not infer a 10-bit AVC stream from pitch.

With HPD at 22 s the live cells **3300/16A5/1688/16BF** and the
corresponding snapshot bytes **+36/+3D/+3E/+3F** read **1/0/1/0**.
Both key decisions return 0 from cache 0:512. No intent, upper
request, lower OPEN, enqueue or coded output. In the log preview
the mode input has +AC=5, +4D8=1, D+12=0 and depth/log/HLG
0/1/0; the job selector sees mode 21. The channel-8 entry has both
pitches 3024. This is a working profile, not a recording.

With HPD at 36 s the first key sees **0/1/0/0** and cache 1:0. The
original upper request rebuilds a record, calls the evaluator with
(0,1), and admits. D+12 is 0 at the key, 2 at evaluation, AVC OPEN
and the successful START return, then 3 at the HPD handler and the
second key. The 0x80-byte OPEN argument at +66 reads **1/2/0**.
The lower setup executes before START returns. The model actually
codes pictures. The active configuration is +AC=1, +4D8=1, depth/
log/HLG 1/0/0. Job selector input 10 is consistent with the
[phase-qualified FHD selector](nikon-route-scope.md#countercheck-why-the-cold-10off-recording-is-not-this-setup).
The mode input and job selector entry are separate observations;
job 9 is the ROM mapping, not a count of one dispatch per pixel job.
The HPD handler and later pre-STOP observations still read 0/1/0/0.
No upper evaluator entry, cached getter or commit between START
and STOP. The observed developer registers match the ordinary RGB
windows, not N-Log.

## Re-evaluation after START is not continuous polling

Runtime Thumb addresses, C1.70 / C1.62. EG base 0x10020000; subtract
only for module file offsets. The actual return link at each entry
identifies a BL; verify its target in the hash-checked master.
The [upper request](nikon-recheck.md) is not the final invocation.

| Original caller BL | R0,R1 | D+12 | Live tuple | Record +20/+2C/+30/+34 |
|---|---|---:|---|---|
| 1045A68A / 104597B6 | 0,1 | 2 | 0/1/0/0 | 0/0/0/0 |
| 1045A3AA / 104594D6 | 0,2 | 7 | 0/1/0/0 | 0/0/0/0 |
| 1045C218 / 1045B344 | 0,0 | 0 | 0/0/1/0 | 0/1/1/0 |
| same | 0,0 | 0 | 1/0/1/0 | 1/1/1/0 |

The phase-7 call is **after STOP**, before the override. Its caller
builds the record and uses the same pair pointer, C188ABA8 / C188A708.
The phase-zero refresh sees log before the 3300 qualification rises.
The first commit still permits, then the qualified commit returns
0:512. No second admitted START under the new profile. The absence
of a call in the observed active window is not proof of no other
profile tests, no alternate path, or a hardware restriction.
The missing transition is a qualified log producer surviving admission
and the active phase in the same execution. The next question is which
worker delays the effective property change after the HPD handler.

## Checks and boundaries

| Guest | Log SHA-256 prefix | Active / after HPD before STOP | RGB dumps verified |
|---|---|---|---|
| C1.70, HPD 22 | aab8506390ab | no START | first 128 log |
| C1.70, HPD 36 | 14fe2540cdbd | 62 / 45 | 78 Off |
| C1.70, HPD 36, reduced probes | bfc81eec442c | 62 / 46 | 78 Off |
| C1.62, HPD 22 | 5885ecbf0a9c | no START | first 128 log |
| C1.62, HPD 36 | 341879cac0d5 | 62 / 45 | 76 Off |

The two 22 s arms have 484 / 483 developer jobs, all pitch 3024.
After 35 s all 1,168 job selector entries per build see mode 21;
the first 128 dumps include the first key interval but not the
second. The expanded C1.70 and C1.62 reverse arms have 124 active FHD
mode inputs each, all phase 3, and 185 / 183 job selector hits
with mode 10. C1.62 also has 61 triples of active terminal channel
records: 2 at 1920, 3 and 4 at 1024. The channel-8 commit at 2016
precedes START. In the first C1.70 reverse run an incorrect probe at
the dispatch loop instead of the channel writer failed 13 times;
no channel result is credited there. The reduced-probe repeat omits
mode, job, channel and submit stops and independently confirms the
evaluator order. Do not join the two runs.

**Guest state check PASS**, independently of host exit. The expanded
runs ended at VTIME-END but **host FAIL** on QMP quit reset. The
reduced C1.70 repeat with LAB_QMP_BARRIER=1 had both process exits
zero. Compare all ten initial hashes to the [reverse archives](nikon-reverse-hpd.md)
per build; the independent archived file checks pass, not a substitute
for the new host failures. The 22 s arm has a shorter register dump
horizon. Do not credit later hashes without matching files. Negative
controls delete, duplicate or move the phase-7 judge row into the
active interval. All six changes across both builds fail TP order or
coverage. No QEMU or guest code modification.

<a id="nikon-rec-state-selector"></a>
## The candidate changes before the file closes

**ROM and existing logs only, PASS on both builds.** A delay in
effective 1688 need not mean that the first eligible output record
also waits for file closure. Look for the first post-handler value of
record **+44**, not the HDMI selector or the REC cache. Within each
guest match the PC stops to the original observer rows. Use the
filtered report [1,18] at the display handler, verify the close
sequence with `close_times`, and read the actual 1688 cell
independently of the snapshot at profile dispatch.

| Guest | HPD handler | First +44=0 | File close | Profile R1=2 | First log snapshot at REC commit |
|---|---:|---:|---:|---:|---:|
| C1.70, HPD 22 | 22336526392 | 22337673056 | — | 22344862928 | 22351396984 |
| C1.62, HPD 22 | 22298139464 | 22299344160 | — | 22302468616 | 22304895136 |
| C1.70, HPD 36 | 36506567896 | 38478060760 | 38562417072 | 38774790936 | 38777398064 |
| C1.70, reduced | 36480829312 | 38451726656 | 38561389400 | 38776054024 | 38779906312 |
| C1.62, HPD 36 | 36510412544 | 38452409216 | 38561578992 | 38775305096 | 38778026568 |

Virtual ns. In the 22 s control the handler and +44 observation
are both at phase 0, with 3300 already 1 at the latter. In the 36 s
arms the handler runs in phase 3. No selector hit through STOP;
the first +44=0 comes in **phase 6**, after STOP but before close,
with **0/1/0/0** in both live cells and snapshot. There is no
intervening selector hit before the first log commit. In phase 0
the profile dispatch reads **0/0/1/0** in the cells, even though
the snapshot still reads **0/1/0/0** in the reduced C1.70 and
C1.62 arms. Thus neither file closure nor 3300=1 is required for
the observed candidate, and 3300=1 is not needed for live N-Log
here. It is the later REC qualification. Dropping the phase-6
selector row from either expanded reverse trace fails PC coverage.

**Separate code paths.** Check the [display report](avc-profile-state.md#state-event)
matrix and the [output builder](avc-w8-selector-input.md#input-path).
The handler calls 104DFAF6 / 104DC206, stores display +2D4 and,
if present, branches through the callback at +2D0. There is no
direct store to 1688 there. The post-store selector PCs
106BF3C2 / 106C20DE read R4+44 after the two alternatives.
The separate update compares that byte against 40000113 at
10356512 / 103555D6; a difference invokes the setter at
1026C828 / 1026C6EC and can add the key to the resolver.
The profile dispatcher reads 1688 at 1035BE50 / 1035AEFC
and can select 2. These are ROM dependencies, not an observed
continuous chain of calls. Neither the update entry nor the
dirty-key setter and scheduler are traced in these boots. The
first missing transition is **what requests or defers the new
builder pass after the report**; then distinguish delayed update
from delayed property publication. Phase correlation alone does
not identify a phase guard, a worker, or the causal effect of STOP.

## Reproduction

Use the existing pinned offline Linux runner and private inputs from
[reverse HPD](nikon-reverse-hpd.md#reproduction-and-limits) and
[W1 series](nikon-movie-bridge.md#private-reproduction). Capture with
`run_nikon_ddc.py capture`, `--arm late --observer rec --depth 10
--tone nlog --schedule after_wide --end-at 48`. Add read-only GDB
hardware breakpoints to the recording guest, not the defaults boot.
Verify both master hashes, initial hashes and final ledgers; match
breakpoint order to TP stops with `correlate_stops`, excluding
single steps. The handler also sees unrelated messages; retain only
the existing 4206101E filter. Verify `decisions`, `verify_flow` for
admitted arms and the six padded windows with `rom_match` on each
SHA-matched developer dump. Never replace a missing event with one
from an earlier observer.

| Additional site | C1.70 / C1.62 | Read before instruction |
|---|---|---|
| Evaluator | 10459A96 / 10458BC2 | R0–R3, LR, record at R2 |
| Getter | 1045B85C / 1045A988 | R0, LR |
| Mode | 10315A2C / 103150B8 | R0 configuration, bytes +0/+1/+107/+AC/+46C/+46E/+46F/+4D8 |
| Job | 10264962 / 10264826 | R0 mode |
| IIP channel writer | 103C014A / 103BF3AE | byte R0+1, port at [R0+0C], both pitch words |
| AVC opener | 10488BCA / 10487CFA | R0+66 through +68 |
| AVC setup | 104A4CD0 / 104A3E00 | entry and LR |

At each stop take the four live cells and snapshot bytes. The C1.62
expanded observer conditions mode, job, channel and submit stops on
snapshot +35 = 1 (movie); only count that subset. Use the existing
`run_nikon_ddc.py` REC observer and its `LIVE` cell lookup extended
with 3300. D is the
word at mode entry −108h, C1868A70 / C18685F0, also the literal at
phase entry +248h. Log the byte D+12, not an inferred phase from the
clock. Compare FHD family 1, subfamily 0, +107=0. The selector
controls for modes 6/7/10/11/21/25 are separate original-code
replays, not six observed live transitions.

<details>
<summary>Evidence graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-rec-state",
  "label":"Effective profile and evaluator calls across START and STOP",
  "anchor":"nikon-rec-state",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/run_nikon_ddc.py","scripts/check_nikon_reverse.py","scripts/check_nikon_fidelity.py","scripts/check_nikon_rec.py","scripts/check_nikon_w8_transition.py","scripts/check_nikon_live_color.py","scripts/check_nikon_cold.py","scripts/check_nikon_recheck.py","scripts/check_nikon_route_scope.py","scripts/relink_nikon_reverse.py","scripts/relink_nikon_w1_series.py","scripts/check_w8_selector_input.py","scripts/trace_avc_profile_state.py","scripts/run_w8_selector.py"],
  "conditions":"FHD30 N-Log saved, HDMI 10 request, virtual card. HPD at 22 or 36 s; keys at 35 and 38 s. Read-only entry observations.",
  "limits":"PASS for guest state only. Expanded host exits FAIL on QMP reset; reduced C1.70 reverse host PASS. No physical camera, no other paths inferred.",
  "nodes":[
    {"id":"object.nikon-rec-state-judge","label":"Original record evaluator entry","space":"runtime-code","addresses":{"C1.70":"0x10459A96","C1.62":"0x10458BC2"}},
    {"id":"object.nikon-rec-state-stop","label":"Post-STOP BL to evaluator with second argument 2","space":"runtime-code","addresses":{"C1.70":"0x1045A3AA","C1.62":"0x104594D6"}},
    {"id":"claim.nikon-rec-state-poll","label":"In the late HPD arms the measured evaluator runs between successful START and STOP.","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-rec-state-refresh","label":"After STOP the evaluator sees Off at phase 7, then log at phase zero before and after the 3300 qualification rises.","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-rec-state-overlap","label":"In the tested HPD schedules the saved log selection becomes an active N-Log producer during admitted REC.","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-rec-state-selector","label":"In the late HPD arms the first observed +44=0 follows STOP in phase 6 but precedes file close, with 1688 still zero. Profile 2 sees live 1688=1 later at phase zero, before 3300 rises.","anchor":"nikon-rec-state-selector","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"question.nikon-rec-state-worker","label":"Which original worker delays the effective override after HPD during REC?","hypothesis":"open","evidence":["unverified"]}
  ],
  "edges":[
    ["exp.nikon-rec-state","depends_on","claim.nikon-recheck-bl"],
    ["exp.nikon-rec-state","depends_on","claim.nikon-route-phase"],
    ["exp.nikon-rec-state","depends_on","claim.nikon-late-simultaneous"],
    ["claim.nikon-rec-state-poll","depends_on","object.nikon-rec-state-judge"],
    ["claim.nikon-rec-state-refresh","depends_on","object.nikon-rec-state-stop"],
    ["claim.nikon-rec-state-refresh","depends_on","claim.nikon-rec-qualifier"],
    ["claim.nikon-rec-state-overlap","depends_on","claim.nikon-reverse-hpd-start"],
    ["claim.nikon-rec-state-overlap","depends_on","claim.nikon-live-color-raw"],
    ["claim.nikon-rec-state-selector","depends_on","claim.avc-profile-publish"],
    ["claim.nikon-rec-state-selector","depends_on","claim.avc-w8-input-source"],
    ["claim.nikon-rec-state-selector","depends_on","claim.avc-profile-state"],
    ["question.nikon-rec-state-worker","depends_on","claim.nikon-rec-state-selector"],
    ["question.nikon-rec-state-worker","depends_on","claim.nikon-rec-state-refresh"]
  ]
}
```

</details>
