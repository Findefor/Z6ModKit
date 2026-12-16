# Which programmed row supplies an AVC read?

16 December 2026 · Z6 II · [Reduced witnesses](avc-w8-row-selection.json)
· [Safety boundary](../safety/STATUS.md#safety-nlog)

<a id="row-question"></a>
## Question and prediction

Does the latest W8 programming operation determine which source is
consumed? If so, its value must agree with the live row copied by IIP.
Alternatively, the scheduled row should follow an independent modulo-eight
counter. In neither case is setting an AVC slot a write to that surface.
Resolve the [open question](avc-w8-input-bytes.md#input-replay) for row
selection. The [STOP investigation](https://github.com/Findefor/Z6ModKit/pull/44)
has **separate guests**; never splice them into these captures.

<a id="row-method"></a>
## Inputs and checks

Both unmodified ARM Thumb masters at guest `10020000`, [source and
extraction](mipu-avc-frame-identity.md#inputs-and-method); hashes verified
before boot and bytes compared at synthetic backing offset `20000`.
All other addresses here are model runtime addresses. Base `954a57f`.

| Master | SHA-256 | Scope | Run |
| --- | --- | --- | --- |
| C1.70 `eg1850_mas_01700` | `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` | Four new cold captures | PASS |
| C1.62 `eg1850_mas_0162a` | `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` | Only phase pair for row/read control | PASS |

[Passive observer](../../patches/iip-663416a2-selection.patch) after
[#41](avc-w8-input-bytes.md#input-method), Arne Baeyens'
[qemu-expeed main at 663416a2](https://github.com/abaeyens/qemu-expeed/tree/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu)
([GPL-2.0-or-later](../../patches/COPYING)). No changed return, guest
write, extra model read or selector override. This is the older model
pin for comparability, not an assertion that it matches silicon.

1. Reconstruct the two four-row banks from MMIO, **including writes
   before** the marked sequence. IIP address =
   `20100000 + 2200 + 100 × bank + 40 × local_row + 4 × window` (hex).
   Compare W1/3/4/6/8 with the row just copied in `expeed6_iip_lv_frame`.
   Limit the census to turns between the first and last marked FE render,
   excluding a later preview restart. Channel 0, one-based turns, zero-based
   rows. The last render is not itself credited with a complete turn.
2. Check FE segments as in #41. From render 2, the two `mipu_stream_planes_out`
   outputs for develop generation `turn+2` are `EDB82C00/EDDAEEC0` and
   `EF5A6A00/EF7D2CC0`. Each transfers 2,275,820 Y and 1,137,910 C bytes
   (2014×1130, pitch 2016). Render 1 has **neither** pair of observed
   writes despite a W8 match. A selected base is not a provenance tag.
3. Check every `iip_out_run` envelope in the interval, including potential
   extra sweeps. Verify W1's two actual ordered writes (2,073,600 and
   1,036,800 bytes). C begins at Y + `1FFE00`, leaving **23,040 bytes**
   between planes. The conservative envelope includes that gap. Reject
   even a partial intervening observed output. Compare the AVC index/data
   writes (`438/43C`), actual read, both hashes and last earlier W1 write.
   Independently ask which **one** of the adjacent turns targets this Y
   address. It may be in the future or have no successful W1 at all.
4. Hash every VCL as produced (NAL header included, start code excluded).
   Verify the ordered prefix against the length-prefixed samples from the
   actual FAT32 file. [Parse the container and slices](../../scripts/w8_recorded_mov.py)
   and compare FFmpeg output with and without the edit. P-skips reference
   an IDR; no new input read is inferred. Repeated skip bytes are not
   unique identities. Check the first four C1.70 traces against #40 for
   original FE, develop and W1 sequences, reads and MOV, not just counts.

<a id="row-result"></a>
## Result: three independent times

`static`, `emulated` · **Supported:** `f = lv_frames[ch]++` selects
`row = f % 8`, i.e. `(turn−1) % 8`, on **384/384** turns. The model
copies nine words, then evaluates the scheduled row. **Refuted:** the
globally latest W8 value decides. It differs on **276/384** turns and
on **all 30** adjacent slot targets below. The last global W8 there is
`EF5A6A00`. Their selected W8 words were programmed 214–473 virtual ms
earlier. A slot can be registered before any corresponding W1 transfer.

| Case | Takes / W1 writes | Adjacent target turns / rows | Tick minus target (µs) | Actual previous W1 at reads 1,13,25,37,49 | IDR marks in coded order |
| --- | ---: | --- | ---: | --- | --- |
| C1.70 plain, base | 63 / 58 | 11,23,35,47,59 / 2,6,2,6,2 | −35980 | 3,–,–,–,– | 3,–,–,–,– |
| C1.70 plain, late | 63 / 60 | same | +2020 | 11,23,35,47,59 | 11,23,35,47 |
| C1.70 inverted, late | 63 / 60 | same | +1717 | 11,23,35,47,59 | 244,232,220,208 |
| C1.70 ordinary probe, late | 65 / 62 | 13,25,37,49,61 / 4,0,4,0,4 | +1937 | 13,25,37,49,61 | none |
| C1.62 plain, base | 65 / 63 | 13,25,37,49,61 / 4,0,4,0,4 | −36403 | – throughout | none |
| C1.62 plain, late | 65 / 63 | same | +1597 | –,25,37,49,61 | none |

Times are virtual nanosecond witnesses reduced to whole µs. “Late”
is the **diagnostic** first encoder tick +38 ms, not a recommended
setting. Both matched base/late pairs move by exactly 38,000 µs
relative to the corresponding turn. C1.70 plain and ordinary-probe
start their marked sequences at 25,956 vs 25,876 ms; the first delayed
read is at 26,393 ms in both, **not** identical ns. This explains the
two-turn phase difference, not what caused the different starts.

* **Old vs blank.** On C1.70 the same W8 programming instance and
  W1 `8D673000` apply at T3 and T11, with different bytes. Base read 1
  matches T3 (284 ms old at log precision), not T10 or the future T11.
  A dash in the W1 column means no prior observed matching write and
  two zero planes, not proof the physical buffer was never initialized.
* **Marked vs mixed.** In both marked late cases the five reads follow
  W1 with W8 `EDB82C00` and the [bounded byte evidence](avc-w8-input-bytes.md#input-result)
  (5,343,106 current, 432 outside per evaluation). In the ordinary probe
  W8 is `CFF54400` then four times `ED2AEC00`. Observed traffic instead
  includes W3/W4 then W3/unattributed bytes. No current MIPU attribution.
  This is not proof of destructive overlap. In C1.62 T13 selects zero;
  at the next four targets `ED0EAC00` is **not a tracked base**, so the
  earlier shadow filter attributes nothing. That says nothing about
  overlap of individual subranges. No C1.62 color or marker claim.
* **Cache vs missing output.** In `iip_model.c:render` the `done` state
  is local to one `IipEval`. A W3 run before W1 correlates with reuse of
  unit `2D` on every W1 here. All ten marked late targets reuse it;
  the mixed sequence reuses it three times and directly evaluates twice.
  This is **not** a stale cross-frame cache hit. The 18 missing W1 turns
  all have W8 below `80000000` or not 128-byte aligned (see `ev_window`);
  no such base has a W1. Other rejection conditions exist.
* **Container.** Base: 51 encoded → 51 coded → 50 presented. Late:
  50 → 48 → 47. All 294 stored samples match ordered VCLs; 26 are
  decoded IDRs. The first is edited out, but skips can show its picture.
  Read 49 in the late cases has an encoded witness, **no** MOV sample.
  A fifth input mark is not a fifth decoded mark in these files.

<a id="row-limits"></a>
## Fidelity and safety

| Layer | What ran | What it cannot establish |
| --- | --- | --- |
| Firmware | Original master control software in the full guest, timed lever/record inputs, guest card path | Independent Core B execution or an authoritative physical completion IRQ |
| FE / MIPU | Synthetic changing scene, modeled mirrors, develop and DRAM callbacks | Sensor frame number, complete RAW read or transfer function on silicon |
| IIP | QEMU row counter and evaluator with the prior scheduled-W1 patch; no successful W6 or extra sweep output in this window | Nikon's actual hardware scheduler, every bus writer, later release |
| AVC / clock | Modeled I_PCM and skips, serialized timers, base and diagnostic phase | Real encoder quality, rate control, bit depth capability or safe timing |
| File | Guest MOV, virtual storage, independent host parsing and software decoding | Physical durability, restart safety or a STANDARD/N-Log pair |

The [W6 → W3 failure](safety-surface-lifetime.md#surface-write-order)
remains valid for its supplied mapping. Here W6 is zero in every
selected row; only W1/2/3/4 commit. The old failure is **not observed**
in this window. It does not explain the mixed input or clear any
hardware risk. The write monitor covers only the specified callbacks,
not CPU stores, omitted devices, internal scratch or all RAM. L0–L1
only; physical work **NO-GO**, emergency recovery **UNVERIFIED**.

<a id="row-replay"></a>
## Reproduce and continue

Public: `python3 scripts/check_w8_row_selection.py` and
`python3 -m unittest discover -s tests -p test_w8_row_selection.py`.
[Checker](../../scripts/check_w8_row_selection.py) · [negative controls](../../tests/test_w8_row_selection.py).
The reduced JSON is a regression record, not authentication of a run.
`tick` is the last take before the read; `target` is the adjacent
slot match, `written` the actual prior W1 turn. `programmed_us` measures
the age of that target's W8 setting when taken. `source` is the
synthetic code at a linked input, `mark` a decoded sample measurement.

Private: use the [isolated #40 recipe](avc-w8-pixel-audit.md#bar-replay),
adding `input selection` after `bars` in its patch loop. Build separately
and point QEMU at that binary. Use its `capture_bars` function, new
output directory, and read-only vendor tools and masters. Host check:
Python 3.9.6, FFmpeg 6.0 and ffprobe 4.4.

```sh
export LAB_BYTES=1 LAB_ROWS=1
capture_bars good 1 late plain
capture_bars complement invert late plain
capture_bars mixed 1 late ordinary
capture_bars unshifted 1 base plain
# Same capture_bars function with C1.62 and "$master162" in the runner call:
capture_bars_162() {
  (unset LAB_LATE_CLOCK
   if test "$2" = late; then export LAB_LATE_CLOCK=1; fi
   LAB_BARS=1 python3 -u scripts/run_w8_full_movie.py C1.62 "$master162" "$vendor" "$out/runs/$1" plain
  ) >"$out/$1.log" 2>&1
}
capture_bars_162 check162 late
capture_bars_162 base162 base
"$py" scripts/check_w8_row_selection.py --root "$out" --provenance "$out/frame_provenance.json"
```

The local export has ordered `frames` and a `turns` map. Times in ns
unless labeled. `surface_generation` is a local W1 turn, not an
allocation epoch. Follow `reference_idr` for skips. Unknown links stay
null; `decoded_frame` ignores edits and `presented_frame` respects them.
**Next:** trace the guest source of the W8 words for local rows 0/1
and the two-turn offset before first render. Do not repair the ring
or tune the encoder delay to make a source appear.

<details>
<summary>Evidence graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.avc-w8-row-selection",
  "label":"Reconcile programmed banks, selected W8, committed W1, actual AVC input and decoded frames",
  "anchor":"row-question",
  "runs":{
    "C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},
    "C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}
  },
  "scripts":["scripts/check_w8_row_selection.py","scripts/check_w8_input_bytes.py","scripts/check_w8_pixel_audit.py","scripts/run_w8_full_movie.py","scripts/check_w8_full_movie.py","scripts/w8_recorded_mov.py"],
  "conditions":"Full guest, scheduled W1 model, synthetic bars, two matched virtual phases; inverted and probe controls C1.70 only.",
  "limits":"Only the bounded live window and monitored callbacks. Not hardware timing, a full ownership proof, an effective profile or physical safety.",
  "nodes":[
    {"id":"condition.avc-w8-row-window","label":"Between first and last marked renders, scheduled channel 0, one serialized model. No guarantee about unobserved writes or last use.","anchor":"row-limits"},
    {"id":"claim.avc-w8-row-counter","label":"The model takes row (turn-1) modulo eight on all 384 turns. Selection and slot setting are not plane writes.","anchor":"row-result","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-latest-setting","label":"The globally last programmed W8 value selects the live input.","anchor":"row-result","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.avc-w8-row-phase","label":"A later first tick can follow a matching W1 without the programmed W8 containing the current develop. The marked C1.70 control and its inverse survive in four coded IDRs.","anchor":"row-result","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-full-w6","label":"The supplied-backing W6 overwrite is present during the monitored live window of these full guests.","anchor":"row-limits","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.avc-w8-row-producer","label":"Which guest source supplies local rows 0 and 1, and where does the two-turn shift before the first marked render begin?","anchor":"row-replay","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.avc-w8-row-selection","depends_on","exp.avc-w8-input-bytes"],
    ["exp.avc-w8-row-selection","depends_on","exp.avc-w8-full-movie"],
    ["claim.avc-w8-row-counter","depends_on","question.avc-w8-row-selection"],
    ["claim.avc-w8-row-counter","limited_by","condition.avc-w8-row-window"],
    ["claim.avc-w8-latest-setting","depends_on","claim.avc-w8-row-counter"],
    ["claim.avc-w8-row-phase","depends_on","claim.avc-w8-row-counter"],
    ["claim.avc-w8-row-phase","depends_on","claim.avc-w8-cached-reader"],
    ["claim.avc-w8-row-phase","limited_by","condition.avc-w8-byte-observer"],
    ["claim.avc-w8-full-w6","depends_on","claim.safety-surface-w6-commit"],
    ["claim.avc-w8-full-w6","limited_by","condition.avc-w8-row-window"],
    ["question.avc-w8-row-producer","depends_on","claim.avc-w8-row-phase"]
  ]
}
```

</details>
