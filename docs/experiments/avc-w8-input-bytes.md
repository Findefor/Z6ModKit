# Which input bytes did the live evaluation read?

16 December 2026 · Z6 II C1.70 only · [Bus witnesses](avc-w8-input-bytes.json)
· [Plane and scene controls](avc-w8-pixel-audit.md) · [Decision](../STATUS.md)

<a id="input-question"></a>
## Question and prediction

In [#40](https://github.com/Findefor/Z6ModKit/pull/40) even different
IDRs with matching W1/AVC hashes could lose the scene mark. The
pre-traced W8 address alone could not distinguish a current develop
from a reused destination. If all those evaluations consume the current
develop, their returned bytes should agree with the latest successful
MIPU writes, including the unmarked case. A match with earlier IIP
writes instead, or no known write, defeats that attribution.

<a id="input-method"></a>
## Inputs and method

Base `55af40b56732a3e24e5a5eea84514e88497caf02`. Same [unmodified
C1.70 EG master and virtual board](avc-w8-full-movie.md#full-fixture),
ARM Thumb runtime base `10020000`. Four **new** guests, not a join
of old traces. All retain the [diagnostic first-clock delay](avc-w8-pixel-audit.md#bar-fixture)
and 25p test scene. The [additional patch](../../patches/iip-663416a2-input.patch)
applies last to [qemu-expeed main at 663416a2](https://github.com/abaeyens/qemu-expeed/tree/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu)
(Arne Baeyens, [GPL-2.0-or-later](../../patches/COPYING)). It observes
existing model transactions only. No extra reads of guest memory,
changed return values or firmware modifications.

* At FE B render keep a host copy until the corresponding live
  develop. Mark only successful address-space writes to the four
  mirror addresses. Compare every observed `mipu_host_read` segment
  against the corresponding offset of that copy. Count failed,
  out-of-range or mismatched calls as errors. Do not equate four
  mirror writes with four independent sources.
* Track successful MIPU live-plane and IIP model callback writes
  in four non-overlapping 4 MiB host shadows starting at model DRAM
  `EDB82C00`, `EF5A6A00`, `ED2AEC00` and `CFF54400`. Each byte has
  a value and a last-observed writer tag (MIPU generation or IIP
  window). A tag is not an ownership lease or proof that no other
  code wrote the same value.
* For a scheduled live channel-0 evaluation with a 2014×1130 develop,
  count guest read callbacks of **at least 64 bytes** up through
  completion of its W1 output. Compare the returned bytes, not just
  the pre-trace address. Count as attributed only when the row's W8
  base selects a shadow, the read fits entirely and the byte agrees
  with its last observed write. Count repeated reads repeatedly.
  This is **traffic**, not distinct pixel count. CPU writes, other
  devices, smaller reads, internal host scratch and accesses outside
  the four spans are not given a writer.
* Log both `iip_out_trace` and the path at `iip_out_run`. In
  `iip_model.c:render` an already evaluated unit terminates the path
  with an asterisk. `w1<35<48<2d*` is a cache hit on 2D (hex), not
  another direct read of W8. Read accounting starts after the dry
  path traces and covers the scheduled output runs through W1.

<a id="input-result"></a>
## Result

`static`, `emulated` · **PASS** for bus accounting on C1.70.
Each new file, FE/develop/W1 sequence fingerprint and the five actual
AVC read witnesses reproduce the corresponding #40 result. Each file
has 48 coded samples, 44 skips and four IDRs. The fifth read still has
no coded sample. The earlier unshifted guest remains a separate control.

| New run → #40 reference | FE renders | MIPU reads from FE mirror | W1 outputs | W1 turns matched by the five AVC read pairs |
| --- | ---: | --- | ---: | --- |
| good → late_plain | 64 | slot 3, `875A9400` | 60 | 11, 23, 35, 47, 59 |
| complement → late_inverse | 64 | slot 3, `875A9400` | 60 | same |
| requested → late_request | 64 | slot 3, `875A9400` | 60 | same |
| mixed → late | 66 | slot 1, `8448DC00` | 62 | 13, 25, 37, 49, 61 |

**FE → MIPU.** Across 258 renders each 3,459,520-byte FE buffer
has a successful four-bit mirror mask `F`. Per develop the model
read 3,435,200 bytes from one slot; all compared segments match the
current render. This is not a full-buffer comparison. The first
source ordinal is 1, the first observed develop generation is 3.

**MIPU → IIP → W1.** At all 15 selected turns in good, complement
and requested, 5,343,106 in-scope byte accesses per turn agree with
current MIPU writes. Another 432 bytes per turn fall outside this
attribution. While computing W3, the evaluator reads 5,343,474 bytes
in callbacks of the measured size; W1 contributes 64 and reuses 2D.
The counts are separate marginals: at least 5,343,042 current bytes
were read during W3 evaluation, not necessarily all 5,343,106.
This explains how W3 participates **without** its 1024×576 destination
being the AVC input. The W1 output, actual codec reads, 11/23/35/47
marks, complements and MOV hashes are checked again. The requested
arm retains the observed stock admission, STOP and close probes;
the effective log selector remains zero.

**Counterexample.** The five mixed turns have **zero** bytes attributed
to current MIPU writes within the selected span, although the FE
comparisons passed. At turn 13 (`CFF54400`), 2,706,637 byte accesses
match W3 writes and 2,636,469 match W4 writes. At 25/37/49/61
(`ED2AEC00`), 2,703,639 match W3 and 2,639,467 have no observed
writer. The final two turns use a direct path (196 outside); the
first three reuse 2D (432 outside). No read transaction error is
needed for this failure. All four coded IDRs differ, yet none yields
a valid mark. **Refuted:** a successful FE read and W1/AVC hash
agreement suffice to prove current scene delivery. This is evidence
of input reuse in this model, not proof of a destructive overwrite
by W3, of an incorrect physical buffer layout or of its cause.

**Negative control.** The first W1 turn at `EDB82C00` also has no
current attribution and includes both unknown bytes and bytes changed
relative to the shadow. Later selected turns use that same base
successfully. Never use address equality alone or drop the first row
to make a global freshness claim.

<a id="input-replay"></a>
## Reproduce and inspect

Public: `"$py" scripts/check_w8_input_bytes.py` and
`"$py" -m unittest discover -s tests -p test_w8_input_bytes.py`.
The reduced JSON stores [FE write mask, read mask, compared bytes,
errors]. For each selected turn `bytes` is [current MIPU, older MIPU,
W3, W4, other IIP, unknown, changed, outside, failed]; `consumers`
is [other, W1, W2, W3, W4]. The reports do not replace the original
movies or authenticate their origin.

Private: use the same [isolated build and capture_bars function](avc-w8-pixel-audit.md#bar-replay).
Add `input` **after** `bars` in the patch loop before building in
a separate directory. Keep master and upstream host tools read-only.
Use a fresh output parent and the new QEMU executable.

```sh
export LAB_BYTES=1
capture_bars good 1 late plain
capture_bars complement invert late plain
capture_bars mixed 1 late ordinary
capture_bars requested 1 late nlog_requested
"$py" scripts/check_w8_input_bytes.py --root "$out" --json
```

[Checker](../../scripts/check_w8_input_bytes.py) ·
[shared verification](../../scripts/check_w8_pixel_audit.py).
**Limits:** bounded single-board, serialized TCG execution only;
no proof of a unique physical writer, no all-frame freshness, no
C1.62 transfer, no STANDARD/N-Log pair, no hardware clearance.
**Next:** separate slot programming from row selection, and trace
read 49 through the guest writer's final sample accounting.

<details>
<summary>Evidence graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.avc-w8-input-bytes",
  "label":"Compare FE reads and the scheduled live W8 input with prior observed writes",
  "anchor":"input-question",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}},
  "scripts":["scripts/check_w8_input_bytes.py","scripts/check_w8_pixel_audit.py","scripts/run_w8_full_movie.py","scripts/check_w8_full_movie.py","scripts/w8_recorded_mov.py","scripts/verify_movie_file.py"],
  "conditions":"Four C1.70 cold guests with #40 late clock, inverted marks, saved-mode and unmarked controls. Shadow tags on successful model writes only.",
  "limits":"Only monitored ranges, callbacks of at least 64 bytes through W1, repeated accesses included. No physical ownership, all-frame or recovery proof.",
  "nodes":[
    {"id":"condition.avc-w8-byte-observer","label":"A matched tag is the latest monitored write with the returned value. Other writers and host scratch are not observed.","anchor":"input-method"},
    {"id":"claim.avc-w8-fe-matches","label":"MIPU reads match the corresponding portions of the current mirrored FE render across all four guests.","anchor":"input-result","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-cached-reader","label":"At the fifteen selected marked-run turns W3 evaluation reads the monitored current develop; W1 reuses a cached unit, not the W3 output plane.","anchor":"input-result","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-mixed-input","label":"Matching FE reads and W1-to-AVC hashes ensure that the scheduled input was the latest MIPU image.","anchor":"input-result","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.avc-w8-row-selection","label":"What determines which programmed W8 row is used at the next codec boundary and which reads survive writer shutdown?","anchor":"input-replay","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.avc-w8-input-bytes","depends_on","exp.avc-w8-pixel-audit"],
    ["claim.avc-w8-fe-matches","limited_by","condition.avc-w8-byte-observer"],
    ["claim.avc-w8-cached-reader","depends_on","claim.avc-w8-fe-matches"],
    ["claim.avc-w8-cached-reader","depends_on","claim.avc-w8-clock-marks"],
    ["claim.avc-w8-cached-reader","limited_by","condition.avc-w8-byte-observer"],
    ["claim.avc-w8-mixed-input","limited_by","condition.avc-w8-byte-observer"],
    ["question.avc-w8-row-selection","depends_on","question.avc-w8-input-alias"],
    ["question.avc-w8-row-selection","depends_on","claim.avc-w8-cached-reader"]
  ]
}
```

</details>
