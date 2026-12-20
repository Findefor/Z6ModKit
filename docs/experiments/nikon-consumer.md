<a id="nikon-consumer"></a>
# Which parts of a wide W8 row do the pinned consumers observe?

**C1.70 PASS** (16 cases); **C1.62 PASS** (10 decisive cases, identical
observations to C1.70). **Supported** (`static`, `emulated`): two independent
pinned consumers expose byte-prefix projections of the same synthetic full-width
surface. **Refuted** in this setup: changing only the format control activates
packed conversion. Physical packing and component order remain **open**.

## Prediction and scope

The [prior card](nikon-documented-behavior.md#nikon-layout) establishes
3024-byte pitch and a distinct format commit; the
[geometry check](nikon-documented-behavior.md#nikon-geometry) describes what
can fit. Neither predicts what bytes an independent consumer interprets. If a
consumer unpacks the candidates, representations of the same high eight bits
should agree with the reference at an eight-bit output. A reader treating column
bytes as literal samples instead will ignore separately stored low bits, but
interleaved low-bit fields may pollute displayed values. A mutation in the
visible Y bytes or C sample pairs must change a result before a null result on
the tail is accepted.

`check_nikon_packing.live_ports` supplies **one** original mode-7 channel-8
register vector per build, stopping before either peripheral fires. Input
masters are hashed before execution (full digests below); little-endian Thumb,
load base `0x10020000`. No repeat of the stride sweep or format-commit matrix.
The source vector retains active `2014×1130`, Y/C pitch `3024`, and C−Y
`3417120` bytes. The two build vectors match, including control `0x09010001`.

| Build | Stock channel-8 commit, runtime | File offset | Cases |
| --- | ---: | ---: | ---: |
| C1.70 | `0x103C02CE` | `0x3A02CE` | 16 |
| C1.62 | `0x103BF532` | `0x39F532` | 10 |

Use the existing host shim, independently invoking the unpatched source from
[abaeyens/qemu-expeed](https://github.com/abaeyens/qemu-expeed/tree/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu)
(detached local checkout at commit `663416a2eebf9ea67c6e4fd3bfe5e05606525975`,
not a moving branch). The harness verifies the two device files, pixel model
sources and headers against `movie_iip_model.HASHES`. It also verifies the local
macOS libjpeg dependency if used; this run used SHA-256
`3738d4c83621823e877e389de5c311e3923cef2ed6faf8af613b9c1ab1908ac9`.

- **IIP:** `expeed6_iip_job_done` → `iip_out_run` → `ev_window` and
  `iip_model_resample`. Host command lists connect W8 via resize unit `0x29`
  (absent scale descriptor, pass-through in this model) to output `0x31` and
  a same-size byte sink. Rebase Y and normalize the stock C offset to an
  absolute address for this one-shot route. Compare format bit 16 at fixed
  pitch and addresses. Observe actual bus reads and check every output byte.
- **JPEG:** `jpegco_run` → `jpeg_model_encode`, direct W8 fixture input,
  **not** from IIP output or a native W8→JPEG connection. Supply synthetic
  registers/tables, zero downscale and compare JPEG format selectors 1 and 2
  (separate meanings, not a translation of IIP control). Observe actual reads,
  completion and baseline 8-bit 4:2:2 JPEG structure; compare full stream hashes.

The stock setup retains the host conditions of the prior lower-path fixture.
The consumer test substitutes a byte chart, address translation, one-shot IIP
command lists, JPEG configuration, model clock and RAM bus. No original pixel
producer, IIP ring handoff, stock JPEG job or physical device is executed.

## Result

At every case, IIP issues exactly 1,130 Y reads and 565 C reads of 2,014
bytes each, skipping 1,010 bytes per addressed row. JPEG issues 1,130
Y/C read pairs of 2,014 bytes, using the same C address for each pair of
successive Y rows: 565 distinct C rows. Both skip the second half of a
full-height C fixture. IIP copies exact prefix bytes, preserving even and
odd C slots. JPEG `jpeg_model_encode` identifies the even/odd bytes as its
Cb/Cr inputs. That convention is in the model, not an observed Nikon order.

| One-input contrast | IIP byte sink | JPEG bitstream |
| --- | --- | --- |
| Format switch, fixed bytes and pitch | Same Y and C | Same |
| Separate 12-bit low nibbles beginning at aligned byte 2016, bit 0 flip | Same Y and C as byte reference, before and after the flip | Same |
| Separate 10-bit low fields / tight split-12 tails beginning at byte 2014, bit 0 flip (C1.70 only) | Same | Same |
| Four-upper/one-low packed 10; paired 12 in LE 24-bit groups | Both differ from reference | Differs |
| Flip candidate bit 0 within either packed layout, with all high bytes unchanged | Both differ from their packed baselines; not correct high-byte reconstruction | Differs |
| Move byte payload one byte right, unchanged pitch (C1.70 only) | Both differ | Differs |
| Swap even/odd C slots | Only C differs | Differs |
| Overwrite only C rows 565–1129 | Same Y and C | Same |
| Invert only Y at fixed C (C1.70 only) | Only Y differs | Differs |

Both baseline JPEGs contain 2,519,286 bytes (`b9a39ff6…` SHA-256);
C lane swap and packed10 low-bit mutation produce `3a8d8ea1…` and
`5d988982…` respectively in this libjpeg build. Output equality is compared
within each host run; libjpeg versions can change bitstream digests.

The controls distinguish **observed bytes**, not the intended meaning of the
bits: sensitivity to a bit interleaved into the prefix is not evidence that a
consumer recovered that bit at its intended sample. The split candidates are
observationally indistinguishable from unchanged tail bytes. Both implementations
have the same width-byte blind spot, so agreement is not independent evidence
for physical layout. **First missing transition:** original mode-7 W8 payload
production following native START into DRAM; determining the meaning of those
bytes then requires an independently validated interpreter or known vector.

## Replay (offline)

```sh
.venv/bin/python -B scripts/check_nikon_consumer.py C1.70 "$M170"
.venv/bin/python -B scripts/check_nikon_consumer.py C1.62 "$M162"
.venv/bin/python -B -m unittest discover -s tests -p test_nikon_consumer.py
```

Use local EG masters and the [pinned model folder](avc-stop-pending.md#movie-iip-deadline)
under `work/vendor/frontend-model-663416a2`. The script outputs deterministic
case digests/lengths and the native register vector, without firmware or image
dumps. Three chart/selection tests passed. No device, network or firmware changes.

<!-- research-graph -->
```json
{
  "id":"exp.nikon-consumer",
  "label":"Independent pinned IIP and JPEG observations at fixed wide W8 pitch",
  "anchor":"nikon-consumer",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_consumer.py","scripts/check_nikon_packing.py","scripts/movie_iip_model.py"],
  "conditions":"One original mode-7 channel-8 commit per build; same 3024 pitch, 2014x1130 active, independent pinned IIP one-shot and directly configured JPEG, synthetic W8 chart and address bridge.",
  "limits":"No original W8 payload, live ring handoff, native JPEG job or physical byte interpretation. One model cannot independently corroborate the other's blind spot when both use byte prefixes.",
  "nodes":[
    {"id":"condition.nikon-consumer-fixture","label":"Host RAM and command lists supply test bytes directly to each pinned peripheral, after separately witnessing the stock commit."},
    {"id":"claim.nikon-consumer-bytes","label":"Pinned IIP and JPEG read 2014 bytes at pitch 3024 and 565 distinct C rows; aligned split low bits are invisible while interleaved bytes and swapped C lanes perturb their outputs.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-consumer-format","label":"The respective format selector alone activates a packed interpretation in either tested pinned consumer.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-consumer-physical","label":"Which bytes does the original mode-7 peripheral produce after START and how are those bytes interpreted outside these models?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.nikon-consumer-bytes","depends_on","claim.nikon-packing"],
    ["claim.nikon-consumer-bytes","limited_by","condition.nikon-consumer-fixture"],
    ["claim.nikon-consumer-format","depends_on","claim.nikon-consumer-bytes"],
    ["claim.nikon-consumer-format","limited_by","condition.nikon-consumer-fixture"],
    ["question.nikon-consumer-physical","depends_on","question.nikon-wide"]
  ]
}
```
