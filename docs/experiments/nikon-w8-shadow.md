<a id="nikon-w8-shadow"></a>
# Late W8 shadow stores and original descriptor copies

Run status: **C1.70 PASS; C1.62 retry PASS**. The first C1.62
host attempt remains **FAIL** (storage I/O error); its archived
prefix independently contains the same T141/T145 witness.
Evidence: `static, emulated`. Hardware NO-GO.

## Question and controls

The [refusal-family replay](nikon-w8-families.md#nikon-w8-families)
identified the actual job shadow loaded by the publisher but could not
name its writer. Does C1.70 T165 load an unpopulated zero staging word,
or does it consume a real descriptor whose +2C is zero? Do T133, T177
and an aligned neighbor use the same copy/pack mechanism?

Run separate cold FHD30 Off, 10-bit request, lever 20, HPD 22, REC
35/38 guests with the [#83 relinked model](nikon-avc-inputs.md#reproduce).
Use the corresponding original #83 cold boots' logged row/write
trajectories as the comparison, not the earlier [allocator-watch guest](nikon-w8-source.md).
Only add the read-only CPU observer. Substitutions are the observer
wrapper, watched addresses, and discarded diagnostic dump files; the
stock module, input flash, card and controls are unchanged. There are
no new guest stops.

Verify the old log digests, both embedded masters and the ordered
TP/RP/RS/OW/DI/VF/JR/BY/LN/PX/LT projections: both complete runs
and the separate archived C1.62 prefix. The complete C1.70
and C1.62 runs match their original initial/final guest fixture
digests (excluding the launcher hash), DI hashes and MOV digest.
The archived C1.62 attempt verifies the scene/factory digests and
projection prefix only; no final fixture or MOV verification followed
that host failure. The discardable DI and W1 dump files are not
needed for the projection comparison. Pair each
selected take with its actual RP/RS store, then find the last
overlapping CPU stores to its shadow and staging source. Require
their exact full accesses, corresponding pack operands and joined
original list copy. An equal value from another descriptor or a
partial later write does not substitute for that chain.

## C1.70: copied zero and copied nonzero words

Both banks share job RAM `C237817C` for the first relative row.
In all four comparisons the last observed shadow store is CPU1 Thumb
`102BF7A6`. It copies `C235F378`, whose last observed CPU write is
the four-byte lane of CPU1 ARM memcpy store `1035D200`. The
original `102CD758` callback copies 0x68 bytes into the staging entry;
that entry was populated via the observed `C235EA40` list route.
The input is therefore the specific original descriptor's +2C, not a
zero invented by the MMIO publisher or an unwritten staging field.

| Take | W8 word | Original descriptor / +2C | Matching W1 |
|---|---|---|---|
| T133 | `046A07DC` | `C2D280C8 / C2D280F4` | No |
| T165 | `00000000` | `C2D0D640 / C2D0D66C` | No |
| T173 | `ED2AEC00` | `C2D29008 / C2D29034` | Yes |
| T177 | `C2D0D501` | `C2D0D4F0 / C2D0D51C` | No |

The same sites carry a good word in the aligned control T173.
Removing the real T177 pack-operand record but keeping the shadow
write and MMIO store rejects the chain. An injected one-byte later
overlap immediately before the original MMIO store also fails,
without changing the numeric value in the journal. These two are
analyzer negative controls, not guest interventions. The unit suite
also substitutes a different descriptor at the copy callback without
changing the staged destination; the validator rejects it.

Acceptance correction: a second full staging write previously borrowed
an older callback. Reproduced on C1.70 T177 and C1.62 T145. All six
actual targets have an immediately adjacent RU → RW pair and CPU1
for both staging and pack. Require those identities in this pinned
observer scope. A second CPU0 **or CPU1** full copy without its own
callback, or changing either writer to CPU0, now fails on both logs.
Both full reports and the bounded C1.62 report remain unchanged.

## C1.62: exact same-boot allocator overlap at T145

C1.62 independently witnesses CPU1 `1035C2A8` copying into
`C235C738`, then CPU1 `102BF3F2` packing into `C23754FC`.
The observed original list route is `C235BE00`, via callback
`102CD3A4`. At T141, descriptor `C2D1FD00` +2C supplies the
aligned `ED9BEC00` and the target writes W1. T145 instead copies
`C2D201A8` +2C (`C2D201D4`) and refuses `C2D201B9`.

The widened watch included a candidate original descriptor word.
In the actual T145 copy, that watched candidate is the exact source.
Its last observed CPU overlap before copy is the full four-byte
CPU0 ARM `101188E0` store, with live R4 `C2D201D0` and R0
`C2D201B9`. This is the original flagged allocator header link
writing the same address used as descriptor +2C. The result
extends [the earlier separate allocator-watch cases](nikon-w8-source.md#nikon-w8-source)
to this exact T145 in the late lever-20 guest; it does not establish
the writer of the C1.70 words.

The first C1.62 attempt failed at the Linux temporary GDB-log
read after the final observed `TP dev` at **42.678868376 s**
virtual. Its preserved projection matches the corresponding
prefix of the pinned original #83 run (25,398 of 32,212
records). The T141/T145 takes at 36.586568512 s and
36.720035456 s are inside that prefix and followed by later timer
observations.

A fresh C1.62 retry in a separate output directory reached 48 s
and closed normally. All **32,212** projected records and the
final JSON and MOV digests match the original #83 capture. The
T141/T145 witness records are identical to those recovered from
the failed attempt. The retry does not replace or reclassify the
archived host failure.

The C1.62 module file offsets are `+0x33C2A8` for the memcpy
store, `+0x29F3F2` for the packed shadow store and `+0xF88E0`
for the allocator store.

## Reproduce

Use the exact [#83 reproduction environment](nikon-avc-inputs.md#reproduce),
including the #73 script overlay at
`2111a449673a88c9dc2a81cafe7adbe759b1de2c`. Keep the private
inputs, logs and captures local. The original EG load base is
`0x10020000` for each build. For C1.70 the pack store file offset
is `+0x29F7A6`; the memcpy store is `+0x33D200`. These are
not MMIO addresses.

Use the existing [#63 Linux wrapper and observer instructions](nikon-w8-source.md#reproduction-and-controls),
but pass the **#83 ELF** to `LAB_ROW_ELF` and use the original
#83 `LAB_ROWS=1 LAB_ROW_PC=1 LAB_OWNER=1 LAB_INPUTS=1` and
`LAB_BARS=1 LAB_BYTES=1 LAB_FIXTURE=1 LAB_W1=1`.
Set `LAB_LANE=170` or `162`, `LAB_ROW_BUILD` to the matching
build and `QEMU` to `scripts/nikon_row_qemu.sh`. Use
`--network=none --pull=never` and run each build separately in a
private empty `/out`.

| Input | SHA-256 |
|---|---|
| #83 ELF | `f71d53cc78dea91e132f5a2928911177c25816ce8355f1ba5888bebcac48ba61` |
| Linux launcher | `588df1d7c5e459359c3c0e6f0160308417ae293158a41d3abb86adef0729a7f4` |
| Two-word observer ELF | `6bd2af11ad0f70bc1e6e59765a82ebaa85665c2a03a2685af233d2b3b99b0126` |
| Expanded observer ELF | `763493755dbfe4d023d282f43793b1cf45e9ba74545974bc350c2d91fda289ea` |
| C1.70 complete watch log | `4458f848cd607933b46a024e2239901f54d6c8bf88a9c6dbe59b9dc873ea9204` |
| C1.62 preserved failed-host log | `18206d75165d890d16e3d236e568104e8d40070a381c33e6357ea43b062f3b43` |
| C1.62 complete retry watch log | `6fdfb79522950b9a19fc6dbec8276ee696bf6694d61e86e15a5b1fb6c2ee7bdd` |
| C1.62 retry MOV (equal to #83) | `4956904e2b6cf259972f8ef026404a99cfb7204c60171bec7fd6d4e529b6874c` |

C1.70 watches `c237817c:c235f378`. C1.62 watches
`c23754fc:c235c738:c2d201d4`. To compile the C1.62 observer,
make a private source copy with only the watch array capacity
changed. Use the same compiler command as #63 with that copy
as the input:

```sh
sed 's/watch_words\[2\]/watch_words[5]/' scripts/nikon_row_sites.c > "$private/row-sites-wide.c"
```

Launch in the isolated container:

```sh
python3 /tools/run_nikon_ddc.py capture "$build" /master /vendor /out/replay \
  --arm late --observer state --schedule after_wide --end-at 48
```

Keep the complete log as a sibling `<capture>.log`. Validate locally:

```sh
PYTHONPATH="$PR73/scripts" "$py" scripts/check_nikon_w8_shadow.py \
  "$capture" "$baseline" --elf "$relinked_qemu" --plugin "$plugin"
"$py" -m unittest discover -s tests -p test_nikon_w8_shadow.py
```

Add `--bounded-162` only for the archived C1.62 EIO log and its
preserved replay inputs. This option requires the exact partial log
digest, a matching projection prefix, the embedded master and the
scene/factory hashes, and reports host FAIL separately from the
shadow witness. It does not treat a truncated log as a complete run.

**Limits:** CPU observation is of overlapping virtual addresses in
the instrumented EG code range, not arbitrary DMA or aliases. The
C1.70 first missing writer is now the last original descriptor +2C
write, upstream of the observed memcpy, not the last shadow store.
For C1.62 T145 the last original descriptor writer is observed,
but the pool's lifetime through that specific overlap is not.
No physical timing or camera behavior inference.

<details>
<summary>Evidence graph · late descriptor copy and shadow write</summary>

<!-- research-graph -->
```json
{
  "id": "exp.nikon-w8-shadow",
  "label": "Same-guest late W8 descriptor copy and shadow store",
  "anchor": "nikon-w8-shadow",
  "runs": {
    "C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"},
    "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"}
  },
  "scripts": ["scripts/check_nikon_w8_shadow.py", "scripts/check_nikon_w8_source.py", "scripts/check_nikon_w8_families.py"],
  "conditions": "Separate cold lever-20 guests, full exact #83 projection on both builds, separately preserved first C1.62 host-failure prefix, and CPU1 staging and shadow writes with adjacent operand records.",
  "limits": "Selected CPU writes only; no full upstream CPU audit, DMA, lifetime, or physical behavior claim. C1.62 PASS is the retry, not the archived EIO attempt.",
  "nodes": [
    {"id": "condition.nikon-w8-shadow-c162-first-eio", "label": "First C1.62 host attempt FAIL after 42.678868376 s; the 25,398-record prefix contains the same T141/T145 witness as the complete PASS retry.", "builds": ["C1.62"]},
    {"id": "claim.nikon-w8-shadow-copy", "label": "A real +2C descriptor copy and full packed store supplied the C1.70 T133/T165/T173/T177 shadow, including literal zero at T165.", "builds": ["C1.70"], "hypothesis": "supported", "evidence": ["static", "emulated"]},
    {"id": "claim.nikon-w8-t165-unpopulated", "label": "C1.70 T165 read zero from an unpopulated staging slot.", "builds": ["C1.70"], "hypothesis": "refuted", "evidence": ["emulated"]},
    {"id": "object.nikon-w8-late-shadow-pack", "label": "Thumb packed W8 shadow store with observed full-word CPU write", "space": "runtime-code", "addresses": {"C1.70": "0x102BF7A6", "C1.62": "0x102BF3F2"}},
    {"id": "claim.nikon-w8-t145-allocator", "label": "C1.62 late T145 takes the exact original descriptor +2C word last written by the CPU0 allocator header store before the CPU1 copy and pack.", "builds": ["C1.62"], "hypothesis": "supported", "evidence": ["static", "emulated"]},
    {"id": "question.nikon-w8-late-descriptor-writer", "label": "Which last original descriptor +2C writes fed the C1.70 T133/T165/T177 copies?", "builds": ["C1.70"], "hypothesis": "open", "evidence": ["unverified"]}
  ],
  "edges": [
    ["exp.nikon-w8-shadow", "depends_on", "exp.nikon-w8-families"],
    ["exp.nikon-w8-shadow", "depends_on", "exp.nikon-w8-source"],
    ["claim.nikon-w8-shadow-copy", "depends_on", "question.nikon-w1-retained-source"],
    ["claim.nikon-w8-t145-allocator", "depends_on", "claim.nikon-w8-allocator-overlap"],
    ["question.nikon-w8-late-descriptor-writer", "depends_on", "claim.nikon-w8-shadow-copy"]
  ]
}
```

</details>
