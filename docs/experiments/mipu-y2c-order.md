# Model revision changes chroma without changing luma

16 December 2026 · Z6 II · [Public output bytes](mipu-y2c-order.json) ·
[Prior bank experiment](mipu-tone-bank-pixels.md#mipu-tone-bank-result) ·
[Status](../STATUS.md). L0–L1 only.

<a id="y2c-question"></a>
## Question and prediction

Can we mix the old guest's color measurements with the newer upstream
MIPU model if Y still matches? If the argument of the chroma lookup
matters, C may change on a fixed input with unchanged Y. Making either
the luma mapping identity or the chroma gain constant should remove the
difference. This tests a model change, not which order Nikon uses.

<a id="y2c-method"></a>
## Inputs and method

Arne Baeyens, qemu-expeed, main, GPL-2.0-or-later.
[Guest pin `663416a2eebf9ea67c6e4fd3bfe5e05606525975`](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/mipu_model.c#L417-L425)
→ [`2a29e303ead1888c52a3b2e3fcb9c70c4cb2e209`](https://github.com/abaeyens/qemu-expeed/commit/2a29e303ead1888c52a3b2e3fcb9c70c4cb2e209).
One commit. In `mipu_model_develop`, the only C-source difference
moves the Y2C lookup before the Y2Y gain multiplication. The older
implementation uses C gain at `y * GY(y)`; the newer uses C gain at
`y`. Both still compute RGB tone and the matrix before this point.
No firmware selector is overridden. No replacement of the full guest
pin, past hashes or project model is part of this test.

[Runner](../../scripts/check_y2c_order.py), [probe](../../scripts/tone_bank_probe.c),
[fixture](../../scripts/check_tone_bank_pixels.py) and [tests](../../tests/test_y2c_order.py).
Build each unmodified C source independently with its two hash-checked
headers in a fresh directory. The old guest revision is **not** the still
earlier standalone bank pin; require the previous ordinary and bank-0
hashes to recur before making the comparison. Mac arm64, Python 3.9,
Unicorn 2.1.4, host C11 `-O2`. Exact input digests enforced before use.
The JSON is common only because all outputs matched between builds.

| Extracted EG master | SHA-256 | Native upload chooser / store, Thumb runtime |
| --- | --- | --- |
| C1.70 eg1850_mas_01700 | `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` | `1036DD70 / 1036EBD2` |
| C1.62 eg1850_mas_0162a | `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` | `1036D574 / 1036E3D6` |

Base `10020000`, not file offsets. [Same synthetic 8×4 RAW12 patches,
bank routing, register upload, helper and source limits](mipu-tone-bank-pixels.md#mipu-tone-bank-result).
Six original 103-word uploads per case; RAM-backed registers. Five
cases: ordinary, diagnostic bank 0 only, bank 1 only, both, restore.
The host supplies the chosen table inputs, not an observed effective
N-Log mode. Both compiled probes receive identical input bytes.
`measured` uses the earlier ordinary-card coefficients and gains.
`unity_y` and `flat_c` each replace only two specified **host gain tables**
(A/B Y2Y or A/B Y2C respectively) with 257 Q12 unity entries each.
They are diagnostic controls, not firmware changes or camera evidence.

<a id="y2c-result"></a>
## Result

`static`, `emulated`. C1.70 **PASS**; C1.62 decisive confirmation **PASS**.
Per cell: number of interleaved C bytes changed out of 16 / maximum
absolute change in 8-bit codes between the two revisions. In **every**
case Y is identical across revisions (32/32). Compare bytes before any
file conversion, not the appearance of an image.

| Input | Ordinary, bank 1 or restored | Bank 0 or both |
| --- | --- | --- |
| Fixed measured gains | 7 / 14 | 9 / 17 |
| Unity Y mapping | 0 / 0 | 0 / 0 |
| Constant C gain | 0 / 0 | 0 / 0 |

Unity Y changes Y relative to the measured arm, but its C equals the
new measured model. Flat C changes C but preserves measured Y. These
are informative negatives, not two copies of the baseline. Restore
matches ordinary and bank 1 exactly in all six groups. Bank 0 always
equals both. The earlier **bank attribution** survives this check;
the old specific color values cannot be treated as version-independent.
Matching luma is **refuted** as an equivalence test here. Future MOV
color comparisons need a single pinned model, a C-plane witness and
a declared range. No full guest, internal N-Log, physical ordering,
10-bit precision, dynamic-range gain or recovery is established.

## Reproduce

From the repository root, with the analysis Python. Supply the two pins'
`qemu/` directories, not modified versions. Public default validates
reported bytes and invariants only. Private replay reconstructs all
30 outputs per build and checks every byte; add `--json` for the record.

```sh
"$py" scripts/check_y2c_order.py
"$py" -m unittest discover -s tests -p test_y2c_order.py
"$py" scripts/check_y2c_order.py --old "$old" --new "$new" --master-170 "$master170" --master-162 "$master162"
```

<a id="y2c-external"></a>
## External delta checked 16 December 2026

Compared with the [safety register](../safety/Z6II_EXTERNAL_VALIDATION.md)
and [other-body ledger](../safety/EXTERNAL_EVIDENCE.md). Only the
qemu-expeed change above is executed here. The other results are
candidates, not imported implementations or target verification.

* **xioi, Z6 II C1.70**, [master `84043eda4564424a6710afc6b3e1682a0532b112`](https://github.com/xioi/z6iifw_patch/blob/84043eda4564424a6710afc6b3e1682a0532b112/docs/research-notes.md#L2026-L2029).
  `hardware-reported`: 1,600 valid 12-bit RAW payloads in 1,629
  positions, 29 gaps, about 27 s at nominal 1080p60. Native movie
  output was suppressed. Neither a simultaneous MOV nor internal
  N-Log nor 4K follows. [Separate 10-bit responsiveness report](https://github.com/xioi/z6iifw_patch/blob/84043eda4564424a6710afc6b3e1682a0532b112/docs/module-usage.en.md#raw-video).
  Need independent ordinal/gap and same-scene verification on original
  data; no physical action. Not a recovery demonstration.
* **RealCaCl2 / WonderLantern, Z30 C1.20 project**, [main `a8124b0`](https://github.com/WonderLantern/wonder-lantern-z30/commit/a8124b01b21450fbc0098891c85cf1b03c78dc0b),
  checked through [`acf7cb18`](https://github.com/WonderLantern/wonder-lantern-z30/tree/acf7cb18a96fdef65c280e6b09b454253beaca82).
  `static`: `test_plane_overlap_is_rejected` versus
  `test_adjacent_planes_are_accepted`. Candidate: check both ends of
  both byte intervals, plus time of last use on our Z6 II W1 planes.
  Not evidence that W6 aliases W3 in the full guest.
* **JKWTCN, Z7 II C1.70 project**, [main `8e6d3b69`](https://github.com/JKWTCN/z7ii-extensions/blob/8e6d3b69fb2c33dad3c23d03c67bdf9b89c14d80/extensions/plugins/movie_raw/movie_raw_mov_sync.h).
  `static`: `sync_associate` checks source and token stability before
  associating an ordinal with an input. Candidate: invalidate a join
  on slot reuse between observations; Z6 II needs independent byte
  witnesses through encode. No transferred addresses or timing.
* [xtd1145 main `3303c5f`](https://github.com/xtd1145/z6ii-fw-lab/tree/3303c5f3a516065476c6f43a39f78e53dd8eedaa)
  and [WonderLantern Z5 recovery thread](https://github.com/WonderLantern/z5-sapp-rescue/issues/2)
  unchanged at review. No new matched recovery evidence there.
  [Nikon Z 7II/Z 6II HDMI documentation](https://onlinemanual.nikonimglib.com/z7II_z6II/en/11_connecting_to_computers_and_hdmi_devices_02.html)
  restricts N-Log output to the 10-bit path and excludes recording
  that output to the camera card. A supported stock feature and an
  architectural possibility are different questions.

**Next:** do live Y2Y and Y2C gains in the full guest make this revision
difference visible in the C bytes of the *same* independently identified
IDR? Do not infer the order on silicon from the commit title.

<details>
<summary>Evidence graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.mipu-y2c-order",
  "label":"Compare qemu-expeed chroma lookup order with fixed firmware RGB uploads",
  "anchor":"y2c-question",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_y2c_order.py","scripts/check_tone_bank_pixels.py","scripts/analyze_frame_producer.py","scripts/fw_inspect.py"],
  "conditions":"Same 8x4 synthetic RAW12 scene and five register images per build, six native RGB uploads each, reused across arms. Unmodified 663416a2 versus 2a29e303. Two host gain controls.",
  "limits":"Standalone MIPU writes only. No selection, guest encoder, MOV, calibration or device claim.",
  "nodes":[
    {"id":"condition.mipu-y2c-model","label":"The model revisions differ at the Y2C input, not a measured hardware ordering.","anchor":"y2c-method"},
    {"id":"claim.mipu-y2c-revision","label":"Changing lookup order alters 7 or 9 of 16 C bytes; each neutral-gain control removes the difference.","anchor":"y2c-result","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.mipu-y2c-luma-only","label":"Matching all 32 Y bytes makes these two model revisions interchangeable for color comparisons.","anchor":"y2c-result","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.mipu-y2c-live","label":"Does lookup order change chroma for the same identified source and IDR with live gains?","anchor":"y2c-external","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.mipu-y2c-revision","depends_on","claim.mipu-tone-bank0-pixels"],
    ["claim.mipu-y2c-revision","limited_by","condition.mipu-y2c-model"],
    ["claim.mipu-y2c-luma-only","limited_by","condition.mipu-y2c-model"],
    ["question.mipu-y2c-live","depends_on","claim.mipu-y2c-revision"],
    ["question.mipu-y2c-live","depends_on","question.z6-tone-hsl-order"],
    ["question.mipu-y2c-live","depends_on","question.tone-to-card-generation"]
  ]
}
```

</details>
