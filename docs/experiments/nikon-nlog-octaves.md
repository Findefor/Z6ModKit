# N-Log ROM shape: octave invariant and a linear term

<a id="nikon-nlog-octaves"></a>
## Question and inputs

**C1.70 PASS; C1.62 PASS (decisive regression). Hardware NO-GO.**
The [previous octave check](nikon-nlog-scale.md#nikon-nlog-rom-domain)
refuted an exact scaled pure logarithm, but did not identify the
extra shape. Test whether the above-join ROM words are compatible
with `f(x)=A ln(x)+B x+C` and which documentary units survive.
This is a numerical description in widened LUT-index units, not an
algorithm attribution.

Read both original masters, hash-verified against the
[prior conditioner and upload evidence](nikon-nlog-scale.md).
The six consecutive 205-word LE windows at runtime `0x11C164AE`
(C1.70) and `0x11BFDB1E` (C1.62) match the six prior uploaded
windows when each is zero-padded by two bytes. EG runtime load base:
`0x10020000`. The two banks within each of R, G and B are identical;
analyze all three channels separately. Read all three stock identity
grids per build (runtime addresses in the prior report). The first 204
indices match the pinned model coordinates; the stock identity ROM's last
word is 32767 versus 32768 in the model. The actual ROM curve already
reaches its 32736 output rail at index 30464. No saturated point or
`x=0` is used in the log test, but every stored knot is listed locally.
There is no interpolated, evaluated model or reconstructed source
sample in the ROM tests.

Inputs checked: prior private two-build JSON SHA-256
`b51892b71cf2a824e646099e2f14a3926624db5f865bb25f6c76cdf5c42ec0b4`;
[Nikon N-Log specification v1.0.0, §2](https://download.nikonimglib.com/archive4/WWuOR00CGNjC04dNyIW74y9tBN58/N-Log_Specification_%28En%2901.pdf)
SHA-256 `037f4dbd8bce2e63b17e3400588131e4b3a17c12fe058320b30de17a907715b4`;
[formula transcription](../../scripts/check_nlog_tables.py)
SHA-256 `38a9ca0275a2a10f3f8f79823e03687f6804670b6434effc763653a115aabf11`;
[model main pin `663416a2`](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/mipu_model.c),
`mipu_model.c:tone_knots` SHA-256
`382c2c69925c40a2e9d428a23c6be54e34a926e070869a1eac5fd7301c771e72`.
Model source is used **only** to check the index grid. No QEMU or
Unicorn run, gains, matrices, synthetic RAW or pixel transfer.

<a id="nikon-nlog-invariant"></a>
## Direct octave and quantization results

Let `Δ(x)=f(2x)−f(x)`. Then `2Δ(x)−Δ(2x)=K=A ln(2)`:
both `B` and `C` cancel. If each stored integer has error at most
½ ROM word, the integer invariant `D=3y(2x)−2y(x)−y(4x)`
admits `K∈[D−3,D+3]`. Each channel has 194 positive unsaturated
knots and 105 available triples. A common constant over all 105 is
refuted: intersected lower/upper bounds are 3326/12 for R/B and
3326/−301 for G (empty). Thus this is not the whole toe-to-rail curve.

The prior result fixes the test band from index 736 (upper end of
the join bracket) to before index 30464 (first rail). Independently
check that this is exactly the band at or above the source log-join
output in **both** documentary units, i.e. at least 14471.372 in
ROM-word units. This is an output comparator, not a measured input
exposure. Indices 736–30208 supply **144** real knots and **55**
complete triples in each channel. Values agree across R/G/B here:

| Start x | Δ(x) | Δ(2x) | D |
| ---: | ---: | ---: | ---: |
| 1024 | 3338 | 3349 | 3327 |
| 2048 | 3349 | 3372 | 3326 |
| 4096 | 3372 | 3416 | 3328 |

Across all 55, the counts of D=3325/3326/3327/3328/3329 are
**4/10/20/14/7**. The octave-only intersection is **[3326,3328]**.
It admits 3327.106466688 (`150 ln(2) × 32`) but excludes
3330.358770174 (`150 ln(2) × 32768/1023`). It does **not**
separate the exact integers 3326, 3327, 3328.

Use the other actual knots to distinguish them. For each arbitrary
ordered trio above the join, subtract the linear interpolation of
the two **endpoint values** from the middle value. This linear
contrast cancels B and C algebraically; it does not create samples.
Its coefficient on K is the same contrast of `log₂(x)`, positive
by concavity, and the propagated uncertainty is ±1 ROM word.
Intersecting all such bounds gives **[3327.067332453, 3327.122785569]**.
Limiting triples are (2560, 8704, 30208) and (1216, 6400, 29440).

Separately, for each fixed candidate K require
`y−½ ≤ K log₂(x)+B x+C ≤ y+½` at each of the 144 knots.
For each pair, subtract the two constraints to obtain a bound on
B; intersect and then intersect the C strips. All three integers
and 3330.358770174 have empty B intersections. At 3327.106466688
there is a joint solution: **B∈[0.010891047883, 0.010892736661]**
ROM words per index, excluding B=0. One joint solution is
`B=0.010891892272, C=−17141.673519` (values rounded for display).
The ordinary ROM on the same x-band is a negative control: its
octave lower/upper bounds **7093/1462** are reversed. Synthetic
rounded log-plus-linear and pure-log controls admit their respective
known slopes. Only the ROM comparison supports a nonzero B here.
The intervals are conservative for ties; no claim about the ROM
generator's rounding mode.

<a id="nikon-nlog-holdout"></a>
## No-refit holdout

The split is by increasing knot ordinal: fit on 0,3,6,… (48
knots); predict the remaining 96 from that fixed region of B/C
values. No holdout contributes to the coefficient or prediction
envelope. At `150 ln(2) × 32`, **96/96** recorded
half-word bins intersect their prediction envelope. This does
not mean every parameter pair in that envelope reproduces every
knot. Choosing the midpoint of the feasible B interval and then
the midpoint of the C interval at that B misses
four bins (indices 17152, 27648, 27904 and 29440; max error
0.5871 word). Exact K=3327 is a negative: calibration alone is
feasible, but at x=1280 its frozen envelope [17214.5337, 17214.5978]
misses the 17214 word's upper bound 17214.5. The separate
all-144 strip check above tests joint compatibility; it is not
scored as holdout performance. The unit test alters a held-out
word and verifies the region and all prediction intervals stay
unchanged. C1.62 reproduces all decisive numbers, all six payload
hashes and the unchanged holdout predictions.

## Physical normalization remains open

The identifiable K is a slope in **ROM word space**. A zero-origin
rescale `x→sx` moves `A ln(s)` into C and scales the coefficient of
the linear term if that term is expressed in scene units. It is not
possible here to separate scene normalization, offset, or color
basis from these coefficients. A good ×32 output-unit hypothesis
does not identify HDMI code packing; a positive B does not locate
a physical gain, the tone generator, or actual MIPU arithmetic.
For example, the same functional family is a pure log of the
nonlinear index `x·exp(Bx/A)` plus C.
The tested toe, saturation and upper-band knots do not establish
interpolation or scene-to-index behavior. The first missing
transition is still calibrated scene exposure / color basis to the
same generation's RAW and N-Log register commit. No live N-Log
recording, HDR/HDMI output, or physical measurement is claimed.

## Reproduce privately

`$baseline` is the hash-matched [#65](nikon-nlog-scale.md#reproduce)
two-build JSON; `$model` is its offline model source directory,
`$spec` the local PDF, and `$m170`/`$m162` the extracted masters.
Use C1.70 alone first, then add C1.62 for decisive comparison.

```sh
"$py" -B -m unittest discover -s tests -p test_nikon_nlog_octaves.py
"$py" -B scripts/check_nikon_nlog_octaves.py --model "$model" --nikon-spec "$spec" \
  --baseline "$baseline" --master-170 "$m170" --master-162 "$m162" > work/octaves-verified.json
```

Verified private two-build JSON SHA-256:
`54fa352510e2dc6d438da1c5d541e36d7db8a74e51c02e13d1b429e96969f614`.

<!-- research-graph -->
```json
{
  "id":"exp.nikon-nlog-octaves",
  "label":"Exact ROM-knot octave and quantization contrasts for the N-Log upper band",
  "anchor":"nikon-nlog-octaves",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_nlog_octaves.py","scripts/check_nlog_tables.py"],
  "conditions":"Static authenticated EG ROM windows and stock identity grids checked against the pinned model grid; original knots only, no emulator execution.",
  "limits":"Upper-band quantization compatibility in ROM units only. Fixed holdout midpoint misses four knots. No physical normalization, packing, calibration or live recording.",
  "nodes":[
    {"id":"condition.nikon-nlog-octaves-band","label":"Original unsaturated ROM knots above both documentary log-join output comparators; not a measured scene exposure boundary.","anchor":"nikon-nlog-invariant"},
    {"id":"claim.nikon-nlog-octaves-linear","label":"All 144 upper-band knots per RGB channel admit the documentary logarithmic coefficient in 32 ROM units per code and a strictly positive linear term under half-word quantization.","anchor":"nikon-nlog-invariant","evidence":["static"],"hypothesis":"supported"},
    {"id":"claim.nikon-nlog-octaves-whole","label":"One constant octave invariant plus half-word quantization describes the complete positive unsaturated ROM domain.","anchor":"nikon-nlog-invariant","evidence":["static"],"hypothesis":"refuted"},
    {"id":"claim.nikon-nlog-octaves-heldout","label":"The 32-unit candidate's calibration-only envelope overlaps every held-out bin; this does not establish exact prediction by its chosen midpoint.","anchor":"nikon-nlog-holdout","evidence":["static"],"hypothesis":"supported"}
  ],
  "edges":[
    ["exp.nikon-nlog-octaves","depends_on","exp.nikon-nlog-scale"],
    ["claim.nikon-nlog-octaves-linear","limited_by","condition.nikon-nlog-octaves-band"],
    ["claim.nikon-nlog-octaves-linear","refutes","claim.nikon-nlog-scale-exact"],
    ["claim.nikon-nlog-octaves-heldout","depends_on","claim.nikon-nlog-octaves-linear"]
  ]
}
```
