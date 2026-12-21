<a id="nikon-intermediate"></a>
# MIPU intermediate: packed Bayer is not packed developed Y/C

**C1.70 PASS; C1.62 PASS (decisive regression).** The offline analysis
separates allocation, control fields, and actual modeled byte transfers.
The physical 12-bit intermediate format remains **open**.

## Question and prediction

Does the wider path identify the developed layout, or does it only
restrict it? A packed producer must change row transfer lengths and/or
what bytes carry the low bits; a matching consumer must read those
fields with the independently programmed Y/C steps. Test the detector
on an actual packed-copy path, then run it at both steps on the intact
developer. For the consumer, change only bytes beyond the active prefix
or its format bit; a low-bit mutation inside the prefix is a positive
control for the readback, not a 12-bit decode.

## Sources and scope

- **Hardware-reported:** Arne Baeyens, [qemu-expeed `docs/mipu.rst`](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/docs/mipu.rst#L28-L34),
  Z 6II: MIPU develops to 8 or 12 bits; he associates 12-bit MIPU
  with 10-bit HDMI and reports `3626×2038` as the highest observed 12-bit
  output. The cited text gives no per-build trace, row pitch, component
  order, or paired producer/consumer bytes. HDMI depth is not a DRAM layout.
- **Static:** upstream snapshot `663416a2eebf9ea67c6e4fd3bfe5e05606525975`
  (local detached checkout; branch not asserted):
  [`mipu_job_from_regs`, `mipu_model_develop` and `mipu_model_raw_out`](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/mipu_model.c),
  [`ev_window` and resamplers](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/iip_model.c),
  and [`hdmi_read` / `hdmi_write`](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_hdmi.c).
  The MIPU shim executes unmodified source; the HDMI peripheral models
  hot-plug register access rather than a pixel transmitter. Pin and input
  digests are validated locally; the IIP/H.264/JPEG fixtures used by the
  inherited configuration check verify their own source pins.
- **Emulated:** reuse the [stock geometry and MMIO replay](nikon-documented-behavior.md#nikon-layout),
  the [independent IIP/JPEG consumer check](nikon-consumer.md), and
  [#77’s same-RAW precision boundary](nikon-raw-precision.md#nikon-raw-precision).
  This card neither rebinds nor executes those original guest captures;
  it runs the original firmware constructor/port fragments on the host,
  plus independent probes of upstream model code.

<a id="nikon-intermediate-layout"></a>
## Independent configuration and geometry

| Original stock routine | C1.70 runtime (file offset) | C1.62 runtime (file offset) |
| --- | --- | --- |
| W8 read of dimension record | `0x103088E4` (`0x2E88E4`) | `0x103080AC` (`0x2E80AC`) |
| HDMI descriptor constructor | `0x10308EDA` (`0x2E8EDA`) | `0x103086A2` (`0x2E86A2`) |
| IIP channel-8 commit store | `0x103C02CE` (`0x3A02CE`) | `0x103BF532` (`0x39F532`) |

The little-endian Thumb masters are loaded at `0x10020000`. Original
mode 6/7 runs for the FHD W8 descriptor leave the active raster unchanged
and agree on both builds: W8/MIPU `OUT_PITCH` moves `2016 → 3024`, and the
firmware writes MIPU offsets `+404/+408/+410/+42C/+E14` as
`(1,1,1,3,0) → (2,0,0,2,1)`. These are producer-side configuration changes
beyond stride, not decoded physical bitfields. IIP W8 commits switch
`0x09000201 → 0x09010001`, with two programmed pitches and a relative C
pointer agreeing with the plane-pair descriptor. In a separate builder
replay, replacing format 2 with 0 at *fixed* wide pitches, tag, raster and
pointers changes only word 0 (`0x09010001 → 0x09000001`). Changing a
consumer register is not evidence that the DMA mechanism uses the bit.
The separate W1/card descriptor is narrow in both stock mode arms.

| Path and extent | Narrow Y/C step | Wide Y/C step | Wide C−Y |
| --- | ---: | ---: | ---: |
| Stock FHD route: W8 `2014×1130` | 2016 | 3024 | 3,417,120 |
| W8 with substituted *reported* dimension `3626×2038` | 3632 | 5440 | 11,086,720 |
| W8 with artificial odd dimensions `2027×1131` | 2032 | 3040 | 3,438,240 |
| HDMI descriptor `1920×1080` (`1920×1088` stored) | 1920 | 2880 | 3,389,696 |
| HDMI descriptor injected `1929×1089` (`1936×1152` stored) | 1936 | 2912 | 3,389,696 |

The reported-resolution row is only a counterfactual applying Z6ModKit’s
stock W8 constructor to those dimensions, **not** a discovered route,
port commit, allocation validation, or captured frame. W8 uses the
substituted dimension record, while HDMI steps use storage width and
its tested plane gap does not scale with the active height. Both report
separate Y/C bases, not a separately programmed third component in
these interfaces. A reader may still derive component addresses inside
the C region; two base addresses do not settle the planar question.

Candidate **minimum occupied bytes**, for one complete active row
(terminal padding not counted; C rows assume `W/2` Cb and `W/2` Cr
values when W is even):

| Candidate | 2014 at 3024 | 3626 at 5440 | Odd Y 2027 at 3040 |
| --- | ---: | ---: | ---: |
| Byte / tight packed10 | 2014 / 2518 | 3626 / 4533 | 2027 / 2534 |
| Tight packed12 | 3021 | 5439 | **3041** |
| Full two-sample groups of three bytes | 3021 | 5439 | **3042** |
| 8-bit prefix + tight low-nibble block | 3021 | 5439 | **3041** |
| 8-bit prefix + low nibbles starting at align16(W) | 3023 | **5445** | **3046** |
| Separate 12-bit Cb / Cr row segments; second begins at next byte / next 16-byte boundary | 3022 / **3031** | 5440 / 5440 | — |
| 16-bit container per sample | **4028** | **7252** | **4054** |

**Bold** exceeds the tested hypothetical step for that row arrangement.
The two even widths have the reverse fit for the aligned split-nibble
and aligned Cb/Cr examples. This rejects those *exact arrangements*
where they overrun, not all forms of separate components. Tight
bitstreams, full pairs at even widths, and tightly separated low bits
are still co-sized. Even shorter formats can leave padding. The odd
control tests an allocator arithmetic boundary; it is not legal-format
proof and the pinned developer drops the last odd row and sample.
Neither C span, chroma order, vertical subsampling nor inter-row bit
carry is inferred from this budget.

<a id="nikon-intermediate-controls"></a>
## Actual callbacks: positive and negative controls

| Width × height; source bits | Packed Bayer RAWOUT bytes per row | Developed bytes per Y or C row, at **both** pitches | Developed Y / C rows |
| --- | ---: | ---: | ---: |
| `2014×1130`, 12 | 3021 | 2014 | 1130 / 565 |
| `3626×2038`, 12 | 5439 | 3626 | 2038 / 1019 |
| `2027×1131`, 12 | 3041 | 2026 | 1130 / 565 |
| `2014×1130`, 14 (C1.70 diagnostic) | 3525 | 2014 | 1130 / 565 |

Host RAWOUT is the positive transfer-width control: its callback copies
exactly the packed Bayer input, honors different source/destination
steps and leaves out input padding. It is not a 12-bit Y/C producer.
The same untouched developer reads the supplied packed input, runs a
synthetic job and quantizes developed Y and interleaved Cb/Cr with
`clamp8`. Every row address and length is checked, and tight Y/C bytes
are identical after the pitch-only change. The two output pitches,
RAW/RAWOUT and Y/C addresses, packed chart, Bayer crop origin, and
synthetic color tables are supplied by the harness. They are not native
register captures or physical precision measurements.

Separately the unpatched IIP one-shot model receives eight synthetic
rows at the even widths, with unequal Y/C steps `3024/3040` and
`5440/5456`, respectively. The #54 shim verifies exactly the byte
prefix at each pitched read and exact sink bytes (8 Y and 4 C rows).
Flipping the synthetic split low-nibble tail or the format bit leaves
both planes unchanged. Interleaved packed12 puts some of that mutation
inside the prefix, so flipping it changes both outputs on both widths.
This verifies byte extraction across independently stepped planes,
**not** unpacking. That arm uses host addresses, a host resize-
bypass list and narrowed height. It is not joined to the preceding
MIPU callbacks; the 3626-wide IIP arm is not a firmware commit.
[#54](nikon-consumer.md) independently shows the byte prefix read by
JPEG in the earlier FHD fixture; no second JPEG run is attributed here.

<a id="nikon-intermediate-limits"></a>
## First missing transition and replay

First missing: **physical MIPU START → width-known developed DRAM
bytes**, with an independent validated reader accessing those bytes
and demonstrating which sample fields it consumes. A trace would need
non-neutral Cb/Cr and known low-bit contrasts, exact row addresses and
transfer widths, odd/even boundary behavior where valid, and padding
controls. No HDMI link, camera hardware, and no new guest capture or
movie is part of this test. Physical layout and internal high-bit-depth
recording stay open. The graph records a model limitation and resource
bounds, not a proposed packing implementation.

Run from the root with the pinned Python environment, the checked-out
upstream repository root (`upstream`), the local #54 source bundle with
its verified libjpeg (`consumer_model`) and the exact stock EG masters
(`m170`, `m162`). `consumer_model` can also be the pinned upstream
`qemu/` inputs in a local directory with the matching libjpeg added.

```sh
"$py" -B scripts/check_nikon_intermediate.py C1.70 --master "$m170" \
  --upstream "$upstream" --consumer-model "$consumer_model"
"$py" -B scripts/check_nikon_intermediate.py C1.62 --master "$m162" \
  --upstream "$upstream" --consumer-model "$consumer_model"
"$py" -B -m unittest discover -s tests -p test_nikon_intermediate.py
"$py" -B scripts/research_graph.py validate
```

Report SHA-256: C1.70 `7fb858b1d5d279e1c74f08190d2da4b84f2cd1e5ba66ab2d0eb2bcca7380be0f`;
C1.62 `bf7853bb7eb5a7c64347a4d3912c2380604870b0a5a26d702701d9ea46fe8479`.

<details>
<summary>Evidence graph · producer and consumer footprints</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-intermediate",
  "label":"Distinct RAWOUT, developed Y/C and IIP transfer footprints at stock and substituted widths",
  "anchor":"nikon-intermediate",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_intermediate.py","scripts/check_nikon_packing.py","scripts/check_nikon_consumer.py","scripts/movie_iip_model.py"],
  "conditions":"Original constructor and configuration fragments, separately injected dimensions, intact model with host RAW and color state, host IIP one-shot with asymmetric row steps and synthetic low-bit contrasts.",
  "limits":"Reported 3626x2038 was injected and was not observed on a native route here. No physical writes, independent physical unpacking, HDMI pixel transfer or internal recording proved.",
  "nodes":[
    {"id":"condition.nikon-intermediate-host","label":"Pinned upstream model callbacks and separate IIP one-shot; no new guest capture or physical transfer."},
    {"id":"claim.nikon-intermediate-bounds","label":"At an injected 3626-wide W8 descriptor the exact aligned nibble placement exceeds step 5440, while tight packed12 and tight split12 both fit; Cb/Cr row-segment bounds differ.","anchor":"nikon-intermediate-layout","hypothesis":"supported","evidence":["emulated","inferred"]},
    {"id":"claim.nikon-intermediate-byte-model","label":"The packed RAWOUT positive control transfers more bytes per row than the intact developer; independent IIP one-shot reads byte prefixes at unequal Y/C steps.","anchor":"nikon-intermediate-controls","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"question.nikon-intermediate-physical","label":"Which fields of physical developed Y/C are written at the wide MIPU output and consumed downstream?","anchor":"nikon-intermediate-limits","hypothesis":"open","evidence":["unverified"]}
  ],
  "edges":[
    ["claim.nikon-intermediate-bounds","depends_on","claim.nikon-widths"],
    ["claim.nikon-intermediate-byte-model","depends_on","claim.nikon-precision-stores"],
    ["claim.nikon-intermediate-byte-model","depends_on","claim.nikon-consumer-bytes"],
    ["claim.nikon-intermediate-byte-model","limited_by","condition.nikon-intermediate-host"],
    ["question.nikon-intermediate-physical","depends_on","question.nikon-precision-physical"]
  ]
}
```
</details>
