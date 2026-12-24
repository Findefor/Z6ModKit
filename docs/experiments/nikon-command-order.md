<a id="nikon-command-order"></a>
# CMD latch: submission, source ownership, coded and decoded order

**C1.70 measurement PASS, C1.62 verification PASS; continuous recording
FAIL on both.** Offline readback of the [CMD and +440 arms](nikon-model.md)
from #102. No new guest, output address changes, remux, or camera access.

## Prediction and controls

Freeze one-based coded positions before reading the C1.62 verification.
For each successive triple, AVC asks for chronological submissions
**3,1,2** relative to the group; the current IIP uses **3,4,5** over that
first triple, then advances linearly. The lag in IIP turns must therefore
be **0,3,3** at every position, not merely have the right total. Predict
that only the row-zero copies miss the W8 lease: coded positions
**3,4,11** in every twelve pictures. The resulting 15 current and 30 older
images must also pass the actual W1 and RAW-provenance checks. Neither
numeric equality of Y/C nor a full decode predicts ownership.

The earlier W1 turns are taken from the same boot's initial command
publication and ledger, not inferred from equal addresses. At-sync IIP
covers turns 14–73 and submissions 3–62; the AVC queue targets turns
12–71 in 3,1,2 order. The first target packet is coded **second**, not
first. In the **+440 negative control**, the first packet still asks
for submission 1 while the selected turn-12 object belongs to submission
9, on both builds; the remaining 59 target objects match. This counterexample
has a closed MOV and must not pass as CMD. In the **observer control**,
CMD with and without the initial publication probes has identical initial
hashes, **19,316 / 19,517** ordered TP/RS/RP/OW/BY/VF/AC/PX records
and byte-identical MOV. Control traces are compared, never used to fill
a missing event in the CMD arm.

## W8 and W1 are different lifetimes

| 60 coded pictures | C1.70 | C1.62 |
|---|---:|---:|
| Predicted W1 object and pool episode in submission order | 60 | 60 |
| Current IIP turn / three turns old (objects) | 20 / 40 | 20 / 40 |
| Actual W1 write of the expected generation read by AVC | 55 | 58 |
| Above plus same-development post-START W8 and copy before release | 45 | 45 |
| Current / three-turns-old within that stricter intersection | 15 / 30 | 15 / 30 |
| Above plus newest RAW at the actual sync | 15 | 0 |
| W8 caller return before `+90` pop / before AVC sync | 15 / 60 | 15 / 60 |
| Early copies with a different W8 `+2C` word | 14 | 14 |

Old alignment remains **20 now and 38 lag-three address hits** when
comparing only the 60-position at-sync window; its first two predecessor
positions are absent. The 40 here are object episodes and include both
initial turns. All fields of the older checker are retained in `legacy`
(CMD) and `legacy_late` (+440); they compare identically with the archived
reports. In particular old address/read/post-START-store totals remain
**60/55/48** and **60/58/46**, not the stricter 45. `RAW at sync` follows raw
versus sync event order; W1 job number is a separate observation.

The first failed transition at the 15 positions is **copy while the
original W8 episode is owned**. `frame+94` release call and common free
entry are distinct from the caller continuation (the instruction after
the call, about to clear the field). The runtime triples are
`10266EDC → 1034C23E → 10266EE0` (C1.70) and
`10266DA0 → 1034B31A → 10266DA4` (C1.62), master base `0x10020000`.
Same CPU, matching Thumb return link and restored caller stack tie the
entry to that continuation, before the retained `+90` node is popped.
`r0=0` at that checkpoint is not a typed free-success return. No new
pool take of that W8 object was observed before any of the selected
pops. On the other 45, the copy precedes even the release call. W8 has
already returned by **all** AVC reads, including the 45: the consumer
there reads W1, not W8. A retained `+90` node is not a live ownership lease.

Counterexamples to stronger interpretations:

- C1.70 coded **28**, C1.62 coded **3**: original W8 word and fully
  verified RAW bytes survive a returned free; neither proves ownership.
- C1.70 **39,47**: the changed word still selects the other modeled
  same-development store. Its pixels do not restore the lease.
- W1 does not perform the expected write at C1.70 **11,16,35,51,59**
  or C1.62 **35,47**. The unchanged programmed AVC pair reads a prior
  resident writer. The other early rows include **7 / 12** successful
  writes *from foreign W8*; their W1 writer generation is not proof
  of the RAW generation in those images.

## Original MOV clocks and decoded pixels

Both movies have 60 diagnostic all-IDR pictures; SPS `pic_order_cnt_type=2`
and `frame_num=0`, so POC is **0 in each of 60 independent reset epochs**.
The diagnostic codec is not the native predictive encoder. The video DTS
is `1001 × coded_index` (zero-based, timescale 30000); MOV `stss` marks
1/16/31/46 even though every actual VCL is an IDR. CTTS contains 20
`(count=0, offset=3003), (count=1, offset=0)` pairs. Only the first
20 samples have a stored offset (zero); strict PTS for the remaining
40 is unknown, not zero. ffprobe extends the incomplete table with
zero offsets, sees PTS=DTS, and the original edit hides sample 1 and
subtracts 1001 ticks. No reordering by CTTS is demonstrated here.

ffprobe ties each decoded frame to a video packet position and timestamp;
ffmpeg's NV12 decode independently equals the actual Y/C-read SHA-256
for **60 / 60** images per build without edits and **59 / 59** with edits.
Each decoded image's eight luma taps are checked independently; a marker
is not promoted to RAW identity by appearance alone. The following
counts use adjacent image edges only; unknown endpoints are not bridged.

| Decoded order | C1.70 | C1.62 |
|---|---:|---:|
| Distinct pictures over all 60 | 59 (coded 7 = 59) | 59 (coded 8 = 47) |
| RAW verified with full model replay; coded / shown | 49 / 48 | 47 / 46 |
| Backward RAW edges, verified images; coded / shown | 13 / 12 | 11 / 10 |
| Backward RAW edges with intact W8 through copy; coded / shown | 10 / 9 | 10 / 9 |
| Forward / repeated / unknown edges on that intact mask, coded | 24 / 0 / 25 | 24 / 0 / 25 |

For example, the first two decoded generations are `146,144` (C1.70)
and `151,149` (C1.62), despite increasing demux PTS. Dropping picture 1
removes that edge, not the other reversals. These are decoded picture
observations, not claims about a physical display or a corrected stream.

## Decoded timestamp recheck after #104

The old frame check ignored a conflicting pkt_pts whenever pts matched
the demux timestamp. Require at least one field and compare every
reported integer timestamp. Either spelling alone and equal pairs pass.
On each saved timing table, injecting pkt_pts one tick above matching
pts rejects all 60 unedited and 59 edited samples at the timestamp
check. Both full reports match #104. This tests the host decoder
interface, not CTTS completeness or a new clock model.

## Reproduce privately

Source: the original `boot{170,162}`, `prepare{170,162}` and
`group{170,162}` captures, their prerecorded logs, initial/final ledger,
register and FAT/MOV witnesses, from the prior phase. The tool pins all
three log hashes (which bind the fixture and final hashes), both final
FAT images passed to the legacy verifier, full initial flash, embedded
EG master, and surviving initial MCU/scene/defaults bytes. The initial
card is recorded in the fixture; only the final card is available for
byte verification. The old checker pins the replay tape, C model inputs,
CMD/group ELFs and observers and checks the calibration and observed
register bytes. Distinct build masters and runtime addresses are bound
in the graph; no firmware is included. The parent revision was
`af00189e541cdd5e6491278cc860b2123a074aee`, Python 3.9.6, Apple
clang 21.0.0 arm64, ffmpeg 6.0 and ffprobe 4.4-tessus.

```sh
# R: private previous-phase root; L: original live replay inputs;
# Q: pinned QEMU source root; output: a new private report path.
# Run C1.70 first; then use build=C1.62 and lane=162 for verification.
build=C1.70
lane=170
python3 scripts/check_nikon_command_order.py "$build" "$R/data/boot$lane" \
  --control "$R/data/prepare$lane" --late-control "$R/data/group$lane" \
  --elf "$R/elf-bp1/qemu-system-arm" --plugin "$R/elf-bp1/ledger.so" \
  --late-elf "$R/elf-grp1/qemu-system-arm" --late-plugin "$R/elf-grp1/ledger.so" \
  --model "$Q/qemu" --iip "$L/model" --tape "$L/data/barrier300-$lane/live-route.bin" \
  --output "$output"
python3 -m unittest discover -s tests -p test_nikon_command_order.py
```

Negative controls include a shifted release mask with the same totals,
a wrong target ordinal, same object with the wrong read generation,
mislabeling the +440 startup as CMD, and mismatched decoded bytes/marker.
The per-position hypothesis is supported **only for these two CMD runs**.
Continuous 8-bit recording with unmodified addresses remains refuted
for the tested mechanism; native recording, 10-bit and hardware remain
unverified. Next: find and validate a release fence through the last
required W8 copy without breaking admissions. Retest source acquisition,
coded order and the actual presentation clock separately rather than
inferring any of them from that fence.

<!-- research-graph -->
```json
{
  "id": "exp.nikon-command-order",
  "label": "CMD latch: submission order, W8 copy lifetime and decoded generation",
  "anchor": "nikon-command-order",
  "runs": {"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts": ["scripts/check_nikon_command_order.py","scripts/check_nikon_model.py","scripts/check_nikon_ledger.py","scripts/check_nikon_native_avc.py","scripts/check_nikon_mov_presentation.py"],
  "conditions": "Sealed CMD and +440 captures, C1.70 first; original pairs, synthetic scene, FE55 retention and diagnostic all-IDR AVC; no new guest.",
  "limits": "Model only. Continuous recording FAIL on both. Strict CTTS incomplete, no real display or native encoder order claim.",
  "nodes": [
    {"id":"claim.nikon-command-order-pts-alias","label":"The revised decoded timestamp check accepts conflicting pts and pkt_pts.","evidence":["static"],"hypothesis":"refuted"},
    {"id":"claim.nikon-command-order-position","label":"Every CMD queue triple follows 3,1,2 relative to chronological IIP, for positional lags 0,3,3 and 20 current plus 40 older object episodes.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-command-order-copy","label":"The observed W8 free has returned before the +90 pop only at coded positions 3,4,11 per twelve; all other 45 expected generations are read from W1 with an intact through-copy W8 lease.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-command-order-decoded","label":"The 60 diagnostic images are in nondecreasing measured RAW order when restricted to adjacent images with intact through-copy W8 proof.","evidence":["emulated"],"hypothesis":"refuted"}
  ],
  "edges": [
    ["claim.nikon-command-order-decoded","depends_on","claim.nikon-command-order-pts-alias"],
    ["claim.nikon-command-order-position","depends_on","claim.nikon-model-coded"],
    ["claim.nikon-command-order-copy","depends_on","claim.nikon-ledger-release"],
    ["claim.nikon-command-order-decoded","depends_on","claim.nikon-native-avc-payload"],
    ["claim.nikon-command-order-decoded","depends_on","claim.nikon-native-avc-ctts"]
  ]
}
```
