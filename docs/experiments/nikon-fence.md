<a id="nikon-fence"></a>
# Which IIP notification releases the original W8 descriptor?

**Measurement PASS on C1.70 and C1.62. Continuous recording FAIL on
both.** Six new cold, offline FHD guests; stock masters, diagnostic
color hold and all-IDR encoder. No pre-roll source, parallel developer,
row snapshot, address intervention, artificial buffer retention or
host mux. The guest still admits Off and runs START/STOP, MOV and FAT.
Runtime PCs below are C1.70 / C1.62 at base `10020000`. The two
[ledger](nikon-ledger.md) and [FIFO](nikon-supply.md) checks apply to
the **same** observations, not to frames borrowed from another boot.

## Prediction and distinction

If unit 4 is the last ownership fence, moving its status to the opening
of the next command bank should move release with it. If it only sets
a refill flag, a worker can retire the frame without copying any W8.
The fourth enrollment would still be too late for relative row 0.
Test first from CMD preparation; repeat with the original startup
unchanged until AVC +440 enable. The latter distinguishes startup
changes from a change during coding. Neither chooses a desired row
address, elapsed delay, packet outcome or RAW index.

## What the original guest executes

1. The model's `expeed6_iip.c` live callback runs outputs and sets
   per-frame and group status. On the observed live IRQ, loads at
   `103BF56A / 103BE7CE` from `20100018/1C/20` yield **0, 71, 7BC**
   or **0, 71, 7FC** (hex). The three write-back instructions start at
   `103BF570 / 103BE7D4`; check registers before and after the stores.
   This is a W1C witness, not a second read of the cleared status.
   Keep the intervening one-shot IRQs with zero third word separate.
   Event `41051003` carries `7AB / 7AF` according to status, through
   the split at `103B754C / 103B67F0`. Bank 9 receives
   `42193081, 2B / 2F` at `10263D4C / 10263C10`. Compare the earlier
   [separate bank 8 control](avc-stop-pending.md#avc-w8-lane3).
2. Its per-frame bit sets up the worker: balance at event cell +8C
   becomes 1; SET `00800000`. Worker 4.2 compares 1 to 1, takes WAIT
   `80800000`, returns 1, clears `00800000` and decrements to zero.
   No threshold bypass in the checked interval. A successful wait
   need not have slept. Bit 2 of the listener flags instead **sets**
   cell +74 at `10263F80 / 10263E44`. At `1026A458 / 1026A31C` the
   worker tests that word. Zero skips the four-input request. Nonzero
   reaches the ordinary empty and count tests. Depth below four returns
   zero without reset. Success copies four actual descriptors, publishes
   and resets +74 at `1026A480 / 1026A344`. Thus a group report
   is neither a copy nor required on the particular tick of a copy.
3. Independently of refill, the observed graph records active lane
   completions **2 | 3,1 | 4,5,0** in three successive IIP periods.
   Bind the worker argument, frame, stack and graph, not just turn
   numbers. The lane store at `10245446 / 1024530A` writes 3. Lane 0
   scans **11** slots; this is not eleven observed worker runs.
   The terminal `43080001` at `103D32EE / 103D24BE` sees the member
   count reach zero. The `041B0040` callback removes owner **2**.
4. A separate task path at `1022D6E0 / 1022D610` removes a bit of
   frame+14C. Last bits observed include 2000, 1000 and 800 hex,
   not one mandatory producer. A zero result, matching list lookup
   and unlink lead to `041A0008` with the stack packet for this
   frame. That callback removes owner **1**. The common BIC and byte
   store at `10326BEA / 10326276` and +4 update frame+0C. Both
   **3→2→0** and **3→1→0** occur. Do not infer the final owner from
   callback return order: in the CMD-edge C1.70 guest, sample 60,
   CPU0 has already removed bit 1 but returns nonzero **after** CPU1
   has removed bit 2 and entered +94 release.
5. The zero-mask branch decrements the separate count under
   `[frame+144]+2F88` to zero, then calls common disposal at
   `10326BC4 / 10326250`. Both possible call sites and the destructor
   link join the original frame and +94 call. Check the two common-free
   entries and caller continuation separately. The frame still has a
   pending +90 membership in the early cases. This explains the
   observed release path, not allocator success, last use of all Y/C
   bytes, or which component differs from real hardware.

**Independent ROM control.** Run the original Thumb bank-9 listener
with zeroed private event state, initial +74 either 0 or 1, count zero.
Intercept only the SET call boundary (record group and mask, return 1).
No scheduler, IRQ injection or guest pixels in this isolated control.
For each build, all eight transitions match, including all SET arguments:

| Listener flags | +8C after | SET 00800000 | +74 after (initial 0 / 1) |
|---|---:|---|---|
| 2A | 0 | no | 0 / 1 |
| 2B | 1 | yes | 0 / 1 |
| 2E | 0 | no | 1 / 1 |
| 2F | 1 | yes | 1 / 1 |

2A and 2E are counterfactual inputs, not claimed live reports. This
separates the two branches without altering a guest decision.

## Timing intervention and negative recording result

On pinned qemu-expeed `663416a2eebf9ea67c6e4fd3bfe5e05606525975`,
change **only** when live channel 0 sets status bit 40h. Use bank
entry instead of bank end, with the original per-frame bits and clocks.
Start at CMD 800h (`edge`) or +440 enable (`run`), end at CMD 2000h.
The first difference from the instrumented control in the ordered
TP/RS/RP/OW/BY/VF/AC/PX/LE/RU/LS/FC projection is the ACK status
operand: turn 0, 7BC→7FC after 195,464 / 197,318 equal records; or
turn 15, 7FC→7BC after 200,289 / 202,146. The prefix alone is insufficient:
substituting the +440 arm for the control in the CMD contrast used
to pass on both builds. Pin the **entire reference** projection
(newline-separated records, no trailing newline) and guest MOV,
not the treatment result. Both substitutions now fail. The second contrast keeps
the same admission and initial AVC timing. Subsequent scheduling can
diverge. This is a test of a mechanism, not a calibrated device fix.

| Build and arm | Last mask 1 / 2 | Intact by row 0,1,2,3 | Distinct decoded | Current | + object, original W8 and intact copy | + newest RAW |
|---|---:|---:|---:|---:|---:|---:|
| C1.70 base | 46 / 14 | 0,7,15,15 | 58 | 13 | 11 | 11 |
| C1.70 edge | 40 / 20 | 0,15,15,15 | 60 | 11 | 10 | 10 |
| C1.70 run | 41 / 19 | 0,15,15,15 | 60 | 10 | 10 | 10 |
| C1.62 base | 47 / 13 | 0,15,15,15 | 59 | 10 | 10 | 0 |
| C1.62 edge | 44 / 16 | 0,15,15,15 | 58 | 10 | 10 | 0 |
| C1.62 run | 45 / 15 | 0,15,15,15 | 58 | 10 | 10 | 0 |

Every row here accounts for **60** AVC syncs, not necessarily
60 independent releases. C1.70 base selects 58 distinct W8 episodes,
the others 60. All six decode 60/60 and carry 96,096 stereo frames;
this is duration, **not** PCM freshness. All six have two intervening
IIP ticks between corresponding +A8 assignment and +94 release.
The observation window includes intervening unselected worker ticks:
turns 6–67 in C1.70 base, 6–72 otherwise, inclusive.

* **Row 0:** every caller continuation has depth three. A four-input
  builder cannot take that quartet yet. Moving this one IRQ edge
  cannot solve the lifetime mismatch in these recordings.
* **Row 1, C1.70 base:** first seven take depth four and publish before
  release. Sample 29 (IIP turn 34) tests depth **three**; the fourth
  arrives before the caller continuation but **after** the test. At
  turn 35 a new report and depth five give a successful refill and
  reset. On the next seven row-1 misses the flag itself is **zero**:
  no request despite four at the head by return. All eight copies
  occur one tick after release. Both edge arms restore all 15 depth-four
  attempts on this row. C1.62 already had 15 and retains them.
  This resolves the observed short trace, not all long-run misses.
* **Rows 2 and 3:** copies precede release in every arm. Equal IIP
  periods alone would not establish instruction order. The unlatched
  W1 path still does not select the current development at all 60 syncs;
  [CMD object order](nikon-model.md) is a different control.
  No 300-picture or 10-bit escalation under the failed 8-bit gate.

## Reproduce privately

Use the [ledger setup](nikon-ledger.md#controls-and-reproduction),
private Linux build and master for each build. Set `LAB_ACTIVE=color`,
use the 48 s `preroll_early` **key schedule only**, original record
observer and launcher, one fresh directory per guest. Inside the
isolated build with scripts mounted at /tools, use separate empty /out
mounts for `python3 /tools/build_nikon_fence.py` and
`python3 /tools/relink_nikon_fence.py` (add `--running` for +440).
Keep the same pinned /owner and /patch mounts for relinking. Use
`fence.so` as LAB_ROW_PLUGIN and the corresponding ELF as LAB_ROW_ELF.
Their hashes, independent of the launcher, are pinned in the scripts.
The observer attaches register reads only. The stock color-control ELF
with the added probe reproduces **97,056 / 97,864** ordered non-FC
projection records and byte-identical MOV versus the original ledger.

```sh
"$py" scripts/check_nikon_listener.py "$master" --build "$build"
# reference: #102 ledger for base; this build's instrumented base for edge/run
"$py" scripts/check_nikon_fence.py "$guest" --arm "$arm" --baseline "$reference" \
  --elf "$elf" --plugin "$plugin" --master "$master" --model "$qemu" --iip "$iip" --tape "$tape"
"$py" -m unittest discover -s tests -p test_nikon_fence.py
```

Hide one of 26 required events in memory per original control, from
ACK to destructor. All 52 changes rejected. A separate review
found that the first checker accepted **4→99** and **3→1** in the
depth register on both builds: the branch direction was unchanged.
Now require the exact pool and independent +90 depth immediately
before each comparison, including failed attempts. All four mutations
reject. A second review control moved the lane-0 store and scan
together to another CPU or stack or changed only the tail link, job
or frame. Require the four-byte unwind and nine-register pop at
`1024549E / 10245362` through BX, unchanged LR at terminal entry and
the same job and frame at notification. All ten formerly accepted
changes now reject. The six original reports are unchanged.

A new C1.70 +440
overlap comes from the same Thumb STRD pattern at `10308BB4` as
`10308AC2` on C1.62. Require the exact four-byte overlap and the
ledger's post-return order. As with the earlier site the observer
does **not** see the register operand; the value is from the pack.
No credit for surviving bytes. No change to a previous baseline.

Next: where does the guest establish the intended lifetime of a +90
member independently of +94? Trace creation, aliases, transfer or
cancellation of that obligation before relying on different IRQ
cadence. Separate descriptor storage from pixel-surface reuse.

<details>
<summary>Evidence graph · IIP reports and native frame retirement</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-fence",
  "label":"IIP listener, two native owner callbacks and grouped refill timing",
  "anchor":"nikon-fence",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_fence.py","scripts/check_nikon_listener.py","scripts/build_nikon_fence.py","scripts/relink_nikon_fence.py","scripts/check_nikon_ledger.py","scripts/check_nikon_supply.py"],
  "conditions":"Three unlatched diagnostic active color cold guests per build and isolated stock listener truth table.",
  "limits":"Not stock N-Log admission or physical EXPEED timing. Observed frame release is not a last pixel consumer or proof of heap reclamation.",
  "nodes":[
    {"id":"claim.nikon-fence-listener","label":"Bank 9 listener bit 0 can post the worker event without setting the refill flag; bit 2 can set the flag without posting.","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-fence-release","label":"The last of two native owner clears leads to +94 release after two IIP ticks even when no refill runs.","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-fence-edge","label":"Moving just channel 0 unit 4 to command bank entry restores all 60 intact W8 copies and fresh W1 reads.","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-fence-reference","label":"A matching prefix up to the CMD edge identifies the original timing reference.","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-fence-depth","label":"A matching pass or fail branch uniquely verifies the builder count.","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-fence-row-one","label":"In the unmodified timing C1.70 short guest, one row-one request sees depth three and seven more miss the flag; neither changed timing arm has those misses.","builds":["C1.70"],"hypothesis":"supported","evidence":["emulated"]},
    {"id":"question.nikon-fence-obligation","label":"Does native +90 insertion carry a separate ownership obligation through the first use of its descriptor?","hypothesis":"open","evidence":["unverified"]}
  ],
  "edges":[
    ["claim.nikon-fence-listener","depends_on","claim.avc-w8-lane3-report"],
    ["claim.nikon-fence-release","depends_on","claim.nikon-ledger-context"],
    ["claim.nikon-fence-release","depends_on","claim.nikon-fence-listener"],
    ["claim.nikon-fence-release","supports","question.nikon-ledger-fence"],
    ["claim.nikon-fence-edge","depends_on","claim.nikon-supply-zero"],
    ["claim.nikon-fence-edge","depends_on","claim.nikon-fence-release"],
    ["claim.nikon-fence-reference","depends_on","claim.nikon-fence-listener"],
    ["claim.nikon-fence-depth","depends_on","claim.nikon-supply-zero"],
    ["claim.nikon-fence-row-one","depends_on","claim.nikon-supply-no-attempt"],
    ["claim.nikon-fence-row-one","depends_on","claim.nikon-fence-listener"],
    ["claim.nikon-fence-release","supports","question.nikon-fence-obligation"]
  ]
}
```
</details>
