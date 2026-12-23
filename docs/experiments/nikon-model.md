<a id="nikon-model"></a>
# What if IIP holds four commands rather than rereading the ring?

**Measurement PASS, continuous 8-bit result FAIL on each build.**
This is a falsifiable alternative for a **model**, not an assertion
about EXPEED. Keep #101 color and bound as separate controls. Run each
new guest with unchanged firmware, synthetic scene, FE55 color hold,
ordinary Off admission, guest queue order, guest MOV/FAT and the same
software all-IDR encoder. No W8 substitution, W1 redirect, encoder
address override, picture queue, new thread, playback or copying pixels.
The relinker removes the intervention paths. Only command words
already present on entry to a four-row channel-0 group are latched.
The original MMIO table continues to receive guest publications.

## Predictions, in order

1. A four-command snapshot should remove [late publications on the
   last row](nikon-ledger.md). If this alone restores a continuous
   current stream, every scheduled W1 should name the programmed input.
   The competing **linear vs grouped** prediction is 20 matches now,
   plus 38 at lag three when comparing only within the 60 samples.
2. The all-windows arm first differs from the original in the TP,
   RP, RS, AC job projection at **22,272,274,672 ns** on both builds:
   turn 8, W1 unchanged, W3/W4/W8 changed. Test W1 alone. Its first
   difference is instead at **32,115,301,856 ns** on both builds
   (8E692800 versus 88F4B000). Both are before the recording window.
3. On C1.62 **both always-on variants fail the guest gate**. There
   are zero enqueues between START and STOP and 39 afterward, 30
   actual loads and 30 coded pictures in each closed FAT MOV. Host
   paused/exit 0 is separate. The verifier's combined flow error is
   `incomplete file close`; the failed predicate is the missing
   pre-STOP enqueue, not a missing close event. Do not truncate the
   target or admit either movie. The first AC row is at 41,890,335,664
   rather than 39,889,506,544 ns. W1 alone did not rescue startup.
   This does not isolate a particular earlier bad command.
4. Predict that protecting pre-recording operation restores the original
   guest ordering. Test a **single boolean** from AVC +440 enable to
   CMD 0x2000, first W1 only, then all windows to avoid mixing commands
   from different publication episodes. Hold no slot, count or input
   address from AVC. The latter arm uses the read-only ledger on the
   same boot. Both scope reductions restore the 60-picture envelope.
5. The first W1-only gated run missed submission 1: the corresponding
   IIP turn 12 precedes +440. On C1.70 it used 8F378800 at
   40,223,167,376 ns, not the queued 8D9AC800. Both grouped ledgers
   likewise miss exactly that first submission. Predict that opening
   the same group latch at the earlier observed **CMD 0x800** will
   cover initial setup too. This is a deliberately modeled run line,
   not evidence of such a wire on hardware. No gate depends on the
   frame index, future command, build or address.

## Two different comparisons

**At sync** compare the last IIP turn before the actual read. **By
submission** independently test a different prediction: the chronological
sequence begins two turns before the first sync's turn, since the first
programmed triple is 3,1,2. Check each original ordinal against that
earlier turn, even for the first two. No future turn is legal. The
host does not permute the movie. Address only tests the Y command.
Read additionally requires that the last actual writer of the programmed
pair be that very turn (both planes, full digest). Store also requires
post-START data from a same-development W8. Older pixels can pass this
last test and are **not current**.

| Arm | Build | Submission Y / read / store | Current / older / foreign / pre-START / unbound | Distinct coded | Newest and current |
|---|---|---:|---:|---:|---:|
| Always all | C1.70 | 60 / 58 / 47 | 15 / 33 / 11 / 1 / 0 | 59 | 15 |
| Always W1 | C1.70 | 60 / 58 / 48 | 16 / 33 / 10 / 1 / 0 | 59 | 16 |
| +440 W1 | C1.70 | 59 / 55 / 41 | 15 / 29 / 14 / 2 / 0 | 58 | 15 |
| +440 W1 | C1.62 | 59 / 57 / 45 | 15 / 32 / 12 / 1 / 0 | 59 | 0 |
| +440 all | C1.70 | 59 / 52 / 40 | 15 / 30 / 12 / 3 / 0 | 56 | 15 |
| +440 all | C1.62 | 59 / 57 / 45 | 15 / 32 / 12 / 1 / 0 | 59 | 0 |
| CMD all | C1.70 | **60 / 55 / 48** | 16 / 33 / 7 / 4 / 0 | 59 | 16 |
| CMD all | C1.62 | **60 / 58 / 46** | 15 / 32 / 12 / 1 / 0 | 59 | 0 |

All eight full-length arms have 20/60 same-turn Y hits and 38/57
lag-three hits. No shift is applied. These numbers alone would hide
the startup miss. At +440 with the entire command, the last published
Y differs from the held one 5 / 15 times; with CMD it differs 15 / 15.
W8 does not change numerically between entry and take in those windows.
Equal W8 values alone do not prove equal publication episodes.

### From the original packet back to its actual object

The +440 grouped ledger has 59/60 chronological W1 **object** matches
on each build. Under CMD this becomes **60/60** on both. All 60
same-turn selections in the CMD arm are linear (submission s+2, not
s+10). At sync, only 20/60 are the target object. Ledger and queue
checks use the same execution. This is a result about an alternative
command model, not an untouched run or a hardware ownership proof.

Submission 1 is coded second, not first. Its turn 12 W1 uses the
initial publication (MMIO R6/R7/R8 = 1000/1/9) at **39,798,539,920 /
39,798,509,088 ns**. The first observer filtered this site out.
Reobserve it rather than treating an equal Y as a match. Its pointer
table receives the just-acquired W1 while the +50 node is enrolled,
before +50 removal, instead of requiring a +70 consumption. The
initial W8 +90 removal also precedes +50. Check the original two
+2C stores, copies, packing and final CPU shadow stamps before MMIO;
both objects then reach the same frame through +50. The W1 / W8
objects are C2D126E0 / C2D145C8 on C1.70 and C2D170B0 / C2D105A8
on C1.62. Runtime addresses, master base 10020000. Remove the initial
table store, assignment, source pop, copy, MMIO witness or shadow stamp
in memory: all six fail per build. The additional observer preserves
the original CMD control's initial hashes, **19,316 / 19,517** ordered
TP/RS/RP/OW/BY/VF/AC/PX events and the entire MOV on each build.

Under CMD every one of the 15 relative-row-zero sources per build is
released before its +90 pop. No other relative row is. From +A8 to
release there are two IIP ticks but to the first pop there are three.
Of those 15, **12 / 15** point outside both stores in the at-sync
window (turns 14–73), versus **12 / 14** in submission order (turns
12–71). C1.62 turn 13 retained its initial word after release; turn 73
had an allocator word. Only the latter is in the at-sync window.
In the chronological join, seven / twelve alternate shapes are read;
three / two allocator words prevent the intended DMA, as do two
additional C1.70 zero words (samples 11 and 35 at 103086A2 and
10309136). Those two and a separate C1.62 +440 overlap at 10308AC2
(one word of a double store) have final PC/address/width stamps, not
live operands. Even a resident older picture can mask an absent write.

Only **45/60 per build** have the predicted target object, a W8 copy
before release and the matching post-START write actually read. Of
those **30 are older and 15 current**. Of the 15 current, **15 / 0**
are also newest RAW at sync. This separates the acquisition problem
from the inevitable loss of zero-lag matches when a chronological
producer is compared with grouped coded order. Do not repair either
by borrowing the next bank or by calling older pictures current.

## Reproduce privately

Use the [active controls](nikon-active.md#reproduce-privately) and
scripts/relink_nikon_model.py. Build with LAB_ACTIVE unset, w1,
running, group, prepare respectively; the five SHA-256 pins in the
relinker each matched two builds. For **execution** use LAB_ACTIVE=color
in all cases, preroll_early (key schedule only), end at 48. In the last
two cases use [the ledger launcher](nikon-ledger.md) and its pinned
plugin with the corresponding new ELF, not the color ELF. For prepare
only, add -DLEDGER_BOOT to the plugin compile command for the extra
initial publication stamps; SHA-256
`e3ac9fb1999cc9c1517cb802f518a38f1fa13d9de15059f10dd17c7d3c683538`. Supply the
same files to the checker, not just a launcher fingerprint.

```sh
# One of: no extra option, --w1, --running, --group ELF PLUGIN, --prepare ELF PLUGIN
"$py" scripts/check_nikon_model.py "$guest" --model "$qemu" --iip "$iip" \
  --tape "$tape" --prepare "$elf" "$plugin"
"$py" -m unittest discover -s tests -p test_nikon_model.py
```

All counts refer to coded pictures before the existing one-picture
edit. Tests distinguish a later MMIO write, the group boundary, the
two gates, a stopped latch, a future assignment and a valid Y with
no corresponding post-START write. The ordinary verifier still
requires live register values, and the negative C1.62 guests still
fail. No 300-picture latch or 10-bit promotion after failure at 60.
Next: what lets the +94 lease expire while +90 is still pending, and
how should acquisition time be distinguished from coded order without
inventing a presentation order for the all-IDR diagnostic?

<details>
<summary>Evidence graph · Command lifetime versus chronological submission and sync</summary>

<!-- research-graph -->
```json
{
  "id": "exp.nikon-model",
  "label": "Command lifetime versus chronological submission and sync",
  "anchor": "nikon-model",
  "runs": {"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts": ["scripts/check_nikon_model.py","scripts/relink_nikon_model.py","scripts/check_nikon_ledger.py","scripts/check_nikon_active.py","scripts/check_nikon_avc_inputs.py","scripts/run_nikon_active.py"],
  "conditions": "Five four-command snapshot scopes per build; same guest controls, original AVC pairs and no address selection.",
  "limits": "Negative stream test. Two C1.62 always-on controls miss the pre-STOP enqueue. No physical latch or native coding claim.",
  "nodes": [
    {"id":"claim.nikon-model-latch","label":"Four-row retention restores matching current inputs at every programmed read.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-model-coded","label":"With the preparation-gated command group, original chronological W1 assignments agree with the reordering of the submitted triples.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"question.nikon-model-epoch","label":"Can the actual W8 lease survive until all four commands have been consumed?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["claim.nikon-model-latch","depends_on","claim.nikon-ledger-orders"],
    ["claim.nikon-model-coded","depends_on","claim.nikon-ledger-orders"],
    ["question.nikon-model-epoch","depends_on","claim.nikon-ledger-release"],
    ["question.nikon-model-epoch","depends_on","claim.nikon-model-coded"]
  ]
}
```
</details>
