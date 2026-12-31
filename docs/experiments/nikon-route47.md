# Stage 47 · Q18: accepted, selected, executed?

<a id="route47"></a>

**Offline.** Neither the rejected W1 nor the observed shift requires
a change to the guest N-Log color decision. The missing input occurs
with that decision **Off**. This is a result about execution in this
stand, not the physical camera. The [Direct experiment](nikon-route47-direct.md)
is independent: a preview output need not coexist with movie REC.

## Question and prediction

Did the AVC reader arrive too soon, or was its selected slot never
filled? If the *only* issue is lateness of the modeled IIP tick,
the actual W1 unit should accept its input and start work in the
scheduled row, or should run on the next selection of the same
generation. If the published source is invalid, find the first
rejection **before** the next evaluation resets the reason.
Keep [the earlier ownership experiment](nikon-owner.md) unchanged.
Its T29 alignment result does not predict the contents of this T29.

Stage 46 recorded CPU queue and register witnesses, filtered paths,
byte counters, AVC bus traffic and guest media. It did **not** give
a full history of accepted IIP stores and all 16 words at each take,
the failed evaluation before assigning a window, all extra encoder
sweeps, or contiguous transaction counts per executed output. A
missing PX line alone does not distinguish any of those cases.

<a id="route47-runs"></a>
## Cold matched observations

[Producer and queue join](nikon-route47-producer.md) ·
[SIDE identity and reuse](nikon-route47-side.md).
Same master, scene, guest menu, clock, START/STOP keys, no HDMI, mode
10, FHD 30000/1001. **No new guest changes in these four boots.**
T is one-based, the ring and both kinds of slots are zero-based.
Display ordinal Q18 is factory F26 and is coded as sample 16 (3,1,2
per triple). The paired words in AVC bank slots 32/33 are *not*
frame-pool slot numbers. FE here identifies the marked input of a
develop, not automatically the owner of the pixels.

| C/choice | F at slot 0 | Q18 slot | Preceding W1 turn/dev | #16 load ns | T29 W8 → W1 | coded/shown |
|---|---:|---:|---|---:|---|---:|
| 1.70 On | 7 | 19 | 20/23 | 36800316176 | EB097200 → slot 20 late | 63/62 |
| 1.70 Off | 6 | 20 | none | 36799943040 | 0 → no transfer | 63/62 |
| 1.62 On | 7 | 19 | 20/23 | 36824570712 | 0 → no transfer | 60/59 |
| 1.62 Off | 8 | 18 | 27/30 | 36823280936 | 0 → no transfer | 60/59 |

All four: cold replay PASS, paused then host exits 0/0, guest
close and publication PASS. The stage 46 and 47 pairs match for
each arm: registration and times, actual profile, owners, bindings,
queue, observed reads, bus transactions, VCL, close and MOV hash.
The On vs Off normalized contract has 594/594 (1.70), 575/575
(1.62), common differences **0**, unmatched tail **0**, separately
in both stages. This is not a comparison of the two MOVs *to one
another*. One hidden presentation per file. T29 status is identical
even when transfer is absent.

The first pool assignment before RAW1 is slot 0 each time, but the
factory on that assignment changes. F9 is the first accepted frame.
The sign of this phase difference reverses across builds. The queue
already points at a different slot before the triple builder or
encoder sees it. The earliest observed difference is not a proof of
why the task scheduler advanced or deferred a registration.

<a id="route47-zero"></a>
## What was selected for 1.70 Off

* Job 9 init 35.800220344, published 35.802815520. In row B0
  (offset 2300 hex) the pre-init W8 was ED472C00. The active sequence
  includes ED636C00 at 36.068987144, C2D0C288 at 36.334982504 and
  **zero** at 36.603985560. The last W1 was set to 9107E000 at
  36.603985048. EG CPU1 PC 103BF8D4, four-byte stores, matching
  modeled register acceptances. The next W8 substitution at
  36.870513792 is already too late. For code offsets subtract 10020000
  from runtime PCs, not from RAM/MMIO.
* The pending +90 object survives as a **pointer**, not immutable
  contents. +94 clears before the queued source is copied. A zero
  initializer at 10309136 writes C2D03CFC (object C2D03CD0 + 2C,
  R0=C2D03CE8, R4=0) before the pop. The [producer proof](nikon-route47-producer.md#route47-slot20)
  joins that exact object, its last observed CPU store, copy, shadow
  and eventual table store. No evidence the model replaced an accepted
  nonzero row with a different value.
* Q18 submit 36.567918056, pair programmed into AVC at
  36.667586792 / 36.667586912. FE29 → develop 32 at 36.767545000
  completed ED B82C00 / ED DAEEC0 and EF5A6A00 / EF7D2CC0
  (2014 active bytes at pitch 2016, 1130/565 rows). Neither is
  row 4's source. There is **no** pair at the selected zero base
  whose lifetime could be tested. No correction, hold or fallback.
* 36.795031032: channel 0 START=1, IN_MODE=3, masks 2001C7E0
  and 84000 hex, counter 28 → turn 29. Row 4 W1 enabled,
  9107E000 / 9127DE00, pitch 1920, 1920×1080. W8 enabled,
  **0 / 0022C2C0**, pitch 2016, 2014×1130. Zero satisfies the
  alignment test but is **outside DRAM**. Unit 35 hex fails at
  W8, not W1. Separately unit 36 fails before it assigns a window:
  W2 base C2D26CE1 is unaligned. Do not attribute this failure to
  the W1 branch. No successful scheduled run, duplicate suppression
  or encoder sweep writing W1 for this tick. IRQ level 1, unit bits,
  enable and status 71 hex, LV 7BC: mask-derived, not DMA evidence.
* The genuine PX load at 36.799943040 reads zero Y **and** zero C.
  ACK 36.866691920. Zero chroma is not neutral. First later W1
  for slot 20: T80, 38.496783528. T20 filled slot 19, **not**
  Q18. The 4.912008 ms is a virtual interval, **not** a measured
  hardware processing deadline. The physical result remains UNKNOWN.

## Neighbours and the same slot in the other arms

Non-sweep channel 0 job-9 takes 79/80/76/75 (table order).
For **each** run T20,27,28,30 (developer T+3) select respectively
W1 90D44800, 90A0B000, 92710800, 913B7800; same W1 pitch, size
and C offset as T29. W8 EF5A6A00, EDB82C00, EF5A6A00, EF5A6A00
respectively. Both planes were stored by that develop; in all 16
cases the byte witness attributes 5,343,106 reads to the current
input and the actual transfer completed. A matching address alone
would not suffice.

Before registration the B0 W1/W8 pairs were 88FB7000/ED472C00
(both 1.70), 88F4B000/CFF54400 and 88F15000/EB097200 (1.62 On,
Off). In each arm CPU1 sets W1 8DCE6000 → 8F6B2000 → 9107E000.
The **accepted** W8 history during registration before T29:

| Arm | First | Second | Last | T29 ns |
|---|---|---|---|---:|
| 1.70 On | ED636C00 | EDB82C00 | EB097200 | 36828401032 |
| 1.70 Off | ED636C00 | C2D0C288 | 0 | 36795031032 |
| 1.62 On | EDB82C00 | EAA20000 | 0 | 36851774648 |
| 1.62 Off | ED636C00 | EAA20000 | 0 | 36885131592 |

T29 always selects the last pair. Same masks, mode, geometry and IRQ.
On 1.70 On the W1 branch actually runs (W8 → 2D → 48 → 35).
Its EB097200 input does **not** match either develop 32 store;
zero current tagged reads. It reaches slot 20 after sample 16, and
is not that sample's source. Both 1.62 traces have the same explicit
zero W8 refusal as 1.70 Off but a different, populated slot for
Q18. No successful slot-20 transfer before release on either 1.62
trace. The different roles of the slot and the coded sample explain
why two independent conditions coincide in only one arm. The
instrumented histories do not prove the life of an unobserved
physical DMA buffer.

<a id="route47-verification"></a>
## Reproduction and limits

Use the [stage 46 one-take recipe](nikon-avc46.md#avc46-replay)
and [storage guard](../research-storage.md), 15 GiB peak for one
isolated cold full-observation job at a time (same historical inputs,
register/row witnesses plus complete scheduling and failure outcomes).
Fresh sparse medium every time. Build the public
`scripts/relink_nikon_route47.py` instead of the menu relinker and
`scripts/build_nikon_route47.py` for the register plugin on the
same private tree. Monitor SHA-256
`1e8530ce6be8dc71d75224c321b7c2f50e7b26de6f2ec03835dd85ba420069b6`.
The baseline relinker is unchanged. The shared first-take validator
now requires exactly one named points.log seal; route.log precedes
it in these manifests. The old first-line assumption failed closed.
Replayed all four original first takes after the change. After the stage 46
trace filter, divert R47 and supplementary FC (site suffix 47)
lines to route.log prefixed by the number of already emitted legacy
lines. Keep all other lines in points.log. Verify input and output
seals locally. Run:

```text
python3 scripts/check_nikon_route47.py MASTER ON OFF --seals ON_POINTS ON_ROUTE OFF_POINTS OFF_ROUTE
```

Recompute the original media/AVC proof, including both FATs, VCL,
independent decoding with and without edits, the guest close chain
and separately the paused host and process exits. Require **both**
zero common differences and zero unmatched tail of normalized
writes. Changes in raw addresses are not normalized away in the
ownership proof. Hashes of the sealed record and sidecar authenticate
local inputs only. No assignment of physical IRQ timing, global DMA
exclusivity, or missing readers. Next question: why can the cached
packed member be initialized again before the +90 consumer copies it?
Do not make perfect emulator scheduling a prerequisite for Direct.


<details>
<summary>Evidence graph · Q18 assignment, ring selection and first refusal</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-route47",
  "label":"Q18 assignment, ring selection and first refusal",
  "anchor":"route47",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_route47.py","scripts/build_nikon_route47.py","scripts/relink_nikon_route47.py","scripts/check_nikon_avc46.py"],
  "conditions":"First On/Off take FHD 30000/1001 mode 10 HPD low. Independent passive relink; no alteration to guest vs stage 46.",
  "limits":"Not a sensor ownership proof for every turn. No physical estimate of a processing deadline.",
  "nodes":[
    {"id":"claim.nikon-route47-selected","label":"At T29 C1.70 Off the accepted and selected zero W8 stops W1 before a transfer, despite the IRQ.","anchor":"route47-zero","builds":["C1.70"],"evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-route47-irq","label":"A raised IIP IRQ alone proves transfer to every enabled output.","anchor":"route47-runs","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-route47-order","label":"What sets the original phase of the first frame allocation relative to a registered job?","anchor":"route47-verification","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.nikon-route47","depends_on","exp.nikon-route47-producer"],
    ["exp.nikon-route47","depends_on","exp.nikon-route47-side"],
    ["claim.nikon-route47-selected","depends_on","claim.nikon-route47-clear"],
    ["claim.nikon-route47-selected","depends_on","claim.nikon-avc46-blank"],
    ["question.nikon-route47-order","depends_on","claim.nikon-route47-phase"]
  ]
}
```

</details>
