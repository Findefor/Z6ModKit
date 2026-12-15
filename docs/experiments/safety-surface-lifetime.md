# Surface lifetime: W3 completion precedes a separate W6 overwrite

15 December 2026 · Stage 5 · Nikon Z6 II · L0–L1 only.
[Decision](../safety/STATUS.md) · [Stage 4 ring](safety-ring.md#ring-overlay) ·
[Per-build reference](safety-surface-lifetime.json).

<a id="surface-sink-isolation"></a>
## Question and predictions

Does the Stage 4 W3 mismatch come from wrong W8 generation, a broken W3
copy, a standalone W6 commit to the same storage, or an artifact of
replaying the transactions? If it is a separate writer, both live guests
should issue the same ordered addresses and payload bytes. W3 should be
exact after its final row in both, then diverge on the first overlapping
W6 write only when their backing is shared. A disjoint sink must not cure a
wrong W3 source or change the IRQ/owner and write-count evidence.

Separately, can the closed node 5.2 gate show the interval during which
a modeled frame could be consumed intact? It can bound the observation,
but it is **not** a pixel read. A correct slate at that gate is not an
intact Y/C pair, and a final write is not a last-reader fence.

## Inputs and method

Base commit `182d66f`; replay code and observations are pinned by the
commit containing this card. [Extracted master and model
provenance](mipu-avc-frame-identity.md#inputs-and-method) ·
[Local prerequisites](../../README.md#replay-the-movie-path).
Both branches execute original Thumb code, EG mastered at runtime
`0x10020000`. Code PCs are runtime addresses; subtract the load base
only for module file offsets. macOS arm64, Python 3.9.6, Unicorn 2.1.4,
NumPy 2.0.2 and Capstone 5.0.9. The pinned QEMU code and temporary model
adaptations are the same as in the [Stage 4 branch](safety-ring.md#boundaries):
`663416a2eebf9ea67c6e4fd3bfe5e05606525975`.

| Build / extracted master SHA-256 | Executed independently | Result |
| --- | --- | --- |
| C1.70 `eg1850_mas_01700` `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` | `early`, shared and separate output sinks | PASS; primary |
| C1.62 `eg1850_mas_0162a` `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` | Same decisive pair only | PASS; identical W3/W6 and gate data, distinct gate PC |

Both execute the accepted F12 expiry/F13 late-report prefix, mode 6,
profile 4. F(n+5) prepared before Fn from F14 on; fresh distinct W8
crops at T3–12 as in `early`. T is an LV callback, not a sensor
clock or frame number. This bounded guest stops before T13 rendering.
The two W8 pairs, the recorded transitions, and the exposed channel row
addresses stay fixed between sink assignments. No guest descriptor, MMIO
write, model code, renderer policy, event flag or slot-owner logic is
edited. In particular resource 2C keeps the supplied `CE000000` address.

* **Shared:** the live bridge commits every W3/W4/W5/W6 byte to the guest
  memory behind the reported address. The ten turn records exactly match
  the first ten rows of the earlier `early` reference on each master.
* **Separate:** only the bridge's **W6 commit destination** changes. The
  model and guest still issue all the original W6 transactions, but the
  bridge commits each to a separate private host plane sink. Read the
  complete sinks back against the ordered W6 payloads on every turn.
  The sink is new per turn because this pair fully rewrites its W6 planes and
  does not read them. It is not a substituted firmware memory relocation,
  a claim about a different real guest allocation or a recommendation to
  alter camera memory.
* Match all 5,280 output writes per turn against their window row
  addresses and lengths, in order (1,620 W3; 1,620 W4; 1,020 W5;
  1,020 W6). Verify a SHA-256 over channel, destination, length and
  entire payload for every ordered write list, and over the full W8
  crop in both planes. Read actual W3 planes around conflicting
  commits and at the gate. Cross-check against a second, offline
  chronological replay that clips each write to the active plane.
  Intermediate samples are taken synchronously from the bus callback,
  not by moving a scheduled guest reader.

```sh
"$py" scripts/check_safety_surface_lifetime.py C1.70 "$master170" --check-trace
"$py" scripts/check_safety_surface_lifetime.py C1.62 "$master162" --check-trace
"$py" -m unittest discover -s tests -p test_safety_surface_lifetime.py
```

[Runner](../../scripts/check_safety_surface_lifetime.py) ·
[Tests](../../tests/test_safety_surface_lifetime.py). CLI checks the
master before running either guest. Public tests only validate the
reference and synthetic negative controls; no private bytes are
required. `--trace` emits measured hashes and summaries, not images
or write payloads.

<a id="surface-write-order"></a>
## Expected and observed

`emulated` · **PASS** for sink attribution; **FAIL** if a completed W3
copy or a readable slate is treated as proof of intact content at the
later gate on the shared layout.

Numbers prefixed by # are **one-based output-write indices within a
turn**. Inputs and unrelated transactions also occur, so differences
between indices are not periods or DMA timing. Plane offsets are
relative to active plane byte 0; intervals are half-open. W3 commits
both expected planes in writes #1021–2640 on the selected fresh row.
In each target, bytes are exact at that last W3 write.

| Turn / target | Shared backing: first through last overlapping W6 write | Effect |
| --- | --- | --- |
| T9/F20 `CF9CC000` | None | Uncontaminated control. Exact at W3 completion and at F20 gate in both guests. |
| T10/F21 `CFD05800` Y | #4261–5280; 1,020 writes from offset 838,144 through 1,976,832 (not necessarily contiguous) | Exact at #4260; 1,012 Y bytes differ after #4261, 1,031,941 at turn end. Slate 10 still decodes. |
| T11/F21 `CFD05800` C | #4261–4940; 680 writes from offset 323,072 through 1,019,392 | An additional 1,021 C bytes differ after #4261, 690,549 after #4940. |
| T11/F22 `D003F000` Y | #5108–5280; 173 writes from offset 0 through 177,152 | Exact at #5107; #5108 changes 1,020 Y bytes and makes slate 11 unreadable. 176,007 Y bytes differ by turn end. |
| T12/F22 `D003F000` Y | #4261–5280; 1,020 writes from offset 620,032 through 1,758,720 | 1,214,060 Y bytes differ by turn end. This is cumulative, not the contribution of the T12 writes alone. |

W6 and W3 write through the same modeled bus but are distinguishable by
the published window geometry and exact row address/length. The two
W3 payloads remain exact at every measured post-copy cut and later gate
with the separate sink. The ordered journal digest, selected windows,
IRQ results, balances and owner masks agree with the shared run.

The active W3 Y layout is `1920 × 1080` and active C `1920 × 540`
bytes; C starts at Y+`1FFE00`. The W6 writes can touch one plane
without touching the other, so separate Y/C comparisons are needed.
In the shared guest the F21 gate sees the expected slate 10 despite
1,031,941 Y and 690,549 C differing bytes. Even without a new W3 write
to F21 during T11, its C plane changes. Node 5.2 takes the zero arm at
`1026B1F2` (C1.70) or `1026B0B6` (C1.62). The three gate
observations are byte reads by the host. There are zero guest CPU
pixel accesses in the first fourteen fixture W3 slots from after T3
through the stop before T13 rendering, zero encoder inputs, and no
saved movie. The watch does not cover every byte of camera RAM.

**Negative controls.** Force a small foreign write across the tail
of Y and the head of C. Reversing producer and foreign commit order
must change the outcome even with unchanged payloads and addresses.
A C-only mutation must pass the luma slate while failing full image
identity. Changing the timestamp-independent write order, removing a
plane overlap, attributing it to W4, changing the sink's input digest,
or claiming a private gate sample is an observed CPU read must fail
the corresponding tests.

**Review counterexample.** The first public validator (`6f31928`)
accepted a false intermediate slate 11 at T11 #5108, although a full
guest replay rejected the altered record. Validate every measured slate
in both arms, including #5107, #5108 and the following turn. Ten negative
mutations across two builds are now rejected. No reference was changed.

<a id="surface-lifetime-limits"></a>
## Limits and next step

The new causal result applies to **RAM commitment in this supplied
layout and schedule only**. A correct early W3 snapshot and a bad later
snapshot bound a hypothetical read interval but do not place a
real consumer within it. The bridge sink arms are not a physical
memory layout test. We did not reproduce Draft #33’s separate encoder
read or alter the #34–35 upper/medium path. We did not explore more
reuses: Stage 4's frozen-cache and owner observations remain bounded
to those separate runs.

**Next, C1.70:** independently establish the effective W6 and W3
allocation spans without synthetic adjacency, then instrument a real
modeled consumer's first and last accesses in the same run as the
producers. Require both planes exact through the last access before
declaring an ownership fence. No physical guard, reset or recovery was
shown. **Hardware NO-GO unchanged.**

<details>
<summary>Evidence graph</summary>

<!-- research-graph -->
```json
{
  "id": "exp.safety-surface-lifetime",
  "label": "Safety: paired W6 sink and ordered W3 integrity boundary",
  "anchor": "surface-sink-isolation",
  "runs": {"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts": ["scripts/check_safety_surface_lifetime.py","scripts/check_safety_ring.py","scripts/safety_ring.py","scripts/safety_frame_chain.py","scripts/check_safety_frame_chain.py","scripts/check_safety_late_event.py","scripts/avc_w8_lane.py","scripts/avc_w8_mipu.py","scripts/movie_iip_model.py","scripts/check_w8_admission.py"],
  "conditions": "Unchanged early T3–12 schedule. Shared guest RAM versus a bridge-private W6 sink. Capture 5280 actual output writes per turn, live cuts, replayed cuts and host Y/C at the closed gate.",
  "limits": "Only commitment backing changes. No real allocation relocation, reader transfer, final owner, sustained safety or camera experiment.",
  "nodes": [
    {"id":"condition.safety-surface-private-sink","label":"The private W6 sink is a bridge intervention with unchanged guest addresses and no W6 reader. Both builds stop before T13 rendering.","anchor":"surface-lifetime-limits"},
    {"id":"claim.safety-surface-w6-commit","label":"Keeping W6 commits in a separate sink preserves both W3 planes through F21/F22 gate while the full ordered model write payloads and report/owner evidence match the shared baseline.","anchor":"surface-write-order","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.safety-surface-slate-fence","label":"W3 write completion or a readable slate proves the later gate's full payload. At T10 W3 completes on write 2640, W6 starts changing F21 Y at 4261 and T11 changes C without a new F21 W3 copy.","anchor":"surface-write-order","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.safety-surface-reader","label":"With independently bounded allocations, does an actual modeled consumer finish reading both current planes before overlap or reuse?","anchor":"surface-lifetime-limits","evidence":["unverified"],"hypothesis":"open","builds":["C1.70"]}
  ],
  "edges": [
    ["exp.safety-surface-lifetime","depends_on","exp.safety-ring"],
    ["claim.safety-surface-w6-commit","depends_on","claim.safety-ring-overlay"],
    ["claim.safety-surface-w6-commit","limited_by","condition.safety-surface-private-sink"],
    ["claim.safety-surface-slate-fence","depends_on","claim.safety-surface-w6-commit"],
    ["claim.safety-surface-slate-fence","depends_on","claim.avc-w8-lane3-gate"],
    ["claim.safety-surface-slate-fence","limited_by","condition.safety-surface-private-sink"],
    ["question.safety-surface-reader","depends_on","question.safety-ring-reader"],
    ["question.safety-surface-reader","depends_on","claim.safety-surface-w6-commit"],
    ["question.safety-surface-reader","depends_on","claim.safety-surface-slate-fence"],
    ["question.safety-surface-reader","limited_by","condition.safety-surface-private-sink"]
  ]
}
```

</details>
