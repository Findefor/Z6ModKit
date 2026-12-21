# N-Log ROM: testing an affine input correction and separating the shadow residuals

<a id="nikon-nlog-affine"></a>
## Question and inputs

**C1.70 PASS; C1.62 PASS (decisive regression). Affine-input
hypothesis refuted for each formula. Hardware NO-GO.** The
[fixed toe comparison](nikon-nlog-toe.md#nikon-nlog-toe) rejected
two prescribed shapes at the nominal input. Can changing only the
input scale and offset rescue either shape at the original knots
`544`, `6400` and `29440`? These three coordinates were specified
before the run. Test them with their original ROM words, not samples
from an interpolated table. Compare G with R independently of the
model residual that remains in the byte-identical R/B tables.

Use the [prior authenticated ROM reader](../../scripts/check_nikon_nlog_octaves.py)
to read the stock EG masters again. The load base is `0x10020000`.
Check all three identity grids and all six consecutive 205-word
little-endian tables per build; the two copies of each channel agree.
The model pin only checks the grid coordinates. The endpoint used is
stock `32767`, not the model's `32768`. The padded ROM payload hashes
match the original uploads recorded in the [#65 baseline](nikon-nlog-scale.md#nikon-nlog-rom-domain).

| Build | RGB ROM start (runtime / file offset) | Identity grid addresses (runtime) | R0 witness offsets in the file, in order |
| --- | --- | --- | --- |
| C1.70 | `0x11C164AE` / `0x01BF64AE` | `0x108B0C90`, `0x108B0E30`, `0x108B0FD0` | `0x01BF6508`, `0x01BF6578`, `0x01BF662C` |
| C1.62 | `0x11BFDB1E` / `0x01BDDB1E` | `0x108AE110`, `0x108AE2B0`, `0x108AE450` | `0x01BDDB78`, `0x01BDDBE8`, `0x01BDDC9C` |

The runner verifies the two master hashes below and the local inputs:
[#65 JSON](nikon-nlog-scale.md#reproduce)
`b51892b71cf2a824e646099e2f14a3926624db5f865bb25f6c76cdf5c42ec0b4`,
[Nikon N-Log Specification v1.0.0 §2](https://download.nikonimglib.com/archive4/WWuOR00CGNjC04dNyIW74y9tBN58/N-Log_Specification_%28En%2901.pdf)
`037f4dbd8bce2e63b17e3400588131e4b3a17c12fe058320b30de17a907715b4`,
[formula transcription](../../scripts/check_nlog_tables.py)
`38a9ca0275a2a10f3f8f79823e03687f6804670b6434effc763653a115aabf11`, and
[`mipu_model.c:tone_knots`, pin `663416a2`](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/mipu_model.c)
`382c2c69925c40a2e9d428a23c6be54e34a926e070869a1eac5fd7301c771e72`.
No firmware code or emulator runs; no reconstructed pixels are used.

<a id="nikon-nlog-affine-result"></a>
## Three-knot obstruction

The zero-based indices `45`, `101` and `191` contain the same words
in **every R/G/B bank** in both builds:

| x | R0/R1 | G0/G1 | B0/B1 | Accepted unquantized output |
| ---: | ---: | ---: | ---: | --- |
| 544 | 13186 | 13186 | 13186 | `[13185.5, 13186.5]` |
| 6400 | 24995 | 24995 | 24995 | `[24994.5, 24995.5]` |
| 29440 | 32572 | 32572 | 32572 | `[32571.5, 32572.5]` |

Let `z(x)=a*x+b`, then `r=z/2203.597` on the nonnegative input
domain of the two models. Hold every other coefficient fixed:
`F1=32*NikonNLog(r)+24*r`, and
`F2=32*NikonNLog(r*exp(0.005*r))`. The comparison permits
any real `a,b` with an admissible input at each tested knot, not
just small shifts. Clamping to `[4096,32736]` cannot contribute
to the three interior bins. Each formula increases on either side
of its documentary join and jumps upward by about 4.145 words there.
The first inverse bin lies below its join and the other two above.
On the logarithmic branch both formulas agree identically.

Invert each closed word bin by bracketing its boundaries. The runner
transcribes the curve independently in 48-digit decimal arithmetic,
bisects and pads the bounds outward by `1e-10` input units, and
rechecks the bracket signs. If both high knots fit, the two affine
parameters imply the identity
`z(544) = (1+t)*z(6400) - t*z(29440)`, with `t=5856/23040`.
Apply the signed weights to the interval endpoints to obtain an outer
bound, without sampling gains or offsets. A disjoint inverse interval
at `544` rejects the affine model even if each formula may pick its
own parameters, so sharing parameters cannot help.

| Formula | `z(544)` allowed by the two high knots (approx.) | `z(544)` needed by ROM (approx.) | Gap in input units | Largest output at 544 allowed by anchors (approx.) |
| --- | --- | --- | ---: | ---: |
| F1 | `[540.898849, 544.008378]` | `[544.064292, 544.191729]` | 0.055914 | 13185.061194 |
| F2 | `[540.898849, 544.008378]` | `[544.148495, 544.275909]` | 0.140117 | 13184.400128 |

The maximum output is below `13185.5` in both cases. This
counterexample also excludes any separate affine input for just R,
just G or just B across these same knots, since their words coincide.

**Discriminating control:** keep both original high words and replace
only `13186` by the rounded fixed prediction, `13185` for F1 or
`13184` for F2. The identity `z=x` fits all three bins in each
respective control. The original upper-branch errors remain
`+0.497648` and `-0.496920` (prediction minus word), inside the
half-word bins. **Negative control:** increase only each synthetic
toe word by three; the certificate rejects `13188` and `13187`,
respectively, without changing either high word. The public tests
also admit rounded synthetic words at a non-identity input transform
and cross-check the decimal formula against the previous transcription.
Only the designated control words are substituted; both build results
come from the original words. C1.62 reproduces all decisive bounds,
controls, bank hashes and shadow rows.

<a id="nikon-nlog-affine-shadows"></a>
## Separate R/B residual and G−R contrast

For all positive original toe coordinates (`x=1…704`, 50 nodes),
report `e_RB = ROM_R − clip(F(x))` at the unmodified nominal input
and independently `Δ_G = ROM_G − ROM_R` at the same coordinate.
Then the G residual is `e_RB + Δ_G` by definition, not an independent
fit. The R/B residual changes sign; its extrema do not coincide with
the peak G contrast.

| Comparator | R/B minimum (x=12) | R/B maximum (x=224) | R/B RMS | R/B matches, ±0.5 |
| --- | ---: | ---: | ---: | ---: |
| F1 | −10.0806 | +3.0837 | 2.9162 | 6/50 |
| F2 | −9.9685 | +3.9548 | 3.2399 | 3/50 |

G stays at 4096 through `x=4` and first leaves the floor at `x=5`;
R/B leave it at `x=1`. All **44** original nodes at `x=1…512`
have a negative G−R; the largest difference is **−394 words at
`x=8`** (`4251−4645`). G−R is `−3` at `512` and zero at `544`
and every later knot. At `544`, however, the R/B residual is still
**+1.0046 / +1.6656 words** for F1/F2 before any affine correction,
and at least **+0.9388 / +1.5998 words** even if the affine correction
is allowed to vary over all fits to the two high bins (bounds rounded
down). A differential larger than one word also cannot
come from two half-word bins applied to the same prediction. Thus
the G-specific deviation and the common R/B residual must be treated
separately. This does not identify a channel correction algorithm or
show where the difference is introduced in a running camera.

## Evidence limits and next question

`static`: refutes a global affine input-only rescue of the **two
prescribed composites** at half-word tolerance; it leaves nonlinear
remaps, other transfer formulas, physical input calibration and
interpolation open. This refines, not replaces, the fixed-input
conclusion. It does not establish a physical curve, stock rounding,
packing, a live register commit or a recording feature. The first
missing transition is calibrated scene exposure/color basis →
same-generation RAW and N-Log register commit. Keep a separate
undisturbed witness for any future nonlinear model, and do not infer
the physical transition from a better fit to ROM words.

## Reproduce privately

From the repository root at `e576838` plus this change, `$py` is the
existing arm64 Python (3.9.6), `$baseline` is the private #65 two-build
JSON, `$model` is the local pinned `qemu/` source directory, `$spec`
is the local Nikon PDF, and `$m170`/`$m162` are the extracted masters.

```sh
"$py" -B -m unittest discover -s tests -p test_nikon_nlog_affine.py
"$py" -B scripts/check_nikon_nlog_affine.py --model "$model" --nikon-spec "$spec" \
  --baseline "$baseline" --master-170 "$m170" > work/affine-170.json
"$py" -B scripts/check_nikon_nlog_affine.py --model "$model" --nikon-spec "$spec" \
  --baseline "$baseline" --master-170 "$m170" --master-162 "$m162" > work/affine-verified.json
```

Five targeted tests and all 16 N-Log tests passed. The private
two-build output SHA-256 is
`d79cbe14cf3627a8400950ac83932398de39498a06d4b103820efba41824e48b`.
Keep the masters, full output and private input baseline local.

<details>
<summary>Evidence graph · affine obstruction and channel split</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-nlog-affine",
  "label":"Three original N-Log ROM knots reject affine input correction for F1 and F2",
  "anchor":"nikon-nlog-affine",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_nlog_affine.py","scripts/check_nikon_nlog_toe.py","scripts/check_nikon_nlog_octaves.py","scripts/check_nlog_tables.py"],
  "conditions":"Original EG words at ROM coordinates 544, 6400, 29440 and shadow knots below 736; fixed F1/F2, 4096 floor and 32736 rail, closed half-word bins.",
  "limits":"Static ROM-word test, not interpolation, physical exposure/color basis, algorithm attribution, or live register commit.",
  "nodes":[
    {"id":"claim.nikon-nlog-affine-fit","label":"An affine input remap alone makes either fixed F1/F2 compatible with the three original half-word bins.","anchor":"nikon-nlog-affine-result","evidence":["static"],"hypothesis":"refuted"},
    {"id":"claim.nikon-nlog-affine-shadow-split","label":"G-R differs at 44 stock shadow knots, and the R/B residual still exceeds half a word at x=544 where G-R is zero.","anchor":"nikon-nlog-affine-shadows","evidence":["static"],"hypothesis":"supported"},
    {"id":"question.nikon-nlog-affine-live-input","label":"Which same-generation exposure and color basis accompany live RAW and N-Log register commit?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[["exp.nikon-nlog-affine","depends_on","exp.nikon-nlog-toe"]]
}
```

</details>
