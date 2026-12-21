<a id="nikon-raw-precision"></a>
# Does the wide W8 route preserve more precision?

**C1.70 PASS (exploratory); C1.62 PASS (decisive regression).** The wide route is a
real change in Nikon's *emulated firmware configuration*. An extra
1008 bytes of row stride is not an extra 1008 bytes of pixel writes,
a packed consumer, or a wider recorded sample. Physical packing remains
**open**. This experiment runs on the host; it launches no guest.

## Question and prediction

One explanation for 3024-byte pitch is a packed output with more bits
per sample. Another is that the **pinned model** takes the wider addresses
but still produces byte samples. If the modeled wide route has extra
precision, it must either write more than the narrow active row or
produce distinguishable values where the narrow route collapses them
with the same RAW and developer state. Compare actual write widths,
tight planes, and low-bit sensitivity; do not compare a MOV's request
setting with its output sample depth.

<a id="nikon-precision-observations"></a>
## Four different boundaries

| Boundary | Narrow | Wide |
| --- | --- | --- |
| #74 stock config/commit | flags 5, depth field 1, pool mode 10, W8 control `0x09000201` | flags 5, depth field 0, pool mode 11, W8 control `0x09010001` |
| W8 allocation/addressing | Y/C pitch 2016, C−Y 2,278,080 | Y/C pitch 3024, C−Y 3,417,120 |
| #74 model stores | 2014 bytes × 1130 Y rows; 2014 bytes × 565 interleaved C rows | Same callback lengths, different row starts |
| Pinned #54 one-shot IIP | Byte prefix, crop/scale bypassed in this fixture | Same byte prefix at the wider stride; setting the format bit does not unpack tail data |
| #74 closed card MOV | AVC SPS 1920×1080, 8-bit 4:2:0 | AVC SPS 1920×1080, 8-bit 4:2:0 |

Each #74 guest has 160 active W8 plane-pair stores (80 jobs × two
rings). The [#74 observation](../../patches/nikon-fidelity.patch) derives
the row counts from successful modeled bus writes of `d->w` bytes.
The model writes 3,413,730 payload bytes per pair, not
`pitch × 1695`. The unobserved part of each row is 2 or 1010 bytes
respectively. The host IIP row padding is filled with `0xa6` for the
test; this does not assert any actual DRAM padding value. IIP's stock
output destinations (including W1) are not identified with the
one-shot sink, which preserves the W8 raster and uses host addresses.
The separate JPEG consumer does not follow IIP.

Same-build pairs: `profile170` vs `prof8`; `profile162` vs
`sim8reg162`. Four matching source ordinals (4, 11, 26, 48) per
build have identical **whole RAW payloads and every tight Y and C
byte** despite the different W8 layouts. These are independent
guests, not one shared timestamp: C1.62 compares `after_wide` vs
`simultaneous`; C1.70 uses `after_wide` for both. The saved model
RAW chart repetitions do not prove live sensor identity. Each
fixture binds independently to its run log and its own FE/develop
epoch. The exact host crossover separately changes only
developer output row pitch at a fixed register dump and RAW, and
repeats this with each arm's registers at both pitches.

The independent `dev170`/`dev162` jobs each provide seven wide
fixtures, including FE 115 for the low-bit experiment. All seven
wide input pairs reproduce at both output pitches; the #74
coefficient perturbation and swapped-RAW counterchecks are rerun.
Only published IDRs 1, 46, 61 (C1.70) and 1, 31, 46, 61 (C1.62)
are joined by #74's scoped provenance. This does not claim that
the paired low-bit chart was recorded in the guest. The recorded
MOV strict clocks still **FAIL** (the C1.70 narrow guest −4.8 frames,
the other five −1.6); file closure and SPS depth are not timing
acceptance.

<a id="nikon-precision-controls"></a>
## Low-bit discriminator

The synthetic, non-neutral Bayer chart varies 224 values of the RAW12
upper eight-bit code across 2×2 blocks and differs across CFA sites.
Its separate low-bit arms flip each of RAW bits 0–3, leaving the upper
eight fixed; bit 8 is the coarse positive control. All 2,275,820
active input codes differ for each flip. Independent unpack verifies
the entire packed input including the crop. Both host pitches receive
the same input and the original build's FE 115 registers with only
output stream, addresses and pitch overridden. Callbacks assert
3040-byte RAW reads, actual 2014-byte output writes and pitched row
addresses; #54's host IIP asserts exact byte-span reads and writes.
The separate diagnostic source taps per-quad floating Y/C codes
immediately before `clamp8`; its final byte outputs must be identical
to the unmodified model at both pitches.

Identical counts on both builds and pitches:

| RAW bit flipped | Pre-clamp quads changed (each of Y/Cb/Cr) | W8 Y bytes changed / 2,275,820 | W8 interleaved C bytes changed / 1,137,910 |
| ---: | ---: | ---: | ---: |
| 0 | 568,955 | 192,904 | 60,907 |
| 1 | 568,955 | 345,244 | 93,933 |
| 2 | 568,955 | 568,508 | 170,095 |
| 3 | 568,955 | 731,076 | 274,197 |
| 8 (coarse control) | 538,470 | 1,594,740 | 957,580 |

Thus low RAW bits affect even the **8-bit** samples when they cross a
quantization boundary, but most byte positions for these flips still
collide. A distinguishable whole picture is not proof of higher output
bit depth. The actual modeled W8 stores and one-shot IIP output carry
the same byte differences with either pitch.

A lossless host AVC, using the IIP sink bytes explicitly as NV12,
requires full hash equality after decode for every 2014×1130 test
picture (6/6 distinct decoded frames on each build); both pitch arms
feed identical bytes to this diagnostic. This
uses neither the guest AVC encoder nor the guest 1920×1080 resize.
The real MOVs are checked separately via the recorded AVC SPS and
#74 IDR witnesses.

For a *negative control at a different boundary*, put a synthetic low
nibble region at offset 2016 in each wide W8 row and flip its low bit
while holding the active byte prefix fixed. This changes 1,137,910 Y
and 568,955 C input bytes, but neither byte-reading consumer changes.
A visible prefix substitution changes both. C1.70
also feeds a tightly interleaved paired-12 representation; its low-bit
mutation intrudes into the byte prefix and changes both outputs,
which is not a successful 12-bit unpack. A format-only toggle at
unchanged bytes does not change either tested consumer. The shim uses
direct host RAM, rebased source and destination, supplied one-shot
unit lists, model clocks and synthetic JPEG registers. No claim is
made that either packing candidate is Nikon's.

<a id="nikon-precision-limits"></a>
## Provenance and first missing transition

- [#74 — late REC and its developer fixtures](nikon-late-rec.md#nikon-late-pixels),
  checkout `fdbef4c`: original hash-checked guest logs, embedded and
  standalone masters, preserved initial files and final ledgers. The
  initial card image is not the final written card. Original logs and
  develop-dump manifest aggregates are pinned in the script. The dump
  digest list is formed by lexically sorted `filename SHA-256\n`
  lines. The two #74 observer ELF hashes are retained from the evidence;
  neither ELF is executed here.
- [#54 consumer](nikon-consumer.md), [packing footprints](nikon-documented-behavior.md#nikon-geometry)
  and [color replay](nikon-color-fidelity.md#nikon-color-cold-replay):
  reuse the IIP/JPEG shim, pre-existing narrow/wide packing controls and
  cold developer witness verification. Pinned upstream
  [qemu-expeed](https://github.com/abaeyens/qemu-expeed/tree/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu)
  `mipu_job_from_regs`, `mipu_model_develop`, IIP `ev_window` and
  JPEG `jpegco_run`; source/header hashes verified before compilation.
  One extra *diagnostic copy* observes values immediately before the
  byte clamp; it adds no model of the physical format.
- Nikon Thumb masters map at runtime `0x10020000`. Channel-8 commit
  observers are `0x103C02CE` / `0x103BF532` (C1.70 / C1.62),
  file offsets `0x3A02CE` / `0x39F532`. Master SHA-256 values
  are in the graph below. No new firmware execution is attributed
  to the host pitch crossover.

**First missing physical transition:** physical MIPU START → measured
DRAM bytes at a wide W8 write, including the complete active row and
the meaning of each field. That needs an independent validated
producer observation and consumer interpretation on a known input;
neither a stride, two byte-prefix consumers, synthetic packing,
nor AVC SPS identifies it. Physical W8 component order, precision
and internal 10-bit recording remain unverified. No hardware run is
authorized by this card.

## Replay privately

Host arm64, Python 3.9.6 / NumPy 2.0.2 / Unicorn 2.1.4, Apple clang 21,
FFmpeg 6.0/libx264 and pinned #54 libjpeg. In the commands `cap74` is the
original #74 `work` directory, `qemu` the local fixed source folder,
`iip` the pinned #54 model folder with its verified libjpeg, and
`m170` / `m162` the individual EG masters.

```sh
"$py" -B scripts/check_nikon_raw_precision.py C1.70 --master "$m170" \
  --captures "$cap74" --model "$qemu" --iip-model "$iip"
"$py" -B scripts/check_nikon_raw_precision.py C1.62 --master "$m162" \
  --captures "$cap74" --model "$qemu" --iip-model "$iip"
"$py" -B -m unittest discover -s tests -p test_nikon_raw_precision.py
"$py" -B scripts/research_graph.py validate
```

The two host checks, five targeted tests, and integrated graph schema/edge
validation with the three candidate files supplied in the file inventory passed.
The deterministic report SHA-256 values were
`f91be3d1eb4a535e91f41691149694d94078e442cb8fe65658ef9d4c74b5169b` (C1.70)
and `44d1f475676843a7216f28b5ef17653bc34e603f931a2f7762e6239aa11dd22f` (C1.62).

<details>
<summary>Evidence graph · configuration, stores, precision and consumer boundaries</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-raw-precision",
  "label":"Same RAW12 across narrow and wide W8 using #74 guests and host pitch crossover",
  "anchor":"nikon-raw-precision",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_raw_precision.py","scripts/check_nikon_late_rec.py","scripts/check_nikon_color_fidelity.py","scripts/check_nikon_consumer.py","scripts/movie_iip_model.py","scripts/nikon_codec.py"],
  "conditions":"Original #74 narrow/wide guests and separate active wide dumps; same RAW12 in the host pitch crossover. Independent byte-prefix IIP/JPEG controls and lossless 8-bit host AVC.",
  "limits":"Synthetic frontend and host charts; host W8 addresses and consumer lists substituted. No complete guest IDR attribution, physical DRAM/packing, internal 10-bit result or MOV clock pass.",
  "nodes":[
    {"id":"condition.nikon-precision-model","label":"Original #74 observations and pinned model replay with host RAW chart, pre-clamp diagnostic, byte consumers and separate host AVC."},
    {"id":"claim.nikon-precision-stores","label":"Four same-RAW12 guest pairs per build produce identical tight Y/C at distinct W8 pitches; actual modeled payload stays 2014 bytes per row.","anchor":"nikon-precision-observations","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-precision-pitch","label":"Increasing pitch alone adds distinguishable precision to the pinned W8 model on the tested RAW12 inputs.","anchor":"nikon-precision-controls","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"question.nikon-precision-physical","label":"Which fields does physical MIPU write and an independently validated consumer interpret on the wide path?","anchor":"nikon-precision-limits","hypothesis":"open","evidence":["unverified"]}
  ],
  "edges":[
    ["claim.nikon-precision-stores","depends_on","claim.nikon-late-retain"],
    ["claim.nikon-precision-stores","depends_on","claim.nikon-cold-develop-replay"],
    ["claim.nikon-precision-stores","limited_by","condition.nikon-precision-model"],
    ["claim.nikon-precision-pitch","depends_on","claim.nikon-consumer-bytes"],
    ["claim.nikon-precision-pitch","limited_by","condition.nikon-precision-model"],
    ["question.nikon-precision-physical","depends_on","question.nikon-consumer-physical"]
  ]
}
```
</details>
