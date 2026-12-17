# Why 46 P pictures repeat in the 51-sample MOV

17 December 2026 · [Observations](avc-skip-model.json) ·
[Replay](../../scripts/check_avc_skip_model.py) ·
[Negative tests](../../tests/test_avc_skip_model.py)

<a id="skip-question"></a>
## Question and prediction

Can the pinned AVC model encode changing P pictures? If so, changing
every non-IDR surface should trigger input reads or change a coded
picture. A fixed skip generator predicts **no such reads** and
**byte-identical output**, even with 51 different surfaces. Changing
one IDR input must still change its own access unit (AU). Vary the GOP
separately. Do not equate programmed pointers, successful reads, codec
outputs, published samples and visible pictures.

**C1.70 PASS · C1.62 decisive controls PASS.** The changing-P hypothesis
is **refuted for this model**. The earlier [60-picture experiment](avc-stop-pending.md#avc-pixel-movie)
already saw no new P reads. This checks the 25p case independently,
including the origin of the GOP and every published P sample. No new
full-system boot or physical result.

<a id="skip-stock"></a>
## Stock preset vs model rule

Base `fecdbb97563d5ed1d241bc97895e6ab6e9f64805`. Use the original
[EG masters and extraction provenance](mipu-avc-frame-identity.md#inputs-and-method).
The two SHA-256 identities in the linked JSON are checked before running ARM/Thumb
code. Runtime addresses in hex; subtract load base `10020000` for image
file offsets, **not** for MMIO or RAM.

In a separate bounded Unicorn replay, supply a lower OPEN preset and six
distinct Full HD descriptors to the [stock service](../../scripts/trace_avc_service.py).
Reuse [the existing fixture](avc-stop-pending.md#avc-pixel-movie):
modeled memory, power IRQ, tasks, timer turns and lock/cache services.
No writer, host MMIO write, fabricated picture command, status injection
or codec timer fire. Observe the 32-byte ROM copy, live config and
[actual register writes](../../scripts/avc_pixel_request.py).
The first five submissions write no AVC registers. The sixth reaches
the first driver wait and writes `24070000+E10` once.

| Observation | C1.70 | C1.62 |
| --- | --- | --- |
| Preset copy PC / register store PC | `10523E22 / 1051F25C` | `105204C6 / 1051B900` |
| (1,3,0) ROM, 1920×1080 at 25000/1000 | `1091D794` | `1091AC14` |
| (1,2,0) ROM, 1920×1080 at 30000/1001 | `1091D754` | `1091ABD4` |
| Live config RAM | `C1D41C4C` | `C1D3F1CC` |
| Config group → register, first / second preset | 12 → `200C` / 15 → `200F` | 12 → `200C` / 15 → `200F` |

Both presets have ordering field 3. In both runs per build, indexed
pairs starting at hex `00,04,08,20,24,28` contain submissions **3,1,2,6,4,5**.
This is a programmed order, not a measured generation lag. The first
preset is sufficient for the observed cadence; it is **not** a trace of
the exact preset tuple or high bits in the old full-system runs.

`static` — Arne Baeyens, qemu-expeed main
[663416a2eebf9ea67c6e4fd3bfe5e05606525975](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_h264.c#L190-L316),
source SHA-256 `2bc03759342dda93cb8a76b722826ebbc44c2b14f91f6176d3c760420db0d4d1`.
`expeed6_h264_encode_frame` masks the register to 12 bits, substitutes
30 for zero, and computes `k = frames % GOP` before incrementing.
Only `k=0` takes the Y/C read path (if both addresses are nonzero)
and emits an I_PCM IDR. Otherwise `h264_slice_rbsp` emits a non-reference
P slice with one skip run of **120 × 68 = 8,160** coded macroblocks and
returns. No search for motion, comparison with previous pixels or
residual coding. The [guest observation patch](../../patches/iip-663416a2-bars.patch)
logs the IDR reads and provides a separate first-clock option; it
does not add P coding.

<a id="skip-bench"></a>
## Independent changing-surface bench

`emulated` — Compile the unchanged pinned core with the
[existing SHA-checked adapter](../../scripts/avc_pixel_model.py) and
[host shim](../../scripts/avc_pixel_probe.c). Here **no Nikon code runs**.
Supply six rotating Y/C pairs in Unicorn RAM, single nonwrapping output
bank and descriptor ring, host `+440=1` and 51 explicit timer callbacks
(40 ms synthetic period, no boundary or command shim). The pair for
each callback gets new bytes immediately beforehand. For ordinal
`n=1..51`, fill 1920×1080 Y with `16+n` and half-height interleaved C
with `72+n,190−n`; changed positions use `n+51`. Read back RAM before
the callback. Separately verify **all** model DMA addresses, lengths
and hashes, NAL descriptors and syntax, visible Y/C and the ordered
FFmpeg decode. Repeated P headers may differ in POC; count pixels,
not distinct compressed packets.

| Control (51 distinct input pictures each) | Y/C reads = IDR positions | Full skips | Distinct decoded |
| --- | --- | ---: | ---: |
| `200C`, baseline | 1,13,25,37,49 | 46 | 5 |
| Change all 46 P inputs | same; **all 51 AUs identical to baseline** | 46 | 5 |
| Change only input 13 | same; **only AU 13 differs** | 46 | 5 |
| Same baseline pixels, `200F` | 1,16,31,46 | 47 | 4 |
| Same baseline pixels, `2000` | 1,31 | 49 | 2 |

**Host diagnostic only.** Feed the same 51 pre-callback RAM snapshots
to lossless libx264 (QP 0, GOP 12, scene cuts and B pictures disabled).
FFprobe reports five key I pictures and 46 P pictures; FFmpeg returns
**51 distinct pictures**, each matching the source Y, Cb and Cr. This
tests the surfaces and decoder, not Nikon prediction, bitrate, color
science or real-time performance. The control does not feed any guest.
The JSON sequence digest hashes the ordered concatenation of lowercase
hex SHA-256 values of planar 8-bit Y/Cb/Cr pictures.

<a id="skip-file"></a>
## What was actually published and displayed?

1. **Input freshness.** Re-read the [#50 direct and control captures](avc-w8-unshifted.md#unshifted-result)
   separately, including the stock image hash in each flash, observed
   writes/reads and decoded IDR marks. C1.70 has five marked images;
   C1.62 has an older image then four zero IDRs (**two** distinct
   images). Neither guest demonstrates 51 fresh AVC reads.
2. **Coding.** In both MOVs, all **46/46** length-prefixed AUD+VCL P
   samples match the independent synthetic output **byte for byte at
   the same ordinals**, despite different source images. Within 51
   samples, GOP 12 gives `1 + floor(50/12) = 5` IDRs. The model fixes
   the other 46 as skips; they cannot diagnose upstream staleness.
3. **Publication.** Both FAT copies and each file chain match the
   extracted MOV. The 51 samples count **published** results, not
   necessarily all generated AUs. The separate [#44 STOP controls](avc-w8-finalization.md#final-result)
   were rechecked from callback bytes through native bundles, writer
   and media. Four groups of 12 plus 2 staged results give 50 → 48;
   plus 5 give 53 → 51 (one complete triple). This explains those
   traces, **not** the unobserved callback total in #50.
4. **Decode.** In both #50 files FFmpeg matches the native MOV parser:
   51 pictures ignoring edits, 50 presented. The edit starts at
   1000/25000 s, excluding **sample 1**, not 51. Picture 2 still
   references IDR 1. Composition runs cover only 17/51 and the edit
   extends 1000 ticks past the media. **FAIL** for complete timing
   and one new image per sample; no claim of valid A/V sync.

Next: bind the six indexed stores and their refill order to actual
surface generations before any encoding decision. Audit changing
inputs there, **not** by counting P skips. Physical codec behavior,
hardware safety and effective N-Log are outside this result.

## Reproduction

macOS arm64, Python 3.9.6, pinned dependencies (Unicorn 2.1.4),
Apple clang 21.0.0, FFmpeg 6.0 with libx264 and FFprobe 4.4-tessus. No network or
camera. Public checks do not compile or decode. For the private run
supply the pinned upstream source, exact extracted masters, the
[original pair root](avc-w8-unshifted.md#unshifted-replay) and
[separate tail captures](avc-w8-finalization.md#final-replay).

```sh
"$py" scripts/check_avc_skip_model.py
"$py" -m unittest discover -s tests -p test_avc_skip_model.py
# Synthetic core + independent software encoder only:
"$py" scripts/check_avc_skip_model.py --model "$h264"
# Native setup + recorded guest evidence (omit --master-162 for discovery):
"$py" scripts/check_avc_skip_model.py --model "$h264" --pair "$pair" \
  --master-170 "$master170" --master-162 "$master162"
"$py" scripts/check_w8_finalization.py --root "$tails"
```

Append `--json` to inspect observations rather than updating a
reference implicitly. The public witness tests relationships only.

<details>
<summary>Evidence graph — codec limit and GOP</summary>

<!-- research-graph -->
```json
{
  "id":"exp.avc-skip-model",
  "label":"Stock GOP setup, changing-surface codec controls and published P samples",
  "anchor":"skip-question",
  "runs":{
    "C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},
    "C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}
  },
  "scripts":["scripts/check_avc_skip_model.py","scripts/avc_pixel_model.py","scripts/avc_pixel_request.py","scripts/avc_pixel_planes.py","scripts/avc_output_source.py","scripts/check_avc_output.py","scripts/check_avc_pixels.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/check_w8_unshifted.py","scripts/check_w8_finalization.py","scripts/check_w8_full_movie.py","scripts/w8_recorded_mov.py"],
  "conditions":"Two stock lower OPEN presets through six submissions. Separate SHA-pinned synthetic core and lossless libx264. Re-read direct/control guest MOVs and distinct STOP records.",
  "limits":"Not one continuous trace. No actual preset observation in the old full guests, no all-frame freshness, physical codec, timing or color claim.",
  "nodes":[
    {"id":"object.avc-skip-gop","label":"GOP register written by the lower driver; model masks to 12 bits","anchor":"skip-stock","space":"mmio","addresses":{"C1.70":"0x24070E10","C1.62":"0x24070E10"}},
    {"id":"claim.avc-skip-presets","label":"In bounded stock OPEN, the two FHD presets give 0x200C and 0x200F on submission six; the six programmed pairs hold 3,1,2,6,4,5.","anchor":"skip-stock","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-skip-changing-p","label":"The pinned model can encode changed pixels in P pictures. Instead all 46 P-input changes leave every AU identical; changing IDR input 13 changes AU 13.","anchor":"skip-bench","evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"claim.avc-skip-published","label":"All 46 P samples in each selected MOV equal the independent GOP-12 control in ordinal order. Edit exclusion of sample 1 gives 50 presented pictures.","anchor":"skip-file","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"condition.avc-skip-separate","label":"Native setup, synthetic codec and existing guest media are separate runs. libx264 is diagnostic only.","anchor":"skip-question"},
    {"id":"question.avc-skip-refill","label":"Which generation occupies each programmed pair at refill and at subsequent turns, including turns the codec does not read?","anchor":"skip-file","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.avc-skip-model","depends_on","exp.avc-pixel-movie"],
    ["exp.avc-skip-model","depends_on","exp.avc-w8-unshifted"],
    ["exp.avc-skip-model","depends_on","exp.avc-w8-finalization"],
    ["claim.avc-skip-presets","depends_on","object.avc-skip-gop"],
    ["claim.avc-skip-changing-p","depends_on","claim.avc-pixel-idr"],
    ["claim.avc-skip-published","limited_by","condition.avc-skip-separate"],
    ["question.avc-skip-refill","depends_on","claim.avc-skip-presets"]
  ]
}
```

</details>
