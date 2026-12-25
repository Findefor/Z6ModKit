<a id="nikon-route-scope"></a>
# Does the log profile exclude even the lower card command path?

**C1.70 PASS, C1.62 PASS** for the test. The blanket exclusion is
**refuted in these windows**. This extends the [Off arm](nikon-documented-behavior.md#nikon-joined).
It does **not** show a log pixel at the codec or a normal START.
Original Thumb code, EG base 10020000 hex. Addresses below are runtime,
C1.70 / C1.62; subtract the base only for bytes in the original image.

## FHD 30000/1001: keep the effective profile live

Run `python3 scripts/check_nikon_route_scope.py C1.70 <master>` and
repeat with C1.62 and the corresponding extracted master. Hash checked.
Also replayed `avc_producer_config.inspect(image, build)` on both for
the unchanged default. No emulator changes or new recording.

* `emulated`: fresh CPU per case, same CPU across windows per case.
  Use the joint DDC fixture, saved STANDARD, requests 126D/E and 12A4,
  C01=1 C02=4. Let the original code resolve effective properties, build
  a movie display record and handle an explicit lane request. Do not write
  1688, a tone table or the final snapshot. "Live" is the state of this
  replay, **not** a running camera or full REC-controller subscription.
* Start with that snapshot. The mode switch reaches common backing
  lookup 10266B20 / 102669E4. The tone arm at 10266B5A / 10266A1E
  is different: with +2795 zero it includes a call with (0,23h,0)
  at 10266B7C / 10266A40. Supply R7 scratch, check [R7+4] changed
  from a sentinel to zero. This does **not** establish resource
  availability. The common constructor seeds 30 distinct pairs; 240
  is the backing record capacity, not proof of resident camera RAM.
* Supply **lower OPEN** (1,2,0), workspace, lock, timer and task services,
  and a **separate mode-zero phase 3**. Execute factory +13E..176 and
  +220..226 for six supplied ordinals; check +270=1, +30/+34=(1,n).
  Supply frame links to configuration and input/HDMI objects. Use
  original graph selection and pool acquisition for +A8. No substituted
  W1 addresses, filled Y/C planes, synthetic codec response or MOV.
* Explicitly schedule lane 5 entry 2; verify the native node-77 mailbox
  packet and operation table. **Invoke** the indicated callback
  1026B1E0 / 1026B0A4, not the intervening DMA wait. At the actual
  BL 1026B232 / 1026B0F6 to 10487514 / 10486644 recheck frame, slot,
  saved and effective properties, +46C depth/tone, +4D4 format,
  flags and all 58h profile bytes. Verify (slot+18h,1,0) and the
  original enqueue, compare its packet with the adapter's stack copy
  on the consumer turn. Lane depths (0,n−1) → (1,n−1); IDs 0..n−1
  occupied. No conclusion about release after the first device wait.

| HDMI request | 16A5/1688/16BF | converted bytes (hex) | mode/job decimal | graph table |
|---|---|---|---|---|
| 8 Off | 100 | 8C 88 84 | 6/9 | C2BAF7D4 / C2BAF628 |
| 10 Off | 000 | 8C 88 84 | 7/9 | same as 8 Off |
| 10 N-Log | 010 | 80 80 80 | 21/9 | C2BB12DC / C2BB1130 |
| 10 HLG | 001 | 84 82 82 | 25/9 | same as N-Log |

All four: six distinct tag 2 format 0 pairs, pitch 1920 each, storage
1920×1088, active 1920×1080, C−Y=1FFE00h. Turns 1–5 no observed AVC
page stores, turn 6 **178 ordered (offset,value) writes, identical**
within each build, including +43C Y/C in **3,1,2,6,4,5** order;
+480=40000780h, +E30=100 decimal, +E48=400h. CPU writes only.
Fixture backing and lower preset deliberately match. The controls
show this is not automatic: N-Log with OPEN but no phase has +30/+34
zero and never calls submit. With phase but no OPEN the call returns
zero. Both leave the queue empty with no such stores.

**Separate writer check:** in `check_avc_output.session(image,build,[],
LIMIT,preset=(1,k,0),event_capacity=48)` (LIMIT from check_avc_pixels),
read three bytes at `mux.s.queue+0x48+0x66` after OPEN for k=2,6,7,8,9.
Each reads (1,k,0) on both masters; G=queue+F8h = C1F59978 / C1F56EF8.
Thus the 1/7..9 selector can be supplied by a lower preset, but is
**not** the FHD30 pair in the four joined cases. Neither observation
proves which branch a full guest uses during file creation.

## Same replay: where would the first quartet be written?

This is a **command intersection**. Under each of the four requests,
run one additional producer window on the same CPU **at acquisition 4,
before submit 4**. The first three have already been submitted. This
is a chosen inspection point, **not** an attainable timing claim.

1. With the actual frame mode byte and +144, run the two selector
   fragments below. Original batch 10264CFC / 10264BC0, arguments
   (frame,4,job+4). The card list +70 has queued four entries from
   acquisition. The W8 and auxiliary lists are empty by construction:
   supply the **fallback source** pointer to the constructed input.
   The builder copies that single source, not four generations. It
   consumes the four **real pool objects** at job+738, in order,
   +70 count 4 → 0. No destination addresses or pointers are injected.
2. With +7F4..7FC = 1,0,1 and fixture tile metadata (16×9, first
   exponent word 0707h, otherwise zero), dispatch job 9 into its own
   builder 102BA3DE / 102BA02A. Check the returned **20** nodes against
   the job-9 publisher's table, not the 28-node UHD table. Reconstruct
   links in decimal: 1→2→3→4→5→6→**7** for card and
   4→8→9→10→14→17 on a sibling branch. With the stock allocator
   and idle channels, nodes 1 and 7 map to channels 8 and 1.
3. Read the actual range/command fields and execute the original
   terminal writers into modeled registers. For each wide case node 6
   and 14 limits +58,+60 = 4095, but +68 bits 7:4 = **4 vs 0**.
   At 8 Off, 255 and 0 vs 0. The input terminal changes from
   09000201h, pitch 2016, to 09010001h, pitch 3024. Card terminal
   **09000201h, pitch 1920, 1920×1080** with the first acquired Y/C
   pair in all four cases. This is evidence for a narrower card
   representation, not a measured shift, rounding law or HDMI output.
4. Invoke publisher 102BF070 / 102BECBC with (9,1,0,job) through
   the shadow build before notify. Invoke the bank copy separately.
   All four Y words at 20102304h + 40h×row equal the acquired Y
   addresses in submission order, which also appear at AVC in coded
   order. Check that the Y/C descriptor pairs did not change. Only Y
   is measured in this row bank. **Busy control:** occupy channel 1
   in just the N-Log allocation fixture. The card maps to 2; the
   four Y writes move by one word, leaving the old column empty.
   All 178 AVC writes still match. No inference of physical availability.

Thus neither absence of a card descriptor nor exclusion from the
FHD publisher is intrinsic to mode 21 in this fixture. It does **not**
follow that W1 was written before an AVC read: no DMA occurs here.

## Countercheck: why the cold 10/Off recording is not this setup

In the two [cold 10/Off controls](nikon-lane.md#nikon-lane-contrasts),
**62/62 jobs per build during REC have pitch 2016**. The second
lane enable completes after STOP and final sync in those recordings;
it also completes without any REC in separate controls. A different
[layout observer](nikon-active-w8.md#nikon-active-w8-native) sees
flags 1→5, mode 10→11 and pitch 2016→3024, depth fixed at zero.
This is not the supplied flags 4, format 0/1/4 arm above.

**Late positive control:** [settled Off START](nikon-late-rec.md#nikon-late-simultaneous)
after the channel commit and full store gives 80/80 active jobs at
3024 for HDMI 10 and 80/80 at 2016 for HDMI 8 on **each** build.
This refutes a general narrow-W8 requirement during REC. It does not
demonstrate log admission, a wide W1 or higher encoded precision.

**New discrimination: does effective tone alone select mode 21?**
No. On both masters run 48 additional isolated selectors per build:
four effective tuples × flags 1/5 × byte +4D8 0/1 × dispatcher phase
0/1/3. Use a separate geometry fixture, family 1, bytes 4/1/4/4
at +4D4, +471 zero. As in compare_hdmi_card supply the asynchronous
property results to the snapshot fragment. Set synthetic dispatcher
D+12 (hex); D+14 and word D+148 are zero. D is the
[existing phase object](avc-stop-pending.md#avc-w8-frame30), not a
newly inferred REC latch. Invoke the input constructor then the mode
and job selectors. During mode selection observe actual reads.

| Flags | D+12 | +4D8 | modes decimal: 8 Off / 10 Off / log / HLG | job | input pitch |
|---|---|---|---|---|---|
| 1 | 0 | either | 29 / 29 / 29 / 29 | 6 | 2016 |
| 1 | 1 or 3 | 0 | 6 / 6 / 6 / 6 | 9 | 2016 |
| 1 | 1 or 3 | 1 | 10 / 10 / 10 / 10 | 9 | 2016 |
| 5 | any tested | 0 | 6 / 7 / 21 / 25 | 9 | 2016 / 3024 / 3024 / 3024 |
| 5 | any tested | 1 | 10 / 11 / 21 / 25 | 9 | 2016 / 3024 / 3024 / 3024 |

The FHD selector at 1031587E / 10314F0A tests +AC bit 2. Clear:
it reads D+12 via 1031584C / 10314ED8, **not** +46E or +46F.
Set: it reads +46E and, unless log, +46F, **not** D+12. Thus the
phase used for frame eligibility also participates in a different
mode choice, conditional on the lane. The +4D8 and phase combinations
are controls, not measurements of those bytes in a cold log guest.
Skipping the tone fields here does not imply MIPU stops applying a
curve. The next comparison needs both lane state and actual table
loads across the recording transition.

## Does the stock job have identical setup?

**No.** Separate `compare_hdmi_card` control, *not* the CPU above.
For each build and row use a fresh Trace, independent baseline
`construct(dim,False,1)` for card geometry (dim 1/2), then
`construct_hdmi_descriptor` with that active size, depth/log/HLG
tuple above, allocation 58000001h, format (0,1,4)/(2,2,4).
Set pool base 60000001h and call input_surface(OBJ,CFG,1Ah),
mode_selector(CFG), job_selector(mode). Set CTX+144h to CFG,
byte +D to mode. Run job_selector +12Ch..234h with R4..6=JOB,CTX,0.

| Geometry | modes in table order | job | input Y pitch 8/10 | HDMI 8/10 | baseline card | job words +7C4,+7C8,+7CC |
|---|---|---|---|---|---|---|
| FHD | 6,7,21,25 | 9 | 2016/3024 | 1920/2880 | 1920 | 110,111,011,011 |
| UHD | 16,17,23,27 | 10 | 4032/6048 | 3840/5760 | 3984 | 010,011,011,011 |

For +2D8h..35Eh set R3=1, same R4..6, R7=ARG+300h. Vary words
CTX+30,+38, ARG+378 and bytes CFG+471,+2795 (hex) as
00000,10000,01000,00100,10010,10001. Initialize the three output
words to 55 decimal before each run. +7F4/+7F8/+7FC yield
100,101,101,101,001,000 in **all eight** cases on each build.
This tests particular request fields, not display operation. +7C4
changes in FHD even at fixed wide pitch: matching job numbers or
lower commands do not settle the earlier resource or pixel path.

## Is one RAW edge enough to diagnose the upstream gap?

Re-ran [supply](nikon-supply.md) on the eight archives. Both per-build
reports identical to their prior outputs. Group each run's views by
distinct pop, not sample or file; take row 1 and count
`ready_to_clear.raw` and `.iip` by result. For 120 such episodes each,
**zero** intervening IIP ticks in both outcomes. With one RAW edge:
81 late and 36 intact / 51 late and 52 intact. With none: 3 late and
0 intact / 4 late and 13 intact. One edge is **not** a discriminator.
At clear the corresponding +90 depth is 4 late versus 0 intact; it
reflects pop order, not proof the descriptor still owns the bytes.
See [early F19](safety-ring.md#ring-refill) and the
[separate IRQ contrast](nikon-fence.md). No phase or lifetime repair
follows. The [nonempty-queue follow-up](nikon-delivery.md) observes one
model IDR on the original assigned pair, not boot-level continuity.

<details>
<summary>Evidence graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-route-scope",
  "label":"FHD N-Log snapshot through stock card and AVC command windows",
  "anchor":"nikon-route-scope",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_route_scope.py","scripts/avc_producer_config.py","scripts/avc_producer_stream.py","scripts/check_avc_output.py","scripts/check_avc_pixels.py","scripts/check_nikon_joint.py","scripts/check_nikon_output.py","scripts/check_nikon_profile.py","scripts/avc_w8_frame.py","scripts/trace_card_avc.py","scripts/trace_avc_service.py","scripts/trace_mipu_image_wait.py","scripts/trace_mipu_wait.py","scripts/analyze_frame_producer.py","scripts/analyze_frame_input.py","scripts/compare_hdmi_card.py","scripts/check_nikon_supply.py","scripts/check_nikon_w1_route.py","scripts/trace_card_format.py"],
  "conditions":"Same CPU within each arm. Synthetic EDID, explicit output and lower OPEN, phase, graph callback and service turns; separate geometry slices and archived supply census.",
  "limits":"No user REC in the slice; no W1 store, pixel DMA, codec response or newly generated movie. No physical timing claim.",
  "nodes":[
    {"id":"object.nikon-route-submit","label":"Call from node 77 to submit","space":"runtime-code","addresses":{"C1.70":"0x1026B232","C1.62":"0x1026B0F6"}},
    {"id":"claim.nikon-route-commands","label":"With supplied phase and OPEN, FHD job 9 under effective N-Log, HLG and both Off controls gives identical ordered AVC register writes through first wait.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-route-phase","label":"In bounded FHD selectors, +AC bit 2 separates a dispatcher-phase read without tone reads from tone reads without a phase read.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-route-quartet","label":"The FHD job 9 builder consumes the same four acquired slots and posts their Y addresses to the selected card channel even in mode 21.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"condition.nikon-route-input","label":"Explicit lower stimuli and callback scheduling only. No card pixel writer or codec read measured."},
    {"id":"claim.nikon-route-raw","label":"One RAW edge between quartet readiness and position-one clear discriminates an intact pop from a late one.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-route-writer","label":"Does the selected tone graph publish a narrower W1 to those exact slots in time?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.nikon-route-scope","depends_on","claim.nikon-lower"],
    ["question.nikon-route-writer","depends_on","question.nikon-recheck-order"],
    ["question.nikon-route-writer","depends_on","claim.nikon-encoder-fields"],
    ["question.nikon-route-writer","depends_on","claim.nikon-ledger-original-writer"],
    ["exp.nikon-route-scope","depends_on","claim.nikon-live-color-raw"],
    ["exp.nikon-route-scope","depends_on","claim.avc-w8-rec-fields"],
    ["exp.nikon-route-scope","depends_on","claim.nikon-w1-pointer-rotation"],
    ["exp.nikon-route-scope","depends_on","claim.nikon-rate"],
    ["exp.nikon-route-scope","depends_on","claim.nikon-supply-no-attempt"],
    ["exp.nikon-route-scope","depends_on","claim.nikon-fence-release"],
    ["exp.nikon-route-scope","depends_on","exp.safety-ring"],
    ["claim.nikon-route-phase","depends_on","claim.avc-w8-rec-fields"],
    ["claim.nikon-route-phase","depends_on","claim.nikon-active-w8-gate"],
    ["claim.nikon-route-phase","depends_on","claim.nikon-lane-origin"],
    ["exp.nikon-route-scope","depends_on","claim.nikon-late-retain"],
    ["exp.nikon-route-scope","depends_on","claim.nikon-late-simultaneous"],
    ["question.nikon-route-writer","depends_on","claim.nikon-delivery-read"],
    ["question.nikon-route-writer","depends_on","claim.nikon-route-phase"],
    ["claim.nikon-route-quartet","limited_by","condition.nikon-route-input"],
    ["claim.nikon-route-quartet","depends_on","claim.nikon-w1-next-fifo"],
    ["question.nikon-route-writer","depends_on","claim.nikon-route-quartet"],
    ["claim.nikon-route-commands","depends_on","object.nikon-route-submit"],
    ["claim.nikon-route-commands","limited_by","condition.nikon-route-input"],
    ["question.nikon-route-writer","depends_on","claim.nikon-route-commands"],
    ["claim.nikon-route-raw","depends_on","claim.nikon-supply-no-attempt"]
  ]
}
```

</details>
