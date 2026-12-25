# Who sets W8 bit 2 in a cold guest?

<a id="nikon-lane-origin"></a>
## Question and prediction

Follow-up to [#64](nikon-active-w8.md#nikon-active-w8-native) and
[#54](nikon-documented-behavior.md#nikon-joined). If the lane is enabled
by STOP, a guest without a recording should not issue the request. If
the bit alone implies wide W8, a confirmed 1 → 5 with HDMI depth code 1
should also widen. **Both predictions refuted**. C1.70 **PASS**, C1.62
**PASS**, offline only, Hardware NO-GO. This is native execution under a
modeled display, clocks, card, sensor and codec, not a physical observation.

The earlier [output replay](../../scripts/check_nikon_output.py) supplied
the enable API arguments (0,1,0), scheduled both queues and started with
a zero template. It got 0 → 4, with separately supplied geometry and lower
OPEN controls. It did not establish the upstream caller. The cold path
below calls neither a forced API nor lower OPEN. The preset's name is not
a pixel witness. Do not equate the earlier modes 7/9 with these cold
pool modes 10/11, or the lane mask 2 with the resulting flags mask 4.

<a id="nikon-lane-sites"></a>
## Native chain (static and emulated)

Original EG masters at runtime base `0x10020000`. Subtract that base
only for code file offsets. All table entries are runtime hex; RAM,
virtual clock and bus addresses are not file offsets. The per-build
identities are in the graph below.

| Probe | C1.70 | C1.62 |
| --- | --- | --- |
| Entry / returning caller LR (Thumb) | 1062338E / 10543DBB | 1062383E / 10540243 |
| Before / after the long BL | 106233FA / 106233FE | 106238AA / 106238AE |
| Issuing BL / enable API | 10623404 / 10636256 | 106238B4 / 1063A77E |
| Callback / queued handler / update | 103F04C2 / 1031FB46 / 10356350 | 103F1BE6 / 1031F1D2 / 10355414 |
| Set STR / readback / template RAM | 1035638E / 1035639A / C23B8E94 | 10355452 / 1035545E / C23B6214 |
| Snapshot copy BLX / before and after filter | 10355804 / 10355B00 / 10355C24 | 103548C8 / 10354BC4 / 10354CE8 |
| Full config BLX / readback | 1030678A / 1030678E | 10305F52 / 10305F56 |
| Pool / W8 gate / constructor return | 10266D00 / 103087EE / 10308A46 | 10266BC4 / 10307FB6 / 1030820E |
| Staging callback site / IIP descriptor | 102CE544 / 102B8648 | 102CE190 / 102B8294 |
| Pack / store attempt | 103C014A / 103C02CE | 103BF3AE / 103BF532 |

1. Startup is a separate mask-1 enable (0 → 1) and mask-2 clear (1 → 1).
   After late HPD, the later request (1,1) passes the original predicate.
   Match the 16-byte stack frame, saved LR and argument registers around
   the call to `10639E34 / 1063E35C` with (2,0). **In the recording
   guests it spans START, STOP and final AVC sync.** In the C1.70 10-bit
   arm, entry is bounded by 22.297732440–22.298985952 s, return by
   30.980734912–31.012888120 s. These are neighboring virtual-clock
   witnesses, not exact helper timestamps or a measured sleep interval.
2. Return precedes the original BL (0,1,0). CPU0 issues, CPU1 callback
   sees 2, CPU0 dequeues the corresponding Thumb handler with mask 2
   at +8 and updates (2,1). This is one ordered, unambiguous enable,
   not pointer equality between the two queues. The stock ORR sets 4;
   the actual template store reads back 5. On C1.70 10-bit, a snapshot
   **between callback and handler still reads 1**. The first request
   or callback is not the committed setting.
3. Match a 0x428 template copy to config+AC, read back its destination,
   and require matching pre/post-filter flags, path 0, depth, video
   word 04040104 and height 1080. The flags reach the constructor
   through **two 0x2F90 copies**, not necessarily one persistent pointer.
   E.g. C1.70 wide: C3C60080 → C3C57040 → C3C5A040. C1.62 wide:
   C3C5A040 → C3C57040 → C3C5A040. Check both ends of each transfer
   in order even when the first address reappears. This witnesses the
   selected fields at these sites, not every possible memory write.
4. Join the live gate to the 28-byte return at object+18, staging
   callback and IIP builder by object, staging address and all seven
   descriptor words. C1.70 10-bit narrow/wide objects C2D15800 /
   C2D2A200 stage at C235F34C; C1.62 C2D11E68 / C2D28EF8 at C235C70C.
   Follow the window and node to the 13-word channel-8 image. Repeated
   pre-store attempts are **not** counted as separate commits. Require
   the actual QEMU MMIO write of 8 to 2010002C and compare all 13 words
   at +600: control 09000201 / 09010001, both strides 2016 / 3024,
   2014×1130 and C offset stride×1130. Verify a later same-guest FE/job
   and complete modeled row counts at the returned Y and C addresses.
   Row counts do not prove all bytes of a wide row were initialized.

<a id="nikon-lane-contrasts"></a>
## Eight independent guests

FHD30, Off, synthetic EDID, normal key schedule unless noted. Exact
channel-8 FHD write times below are virtual **nanoseconds**, not TCG
brackets. Counts cover the entire marked guest, not just active REC.

| Build / arm | Template 5 readback bracket (ns) | FHD channel-8 writes (ns) | Jobs 2016 / 3024 |
| --- | --- | --- | ---: |
| C1.70 10-bit recording | 31014091856–31047461856 | 25883830728 → 31822169328 | 75 / 65 |
| C1.62 10-bit recording | 30980996032–31014366032 | 25849335656 → 31636665992 | 80 / 69 |
| C1.70 8-bit recording | 30947599920–30980969920 | 25849067600 → 31636649072 | 149 / 0 |
| C1.62 8-bit recording | 31014091856–31047461856 | 25883839648 → 31889589264 | 139 / 0 |
| C1.70 10-bit, card, no REC keys | 30984480768–31014339920 | 31855633200 | 0 / 64 |
| C1.62 10-bit, card, no REC keys | 30980969920–31014339920 | 31856320360 | 0 / 64 |
| C1.70 10-bit, no card, REC keys | 31109141632–31138193536 | 31812851336 | 0 / 65 |
| C1.62 10-bit, no card, REC keys | 31114449920–31147819920 | 31822362800 | 0 / 65 |

Both 10-bit recordings: 62 jobs between START and STOP, all 2016.
C1.70 START/STOP/end 25935725088 / 28000779360 / 28304047384;
C1.62 25933263256 / 28000785440 / 28401639832. Each independently
matches its previous [state control](nikon-fidelity.md#nikon-replay)
on initial inputs, timestamps, state, TP/VF/BY ledgers and MOV bytes.
No claim of observer neutrality for unpaired contrasts. At depth 1
(8-bit), the bit still sets but the FHD control stays narrow. C1.70
reuses mode 10; C1.62 passes through non-FHD mode 29 and rebuilds
mode 10. Neither no-recording contrast issues an upper request, accepts
START, reports STOP or produces a MOV. All eight host exits PASS.

**Follow-up:** [late REC](nikon-late-rec.md#nikon-late-simultaneous)
overlaps the completed enable: 80/80 active jobs at 3024 with HDMI 10
Off and 80/80 at 2016 with HDMI 8 Off per build. The long call's
internal gate remains open. Neither a STOP cause nor universal
mutual exclusion follows from these controls. No physical packing,
HDMI payload, encoded bit depth, pixel identity or uninterrupted per-row
ownership follows from the format commit.

## Reproduce privately

Use the [fidelity recipe](nikon-fidelity.md#nikon-replay), QEMU 9.1.0,
[Baeyens 663416a2](https://github.com/abaeyens/qemu-expeed/tree/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu)
and the existing Linux image. Keep the fidelity build untouched. In a
separate build after nikon-fidelity.patch (not read-scope or owner),
apply [the lane observer](../../patches/nikon-lane.patch) with
`patch -F0 -p1` and rebuild `ninja -C build -j4 qemu-system-arm`.
QEMU and board changes retain the upstream [GPL terms](../../patches/COPYING).
Measured lane ELF SHA-256:
`39beb5d40a4694132bcf0611b7cbed626b2dc9ea43f3d3c128fb681332187f5f`.
Use the direct state environment plus LAB_LANE=170 or 162 matching
the build. No new stops, forced calls, guest stores or clock changes.
Run the command *inside* the network-disabled container; retain the
sibling log and use a new directory per guest. Keep all private inputs,
logs, images and movies local.

```sh
python3 /tools/run_nikon_ddc.py capture "$build" /master /vendor /out/replay --arm late --observer state
# Separate arms: append --depth 8, --schedule preview, or --medium absent.
# Host: supply --baseline only for the two 10-bit recording arms.
"$py" scripts/check_nikon_lane.py "$out" --master "$master" --baseline "$state_control"
"$py" scripts/check_nikon_lane.py "$other_arm" --master "$master"
"$py" -B -m unittest discover -s tests -p test_nikon_lane.py
```

Counterexamples drop each required witness individually, exchange
builds, alter stack, handler, CPU, relocation, pool, staging, descriptor,
pack, register or bus data, and regress the guest clock. The analyzer
checks recorded envelopes and event order; hashes are not authentication.

<!-- research-graph -->
```json
{
  "id":"exp.nikon-lane-origin",
  "label":"Native control-bit producer to cold W8 and channel-8 IIP commits",
  "anchor":"nikon-lane-origin",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_lane.py","scripts/check_nikon_output.py","scripts/check_nikon_w8_transition.py","scripts/check_nikon_fidelity.py","scripts/run_nikon_ddc.py","scripts/avc_w8_retire.py"],
  "conditions":"Independent late-HPD state guests: FHD30 Off, 10/8-bit request, normal REC, no-key preview or absent card. Native producer and two config copies through model bus.",
  "limits":"Observed fields and initial format commits, not all writes. Synthetic peripherals. No physical format or recording policy.",
  "nodes":[
    {"id":"condition.nikon-lane-state","label":"One cold guest per arm; stock calls, model clocks and initial format commit, not a proof of source pixels."},
    {"id":"object.nikon-lane-issue","label":"Cold lane enable BL","anchor":"nikon-lane-sites","space":"runtime-code","addresses":{"C1.70":"0x10623404","C1.62":"0x106238B4"}},
    {"id":"object.nikon-lane-store","label":"Template bit-2 store","anchor":"nikon-lane-sites","space":"runtime-code","addresses":{"C1.70":"0x1035638E","C1.62":"0x10355452"}},
    {"id":"claim.nikon-lane-origin","label":"The native enable issues mask 2, sets template bit 2 and propagates through the filtered snapshot and two full config copies into W8 and the IIP channel-8 commit.","anchor":"nikon-lane-sites","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-lane-stop-required","label":"Stock STOP is necessary for the native lane enable and wide preview commit.","anchor":"nikon-lane-contrasts","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-lane-alone","label":"The confirmed template change 1 to 5 suffices to widen W8 at either live depth.","anchor":"nikon-lane-contrasts","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-lane-delay","label":"Which internal condition delays the return to the enable BL, and can its completion overlap another accepted recording?","anchor":"nikon-lane-contrasts","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.nikon-lane-origin","depends_on","object.nikon-lane-issue"],
    ["claim.nikon-lane-origin","depends_on","object.nikon-lane-store"],
    ["claim.nikon-lane-origin","depends_on","claim.nikon-lane"],
    ["claim.nikon-lane-origin","depends_on","claim.nikon-active-w8-gate"],
    ["claim.nikon-lane-origin","supports","question.nikon-active-w8-arbitration"],
    ["claim.nikon-lane-origin","limited_by","condition.nikon-lane-state"],
    ["claim.nikon-lane-stop-required","depends_on","claim.nikon-lane-origin"],
    ["claim.nikon-lane-alone","depends_on","claim.nikon-lane-origin"],
    ["question.nikon-lane-delay","depends_on","claim.nikon-lane-origin"],
    ["exp.nikon-lane-origin","depends_on","claim.nikon-late-simultaneous"]
  ]
}
```
