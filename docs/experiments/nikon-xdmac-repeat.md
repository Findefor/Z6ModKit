<a id="nikon-xdmac-repeat"></a>
# One XDMAC source mode changes CTTS, not AVC picture order

**C1.70 PASS; C1.62 decisive regression PASS** for the isolated
counter contrast. **FAIL** for agreement between the new PTS order
and decoded order, and separately for the PCM clock. Hardware NO-GO.

## Prediction and provenance

If the [pre-attachment FF](nikon-ctts-memory.md) is causal, repeating
the CPU-prepared seed on **one** transfer should change (0,3003),(1,0)
into (1,3003),(2,0) on every triplet without changing the slices.
The [composition audit](nikon-presentation.md) predicts a second,
independent conflict: the encoder does not signal this permutation.

Base a40ff8f. Original Thumb EG master, base 0x10020000; subtract for
file offsets. Addresses in the table are runtime PCs. Isolated
Unicorn execution: initializer, six-byte flag fragment (SP+0x12 =
descriptor+14), then channel register packer. Supply identical
length-minus-one and source/destination operands, zeroed register
slots, pointer vector and scratch stack; no controller or IRQ here.

| Build | Init | Copy / fill flag | Packer |
|---|---|---|---|
| C1.70 | 103A5E98 | 103A5F40 / 103A60BC | 10295EBC |
| C1.62 | 103A516C | 103A5214 / 103A5390 | 10295C90 |

Only XDSAC bit 2 changes: 00030F00 → 00030F04. XDDAC stays
00030F00, XDDCC zero, packed XDDES 9000 before start. In the cold
record processes, GO 11109003 is **common** to 982 ordinary transfers
(lever 20) or 940 (22) and two requests with bit 2 set. Both of the
latter use per-channel scratch 04008FE0 + 8×channel. The
[Linux Milbeaut driver](https://github.com/torvalds/linux/blob/64d0b2eb8742862beb59c400a33fafcf924f1165/drivers/dma/milbeaut-xdmac.c#L124-L138)
programs burst fields, not an independent definition of bit 2.
[Upstream xdmac_write](https://github.com/abaeyens/qemu-expeed/blob/aef38ddeac5491f39560138211c99db9f265bbe2/qemu/expeed6_xdmac.c#L124-L135)
still copies linearly. The tested original device source SHA-256
is pinned in the relinker. **Inferred** source-repeat intent, not
an established physical fixed-width rule: a uniform zero seed alone
cannot identify the size of a repeated unit or other modes.

## Cold A/B, not a host rewrite

Use [the four #83 controls](nikon-avc-inputs.md) with the original
device, modeled card, FHD30 Off, HDMI 10-bit request, lever 20 or 22,
HPD 22, REC 35/38 through 48 s. Fresh defaults then record per arm.
No lower OPEN, firmware changes, new instruction breakpoints, CTTS
edits or remux. Both diagnostic binaries were independently relinked
twice. Keep the private images and logs separate.

- **A**: unchanged linear read, survey every transfer. Exact manifest
  except ELF, prior trace projection and MOV versus pinned #83.
  Channel 1 reads from 04008FE8 to FE125800, length ADF000. Seed 0,
  window at +2A0CA8 FF, whole-read status 4, write 0. The earlier
  per-slice success observation applies to lever 20 only.
- **B**: only that request reads eight bytes once and repeats them.
  Status 0/0, zero sample at the counter window. Preserve every other
  transfer, duration calculation and IRQ. Both projections require the
  same journal position as the earlier self-read warning, absent on B.
  All previous event lines match after excluding elapsed host time,
  the new observations and that single expected warning. This includes
  the formerly observer-sensitive C1.70/22 at **78**, not 81.
- **Mode-only**, lever 22: independent [#78](nikon-lineage.md) controls
  without #83 taps. Match the exact register mode, **no addresses,
  channel or length as selector**. A second, channel-0 transfer also
  matches after the terminal sync, not an isolated intervention.
  The log shows selection, not its write status. On each build the
  output is byte-identical to B, with unchanged #78 projection
  under the same warning rule. This does not establish all DMA modes.

The verifier checks each envelope, embedded master, event files,
FAT copies, file chain and payload. Within each A/B pair **all mdat
bytes match**. Header changes are exactly +1 on each CTTS count;
free-box padding changes separately. Unchanged 48 kHz stereo PCM
tables and chunk hashes do not imply correct duration.

| Build/lever | Explicit assignments A→B | Changed count / free bytes | PCM frames (delta) | Edited frames A→B |
|---|---:|---:|---:|---:|
| 170/20 | 27→81 | 54 / 3910 | 129728 (−1.6) | 80→81 |
| 170/22 | 26→78 | 52 / 2605 | 124920 (−4.8) | 77→78 |
| 162/20 | 27→81 | 54 / 2356 | 129728 (−1.6) | 80→81 |
| 162/22 | 26→78 | 52 / 963 | 124920 (−4.8) | 77→78 |

B MOV SHA-256 in table order:

```text
5272638b2ac3d08040c023e6e3cf83d5eba5db9d3958110a0984fac558148e04
a89af85983d46498d79698ae5589298e317bad2cef1d0bba4c448083517fcc22
b19c29234cf136d3a337266114639647a1ec6a82c6dce41b28f15b557e78dbfa
3c1c558a784062e0f5222d6a40107767988eca211111f31ecbbd8bb2f65debe8
```

DTS is i×1001 at scale 30000 (i starts at zero); edit subtracts 1001.
Before the change only 106/318 have explicit zero offsets, not 318.
Afterwards **318/318** are assigned: add 3003 on i mod 3 = 0, else 0.
This gives time order 2,3,1. POC stays 0,2,…,28 per GOP and decoded
order stays 1,2,3. ffprobe 4.4 with and without edits: real pkt_pts
matches each packet; best-effort estimates disagree on 79/81 or 76/78
on B. A's zero extension remains a reader interpretation. No screen
order claim. Next: reconcile encoder reference/POC scheduling with
the writer's composition model without relabeling frame reads.

## Private replay

Use the pinned Linux #78 build and mounts from #83, plus this checkout
at /ct read-only; new empty /out per relink. QEMU and diagnostic
diffs against the pinned upstream device are GPL-2.0-or-later.
Run from /opt/qemu-9.1.0/build with PYTHONPATH=/tools, network off:

```sh
python3 /ct/scripts/relink_nikon_repeat.py
# Separate /out, only on the #78 build:
python3 /ct/scripts/relink_nikon_repeat.py --mode-only
```

Reuse the #83 launch recipe with the first ELF; only LAB_XD_SURVEY=1
on A, only LAB_REPEAT8=1 on B (unset the other, not zero).
For mode-only use the #78 launch with the second ELF, neither flag.
Keep the original control for each. On the host, once per build and
schedule, use capture roots with sibling .log. Supply the last pair
only for simultaneous:

```sh
python3 scripts/check_nikon_xdmac_repeat.py "$build" --master "$master" \
  --parent "$tap" --linear "$survey" --repeat "$repeat" --mode-pair "$row" "$mode"
python3 -m unittest discover -s tests -p test_nikon_xdmac_repeat.py
```

Negative checks: same guest, wrong channel seed, seed row duplicated
or outside record, read status, missing warning, displaced transfer,
missing true PTS, wrong POC or DTS. The timing disagreement is a
measured negative result in the report, not a failed A/B capture.

<!-- research-graph -->
```json
{
  "id":"exp.nikon-xdmac-repeat",
  "label":"XDMAC source flag, isolated fill and independent AVC order",
  "anchor":"nikon-xdmac-repeat",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_xdmac_repeat.py","scripts/relink_nikon_repeat.py","scripts/check_nikon_ctts_origin.py","scripts/check_nikon_mov_presentation.py","scripts/check_nikon_pcm_origin.py"],
  "conditions":"Pinned #83 original, linear survey and one-request repeat, both late schedules. Separate #78 mode-only simultaneous control. Stock masters.",
  "limits":"Eight identical seed bytes cannot define physical DMA semantics. Correct counts do not imply correct decode order or audio duration.",
  "nodes":[
    {"id":"claim.nikon-repeat-counts","label":"The original packer sets XDSAC bit 2 for fill. Repeating only the workspace seed restores all 318 CTTS assignments without changing mdat.","hypothesis":"supported","evidence":["emulated","static"]},
    {"id":"claim.nikon-repeat-order","label":"Restored CTTS counts also restore agreement between PTS and decoded picture order.","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"question.nikon-repeat-width","label":"What independent nonuniform evidence distinguishes a fixed beat from a repeated byte or burst?","hypothesis":"open","evidence":["unverified"]}
  ],
  "edges":[["claim.nikon-repeat-counts","depends_on","claim.nikon-ctts-xdmac"],["claim.nikon-repeat-counts","depends_on","question.nikon-ctts-fill22"],["claim.nikon-repeat-order","depends_on","claim.nikon-repeat-counts"],["claim.nikon-repeat-order","depends_on","claim.nikon-stock-ctts"],["question.nikon-repeat-width","depends_on","claim.nikon-repeat-counts"]]
}
```
