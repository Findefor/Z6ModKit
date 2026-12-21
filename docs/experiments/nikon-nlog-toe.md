# N-Log ROM toe: fixed output term versus input warp

<a id="nikon-nlog-toe"></a>
## Question and inputs

**C1.70 PASS; C1.62 PASS (decisive regression). Both fixed toe
hypotheses refuted. Hardware NO-GO.** The
[upper-band invariant](nikon-nlog-octaves.md#nikon-nlog-invariant)
admits a positive linear term in ROM coordinates; on the documentary
logarithmic branch an exponential input warp can give the same output.
Fix `r=x/2203.597` and compare the two prescribed formulas without
refitting any coefficient, channel, grid position, offset or join:

- F1 = `32*NikonNLog(r) + 24*r`
- F2 = `32*NikonNLog(r*exp(0.005*r))`

In the log branch, the warp adds `32*150*0.005*r = 24*r` by
`ln(r*exp(0.005*r))=ln(r)+0.005*r`. In the cube-root branch
there is no such identity. Preselect discriminating knots from
the predictions, not from ROM errors: test the lower coordinates
where the two nearest integers differ. A hypothesis reproduces a
ROM word only if its bounded prediction lies in that word's
closed half-word interval. Nearest integers are reported for
readability and selection; no claim about the stock rounding mode.

Read fresh bytes from the original EG masters, reusing the
[#70 ROM reader](../../scripts/check_nikon_nlog_octaves.py)
and the [#65 acquisition and upload baseline](nikon-nlog-scale.md#nikon-nlog-rom-domain).
Each location is runtime relative to EG load base `0x10020000`.
The six consecutive windows are 205 little-endian 16-bit words each;
their individually zero-padded payloads match the prior uploaded hashes.
The R0/R1, G0/G1 and B0/B1 pairs agree; score R, G and B separately.

| Build | N-Log ROM (runtime / file offset) | Identity grid addresses (runtime) |
| --- | --- | --- |
| C1.70 | `0x11C164AE` / `0x01BF64AE` | `0x108B0C90`, `0x108B0E30`, `0x108B0FD0` |
| C1.62 | `0x11BFDB1E` / `0x01BDDB1E` | `0x108AE110`, `0x108AE2B0`, `0x108AE450` |

Both masters are verified against the SHA-256 values recorded below.
The runner also verifies the #65 two-build JSON
(`b51892b71cf2a824e646099e2f14a3926624db5f865bb25f6c76cdf5c42ec0b4`),
the [documentary specification v1.0.0 §2](https://download.nikonimglib.com/archive4/WWuOR00CGNjC04dNyIW74y9tBN58/N-Log_Specification_%28En%2901.pdf)
(`037f4dbd8bce2e63b17e3400588131e4b3a17c12fe058320b30de17a907715b4`),
its [formula transcription](../../scripts/check_nlog_tables.py)
(`38a9ca0275a2a10f3f8f79823e03687f6804670b6434effc763653a115aabf11`)
and `mipu_model.c:tone_knots` at
[pin `663416a2`](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/mipu_model.c)
(`382c2c69925c40a2e9d428a23c6be54e34a926e070869a1eac5fd7301c771e72`).
The pinned model source verifies **coordinates only**. All three
stock grids per build match its first 204 indices, but the analysis
uses the original endpoint `32767`, not the model's `32768`.
No model pixels, reconstruction samples, firmware execution or traces
are substituted for the observed ROM words.

<a id="nikon-nlog-toe-result"></a>
## Direct observation

At `x=0`, both raw formulas give 4071.462 versus ROM 4096.
Bound both by the observed floor 4096 and rail 32736. The bounded
black and all ten rail knots then match per channel; neither region
distinguishes the formulas. R and B leave 4096 at `x=1`; G stays
there through `x=4`, which the common floor alone cannot explain.
At the last unsaturated knot `x=30208` both predict 32703.480
(word 32703); at the first rail knot `x=30464` both raw formulas
predict 32746.774. Neither boundary is used to infer extra curvature.

Both predictions match **144/144** upper unsaturated nodes
(`x=736…30208`) in **each** channel; maximum absolute error is
0.4977 ROM word. This confirms the direct result on the #70 band
for these fixed constants; the upper band cannot choose F1 or F2.

| Channel | Only F1 / only F2 / neither at the 29 differing knots | F1 / F2 matches across all 50 positive toe knots | Maximum absolute error on 29, F1 / F2 (ROM words) |
| --- | ---: | ---: | ---: |
| R | 3 / 0 / 26 | 6 / 3 | 5.652 / 5.478 |
| G | 2 / 0 / 27 | 3 / 1 | 349.507 / 349.456 |
| B | 3 / 0 / 26 | 6 / 3 | 5.652 / 5.478 |

The other 21 positive toe knots give a common predicted integer:
both match three in R, one in G, and three in B. R and B are
byte-identical. G differs from R/B at 44 toe coordinates, last
at `x=512`. F1's exclusive hits are `2,576,672` in R and B
and `576,672` in G. F1 wins by count, not by worst error.

| x | ROM R | ROM G | ROM B | F1 raw → nearest | F2 raw → nearest | Half-word outcome in each channel |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 544 | 13186 | 13186 | 13186 | 13184.995443 → 13185 | 13184.334359 → 13184 | Neither |
| 576 | 13432 | 13432 | 13432 | 13431.511176 → 13432 | 13430.924692 → 13431 | F1 only |
| 672 | 14122 | 14122 | 14122 | 14121.627189 → 14122 | 14121.311655 → 14121 | F1 only |

At 544 even the closer F1 prediction misses by 1.0046 words (outside
the 0.5-word bin). The existing upper-band compatibility does not
extend to the lower band for either fixed reconstruction.

**Discriminating control:** synthetic integer words generated separately
by rounding F1 and F2 each match only their own prediction at all 29
selected knots. **Negative controls:** the ordinary ROM words at
544/576/672 (5460/5603/6010) reject both; without bounding, both
predictions miss the initial and first rail word. Synthetic words
are used only to check the discriminator. A separate 48-digit decimal
calculation confirmed the cube-root predictions at all three witnesses.
C1.62 repeats the decisive test and controls with identical bank hashes,
all original words, comparator outputs and outcomes.

## Evidence limits and next question

`static`: rejects these two fixed full-range shapes on the actual
ROM grid under a half-word tolerance; does not reject the
documentary curve for another input or identify how Nikon generated
the LUT. A matching band and a matching output rail are not
evidence of where the physical tone curve starts or how it clips.
This does not resolve interpolation, physical scene scaling, channel
basis, packing, or live recording. The first missing transition is
still calibrated scene exposure/color basis → same-generation
RAW and N-Log register commit. Before attributing the toe difference
to an algorithm, distinguish shared toe residuals from G-specific
behavior with a separately fixed prediction and untouched witnesses.

## Reproduce privately

Use the existing pinned Python environment (tested with arm64 Python
3.9.6), from the repository root at #70 (`299f3e0`) plus this change.
`$baseline` is the hash-matched #65 two-build JSON,
`$model` the local pinned `qemu/` source directory, `$spec` the
local Nikon PDF and `$m170`/`$m162` the extracted masters.

```sh
"$py" -B -m unittest discover -s tests -p test_nikon_nlog_toe.py
"$py" -B scripts/check_nikon_nlog_toe.py --model "$model" --nikon-spec "$spec" \
  --baseline "$baseline" --master-170 "$m170" > work/toe-170.json
"$py" -B scripts/check_nikon_nlog_toe.py --model "$model" --nikon-spec "$spec" \
  --baseline "$baseline" --master-170 "$m170" --master-162 "$m162" > work/toe-verified.json
```

The output contains every original word, the unbounded and bounded
predictions, and the per-channel classification. Verified private
two-build output SHA-256:
`031ae4b8a1b54cab3be0b6c3a5fb9da90b60bdf4c840a91146d93087ee32788c`.
Keep masters, private baseline and complete output local.

<details>
<summary>Evidence graph · fixed toe comparison</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-nlog-toe",
  "label":"Fixed N-Log output term and input warp against original RGB ROM knots",
  "anchor":"nikon-nlog-toe",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_nlog_toe.py","scripts/check_nikon_nlog_octaves.py","scripts/check_nlog_tables.py"],
  "conditions":"Authenticated stock EG ROM words and identity coordinates, fixed r=x/2203.597, 4096 floor and 32736 rail, half-word compatibility; neither formula refitted.",
  "limits":"Static ROM-word comparison only. No interpolation, physical exposure/basis, algorithm attribution or live register commit.",
  "nodes":[
    {"id":"claim.nikon-nlog-toe-upper","label":"Both fixed reconstructions match all 144 above-join unsaturated knots in each RGB channel.","anchor":"nikon-nlog-toe-result","evidence":["static"],"hypothesis":"supported"},
    {"id":"claim.nikon-nlog-toe-output-term","label":"With fixed r=x/2203.597, 32*NikonNLog(r)+24*r reproduces all original toe ROM words.","anchor":"nikon-nlog-toe-result","evidence":["static"],"hypothesis":"refuted"},
    {"id":"claim.nikon-nlog-toe-input-warp","label":"With fixed r=x/2203.597, 32*NikonNLog(r*exp(0.005*r)) reproduces all original toe ROM words.","anchor":"nikon-nlog-toe-result","evidence":["static"],"hypothesis":"refuted"}
  ],
  "edges":[
    ["exp.nikon-nlog-toe","depends_on","exp.nikon-nlog-octaves"],
    ["claim.nikon-nlog-toe-upper","limited_by","condition.nikon-nlog-octaves-band"]
  ]
}
```

</details>
