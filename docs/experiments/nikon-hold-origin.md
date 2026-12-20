# Early REC: who clears IIP, and what clocks STOP?

<a id="nikon-hold-origin"></a>
## Question and prediction

The [held-REC experiment](nikon-hold-drain.md#nikon-hold-drain-order)
observed two IIP gate clears followed by an upper STOP notification,
with neither the AVC end command nor a closed MOV. Is STOP paced by
the first REC, HPD / the video reconfiguration, or another input?
Compare independent cold guests: move only the first REC by +500 ms,
only modeled HPD by ±500 ms, then only one scheduled Ex MCU packet
by +500 ms at HPD 22.0 and 22.5. Keep the second REC at 38 s and
the end at 48 virtual s.
Check delivery of both REC keys, unchanged input hashes and matching
START before comparing STOP. **Hardware NO-GO.**

**C1.70 exploratory PASS; C1.62 decisive regression PASS.** This is
path and timing attribution, not evidence of 10-bit encoding.

<a id="nikon-hold-origin-writers"></a>
## Gate writers and STOP are different native operations

Thumb runtime PCs below; master load base `0x10020000` (subtract
the base for file offsets). Source: original hashed EG masters, the
[existing AUX worker landmarks](avc-stop-pending.md#avc-producer),
the new MMIO observer and the existing upper notification stop site.

| Landmark | C1.70 | C1.62 |
| --- | --- | --- |
| AUX worker entry | `103B7222` | `103B64C6` |
| AUX BL → CH_START clear store | `103B7384` → `103BF7D8` | `103B6628` → `103BEA3C` |
| AUX BL → IN_MODE clear store | `103B7390` → `103BF9D2` | `103B6634` → `103BEC36` |
| Upper dispatcher indirect call → STOP entry | `10315624` → `1045B990` | `10314CB0` → `1045AABC` |

The AUX code selects each hardware channel from the per-worker bytes
at `+0x34/+0x36`. Its first leaf masks off the low nibble; the second
stores zero to the IN_MODE register. Both references see the two
stores on CPU1 with the same stack, 96 ns apart. Register operands
bind the exact Thumb `STR` instructions to `20102000: 0x121 → 0x120`
and `20102608: 3 → 0`. These clears follow the matched 0x40 wake and the
first configuration copy; the next modeled IIP turn skips active
channel-0 service and subsequently reports a zero count. No one-register
causal intervention or frame-generation join was made.

At STOP, the existing GDB site on CPU0 sees an incoming `r0=0`
and the Thumb return link of the queue dispatcher’s `BLX r1`. The
STOP stub replaces R0 with its flag-object address and tail-branches
to the native setter with mask `0x20`; **zero is not a STOP return
value**. The previously reported “STOP returns 0” is corrected in
the [#80 card](nikon-hold-drain.md#nikon-hold-drain-order). The
observed R1 agrees with the literal-derived stage-4 state argument
(`C1868B70` / `C18686F0`). The static stage-4 tails
`10326EC8 → 10662E54` / `10326554 → 10665B68` preserve the dispatch
link and branch to the STOP stub. This matches the observed link and
argument; the stage-4 entry itself and production of the queue item
were not separately observed.

<a id="nikon-hold-origin-clock"></a>
## Clock attribution

The pinned launcher [`run_emulator.sh`](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/scripts/emu/run_emulator.sh)
supplies `9:3:4:11.6+2`: class 2, command 9, subtype 3 and four
payload bytes. The [model scheduler](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/z6ii_exmcu.c)
interprets this as a first push at 11.6 s and period 2 s. That includes
31.6 s. The single-push contrast keeps identical 256-byte blocks
(SHA-256 `89ed21edf7b824a7c67b3905db898a94390721da060283d9cf4330ac4f55e776`),
all pushes through 29.6, and the original cadence from 33.6 onward;
instead of delivering the nominal 31.6 push, schedule it at 32.1.

The two gate writes are unchanged on each build while the notification
moves with the packet, with the same CPU0 link and argument. Thus STOP
tracks this synthetic packet in the tested hold, not a fixed wait
following the IIP cut or a physical timeout. The continued model syncs
are ordinary; no command is observed that would arm a terminal IRQ.

| Build / arm | START (s) | CH_START cutoff (s) | STOP notification (s) | Log SHA-256 prefix |
| --- | ---: | ---: | ---: | --- |
| C1.70 reference | 25.935725088 | 31.018029768 | 31.600841928 | `9b0fa8b683f64f9e` |
| C1.70 push +500 ms | 25.935725088 | 31.018029768 | 32.101018192 | `5b4a4b995630ee9d` |
| C1.62 reference | 25.933263256 | 31.017641824 | 31.600856496 | `da6ff0c4f5c8eeb8` |
| C1.62 push +500 ms | 25.933263256 | 31.017641824 | 32.101116232 | `51e3a159b1f71ba2b` |

STOP moves +500.176264 ms on C1.70 and +500.259736 ms on C1.62.
Each pair reaches 48 s (host PASS). Both builds have 492 ordinary
post-STOP syncs in the reference and 477 after shifting the packet.
No registered ending command or ending sync, closure stages, or extracted MOV in
any of these four runs.

The receiver chain from the Ex MCU block to the queued callback and
the conditions for native close versus no close remain open.
Next, observe the upper mask-0x20 consumer and its call to the native
STOP helper (`1045C4EE` / `1045B61A`) in the same cold guest before
attributing the missing command to any lower decision. The separate
[mode-2 execution](avc-stop-pending.md#movie-mode2) is not part of
this trace.

The original matched C1.70 8-bit path with the same nominal push
schedule keeps servicing IIP and closes after the second REC.
The packet is not an unconditional STOP override in the driver.

**Independent first REC (C1.70).** At 25.500 s instead of 25.000 s,
the first REC reaches START at 26.034414008 s (+98.688920 ms);
the STOP notification changes only +8.368 µs (31.600850296 s).
The CH_START cutoff is 31.017693144 s; no AVC end or MOV by 48 s.
Guest and host PASS (`b165757ffec6444e`). Thus STOP does not move
with the first REC key or with START by the same elapsed interval.

**HPD −500 ms (C1.70).** HPD at 21.500 s changes the trajectory:
the first REC key is delivered but there is no upper intent,
request or START before the second key. After lane publication the
AUX writes occur in the opposite order, IN_MODE clear at
30.584470832 s then CH_START clear at 30.587765704 s. The wide
preview commit at 31.822312224 s is not an active-recording commit.
The 38 s key instead reaches START at 38.319924056 s; no STOP,
AVC end or MOV by 48 s. Guest and host PASS (`bae7c57e6eeba13a`);
a matched first-REC-to-STOP timing comparison for 21.500 s HPD is
**BLOCKED**. The unchanged 31.6 s push does not invoke this STOP
without an accepted first REC in this arm.

**HPD +500 ms (both builds).** The first key still reaches START, but
the cutoff moves approximately +501 ms and STOP only +232 ms. This
is a different outcome, not the reference hold at a shifted clock.

| Build / arm | CH_START cutoff (s) | STOP (s) | Native successful close (s) | Log SHA-256 prefix |
| --- | ---: | ---: | ---: | --- |
| C1.70 HPD +500 ms | 31.519014112 | 31.833301816 | 31.918669160 | `b3f1f90a9669cd86` |
| C1.62 HPD +500 ms | 31.519325000 | 31.833011888 | 31.921167424 | `1752460deceb8df8` |
| C1.70 HPD +500 ms, push +500 ms | 31.519014112 | 32.100863800 | not reached | `656fc0876011128b` |
| C1.62 HPD +500 ms, push +500 ms | 31.519325000 | 32.100834152 | not reached | `f70b476c41d5fa10` |

With HPD +500 ms alone, both guests traverse `fs_close`, switch,
`moov`, join and a successful close before the second key. Each
file has 150 coded / 149 presented samples, all 1001 ticks at
timescale 30000, and 240,240 stereo PCM frames at 48 kHz
(5.005 s of coded video and PCM). `ffprobe` confirms both picture
counts with/without edit-list application and the PCM duration.
The first resumed IIP counts
are at 32.215477136 / 32.248847136 s (C1.70 / C1.62), after
closure. The first 3024 commit is at 32.110152928 / 31.823138624 s:
on C1.62 this precedes notification, so pitch alone is not a STOP
marker. Neither
capture contains `AVC 0xC00 ← 0x2000` or an ending sync.
**The original logs do not establish AVC end absence.**

<a id="nikon-hold-coverage"></a>
### Acceptance correction to #86 (ee7376bd67a85ccb0162e2e8ee7b4398efb68c37)

The original 22.5 s HPD logs each register six arm rows and 650 / 651
sync rows (scheduled 31.6 / 32.1). They lack independent final counters:
both channels **INCOMPLETE**, end **not registered**, regardless of MOV.
No stock closure stage, sample count or audio outcome is inferred from
AVC telemetry. For a counted observer, each channel separately needs
typed rows and consecutive zero-based ordinals, monotone times, a final
row count and a terminal-event count immediately before the 48 s pause.
An ending sync must be last. Counters separate dropped log records from
an instrumented zero, not from behavior outside the observer.

Replayed both original pairs: C1.70 / C1.62 PASS for file outcomes.
After the cutoff at HPD 22.5, 31.6 push, the **first active gate** is
32.182120192 / 32.215477136 s at count zero; **first positive count**
is 32.215477136 / 32.248847136 s. Neither appears in either 32.1 arm.
Removing either channel, its last row or truncating an arm after 3072
does not change file evidence. The affected channel cannot certify absence.

**Correction to #88 (f10c2008176602a464afc21a839ad8cd7a70b0c1).**
Comparing first close with positive count alone accepted a gate at
31.910 s, close at 31.920 and count at 31.943367. Require strictly
STOP < first close < first active gate < first positive count.
On the 32.1 s control also check both negative observations separately.
A synthetic final active gate at 47.993154976 s with no subsequent count
formerly passed on both builds; now rejected without changing MOV/AVC.
Missing or equal times cannot certify the restart, independently of
MOV structure or AVC coverage. C1.70 (six controls) and C1.62
(four controls), including the matching #80 paths, replay unchanged.
The 31.6 close times are 31.918669160 and 31.921167424 respectively.
Run the replay below and test_nikon_hold_origin.py for the counterexample.

At the same 22.500 s HPD, changing **only** the 09:03 push to 32.1
moves STOP by +267.561984 / +267.822264 ms (C1.70 / C1.62) while
leaving START and both exact AUX stores unchanged per build. Neither IIP
restart nor 3024 commit nor native file-close stage appears by
48 s. No registered end command or ending sync; no MOV. All four late-HPD guests and
hosts PASS for observation. The timing and closure therefore depend
on the combination of HPD phase and the modeled push; they do not
follow one fixed post-push delay across the tested arms. This does
not identify the exact readiness check, or prove that either IIP
recovery or this AVC command is necessary for closure in general.

<a id="nikon-hold-origin-replay"></a>
## Reproduce privately

Use the [#80 read-only replay recipe](nikon-hold-drain.md#nikon-hold-drain-replay)
to build a separate ELF. Apply the #80 gate patch first, then
[the caller observer](../../patches/nikon-hold-origin.patch). Recompile
only `expeed6_iip.c` and link to a new file, using the original object
and linker commands. The stock base ELF remains
`dc0555efd60b72efe4e0d96ab67347013202137ec721f0895576c47f24e187da`;
the new observer ELF is
`e068f2fd995ba6d848ac1a165dafd5474740fe670a78ec37f80765745904ea53`.
Only the existing finished probe reads LR/SP in addition to the prior
state; it does not add a breakpoint. Inputs are unchanged firmware,
factory snapshot, flash settings, blank virtual card, scene, fixed DDC
blocks, six Ex MCU replies and the complete schedule of model pushes.
Only the modeled deadlines named by each arm change. `timed_exmcu` is a
host launch ledger, not proof of receipt by the guest CPU. No camera,
firmware writes, or network.

```sh
# One fresh guest per arm; retain a sibling log as in #80.
# Omit --rec-late and --hpd-early for the C1.62 regression.
python3 /tools/run_nikon_hold_origin.py "$build" /master /vendor /out/replay /factory "$arm" > "$log" 2>&1
"$py" -B scripts/check_nikon_hold_origin.py "$reference" --master "$master" \
  --original "$phase" --rec-late "$rec_late" --hpd-early "$hpd_early" --push-late "$push_late" \
  --hpd-late "$hpd_late" --hpd-late-push-late "$late_hpd_and_push"
"$py" -B -m unittest discover -s tests -p test_nikon_hold_origin.py
```

**Negative controls.** A stale PC with an otherwise valid gate-write
timestamp and correct model values is rejected. Wrong native operand
address or value, a missing log row and a substituted timed packet
hash also fail. A second HD line at the selected MMIO time (even
with equivalent zero-padded hex) cannot replace the bound last
write; the HO row must be adjacent to the unique numeric HD event
that last precedes the matched skip. The late-HPD contrast checks
the coded, edited and PCM timelines, order of close and IIP restart,
independently of terminal sync and command coverage. All nine comparisons from #80
were rechecked with their original inputs and the updated shared parser.

<!-- research-graph -->
```json
{
  "id":"exp.nikon-hold-origin",
  "label":"Bind the native AUX gate writers and isolate the modeled early STOP clock",
  "anchor":"nikon-hold-origin",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/run_nikon_hold_origin.py","scripts/check_nikon_hold_origin.py","scripts/run_nikon_hold_drain.py","scripts/check_nikon_hold_drain.py"],
  "conditions":"Cold QEMU FHD 30000/1001 Off 10-bit requests. Original second REC at 38 s and run to 48 s. Separate first REC, HPD and one timed Ex MCU push contrasts. Read-only gate PC/LR/operand witness and the existing upper STOP observation.",
  "limits":"Timed pushes are host-scheduled synthetic inputs. A moved push is not a measured physical timeout. No receiver-to-queue handoff or lower AVC end-withholding condition proved. No hardware run.",
  "nodes":[
    {"id":"claim.nikon-hold-restart-order","label":"Original HPD 22.5 and push 31.6: first close precedes the active gate and then the first positive IIP count on each build. Neither recovery observation at 32.1 through 48 s.","anchor":"nikon-hold-coverage","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-hold-coverage","label":"The four original late-HPD logs lack independent arm and sync totals; MOV closure can be checked but AVC end absence cannot.","anchor":"nikon-hold-coverage","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"object.nikon-hold-aux-ch-start","label":"Stock AUX worker CH_START clear store","anchor":"nikon-hold-origin-writers","space":"runtime-code","addresses":{"C1.70":"0x103BF7D8","C1.62":"0x103BEA3C"}},
    {"id":"object.nikon-hold-aux-in-mode","label":"Stock AUX worker IN_MODE clear store","anchor":"nikon-hold-origin-writers","space":"runtime-code","addresses":{"C1.70":"0x103BF9D2","C1.62":"0x103BEC36"}},
    {"id":"object.nikon-hold-stop-notification","label":"Upper STOP mask-0x20 notification entry","anchor":"nikon-hold-origin-writers","space":"runtime-code","addresses":{"C1.70":"0x1045B990","C1.62":"0x1045AABC"}},
    {"id":"claim.nikon-hold-aux-writers","label":"CPU1's AUX worker calls the paired stock stores, clearing CH_START and IN_MODE before the next unserviced channel-0 turn.","anchor":"nikon-hold-origin-writers","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-hold-stop-is-notification","label":"The old STOP PC observes a zero argument at a mask-0x20 notification, not an upper STOP return value. The LR identifies the CPU0 queue dispatcher.","anchor":"nikon-hold-origin-writers","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-hold-stop-model-push","label":"Shifting only the 31.6 s 09:03 push by 500 ms moves the same early STOP notification by about 500 ms without moving either AUX gate clear or registering AVC end.","anchor":"nikon-hold-origin-clock","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-hold-stop-key-anchor","label":"In the matched C1.70 first REC shift, early STOP follows the first key or accepted START by a fixed elapsed interval.","anchor":"nikon-hold-origin-clock","builds":["C1.70"],"evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-hold-origin-early-hpd","label":"C1.70 HPD moved 500 ms earlier does not yield a first-key upper intent or START. Preview widens before the second key becomes START. There is no matched first-REC STOP to time in that arm.","anchor":"nikon-hold-origin-clock","builds":["C1.70"],"evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-hold-origin-close-without-end","label":"With HPD 500 ms later, both builds close a structurally valid 150-picture MOV with stereo PCM despite no observed AVC end command or ending sync.","anchor":"nikon-hold-origin-clock","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-hold-origin-phase-push","label":"At HPD 22.5 s on both builds, shifting only the 09:03 push moves STOP by about 268 ms with identical earlier AUX cutoff and eliminates the observed IIP restart, wide commit and MOV closure by 48 s.","anchor":"nikon-hold-origin-clock","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"question.nikon-hold-stop-to-avc-end","label":"Which receiver posts the stage-4 callback, and which native branch after notification distinguishes file closure from the still-open hold when neither original trace registers AVC end (incomplete coverage)?","anchor":"nikon-hold-origin-clock","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.nikon-hold-restart-order","depends_on","claim.nikon-hold-origin-close-without-end"],
    ["claim.nikon-hold-coverage","depends_on","exp.nikon-hold-origin"],
    ["claim.nikon-hold-aux-writers","depends_on","claim.nikon-hold-iip-gate"],
    ["claim.nikon-hold-aux-writers","depends_on","object.nikon-hold-aux-ch-start"],
    ["claim.nikon-hold-aux-writers","depends_on","object.nikon-hold-aux-in-mode"],
    ["claim.nikon-hold-stop-is-notification","depends_on","object.nikon-hold-stop-notification"],
    ["claim.nikon-hold-stop-model-push","depends_on","claim.nikon-hold-stop-is-notification"],
    ["claim.nikon-hold-origin-phase-push","depends_on","claim.nikon-hold-origin-close-without-end"],
    ["question.nikon-hold-stop-to-avc-end","depends_on","claim.nikon-hold-stop-model-push"]
  ]
}
```
