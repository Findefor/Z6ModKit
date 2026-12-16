# Which pixels reach a closed guest movie?

16 December 2026 · Z6 II C1.70 only · [Reduced witnesses](avc-w8-pixel-audit.json)
· [Control path and disk](avc-w8-full-movie.md) · [Decision](../STATUS.md)

<a id="bar-question"></a>
## Question and predictions

A fresh completion and even a changed MOV hash need not mean new
pixels. Does AVC actually read W3, or another window? If it reads
**before** its matching output is written, the next successful write
to the same Y/C pair should differ from the coded picture. Shifting
only the first model codec clock across that boundary should reverse
the order. Inverting the scene code should then invert the recovered
marks. Independent question within these runs: does loading the
saved log request select the effective log profile?

<a id="bar-fixture"></a>
## Inputs and method

Base [#39](https://github.com/Findefor/Z6ModKit/pull/39)
`c8326d347af2971743e8ba78103fa96f0ca2c921`. Same [master, stock
control path, startup fixture, host tools and readback](avc-w8-full-movie.md#full-fixture).
C1.70 ARM Thumb runtime addresses, load base `10020000`. This is a
**different model build**: the four existing IIP patches plus
[a diagnostic model patch](../../patches/iip-663416a2-bars.patch)
against [abaeyens/qemu-expeed main, 663416a2](https://github.com/abaeyens/qemu-expeed/tree/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu)
(Arne Baeyens, [GPL-2.0-or-later](../../patches/COPYING)). The patch
changes neither the guest, its decisions nor the H.264 slice writer.

* In the 6064×4040 NKSCENE1 source, replace x=[672,5472), y=[1580,2300)
  with eight 600-column stripes, code bits 0–7 left to right, levels
  1012/1480. Start at 1 per cold guest and advance on each 2022×1138
  FE B render; include generation in the render cache key. Inverse
  uses XOR 255. No wrap. The source ordinal is **not** a Nikon frame
  ID. FE still mirrors the buffer to up to four addresses.
* Log FE render bytes and MIPU live develop luma separately. In
  channel 0 scheduled live rows record the path **before** cached
  evaluation can replace the source window. For W8 → W1, count only
  successful address-space writes, require ordered contiguous rows,
  and hash Y and interleaved C separately. A traced destination is
  not a write. Neither path labels nor equal timestamps identify a
  specific RAW owner, DMA read or last release.
* At `expeed6_h264_encode_frame` log the two address-space **reads**
  and their transaction results, not just programmed registers.
  The pin reads only on IDRs. For zero-based 0/12/24/36/48 the
  six-position table index is always 0; the actual address pair moves.
  Compare each retained IDR with the native MOV decoder (re-interleave
  Cb/Cr), then FFmpeg. Sample Y at (260+200i,525) for i=0…7; accept
  4–20 or 230–255 only. A zero plane is **not** a valid zero code.
* The four late arms add **38 virtual ms once**, at the model's
  initial 0x440 codec timer arm. Period, input registers, guest
  settings, STOP schedule, codec and filesystem logic are unchanged
  within each paired comparison. This is a timing sensitivity test,
  **not** a calibrated fix or an admission input. The original arms
  were collected before adding the optional delay, and the first pair
  before adding inversion. The combined patch retains the earlier
  behavior with the respective options unset.
* `ordinary` and `nlog_requested` differ in the C1.70 synthetic
  settings journal's `126E` value (0/1). Compare within a case across
  clock phases, not byte-for-byte across unrelated schedules.
  `plain` retains the upstream defaults and excludes the additional
  guest probes; the model log remains on. No manually supplied lower
  OPEN or guest write after the power-on fixture.

<a id="bar-clock"></a>
## Observed: actual W1 writes and IDR reads

`emulated` · **PASS** for the measured associations. **FAIL** for
the hypothesis that a successful submit delivers a fresh picture.
Each line is one complete cold guest with its own image. FE and
develop Y hashes are individually unique within each run. Counts
differ; never zip the source list to the movie by index. FE ordinals start at 1, live
develop generations at 3. W1 turn n, when present, occurs 34–35 ms
after FE n; this is a timing comparison, not a byte-level join.

| Witness | FE / develop | Full W1 writes | W3 paths | Central code in MOV IDRs, in order |
| --- | ---: | ---: | ---: | --- |
| ordinary | 66 | 62 | 50 | blank ×5 |
| inverse | 66 | 62 | 50 | blank ×5 |
| request | 64 | 60 | 43 | 3, blank ×4 |
| plain | 64 | 58 | 46 | 3, blank ×4 |
| plain_inverse | 64 | 60 | 47 | 252, blank ×4 |
| late | 66 | 62 | 49 | unreadable ×4, **not** blank planes |
| late_request | 64 | 60 | 45 | 11, 23, 35, 47 |
| late_plain | 64 | 60 | 46 | 11, 23, 35, 47 |
| late_inverse | 64 | 60 | 47 | 244, 232, 220, 208 |

**Before the shift:** all 25 reads precede the next matching W1
pair by 36–37 ms. In three first reads, both planes instead match
W1 turn 3 from **283–284 ms earlier**. In the other 22 reads both
planes hash to all-zero buffers, with no preceding matching W1
write in the observed channel. Example: `plain`, Y/C
`8D673000/8D872E00`, turn 3 at 26071, IDR read at 26355,
turn 11 at 26391 ms. The two generations **share addresses**.
Receipt of completion or a matching slot cannot decide between them.

**After the shift:** in each paired arm the FE and MIPU sequence
hashes agree across clocks, and the same five pairs now read the
previously upcoming W1 bytes **1–2 ms after** their write, Y and C.
All 20 reads match. Only **16** appear as IDRs in the four files:
read 49 has **no coded sample** there. Do not equate timer ticks,
submits, reads and committed pictures. The four evaluated IDRs of
`late_plain` and `late_request` have equal Y and C hashes; inverse
codes complement all eight bits. This is an end-to-end **scene mark**
and plane match, not a fully traced physical RAW buffer lease.

**Counterexample:** `late` also matches full W1 writes but its four
different coded pictures have zero at all eight taps. The pre-traced
W8 Y bases for turns 13/25/37/49/61 are `CFF54400` then
`ED2AEC00` four times. Those addresses appeared as earlier scheduled
W4 and W3 destinations. That is a potential alias, not proof of
overwrite. For the readable late arms W8 Y is `EDB82C00` at turns
11/23/35/47/59. The actual AVC pairs are W1 (1920×1080), **not**
the 1024×576 scheduled W3 outputs in these runs. No logged W2/W3/W4
destination span intersects the five AVC read pairs in its run. W6 is not among
the four traceable channel-0 scheduled outputs; this does not exclude
other writers. Do not import the separate [#36 safety results](https://github.com/Findefor/Z6ModKit/pull/36)
about F12/F20, W6/W3 or counters as physical events in this guest.

<a id="bar-profile"></a>
## File and profile controls

The [checker](../../scripts/check_w8_pixel_audit.py) repeats the FAT
and independent decoder tests. The initial schedule retains 51 coded
samples / 50 presented / 46 skips / 17 covered by composition runs.
The late schedule retains **48 / 47 / 44 / 16**, stereo PCM 92,160
sample frames, IDRs 1/13/25/37. Both omit the first IDR from presentation
and extend the edit past media by one frame. Each P picture reuses
the preceding IDR, including the final sample. **FAIL** for complete
timing and an independently changing frame per input.

The saved word at `C25730E8` was 1 in both request runs, versus 0
in ordinary. At the observed selector, conversion entries, admission,
success and STOP, effective `1688/16BF` at `C253DAA8/C253DB84`
were 0/0. At `1035BEBE` R1 = 0, not the [N-Log override 2](../RESEARCH.md).
The halfword at conversion input +50 at `102747D0` is 1223,
not independent evidence of a named STANDARD preset. The saved
request **alone** did not engage N-Log at the sampled sites.
No claim about unobserved instants, all modes or HDMI. Distinct file
hashes or means under different schedules do not establish a curve.
**BLOCKED** for a STANDARD/N-Log pair, full-rate fresh video, camera
safety or recovery. Hardware **NO-GO**. No C1.62 extrapolation;
its control-path regression remains in #39.

<a id="bar-replay"></a>
## Reproduce

Public: `"$py" scripts/check_w8_pixel_audit.py` and
`"$py" -m unittest discover -s tests -p test_w8_pixel_audit.py`.
The reduced JSON has sequence fingerprints (SHA-256 of concatenated
ASCII SHA-256 digests in log order) and per-read witnesses. Prior /
following rows are [turn, signed write-minus-read ms, Y hash, C hash,
pre-traced W8 Y, earlier scheduled destination window at that base or
null]. They cannot authenticate the original logs. The full check
requires the private images, clips and logs.

Private: use the [#39 build](avc-w8-full-movie.md#full-fixture) and
its isolation. In a **separate** model checkout before building,
apply in this order; point QEMU at that new executable. If the build
uses read-only vendor scripts, keep them at the unmodified pin.
Run from the project root in a clean shell; use new output names.

```sh
for part in phase-y chroma live-row w8-row bars; do
  patch -d "$vendor" -p1 < "patches/iip-663416a2-$part.patch" || exit 1
done
# Build the model as in #39 before continuing.
mkdir -p "$out/runs"
capture_bars() {
  suite=$1; mode=$2; clock=$3; shift 3
  ( unset LAB_LATE_CLOCK
    if test "$clock" = late; then export LAB_LATE_CLOCK=1; fi
    export LAB_BARS="$mode"
    python3 -u scripts/run_w8_full_movie.py C1.70 "$master170" "$vendor" "$out/runs/$suite" "$@"
  ) >"$out/$suite.log" 2>&1
}
capture_bars pixels 1 base ordinary nlog_requested
capture_bars invert invert base ordinary
capture_bars bars1 1 base plain
capture_bars barsinvert invert base plain
capture_bars offset 1 late ordinary
capture_bars lateprofile 1 late nlog_requested
capture_bars latebars1 1 late plain
capture_bars latebarsinvert invert late plain
"$py" scripts/check_w8_pixel_audit.py --root "$out" --json
```

This checks a specific schedule, not all possible emulator timings.
A different row, missing coded sample, changed source digest or failed
inversion requires inspection. Next: instrument actual W8 source
reads, not just pre-trace routes, and distinguish aliasing from
wrong row selection. Account for the omitted fifth read at the writer
before considering a different codec model.

<details>
<summary>Evidence graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.avc-w8-pixel-audit",
  "label":"Scheduled W1 writes, IDR reads and scene markers in the full guest",
  "anchor":"bar-question",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}},
  "scripts":["scripts/check_w8_pixel_audit.py","scripts/run_w8_full_movie.py","scripts/check_w8_full_movie.py","scripts/w8_recorded_mov.py","scripts/verify_movie_file.py"],
  "conditions":"Nine fresh guests, 2022x1138 FE marks and inverse, scheduled live-row model and a diagnostic first-tick phase shift. Unmodified C1.70 master.",
  "limits":"Only marked IDRs, not independent P pictures or a complete timeline. No proof of every W8 read, ownership, hardware phase or recovery.",
  "nodes":[
    {"id":"condition.avc-w8-bars","label":"Synthetic scene and codec. Delay is an explicit model control, not a firmware event or calibration.","anchor":"bar-fixture"},
    {"id":"claim.avc-w8-plane-read","label":"The model reads W1 pairs, sometimes zero or a previous generation, before the next write to the same pair.","anchor":"bar-clock","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-clock-marks","label":"Delayed first tick permits four coded markers and their complements; the fifth read is absent from the late files.","anchor":"bar-clock","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-different-idrs","label":"Four different IDR hashes guarantee recovery of the four expected scene codes.","anchor":"bar-clock","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.avc-w8-saved-log","label":"Saved 126E=1 is sufficient for the effective N-Log selector in this recording fixture.","anchor":"bar-profile","evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"question.avc-w8-input-alias","label":"Which actual input bytes feed W1 when the pre-traced W8 base was a scheduled preview destination?","anchor":"bar-replay","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.avc-w8-pixel-audit","depends_on","exp.avc-w8-full-movie"],
    ["claim.avc-w8-plane-read","depends_on","claim.avc-w8-full-closure"],
    ["claim.avc-w8-plane-read","limited_by","condition.avc-w8-bars"],
    ["claim.avc-w8-clock-marks","depends_on","claim.avc-w8-plane-read"],
    ["claim.avc-w8-clock-marks","limited_by","condition.avc-w8-bars"],
    ["claim.avc-w8-different-idrs","limited_by","condition.avc-w8-bars"],
    ["claim.avc-w8-saved-log","limited_by","condition.avc-w8-bars"],
    ["question.avc-w8-input-alias","depends_on","question.avc-w8-full-pixels"],
    ["question.avc-w8-input-alias","depends_on","question.tone-to-card-generation"]
  ]
}
```

</details>
