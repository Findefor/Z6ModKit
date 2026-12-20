# Who owns the old pair at an AVC read?

<a id="nikon-owner"></a>
## Question and prediction

Follow the [#54 state experiment](nikon-fidelity.md#nikon-lineage) from
`352397a`. If a missing or late bank response explains a stale IDR,
expect a bank still pending at refill, a skipped input triple, or a
different pair at read. If reuse plus a missed W1 explains it, expect
a new queue copy of the old address, ordinary bank turnover and **no**
new matching write. A third possibility is a good write, but an older
scheduled turn in the same eight-row cycle.

**C1.70 PASS; C1.62 PASS for regression.** All active triples have
receipts; lack of a bank ACK is refuted in these runs. C1.70 samples 31
and 46 fit different mechanisms. Neither finding is a claim about
physical last use, missing display frames or a supported recording mode.

## Provenance and boundaries

**Pair correction after 2c6b49c.** The generic one-factor comparison
also accepts a change of observer alone. The ownership CLI now requires
the same observer and opposite boolean FE polarities even without
`--developer`. Explicit replay still requires both complete developer
joins. Compare the dense control separately; it is not an inverse arm.

Original EG Thumb base `10020000`; subtract it for file offsets, not for
RAM or MMIO. Masters and SHA-256 below. One cold guest per row, late EDID
edge, 1080p30 / HDMI depth request 10 / Off, paired FE markers and
unmodified START/STOP as in [#54](nikon-fidelity.md#nikon-replay).
[#50](avc-w8-unshifted.md) supplies polarity and actual-load controls;
[#51](avc-skip-model.md#skip-stock) predicts the 3,1,2 then 6,4,5
order, not a read on every submission. Following
[#59](https://github.com/Findefor/Z6ModKit/blob/cb735a1b05850d4de58f5d4edcc0d32163ded541/docs/experiments/avc-observer-phase.md),
add **no guest stops**. Compare old/new input digests, jobs, writes,
read times, slots, NALs, MOV and published timeline separately for
each matched arm. Do not copy data between them.

- [Queue](../../scripts/run_w8_full_movie.py): sample R8 request and
  28-byte descriptor, plus the 32-byte stack copy and accepted result
  at the **existing** enqueue return. The extra word is zero in these
  single, non-repeat submissions. Snapshot the 30-entry, 20-byte input
  ring and both grouped descriptors, not just queue depth. Compare the
  actual group (size, both addresses) to the MMIO order. As in the
  [two-bank control](mipu-avc-frame-identity.md#ev-avc-depth), the
  controller, descriptor and underlying pixels have different lifetimes.
  A snapshot bounds the cursor change; it is not the instruction time.
- [Row selector](../../scripts/check_w8_row_selection.py): verify the
  selected W1 and W8 against the last writes for that row, one turn at
  a time. Use [the existing witness](../../scripts/check_nikon_fidelity.py)
  for actual output, W8 traffic, last overlapping writer and decoded
  published IDR. A scheduled row, programmed pair or P_SKIP is not a
  successful transfer.
- Arne Baeyens, qemu-expeed main
  [663416a2, expeed6_h264_encode_frame/read/write](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_h264.c#L295-L404):
  `24070000+438/43C` choose/set a slot; after each third encoded picture
  the model sets alternating `10000/20000` bits. Verify status read at
  `+C28`, guest write-one-to-clear at `+C30`, sequence, bank, deadline
  and next programming independently. This is **not** a per-input ACK.
  Do not assign a physical release to an IRQ, cursor, or cached address.

| Runtime / RAM | C1.70 | C1.62 |
| --- | --- | --- |
| enqueue return | 10488D0A | 10487E3A |
| ring (write/read indices at +258/+25C) | C1D41CA8 | C1D3F228 |
| group 0 / 1 | C1D4DFDC / C1D4E034 | C1D4B55C / C1D4B5B4 |

**External method only.** jackControls' [Z7 II AF issue #20](https://github.com/JKWTCN/z7ii-extensions/issues/20)
(20 Dec 2026) describes a simulation, not hardware. The comparison of
an absent reply with a late matching reply in
[v0.39.2, peer_detect](https://github.com/JKWTCN/z7ii-extensions/blob/bacc13c0b4c025827201fbbb94c47d93f064ae93/extensions/sdk/core/subject_af_peer.c#L52-L89)
motivates checking generation identity across a delay. Our synthetic
ledger controls accept a matching late receipt inside the observation
window but reject absence, a later same-bank sequence, duplicates,
wrong bank or crossing the next sync. This tests the **analyzer**, not
the guest's response to a forced stall. No AF code, wait bound, address
or subsystem conclusion is transferred.

<a id="nikon-owner-lifetime"></a>
## C1.70 state direct, one boot

Times are virtual nanoseconds. Counts start at one, slots at zero. An
input ordinal is the accepted copy number, not a RAW generation. The
first two groups can drain before the first slot writes; no assertion
that each initial ring record was still resident at the next snapshot.

| Observation | Sample 31 | Sample 46 |
| --- | ---: | ---: |
| Y/C pair | 8D9AC800 / 8DBAC600 | 8E9CC000 / 8EBCBE00 |
| Descriptor pointer | C2D15520 | C2D15CB8 |
| Prior input → prior slot → bank ACK | 4 → 36 → 26482347928 | 9 → 0 → 26582454288 |
| New accepted input / time | 33 / 27082311496 | 48 / 27584217608 |
| Ring index, resident at inputs | 3, 34–36 | 18, 49–51 |
| Read cursor reaches index by input | 37 | 52 |
| Same-bank ACK before refill | 27183136400 | 27683644864 |
| Program order / Y slot | 33,31,32 / 0 | 48,46,47 / 32 |
| Y slot programming | 27183423472 | 27683811168 |
| Last matching W1 writer | 26075697424 | 27543964368 |
| AVC load | 27316584152 | 27817094984 |
| Last completed W1 / generation read | 40 / **4** | 56 / **48** |
| Group ACK → next slot program | 27383342896 → 27384457088 | 27883844576 → 27884417280 |

**31: same destination, no refresh.** Input 33 reuses input 4's
descriptor and both addresses after the earlier bank response. Row 0
received W1 at 27118158464 and W8 at 27118158976. At 27310387424
turn 41 selected that Y but W8 was `C2D06931`, not an aligned image
address. No W1 callback occurred for that turn. In the 70 observed
turns through the last non-ending sync, 25 had W8 zero; 29, 41, 45
and 49 had misaligned W8. Exactly those five lacked W1. See
[`ev_window` / `render_window`](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/iip_model.c#L628-L681):
a non-stream address with low seven bits set fails that check. The
byte witness still names the turn-4 pair, not the turn-40 output.

**46: different destination at the same row.** Row 7 targeted
`8E9CC000` at turn 48 and wrote both planes. The queue copy followed
that write. At 27784659464 its W1 setting changed to `950FC000`.
Turn 56 wrote there at 27810898256; AVC still read the older slot-32
pair. No skipped write on turn 56, no newer observed overlap on the
selected pair. A new picture elsewhere cannot refresh its contents.

**Independent reason probe.** In another C1.70 state guest, log
`iip_eval_why` immediately after the failed dry trace on the scheduled
row. The model resets this reason in each `out_unit`. Exactly the
five missing turns above reported the W1 ← 35 ← 48 ← 2D ← W8 path
and a window-8 DRAM/plausibility failure, including turn 41 with
Y `8D9AC800`, input `C2D06931`, 2014×1130, pitches 2016.
That word fails alignment; the check does not tell us why it was
programmed. No extra reads of guest RAM and no fallback plane.
This run independently matches the earlier direct jobs through MOV.
On C1.62 the same reason probe reproduces its own direct baseline:
both missing writes (turns 37 and 69) report W8 rejection, not an
absent queue ACK. These are not turns 41 and 56 from the other build.

## Independent contrasts

| Build / arm | Enqueues / active triples | Max third sync → bank ACK ns | Published FE |
| --- | ---: | ---: | --- |
| C1.70 direct | 69 / 20 | 45,168 | 11,26,4,48 |
| C1.70 inverse | 69 / 20 | 53,544 | 11,26,4,48 |
| C1.70 fields direct | 72 / 21 | 53,072 | 11,26,unknown,56 |
| C1.62 direct | 72 / 21 | 53,624 | 13,20,43,58 |

Inverse: turn 41 uses a different invalid W8 (`C2D106F9`) and also
misses. Both state polarities pass the strict developer and IDR join.
In the separate dense session, turn 41 now writes from `ED2AEC00`
with mixed provenance and turn 56 writes the target itself. Guest
closed, host QMP quit **FAIL** after VTIME-END. C1.62 uses different
pairs for 31 and 46; the older IDR is 16 (20 vs 28). In each run
two extra programmed triples beyond the observed active groups are
not counted as reads. The 21-group runs have 63 coded callbacks,
only 60 published. Direct, dense and regression each reproduce their
own earlier non-owner control on the compared fields. This is not
observer neutrality across different probe sets.

<a id="nikon-owner-replay"></a>
## Reproduce

Use the [fidelity recipe](nikon-fidelity.md#nikon-replay) in a separate
Linux volume. After the fidelity patch (not the site census), apply
[the owner patch](../../patches/nikon-owner.patch) with `patch -F0 -p1`
in QEMU. The row probes adapt the existing
[selection patch](../../patches/iip-663416a2-selection.patch).
GPL-2.0-or-later; upstream copyright Arne Baeyens, 2026.
Measured ELF SHA-256
`38c5419adea9dfb144c0badc9f0d29ea176f9083d4a81062f420ff3a177b0ab6`.
For the independent diagnostic only, additionally apply the
[reason patch](../../patches/nikon-owner-reason.patch) before rebuilding
(ELF `4df1371ea28149b5d0a447b63e746f4daf953995f15d9754dbe07c9f2e0335f9`).
Use the same boot recipe with `-e LAB_ROWS=1 -e LAB_OWNER=1` in
addition to the marker, byte, fixture and W1 controls. Record exit
status even for the separate fields diagnostic.

```sh
"$py" -m unittest discover -s tests -p test_nikon_owner.py
"$py" scripts/check_nikon_owner.py "$direct" --pair "$inverse" --developer "$board/qemu" --baseline "$old_direct"
"$py" scripts/check_nikon_owner.py "$reason" --require-reason --baseline "$old_direct"
"$py" scripts/check_nikon_owner.py "$reg" --baseline "$old_reg"
"$py" scripts/check_nikon_owner.py "$reason62" --require-reason --baseline "$old_reg"
"$py" scripts/check_nikon_owner.py "$dense" --baseline "$old_dense"
```

Open: which original producer populates the invalid W8 word and what
synchronizes the IIP and grouped AVC schedules? Keep packet snapshots,
firmware, traces and media private. Offline only; Hardware NO-GO.

<details>
<summary>Evidence graph · observed W1 lifetimes</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-owner",
  "label":"Cold input copies, bank turnover and scheduled W1 refresh",
  "anchor":"nikon-owner",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_owner.py","scripts/run_w8_full_movie.py","scripts/check_nikon_fidelity.py","scripts/check_w8_row_selection.py","scripts/run_nikon_ddc.py"],
  "conditions":"Marked state with original queue packets and scheduled row trace. Pairs require identical observers and opposite FE polarities. Fields and baseline each separate.",
  "limits":"Snapshots, not continuous RAM tracing. Bank W1C is not a physical lease. Fields QMP quit failed after VTIME-END.",
  "nodes":[
    {"id":"claim.nikon-owner-ack","label":"A missing bank ACK or skipped queued triple is necessary for the stale IDRs observed in these guests.","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-owner-reuse","builds":["C1.70"],"anchor":"nikon-owner-lifetime","label":"Sample 31 reuses input 4 as 33 without turn 41 refresh. Sample 46 reads turn 48 after turn 56 wrote a different destination.","hypothesis":"supported","evidence":["emulated"]},
    {"id":"question.nikon-owner-row","builds":["C1.70"],"label":"What programs the misaligned W8 word on the reused W1 row and coordinates that row with the AVC triple?","hypothesis":"open","evidence":["unverified"]}
  ],
  "edges":[
    ["claim.nikon-owner-ack","depends_on","question.nikon-w1-age"],
    ["claim.nikon-owner-ack","depends_on","claim.two-banks"],
    ["claim.nikon-owner-ack","depends_on","question.avc-skip-refill"],
    ["claim.nikon-owner-reuse","depends_on","claim.nikon-owner-ack"],
    ["claim.nikon-owner-reuse","depends_on","claim.avc-w8-row-counter"],
    ["claim.nikon-owner-reuse","depends_on","claim.nikon-fidelity"],
    ["question.nikon-owner-row","depends_on","claim.nikon-owner-reuse"]
  ]
}
```
</details>
