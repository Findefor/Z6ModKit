<a id="nikon-codec-order"></a>
# What changes before AVC submission when the stock preset changes order?

**C1.70 PASS · C1.62 verification PASS.** The CPU rearranges whole
descriptors before the builder. Both paths use the same format
constructor. No independent depth producer found in the checked paths.
Physical input packing, DMA order and 10-bit capability remain open.
Hardware NO-GO.

## Question and controls

The [34 lower presets](nikon-encoder-capability.md#nikon-encoder-capability)
associate order 3 with programmed pairs 3,1,2. Does that permutation
first appear in the driver or does the service already supply it?
Does the same preset field also select an alternative profile or
candidate depth? Look for a rotation before the builder and for
a separate producer feeding the format writer, not just another use
of the number E48.

**Static** — Read the two [stock EG masters and extraction
provenance](mipu-avc-frame-identity.md#inputs-and-method), not packages.
SHA-256 checked before analysis; both 34 × 32-byte tables hash to
`139acdf7632ec66ea7657570349d656a1194e261d4c7aec0e701bf44a2b0c6c2`.
ARM Thumb runtime addresses in hex; subtract `10020000` for master
file offsets. No firmware execution or modification. The only substituted
inputs are nine distinct symbolic words in three descriptors. They
distinguish a whole-record rotation from swapping just Y or C.

| Landmark | C1.70 | C1.62 |
| --- | --- | --- |
| ROM table / copy call | 1091D594 / 10523E22 | 1091AA14 / 105204C6 |
| Order load / store into preset | 1048856C / 10488572 | 1048769C / 104876A2 |
| Copy 24h bytes to context +C | 104A42EA | 104A341A |
| Context / setup comparison | C1D41C40 / 104A4D4C | C1D3F1C0 / 104A3E7C |
| Batch comparison / rotation | 104A4776 / 104A47BA | 104A38A6 / 104A38EA |
| Builder call / copy loop | 104A47E6 / 104D9CEC | 104A3916 / 104D63FC |
| Descriptor Y/C loads | 104BEE62 | 104BB3A6 |

The preset adapter takes the halfword at ROM +10 (stack +14 after
the copy) into preset +2. The context copy therefore puts it at
context +E. Both setup and batch resolve that same halfword using
different PC-relative literals. Setup starts with R1=0 and sets it
to 2 only on equality with 3. The constructor saves R1 as config +8;
the writer ORs that byte shifted left 12 with the +A halfword
for +E10. This is not a depth-field write.

On the successful descriptor path, each record holds the calculated
byte count and two addresses. The three records occupy SP+4, +10,
+1C. With order 3, the service saves the third, copies the second
over it, then writes the saved third and original first as the
first two records. With order 1 it branches around those instructions.
The builder copies all three in sequence. The later indexed writer
loads the two addresses at descriptor object +8 and +C with a
12-byte stride and writes through +438/+43C.

| Control on each build | Rows | Config +8 | Symbolic words at builder | +E48 |
| --- | ---: | ---: | --- | ---: |
| Order 3, rotation taken | 14 | 2 | 6,7,8 · 0,1,2 · 3,4,5 | 400 |
| Order 1, rotation skipped | 20 | 0 | 0,1,2 · 3,4,5 · 6,7,8 | 400 |

Rows 14 and 28 both have FHD dimensions and group 15 but opposite
order; their rates differ. The result is a static branch comparison,
not an isolated change to one setting during REC. It explains the
two successive triples in the previous lower replay. The
[CMD latch result](nikon-command-order.md#nikon-command-order)
is a separate model observation, not an independent hardware read.

## Search for another format producer

The checker scans halfword-aligned Thumb BL candidates across each
master. Six calls target the ROM copy helper. The separate consumer at
105B0BC4 / 105A6FEC reads ROM +10 and +12 and stores **bytes** to
two outputs. These loads alone do not supply a new profile or depth.
There is one direct BL each to the constructor, wrapper constructor,
builder and config writer. No exact odd entry literal for those four
targets. The setup path passes handles +2C to the wrapper, which
stores that pointer at +0; the submission routine loads +0 for the
writer. The [earlier replay](nikon-encoder-capability.md#nikon-encoder-capability)
observed this object in use. The constructor fixes +60 to 100 and
+70,+74,+78,+79 to 0,1,0,0. A separate height test changes +64 and
+6E, not those four inputs to +E48.

The whole-master search for Thumb MOVW #E48 with any destination
found two / three candidates. The config writer at 104BE88C /
104BADD0 passes the offset to the register routine. At 10788FEC /
10786484 the value is compared against a masked halfword, not
passed to that routine. The extra C1.62 occurrence at 107204D0
passes E48 as a lookup key through 1063D46A to 104862AA, where
104862D6 compares it with an object's first word. This difference
in candidate count is not evidence of different AVC semantics.

**Supported:** the CPU rotates each triple before builder entry
for order 3. **Refuted in this path:** order 1 versus 3 selects
different candidate depth fields. **Open:** another format producer
outside the checked paths. Direct-call and immediate scans cannot
exclude computed offsets, indirect dispatch, other modules or
device-side interpretation. The first missing transition is from
programmed Y/C pairs to actual device reads and sample unpacking.
Seek a stock producer with an independently identified packed surface
and a matching reader before extending the depth claim.

## Reproduction

Base `affd24a0cc4464a47eb2d36702e2c4f98698f7bf` plus this
[checker](../../scripts/check_nikon_codec_order.py). Python 3.9.6,
Capstone 5.0.7 locally. Both commands passed; a separate in-memory
one-byte change at batch +90 was rejected by the master hash guard
on each build. No tag or pitch perturbations.

```sh
.venv/bin/python scripts/check_nikon_codec_order.py C1.70 work/analysis/Z6_2_0170/eg1850_mas_01700.bin
.venv/bin/python scripts/check_nikon_codec_order.py C1.62 work/analysis/Z6_2_0162/eg1850_mas_0162a.bin
```

<details>
<summary>Evidence graph · CPU descriptor order and format fields</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-codec-order",
  "label":"Stock AVC descriptor rotation and format producer search",
  "anchor":"nikon-codec-order",
  "runs":{
    "C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},
    "C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}
  },
  "scripts":["scripts/check_nikon_codec_order.py"],
  "conditions":"Static Thumb instruction windows, 34 ROM rows, direct BL and MOVW candidate scans, nine symbolic descriptor words.",
  "limits":"No firmware execution, physical codec reads, encoded samples or exhaustive proof about indirect producers.",
  "nodes":[
    {"id":"object.nikon-codec-rotation","label":"Conditional three-record stack rotation","space":"runtime-code","addresses":{"C1.70":"0x104A47BA","C1.62":"0x104A38EA"}},
    {"id":"claim.nikon-codec-rotation","label":"Order 3 rotates whole descriptor triples to 3,1,2 before builder entry; order 1 skips that block.","evidence":["static"],"hypothesis":"supported"},
    {"id":"claim.nikon-codec-depth-order","label":"The stock order branch selects different candidate depth fields in this constructor.","evidence":["static"],"hypothesis":"refuted"},
    {"id":"claim.nikon-codec-offset","label":"The additional E48 MOVW candidates are a halfword comparison and, on C1.62 only, a lookup key, not another direct config writer.","evidence":["static"],"hypothesis":"supported"}
  ],
  "edges":[
    ["exp.nikon-codec-order","depends_on","exp.nikon-encoder-capability"],
    ["claim.nikon-codec-rotation","depends_on","object.nikon-codec-rotation"],
    ["claim.nikon-codec-depth-order","depends_on","claim.nikon-encoder-fields"],
    ["claim.nikon-codec-offset","depends_on","claim.nikon-encoder-fields"]
  ]
}
```

</details>
