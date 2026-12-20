# Last PCM chunk in stock guest MOVs

<a id="nikon-pcm-tail"></a>
## Question and prediction

Does the [66-picture result](nikon-fidelity.md#nikon-rec-timing) predict
a fixed integer quantum across other durations and different numbers
of complete groups? Floor-to-eight predicts tails of 14,408 / 19,216 /
9,608 stereo PCM frames at 84 / 87 / 96 coded pictures on C1.70, and
19,216 at 72 on C1.62. A flat 1,600 per residual picture predicts
14,400 / 19,200 / 9,600 and 19,200. Do not repair the MOV or infer its
length from the final sync number.

Offline, stock little-endian Thumb masters at runtime base 0x10020000
(hashes below), pinned fidelity ELF
`bf7d0e2dd8a624f0c53dbf3acff18011e93f180e7bbe999e3fcdcf283a8de5ae`.
Each observation is an independent cold guest, unmarked FHD30,
10-bit request, Off, virtual card, synthetic HDMI HPD at 22 s, native
START and STOP. No forced lower OPEN. Check the original REC ledgers,
FAT copies, video and audio tracks and both decode paths per capture.
Compare within one master, binary, initial input set and observer.
Never assemble a movie from different runs.

<a id="nikon-pcm-counts"></a>
## Results

Measurement **PASS** for each build. Counts are coded pictures from
video stsz (not edit-list presentation) and stereo sample frames from
sowt, 16 bits per channel at 48 kHz. A full 15-picture group at
30000/1001 fps lasts exactly 24,024 PCM frames. Audio stsc and the
sample totals agree on each complete group and, if present, one tail.

| Remainder | C1.70 coded | C1.62 coded | Ideal tail | Stored | Stored − ideal | Exact clock |
| ---: | --- | --- | ---: | ---: | ---: | --- |
| 0 | 60, 75 | 75 | 0 | 0 | 0 | PASS |
| 3 | 63, 78, 93 | — | 4804.8 | 4800 | −4.8 | FAIL |
| 6 | 66, 96 | 66 | 9609.6 | 9608 | −1.6 | FAIL |
| 9 | 69, 84 | 69 | 14414.4 | 14408 | −6.4 | FAIL |
| 12 | 72, 87 | 72 | 19219.2 | 19216 | −3.2 | FAIL |

New runs include 84, 87 and 96, an independent 66 repeat (only one
66 counted), and C1.62 72. At 75, **81** non-ending AVC syncs were
observed on each build; at C1.70 60 there were 63. Neither counter
replaces a published sample count. At 96, 153,752 PCM frames are
stored: six full groups plus 9,608, not a drift per full group.

For each build separately, enumerate the positive divisors of the GCD
of the nonzero stored tails: every fixed positive integral quantum
must divide all of them. Use exact rational arithmetic on
`t = (coded % 15) × 1001 × 48000 / 30000`. Of the three zero-offset
families `q × round(t / q)`, **only floor with q = 8** matches. Ceiling
and nearest (ties up) have no solution. Flat 1,600 is refuted. Unit
controls include data favoring nearest or flat and reject mixed builds,
duplicate durations, one residual class and inconsistent clock reports.

This does **not** locate an instruction, distinguish eight stereo frames
from 32 bytes, or predict unobserved lengths and rates. A different
buffering policy could produce the same table. The clock validator
still reports **FAIL** on all 12 partial groups. No ZRV converter or
[ZRV synchronization correction](zrv-export-manifest.md#local-fix-for-the-dec-18-streaming-pcm-timeline)
participates. Next: identify the native final chunk length before the
sample-to-chunk entry and compare the requested and stored lengths.
The [native byte-mask follow-up](nikon-pcm-origin.md) now answers this
for stock PCM16 in the tested guest scope; this table remains the prior
numerical observation.

## Reproduce privately

Use the [cold fidelity recipe](nikon-fidelity.md#nikon-replay) with
`--arm late --observer rec --depth 10 --tone off`, no LAB markers,
one new folder and sibling log per schedule. Name folders below by
`--schedule` under separate build roots. Do not publish the captures.

```sh
"$py" scripts/check_nikon_rec.py "$b170/normal" --pcm-series \
  "$b170/cycle" "$b170/cycle_12" "$b170/stop_23" "$b170/stop_33" \
  "$b170/stop_63" "$b170/cycle_half" "$b170/stop_73" "$b170/stop_83" \
  "$b170/cycle_stop" "$b170/cycle_112"
"$py" scripts/check_nikon_rec.py "$b162/cycle_12" --pcm-series \
  "$b162/stop_23" "$b162/stop_33" "$b162/stop_63"
"$py" -m unittest discover -s tests -p test_nikon_rec.py
```

<!-- research-graph -->
```json
{
  "id":"exp.nikon-pcm-tail",
  "label":"Integral tail-quantizer controls for closed guest MOVs",
  "anchor":"nikon-pcm-tail",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_rec.py","scripts/w8_recorded_mov.py","scripts/run_nikon_ddc.py"],
  "conditions":"Independent late-HPD stock rec guests, Off FHD30, closed MOVs, stereo 48 kHz. Group lengths from published track tables.",
  "limits":"Integer zero-offset quantizers only. No native sizing site, hardware or host ZRV conclusion. Strict clock FAIL for partial groups.",
  "nodes":[
    {"id":"claim.nikon-pcm-eight","label":"Within integral floor, ceiling and half-up families, only floor to eight PCM frames fits the observed final chunks.","anchor":"nikon-pcm-counts","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-pcm-flat","label":"All observed partial MOV chunks store exactly 1600 stereo frames per residual coded picture.","anchor":"nikon-pcm-counts","hypothesis":"refuted","evidence":["emulated"]}
  ],
  "edges":[
    ["claim.nikon-pcm-eight","depends_on","claim.nikon-cold-file"],
    ["claim.nikon-pcm-eight","depends_on","claim.nikon-cycle-exact"],
    ["claim.nikon-pcm-flat","depends_on","claim.nikon-cold-file"],
    ["claim.nikon-pcm-eight","depends_on","question.nikon-cycle-clock"]
  ]
}
```
