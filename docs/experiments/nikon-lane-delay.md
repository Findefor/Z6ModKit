# What holds the cold W8 enable call?

<a id="nikon-lane-delay"></a>
## Question and prediction

[#66 native lane origin](nikon-lane.md#nikon-lane-contrasts) established the
mask-2 producer, not the work inside its preceding call. Shift only model HPD
from 21 to 23 virtual seconds with lever at 20 s. A fixed boot milestone
should not move with entry; an unfinished initial HDMI exchange should
delay entry to native dispatch, not the later route loop. Compare with a
no-rise timer control at 22 s and with the original 22 s edge. Each trace
is one independent guest, 1080p30 / 10-bit request / Off, card present, no
REC keys. The [documented HDMI scope](nikon-documented-behavior.md#nikon-cold)
and [external register](../nikon/external.json) do not name a completion
signal for this path.

**C1.70 PASS; C1.62 PASS (21 and 22 s).** The long interval is
inside a stock event wait for **mask 0x40**, **after** the index-0
resource calls and direct rebuild return. It ends in the same clock
bracket as the matching callback. This is not a measurement of a
fixed HDMI timeout. Initial DDC, lane issue, W8 commit and REC are
outside the wait. No hardware observation; **Hardware NO-GO**.

<a id="nikon-lane-delay-sites"></a>
## Stock execution and the first missing transition

Runtime Thumb code, EG master load 0x10020000; subtract only for file
offsets. Per-build module identities are in the graph.

| Witness | C1.70 | C1.62 |
| --- | --- | --- |
| Outer original BL / return | 106233FA / 106233FE | 106238AA / 106238AE |
| Property 3A00 / 3A01 return | 10639E42 / 10639E4C | 1063E36A / 1063E374 |
| Mask update return / dispatch BL / return | 10639E90 / 10639EB8 / 10639EBC | 1063E3B8 / 1063E3E0 / 1063E3E4 |
| Lock enter / return, mask-2 setup | 1057D7B4 / 1057D7B8 | 10577FD4 / 10577FD8 |
| Preliminary config BL / return | 1057D7C6 / 1057D7CA | 10577FE6 / 10577FEA |
| Apply BL / return | 1057D7D8 / 1057D7DC | 10577FF8 / 10577FFC |
| Route eligibility BL / return | 1057CE1A / 1057CE1E | 1057763A / 1057763E |
| Route post BL / return | 1057CEA4 / 1057CEA8 | 105776C4 / 105776C8 |
| Rebuild check and readiness returns | 1057CED4 / 1057CEDE | 105776F4 / 105776FE |
| Rebuild lock, resource, mode, register-config returns | 1057C038 / 1057C136 / 1057C148 / 1057C30A | 10576858 / 10576956 / 10576968 / 10576B2A |
| Index-0 output BL / return | 1057D0A0 / 1057D0A4 | 105778C0 / 105778C4 |
| Clear / submit B / completion BL | 1057BA0C / 1057BA24 / 1057BA38 | 1057622C / 10576244 / 10576258 |
| Wait BLX / return | 1035D414 / 1035D418 | 1035C4BC / 1035C4C0 |
| Callback BLX / Thumb target / set wrapper | 104DAB98 / 1057FFE3 / 1035D374 | 104D72A8 / 1057A803 / 1035C41C |

1. Modeled HPD rise precedes the successful two-block DDC parse, class 1
   / report [1,18] and effective selector 0. No-rise produces neither
   class 1, selector 0 nor the matching lane-enable invocation. Stock
   3A00 and 3A01 both return 0 after the qualifying call starts (stack
   and Thumb LR checked); internal flags become 3 and dispatch receives
   (3,1,0). This is not the W8 template 1 → 5 store.
2. The mask-2 subroute receives (2,1,0). Its initial lock and
   preliminary config return before the gap. In the apply frame, index 0
   reaches the post return; a positive +0x24 check returns 1 and backing
   state +0x1C is 3. The nested lock returns, resource call returns 0xC,
   mode call returns 1, and register-config returns in the same short
   clock bracket. These values establish progression only at these
   sites, not that every possible resource was ready.
   Submit-4, unlock and direct rebuild return in that early bracket too.
3. On both masters the index-0 output call clears object C18107DC mask
   0x40 and submits message C53F1514. Its completion wrapper loads the
   handle (0100015E here), mode 0, the caller's result pointer and
   **−1** as fifth argument. This is an event-wait path, not a local
   literal delay of 8.67 s. The CPU0 callback dispatcher on a different
   stack retains **that message in R4** and calls its +0C Thumb target
   through R2. The target supplies the same object and mask to the set
   wrapper. The trace then observes the wait return 0 and both wrapper
   and output returns 1. The analyzer rejects a wrong message even for
   equal masks, duplicate signals, unrelated LRs and same-clock signals.
   It does not establish that there are no other setters, or distinguish
   a downstream timer from a delayed worker. The signal is observed at
   entry to the API, not at a hardware interrupt.
4. Only then does index 1 run. The five
   ordered index iterations finish, the dispatch and outer BL return, and
   the issuing BL and readback 5 follow. Neither queued mask-2 callback
   latency nor the later wide W8 format consumer accounts for the long
   BL. See [the downstream format chain](nikon-lane.md#nikon-lane-sites).

<a id="nikon-lane-delay-controls"></a>
## Independent control guests

Virtual seconds, rounded. Address probes are bracketed with adjacent TP
or IIP bus clock witnesses; they do not sample a clock in TCG or measure a
firmware timeout. The W8 bus timestamp is exact virtual ns from QEMU.

| Build / model edge | Outer entry interval | Outer return interval | Index-0 post → index-1 entry (elapsed bounds) | FHD W8 pitch / bus ns |
| --- | --- | --- | --- | --- |
| C1.70 rise 21 s | 21.417786–21.419263 | 30.080032–30.113402 | 8.641838–8.693852 | 3024 / 31822916176 |
| C1.70 rise 22 s | 22.297732–22.298986 | 30.984481–31.014340 | 8.645466–8.708695 | 3024 / 31855633200 |
| C1.70 rise 23 s | 23.284220–23.289489 | 31.953339–31.982083 | 8.646594–8.691590 | 3024 / 33891657416 |
| C1.70 no rise, timer fires at 22 s | none expected | none | none | no FHD write |
| C1.62 rise 21 s | 21.397742–21.402155 | 30.080032–30.113402 | 8.608468–8.675195 | 3024 / 31855715096 |
| C1.62 rise 22 s | 22.325586–22.330439 | 30.980970–31.014340 | 8.641955–8.683086 | 3024 / 31856320360 |

On C1.70 the 2.000 s shift moves entry by 1.864956–1.871703 s and
return by 1.839937–1.902051 s. A fixed absolute 31 s milestone and
receipt of HPD/class report alone fit neither the bounds nor the stack
trace. The time from enable to wide bus also varies; it does not identify
a second fixed timer. No write in the sham means within the 34 s run.
The wait BLX → return bounds equal the gap bounds in this table
(resolution limit, **not** identical instruction times). At 22 s on
C1.70 the wait enters 22.305645–22.339015 and the matching signal and
return fall within 30.984481–31.014340. For C1.62 at 21 s, return
from the wait is at 30.046662–30.080032, before the next clock bracket
containing the outer return. An earlier interrupted C1.62 pilot lacked
termination markers and was rejected; the row above is a new complete
guest. Log SHA-256 prefixes in table order: a2d8b760d88c2f0,
550ee95af10eca9, 81ecfabe95913fb, 854639c32812a4e, caaa520f5c38523,
26fd8bc95ffcbb5.

<a id="nikon-lane-delay-replay"></a>
## Reproduce privately

Use the [fidelity recipe](nikon-fidelity.md#nikon-replay) and
[the lane observer](nikon-lane.md#reproduce-privately) on QEMU 9.1.0,
[Baeyens 663416a2](https://github.com/abaeyens/qemu-expeed/tree/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu).
Apply [the delay overlay](../../patches/nikon-lane-delay.patch) with
`patch -F0 -p1` in a separate QEMU copy after the lane patch, then
`ninja -C build -j4 qemu-system-arm`. Retain [upstream terms](../../patches/COPYING).
Mount original firmware and upstream scripts read-only using
`--network=none --pull=never`. Use one new output directory and sibling
log per measured guest. Pinned ELF SHA-256:
`dc0555efd60b72efe4e0d96ab67347013202137ec721f0895576c47f24e187da`.

The host power-on fixture invokes the stock power transition and supplies
synthetic firmware settings/journal, exMCU replies, scene, EDID, card and
peripheral behavior. The state observer's existing GDB stops remain.
Added TCG probes only read registers; they do not stop the guest, change
the icount shift, write guest values or substitute a native function.
Only the model HPD timer is perturbed. These runs omit optional LAB_BARS,
LAB_BYTES, LAB_FIXTURE and LAB_W1 overlays; they are not byte/pixel or
observer-neutrality tests against #66. The 22 s control reproduces #66's
preview wide bus times. Provisioning is logged separately. The identical
21/23/sham SHA-256 manifests cover pre-run flash and card, factory journal,
scene and six exMCU files; master and upstream scripts are separately
checked. Both EDID parser block hashes are checked from each positive guest.

```sh
python3 /tools/run_nikon_lane_delay.py "$build" /master /vendor /out/replay --hpd-ms 21000 > "$log" 2>&1
# New guest: --hpd-ms 23000; negative: --arm sham --hpd-ms 22000.
# Optional: --factory /verified_factory uses the exact provisioning bytes from a fresh arm.
"$py" scripts/check_nikon_lane_delay.py "$early" "$late" "$sham" --master "$master"
"$py" -B -m unittest discover -s tests -p test_nikon_lane_delay.py
```

A return probe alone does not prove that the preceding BL ran: a branch
can land on the same PC. Require corresponding pre/post witnesses to
compare nested calls. Control checks reject mixed inputs, duplicate
frames, a changed stack or route index, an unbracketed tail, incomplete
termination and nonzero HPD on sham. Captured hashes do not authenticate
events.

**Next:** identify which service queues the callback and what determines
its delivery time. No inference about a concurrent recording from these
preview guests.

<!-- research-graph -->
```json
{
  "id":"exp.nikon-lane-delay",
  "label":"Bracket the native W8 enable wait under shifted model HPD",
  "anchor":"nikon-lane-delay",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/run_nikon_lane_delay.py","scripts/check_nikon_lane_delay.py","scripts/check_nikon_lane.py","scripts/run_nikon_ddc.py"],
  "conditions":"Independent late HPD and no-rise timer arms, preview lever 20 s and no REC, 1080p30 Off, 10-bit requested, same model and synthetic state at 34 s end.",
  "limits":"Virtual clock brackets; not a measured firmware timeout. Late delivery of the matching CPU0 callback, not all event setters or the cause of the worker delay. Physical behavior unverified.",
  "nodes":[
    {"id":"object.nikon-lane-route-apply","label":"Stock call to the native route apply loop","anchor":"nikon-lane-delay-sites","space":"runtime-code","addresses":{"C1.70":"0x1057D7D8","C1.62":"0x10577FF8"}},
    {"id":"claim.nikon-lane-route-gap","label":"The multi-second interval lies between index-0 post return and index-1 eligibility after initial resource and register-config returns; both builds wait on mask 0x40 after direct rebuild returns until the matching submitted-message callback. W8 enable follows the outer BL return.","anchor":"nikon-lane-delay-sites","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-lane-fixed-boot-time","label":"For the cold preview fixture the outer enable BL returns at a fixed absolute boot clock independent of shifted HPD.","anchor":"nikon-lane-delay-controls","builds":["C1.70"],"evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-lane-wake-producer","label":"What schedules delivery of the matching index-0 mask-0x40 callback after output submission?","anchor":"nikon-lane-delay-sites","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.nikon-lane-route-gap","depends_on","object.nikon-lane-route-apply"],
    ["claim.nikon-lane-route-gap","depends_on","claim.nikon-lane-origin"],
    ["claim.nikon-lane-route-gap","supports","question.nikon-lane-delay"],
    ["question.nikon-lane-wake-producer","depends_on","claim.nikon-lane-route-gap"]
  ]
}
```
