<a id="nikon-lifecycle"></a>
# Which request applies the profile after a late display report?

**C1.70 discovery · C1.62 confirmation · FHD 30000/1001 STANDARD · stock EG,
offline.** The [earlier observation](nikon-rec-state.md#nikon-rec-state-selector)
placed a candidate before file close and live log after it. Is that one
HDMI request held until the writer finishes? **No.** One request keeps
retrying connection. A separate movie event already rebuilds output
during STOP. Its resolved work survives a failed scheduler gate. The
subsequent connection rebuild is too late to explain the first live log.

## Matched interventions

One fresh defaults and record guest per cell. Lever at 20 s, horizon
48 s. Same executable, ten initial hashes equal within build across
N-Log arms, including flash, virtual card, scene and six EX inputs.
Off and HLG change flash only; W and X match each other. A and C keep
HPD low (sham timer, no class report). No lower OPEN supplied. Measure
**every** output-wrapper caller after the two common calls; the letters
below denote START (S), STOP (P) and successful connection (K), with
their output **candidate** byte +44. Numbers are C1.70 / C1.62 unless
identical. Jobs are measured developer register images, **not frames
written or decoded**. Active means accepted START to STOP entry.

| Arm | HPD, keys (seconds) | Subsequent builds | Rejected connection tests at row 6+7 | Total jobs; active | Job RGB / pitch |
|---|---|---|---|---|---|
| A | low, none | — | — | 0; 0 | no sample |
| B | 36, none | K0 | 0 | 65 / 64; 0 | log / 3024 |
| C | low, 35–38 | S1 P1 | — | 78; 62 | Off / 2016 |
| D | 36, 35–38 | S1 P0 K0 | 32+16 / 31+17 | 78; 62 | Off / 2016 |
| E | 22, 35–38 | K0 | 0 | 485 / 484; 0 | log / 3024 |
| H | HLG 36, 35–38 | S1 P0 K0 | 31+17 / 32+15 | 75 / 78; 62 | Off / 2016 |
| L | 36, 35–42 | S1 P0 K0 | 115+13 | 198; 182 | Off / 2016 |
| W | Off 22, 35–38 | K0 S0 P0 | 0 | 472 / 471; 80 | Off / 3024 |
| X | Off 22, none | K0 | 0 | 483 / 484; 0 | Off / 3024 |
| R | D + cause probes | S1 P0 K0 | 31+17 / 32+16 | 78 / 77; 62 | Off / 2016 |
| T | C + cause probes | S1 P1 | — | 78 / 77; 62 | Off / 2016 |
| Q | D + owner and queue probes | S1 P0 K0 | 32+16 | 78 / 76; 62 | Off / 2016 |

**Run PASS, both builds**, for these 12 matched or corroborating arms
per build, including the negative controls. Each admitted run has the
upper request, admission, accepted START, enqueue, STOP, fs_close,
switch, moov, join/joined and close. Separate host PASS: both guests
paused, both exits zero, no quit reset. No timing or PCM certification.
E is a **denial**: two 0:512 returns on effective log, no intent, no
lower OPEN. W is a positive control for simultaneous wide processing
and REC, not log. A has ordinary RGB loads but no developer dump.

B writes 3300 first, then 1688 at 36.301849 / 36.300942 s. In D the
report reaches the handler at 36.497577 / 36.506735. The first +44=0
is at 38.444804 / 38.452317; 1688 changes at 38.766087 / 38.776004,
**before** 3300 at 38.813397 / 38.822914. L moves the same two
property writes to 42.653740 / 42.664084 and 42.667172 / 42.676089.
This contradicts a fixed delay from HPD. H changes **16BF**, not 1688;
the chooser sees 3 instead of 2. In D, H, L, R and Q the last observed
RGB sets match the requested tables **after** STOP. No job in these
runs used that new table set. No active evaluator hit in phase 3;
the phase-2 upper recheck is present, not a periodic poll.

<a id="lifecycle-requests"></a>
## Identify callers, not just timestamps

`static`, `emulated`. Hex runtime addresses, ARM/Thumb masters at
10020000; subtract the base for ROM file offsets only. LR values include
the Thumb bit. The two common builds use saved LR 10542E13 / 1053F29B
(boot path via 105428A0 / 1053ED28) and 105443F1 / 10540879
(post-lever via 10620F68 / 10621428). Both form 1. These labels
identify the caller and epoch, not the earliest boot cause.

* **H1, scoped.** 4206101E with report [1,18] changes display +2D4
  2→1. Registered +2D0 gets 42061200(1). Queue command 2C reaches
  the receiver; match the packet pointer, queue, command and argument.
  Thus “no request at all” is **refuted**. But device index 4 sees
  row +108=6 then 7. There is no successful connection notification,
  output rebuild or 1688 change in active late-HPD REC.
* **H2, connection only.** Rejection arms callback slot 5. Each
  subsequent 45 packet leads to an indirect call with the original
  channel and a new guard test. The row changes 0→5→6→7→0. Success
  at 0 reaches the lower service and 3300; bit 2000, event 6 and
  [SP+24]=10543D15 / 1054019D identify K. This is not a queued +44.
* **H3, supported.** R and T both emit 0410003C and 0410003F
  on CPU1. Follow event, subscriber, indexed latch and zero payload
  to CPU0, wait-word 0→1, take and worker call. Latches 3/5 give
  [SP+24]=10541C65 / 1053E155 and 10541D75 / 1053E265. Latch 5 is
  **not** retry slot 5. Q on C1.62 consumes latch 3 **35,200 ns
  before** the phase-0 transition probe; the worker call still sees
  phase 1. Do not infer ownership by phase alone. STOP reads the
  changed display while 3300 is still 0. T does the same rebuild
  without an HDMI event, but the result is 1 instead of 0.
* In Q the same record pointer connects builder, readback, updater
  and comparison. P changes 1→0, invokes the setter for 40000113
  and resolves [40000113,40010000]. The later K compares 0→0;
  only 40010000 is submitted. The same +44=0 in W selects **Off**.
  The candidate is neither a log bit nor a depth measurement.

<a id="lifecycle-gate"></a>
## H4: work is pending, not the whole recalculation

**Supported for STOP**, not evidence that the builder ran during
active REC. Q observes three separate state machines: row word above,
dispatcher D+12 (0 through 7, then 0), and owner byte
0→2→3→5→6→0. At accepted START the owner is 2. At STOP the 3→5
transition is followed by setting **80h** before D leaves phase 3.
5→6 precedes 0410003F. After phase 7, the owner is still 6 at the
clear, then changes to 0 before the successful second scheduler call.
This mask is unrelated to the worker wake bit of the same value.

| Site or RAM | C1.70 | C1.62 |
|---|---|---|
| D+12 probe / owner byte / transition table | 10319978 / C23E2BBC / 1190AB98 | 10319004 / C23DFF1C / 118F22E0 |
| Change / table reader / store | 103F59EC / 103F69D2 / 103F5A00 | 103F7080 / 103F8068 / 103F7094 |
| Set BL / clear BL / mask word | 103F17EC / 103E9C68 / C1869838 | 103F2F10 / 103EB3B4 / C18693B8 |
| Update / compare / setter BL / resolver BL | 103563FE / 10356512 / 1035651A / 10356548 | 103554C2 / 103555D6 / 103555DE / 1035560C |
| Notify BLX / callback / status test | 1026D19C / 103EE5CC / 103EE7E8 | 1026D060 / 103EFCF0 / 103EFF0C |
| Queue BL / store / base | 103EE7F4 / 10228A90 / C23E3344 | 103EFF18 / 102289E8 / C23E06A0 |
| Load / indirect call / worker | 10228B50 / 10228B52 / 103EE302 | 10228AA8 / 10228AAA / 103EFA26 |
| Scheduler wrapper / mask test / failure branch | 103E8E34 / 1022D380 / 103E8EF2 | 103EA580 / 1022D2B0 / 103EA63E |
| Direct re-entry BL / actual schedule BL | 103E9CD6 / 103E8EF8 | 103EB40C / 103EA644 |
| Pending buffer / copy BLX / STRD | C23B761C / 10353AE6 / 10353AEC | C23B499C / 10352BAE / 10352BB4 |
| Descriptor / rule / collector | 11906FA0 / 1033A8B6 / 1033A90A | 118EE6E8 / 10339F42 / 10339F96 |
| Typed store / chooser | 10101A8E / 1035BEBE | 10101A8E / 1035AF6A |

**Q alone**, virtual ns. Each column is one boot, not a collage.

| Event | C1.70 | C1.62 |
|---|---:|---:|
| Set mask 0→80h | 38000699048 | 38000769752 |
| STOP signal entry | 38001205152 | 38001475160 |
| +44 readback 0 | 38452027288 | 38454595584 |
| Resolver returns, count 0→19 | 38453413840 | 38456686608 |
| Queue count store / worker entry | 38453561752 / 38453666056 | 38456973824 / 38457136176 |
| Scheduler skip | 38453698352 | 38457167168 |
| File close site | 38559390128 | 38560576320 |
| Clear mask / re-entry | 38737787504 / 38737903952 | 38737855848 / 38737972168 |
| Worklist after transfer | 38753067112 | 38752535576 |
| 16A5=0 / 1688=1 | 38775492816 / 38775496648 | 38775264160 / 38775271216 |
| Chooser 2 | 38776301640 | 38776260312 |
| 3300=1 | 38820791016 | 38820984816 |
| K readback 0 | 39053865688 | 39269796000 |
| First complete log RGB set | 41832449744 | 41798291712 |

1. CPU0 delivers 04380001 and the counted dirty vector. The status
   after the getter is Fh; its low three bits pass. The deduplicating
   queue helper sees an empty queue, not an already posted callback.
   Q shows the zero-payload worker stored, count incremented and the
   **same slot** read by CPU1: decimal head 43 / 37, stride 36 bytes,
   capacity 80, next head 44 / 38. BLX loads that worker; the worker
   tail-calls the scheduler wrapper with (0,0). Other callbacks on
   the same ring are not tagged as this request.
2. With the mask set the predicate returns 0, and the taken branch
   bypasses the scheduler call. All 19 pending pointers, including
   the descriptor, remain equal at sampled boundaries through phase 7
   and direct re-entry. T also sees the inhibit but resolves just the
   common key: **0** pending, no log descriptor. This is not a timed
   retry of the dirty callback. A separate owner call on CPU1 after
   the clear supplies a function pointer and 10h. C1.70 also has a
   217h read on this path not seen in C1.62; its relevance is unknown.
3. On success 19 is the **exact prefix** of 216 entries (T: 0→210).
   Match all pointers before and after the 4×count copy to +80C;
   STRD clears pending count +34 and publishes +38. The worklist
   includes the descriptor once. Rule inputs [1,1,0,0,0,0] and
   collector changes 16A5=0 and 1688=1 precede the CPU1 typed writes.
   First REC snapshot 3300/16A5/1688/16BF = 0/0/1/0 still yields
   1:0; after the independent CPU0 3300 write it is 1/0/1/0 and
   0:512. No claim that close itself triggers the clear.
4. Isolated stock Thumb controls, not another boot: the 7×7 transition
   table permits 3→5, 5→6 and 6→0 but not 5→0. All 49 pairs plus
   15 out-of-range controls per build check the return and state.
   Start the scheduler predicate and branch with masks 0, 1, 80h,
   81h before/after OR and BIC of 80h. All 12 paths per build match:
   **any nonzero mask** takes the skip. Zero passes this branch, not
   necessarily the other scheduler guards. No guest decision forced.

<a id="lifecycle-replay"></a>
## Reproduction and attempts that did not answer the question

Base f7b889d plus this change. Use [exact EG inputs](mipu-avc-frame-identity.md#inputs-and-method)
and [reverse HPD](nikon-reverse-hpd.md#reproduction-and-limits)
on the pinned offline Linux arm64 QEMU 9.1.0 build (663416a2), unchanged
virtual media and scene. [Relink](../../scripts/relink_nikon_lifecycle.py)
the existing observer: switchable HPD time and readback only, no altered
processing. ELF SHA-256
`ed359ed1831477e93af4594c6526adaf9076607bc51c9f9d2d69ab08e2092238`.
At the final word position of each MIPU window hash all 412 bytes,
compare the ordered six to master tables with two padding bytes each.
This proves contents at those stores, not that every byte just changed.
Compare full SHA-bound register dumps separately for **every** developer
job. No use of post-production video, new encoder or changed firmware.

[Capture](../../scripts/run_nikon_lifecycle.py) with the existing isolated
Linux runner, read-only master/vendor and a **fresh** output folder per
guest. Use the same binary for every arm. Set LAB_ROWS, LAB_ROW_PC,
LAB_OWNER, LAB_INPUTS, LAB_BARS, LAB_BYTES, LAB_FIXTURE, LAB_W1 and
LAB_QMP_BARRIER to 1, LAB_LANE to 170 or 162. Set LAB_EARLY_HPD=1
only in E/W/X, LAB_START_TRACE=1 only in W/X, LAB_CAUSE=2 only in R/T
and LAB_CAUSE=5 only in Q. Leave other optional flags unset. Use
`capture BUILD MASTER VENDOR OUT/replay --arm late --tone nlog --observer rec
--depth 10 --schedule after_wide --end-at 48`. Change arm to sham
for A/C/T, tone to off for W/X or hlg for H, schedule to preview
for A/B/X or reverse_long for L. Store merged output as OUT.log.
Never concatenate guests.

```sh
# Private absolute paths; position order is enforced independently of directory names.
python3 scripts/check_nikon_movie_gate.py "$build" "$master"
python3 scripts/check_nikon_lifecycle.py "$build" "$A" "$B" "$C" "$D" "$E" "$H" "$L" "$W" "$X" "$R" "$T" "$Q"
python3 -m unittest discover -s tests -p test_nikon_lifecycle.py
```

[Verifier](../../scripts/check_nikon_lifecycle.py): bind CPU, PC and step,
including a step landing on a second breakpoint; check both the typed
store instruction and the following live values. Compare actual initial
manifests, launcher, run, property and guest output evidence. This does
not authenticate a wholly fabricated log. The [public counterexamples](../../tests/test_nikon_lifecycle.py)
cover an altered input, wrong CPU, stale publication, mismatched pending
list, wrong slot and callback. After binding real Q stops, **29/29**
single-field perturbations per build rejected (including saved LR,
retry, rule input key list, mask, owner, prefix, slot, BLX and cache);
restored checks pass. The original [transition controls](../../scripts/check_nikon_movie_gate.py)
do not simulate a card or RTOS.

<a id="lifecycle-pending-validation"></a>
### Stage 34 · STOP snapshot regression

**Host verifier only.** At 633fc53, the test in
[causal](../../scripts/check_nikon_lifecycle.py) selected rows by the
presence of the very count it needed to verify. On each build, rerun
[the matrix above](#nikon-lifecycle) and, after binding stops, call
`causal(rows, i, dispatch, delayed)` on copies of the STOP
`scheduler_gate` row before mask clear. Restore the original row between
cases. No changes to guest logs or code.

| Input | 633fc53 | Fixed |
|---|---|---|
| Original | PASS | PASS |
| Replace pending by 19 zeros (R/Q) or [1] (T) | FAIL | FAIL |
| Same corruption, delete n | false PASS | FAIL |
| Delete both fields | false PASS | FAIL |

These results hold for R/Q (19→216) and T (0→210) on C1.70 and
C1.62. Deleting either field separately at every sampled row also
fails after the fix. All 12 original captures per build pass again,
including host checks. The bypass is confirmed; it does not overturn
the observed transfer. No new firmware execution or hardware claim.

The [observer](../../scripts/run_nikon_lifecycle.py) emits the pair
for ten event types with any nonempty LAB_CAUSE, not for gate_skip
or ordinary probes. The verifier checks the pair by tag and mode
before comparing held contents. For n above 515 an empty array
means **not captured**, not zero pending; it cannot satisfy the
19 or 0 prefix check. Public tests exercise the generated observer
with synthetic reads, including disabled mode, modes 1–5 and the
capacity boundary.

The initial chooser-only check accepted two false histories on each
build: Q's last six RGB writes moved to 38.800 s (before 3300), and
E's two N-Log uploads moved past the first key. Both now fail. Require
complete log/HLG sets after selection, link qualification and the link
selector; in B/E require the first complete set before the first job
and in E before the first key. The stop, RGB and job clocks must agree
with record-guest log order. The seven saved fields match at every
sampled stop. All 24 original captures still pass.

* Before the matched test, the four expanded and one reduced
  [previous runs](nikon-rec-state.md) passed guest replay again.
  Four host failures remain failures, one host PASS. Removing the
  phase-6 selector from each expanded late trace breaks the test.
* A C1.70 socket connection failed before a usable recording trace;
  D is the clean relaunch. Exploratory C1.70 cause probes without
  the mask and one intermediate owner-only probe are not substituted
  for matched R/T/Q.
* **Failed recording controls, retained:** probing the whole shared
  queue from boot (LAB_CAUSE=4 instead of 5) produced four key edges
  but no observed REC key handler, intent or MOV on either build.
  C1.70 still classified HDMI, C1.62 did not; the latter's last
  observed stop was at about 10.046 s. Both hosts paused and exited
  normally. Do not treat either as a profile denial. The reason for
  the divergence is unverified. Q defers only these high-frequency
  queue probes until accepted START. No timing is borrowed from
  another boot. The matched A–D test does not enable them.

Log SHA-256 prefixes in A B C D E H L W X R T Q order:

```text
C1.70 af36ae02844d aae36b123618 bfc1aeca0df2 89af90c469da df15490b87f8 0c9c194a7509
      ebfed0d0fea8 95df87dc3bdb c86f84619e9d 954308968b57 8335cbfa1fd8 d181151b5606
C1.62 eb874e7b080d e9b4301c0c36 5ed15464abd1 45e822070591 b6ceff89f8fc 729d82dadf3f
      fc00392856f5 a20e96d90d72 74ab537c0c18 29f90bc7b626 241cef0f0ddf c3186d8bad2d
```

**Follow-up:** [C1.62 O](nikon-overlap.md) succeeds on withdrawal
with a previously settled producer. This does not turn the late
connection in Q into an active log recording.

**Stage 33 question:** does any ordinary ready-card transition deliver that
unqualified log snapshot through a fresh upper recheck and an RGB
load while still recordable? The short observed interval by itself
proves neither. Hardware NO-GO.

<details>
<summary>Evidence graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-lifecycle",
  "label":"Matched display and movie requests through the deferred profile scheduler",
  "anchor":"nikon-lifecycle",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/run_nikon_lifecycle.py","scripts/relink_nikon_lifecycle.py","scripts/check_nikon_movie_gate.py","scripts/check_nikon_lifecycle.py","scripts/check_nikon_cold.py","scripts/check_nikon_fidelity.py","scripts/check_nikon_live_color.py","scripts/check_nikon_rec.py","scripts/check_nikon_reverse.py","scripts/run_nikon_ddc.py","scripts/relink_nikon_reverse.py","scripts/run_w8_selector.py","scripts/trace_avc_profile_state.py"],
  "conditions":"FHD30 STANDARD, saved HDMI 10, matched 48 s cold boots. Independent owner table and scheduler branch controls.",
  "limits":"Guest lifecycle and model register images only. Full-queue-from-boot controls fail REC. No active log recording, physical format, writer timing or hardware inference.",
  "nodes":[
    {"id":"object.nikon-lifecycle-owner","label":"Original movie transition setter","space":"runtime-code","addresses":{"C1.70":"0x103F59EC","C1.62":"0x103F7080"}},
    {"id":"object.nikon-lifecycle-gate","label":"Scheduler nonzero-mask veto predicate","space":"runtime-code","addresses":{"C1.70":"0x1022D380","C1.62":"0x1022D2B0"}},
    {"id":"claim.nikon-lifecycle-retry","label":"During late HPD REC the pending connection retries without a successful connection-triggered rebuild in phase 3.","anchor":"lifecycle-requests","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-lifecycle-stop","label":"STOP independently dispatches the first changed candidate even before the 3300 qualification rises.","anchor":"lifecycle-requests","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"condition.nikon-lifecycle-pending","label":"Require both pending fields by observer mode and event tag; missing n bypassed STOP validation at 633fc53.","anchor":"lifecycle-pending-validation"},
    {"id":"claim.nikon-lifecycle-mask","label":"The STOP dirty wake executes but mask 80h vetoes scheduling; after clear the same 19 descriptors prefix the 216 transferred entries.","anchor":"lifecycle-gate","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-lifecycle-active","label":"The tested late HPD schedules deliver N-Log RGB to an active recording developer job.","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-lifecycle-upload","label":"In Q, the first complete log RGB upload follows 3300 qualification, not just the earlier profile choice.","anchor":"lifecycle-gate","hypothesis":"supported","evidence":["emulated"]},
    {"id":"question.nikon-lifecycle-overlap","label":"Can an unqualified log state reach both upper recheck and active RGB programming on a ready-card path?","hypothesis":"open","evidence":["unverified"]}
  ],
  "edges":[
    ["exp.nikon-lifecycle","depends_on","question.nikon-rec-state-worker"],
    ["claim.nikon-lifecycle-retry","depends_on","claim.nikon-output-request"],
    ["claim.nikon-lifecycle-stop","depends_on","claim.nikon-output-stop"],
    ["question.nikon-lifecycle-overlap","depends_on","claim.nikon-start-init"],
    ["claim.nikon-lifecycle-retry","depends_on","claim.nikon-rec-state-selector"],
    ["claim.nikon-lifecycle-stop","depends_on","claim.nikon-lifecycle-retry"],
    ["claim.nikon-lifecycle-stop","depends_on","claim.avc-w8-input-source"],
    ["claim.nikon-lifecycle-mask","depends_on","condition.nikon-lifecycle-pending"],
    ["claim.nikon-lifecycle-mask","depends_on","object.nikon-lifecycle-owner"],
    ["claim.nikon-lifecycle-mask","depends_on","object.nikon-lifecycle-gate"],
    ["claim.nikon-lifecycle-mask","depends_on","claim.nikon-lifecycle-stop"],
    ["claim.nikon-lifecycle-mask","depends_on","claim.avc-profile-publish"],
    ["claim.nikon-lifecycle-active","depends_on","claim.nikon-lifecycle-mask"],
    ["claim.nikon-lifecycle-upload","depends_on","claim.nikon-lifecycle-mask"],
    ["question.nikon-lifecycle-overlap","depends_on","claim.nikon-lifecycle-upload"],
    ["question.nikon-lifecycle-overlap","depends_on","claim.nikon-lifecycle-active"],
    ["question.nikon-lifecycle-overlap","depends_on","claim.nikon-recheck-bl"]
  ]
}
```
</details>
