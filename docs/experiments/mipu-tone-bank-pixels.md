# Which firmware RGB bank changes the model's Y/C samples?

## Question and prediction

The stock card-tone trace uploaded two banks per RGB channel. Does either bank
affect the image in the published MIPU developer, or does only the first one
reach its pixel arithmetic? The earlier address/write trace could not decide.
We chose color because both masters, their checked table provenance and the
standalone image model are available. The frame ownership test needs the
native producer of the address key.

Hold one ordinary card configuration and a small packed RAW12 target with
neutral and colored patches fixed. In the baseline load firmware ordinary RGB
tables into both banks. Replace only bank 0 with the three firmware tables
selected by the diagnostic wide-record path. As the negative control replace
only bank 1 instead. With both banks replaced the result must agree with the
bank that drives the computation. Restore ordinary banks to check determinism.
Compare both output planes byte for byte and the parsed jobs with their RGB
tone rows excluded. A changed bank 1 with unchanged pixels, and a changed bank
0 with changed pixels, discriminate the explanations.

This is a test of the published register parser and pixel developer. Firmware
provides the table values. The bench provides raw samples, geometry, plane
storage and any unsourced settings. It ends at the MIPU model's writes.

## Provenance and source comparison

The comparison uses the [two stock masters](mipu-avc-frame-identity.md#inputs-and-method)
and the hash-pinned host model below. Earlier exploratory notes are not
inputs. The [slot ownership replay](frontend-owner.md) is a separate
experiment; shared addresses alone cannot identify a frame.

**RAW slots — reviewed, transfer candidate.** The head of xioi's
`port/z7ii-storage-diagnostics` was `1b161125ebc66ec5cbcb8794e89c3878051abc1c`.
The two commits after our earlier `facd82d6` audit did not change the RAW worker,
hook or cited notes. In `rv_frontend_read` the IRQ and mask words are diagnostic.
It samples state, index, active address and tail, then samples the index again.
`rv_preview_read_slots` requires matching banks at `20069A50/60` and four
aligned, disjoint, in-range spans. `rv_preview_matches` checks state 3, the
index at `20069A74`, current base/tail, format, dimensions and pitch against
the live MIPU geometry. The notification sequence comes from the extension's
MIPU status-bit-`1000h` counter. `rv_preview_source` checks the event identity,
result and phase. At 2022 × 1138, pitch 3040, 30000/1001, sync starts at index
1 and status `18001700h`, with `18001000h` at other indices. Other modes require
four consecutive notices with a stable phase. The chosen source is the
previous slot, `(index + 3) & 3`. The current private slot must be free.
After DMA, a changed counter, frontend snapshot, source samples or sampled
signature rejects the copy. A retained counter suppresses repeated worker
processing. An additional IRQ can itself advance the counter. This checks
stability across the copy. Frontend reuse after a full turn still needs an
independent generation witness. [Source selection](https://github.com/xioi/z6iifw_patch/blob/1b161125ebc66ec5cbcb8794e89c3878051abc1c/z62_extensions/sdk/raw12_video.h#L167-L236) · [Worker and post-copy checks](https://github.com/xioi/z6iifw_patch/blob/1b161125ebc66ec5cbcb8794e89c3878051abc1c/z62_extensions/sdk/raw12_video.h#L1379-L1529) · [Hook and geometry](https://github.com/xioi/z6iifw_patch/blob/1b161125ebc66ec5cbcb8794e89c3878051abc1c/z62_extensions/sdk/raw12_hook_only.h#L162-L307)

**Checked here, `static` and `emulated`.** The original output-2 bank wrapper,
frontend callback and read helper were checked separately at
`1020C358/10239128/102092FA` on C1.70 and
`1020C354/10239068/102092F6` on C1.62. The stock helper reads the index
and bounds into a stack record. Its first byte comes from `20069870`, while
xioi's state predicate reads `20069A70`. After A/B/C/D/A the same address
matched a new descriptor in the stock pool. The private RAW copy feeding NEF,
the shared MIPU Y/C surface and the card's IIP output slot are distinct.
On physical C1.70, xioi reported 318 unique decoded frames over 323 timeline
positions. At position 318 a 2→3 index change rejected a copy even though
its sampled contents agreed. This observation is `hardware-reported` by xioi.
[Author's clip](https://github.com/xioi/z6iifw_patch/blob/1b161125ebc66ec5cbcb8794e89c3878051abc1c/docs/research-notes.md#L1027-L1029)

**Tone A/B — method used.** On C1.70 xioi used Arne Baeyens'
`abaeyens/qemu-expeed` with local instrumentation. The upstream repository defaults to `main`. Its xioi-documented pin is
`0d8476d245f95cf6bdbd3bddb360df2538417da1`. Two boots used the same
stock image, static virtual-sensor input `canoe.NEF`, default settings
and copies of the same card image. After `mipu_job_from_regs`, the author
replaced R/G/B with the same 205-knot model curve. Input was knot/32768
scaled by 0.18/0.088, output was clipped to ten-bit codes and scaled into
15-bit table units. Matrices, gains, RGB→YCC and SPS stayed fixed. Masking
the tone arrays preserved the other job bytes within each replacement.
One matching 1508 × 846 preview job agreed across boots. Its association
with a particular IDR and equivalence of all jobs across boots remain open.
[Experiment and formula](https://github.com/xioi/z6iifw_patch/blob/1b161125ebc66ec5cbcb8794e89c3878051abc1c/docs/research-notes.md#L106-L124) · [Upstream model pin](https://github.com/xioi/z6iifw_patch/blob/1b161125ebc66ec5cbcb8794e89c3878051abc1c/docs/third-party-repos.md#L43-L52)

xioi sampled the H.264 model **after reading** both planes of its first full
1920 × 1080 IDR, Y stride 1920, NV12 size 3,110,400. The reported counts
were 2,062,728/2,073,600 Y values and 893,756/1,036,800 chroma bytes changed.
The base encoder skips whole P pictures. The author observed stale or zero
later frames and removed the temporary instrumentation and plane dumps. Those
counts are external, model-only results. No physical continuous sequence,
native Nikon transfer, Rec.2020 conversion or ten-bit card stream follows
from this A/B. Our run uses the published model below and an independently
defined target. [Author's limits](https://github.com/xioi/z6iifw_patch/blob/1b161125ebc66ec5cbcb8794e89c3878051abc1c/docs/research-notes.md#L112-L124) · [IDR plane reads](https://github.com/abaeyens/qemu-expeed/blob/0d8476d245f95cf6bdbd3bddb360df2538417da1/qemu/expeed6_h264.c#L274-L310)

**Firmware reference rechecked.** With ordinary 4K/30p card inputs the prior
wide-record diagnostic changed one selector at `+7A`. Six 205-point RGB banks,
the four 257-point gain banks and the primary matrix matched the HDMI N-Log
reference. Ordinary mode `10h`, card precision fields 255/128, narrow Picture
Control set 1 and PPC samples 768/1024 persisted. In the actual HDMI fixture
the mode was `17h`, range 4095/2048, Picture Control set 3, PPC 2048/1536 and
there was no pending card frame. The ordinary primary matrix is Q10 identity.
The HDMI fixture coefficients were [951,322,−249], [−59,1511,−428],
[12,−253,1265]. Our bank-only experiment holds the ordinary matrix, gains,
range assumptions and RGB→YCC coefficients fixed. No HDMI profile or PPC
change is part of the treatment. Firmware source choice, the model's sample
scale and the precision of the recorded file are separate measurements.
[HDMI/card controls](../RESEARCH.md#profile-controls-on-the-shared-surface)

## Inputs and reproduction

**Model code used.** The reproducer compiles the three pinned, hash-checked
upstream files locally. The register parser and developer run unchanged under
their GPL-2.0-or-later license. The recorder and target are ours. The source
registry records paths and digests. The earlier WonderLantern key-tool is used
by the existing loader for the C1.62 retail input. Z30 parameter offsets,
NikonUnlock and Fly-beep-256's different QEMU implementation have no role in
this pixel path. Their reviewed scopes remain in the project research notes.
[Parser and developer](https://github.com/abaeyens/qemu-expeed/blob/0d8476d245f95cf6bdbd3bddb360df2538417da1/qemu/mipu_model.c) · [Source registry](../../work/vendor/sources.json) · [Related investigations](../RESEARCH.md#external-reports-and-documentation)

Run from the root with the existing analysis environment. Acquiring the upstream source files on a fresh machine needs a network. An existing checkout of the exact
upstream revision can be supplied as `--model-dir /path/to/qemu-expeed/qemu`.
The default source directory already contains the verified files on this machine.

```sh
work/.venv/bin/python -B scripts/check_tone_bank_pixels.py
python3 scripts/research_graph.py context claim.mipu-tone-bank0-pixels --build C1.70
python3 scripts/research_graph.py context claim.mipu-tone-bank0-pixels --build C1.62
```

For a fresh checkout, place the three files listed under
`work/vendor/qemu-expeed-tone/` in the registry into that directory, using the
pinned revision above. The probe accepts an extracted C1.62 master through
`--source-162` and a C1.70 master through `--master-170`. It builds its
executable in a temporary directory. Reproduction used Python 3.9.6,
Unicorn 2.1.4, Capstone 5.0.9, NumPy 2.0.2 and Apple clang 21 on arm64.
[Runner](../../scripts/check_tone_bank_pixels.py) · [Pixel tap](../../scripts/tone_bank_probe.c)

| Verified input or native Thumb PC | C1.70 | C1.62 |
| --- | --- | --- |
| Local input | Extracted EG master | CRC-validated member of stock retail package, package SHA-256 `cb0bef25b66a1cdc8a055897240d292fb4865ca432bac991aa3d777d7a6d0328` |
| EG master SHA-256 | `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` | `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` |
| RGB chooser / actual word store | `1036DD70 / 1036EBD2` | `1036D574 / 1036E3D6` |
| First ordinary pair / diagnostic six-table group | `11AD965A / 11C164AE` | `11AC0CCA / 11BFDB1E` |

ROM addresses and even Thumb PCs are runtime values. Subtract the EG load base
`0x10020000` for master file offsets. The source addresses come from the earlier
per-build producer reads. This harness supplies the original upload chooser
with a staged copy of 410 ROM bytes and two zero padding bytes as in the older
writer capture. It checks every packed payload digest and all 103 native word
stores per window on MIPU0. No remaining ROM halfword is read as padding, no
firmware bytes are altered and the earlier selector is not re-executed by
this short upload replay. The existing card-tone tests cover that selector.
[Build manifest](../../work/analysis/version_comparison.json)

The fixed target has eight 2×2 RGGB patches packed in 12 bits, four neutral
and four colored. Active input is 8 × 4 with 12 bytes per row and pitch 16.
The model widens RAW12 by four, divides RGB LUT output by 32768 and writes
32 Y and 16 interleaved Cb/Cr bytes. The harness checks every input row read,
every output address, byte count and plane write. It supplies neutral RGGB
gains, zero offsets, crop and memory, plus the measured ordinary primary
and output matrices, weights and four gain tables. MMIO is RAM-backed. All
other registers start at zero. There is no modeled IRQ, sensor clock, IIP or
encoder in this run.

<a id="mipu-tone-bank-result"></a>
## Observed results

| Build | Ordinary / restore | Only bank 0 | Only bank 1 | Both |
| --- | --- | --- | --- | --- |
| C1.70 | PASS, identical | 32/32 Y, 10/16 C changed | 0/32 Y, 0/16 C | identical to bank 0 |
| C1.62 | PASS, identical | 32/32 Y, 10/16 C changed | 0/32 Y, 0/16 C | identical to bank 0 |

Counts compare raw plane bytes against ordinary on the
same input. Bank 0 uses offsets `3900/3C40/3F80`, bank 1
`3AA0/3DE0/4120`. Changing each bank altered exactly 1,225 register bytes,
all within its own RGB windows. Changing both altered 2,450. Apart from the
three tone rows every byte of the parsed model job matched across the five
cases. SHA-256 of Y followed by C was
`08f1f29185c069a1af4aa90188d7ad072ba4457e736f779b619acdd6c7fdd4a8`
(ordinary, bank 1 only, restored) or
`804955abca4236a97d6d858c7e036f1c39c52da456b4daaa25fee494b3665925`
(bank 0, both). The runner asserts these outputs on each verified master.

**Supported, `static` and `emulated`.** The compiled developer reads the first
RGB window of each channel. Its modeled Y/C bytes respond to the firmware
tables in bank 0. In this model, bank 1 alone has no effect even after verified
writes. The active bank on silicon remains unknown. These pixels were measured
at the MIPU write callback. There is no observed same-frame path from these
writes through IIP to an AVC read. The separate group-0x20 source also remains
unmapped over `[0x13E80000,0x14000000)`, including footer `0x13FFFFFC` and
the halfword `0x13F4A0F0..0x13F4A0F1`. The two parser fragments in the newer
audit still end at parser RAM. This limits native recording admission.
[Frame and resource boundary](mipu-avc-frame-identity.md#eg-fragment-placement)

<a id="z30-isp-calibration-candidate"></a>
**External Z30 calibration candidate.** WonderLantern's [2026-12-07 calibration at `17bbc3691b7a4bdfb92a1f2c85195dc2600fc908`](https://github.com/WonderLantern/wonder-lantern-z30/blob/17bbc3691b7a4bdfb92a1f2c85195dc2600fc908/docs/lut-isp-calibration-plan.md#L96-L112) reports HDMI single-stage probes: quadrant-ordered HSL sectors, an approximate 1.25 E/F gain, and tone before stock Y2C in its model. A bank-0-only camera probe reportedly matched the prior tone result. These are author-attributed `hardware-reported` Z30 findings, not measurements on Z6 II. The latter ordering and active hardware bank remain open on C1.62 and C1.70; our qemu bank-0 pixel result above is a separate software-model observation, not confirmation of the Z30 physical claim.

<a id="frontend-generation-next"></a>
The [prepared-head experiment](frontend-owner.md#prepared-owner) now checks the frame assignment and delayed key. The original prediction follows.

**Next experiment at the time.** Trace the writer of `desc+0x34` through assignment at
`frame+0x68`. Delay the first A notification across A/B/C/D/A, repeat it
before a new publication, and distinguish the second A despite equal source
addresses. Require the original owner or explicit rejection for the old
notice and exactly one admission for the new one. This tests the missing
ownership link needed to attribute a tone setting to one recorded frame.

**Verification.** Both per-build probes passed, including their fixed pixel
digests, whole-register difference masks and non-tone job checks. The existing
MIPU surface replay passed 16 cases per build. Package dependencies, the
repository checker with native dependencies, all 16 unit tests, both CLI help
checks, graph validation and both per-build graph queries passed. The previous
card-tone, MIPU tone and frontend replays are identified under provenance.
This change adds the Python runner, its C probe and this card, and updates
the source registry, STATUS, RESEARCH, AGENTS and tracked-file allowlist.

<!-- research-graph -->
```json
{
  "id": "exp.mipu-tone-bank-pixels",
  "label": "Firmware RGB bank uploads and the standalone qemu-expeed MIPU plane writer",
  "anchor": "mipu-tone-bank-result",
  "runs": {
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}
  },
  "scripts": ["scripts/check_tone_bank_pixels.py", "scripts/analyze_frame_producer.py", "scripts/fw_inspect.py"],
  "conditions": "Same 8x4 RAW12 target and ordinary color coefficients. Original Thumb writer populates 6 RGB windows. Change bank 0 only, bank 1 only, both, then restore. Compare modeled Y and C and every non-tone byte of the parsed job.",
  "limits": "Pinned qemu-expeed MIPU model, MIPU0, synthetic geometry, RGGB gains and scene. Tap precedes IIP and AVC. Hardware bank selection and native frame generation remain unknown.",
  "nodes": [
    {"id":"claim.mipu-tone-bank0-pixels","label":"Bank 0 changes 32 of 32 Y and 10 of 16 C bytes at the model output. Bank 1 only equals ordinary despite 1225 register bytes changed. Both equals bank 0.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"object.mipu-rgb-chooser","label":"Original six-window RGB upload chooser","space":"runtime-code","addresses":{"C1.70":"0x1036DD70","C1.62":"0x1036D574"}},
    {"id":"condition.mipu-tone-probe","label":"The pixel tap is the public MIPU developer's memory write on one synthetic target with fixed non-tone fields."},
    {"id":"question.frontend-slot-owner","anchor":"frontend-generation-next","label":"Which native publication distinguishes the old and new RAW owners for a repeated slot address at frame+0x68?","evidence":["unverified"],"hypothesis":"open"},
    {"id":"question.tone-to-card-generation","anchor":"frontend-generation-next","label":"Which generation of a tone-configured RAW frame reaches the native card encoder pixel read?","evidence":["unverified"],"hypothesis":"open"},
    {"id":"question.z6-tone-hsl-order","anchor":"z30-isp-calibration-candidate","label":"Do stock Z6 II tone and Y2C order, HSL sector mapping and active hardware bank match the separately reported Z30 calibration?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["claim.mipu-tone-bank0-pixels","depends_on","object.mipu-rgb-chooser"],
    ["claim.mipu-tone-bank0-pixels","limited_by","condition.mipu-tone-probe"],
    ["question.frontend-slot-owner","depends_on","question.ready-head-publication"],
    ["question.tone-to-card-generation","depends_on","question.frontend-slot-owner"],
    ["question.tone-to-card-generation","depends_on","question.pixel-read"],
    ["question.z6-tone-hsl-order","depends_on","claim.mipu-tone-bank0-pixels"]
  ]
}
```
