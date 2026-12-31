# Stage 47 · Which Nikon producer supplied Q18?

<a id="route47-producer"></a>

**Stage 46 replay and stage 47 supplementary observation: PASS for
C1.70 On/Off and C1.62 On/Off.** PASS means the queue, CPU observations
and actual read were joined. A preceding W1 for sample 16 **fails**
on C1.70 Off. No change to the guest N-Log extension follows from
this observation. The hypotheses here concern the emulator, not the
camera. The fresh runs repeat the same joins independently. No
supplementary probe fills a gap in an older boot.

## Question and controls

If the AVC triple builder causes the index shift, the same accepted
ordinal should start with the same card index in the two choices.
If assignment is earlier, the first unequal ordinal should be visible
at the frame's +A8 store and node 77 should carry the selected pair.
Test Q1–Q3 and Q16–Q20, the same slot 20 in both choices, the nearest
actual W1s and the last overlapping transaction on either plane.
Do not infer a load from a DI tap, a transfer from an IRQ, or a fresh
generation from a matching address. In particular, an earlier W1 to
slot 19 and a **later** W1 to slot 20 are negative controls for the
C1.70 Off read.

<a id="route47-phase"></a>

## Before AVC: the same accepted frame number meets a different slot

Runtime base 10020000; subtract it from code PCs for file offsets.
RAM identifiers below are not file offsets. On each build, the original
Thumb instructions at 102645B0/10264474 load a byte from the frame
into R1 and store R0 into frame+0xA8. Bind that byte to the factory
ordinal from the independent refresh record in the same boot.
The first eight mode-10 refreshes have +30/+34 = 0/0. F9 is the first
with 1/1; F26 carries ordinal 18. The first card assignment in each
record is slot 0, after job 9 publication but before RAW1. Its frame
number already differs. All first 20 accepted packets match the
observed local phase `slot = factory − first card factory`, without
using that rule to recover any missing observation. It is not a
general offset for the whole recording.

| Stages 46 and 47 | Job 9 init / publish, ns | RAW1 / first W1, ns | Slot 0 factory | Q1–3 | Q16–20 |
|---|---|---|---:|---|---|
| 1.70 On | 35833770392 / 35836312048 | 35866467000 / 35894041032 | 7 | 2,3,4 | 17,18,19,20,21 |
| 1.70 Off | 35800220344 / 35802815520 | 35833185000 / 35860671032 | 6 | 3,4,5 | 18,19,20,21,22 |
| 1.62 On | 35857218928 / 35859767704 | 35890352000 / 35917414648 | 7 | 2,3,4 | 17,18,19,20,21 |
| 1.62 Off | 35890141168 / 35893675992 | 35924758000 / 35950771592 | 8 | 1,2,3 | 16,17,18,19,20 |

The sign reverses. The difference is already present at registration
and at the alignment of the first frame with the pool, not introduced
by the AVC order. These data do not isolate what moved the first
registration or establish the scheduler cause of the one-frame shift.
In particular, the number of RAW edges before an assignment is not
the factory number. In 1.70 On both slots 18 and 19 are assigned
after RAW19 and before RAW20.

<a id="route47-queue"></a>

## From object to genuine read

Job 9 is C235F334 / C235C6F4. The card pool is C235EC10 /
C235BFD0, the W8 pool C235EA40 / C235BE00. As in the
[queue](nikon-w1-next.md#nikon-w1-next) and
[ledger](nikon-ledger.md#nikon-ledger) observations, a fresh source
removal, not the reusable pointer, identifies an episode. Check
committed memberships, CPU and stack on the source rotation and
the +50 companion transfer. The +10 list also has an unlink-only
path: in 1.70 Off, LE2 at sequence 8969220 removes C2CC62FC while
C2CC61B8 is the head. Do not treat every +10 unlink as a FIFO pop.
The first four card assignments have no +70 enrollment. Subsequent
ready nodes are distinct from +50. A +70 pop feeds job+738 and
a +90 pop feeds the packed W8 row. Neither queue is the node-77
inlet. The latter submits object+18, accepts a copied packet,
then transfers and pops five words. Reconstruct the controller
and descriptor snapshots, match the three pairs and check the
actual program, rather than assuming order 3,1,2. Q18 is first
in the sixth triple, coded sample 16, AVC indices 32/33. The
group W1C is not a hardware last-use guarantee.

| Stages 46 and 47 | Q18 frame / card object / +70 node | Y / C | Submit / accepted, ns | Program Y / C, ns | PX / ACK, ns |
|---|---|---|---|---|---|
| 1.70 On | C2D0FE80 / C2D06EA0 / C2CC83FC | 90D44800 / 90F44600 | 36567888872 / 36567943216 | 36666990480 / 36666990600 | 36800316176 / 36867070488 |
| 1.70 Off | C2CFFAC0 / C2D07B30 / C2CC8408 | 9107E000 / 9127DE00 | 36567918056 / 36567989280 | 36667586792 / 36667586912 | 36799943040 / 36866691920 |
| 1.62 On | C2D11600 / C2D244F0 / C2CC83EC | 90D44800 / 90F44600 | 36591752096 / 36591817736 | 36692146848 / 36692146968 | 36824570712 / 36891342456 |
| 1.62 Off | C2D24380 / C2D1E210 / C2CC83E0 | 90A0B000 / 90C0AE00 | 36590860776 / 36590926112 | 36690018864 / 36690018984 | 36823280936 / 36890044696 |

All four Q18 objects are in their **first** observed card episode;
none rotates again before the bank ACK. Check both planes at
1920-byte pitch, 1080/540 rows and the actual IDR hashes. In
1.70/1.62 On the only W1 overlap is turn 20, develop 23, at
36528071032 / 36551444648 ns. In 1.62 Off it is turn 27,
develop 30, at 36818391592 ns. In 1.70 Off the first overlap is
turn 80, develop 83, at 38496783528 ns, after ACK. Both read
planes are zero, not a neutral black image. The other three loads
match the preceding W1 bytes; this is not attribution to a single
physical RAW. In every arm turn 20 writes slot 19, turn 27 slot 18,
turn 28 slot 27 and turn 30 slot 21. Only 1.70 On writes slot 20
at turn 29, 36828401032 ns, **after** sample 16 and for Q19 instead
of Q18.

<a id="route47-slot20"></a>

## Same slot, separate W8 lifetime

For slot 20, follow the +70 node through the pointer-table store,
the +2C load and W1 shadow. Independently follow the four +90
members, the first member's +94 release and clear, the last CPU
store to that member's +2C, the packed copy and W8 shadow. All
four first members clear before the fourth enrollment. The +90 node
is still pending. All four started with EDB82C00. LE/LS sequence
numbers count watched stores, not nanoseconds. Stage 46 shows the
operands at the MMIO instructions, not hardware acceptance or the
selected command. W8 zero is not an unaligned nonzero pointer.

| Stages 46 and 47 | Slot 20 packet | W8 object / +90 node | Enroll / clear / last store / pop | Last store PC / W8 operand |
|---|---:|---|---|---|
| 1.70 On | Q19 | C2D03E70 / C2CC60D0 | 9327076 / 9365015 / 9378224 / 9381950 | 10308CE4 / EB097200 |
| 1.70 Off | Q18 | C2D03CD0 / C2CC60B8 | 9298430 / 9337909 / 9350446 / 9353978 | 10309136 / 0 |
| 1.62 On | Q19 | C2D2D858 / C2CC60CC | 9325695 / 9364042 / 9376366 / 9379461 | 103086AC / 0 |
| 1.62 Off | Q20 | C2D16588 / C2CC60A8 | 9314419 / 9350595 / 9364592 / 9367694 | 103088FE / 0 |

In the separate stage 47 observations the same sequence, objects,
packets, W1 overlaps, PX and ACK repeat. For the first +90 member
the last writer is a replacement in every case. The live address is
the old object+2C, but the **new** operand differs. The previously
proposed STRD explanation for the two On cases is refuted by the
actual LS PCs and corresponding instructions.

| Stage 47 | CPU0 witness before copy | Target word | CPU1 accepted +2304 / +2320, ns |
|---|---|---|---|
| 1.70 On | LE6 seq 9378223; R0=C2D03E70, R1=EB097200 | C2D03E9C | 36638355664 / 36638356176 |
| 1.70 Off | clear47 after line 894234; R0=C2D03CE8, R4=0 | C2D03CFC | 36603985048 / 36603985560 |
| 1.62 On | desc47 after line 642379; R0=C2D2D870, then R6=0 | C2D2D884 | 36658753592 / 36658754104 |
| 1.62 Off | clear47 after line 643723; R0=C2D165A0, R4=0 | C2D165B4 | 36693060424 / 36693060936 |

1.70 On stores R1 directly at [R0+2C]. Both Off sites store R4 at
[R0+14] after setting R4 to zero. The 1.62 On witness is at entry
103086A2, **not** a direct sample of R6 at the store. A straight-line
Thumb sequence sets R6 to zero and stores it at [R0+14] at 103086AC;
the final write stamp matches that site and word. The logged device
writes are bound to CPU1 at 103BF8D4 / 103BEB38, with Y 9107E000 and
the W8 values above. In 1.70 Off the next clear after line 899702
is too late; the first packed member had already been copied at
sequence 9353978. In 1.70 On the aligned replacement is not evidence
that the old W8 owner survived. In both 1.62 runs the same zero W8
does **not** predict a blank Q18 because Q18 uses another slot.
These are producer and device-register observations, not proof of
the model's rejection reason or the physical block's response.

<a id="route47-small"></a>

## Small allocations

All four stage 46 boots and their stage 47 repeats have three early FHD writes, turns 5–7.
The six small slots start at 88EDF000 with stride 36000. The
active Y interval covers slots 4–5, 5, 0–5 respectively on both
1.70 cases; 2–5, 3–5, 4–5 on 1.62 On; 1–5, 2–5, 3–5 on
1.62 Off. C starts beyond the six-slot allocation. No interval
touches the observed AVC card inputs. This is a byte overlap, not
evidence of a live consumer. **BLOCKED** for the effect on another
path: no complete read census or ownership witness for those
overlapping bytes. Stop attributing the Q18 result to these
writes without such a link.

## Reproduction and limits

Use the [stage 46 conditions](nikon-avc46.md#avc46-replay),
[layout](nikon-avc46-layout.md#layout46-small), original menu
and the host [storage contract](../research-storage.md). Cold
mode 10, no HDMI, FHD 30000/1001, guest button START/STOP,
diagnostic 8-bit 4:2:0 AVC. No injected owner, synthetic slot
or patched route. FE, IIP, codec and device memory are modeled.
The inherited volatile profile option is not a stock menu.
Verify the input manifests and supply the correct master and
independent hashes to
`python -B scripts/check_nikon_route47_producer.py MASTER ARM --boot POINTS_SHA256`,
adding `--route ROUTE_SHA256` for the extra probe. Preserve the
route sidecar's original line counts. Stage 46 points SHA-256
prefixes in table order: 2298e8a1492a, 95cd6501c1b5,
ab3fa1d684f7, 4f9ad5ff03da. Stage 47 points/route in the same order:
19a7c23afe7f / 10815ac5b51e, bb2db8e4d663 / 451432350d7f,
5b4c6864bde3 / dc303659b47c, e622f26097eb / 5eb6130e4729. Use the complete local seals,
not the prefixes, to run the check.

Fast controls exercise node reuse, incorrect phase, an absent or
late store, a different word of STRD, a different alternate owner,
a wrong initializer entry, a foreign MMIO writer, a late W1 and
partial alias. They are synthetic negatives, not
additional guest runs. The model call and memory
result need their own row-specific evidence independently of the
producer's register values. No hardware decision follows.

<details>
<summary>Evidence graph · producer and queue phase</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-route47-producer",
  "label":"Q18 and slot 20 through the card and packed queues",
  "anchor":"route47-producer",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_route47_producer.py","scripts/check_nikon_avc46.py","scripts/check_nikon_avc46_layout.py","scripts/check_nikon_ledger.py","scripts/check_nikon_supply.py","scripts/check_nikon_menu_ownership.py"],
  "conditions":"Stage 46 matched first takes on both builds, plus separate On/Off stage 47 passive register and device witnesses on both builds. Cold mode 10, FHD30, no HDMI.",
  "limits":"Stage 46 does not supply the additional stage 47 register and device witnesses. No hardware timing, physical transfer or live small-slot reader inference.",
  "nodes":[
    {"id":"claim.nikon-route47-phase","label":"The initial card assignment is already offset against the factory ordinal before the first RAW; the sign reverses between builds.","anchor":"route47-phase","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-route47-q18","label":"Each Q18 has a complete W1 before sample 16.","anchor":"route47-queue","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-route47-clear","label":"The pending first packed member for C1.70 Off slot 20 receives a zero initializer after clear and before copy.","anchor":"route47-slot20","builds":["C1.70"],"evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-route47-replacement","label":"The first slot-20 packed member is overwritten after release and before copy on all four arms; only C1.70 On supplies a nonzero replacement.","anchor":"route47-slot20","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"question.nikon-route47-small","label":"Does another live consumer access the overlapping bytes of the small slots?","anchor":"route47-small","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.nikon-route47-producer","depends_on","exp.nikon-avc46"],
    ["exp.nikon-route47-producer","depends_on","exp.nikon-avc46-layout"],
    ["exp.nikon-route47-producer","depends_on","exp.nikon-ledger"],
    ["exp.nikon-route47-producer","depends_on","exp.nikon-w1-next"],
    ["claim.nikon-route47-phase","depends_on","claim.nikon-avc46-geometry"],
    ["claim.nikon-route47-clear","depends_on","claim.nikon-ledger-release"],
    ["claim.nikon-route47-replacement","depends_on","claim.nikon-ledger-release"]
  ]
}
```

</details>
