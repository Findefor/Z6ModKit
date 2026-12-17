# Nikon Z6 II · documented behavior

## Question and prediction

Does HDMI output depth alone determine the tone transform and card admission?
Test 1080p with 10-bit output and Standard against 4K, 8-bit and N-Log
controls. Distinguish menu selection, negotiated output and recording.
The [saved request control](avc-w8-pixel-audit.md#bar-profile) is not
a physical HDMI observation.

## Scope

[Russian reference](https://onlinemanual.nikonimglib.com/z7II_z6II/ru/) and
[English reference](https://onlinemanual.nikonimglib.com/z7II_z6II/en/).
C1.70 primary, C1.62 regression. Silence is unknown. Host rules are not
stock execution or hardware evidence. No camera access or modification.

<a id="documented-hdmi"></a>
## Documented controls

[HDMI recorder settings](https://onlinemanual.nikonimglib.com/z7II_z6II/en/11_connecting_to_computers_and_hdmi_devices_02.html#output_range)
and the [Russian counterpart](https://onlinemanual.nikonimglib.com/z7II_z6II/ru/connecting_to_hdmi_devices_244.html#advanced)
separate depth, Off/N-Log/HLG and View Assist. Nikon designates English
as authoritative; the Russian machine translation is a cross-check, not
independent evidence. See [normalized rules](../nikon/video.json),
[source keys](../nikon/sources.json) and [edition fingerprints](../nikon/manual.json).
These are documentation facts (project tag: static, **documentary** basis),
not a claim that both firmware versions implement each sentence.

| Movie selection, HDMI in use | What the documentation establishes |
| --- | --- |
| 8 bit + N-Log or HLG | Menu combination excluded. |
| 10 bit + N-Log or HLG | External only. View Assist changes preview, not recording. |
| UHD + 10 bit, tone Off | No card movie, even without the log restriction. |
| FHD 24/25/30/50/60p + 10 bit, Off, Standard requested | Card admission, effective Picture Control and actual link depth **unknown**. |
| FHD 100/120p or slow motion | No HDMI output. Not a control for ordinary FHD. |

Off is not a named Standard Picture Control. A compatible sink is necessary,
not a measurement. The [10-bit warning](https://onlinemanual.nikonimglib.com/z7II_z6II/en/11_connecting_to_computers_and_hdmi_devices_02.html#caution_10_bit_selected_for_output_data_depth)
nests the card restriction under UHD, not under every 10-bit selection.
The N-Log guide pp. 6–9 excludes Picture Controls during N-Log recording.
The RAW guide p. 18 describes Standard on the camera **monitor**, not
the RAW file. Neither positive availability nor a general FHD prohibition
follows. HDMI and internal encoding depth are not interchangeable.

Two scope warnings: the general UHD 50/60 passage selects 1080p output
resolution while the 10-bit warning describes 2160p25/30 footage. Preserve
both statements without predicting wire timing. The movie i-menu mentions
UHD for HDMI electronic VR suppression; the broader 10-bit warning is
not negated by that narrower list. Neither is evidence about IBIS or gyro data.

<a id="fhd-constructor"></a>
## Can the descriptor change depth without log flags?

Prediction: if a log flag is necessary for the wide descriptor, flags
00 at depth code 0 must fail to produce it. **Refuted** in this constructor.
Base 91ba58f, [stock extraction](mipu-avc-frame-identity.md#inputs-and-method),
ARM Thumb EG masters at runtime base 0x10020000. See hashes below.
The [checker](../../scripts/check_nikon_fhd.py) uses the existing
[depth callback, constructor and named formatter reads](../../scripts/compare_hdmi_card.py).
Both builds PASS: 36 rows each and identical cross-build results;
opposite master rejected. C1.70 constructor 0x10308EDA, C1.62
0x103086A2 (runtime, not offsets). Independent replay matched.

| Active / supplied mode bytes at CFG+4D4 | Stored | Pitch Y and C, 10 / 8 | C minus Y |
| --- | --- | --- | --- |
| 1920×1080 / 0,1,0 | 1920×1088 | 2880 / 1920 | 0x33B900 |
| 3840×2160 / 2,2,4 | 3840×2176 | 5760 / 3840 | 0xC70E00 |
| 1920×1080 / 2,2,4 | 1920×1088 | 2880 / 1920 | 0xC70E00 |

Both unaligned allocations round up to 512 bytes. At fixed depth the
format pair stays (1,2) for code 0 and (2,0) for code 1 with injected
flags 00/10/01. The crossed geometry isolates a mode-dependent plane
gap. The helper return is supplied as zero, property persistence is
substituted, flags and mode are inputs, not negotiated values. Nonzero
flags with 8-bit requests are synthetic negative controls, not menu states.
No pixels, encoder depth, physical outputs or card admission tested.
The [collector witness](avc-w8-selector.md#selector-rule) separately
refutes equating a saved request with an effective flag.

```sh
python3 scripts/nikon_behavior.py check --build C1.70
python3 scripts/nikon_behavior.py check --build C1.62
python3 scripts/nikon_behavior.py matrix
python3 scripts/nikon_behavior.py query mode=movie size=1080 fps=30 depth=10 tone=off hdmi=active pc_request=standard
python3 scripts/check_nikon_fhd.py --master-162 work/analysis/Z6_2_0162/eg1850_mas_0162a.bin --master-170 work/analysis/Z6_2_0170/eg1850_mas_01700.bin
```

Next: hold ordinary FHD and one named Picture Control constant, identify
the original output-state producer and observe the card gate in the same
offline execution. Do not equate any supplied flag with sink negotiation.

<a id="nikon-coverage"></a>
## Rule and menu regression at 1c26fda

[Offline commands and data contract](../nikon/README.md). Local review
17 December 2026. C1.70: **PASS**, 710 applicable rules; C1.62:
**PASS**, 703. Each profile ran 5,686 generated matching checks, including
negative cases for version-ineligible rules. Not 5,686 distinct camera
experiments. Both include 60 HDMI and 120 capture matrix rows. Independent
controls use printed pp. 169–170 and 608–610 of the reference. The 1.70
power-zoom rule fires only in that profile. A supplied FX result for
2160p60 generates a discrepancy, not an edit to the documented DX rule.

285 EN and 291 RU HTML snapshots, 11 secondary fingerprints. 380 default
table rows per language include headings and one explicitly excluded
Z7 II-only row. The scanner flags 1,266 EN and 1,158 RU passage occurrences
for review. Direct executable manual rules cite 228 EN pages on C1.70,
227 on C1.62. Coverage is not exhausted. Preserve uncertainty about
undocumented settings, actual connection, gyro data and sensor readout.
The documentation layer is not a firmware run. No new hardware evidence.

The page audit joins 295 topic pairs without treating translations as
separate witnesses. On C1.70, 532 EN candidate occurrences lack a direct
section link. This is a review count, not a count of missing rules.
All 180 baseline EN items have either an option token or a typed domain
record; 46 parameters are still selectors or editors with incomplete
domains. Both builds: zero pairwise contradictory effects in the current
predicate vocabulary. This cannot exclude aliases or prose contradictions.

**Request vs admission.** The [ML-L7 troubleshooting section](https://onlinemanual.nikonimglib.com/z7II_z6II/en/17_changes_made_via_firmware_updates_03.html#troubleshooting)
excludes simultaneous links. A supplied connected flag must not bypass
airplane mode, iPhone USB mode or competing USB/wireless connections.
Both start and stop were withheld in negative controls, while a local
button still works in the host model with airplane mode. The [C1.40
history](https://downloadcenter.nikonimglib.com/en/download/fw/560.html)
separates a 10-bit UHD 24/25/30 gimbal-button fix from UHD 50/60 jitter.
Neither is evidence of a current defect, a successful trigger or a wire rate.
Next: identify original request admission separately from recorder state.

**Tone control.** The [mid-range sharpening condition](https://onlinemanual.nikonimglib.com/z7II_z6II/en/07_the_i_menu_02.html#mid-range_sharpening)
is necessary, not sufficient. In the 1080p30 high-quality control the
format qualifies but active N-Log excludes Picture Control. Neither the
format nor a Standard RAW monitor preview establishes processed RAW.
A rejected Normal request at 1080p120 cannot prove sharpening was off.

Independent review caught false external starts, inconsistent readiness
under alerts, and table descriptions leaking into choices. Negative tests
cover these and a rejected 5:4 transfer from Z7 II. The final independent
pass also checked the radio counterexamples, both HDMI warning anchors,
17 reference capacity rows and the sharpening controls. The
[firmware graph](../../scripts/research_graph.py) indexes the stock
experiment below; the host graph separately cross-references its IDs.

<a id="nikon-notice"></a>
## Does the 10-bit request alone determine live N-Log?

**Refuted in a separate stock slice; both builds PASS.** This is not
the descriptor run above. Use the independent [main comparison](https://github.com/Findefor/Z6ModKit/blob/cb735a1b05850d4de58f5d4edcc0d32163ded541/docs/experiments/avc-display-notice.md#notice-contrast)
at `cb735a1`, functions `trace_display_notice.replay` and
`check_display_notice.validate`. Same EG masters, hashes and load base as
above. Keep the synthetic sink, movie state and depth request fixed;
if depth determines live property 0x1688, changing only request 0x126E
must not change it. Read the first observation, before repeat/removal.

| Case | Requested depth / N-Log bit | Isolated 3300 pass / later builder entries | Live 1688 | Profile dispatch |
| --- | --- | --- | --- | --- |
| connected | 10 / 1 | 0 / 19 | 1 | 2,1 |
| no_request | 10 / 0 | 0 / 19 | 0 | none |
| depth1 | 8 / 1 | 0 / 0 | 0 | none |
| queued | 10 / 1 | not delivered / 19 | 1 | 2,1 |

The 8-bit case is an injected request, not an available menu choice.
In `queued` the display edge and subscriber callback still occur; delivery
of its queued command to the controller is withheld. The builder is
invoked separately by the host. The record byte is **not** card admission.
There is no observed signal, HLG selection, frame geometry, Standard
identity, processed picture or card output here. Do not join traces.

**Scope correction.** The [profile card's statement about simultaneous
recording](https://github.com/Findefor/Z6ModKit/blob/cb735a1b05850d4de58f5d4edcc0d32163ded541/docs/experiments/avc-profile-state.md#state-result)
is too broad for its cited Nikon section: the explicit resolution-based
exclusion applies to UHD. The separate log exclusion still stands.
Ordinary FHD with tone Off remains unknown, not a positive counterexample.

Run the pinned checkout's existing public and master checks as specified
in the linked card. Stock JSON reproduced byte-for-byte across nine cases
per build (combined SHA-256 `763e7fdd5e53c53b256455162861e37ee3b9c998eabe2a0097020466222ef997`).
The [adapter](../nikon/README.md#compare-a-local-witness) reads those
observations only; changes require review. No new firmware harness.

<a id="nikon-semantic"></a>
## Semantic review and View Assist

Can we predict a change on the camera display without inferring a second
recording stream? **Documented**: [HDMI, Advanced](https://onlinemanual.nikonimglib.com/z7II_z6II/en/11_connecting_to_computers_and_hdmi_devices_02.html#output_range)
and Nikon's [N-Log guide p. 11](https://download.nikonimglib.com/archive4/ukAb9004pw1h04T6YWl79NI89Y45/Z7IIZ6II_TG_N-Log_En%28Gr%2901.pdf#page=11)
describe a viewing aid, not a change to the recorded image. In the 12
paired host cases, only the two active 10-bit log/HLG cases predict
enhanced contrast with unchanged footage. An Off or disconnected negative
control yields no such prediction, **not** evidence of identical streams.
The documented no-card limit on these two positive cases precludes using
them as an ordinary internal recording control. The independent
[display hold](avc-stop-pending.md) can repeat a packet; matching display
and recorder frame numbers is insufficient. Next discriminate using a
known assist toggle with the same source generation and profile, comparing
preview samples and the actual external recording tap, not W1 by default.
**Open**: assist property, tap identity, EVF versus panel and pixel behavior.

The [replay commands](../nikon/README.md#semantic-review) validate a fixed
1c26fda C1.70 cohort. All 532 passages have digest, occurrence, section and
disposition; no source paragraphs are stored. Ten ambiguous headings/notes
were resolved using surrounding lists and tables. All 46 previously
unbounded controls have a review: seven enumerations, five text constraints,
nine composite controls, eight contextual, four external and thirteen
without documented numeric bounds. A prior "selector" label is not a range.
The single-step matcher is separate from chronology. A failed initial review
exposed a false start at folder 999, stale focus/AF and remote indications,
and contradictory preview/input effects; these are regression controls.
C1.70 PASS (1,054 active rules) and C1.62 PASS (1,045): 8,985 generated
predicate checks per build, zero formal incompatible overlaps. Local audit:
532/532 exact identities, zero stale; three additional C1.62 no-link hits
are in the 1.70 update section. After corrections independent Astra xHigh
accepted the targeted controls on both builds, not the whole state space.
The graph comparisons are candidate joins, not transitive proof.
This is not exhaustive semantic verification of the full RU/EN text,
all U-bank contents, accessory menus or the physical camera.

<details>
<summary>Evidence graph · stock descriptor and boundary</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-fhd","label":"Z6 II HDMI depth and tone control: FHD vs UHD descriptor","anchor":"fhd-constructor",
  "runs":{
    "C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},
    "C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}
  },
  "scripts":["scripts/check_nikon_fhd.py","scripts/compare_hdmi_card.py","scripts/nikon_behavior.py","scripts/nikon_menu.py","scripts/nikon_sequence.py"],
  "conditions":"Synthetic geometry, supplied mode, allocation, ordinary helper result and effective flags. Original surface constructor and diagnostic field loads. Separately: pinned display, EDID and host-invoked builder comparison.",
  "limits":"Not a signal, Standard identification, menu admission, simultaneous recording, encoder depth or hardware test.",
  "nodes":[
    {"id":"object.nikon-fhd-constructor","label":"HDMI descriptor constructor","space":"runtime-code","addresses":{"C1.70":"0x10308EDA","C1.62":"0x103086A2"}},
    {"id":"condition.nikon-fhd","label":"Injected callback and snapshot inputs, no link negotiation, video data or card gate."},
    {"id":"claim.nikon-fhd","label":"A nonzero log flag is necessary for 2880-byte FHD pitches at supplied depth code 0.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"condition.nikon-notice","label":"Synthetic sink and separately invoked builder, no shared job with the FHD constructor or card gate.","anchor":"nikon-notice"},
    {"id":"claim.nikon-depth-alone","label":"The 10-bit request alone determines live property 1688 across the connected and no_request builder controls.","anchor":"nikon-notice","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-trigger","label":"Where are remote record requests admitted or rejected before original movie start, separately from recorder acknowledgement?","anchor":"nikon-coverage","evidence":["unverified"],"hypothesis":"open"},
    {"id":"question.nikon-resolution","label":"At UHD 50/60 with 10-bit selected, how do the documented 1080p menu fallback and 2160p25/30 footage statement relate to actual output timing?","anchor":"nikon-coverage","evidence":["unverified"],"hypothesis":"open"},
    {"id":"question.nikon-assist","label":"Does View Assist change only the preview on a matched generation with an unchanged recorded tap?","anchor":"nikon-semantic","evidence":["unverified"],"hypothesis":"open"},
    {"id":"question.nikon-standard","label":"1080p + HDMI 10 bit + Standard: do original controls admit concurrent card recording with the requested Picture Control effective?","anchor":"documented-hdmi","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["question.nikon-assist","depends_on","claim.avc-w8-display-hold"],
    ["question.nikon-assist","depends_on","claim.avc-w8-source"],
    ["question.nikon-assist","limited_by","condition.nikon-fhd"],
    ["claim.nikon-depth-alone","limited_by","condition.nikon-notice"],
    ["question.nikon-standard","depends_on","claim.nikon-depth-alone"],
    ["question.nikon-trigger","limited_by","condition.nikon-fhd"],
    ["question.nikon-trigger","depends_on","claim.avc-w8-full-start"],
    ["question.nikon-resolution","limited_by","condition.nikon-fhd"],
    ["question.nikon-standard","depends_on","question.tone-to-card-generation"],
    ["claim.nikon-fhd","limited_by","condition.nikon-fhd"],
    ["question.nikon-standard","depends_on","claim.nikon-fhd"],
    ["question.nikon-standard","depends_on","claim.avc-w8-selector-zero"],
    ["question.nikon-standard","limited_by","condition.nikon-fhd"]
  ]
}
```
</details>
