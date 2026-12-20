# The word the C1.70 W8 row actually received

<a id="nikon-w8-source"></a>
## Question and prediction

For [#62 turn 41](nikon-owner.md#nikon-owner-lifetime), did row
selection assemble an invalid address, or did an earlier CPU writer
supply that exact word? Trace the last selected MMIO write backward
through the job mirror and packed descriptor copy. Require the exact
prior write to the source word; a partial overlap, later match, or
matching value from a different boot is not a producer witness.

**C1.70 PASS; C1.62 PASS (decisive packed-copy regression).** `static,
emulated`. The C1.70 target word came from a stock allocator header
store before the descriptor-list pop. This is separate from changing
the destination of a successful W1 render.

## Observations

Same cold state replay as [#62](nikon-owner.md#nikon-owner-replay):
marked FHD30, depth request 10, Off, original marked state stops,
late EDID, #62 owner/reason patches. Both builds match their own
prior reason controls on initial input hashes, jobs, writes, reads,
NALs, MOV and published timeline. No added guest stops. QEMU trace
sources are limited to the exact IIP MMIO write, listed ARM/Thumb
checkpoints and the optional C1.70 EG CPU-store watch of four bytes
at `C2D0694C`. EG load base `10020000`; subtract for code file offsets
only. The graph below pins the masters. All addresses below are hex;
logged time is virtual nanoseconds.

1. **Before descriptor pop.** The most recent CPU0 overlap at
   `C2D0694C` before the pop is the 4-byte ARM `STR` at `10118914`.
   R4 is `C2D06948`, R0 is `C2D06931`. This is a flagged allocation
   header/link: `LDR [r4,#4]`, `ORR #1`, `STR [r4,#4]`, followed by
   return pointer `r4+8 = C2D06950`. The same watched word saw prior
   aligned image-descriptor programming at `10308A2A`, then allocator
   link writes at `101188E0` and `10116FD8` before `10118914`.
   `10118914` is not W8 code; the newer header physically overlaps
   the earlier descriptor's `+2C` in this emulated RAM.
2. **List copy.** The four-entry builder `10264CFC` takes the
   `C235EA40+90` route and obtains `C2D06920`. At `102CE544`, stock
   callback `102CD758` copies 0x68 bytes into `C235F34C`; its `+2C`
   (`C235F378`) supplies `C2D06931` to the packed-word store `102BF7A6`.
3. **Publication and refusal.** Job 9 copies `C237817C` with
   `103BF8D4` into `20102220` at `27118158976`. The model selects it at
   T41 (`27310387424`) and refuses W8, so W1 does not refresh.
   Neighbor T42 from the same publication uses valid `EF5A6A00` and
   does write W1; it is not a broken bank or a global renderer failure.

| Build | Failed W8 turns and words | Aligned neighboring controls | Covered producer boundary |
| --- | --- | --- | --- |
| C1.70 | T41 `C2D06931` | T42 `EF5A6A00` | allocator link → original +2C → packed RAM mirror → IIP |
| C1.62 | T37 `C2D28311`, T69 `C2D0FC89` | T38, T70 `EF5A6A00` | original +2C → packed RAM mirror → IIP; allocator watch not repeated |

C1.62's source-copy callback is `102CD3A4` via `102CE190`; packed
store `102BF3F2`, IIP store `103BEB38`. Both failed words equal their
respective source descriptor address +0x11, as on C1.70. This numeric
relationship alone does not establish a C1.62 allocator writer.

## Reproduction and controls

Start with the exact [#62 reason build](nikon-owner.md#nikon-owner-replay)
in a separate Linux volume. Apply
[the row-store instrumentation](../../patches/nikon-row-store-pc.patch)
with `patch -F0 -p1`; rebuild. It uses QEMU's read-only TCG state unwind,
not `cpu_restore_state`, and does not change MMIO dispatch. The patched
QEMU `accel/tcg/cputlb.c` is copyright Fabrice Bellard (2003),
LGPL-2.1-or-later as in the pinned source. ELF SHA-256
`e9248a4fc98197cb516c623f932233f9970470aecb280f51ba202bc77ee728bc`.
Build the C plugin against the same source. Keep model, firmware and
all private recordings and raw traces out of the checkout deliverables.

```sh
cc -shared -fPIC -O2 $(pkg-config --cflags glib-2.0) \
  -I"$qemu_src/include" scripts/nikon_row_sites.c \
  -o "$private/row-sites.so" $(pkg-config --libs glib-2.0)
```

For the [original state capture](nikon-fidelity.md#nikon-replay) retain
`LAB_ROWS=1 LAB_OWNER=1 LAB_BARS=1 LAB_BYTES=1 LAB_FIXTURE=1 LAB_W1=1`,
add `LAB_ROW_PC=1` and point `QEMU` at executable `scripts/nikon_row_qemu.sh`
inside the container. `LAB_ROW_ELF` and `LAB_ROW_PLUGIN` are absolute
container paths to the rebuilt ELF and the plugin. Set `LAB_ROW_BUILD`
to the same build as the runner. Set `LAB_ROW_WATCH=c2d0694c` **only**
for the C1.70 allocator run. Record ELF and plugin digests separately:
the launcher is what `fixture.json` fingerprints when used as `QEMU`.
Measured watch plugin SHA-256
`9e9690b47812ab783bf33ff148854eb8c31ac03fd3639608c571888fffc1ba25`.
Keep the cold defaults and state guest in separate case directories.
Use `--network=none --pull=never`.

```sh
"$py" scripts/check_nikon_w8_source.py "$watch170" "$reason170" \
  --require-allocator --master "$master170"
"$py" scripts/check_nikon_w8_source.py "$trace162" "$reason162" --master "$master162"
"$py" -m unittest discover -s tests -p test_nikon_w8_source.py
```

In the isolated Unicorn controls, stock packed helper and stock MMIO
publisher carry supplied `C2D06931` unchanged; replacing that one field
with aligned `EDB82C00` publishes the aligned word. Clearing the W8
publication flag after packing leaves the previous MMIO sentinel,
even for the invalid packed value. These tests substitute the packed
record, its scratch mirror and the modeled MMIO page. They add no
claim about why the allocator was invoked or about pixels in Unicorn.
The Python counterexamples reject missing copy, missing store value,
reordered publication and a later partial writer.

**First missing transition:** how the list still obtains `C2D06920`
after the overlap: whether an older retained descriptor, a reinserted
or differently typed list member, or another lifetime path. The exact
free and enrollment history is not identified. The watch covers the
EG CPU-store path, not DMA, neither proves a physical camera hazard nor
supports a firmware modification. Hardware NO-GO.

<details>
<summary>Evidence graph · W8 source word</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-w8-source",
  "label":"Upstream W8 source, packed copy and C1.70 allocator overlap",
  "anchor":"nikon-w8-source",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_w8_source.py","scripts/check_nikon_owner.py","scripts/check_nikon_fidelity.py","scripts/run_nikon_ddc.py"],
  "conditions":"Matched cold state direct, separate per-build control, optional exact C1.70 CPU store watch with no extra guest stops.",
  "limits":"Allocator watch C1.70 only. No DMA trace, exact lifetime history, physical failure or hardware authorization.",
  "nodes":[
    {"id":"claim.nikon-w8-packed-origin","label":"The packed descriptor +2C word is propagated unchanged to the selected W8 row, with aligned neighbors writing W1.","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-w8-allocator-overlap","builds":["C1.70"],"label":"The last observed CPU store before the T41 descriptor copy writes the exact invalid W8 word as an allocator header link.","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"question.nikon-w8-pooled-alias","builds":["C1.70"],"label":"Why is the overlapping descriptor address returned by the pool after the allocator writes the link?","hypothesis":"open","evidence":["unverified"]}
  ],
  "edges":[["claim.nikon-w8-packed-origin","depends_on","claim.nikon-owner-ack"],
           ["claim.nikon-w8-allocator-overlap","depends_on","claim.nikon-owner-reuse"],
           ["question.nikon-w8-pooled-alias","depends_on","claim.nikon-w8-allocator-overlap"]]
}
```
</details>
