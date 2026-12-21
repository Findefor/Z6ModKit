# W1 Y/C return window in the Z6 II model

<a id="nikon-return-window"></a>

**C1.70 PASS; C1.62 PASS (decisive regression)** for the read, bank
notice, source-pool drain call and first observed overlapping W1 write.
**AVC return remains open on both.** Evidence: `static, emulated`.

## Method transfer and prediction

Source: JKWTCN/z7ii-extensions `main`, v0.39.3,
[`c2a4dd9cdf68d87ae8db3d231aa7b94e89b1fa9c`](https://github.com/JKWTCN/z7ii-extensions/commit/c2a4dd9cdf68d87ae8db3d231aa7b94e89b1fa9c).
[`og_record_release_input_group`](https://github.com/JKWTCN/z7ii-extensions/blob/c2a4dd9cdf68d87ae8db3d231aa7b94e89b1fa9c/extensions/plugins/movie_open_gate/open_gate_native_record.h#L285-L318)
captures Y/UV identity and counts the references per slot **before**
native completion can recycle the descriptor. Only the captured counts
are subsequently debited from pending; reaching zero allows a wake.
The [copy path](https://github.com/JKWTCN/z7ii-extensions/blob/c2a4dd9cdf68d87ae8db3d231aa7b94e89b1fa9c/extensions/plugins/movie_open_gate/open_gate_native_record.h#L515-L586)
separates secondary fallback from paired Raster work. The fallback
requires a usable time window and checks generation conflicts around
the plane copies; pending terminal bits do not certify a complete pair.
[`open_gate_raster_pair.h` 25–40](https://github.com/JKWTCN/z7ii-extensions/blob/c2a4dd9cdf68d87ae8db3d231aa7b94e89b1fa9c/extensions/plugins/movie_open_gate/open_gate_raster_pair.h#L25-L40)
collects pending events; the
[secondary and paired copy paths, 78–117](https://github.com/JKWTCN/z7ii-extensions/blob/c2a4dd9cdf68d87ae8db3d231aa7b94e89b1fa9c/extensions/plugins/movie_open_gate/open_gate_raster_pair.h#L78-L117)
make the source reads separate from the event. Transfer the observation
method only: retain Y/C and generation together, then record the actual
read, observed notification, explicit return and first overlapping
write separately. No Z7 II code, addresses, timing or lifetime claim
are transferred.

Use the Z6 II [W1 queue history](nikon-w1-next.md#nikon-w1-next) and
[bank receipt](nikon-owner.md#nikon-owner-lifetime) in one original
cold state-direct capture per build. If the bank notice marks a return,
there should be a same-generation owner mutation joined to it. A new
queue visit, a same-address descriptor, or a later write can happen
without that witness. To distinguish these, bind each publication to
its exact `+0x70` queue visit, and search all measured plane writes for
the first byte-interval intersection, including partial Y/C aliases.
At the first overlap, require exactly one channel-0 `RS take` at the
write time. Its row is `(local turn - 1) % 8`, including after the
turn counter restarts. Replay the row registers up to that take:
W1 must match the measured Y destination, while W8 must match the
take and the write's `BY mem` input base.

## Observed window

Times are virtual nanoseconds. `PX read` is stamped at the synchronous
model AVC tick; it does not timestamp an individual physical DMA beat.
`OW status` is the first **observed** bank status for that sequence,
not the time the model asserted its interrupt. `OW ack` is W1C at
`0x24070C30` after status at `0x24070C28` (MMIO). The receipt covers the
triple, not an individual descriptor. Modeled P_SKIP pictures do not
read fresh pixels ([control](avc-skip-model.md#skip-bench)).

| Observation | C1.70 · sample 46 | C1.62 · sample 16 |
| --- | --- | --- |
| W1 generation, turn | 48, T48 | 20, T20 |
| Descriptor; Y/C (RAM) | `C2D15CA0`; `8E9CC000/8EBCBE00` | `C2D0DA78`; `90D44800/90F44600` |
| Original successful W1 write | 27543964368 | 26542903536 |
| Last observed AVC Y/C read, slot 32 | 27817094984 | 26816075528 |
| Bank 1 status (sequence 48 / 18) | 27883844552 | 26882841600 |
| Bank 1 W1C | 27883844576 | 26882841624 |
| End of model AVC | 28304047384 | 28401639832 |
| Source-pool `+0x10` node → `free` helper entry | `C2CC6764`; 28547511728–28570269888 | `C2CC6B30`; 31430318720–31448176032 |
| Actual return of this AVC generation | Not observed | Not observed |
| Publication supplying first overlap | 32221992144; `C2D15318`, different descriptor | 28519528328; `C2D0DA78`, same descriptor, new queue visit |
| First observed overlapping W1 write | 32415396848; preview local T17/row 0 | 31915290752; preview local T7/row 6 |
| W8 register / take / bus input base | `ED0EAC00` | `EDB82C00` |
| Provenance of first overlap | develop 96, no matching same-develop store, no marker | develop 90, marker 87 but partial/different reader |

The first overlaps follow the AVC end fence; both Y and C digests
change. They are writes to the measured pair, not proof of fresh
sensor generations. On C1.70 a **different** object programs the same
Y/C memory. On C1.62 the original descriptor is re-staged and popped
from `+0x70` on a new visit before the observed source drain call;
the subsequent write uses that already-published row. Equality of
object addresses does not make these the same queue visit. In
particular, the source drain call cannot be the event authorizing the
already-observed re-publication on C1.62.

The drain call joins the last observed insertion of that source node
to the in-scope drop/pop and immediate helper entry on the same core
and matching stack. On C1.70 the node came from the pre-read
rotation; on C1.62 it came from the later post-AVC restaging.
The original Thumb call sites are `102CE104 / 102CDD50` (C1.70 / C1.62),
calling `1034C23E / 1034B31A`. These are runtime PCs; the EG load base
is `0x10020000`. PB logs the helper **entry** (R0 = descriptor), not
its selected range, terminal update or successful return. PB carries
no virtual time. The table gives adjacent TP log observations, not
exact times for the instruction. This is a source-list observation,
not a live AVC owner record; neither the helper nor the group W1C
witnesses the transfer of that ownership.

## Replay and controls

Use the original `next170`/`next162` captures from the W1 queue card
and the distinct same-build `reason`/`reason62` controls. No new boots
and no extra guest stops. QEMU base pin is `663416a2eebf9ea67c6e4fd3bfe5e05606525975`.
Same substitutions as the linked cards: model FE marker/develop,
IIP/AVC transfers, virtual XQD, and model timing. The original Thumb
queue and row path runs in that model. The replay verifies embedded
EG master bytes, unchanged private scene/factory/EXMCU files, final
ledgers/MOV and W1 plane dumps.
The validator pins the queue/reason QEMU ELF pair (5a752e40… /
4df1371e…) from the launcher envelopes. A matching trajectory on
the older 38c5419a… observer is not the specified control. The initial
flash/card are not reconstructed from the post-run images. The
separate reason capture is an unchanged-input/trajectory control, not
a source of missing event or pixel evidence.

| Build | Capture log SHA-256 | Reason log SHA-256 |
| --- | --- | --- |
| C1.70 | `f5f3215615f04c28d395a3dc114415af5c9ee82b03b9d8e12fa7c22754737f76` | `7a9c0905ccbb54d12830cf162dc429048e04a3e43ea0ffe2fe2b52a6b68be4b3` |
| C1.62 | `2b46467ec71538d04cab7f163dcb9bb3aeecca8349591ec828dc9d92240d048f` | `a5cccb967018c2ce0a1c7fd1f9fcd2a78b5fa9593c2192b0193c1afc91028eb0` |

```sh
"$py" scripts/check_nikon_return_window.py "$next170" "$reason170"
"$py" scripts/check_nikon_return_window.py "$next162" "$reason162"
"$py" -m unittest discover -s tests -p test_nikon_return_window.py
```

Both original replays and all 13 unit tests pass. Controls include
disjoint and partial overlaps, later reads, unchanged planes, false
bank and drain joins, wrong observer, and restart-local row selection.
The row check rejects missing, truncated or duplicate takes and
rejects W8 disagreements with either the programmed register or the
bus input base. Independent review moved the W8 program from
32221992656 to 32415396849 ns, one ns after the take, without moving
the log lines. File order alone had admitted that impossible history.
Require positive nondecreasing RS clocks as well as file order.

Two in-memory C1.70 trace mutations reproduced the #79 false
acceptances without mocking the publication resolver. Relabeling
the prior T48/row 7 take and its bus turn as T17 made the old check
resolve descriptor `C2D15CA0` for the impossible T17/row 7. Moving
the earlier T17/row 0 take from `26509507424` to the preview T17
write time left two takes for the same Y address, but each resolved
to a different descriptor in isolation (`C2D15CA0` vs `C2D15318`).
The old check accepted the first; the new check rejects both
mutations. These controls test analyzer acceptance, not guest
behavior.

**First missing transition:** from the observed bank receipt to an
explicit same-generation AVC owner return or a witnessed final-owner
mutation. A trace of that transition would need the accepted input
identity at the return boundary as well as an actual ownership state
change. This capture bounds the first *observed W1* overwrite; it is
not a census of all guest writes, display reads, or physical DMA.
Hardware remains NO-GO.

<details>
<summary>Evidence graph · W1 return window</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-return-window",
  "label":"Last observed W1-backed AVC read, bank notice and preview overwrite",
  "anchor":"nikon-return-window",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_return_window.py","scripts/check_nikon_w1_next.py","scripts/check_nikon_owner.py","scripts/check_nikon_fidelity.py"],
  "conditions":"Original cold state-direct W1 queue capture and unchanged same-build reason control. One selected IDR per build; all measured writes checked for first overlap. Positive ordered RS clock, unique channel-0 take at the write time, restart-local row and W1/W8 register-to-traffic agreement.",
  "limits":"Only model-instrumented reads and W1 writes. Group W1C and a source-pool helper entry do not establish an AVC owner mutation. The exact return remains open.",
  "nodes":[
    {"id":"claim.nikon-return-window-overwrite","label":"The observed old W1-backed AVC pair is read before bank W1C and first overwritten in later preview, through a fresh +0x70 visit on both builds.","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-return-window-drain-order","builds":["C1.62"],"label":"The observed source drain call authorized the old descriptor's next W1 publication. Instead that new publication preceded the drain call.","hypothesis":"refuted","evidence":["emulated"]}
  ],
  "edges":[["exp.nikon-return-window","depends_on","exp.nikon-w1-next"],
           ["claim.nikon-return-window-overwrite","depends_on","claim.nikon-owner-ack"],
           ["claim.nikon-return-window-drain-order","depends_on","claim.nikon-return-window-overwrite"],
           ["exp.nikon-return-window","depends_on","question.nikon-w1-avc-lease"]]
}
```
</details>
