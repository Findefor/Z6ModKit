# Early long REC: locate the missing transition before STOP

<a id="nikon-hold-drain"></a>
## Question and prediction

Did the route-0 callback remain queued, did an already-armed AVC ending
event fail to arrive, or did MOV finalization stall after drain? These
hypotheses predict different first missing witnesses. Replay the
[#74 early hold](https://github.com/Findefor/Z6ModKit/blob/d720da4/docs/experiments/nikon-late-rec.md#nikon-late-matrix) in independent
cold guests: FHD Off, lever at 20 s, modeled HPD at 22 s, REC keys at
25/38 s, virtual XQD, end at 48 virtual s. Move depth, rate or HPD
independently. **Hardware NO-GO.**

**C1.70 exploratory and C1.62 decisive regression: PASS for path
observation; held 10-bit clip not closed.** The route wake arrives,
then native mask-2 publication and the first configuration copy run.
The next modeled IIP live-view channel-0 service does not run with the
gates off. Upper STOP is notified with argument 0; no AVC end command or post-START
closure sequence is observed. The C1.62 regression and independent
C1.70 phase capture both give direct gate register witnesses.

<a id="nikon-hold-drain-order"></a>
## First divergence

The 30p validator joins the native upper observation sites to the typed
request, admission, successful matching START and STOP event sequence.
Removing START or substituting a different request or failed START
must fail even when the probe PCs and gate trace are unchanged.

**STOP probe correction:** `1045B990` (C1.70) and `1045AABC` (C1.62)
are entry PCs, not return PCs. Each stub sets mask `0x20` through a
tail branch to the native flag setter. The probe reads incoming R0
before it is replaced by the flag-object address. Zero is the
observed notification argument, not a return status or drain result.

1. **The callback is late, not missing.** The index-0 send-B stack
   message C53F1514, set object C18107DC, mask 0x40, wait handle
   0100015E, CPU0 dispatch R4 and targets 1057FFE3 / 1057A803
   (C1.70 / C1.62) match. The original wait returns 0 before the
   following indices and the trigger for mask 2. C1.70 callback
   bracket 30.988257984–31.014091856 s; C1.62
   30.987590640–31.014117968 s. The [#71 code landmarks](nikon-lane-delay.md#nikon-lane-delay-sites)
   are reused; its preview timestamps are not joined to REC. The
   8-bit hold also completes this wait and then publishes mask 2.
2. **The first configuration change is not missing.** After START,
   template +0xAC moves 1→5, with a contiguous 0x428 copy and same
   configuration observed before/after filtering, followed by the
   0x2F90 copy site. Only the original 2016 FHD channel-8 write
   appears in either 10-bit hold by 48 s; no 3024 commit. The
   observed config is not a joined image generation.
3. **Direct phase observers.** Native MMIO reaches modeled IIP base
   0x20100000. At +0x2000, 0x120 clears the CH_START bit; at +0x2608,
   zero clears IN_MODE. On both builds the next callback still shows
   the old count but skips the active output loop, clears row state,
   and resets the count. The first *logged* zero is one tick later:

   | Phase (virtual s) | C1.70 | C1.62 |
   | --- | ---: | ---: |
   | Last gate with CH_START=1 / IN_MODE=3 | 31.014091856 | 31.014117968 |
   | Write +0x2000 ← 0x120 | 31.018029768 | 31.017641824 |
   | Write +0x2608 ← 0 | 31.018029864 | 31.017641920 |
   | First skipped active service (old count 152 / 154) | 31.047461856 | 31.047487968 |
   | TG 5111→5109 | 31.053811096 | 31.053758024 |
   | First logged zero count | 31.080831856 | 31.080857968 |

   The TG change is later than the skipped service and SIF timer
   callbacks continue. The #74 last marked jobs at 31.021069320 /
   31.020473432 s belong to separate guests; no per-frame join is
   asserted. Both phase controls match their own baselines in initial
   hashes and the measured callback, config, clocks, STOP and drain
   witnesses. Both gate inputs change; no independent one-register
   intervention was run.

   **#80 acceptance correction.** Timestamp-only joins admitted a later
   same-tick MMIO write as a prior cause and skipped the terminal gate.
   Replay consumes the log in order, validates the register pair even
   on the final gate, and checks the predicted counter only on receipt
   of a successor. A terminal cutoff without a successor has no observed
   next counter and cannot prove the first zero. Swapped equal-time
   events, wrong terminal state and wrong next count fail. All nine
   original comparisons (three observer, depth, rate, both HPD, relink
   and CTA) pass again; no measured times or conclusions change.

4. **No terminal drain command.** The 10-bit holds never write AVC
   model MMIO 0xC00←0x2000, which sets ending, clears input
   addresses and arms a 1 ms one-shot. Both have 492 further
   ordinary syncs after the upper STOP, not ending syncs or new
   source frames; no post-START fs_close, switch, moov, join,
   joined, close or extracted movie. Exclude an unrelated startup
   close(0). This does not show which native decision withholds
   the command, or prove that the stopped IIP alone causes it.

<a id="nikon-hold-drain-controls"></a>
## Independent controls

Virtual seconds; 0x40 duration bounds use adjacent clock witnesses.
Log prefixes are SHA-256 identifiers of private captures.

| Build / arm | 0x40 elapsed | START → upper STOP | First logged IIP zero after reconfig | AVC end / MOV | Log prefix |
| --- | --- | --- | ---: | --- | --- |
| C1.70, 10 / 30000/1001 / 22.000 | 8.649243–8.708447 | 25.935725088 → 31.600841928 | 31.080831856 | absent / none | b3fa99b89e9720af |
| C1.62, 10 / 30000/1001 / 22.000 | 8.648576–8.682864 | 25.933263256 → 31.600856496 | 31.080857968 | absent / none | 2c1527877118a4d2 |
| C1.70, phase overlay, same inputs | 8.649243–8.708447 | 25.935725088 → 31.600841928 | 31.080831856 | absent / none | 2430acc5f831f460 |
| C1.62, phase overlay, same inputs | 8.648576–8.682864 | 25.933263256 → 31.600856496 | 31.080857968 | absent / none | b616c9c0fc47a31a |
| C1.70, 8 / 30000/1001 / 22.000 | 8.647884–8.687005 | 25.933849864 → 38.000807592 | not a cutoff | 38.312170000 / 360 coded, 359 presented | 023919429930d04f |
| C1.70, 10 / 30000/1001 / 22.016 | 8.651219–8.708460 | 25.934107480 → 31.600814104 | 31.114214912 | absent / none | d942ac5c438a1511 |
| C1.62, 10 / 30000/1001 / 22.016 | 8.616277–8.675103 | 25.932916640 → 31.600847616 | 31.080857968 | absent / none | bb4a00a4552f3964 |
| C1.70, 10 saved / 25 / 22.000 | 8.640180–8.692899 | no upper request | not a REC | absent / none | 259c72d256043569 |

At 8 bits W8 stays at 2016 and IIP turns continue during the
hold. 5109 also occurs during successful recording and recovers
to 5111; this TG value is not sufficient for the failure.
The command at 38.311170000 s arms the observed ending pulse exactly
1 ms later. fs_close at 38.561141024 s; moov at 38.567373720 s,
joined(0) at 38.570243920 s and subsequent successful close. The
same guest's MOV passes structure/sample-table checks (360×1001
ticks at timescale 30000). On the phase overlay (log
12ac99bebea40149), all 211 channel-0 checks after mask publication
and before STOP are CH_START=1 / IN_MODE=3; the STOP, drain and
MOV witnesses are unchanged. Both 8-bit runs had **host FAIL**
(QMP quit reset) after the guest 48 s marker; guest closure PASS.
No PCM or physical claim.

Changing saved rate 0x0C02 4→5 gives a SIF period near 40 ms,
base/CTA readback and class 1; selector and live depth remain 1,
live 0x1620=5. Both REC key downs and ups are observed; no intent,
trigger, upper request or START by 48 s. The C1.70 BL at
10541560 is a different parent from 10543DB6; the index-0 object
C53F14DC still wakes through the same callback target. Narrow
preview commit at 31.916811800 s. The wait persists without REC;
a **matched 25p REC-to-STOP/drain comparison is BLOCKED**, not
a successful 25p hold. The retained DDC fixture advertises CTA
VIC 34; do not infer a 25p hardware admission restriction.

**25p sink control (C1.70).** Would changing the single advertised VIC
restore the request? Relinking the HDMI object with the original VIC 34
(log b1c9b91ddf43bfe2) reproduces the initial 25p report, including
the 31.916811800 s narrow commit. With VIC 33 (903a9db74e35a590)
the parser sees a different CTA block and the commit moves to
31.877186136 s (−39.625664 ms). The 35 event lines and 46 DDC rows
apart from that CTA hash agree. Both runs reach 48 s, host PASS.
The same route-0 wait spans 8.640180096–8.692899376 s on both,
live selector stays 1 and neither produces an intent or upper request.
Thus this change alone is **not** sufficient for the matched recording;
it does not establish a general 25p restriction.

On C1.70, HPD +16 ms leaves START and the early unclosed STOP
trajectory in place. The first logged zero is later by 33.383056 ms
(approximately one model IIP tick); the upper STOP is earlier by
27.824 µs. The callback bracket is 31.019994360–31.023511736 s,
while wait return is 31.023603536–31.047474912 s. A TP witness
separates the brackets without changing message identity or
event order. On C1.62, the same HPD shift leaves the first zero
unchanged and STOP moves −8.880 µs. Both shifted holds still have
492 post-STOP ordinary syncs and no terminal command; wait-duration
bounds overlap their respective baselines. This is not a fixed
one-tick displacement across builds, a fixed +16 ms STOP offset or
a measured firmware timeout. An in-memory mutation on the shifted
C1.70 log (callback message R4 +4 with the same mask/target/window)
is rejected.

<a id="nikon-hold-drain-replay"></a>
## Reproduce privately

Reuse the [#71 recipe](nikon-lane-delay.md#nikon-lane-delay-replay),
QEMU 9.1.0/base ELF SHA-256
dc0555efd60b72efe4e0d96ab67347013202137ec721f0895576c47f24e187da.
Mount the model, per-build untouched masters, pinned upstream scripts
and verified cold factory snapshot read-only. Only the output is
writable; use --network=none --pull=never --rm and a fresh directory
with a sibling log per capture.

The [optional phase overlay](../../patches/nikon-hold-drain.patch)
logs two IIP registers and the guard inputs without changing them.
Compared ELF SHA-256:
75af7a581ae747da08a229d96087f7fa27724ec2e5f1620cd58e49a291a028ca.
Observed model source SHA-256 prefixes before the optional patch:
expeed6_iip.c b8e669d563df777f, expeed6_sif.c b716ff8f427cd300,
expeed6_h264.c 9e69f2949c461cd6. In the pinned Linux build, compile just
the patched IIP source with the same flags as hw_arm_expeed6_iip.c.o,
then use the link command from ninja -t compdb -x c_LINKER_RSP;
replace only the IIP object and output path. Keep the original
volume read-only and retain [upstream terms](../../patches/COPYING).

For the two 25p sink controls, instead recompile only expeed6_hdmi.c
at /out/expeed6_hdmi.c with -I../hw/arm and the original command's
other flags, replacing just its object at link. Next to that source
write nikon_edid.h using the exact format in run_nikon_ddc.prepare_board
with check_nikon_hold_drain.sink_payload(34) or (33). Compare both
objects: only zero-based byte 4237 (34→33) and 4359 (248→249) differ.
Object SHA-256, 34 then 33:
`d7c4b9c15283fff9c7d0abb5abec12166e58a09f16cbf07876ba982cdbe1c92b`,
`a0205b63025c34728195786f1ace774f88cdc5e10e1a48669a89573e30a9c4e6`.
Use --rate 25 --cta 34 or --rate 25 --cta 33 on the corresponding
pinned ELF. Compare relinked 34 against the original --rate 25 using
--perturbation relink, then 33 against relinked 34 using --perturbation
cta. Do not compare 33 to a different observer, rate or HPD.

```sh
python3 /tools/run_nikon_hold_drain.py "$build" /master /vendor /out/replay /factory > "$log" 2>&1
# Independent controls: --depth 8, --rate 25, --hpd-ms 22016, or --gates with the phase ELF.
"$py" -B scripts/check_nikon_hold_drain.py "$baseline" --master "$master" \
  --control "$control" --perturbation "$changed"   # depth, rate, hpd, observer
"$py" -B -m unittest discover -s tests -p test_nikon_hold_drain.py
```

Verify upstream pin/tools, untouched master and embedding, initial
flash/card/factory/scene/six exMCU reply hashes, delivered REC keys,
DDC parser hashes and HPD. Factory, scene and replies are rechecked
after capture. Mutable initial flash/card use the pre-boot manifest.
Depth/rate each substitute the flash only; HPD and observer inputs
match the reference byte for byte. No bar markers, per-pixel census
or plane dumps were enabled for these guests. Initial file hashes,
settings and masters match the corresponding #74 hold controls on
each build; the ELF/observers differ.

**Next:** follow what drives the [native AUX gate writers](nikon-hold-origin.md#nikon-hold-origin-writers)
and native scheduling from the upper STOP notification to the missing
codec command.
Obtain a truly accepted 25p control before comparing stop/drain
delay; identify any separately substituted EDID.

<!-- research-graph -->
```json
{
  "id":"exp.nikon-hold-drain",
  "label":"Locate the first missing IIP service and separate recording STOP from AVC ending",
  "anchor":"nikon-hold-drain",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/run_nikon_hold_drain.py","scripts/check_nikon_hold_drain.py","scripts/check_nikon_lane_delay.py","scripts/check_nikon_lane.py"],
  "conditions":"Independent cold offline QEMU guests. FHD Off, lever at 20 s and REC keys at 25/38 s. Modeled late HPD, identical FAT and scene, distinct depth/rate/edge perturbations. State observer plus one-variable IIP-gate overlay. Equal-time MMIO follows log order; terminal gate state checked, successor counter only when present.",
  "limits":"The IIP phase observer tracks two model inputs, not the native owner issuing the writes. Codec end command absent, not a tested cause of non-closure. C1.70 25p in this fixture has no observed upper request; matched START/STOP delay unavailable. Hardware NO-GO.",
  "nodes":[
    {"id":"claim.nikon-hold-drain","label":"The matching 0x40 callback wakes its waiter and config publishes 1 to 5; IIP service stops before the early upper STOP notification, with no AVC end command, ending sync or MOV closure by 48 s in the tested 10-bit requests.","anchor":"nikon-hold-drain-order","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-hold-iip-gate","label":"In the direct phase holds on both builds, CH_START bit 0 clears and IN_MODE becomes zero before the first IIP callback that skips active channel-0 service.","anchor":"nikon-hold-drain-order","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-hold-callback-missing","label":"The early hold fails because the route-0 mask-0x40 callback never wakes its caller, or because an already-armed codec terminal pulse is lost.","anchor":"nikon-hold-drain-order","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-hold-hpd-phase","label":"A 16 ms HPD shift moves the first logged IIP zero by roughly one IIP tick on C1.70 and not on C1.62; neither shifted guest reaches an end command, and their upper STOP times barely move.","anchor":"nikon-hold-drain-controls","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-hold-25p-vic","label":"Replacing VIC 34 with VIC 33 alone restores the upper 25p REC request on this fixture.","anchor":"nikon-hold-drain-controls","builds":["C1.70"],"evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-hold-25p","label":"How does the accepted-REC delay vary with rate when the fixture admits and starts recording at both rates?","anchor":"nikon-hold-drain-controls","builds":["C1.70"],"evidence":["unverified"],"hypothesis":"open"},
    {"id":"question.nikon-hold-iip-owner","label":"What upstream request drives the native AUX gate clears during REC, and what condition prevents submission of the AVC end command?","anchor":"nikon-hold-drain-order","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.nikon-hold-drain","depends_on","claim.nikon-lane-route-gap"],
    ["claim.nikon-hold-drain","depends_on","exp.nikon-active-w8"],
    ["claim.nikon-hold-iip-gate","depends_on","claim.nikon-hold-drain"],
    ["claim.nikon-hold-callback-missing","depends_on","claim.nikon-hold-drain"],
    ["claim.nikon-hold-hpd-phase","depends_on","claim.nikon-hold-drain"],
    ["question.nikon-hold-25p","depends_on","claim.nikon-hold-drain"],
    ["question.nikon-hold-25p","depends_on","claim.nikon-hold-25p-vic"],
    ["question.nikon-hold-iip-owner","depends_on","claim.nikon-hold-iip-gate"]
  ]
}
```
