# IIP row selection and mixed W8 inputs after late REC

<a id="nikon-iip-mix"></a>

**Question.** Why do eight IDRs in the [late lineage runs](nikon-lineage.md#nikon-lineage-rows)
consume other surfaces when both current MIPU rings have written?
Compare the selected native IIP word with actual guest read addresses,
not the nominal raw candidate or latest W8 word. If the evaluator
invented the wrong base, the selected word and observed read origin
would disagree. If a stale 2d cache caused the mix, the direct W1 case
would not exhibit the same mix with the same read geometry.

**C1.70 exploratory PASS; C1.62 decisive regression PASS** for the
bounded #78 row replay. The evidence below distinguishes addressing,
prior data, unresolved writers and independent AVC input selection.
It does not restore fresh RAW attribution: 16/24 is unchanged.

## Physical byte ranges in model RAM

All eight mixed IDRs load the latest completed **W1**, but its W8
reads use none of the two current MIPU rings, `EDB82C00` and
`EF5A6A00`, and none of these scoped accesses has an observed
current or older MIPU writer. The current Y and C are adjacent at
`Y+0x342420` (1130 × 3024); the last active byte of the
1695-row W8 footprint is at `Y+0x4E323D`. The three tested
alternate-base spans are disjoint from both current spans. In
particular, the half-open ED636C00 span stops at `EDB19E3E`,
before `EDB82C00`. These are **guest RAM** addresses, not offsets
in the master.

Across all 24 original IDRs, the active 3024-byte row lattice and
**byte-level read multiplicity** match after subtracting their actual
bases (one normalized grid per guest); no row padding is read. The
positive replay redirects just these already observed read offsets
to each same-job MIPU ring, counting coverage of 5,343,106/5,343,106
accessed bytes in **each** ring for all eight mixed cases. This is a
host-only coverage substitution. It clears value-mismatch flags for the
counterfactual, does not invent a read value, and does not change MMIO,
run the guest, recompute candidate W1 pixels or establish the hardware
address decoder. A +128 offset control reduces current coverage
to 5,012,306/5,343,106 on each actual sealed prefix.
An RS take mutated to the globally
latest W8 word is rejected.

| Build / lever | IDR | IIP turn (row) | W8 base | Prior W3 / W4 / W2 or W5 reads | Unseen / changed reads |
|---|---:|---|---|---|---|
| 1.70 / 20 | 16 | 130 (1) | ED0EAC00 | 5,064,630 / 0 / W5 278,476 | 0 / 0 |
| 1.70 / 20 | 31 | 145 (0) | ED636C00 | 3,361,714 / 185,879 / W2 1,795,513 | 0 / 0 |
| 1.70 / 20 | 76 | 190 (5) | ED0EAC00 | 5,064,630 / 0 / W5 278,476 | 0 / 0 |
| 1.62 / 20 | 16 | 130 (1) | ED0EAC00 | 4,433,711 / 0 / 0 | 909,395 / 0 |
| 1.62 / 20 | 76 | 190 (5) | ED0EAC00 | 3,244,169 / 0 / W2 1,795,513 | 303,424 / 0 |
| 1.70 / 22 | 31 | 86 (5) | ED636C00 | 3,481,720 / 91,488 / W2 1,004,466 | 765,432 / 0 |
| 1.70 / 22 | 46 | 101 (4) | D00D6600 | 291,204 / 828,727 / W2 3,325,802 | 592,770 / 304,603 |
| 1.62 / 22 | 46 | 101 (4) | ED0EAC00 | 4,693,296 / 121,264 / W2 528,546 | 0 / 0 |

<a id="nikon-iip-selected-word"></a>
## Where the alternate base enters

The extended observer binds the selected row to the last preceding
`RP → RS set` for its **own** word; `RS take` must reproduce
that word, and the same-run bus addresses must have that origin.
This tests the [eight-row scheduler](avc-w8-row-selection.md#row-result)
in these late boots, not by borrowing its other guests. For the
mixed cases the latest global W8 word is EF5A6A00 and peer rows
already contain both current rings. The model picks `(turn−1)%8`,
not the last update or the physical producer. In
[`iip_model.c:ev_window`](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/iip_model.c)
W8 uses the supplied slot for Y and a relative C offset: no remapping
to the current MIPU rings occurs on this DRAM path.

The original Thumb publisher is `103BF8D4` (C1.70, file `+39F8D4`)
or `103BEB38` (C1.62, `+39EB38`). Each has
`LDR.W r5,[r4,r0,LSL #2]; STR r5,[r3]`. Check the live operands:
`r0=8`, `r3=0x20100000 + offset`, and `r5` is the recorded word.
For both W1 and W8 check the bank-relative `r1=row%4`, the recording
job base `r2=C237815C/C23754DC` (C1.70/C1.62 respectively), and
`r4=r2+0x40*r1`. The latter check rejects a null r4 that would
leave the written value correct while inventing its shadow address.
These bases do not generalize to preview.
Thus the supplied address is already present in the stock job's
shadow word at `r4+0x20`, not synthesized by a width calculation or
chosen by cached pixels. The two banks reuse the same shadow offsets
for equal row indices modulo four. This is a match of actual writes
and reads, not proof of the publisher's intent or of the physical
hardware's selection.

| Build / lever | IDR | W8 MMIO offset | Shadow RAM word |
|---|---:|---|---|
| 1.70 / 20 | 16 | 2260 | C23781BC |
| 1.70 / 20 | 31 | 2220 | C237817C |
| 1.70 / 20 | 76 | 2360 | C23781BC |
| 1.62 / 20 | 16 | 2260 | C237553C |
| 1.62 / 20 | 76 | 2360 | C237553C |
| 1.70 / 22 | 31 | 2360 | C23781BC |
| 1.70 / 22 | 46 | 2320 | C237817C |
| 1.62 / 22 | 46 | 2320 | C23754FC |

**First missing transition:** the producer and lifetime of the
specific packed RAM words **before the native load**. In the
[earlier W8 source investigation](https://github.com/Findefor/Z6ModKit/blob/2111a449673a88c9dc2a81cafe7adbe759b1de2c/docs/experiments/nikon-w8-source.md#nikon-w8-source),
an allocator header was identified using a separate exact-word watch.
Do not equate these aligned surface
values with an allocator-header value or a damaged descriptor
without a same-guest last-write/descriptor-copy witness.

## Previous output, scratch reuse, and coverage gaps

The ED series advances by `0x1C4000`; a wide W8 read spans nearly
three such increments. This is not a set of independently established
allocations. At C1.70/20 IDR31 the marked W3 writes to ED636C00,
ED7FAC00 and ED9BEC00 at T136/143/144 account for
835,903 / 833,878 / 969,986 reads; additionally there are unmarked W3,
marked W4 and W2 regions. Earlier unmarked W3 is not a guess based on
matching values. For example, at 24.407432432 s (C1.70/20) it
stores 1080 × 1920 bytes starting at ED0EAC00 and 540 × 1920
starting at ED426500. This is a different geometry from the marked
W3 path (1024 × 576 with 288 C rows). At 24.440802432 s the unmarked
W5 stores at ED2AEC00 and ED36FC00 (576 and 288 rows of 1024);
278,476 reads in IDR16/76 are attributable to that prior W5, not to
W3 or to a current RAW generation.

On seven of the eight mixed IDRs, W3 reads before its output write and
primes unit `2d` in the same `IipEval`; W1 hits `2d*`, not
W3's just-written destination. C1.70/20 IDR16 directly reads W8 as
W1, yet shows the same W3/W5 total as cached IDR76. The model's
`iip_model.c:render` has an evaluation-local `done[]`, initially
zeroed by `iip_eval_new`. A separate LV destination cache can
suppress a write; neither its hit nor a dry `PX path` is a store.
Use the actual successful transactions. An equal value does not exclude
another writer that stored the same value.

C1.70/22 IDR46 at D00D6600: **all** 304,603 changed accesses are
C-plane accesses at 163,374 distinct addresses. Relative to the
last observed store, 293,557 reads (157,302 addresses) differ
from unmarked W3 at 27.210342704 s and 11,046 (6,072 addresses)
from W2 T89. That unmarked W3 actually stored a 1080-row Y run
from D00D6600 and a 540-row C run from D0411F00; it is not evidence
of which later write changed those bytes. The 592,770 unseen
accesses have no prior store in this census, unlike changed bytes
whose last observed value has been disproven. A complete CPU and
other bus-writer census or an alias-level witness is missing. Do not
attribute the mismatch to W6 in this run merely because another
[experiment](safety-ring.md#ring-overlay) used D00D6600 as W6.

<a id="nikon-iip-old-w1"></a>
## Separate AVC selection: an intact old W1 is not mixed W8

In C1.62/22, IDR1 reads FE48/T48 instead of FE56/T56, and IDR61
uses FE108/T108 instead of FE116/T116. Each pair is eight turns
apart and revisits the **same row within that pair** (row 7 and
row 3 respectively). Both old and new evaluated W8 EF5A6A00; for
the old and new writes this comes from the same shadow `C23755BC`,
through W8 MMIO offsets `23E0` and `22E0` respectively.
The latest W1 succeeded at a different destination, Y
`8E692800 → 95DE2000` and `9B82C000 → 933F6800` respectively;
before either new write, AVC already programmed the old pair and
reads it 274.404944 ms after the old write. Rotation is the scheduling witness for the recurring row,
not a reason for AVC to adopt its new pointer. This is not a failed
IIP refresh of the current row or an eight-frame-old W8 source within
the current evaluation.

In C1.62/20, IDR31 uses pre-START FE55/T55 (row 6) at
`8E359000/8E558E00`. The latest completed W1 is FE144/T144
(row 7), not on the same row. At 36.720035456 s, T145 (row 0)
targets the **same W1 Y** `8E359000` but takes unaligned W8
`C2D201B9` supplied by publisher `103BEB38` from RAM
`C23754FC` into `20102220` at 36.561212872 s.
The strict T145 witness requires that exact word and that it is
within the [`ev_window` model's DRAM address class](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/iip_model.c#L628-L658):
a 32-bit slot at or above `0x80000000`, excluding its special stream
page `0x80000000–0x800FFFFF`. This is a base-address classification,
not a proof of mapped backing or a plane's full extent. The observed
word fails the 128-byte alignment gate (`W8 % 128 == 0x39`);
no W1 write is observed for T145 before AVC loads the intact old pair,
3.008542808 s after the old write. The reason for the invalid native
shadow word remains open; resemblance to an allocator link is not a
writer witness. This is a missed refresh of the queued destination,
not the successful redirected writes seen at +8 turns.

The host regression keeps the generic invalid-W8 check separate from
the case-specific witness. Substituting either `0` or `0x40000000`
still gives a generic invalid W8 but cannot establish a misaligned DRAM
address. Other misaligned DRAM words (e.g. `0xC2D201BA`) also fail the
exact witness. The aligned `0xC2D20180` fails the generic refusal
check, and an omitted T145 take fails the trace binding. These
substitutions exercise the host checker, not the guest or physical IIP.

## Reproduction and limits

Use the four original private captures and named master modules from
[#78](nikon-lineage.md#nikon-lineage), at EG load base `0x10020000`,
with their respective pinned logs. The script rehashes immutable
launch inputs; the initial card digest is compared as a launch record,
not applied to the mutated card. It checks final FAT extraction,
the W1 payloads, decoded frames, sealed journal prefixes and the output
record of each marked compositor pass. The optional report is a
cross-check from the *same* original log, not a basis for a trace
in another guest. For the extended guest, use its own sealed journal,
row-PC trace and the matched, independently recorded original control.
The extended observer combines the selection and PC hooks from the
[row-store observer](https://github.com/Findefor/Z6ModKit/blob/2111a449673a88c9dc2a81cafe7adbe759b1de2c/docs/experiments/nikon-w8-source.md#nikon-w8-source)
with the sealed #78 journal and the separate AVC-consumer observer.
Its ELF SHA-256 is `f71d53cc78dea91e132f5a2928911177c25816ce8355f1ba5888bebcac48ba61`.
The original control compared against it is not the source of any
RP, RS, or store witness.

| Build / lever | Extended launch log SHA-256 |
|---|---|
| 1.70 / 20 | 232a53436951337f58387384a6be43090a1857d3f4f010161430fd32ecdf940c |
| 1.62 / 20 | 7415bcf8bc193f14d1850dac3f1e76ed00e4eefffe0d95c0e03f46795606c308 |
| 1.70 / 22 | 49a674bd662797d112cd67be78e39487f22705841ef67f4831817b378ac4ba92 |
| 1.62 / 22 | 97d51522cce41a926fe0c4688ad77904d83ed3a0a6180c1a5ee09da19f3b014e |

```sh
"$py" scripts/check_nikon_iip_mix.py "$original" --master "$master" --reference "$lineage_report"
"$py" scripts/check_nikon_iip_mix.py "$extended" --master "$master" \
  --control "$original" --observer-sha256 "$observer_hash"
"$py" -m unittest discover -s tests -p test_nikon_iip_mix.py
```

All four original logs match their published SHA-256 values; the host
rechecks 318 coded pictures (81 + 81 + 78 + 78) per capture set.
After tightening the T145 witness, both builds passed the original
and extended host replays at both lever positions; all eight JSON
outputs were byte-identical to their pre-change reports. In a separate
in-memory mutation of the C1.62 lever-20 recording trace, the matching
RP, RS set, and RS take words were changed together for each
substitution above. The original word passed, all four replacements
failed, and dropping only the T145 take failed the independent IIP
timer check.
Negative checks also reject a master from the other build or a report
from the other lever. Neither the MOV clock failures nor the limited
writer census are relaxed. Input bars and DMA callbacks are modeled;
no camera validation. Hardware NO-GO.

<!-- research-graph -->
```json
{
  "id":"exp.nikon-iip-mix",
  "label":"Native row publication selects the W8 source of the eight mixed late IDRs",
  "anchor":"nikon-iip-mix",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_iip_mix.py","scripts/check_nikon_avc_inputs.py","scripts/check_nikon_lineage.py","scripts/check_nikon_late_rec.py"],
  "conditions":"Independent late lever 20/22 FHD30 Off boots; sealed row journal, matched native RP/RS monitor and host-only translated coverage controls.",
  "limits":"The native publisher's inputs are identified, not the producer or lifetime of the RAM shadow. Missing writes and physical IIP behavior are not inferred.",
  "nodes":[
    {"id":"claim.nikon-iip-mix-word","anchor":"nikon-iip-selected-word","label":"The selected native row word supplies the alternate W8 base; the IIP evaluator does not create that base or take the latest global W8 word.","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-iip-mix-cache","label":"Cross-frame 2d reuse is necessary to produce the W3/W5 mixture.","builds":["C1.70"],"hypothesis":"refuted","evidence":["static","emulated"]},
    {"id":"claim.nikon-iip-mix-old-row","anchor":"nikon-iip-old-w1","label":"FE48 and FE108 are each one IIP row revolution earlier than the completed W1 at a different destination, unlike FE55.","builds":["C1.62"],"hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-iip-mix-fe55-refused","anchor":"nikon-iip-old-w1","label":"C1.62 lever 20 T145 targets the queued FE55 W1 destination; its exact W8 word 0xC2D201B9 is in the modeled DRAM address class but fails 128-byte alignment. No T145 W1 write is observed before the AVC read of intact FE55.","builds":["C1.62"],"hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-iip-mix-changed-c","label":"All changed access sites at D00D6600 in simultaneous IDR46 are chroma and retain no valid last-writer attribution.","builds":["C1.70"],"hypothesis":"supported","evidence":["emulated"]},
    {"id":"question.nikon-iip-mix-shadow","label":"Which concrete object and write supplied each alternate W8 word before the native publisher's shadow load?","hypothesis":"open","evidence":["unverified"]},
    {"id":"object.nikon-iip-mix-publisher","label":"Thumb STR r5,[r3] publishing a tapped IIP row slot","space":"runtime-code","addresses":{"C1.70":"0x103BF8D4","C1.62":"0x103BEB38"}}
  ],
  "edges":[["exp.nikon-iip-mix","depends_on","exp.nikon-avc-inputs"],
    ["exp.nikon-iip-mix","depends_on","exp.nikon-lineage"],
    ["claim.nikon-iip-mix-word","depends_on","claim.nikon-lineage-single"],
    ["claim.nikon-iip-mix-changed-c","depends_on","question.nikon-lineage-unseen"],
    ["claim.nikon-iip-mix-old-row","depends_on","claim.nikon-lineage-fe55"],
    ["claim.nikon-iip-mix-fe55-refused","depends_on","claim.nikon-lineage-fe55"],
    ["question.nikon-iip-mix-shadow","depends_on","claim.nikon-iip-mix-word"]
  ]
}
```
