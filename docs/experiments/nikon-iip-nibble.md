<a id="nikon-iip-nibble"></a>
# Which FHD outputs receive the IIP command field +68[7:4]?

**C1.70 PASS · C1.62 verification PASS.** In job 9 the field is not
exclusive to the card branch. Two stock builders write it on three
type-0A records, not on the fourth. The CPU passes the record address
to IIP; the checked driver does not turn the field into a pixel shift.
Physical narrowing, rounding and effective sample precision remain open.
Hardware NO-GO.

## Question and controls

The [FHD intersection](nikon-route-scope.md#nikon-route-scope) found
4 on node 6 and 0 on node 14 for the wide cases. The
[UHD comparison](../RESEARCH.md#precision-controls-before-card-output-15)
identified a candidate for a 12-to-8-bit reduction. Does the FHD
builder select only the card, and does the CPU decode the nibble
before submitting the command? A non-card destination receiving the
same field refutes exclusivity. An explicit shift of pixel data
would distinguish a software operation from a command parameter.

**Static** — Read the [stock EG masters and extraction
provenance](mipu-avc-frame-identity.md#inputs-and-method), verify
SHA-256 before analysis. All addresses and offsets are hex except
node and job IDs, which are decimal. Thumb runtime addresses minus
`10020000` give master file offsets. Use the initialization tuple
at `10034020`, not a guessed mapping for RAM records. Both specify
destination `C2B91080` and copier `1002006C`.

| Landmark | C1.70 | C1.62 |
| --- | --- | --- |
| Initial RAM source / size | 12451A80 / 46884 | 124365C0 / 466DC |
| Job 9 node table, RAM / source | C2BBCEB8 / 1247D8B8 | C2BBCD10 / 12462250 |
| First dispatch call / builder | 102BB52A / 102BA3DE | 102BB176 / 102BA02A |
| Second dispatch call / builder | 102BD534 / 102BCBD0 | 102BD180 / 102BC81C |
| First comparison / first nibble store | 102BA648 / 102BA754 | 102BA294 / 102BA3A0 |
| Second comparison / first nibble store | 102BCEE4 / 102BD014 | 102BCB30 / 102BCC60 |
| Type-0A parser / driver | 103B6308 / 103C03BE | 103B55AC / 103BF622 |
| Bank table / pointer store | 1078ED60 / 103C060C | 1078C1E0 / 103BF870 |

Both dispatch tables select these builders for job 9, the second
after subtracting 4 from the job ID. They share the same 20-entry
node table and record backing. This is a second producer, not proof
that both calls occur in a particular recording.

## Where the nibble goes

Follow each 16-byte entry's type at +0, logical ID at +2, links at
+7 and record pointer at +C. The initial type-0A records all have
+58,+60 = 255 and +68 = 0. For the first builder, the node 16
pointer is the literal at 102BA7AC / 102BA3F8 plus
`D8+A0−120+A0+A0+2D8`. The second derives the same pointer
from 102BD004 / 102BCC50. The other two nibble destinations
are direct literals.

| Node | Link(s) | Record RAM, C1.70 / C1.62 | +68[7:4], +7CC=1 / 0 |
| --- | --- | --- | --- |
| 6 | 7, card | C2BBCAE0 / C2BBC938 | 4 / 0 |
| 14 | 17 | C2BBCB80 / C2BBC9D8 | 0 / 0, inherited |
| 15 | 18 and 20 | C2BBCC20 / C2BBCA78 | 4 / 0 |
| 16 | 19 | C2BBCCC0 / C2BBCB18 | 4 / 0 |

For both builders `job+7CC != 0` selects 4095 and midpoint 2048;
zero selects 255 and 128. The comparison flags survive to the branch
selecting 4 or 0. The first builder uses BFI to write bits 7:4 in
order 16,15,6; the second writes 16,6,15. These are **store orders**,
not data-flow links. The intervening LSR by 4 shifts the **command
word** to copy its nibble, not an image sample. Both update +58 and
+60 on all four records. Neither writes node 14's nibble in the
checked block. Its zero is an initial-state control, not a guarantee
against an earlier writer on reused backing.

The checker evaluates the two branches with +7CC set to 1 and 0
on the initial words. The positive control produces `40,00,40,40`
in node order 6,14,15,16; the negative control produces four zeros.
The equal limits but different nibble at 6 and 14 distinguish range
from this field. Nodes 15 and 16 distinguish a shared output
setting from a card-only switch. The initial terminal records for
7,17,18,19 all have byte +21 = 2. That initial value is not a
claim about the final HDMI format or a pixel read.

## Consumer boundary

The parser table selects the type-0A callback. Its checked body
uses the record pointer at entry +C, briefly rebased by +1C.
There is no direct +68 load or store through that pointer. With
parser argument byte +2 clear it skips a branch that would replace
both limits with 3FFF. It passes the record and size A0 to the
cache routine. The channel dispatcher selects a driver by entry +1;
all eight IDs 31–38 select the same function. The driver accesses
record +8C,+94,+98, then reloads the original pointer. The submitter
writes 1 then 0 to bank +14 and the **pointer** to bank +10.
The terminal packer separately takes bytes +20 and +21 into bits
6:4 and 11:8. Those are not the type-0A nibble.

**Supported:** the stock builders program a shared output parameter
that follows the wide flag. **Refuted:** only the card receives 4
in FHD job 9. **Open:** how IIP interprets it. The bounded static
path does not cover every indirect caller, actual channel assignment,
device fetch or a write of pixels. The first missing transition is
the device's interpretation of the posted record. A controlled
input with known low bits and independently observed output across
that field would distinguish truncation, rounding and other effects.
The [software word path](nikon-word-route.md#nikon-word-route)
does not establish this contract.

## Reproduction

Base `0d133578c1ac724df172418fe904578907249887` plus this
[checker](../../scripts/check_nikon_iip_nibble.py). Python 3.9.6,
Capstone 5.0.7 locally. No emulator or firmware execution.
Only the flag values are supplied for symbolic branch evaluation.
Both checks passed. A one-byte in-memory change at first builder
+360 failed the SHA-256 guard on each build.

```sh
.venv/bin/python scripts/check_nikon_iip_nibble.py C1.70 work/analysis/Z6_2_0170/eg1850_mas_01700.bin
.venv/bin/python scripts/check_nikon_iip_nibble.py C1.62 work/analysis/Z6_2_0162/eg1850_mas_0162a.bin
```

<details>
<summary>Evidence graph · FHD command field, not physical quantization</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-iip-nibble",
  "label":"FHD job 9 type-0A +68 field and command-pointer submission",
  "anchor":"nikon-iip-nibble",
  "runs":{
    "C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},
    "C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}
  },
  "scripts":["scripts/check_nikon_iip_nibble.py"],
  "conditions":"Static Thumb and initial RAM image, two job 9 builders, symbolic +7CC=1 and 0, type-0A parser and channel table.",
  "limits":"Initial records, not a live graph. No device read, pixel transform, physical precision or timing observation.",
  "nodes":[
    {"id":"object.nikon-iip-nibble-store","label":"First builder writes the field on node 16","space":"runtime-code","addresses":{"C1.70":"0x102BA754","C1.62":"0x102BA3A0"}},
    {"id":"object.nikon-iip-nibble-submit","label":"IIP command pointer store","space":"runtime-code","addresses":{"C1.70":"0x103C060C","C1.62":"0x103BF870"}},
    {"id":"claim.nikon-iip-nibble-shared","label":"Both job 9 builders select 4 or 0 on nodes 6,15,16 and leave node 14's initial nibble unchanged.","evidence":["static"],"hypothesis":"supported"},
    {"id":"claim.nikon-iip-nibble-card","label":"The wide job 9 field of 4 is exclusive to the card branch.","evidence":["static"],"hypothesis":"refuted"},
    {"id":"claim.nikon-iip-nibble-pointer","label":"The checked type-0A path posts the record pointer; its LSR operations copy command bits rather than shifting image samples.","evidence":["static"],"hypothesis":"supported"},
    {"id":"question.nikon-iip-nibble-quantization","label":"Does IIP use the field to narrow samples, and if so with what rounding and clipping?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.nikon-iip-nibble","depends_on","exp.nikon-route-scope"],
    ["claim.nikon-iip-nibble-shared","depends_on","object.nikon-iip-nibble-store"],
    ["claim.nikon-iip-nibble-card","depends_on","claim.nikon-iip-nibble-shared"],
    ["claim.nikon-iip-nibble-pointer","depends_on","object.nikon-iip-nibble-submit"],
    ["question.nikon-iip-nibble-quantization","depends_on","claim.nikon-iip-nibble-pointer"],
    ["question.nikon-iip-nibble-quantization","depends_on","question.nikon-word-route-precision"]
  ]
}
```

</details>
