# Why does early STOP sometimes close the MOV?

<a id="nikon-exmcu-phase"></a>
## Question and prediction

Follow-up to [#86](nikon-hold-origin.md#nikon-hold-origin-clock)
(`ee7376bd67a85ccb0162e2e8ee7b4398efb68c37`), stacked on the
[coverage correction](nikon-hold-origin.md#nikon-hold-coverage)
(`f10c2008176602a464afc21a839ad8cd7a70b0c1`). C1.70 search **PASS**,
C1.62 decisive regression **PASS**. **Hardware NO-GO.** These are stock
guest paths with synthetic inputs, not an experiment on a camera.

If the 233 ms lag sits in SIO, receipt itself should be late. If two
tasks must converge, a timely early RX can precede work that enables
STOP while late RX finds it queued. If the file split depends on event
order, the same event may **arrive in both** and select different ROM
transitions. The tests below discriminate these predictions without
injecting a guest call, automatic answer, OPEN or STOP.

<a id="nikon-exmcu-matrix"></a>
## Measured matrix

Cold FHD 30000/1001, Off, HDMI 10-bit request, lever 20, HPD 22.5,
REC keys 25/38, virtual card, end 48 s. Moved just the periodic 09:03
instance due at 31.6 s; adjacent deadlines remain 29.6 and 33.6.
The two original schedules are controls. Every row is an independent
guest. Times are virtual. Take and full RX are offsets from due, not
an interrupt latency. Enqueue was at due in all eight rows.

| Build | Due s | FIFO ID | Take µs | RX µs | STOP s | RX→STOP ms | First close s |
|---|---:|---:|---:|---:|---:|---:|---:|
| C1.70 | 31.6 | 134 | 97.440 | 106.584 | 31.833301816 | 233.195232 | 31.918669160 |
| C1.70 | 31.8 | 134 | 39.744 | 96.512 | 31.894708024 | 94.611512 | 32.014271488 |
| C1.70 | 31.9 | 135 | 39.968 | 96.736 | 31.900813680 | 0.716944 | — |
| C1.70 | 32.1 | 135 | 81.528 | 97.616 | 32.100863800 | 0.766184 | — |
| C1.62 | 31.6 | 134 | 107.360 | 116.504 | 31.833011888 | 232.895384 | 31.921167424 |
| C1.62 | 31.8 | 134 | 39.824 | 95.728 | 31.894411896 | 94.316168 | 32.013735936 |
| C1.62 | 31.9 | 135 | 39.936 | 95.840 | 31.900770688 | 0.674848 | — |
| C1.62 | 32.1 | 135 | 39.680 | 95.584 | 32.100834152 | 0.738568 | — |

**AVC:** All counted arms have six writes and 650 (closed) or 651
(unclosed) syncs. Zero observed CMD=0x2000 and zero ending syncs,
with independent arm/sync ordinals and 10/48 s totals. This bounds
absence at those modeled sites only. The original, uncounted controls
remain INCOMPLETE in both channels.

**File:** Closed arms traverse fs_close, switch, moov, join and close.
Per build, 31.6 and 31.8 yield byte-identical MOV. Separate ffprobe
decoded-frame counts with edit list ignored / applied: **150 / 149**.
Coded interval 150 × 1001/30000 = 5.005 s. Stereo 16-bit PCM
240,240 frames at 48 kHz = **5.005 s**. At 31.9 and 32.1 no closure
stage, MOV or resumed IIP by 48 s: frame and PCM counts unknown, not
zero. At 31.8 both first active gates are at 32.282151856 (count 0),
then first positive IIP at 32.315508800; at 31.6 see the separate
[per-build gate times](nikon-hold-origin.md#nikon-hold-coverage).
No file result establishes pixel freshness, codec depth or hardware behavior.

<a id="nikon-exmcu-receiver"></a>
## From the scheduled push to stage 4

The [photo-start hypothesis](https://github.com/wilfredor/qemu-expeed/blob/b5d889d3ccb5a506103ff5b7bccc57d72225f5aa/docs/z7ii.md#L228-L249)
on wilfredor's z7ii branch suggested where to observe, not a result
about REC. The [exmcu_cmd9_reply assignments](https://github.com/wilfredor/qemu-expeed/blob/b5d889d3ccb5a506103ff5b7bccc57d72225f5aa/qemu/expeed6_sio.c#L93-L118)
and [block(9,2,4,3)](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/scripts/emu/exmcu_replies.py#L44-L69)
produce the same 256 bytes (SHA-256
`89ed21edf7b824a7c67b3905db898a94390721da060283d9cf4330ac4f55e776`).
Only the existing scheduler is used. **No 0109 reply file.**
External method and licensing stay in the [registry](../nikon/external.json);
the fork's photo queue capacity, timeout failure and address assumptions
were not transferred.

The [ledger](../../scripts/nikon_exmcu_fifo.py) tracks monotone pre-enqueue
tail IDs per guest, not payload identity or modulo-eight slots. Every
scheduled due is reconciled with the input manifest. For 316/318/319/321
on either build, 180/179/177/177 enqueues and 164/163/161/161 complete
reads. Each has eight later drops and eight still queued; no target
eviction, aborted target read or rlast replay. The successful push,
take and full receive have matching digests. The single intervening
0208 answer (#133), or two (#133–134) for 319/321, neither produce
the matching native event nor resume the waiter. The 0109/02 request
at ~25.047 is before accepted START and cannot substitute for the one
below. No missed SIO generation explains the delay.

Addresses below and in [SITES](../../scripts/check_nikon_exmcu_phase.py)
are Thumb runtime addresses, C1.70 / C1.62; subtract master load base
`0x10020000` for file offsets. Odd callback pointers include the Thumb bit.

1. CPU0 clears mask 4 and submits subtype 2 at 1039946E / 1039875A.
   The 0109/02 wire TX at 31.519959752 / 31.519783896 follows both
   CPU1 AUX stores; C1.62 **begins preparing it before** those stores.
   Do not infer the sender was called by the last store. Send returns 1;
   10399482 / 1039876E waits with 3000 on C18682AC / C1867E2C, mask 4.
2. Within the selected RX interval, command 9, length 4, subtype 3 reaches
   10241F66 / 10241E2A. Event 03030021 sets mask 2. Dispatcher
   10241CAE / 10241B72 delivers 03030001 with zero payload pointer to
   10396B6A / 10395E56. The zero state path signals the same mask-4
   object; the waiter returns 1 on the same stack. The optional mask-18
   (hex) wait is skipped in all four depth controls.
3. CPU1 separately sees 43040109 with argument 3, sets movie mask 1000
   (hex) on C296E230 / C296B570, consumes it in state 1, runs the
   1045C4EE / 1045B61A helper and emits 04180101. It posts the
   one-byte readiness callback 10320C77 / 10320303, value 0.
   On 316 and 318 **resume precedes posting**. On 319 and 321
   **posting precedes RX**. CPU0 dispatch follows both. The post is
   bracketed on C1.70 at 31.887568128–31.894708024 for 318 but
   31.828128976–31.848394080 for 319. It is not a fixed 31.833 timer.
   XP rows give log order, not interpolated timestamps or proof of a
   software AND gate. Upstream timing of the CPU1 work remains open.
4. CPU0 selects 4 and posts the two-byte stage job (00 04) to
   C23D9F14 / C23D7274. Match source and length, 5C-byte queue copy
   at 1031627A / 10315906, success on same stack, mask-1 signal,
   then indirect dispatch at 10315624 / 10314CB0 with the copied
   callback 10319979 / 10319005 and value 0400. Stage 4 tail-enters
   1045B990 / 1045AABC at TP STOP, **argument 0**, sets movie mask 20
   (hex). CPU1 consumes it at 1045AAFA / 10459C26 in state 2, not
   state 1. No second helper on this branch. Both outcomes emit and
   receive 04180001, queue and dispatch stages 5 and 6.

<a id="nikon-exmcu-order"></a>
## First discriminating state after the common notification

The 318/319 depth runs observe the **post** of 04190042 before stage 6
in both arms. What changes is the order of its **delivery** relative
to stage 6. The four shallower schedule pairs independently confirm the
delivery side and file split, not unobserved table registers.

| Guest | Ordered stock events after mask-4 resume (hex events, decimal states) |
|---|---|
| 318, each build | 11: 9→6; deliver 04190042 and dispatch 10316371 / 103159FD; 0C: 6→8; 10: 8→9; stage 6 event 08: **9→14** |
| 319, each build | 11: 9→6; stage 6 event 08: **6→6**; only then deliver 04190042, dispatch the same callback; 0C: 6→8 |

CPU0 reads the old byte from [r4+1], calls 10225994 / 1022594C,
stores the result and dispatches at 1031F68C / 1031ED18. The lookup
is `ROM[r2 + 20*old + event]`, r2 = 1190A57C / 118F1CC4.
For event 08 the state-6 entries at 1190A5FC / 118F1D44 contain 06;
the state-9 entries at 1190A638 / 118F1D80 contain 0E.
All observed visits, not just those two cells, agree with the
respective master, r1/r10 and object: 659+472 C1.70 and 660+473 C1.62.
This checks visited rows only. State 6 selects another handler, not a
claim that nothing executes.

State 14 reaches phase 6, mode 3, posts 04190041, dispatches
1031A23B / 103198C7, queues subjob 2, receives 041B0060 with
C23DBBF0 / C23D8F50, then dispatches subjob 3. Mask 40 (hex) from
1032702E / 103266BA and upper 40/80 precede closure. On 319 the
triggering 42 is **not lost**, but 41, 60 and movie mask 40 are not
observed by the cutoff. The same downstream contrast holds at 316/321.
This identifies a specific missing completion path, not a universal
necessary condition for MOV or a physical REC timeout. Next: what
schedules delivery of the already posted 42 relative to CPU0 dequeue?

<a id="nikon-stage-bind"></a>
## Acceptance correction to #90 (7920e156e093c7cc957bf1c917bd55e26390eda2)

The old unique-post window ended at stage 6. A second 42 after
6→6 but before BLX passed on both late captures even with fresh XP
ordinals and matching totals. Check both queue call sites through
receive, across CPUs. Check the entire observed prefix of post, BLX,
receive triples: resume cannot discard a pending post. Competing instances are **AMBIGUOUS** in #90:
there is no physical dequeue or generation probe here. Preserve the
post call, the BLX at 10390792 / 1038FA7E and the 1031DF24 /
1031D5B0 receive as separate witnesses; extraction stays null.
That BLX is not the later CPU0 work dispatch.

Inserting a different CPU0 dispatch of stage 7 on a new stack
between number 6 and event 8 also used to pass on all four depth
runs. Bind the actual dispatcher slot, LR and SP to stage entry;
the number site has SP−24. The 10326E4A / 103264D6 handler
restores the original stack on entry, then uses SP−8 for its mode
test. Event 8 and the transition entry use the restored SP, then
the table branch uses SP−48. Ordinary preemption and return are
allowed; a new CPU0 job before the ROM lookup breaks the chain.
The two mutations now fail with coherent counters. Replay as below:
all 12 original observer pairs pass, on C1.70 and C1.62, without a
change in outcome or upgrade of unmeasured extraction to a fact.

<a id="nikon-exmcu-replay"></a>
## Reproduction and falsification

Use the [read-only Linux build and guest mounts](nikon-hold-drain.md#nikon-hold-drain-replay)
at abaeyens 663416a2eebf9ea67c6e4fd3bfe5e05606525975, network disabled,
pinned parent ELF and [parent inputs](nikon-hold-origin.md#nikon-hold-origin-replay).
Mount patches at /patch and scripts at /tools read-only, empty /out
writable. In /opt/qemu-9.1.0/build run
`python3 /tools/relink_nikon_exmcu.py full` then the same with `depth`.
The [phase patch](../../patches/nikon-exmcu-phase.patch) adds observation only,
the [incremental depth patch](../../patches/nikon-exmcu-depth.patch) adds
state sites. Both are after #80/#86. Retain [upstream terms](../../patches/COPYING).
Two ELF SHA-256 values reproduced from a clean output tree:
`fdcbd17495f340ff638976cfa02aa262a06ae3dcc5eb397f87603df7ed4992ad`
(full) and `a017a644451b038d03274cadab3cc43782c6885733922ac6f0cac89a630dc79e`
(depth). Select QEMU accordingly. For the uninstrumented comparison
use #86 (`e068f2fd995ba6d848ac1a165dafd5474740fe670a78ec37f80765745904ea53`),
i.e. **without the new observer**, not without all probes.

Per build, the 316 input SHA (sorted compact JSON, binary field excluded)
is pinned in INPUTS_316: this covers the factory, flash, card, scene,
reply files, settings, complete push schedule and keys. Full hashes of
individual inputs, outputs, sibling log, packet lifetimes and zero-based
post-case line witnesses are in each private replay JSON. No trace joins
between guests. Check identical DDC/events files, projected parent trace
(excluding extra probes, final configuration print and wall time), MOV
hash and parent evidence. All 12 comparisons agree. Earlier START, AUX
stores and STOP dispatch identity match across the four schedules.

```sh
# One fresh cold guest per cell. N=170 or 162. Retain <directory>.log beside each.
# Original parent directories: hpdlateN and hpdlatepushN at $originals.
# Extra parent controls: plain318-N, plain319-N under $root.
# Full probe: e316-N, e318-N, e319-N, e321-N. Depth: d318-N, d319-N.
# Arms respectively hpd-late, hpd-late-318, hpd-late-319, hpd-late-push-late.
python3 /tools/run_nikon_hold_origin.py "$build" /master /vendor /out/replay /factory "$arm" --probe "$probe"
# probe = control / phase / depth. Redirect both guest streams to sibling log.
"$py" scripts/check_nikon_exmcu_phase.py "$build" "$root" "$originals" "$master" > "$report"
"$py" -m unittest discover -s tests -p 'test_nikon_exmcu*.py'
```

Negative controls include missing/duplicated transfers and totals,
reused vs fresh blocks, substituted callback, missing copy ACK,
mismatched SP or payload, missing intermediate state, changed ROM
lookup, late delivery with intact event set, observer drift and
self-comparison. All parent HPD/REC controls replayed unchanged.
No firmware, image, packet dump or private log is published.

<!-- research-graph -->
```json
{
  "id": "exp.nikon-exmcu-phase",
  "label": "Separate Ex MCU arrival, queue readiness and phase-6 state at early STOP",
  "anchor": "nikon-exmcu-phase",
  "runs": {
    "C1.70": {
      "module": "eg1850_mas_01700",
      "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4",
      "status": "PASS"
    },
    "C1.62": {
      "module": "eg1850_mas_0162a",
      "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b",
      "status": "PASS"
    }
  },
  "scripts": [
    "scripts/check_nikon_exmcu_phase.py",
    "scripts/nikon_exmcu_fifo.py",
    "scripts/relink_nikon_exmcu.py",
    "scripts/run_nikon_hold_origin.py",
    "scripts/check_nikon_hold_origin.py"
  ],
  "conditions": "Stock cold virtual FHD30 Off HDMI 10-bit request, HPD 22.5, REC 25/38, end 48. Move one periodic push to 31.6/31.8/31.9/32.1; independent depth observer on 31.8/31.9.",
  "limits": "Synthetic packets. No photo result transferred. Only ordered XP and bounded clocks. Counted AVC sites do not measure sensor or physical codec; no hardware.",
  "nodes": [
    {"id":"claim.nikon-stage-bind","label":"The four depth guests have one observed post through receive and one dispatcher identity through the event 8 ROM lookup. No slot extraction probe in #90.","anchor":"nikon-stage-bind","evidence":["static","emulated"],"hypothesis":"supported"},
    {
      "id": "claim.nikon-exmcu-wait",
      "label": "The scheduled 09:03 instance, not a synchronous reply, reaches the native 03030001 consumer and resumes the same mask-4 waiter in the measured REC interval.",
      "anchor": "nikon-exmcu-receiver",
      "evidence": [
        "static",
        "emulated"
      ],
      "hypothesis": "supported"
    },
    {
      "id": "claim.nikon-exmcu-sio-lag",
      "label": "The 233 ms early-packet lag at HPD 22.5 is spent waiting for the scheduled packet in the modeled SIO FIFO.",
      "anchor": "nikon-exmcu-matrix",
      "evidence": [
        "emulated"
      ],
      "hypothesis": "refuted"
    },
    {
      "id": "claim.nikon-exmcu-stage4",
      "label": "CPU0 dispatch of the readiness callback follows both resume and CPU1 posting, whose order reverses. Stage 4 leads to the observed movie mask-20 consumer.",
      "anchor": "nikon-exmcu-receiver",
      "evidence": [
        "static",
        "emulated"
      ],
      "hypothesis": "supported"
    },
    {
      "id": "claim.nikon-exmcu-order",
      "label": "At 318 versus 319 the same 04190042 is delivered on opposite sides of stage 6. ROM event 8 gives 9 to 14 versus 6 to 6; only the former reaches 04190041 and closure.",
      "anchor": "nikon-exmcu-order",
      "evidence": [
        "static",
        "emulated"
      ],
      "hypothesis": "supported"
    },
    {
      "id": "claim.nikon-exmcu-counted",
      "label": "Both builds close at 316/318 but not 319/321 by 48 s, with no end command or terminal sync at the counted model sites.",
      "anchor": "nikon-exmcu-matrix",
      "evidence": [
        "emulated"
      ],
      "hypothesis": "supported"
    },
    {
      "id": "question.nikon-exmcu-delivery",
      "label": "What schedules 04190042 delivery relative to the stage queue after the waiter resumes?",
      "anchor": "nikon-exmcu-order",
      "evidence": [
        "unverified"
      ],
      "hypothesis": "open"
    }
  ],
  "edges": [
    ["claim.nikon-stage-bind","depends_on","claim.nikon-exmcu-order"],
    [
      "claim.nikon-exmcu-wait",
      "depends_on",
      "claim.nikon-hold-origin-phase-push"
    ],
    [
      "claim.nikon-exmcu-sio-lag",
      "depends_on",
      "claim.nikon-exmcu-wait"
    ],
    [
      "claim.nikon-exmcu-stage4",
      "depends_on",
      "claim.nikon-exmcu-wait"
    ],
    [
      "claim.nikon-exmcu-stage4",
      "depends_on",
      "claim.nikon-hold-stop-is-notification"
    ],
    [
      "claim.nikon-exmcu-order",
      "depends_on",
      "claim.nikon-exmcu-stage4"
    ],
    [
      "claim.nikon-exmcu-counted",
      "depends_on",
      "claim.nikon-exmcu-order"
    ],
    [
      "claim.nikon-exmcu-counted",
      "depends_on",
      "claim.nikon-hold-coverage"
    ],
    [
      "question.nikon-exmcu-delivery",
      "depends_on",
      "claim.nikon-exmcu-order"
    ]
  ]
}
```
