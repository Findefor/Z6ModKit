<a id="nikon-active-bank-phase"></a>
# Active recording: IIP rows and AVC bank phase in #101

**C1.70 and C1.62: PASS for host comparison; fixed phase and universal
bank slip refuted.** No new execution. These are ten separate #101 model
captures, not ten observations of a physical camera.

## Question and predictions

If a joint six-by-eight phase determines the W1 error, a given
(AVC bank, AVC slot, IIP row) must keep its match class every 24
samples and transfer to an independent run. A fixed bank slip must
put **every** wrong original Y in the live opposite bank's equivalent
slot. A stale IIP publication instead predicts the intended Y in
the preceding publication of the same row. Test the latest visible
opposite bank, the actual next group's published words, both
neighbor positions in each bank, and both neighboring IIP rows.
Candidate matches are evidence about addresses, not descriptor identity.

A completion-only explanation predicts that the original destination
was correct before the W1 DMA failed or went late. Premature bank
reuse or write-before-final-read predicts a measurable refill before
ACK, or a W1 overwrite of an intended pair before its read. The
color-only runs remove W1 binding and W8 address selection, not the
color hold or other #101 model instrumentation.

## Capture and join

C1.70 (`eg1850_mas_01700`), then C1.62 (`eg1850_mas_0162a`), the same
verified modules, load base `0x10020000` and model pins as the
[byte](nikon-handoff.md) and [word](nikon-word-route.md) cards. No new
firmware instruction addresses. Reuse the active recording envelope,
original MMIO takes, FE55 register-profile history, bank/queue/ACK
and completed W1/AVC load witnesses. Each sample uses the last IIP
timer strictly before its sync, not the last successful W1. A failed
take is therefore still visible. The previous row **publication**
is the preceding W1 MMIO set for the selected row; the preceding
actual take of that row is counted separately. No future writes are
eligible when comparing active or next-bank words at a take.

The original IIP W1 register exposes Y; the address tests are Y
comparisons, not proof of matching Y/C bytes. Actual DMA and reads
are joined on both plane footprints and hashes. W8 is separately
classified by whether the original selector names either completed
same-develop W8 store. The four classes count **address differences**,
not untouched runs or inferences about exposure.

## Results

All 60-sample captures cover two full 24-phase cycles plus a
12-sample tail; each 300-sample capture covers twelve full cycles
plus that tail. Every full cycle contains all 24 joint keys. The
first cycle is the only training input for the phase comparison;
no counter or shift is fitted. The phase changes in the following
table are a within-run count of keys that exhibit both W1 outcomes
or more than one joint W8/W1 outcome.

| Arm / length | Build | Wrong W1 Y | Live next-bank same slot | Prior same IIP row set / take | Neither candidate | Mixed phases: W1 / joint |
|---|---|---:|---:|---:|---:|---:|
| 8-bit bound 60 | C1.70 | 45 | 30 | 5 / 5 | 10 | 0 / 1 |
| 8-bit bound 300 | C1.70 | 215 | 170 | 15 / 15 | 30 | 2 / 12 |
| 10-bit bound 60 | C1.70 | 45 | 30 | 5 / 5 | 10 | 0 / 3 |
| 10-bit bound 300 | C1.70 | 205 | 191 | 5 / 5 | 9 | 2 / 10 |
| Color 60, no bind | C1.70 | 42 | 37 | 2 / 2 | 3 | 2 / 10 |
| 8-bit bound 60 | C1.62 | 43 | 33 | 3 / 3 | 7 | 2 / 4 |
| 8-bit bound 300 | C1.62 | 203 | 193 | 3 / 3 | 7 | 2 / 12 |
| 10-bit bound 60 | C1.62 | 45 | 30 | 5 / 5 | 10 | 0 / 1 |
| 10-bit bound 300 | C1.62 | 206 | 188 | 6 / 6 | 12 | 2 / 14 |
| Color 60, no bind | C1.62 | 45 | 30 | 5 / 5 | 10 | 0 / 0 |

Across all 1,094 wrong destinations, the live opposite-bank pair
at that slot was already the next queued group's pair. Its Y matched
932/1,094. The previous same-row set and previous same-row take
matched the intended Y on the same 54 samples, disjoint from the
932 hits. For all 1,094 misses, the live neighboring slots in
either bank and the live neighboring IIP row words gave zero hits.
The remaining 108 misses are not explained by either successful
candidate. A frequent next-bank match does not establish a bank
rotation rule or authorize a next-bank destination.

With the same phase lookup learned on a separate short run, the
8-bit and 10-bit 300-sample captures have respectively **10 / 20**
W1 errors on C1.70 and **22 / 19** on C1.62; joint W8/W1 errors
are **50 / 84** and **85 / 79**. A byte-bound short reference
compared with color gives **3** W1 and **13** joint disagreements
on C1.70, and **0** on C1.62. The latter is a local agreement,
not a universal phase. For example, C1.70 byte-bound sample 19
misses but 187 matches at bank 0, slot 0, IIP row 7; C1.62
byte-bound sample 43 matches at that same key after a miss at
sample 19. The other changing W1 key in each long run is
bank 0, slot 0, IIP row 3.

### DMA, timing and last use

All 1,560 AVC targets were already programmed at their corresponding
IIP take. All 1,440 bound writes reached their actual AVC pair before
read, including the 1,007 takes that named a **different** original
W1 destination before the intervention. For the unbound color controls,
the wrong W1 destinations on C1.70 produce 37 timely writes to a
different pair and 5 takes with no W1; on C1.62, 43 and 2. A timely
write to the intended pair occurs on 18 / 15 other color samples
respectively, not necessarily with valid same-generation W8 input.
An address error selected before DMA cannot be explained solely by
a late completion.

The take-to-sync range overlaps exactly between the match and miss
classes in each run. For example, in the long byte arms it is
6.100448–6.139616 ms on C1.70 and 6.952456–6.978568 ms on C1.62.
Within- and cross-build offsets exist; no phase-shift A/B or
interrupt-cause conclusion follows. No same-take W1 write to the
target was replaced before its modeled read, no observed W1 overlap followed a read but
preceded that bank's ACK, and no MMIO refill preceded the displaced
group's ACK. That does not observe physical DMA completion,
software descriptor return, or ownership release. These remain
separate transitions, as in the
[return-window](nikon-return-window.md) control.

Across all runs, 11 channel-0 takes follow acceptance before the
first sample's own take. The 8–9 drain samples per run are included
in the comparisons. Another 160–161 takes follow the last sample's
take and are not counted as sync opportunities. No unmatched
startup or post-recording take was assigned an invented AVC slot.

## Reproduce privately

Run on the original #101 capture directories with their sibling logs.
Use `--arm bound` for byte, `--arm combo` for word, and `--arm color`
for the unbound controls. The optional JSON reference must be the same
build and a different trace. Outputs include per-sample timestamps and
addresses; keep them local.

```sh
python3 scripts/check_nikon_bank_phase.py "$bound60" --arm bound > "$short"
python3 scripts/check_nikon_bank_phase.py "$bound300" --arm bound --reference "$short" > "$long"
python3 scripts/check_nikon_bank_phase.py "$color60" --arm color --reference "$short" > "$color"
python3 -m unittest discover -s tests -p test_nikon_bank_phase.py
```

**Next:** find the earliest difference in the original queue, descriptor
and IIP publication histories; an address census cannot show which owner
authorized a selection.

<details>
<summary>Evidence graph · Active recorder bank/row phase controls</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-active-bank-phase",
  "label":"Same-take IIP register and AVC bank phase comparisons",
  "anchor":"nikon-active-bank-phase",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_bank_phase.py","scripts/check_nikon_active.py","scripts/check_nikon_handoff.py","scripts/check_nikon_avc_inputs.py"],
  "conditions":"Read-only comparison of ten #101 modeled 60/300-sample bound byte, bound word and color-only captures. Compare the original W1 word to actual same-take MMIO states.",
  "limits":"Address comparisons and witnessed model transfers, not physical DMA or descriptor release. No model change or new guest boot.",
  "nodes":[
    {"id":"claim.nikon-active-bank-phase","label":"A fixed 24-position IIP-row/AVC-bank-slot phase determines original W1 match or miss in all observed cycles.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-active-bank-slip","label":"Every original W1 mismatch points to the fully programmed next bank at the same slot.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-active-bank-dma","label":"A late or failed W1 transfer alone causes the observed original address mismatches.","evidence":["emulated"],"hypothesis":"refuted"}
  ],
  "edges":[
    ["claim.nikon-active-bank-phase","depends_on","claim.nikon-handoff-lag"],
    ["claim.nikon-active-bank-slip","depends_on","claim.nikon-handoff-programmed"],
    ["claim.nikon-active-bank-dma","depends_on","claim.nikon-active-validator-order"]
  ]
}
```
</details>
