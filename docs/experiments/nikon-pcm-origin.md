# Native sizing of the last MOV PCM chunk

<a id="nikon-pcm-origin"></a>
## Question and prediction

The [duration series](nikon-pcm-tail.md#nikon-pcm-counts) could not
distinguish eight stereo frames from 32 bytes. Trace the stock PCM
writer from its requested length to the file. The discriminating
prediction is that the **oversize** branch masks a byte count and then
divides by four; an offer of 4,004 bytes that already fits should pass
without quantization to eight frames. An oversized offer with only
seven frames of budget left should submit nothing.

<a id="nikon-pcm-byte-mask"></a>
## Original code and bounded controls

Little-endian EG Thumb master loaded at `0x10020000`. Below are
**runtime** PCs; subtract `0x10020000` for master file offsets.

| Site | C1.70 | C1.62 |
| --- | --- | --- |
| Target frame-count helper | `0x104a7906` | `0x104a6a36` |
| Picture count divided by group size | `0x104a7928` | `0x104a6a58` |
| Complete-group multiply / partial-group numerator | `0x104a795a` / `0x104a7932` | `0x104a6a8a` / `0x104a6a62` |
| Compare offered frames + already submitted frames with target | `0x104a7a0c` | `0x104a6b3c` |
| Mask low five bits of remaining **bytes** | `0x104a7a1c` | `0x104a6b4c` |
| Submit fixed PCM unit and frame count | `0x104a7a3c` | `0x104a6b6c` |

The native helper reads coded picture count, video timescale, tick
step and group size. With a partial group, its integer division is
`(pictures × step × 48000) / scale`, truncated to a whole frame.
At exact group multiples, the helper instead multiplies the number of
groups by 24,024 when the step is 1,001, or 23,040 otherwise. Those
constants are not evidence that every other configuration is supported.
At `104A7936 / 104A6A66` the partial path uses `MOVW R6,#0xBB80`;
at the subsequent `UMULL` the observed R6 is 48,000 on each master.
It does not read a selectable audio rate there. Changing the video
clock is not a test of 44.1 or 96 kHz PCM.

If the offer exceeds the remaining budget and the target has not
already been reached, the writer computes `bytes = (target − already) << 2`,
then `bic r4,r0,#0x1f`. It rejects values below 32 bytes.
An offer that fits bypasses the mask. The descriptor at the call is
`{source, 4, 0, bytes >> 2}`; the writer adds that count to its
already-submitted field. The submission wrapper copies the four words
to a file-worker message; the complete downstream call chain was not
walked in this experiment.

Capstone/Unicorn **PASS** on each master. The replay starts at the
PCM-only branch after the source descriptor copy; it injects the input
stack slots, writer counters, clock and synthetic file selector. It
executes the original target helper (including division) and stops at
the untouched submit or skip site. There are no replacement functions,
no actual PCM mapped, no filesystem peripheral and no output movie.

Acceptance correction: the first isolated fixture put the group size
at clock offset `+0x14` instead of the native `ldrh …,#0x12`. Its
complete-group cases accidentally agreed with the partial formula.
The corrected fixture writes `+0x12` and checks the live divisor at
`udiv` and which of the two helper branches executed. A synthetic
24,000/1,000 clock with 24 pictures and group size 12 explicitly
distinguishes the native 46,080 from the partial-formula 48,000. It
does not assert that this clock is a supported recording profile.
Restoring only the old `+0x14` offset fails the divisor check on both
masters.

Controls on both builds:

| Input | Stock outcome |
| --- | --- |
| 84 pictures, target 134,534; 120,120 prior; offer 96,096 B | 57,656 B budget → 57,632 B → 14,408 frames |
| 75 pictures, complete-group offer | 96,096 B → 24,024 frames; mask not reached |
| 84 pictures, offer 4,004 B and enough budget | **1,001 frames**; mask not reached |
| 7 frames of remaining budget, oversized offer | 28 B → 0 B; no submit |
| Already at target | no submit, mask not reached |
| 25 fps clock, 27 pictures and 46,080 prior | 23,040 B target remainder → 5,760 frames |
| 25 fps clock, 24 pictures and 23,040 prior | 92,160 B offer → 23,040 frames; mask not reached |
| Synthetic 50,000/1,000, 26 pictures after 24,000 audio frames | partial target 24,960 → 960 frames |
| Synthetic 60,000/1,001, 33 pictures after 24,024 audio frames | partial target 26,426 → 2,400 frames |
| Synthetic 24,000/1,000 clock, 24 pictures, group size 12 | complete branch target **46,080**, not 48,000 |

<a id="nikon-pcm-closed-join"></a>
## Same-guest capture and file

Unmodified fidelity ELF `bf7d0e2dd8a624f0c53dbf3acff18011e93f180e7bbe999e3fcdcf283a8de5ae`,
with two extra read-only GDB hardware breakpoints. Model scene,
encoder and synthetic XQD. 30p uses the REC observer with late HPD
at 22 s, 10-bit request, Off. 25p uses the original saved defaults
without a sink and the stock card observer (no REC-specific stops). No forced OPEN, guest writes by the observer or
stubs in the sizing branch. The guest publishes the file on the same
FAT image; the audit independently follows both FAT copies, decodes the
movie, and compares each native descriptor's frame count and payload
hash to the extent given by that movie's `stsc` and `stco`/`co64`.

| Build and schedule | Coded pictures | Already → target | Last offer → submitted bytes | Last stored frames | Strict clock |
| --- | ---: | --- | --- | ---: | --- |
| C1.70 30p `stop_73` | 84 | 120,120 → 134,534 | 96,096 → 57,632 | 14,408 | FAIL (−6.4 frames) |
| C1.62 30p `stop_33` | 72 | 96,096 → 115,315 | 96,096 → 76,864 | 19,216 | FAIL (−3.2 frames) |
| C1.70 25p `normal` | 51 | 92,160 → 97,920 | 92,160 → 23,040 | 5,760 | PASS (0) |
| C1.62 25p `normal` | 51 | 92,160 → 97,920 | 92,160 → 23,040 | 5,760 | PASS (0) |

At 30p, the complete-group offers passed unchanged and their chunks
matched too: six descriptor/file pairs on C1.70 and five on C1.62;
PCM sizing and host verification **PASS**. Cold GDB reads the correct
`+0x12` halfword separately from the isolated fixture; all eleven
comparison records read group size 15 and the corrected replay
does not change any descriptor/file result. All initial input hashes
equal those of the corresponding captures without PCM breakpoints for
each build. The C1.70 MOV is not byte-identical to that earlier guest;
the count of distinct IDR pixels changes from three to four. Only
same-guest descriptor/file joins are used. C1.62 MOV is identical.

At 25p **both new guests** independently pass the original upper
request, START/STOP and closure sequence, FAT readback and all five
descriptor/chunk pairs. All ten compare events show group 12. The
92,160-byte last offer exceeds the 23,040-byte budget. This budget is
already 32-byte aligned; the zero clock error does not disprove the mask.

Separate earlier no-sink FHD25 files (`expanded/record` and
`expanded62/record`, in the
[cold baseline](nikon-documented-behavior.md#nikon-board)) contain
51 coded pictures, groups of 12, four 23,040-frame chunks and a
5,760-frame tail. This agrees with the 25 fps stock arithmetic;
those files provide no sizing-PC witness.

One fresh C1.70 late-HPD contrast changed only saved C02 from 4 to 5
(only the initial flash hash changed). Both button presses and the
ready slot were observed, but no typed REC key, intent, START, PCM
trace or MOV followed. The same negative also occurs at `rec_late`
(26/29 s), at `stop_73` without HPD, and at `normal` with the original
25p defaults and no sink. Host PASS, PCM **BLOCKED** before observed
intent for those four REC-observer runs, not a measured audio error.

The last negative and the successful C1.70 25p stock run have the
same ten initial hashes, model, master, settings and keys. Removing the
extra REC/DDC observer while retaining the two PCM sites changes the
outcome. This is an observer-sensitive contrast, not a claim that 25p
requires a particular HDMI state. Do not join the two guests' events.

The byte-mask hypothesis is **supported** on this stock PCM16 path;
unconditional eight-frame flooring is **refuted**. Exact audio/video
duration is still false for the 30p partial controls. All observed PCM
payload hashes match all-zero buffers of their respective lengths.
This tests payload extent, not physical microphone timing or identity
of individual audio generations. No different audio sample rate, PCM
width/channel count, AAC path, hardware, or host ZRV conversion is
claimed. Next gap: which upstream producer owns the offered PCM buffer
and its length before the writer clips it?

## Reproduce privately

Reuse the [fidelity recipe](nikon-fidelity.md#nikon-replay) and the
network-disabled, read-only master/vendor mounts. Substitute the
capture command in that container; redirect stdout/stderr to the
sibling log. Separately run the isolated replay and cold audit on the
host with the repository's pinned analysis environment and FFmpeg.

```sh
python3 scripts/check_nikon_pcm_origin.py capture C1.70 "$m170" "$vendor" "$out170/replay" --schedule stop_73
python3 scripts/check_nikon_pcm_origin.py capture C1.62 "$m162" "$vendor" "$out162/replay" --schedule stop_33
"$py" scripts/check_nikon_pcm_origin.py isolated C1.70 "$m170"
"$py" scripts/check_nikon_pcm_origin.py isolated C1.62 "$m162"
"$py" scripts/check_nikon_pcm_origin.py audit "$out170/replay" "$out170.log" --baseline-fixture "$old170/replay/fixture.json"
"$py" scripts/check_nikon_pcm_origin.py audit "$out162/replay" "$out162.log" --baseline-fixture "$old162/replay/fixture.json"
"$py" -m unittest discover -s tests -p test_nikon_pcm_origin.py
```

For each 25p guest use a fresh output directory. Add these arguments
in place of the 30p schedule above:

- Both builds: `--fps 25 --schedule normal --arm low --defaults --stock`.
  Omit `--stock` for the C1.70 REC-observer negative with identical inputs.
- Additional C1.70 REC negatives: `--fps 25 --schedule stop_73`,
  the same with `--arm low`, or `--fps 25 --schedule rec_late`.
- Audit a blocked REC guest with `audit "$out/replay" "$out.log" --expect-no-key`.
  On the closed C1.70 25p audit add `--blocked-control "$blocked"` for
  the paired negative above. The stock path retains the normal card
  events, not the extra REC ledger. A failed key control cannot supply
  missing fields to a successful guest.

The first exploratory C1.70 30p launcher omitted the final fixture
echo. A new complete capture with the published wrapper independently
reproduced the movie and full audit. Only the complete capture is
needed for the reported C1.70 join.

The optional baseline arguments are the corresponding previous
`stop_73` and `stop_33` capture fixtures. No captures, PCM logs,
masters or images are included in the repository.

<!-- research-graph -->
```json
{
  "id":"exp.nikon-pcm-origin",
  "label":"Native byte limit on the last stock PCM MOV chunk",
  "anchor":"nikon-pcm-origin",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_pcm_origin.py","scripts/run_nikon_ddc.py","scripts/check_nikon_rec.py","scripts/check_nikon_fidelity.py","scripts/w8_recorded_mov.py"],
  "conditions":"Isolated original PCM16 branch and same-guest QEMU GDB descriptor, FAT and MOV joins; C1.70 primary, C1.62 decisive regression.",
  "limits":"Synthetic board and content; no different audio rates or sample widths, physical timing, or earlier PCM descriptor producer. Exact 30p audio/video clock still FAIL for both tails.",
  "nodes":[
    {"id":"object.nikon-pcm-byte-mask","label":"Original 32-byte floor at oversized PCM offer","anchor":"nikon-pcm-byte-mask","space":"runtime-code","addresses":{"C1.70":"0x104a7a1c","C1.62":"0x104a6b4c"}},
    {"id":"object.nikon-pcm-submit","label":"Original PCM descriptor submit call","anchor":"nikon-pcm-byte-mask","space":"runtime-code","addresses":{"C1.70":"0x104a7a3c","C1.62":"0x104a6b6c"}},
    {"id":"claim.nikon-pcm-byte-mask","label":"Only an oversized PCM16 offer is clipped to a 32-byte budget boundary; its four-byte units reach the same-guest stock MOV.","anchor":"nikon-pcm-closed-join","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-pcm-unconditional-eight","label":"Every offered PCM16 chunk is rounded down to eight stereo frames.","anchor":"nikon-pcm-byte-mask","evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-pcm-25","label":"Original no-sink 25p stock observer: 51 coded pictures, last 5760 frames; five PCM descriptors match five MOV chunks and the clock is exact.","anchor":"nikon-pcm-closed-join","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-pcm-observer","label":"With identical 25p inputs, adding REC/DDC stops preserves the successful stock sizing run.","anchor":"nikon-pcm-closed-join","builds":["C1.70"],"evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-pcm-offer","label":"Which upstream PCM buffer producer supplies the writer's offered length?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.nikon-pcm-byte-mask","supports","question.nikon-cycle-clock"],
    ["claim.nikon-pcm-byte-mask","supports","claim.nikon-pcm-eight"],
    ["claim.nikon-pcm-byte-mask","depends_on","object.nikon-pcm-byte-mask"],
    ["claim.nikon-pcm-byte-mask","depends_on","object.nikon-pcm-submit"],
    ["claim.nikon-pcm-25","depends_on","claim.nikon-pcm-byte-mask"],
    ["claim.nikon-pcm-observer","depends_on","claim.nikon-pcm-25"],
    ["question.nikon-pcm-offer","depends_on","claim.nikon-pcm-byte-mask"]
  ]
}
```
