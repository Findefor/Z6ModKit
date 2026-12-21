<a id="nikon-w8-codebook"></a>
# Does the complete stored triple retain a RAW12 low nibble?

**C1.70 PASS; C1.62 PASS** for host replay. Losslessness refuted here.
A visibly different frame after one bit flip need not preserve that bit
on another input. Test all 16 residues, holding the high byte and
other sites fixed, and then change just one quad in the *entire* frame.

## Inputs and method

Reuse [the original precision harness](nikon-raw-precision.md) and its
#74 pins, loaded masters at 0x10020000, FE 115 developer registers,
unchanged guest RAW control and channel-8 words. Narrow and wide consumer
lists come from different guests; this is a host crossover, not a joined
guest. Only the replay substitutes RAW, rebases developer outputs and
sets both pitches. The plain build and pre-clamp tap must agree in every
output byte. Both separate one-shot IIP shims must return the tight W8
frame including chroma, without scale/crop. No host codec is needed.

Enumerate 4096 codes per raster position (00,01,10,11) in a Bayer quad;
the other three receive the same upper byte with zero residual. A fifth
sweep changes all sites equally. Tile the 20,480 cases over 568,955 quads
and require exact repeats. Count distinct triples per high byte, not the
product of channel counts. Y repeats four times and the two C bytes are
kept ordered. Full-frame synthetic packed SHA-256
`23887819c0968301ca1c11888ca489f1af8bceac92d0a8b50a90386957aaadba`.

## Results

Of 256 groups per sweep, identical at pitch 2016 and 3024, both builds:

| Site | 16 distinct float triples | 16 stored | Only one stored | Maximum stored |
|---|---:|---:|---:|---:|
| 00 |148|0|143|13|
| 01 |204|0|124|9|
| 10 |204|0|124|9|
| 11 |191|0|131|9|
| All |240|0|115|12|

Thus some collisions already exist upstream of byte storage. Others are
isolated at that boundary. Freeze the first mid-range, unclipped bit-0
witnesses selected on C1.70 and verify unchanged on C1.62. Change all
four sites of **one** quad; the three pre-clamp floats as a tuple change
only there. At 1024→1025 (quad 17408) the stored triple stays (208,148,169);
the full frame stays SHA-256
`b73c404d2f424b83c83260500c82970ac203a367c4d0eb2379d6c54b1dd4768f`.
At 1034→1035 (quad 17418) only four luma bytes change, 208→209.
One-shot IIP reproduces both results. Reject nonuniform luma, a changed
replica, a missing sample or observer disagreement.

## Independent evidence and limits

Source review on 21 Dec 2026, immutable registry links:

- [qemu-expeed main](https://github.com/abaeyens/qemu-expeed/blob/aef38ddeac5491f39560138211c99db9f265bbe2/qemu/mipu_model.c#L424-L430)
  still writes byte samples; its separate packed RAWOUT is not a Y/C
  writer. This is a source check, not execution of that newer revision.
- [Z7 II v0.39.4](https://github.com/JKWTCN/z7ii-extensions/blob/7b155674bf67b9d051f1f715f5eb8c1b6d4f2d76/extensions/plugins/live_lut/full_pixels.h#L185-L194)
  uses two byte lumas and a chroma pair in full_one_pair. A wider LUT
  reference in wide_id is **not** a wider pixel. Test both independently.
- [WonderLantern Z30](https://github.com/WonderLantern/wonder-lantern-z30/blob/4988d3c1020ee24d8977f6b07da6bb0f6a16d6f8/docs/nlog-z6-comparison.md#L137-L175)
  reports recording without the expected log picture. Require an actual
  pixel transfer, not a UI flag. The comparison is with Z6, not Z6 II.
- Rechecked [xioi RAW](https://github.com/xioi/z6iifw_patch/tree/a75fcf926debfaaaec7e8fda0fd76dccb80b2467)
  and [Z50 emulator](https://github.com/n510z/z50-qemu-emulator/tree/328e9b3b7a3f1d886d122ba3f71717b3dee3c202)
  tips unchanged: packed sensor input and a codec model respectively,
  not physical Z6 II developed-plane reads. No foreign code executed.

Absent: measured physical producer and independent consumer over the
complete wide rows. No inference of physical packing or 10/12-bit MOV;
[guest SPS remains 8-bit](nikon-raw-precision.md). Hardware NO-GO.

## Replay

Use the same private paths and dependencies as the parent card:

```sh
python3 -B scripts/check_nikon_w8_codebook.py C1.70 --master "$m170" --captures "$cap74" --model "$qemu" --iip "$iip"
python3 -B scripts/check_nikon_w8_codebook.py C1.62 --master "$m162" --captures "$cap74" --model "$qemu" --iip "$iip"
python3 -B -m unittest discover -s tests -p test_nikon_w8_codebook.py
```

<!-- research-graph -->
```json
{
  "id":"exp.nikon-w8-codebook",
  "label":"RAW12 residue codebook and full-frame collision",
  "anchor":"nikon-w8-codebook",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_w8_codebook.py","scripts/check_nikon_raw_precision.py","scripts/check_nikon_consumer.py"],
  "conditions":"Host #74 FE 115 registers, 663416a2 plain/tapped developer, two readdressed W8 pitches, separate one-shot IIP.",
  "limits":"Synthetic RAW and host controls. Not continuous recording, native LUT selection or physical bit depth.",
  "nodes":[{"id":"claim.nikon-w8-injective","label":"All 16 residues survive as distinct triples in at least one of 1280 tested groups.","evidence":["emulated"],"hypothesis":"refuted"}],
  "edges":[["claim.nikon-w8-injective","depends_on","claim.nikon-precision-stores"],["claim.nikon-w8-injective","limited_by","condition.nikon-precision-model"],["exp.nikon-w8-codebook","depends_on","exp.nikon-raw-precision"]]
}
```
