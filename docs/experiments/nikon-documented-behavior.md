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
    {"id":"condition.nikon-sequences","label":"Generated documentary triggers, not observed wake, renewed link negotiation, live Picture Control or media readiness.","anchor":"nikon-consequences"},
    {"id":"question.nikon-resume","label":"After standby closes HDMI, when do wake, link reclassification and a fresh movie request actually occur?","anchor":"nikon-consequences","evidence":["unverified"],"hypothesis":"open"},
    {"id":"question.nikon-standard","label":"1080p + HDMI 10 bit + Standard: do original controls admit concurrent card recording with the requested Picture Control effective?","anchor":"documented-hdmi","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["question.nikon-resume","limited_by","condition.nikon-sequences"],
    ["question.nikon-resume","depends_on","claim.nikon-report"],
    ["question.nikon-resume","depends_on","question.nikon-ack"],
    ["question.nikon-standard","depends_on","question.nikon-pc-render"],
    ["question.nikon-standard","depends_on","question.nikon-uploader"],
    ["question.nikon-standard","depends_on","question.nikon-ack"],
    ["question.nikon-standard","depends_on","claim.nikon-pc-pixels"],
    ["question.nikon-standard","depends_on","claim.nikon-lower"],
    ["question.nikon-standard","depends_on","claim.avc-w8-full-start"],
    ["question.nikon-standard","depends_on","question.nikon-wide"],
    ["question.nikon-assist","depends_on","claim.nikon-assist-banks"],
    ["question.nikon-assist","depends_on","claim.nikon-assist"],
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

<a id="nikon-joined"></a>
## FHD 30p, 10-bit request, Off, ordinary Standard

**Prediction.** If the wide layout alone prevents lower recording, an
otherwise armed mode-7 card lane cannot enqueue its actual W1 descriptor.
If it suffices to admit a recording, withholding OPEN or phase should not
matter. Both predictions fail in this model. **Upper START remains open.**
The earlier constructor and notice results above describe separate probes.
See the later [upper request](#nikon-admission) and
[mode-7 development](#nikon-developed) tests below.

[Replay](../nikon/README.md#stock-replay) · EG load base 10020000 ·
addresses below are runtime, C1.70 / C1.62. Both pinned masters **PASS**.
Sources: existing [selector](avc-w8-selector.md#selector-rule),
[producer](avc-stop-pending.md#avc-producer) and
[board baseline at b07f946](https://github.com/Findefor/Z6ModKit/tree/b07f9469bc64d0ab92126c3760d50a9f463cfefd/scripts).
Only the public methods are reused. The firmware and model inputs remain local.

1. Supply HPD samples, depth 126D=0 and request 126E=0, prerequisites and
   synthetic EDID (VIC 34). Schedule the native IRQ 84h handler, 16 bursts
   of eight bytes per block, two blocks. Board resources, wait services,
   responses and dispatch timing are modeled. Mask 16 times out; mask 2
   requires the native callback. A stale status on the missing extension
   is not a successful second block. The parser and dispatch give class 1,
   4206101E → 42061200. No delivery, class 2, three samples, partial
   response, error and 8-bit controls distinguish setup from a real link.
2. Run the stock builder, property updates and resolver. Live 16A5/1688/16BF
   = 0/0/0. N-Log control: 0/1/0 with a record also named STANDARD
   (119EE338 / 119D59E8). This does **not** identify the ordinary profile.
   Feed 161E/1620/1624 = 1/4/0 through the batch service. Provision movie
   selection C1E=1 with C1F=0 through 102058D6…10205904, read back E01
   (84 bytes) then reload at 103D911C / 103D82EC. Ordinary STANDARD points
   to 119EF678 / 119D6D28, converted bytes 140/136/132; NEUTRAL selects
   119EF728 / 119D6DD8, 136/132/130. Missing record: no pointer.
   The probe invokes the converter on the snapshot. It does not show
   those numbers being used by the image processor.
3. Full builder with movie key 168C=1 sets record+18 and changes the
   settings gate 1→2. Host invokes lane API (0,1,0) and drains both
   original queues. The native mask-2 packet sets template bit 2;
   snapshot +AC=4, +4D4=0/1/4, mode/job 7/9. Omit lane, disable it or
   retain the partial builder: 29/6. No proof that HPD itself enables
   the lane. The rectangle was zero; allocation and a 1920×1080 display
   rectangle are supplied separately, not read from a connected sink.
4. Same CPU and RAM through the stock pool, original registration,
   frame eligibility and queue. Host schedules mode-zero phase 3 and
   factory slices, not a shutter press. No host store to +16BC. Verify
   the full +4F0…+547 profile and format on the frame's CFG at the
   submit BL (1026B432 / 1026B2F6). With phase held, direct A8 control
   never reaches submit despite OPEN. Without lower OPEN the marked
   frame reaches submit but returns 0. With both, result 1, queue depths
   [1,0], slot 0 used. Neither a wake nor storage width proves admission.
5. The separate native mapper control uses a supplied property checkpoint:
   raw 4 → preset (1,2,0), versus raw 0 → 120p. The movie run supplies
   (1,2,0) to lower OPEN and verifies the guest ROM copy from 1091D754 /
   1091ABD4, 1920×1080, 30000/1001, grouping 3, 15 samples. No mixed-rate
   witness. See [cold admission](avc-w8-full-movie.md#full-start) for a
   different guest without this supplied OPEN; its success is not inherited.

| FHD30 path | W8 pitch | HDMI pitch | W1/card pitch |
|---|---:|---:|---:|
| depth 0, mode 7 | 3024 | 2880 | 1920 |
| depth 1, mode 6 | 2016 | 1920 | 1920 |

The 2014×1130 W8 object, HDMI descriptor and 1920×1088 card backing
are distinct. The pinned live IIP model reads only 1920 bytes per row
from W8 (chroma gap 342420h) and writes W1 (gap 1FFE00h). Changing the
tail leaves output equal, changing the first active byte does not. This
is a **byte-prefix** path, not demonstrated packed-Y/C conversion.
The prior [mode-6 MIPU result](avc-stop-pending.md#avc-w8-source) used
2012×1130 at pitch 2016. Its RAW origin and tone processing cannot be
assigned to the wide path. The model here starts with supplied W8 bytes.

16 frame records (four at a time), 15 submits, 3,240 ordered transactions
per submit. First six native inputs 3/1/2/6/4/5. Model DMA reads only
pair 3 for the I_PCM IDR; 14 all-skip P pictures repeat it despite 15
distinct Y inputs. Native STOP/finalization, 3,281,107 bytes, both SHA-256
`7ec1fb484ba994425ed741fa72146a6db01d53ded5c598a99a589efe12379e3b`.
Edit start 1001, composition offsets 3003/0/0 × 5. All AUs, timestamps,
positions and sizes cross-checked against ffprobe; all 15 decoded frames
match the same 8-bit 4:2:0 reference. Only the raw verification pipe resets
timestamps. No B-frame encoder fidelity, playback quality or internal
10-bit claim. Legacy 60/120-sample pixel and producer regressions PASS
on both, including stale controls. Independent Astra xHigh acceptance
passed on both, including an observer of live settings at all 15 submits
and a rejected single-byte profile mutation. Public suite: 386 tests,
7 skipped.

<a id="nikon-assist"></a>
## Candidate View Assist differential

Compare [display curves](../../scripts/trace_display_curves.py) to the
joined resolver. On each build, one CPU per scenario, saved 126F=0→1→0
through the batch service. Callback 1033A9DA / 1033A066 reads saved 126E
and 12A4 plus extended gates, **not** a direct test of live 1688/16BF.
With accepted N-Log the live 1689 and snapshot +470 follow 0→1→0.
The local 112-byte producer differs only at +2B, its 252-byte packet
only at +A8. Paired HDMI structures are byte-identical. Both revert
exactly. With Off, no delivered report, or 8-bit request, no change.
C1.70 PASS; C1.62 PASS. Fixed family, flags, rectangle and allocation;
packet helpers skip locks, history and asynchronous scheduling. Candidate
menu binding only. This supports separate command parameters, **not**
independent pixels, EVF identity, HLG equivalence or an unchanged actual
recording. Trace the UI resource and follow the same frame at both taps.

<details>
<summary>Evidence graph · joined stock probes</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-output",
  "label":"Stock FHD30 display, Picture Control and conditional card path",
  "anchor":"nikon-joined",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":[
    "scripts/check_nikon_joint.py",
    "scripts/check_nikon_profile.py",
    "scripts/check_nikon_output.py",
    "scripts/check_nikon_wide.py",
    "scripts/check_nikon_assist.py",
    "scripts/avc_producer_config.py",
    "scripts/avc_producer_stream.py",
    "scripts/avc_pixel_planes.py",
    "scripts/check_avc_pixels.py",
    "scripts/verify_movie_file.py"
  ],
  "conditions":"Synthetic sink, dispatched firmware fragments, supplied lane, geometry, phase and lower OPEN. Independent assist matrix and independent rate mapper.",
  "limits":"No physical link or recording, UI START, profile-to-pixel proof, packed MIPU conversion or EVF identity.",
  "nodes":[
    {"id":"condition.nikon-joined","label":"Host-scheduled stock fragments, supplied depth, tone, PC and format, synthetic sink, lane enable, geometry, phase and lower OPEN. No upper approval.","anchor":"nikon-joined"},
    {"id":"condition.nikon-packets","label":"Candidate key, fixed geometry and frame-packet slices without live history or a recorder.","anchor":"nikon-assist"},
    {"id":"object.nikon-submit","label":"Card-lane BL to AVC submit","anchor":"nikon-joined","space":"runtime-code","addresses":{"C1.70":"0x1026B432","C1.62":"0x1026B2F6"}},
    {"id":"object.nikon-reload","label":"Saved movie profile reload","anchor":"nikon-joined","space":"runtime-code","addresses":{"C1.70":"0x103D911C","C1.62":"0x103D82EC"}},
    {"id":"object.nikon-assist","label":"Candidate assist resolver","anchor":"nikon-assist","space":"runtime-code","addresses":{"C1.70":"0x1033A9DA","C1.62":"0x1033A066"}},
    {"id":"claim.nikon-report","label":"Two complete synthetic EDID blocks, the native notice and a class-1 response permit live depth code 0; withholding dispatch defeats it.","anchor":"nikon-joined","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-ordinary","label":"Off: ordinary STANDARD and NEUTRAL select distinct stock records and converted parameter triples; a name alone is insufficient.","anchor":"nikon-joined","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-lane","label":"After the full builder, a supplied lane enable survives the snapshot filter: 7/9 versus 29/6 without it.","anchor":"nikon-joined","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-lower","label":"FHD30 mode 7/9, Off, STANDARD: supplied phase and lower OPEN yield a native AVC enqueue. Held phase and unopened service do not.","anchor":"nikon-joined","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-wide","label":"Model W8 3024-byte pitch to W1 1920: guest MOV has 15 samples at 30000/1001. Modeled IDR reads only submission three.","anchor":"nikon-joined","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-wide-tail","label":"The modeled IIP conversion consumes all 3024 bytes per row and demonstrates packed ten-bit conversion.","anchor":"nikon-joined","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-assist","label":"126F 0/1/0 with accepted N-Log changes the local command and restores it, with no change in the paired HDMI command.","anchor":"nikon-assist","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"question.nikon-wide","label":"How does the original mode-7 MIPU job populate the 3024-byte rows and which bits reach W1?","anchor":"nikon-joined","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.nikon-report","limited_by","condition.nikon-joined"],
    ["claim.nikon-ordinary","limited_by","condition.nikon-joined"],
    ["claim.nikon-lane","limited_by","condition.nikon-joined"],
    ["claim.nikon-lower","limited_by","condition.nikon-joined"],
    ["claim.nikon-wide","limited_by","condition.nikon-joined"],
    ["claim.nikon-wide-tail","limited_by","condition.nikon-joined"],
    ["claim.nikon-assist","limited_by","condition.nikon-packets"],
    ["claim.nikon-ordinary","depends_on","object.nikon-reload"],
    ["claim.nikon-ordinary","depends_on","claim.nikon-report"],
    ["claim.nikon-lane","depends_on","claim.nikon-report"],
    ["claim.nikon-lower","depends_on","claim.nikon-lane"],
    ["claim.nikon-lower","depends_on","claim.nikon-ordinary"],
    ["claim.nikon-lower","depends_on","object.nikon-submit"],
    ["claim.nikon-lower","depends_on","claim.avc-w8-rec-fields"],
    ["claim.nikon-wide","depends_on","claim.nikon-lower"],
    ["claim.nikon-wide","depends_on","claim.avc-producer-mode"],
    ["claim.nikon-wide-tail","depends_on","claim.nikon-wide"],
    ["claim.nikon-assist","depends_on","object.nikon-assist"],
    ["claim.nikon-assist","depends_on","claim.nikon-report"],
    ["question.nikon-wide","depends_on","claim.nikon-ramp"],
    ["question.nikon-wide","depends_on","claim.nikon-lowbits"],
    ["question.nikon-wide","depends_on","claim.nikon-packing"],
    ["question.nikon-wide","depends_on","claim.nikon-mipu"],
    ["question.nikon-wide","depends_on","claim.nikon-developed"],
    ["question.nikon-wide","depends_on","claim.nikon-wide-tail"],
    ["question.nikon-wide","depends_on","claim.avc-w8-source"],
    ["question.nikon-wide","depends_on","claim.avc-w8-crop"]
  ]
}
```
</details>
<a id="nikon-admission"></a>
## Earlier request: does the rejection identify an HDMI block?

**No in this fixture.** On each build a fresh CPU carries the synthetic
sink, profile and full builder through a real upper request, *not*
through a successful START. Reuse [boot](avc-stop-pending.md#avc-w8-upper-start)
and [slot](avc-stop-pending.md#avc-w8-media-admission) methods. Host
schedules startup fragments, four reports, a mode change, resubmission
of the format batch after normalization, and the property task.
No mounted medium, capacity response, forced readiness, lower OPEN or
hardware. This negative result and the successful lower MOV must not be
concatenated. Run **PASS** C1.70 / C1.62; real simultaneous use **open**.

The original 46-key subscriber receives 1B0C=1 and 168C=1 and writes
+18C and +35. The request (1045A618 / 10459744) sees ready=1, slot
class 0, free bytes 0 and returns zero into a poisoned result byte.
All seven arms visit the missing-slot branch 10459C36 / 10458D62.
The table reports the actual pair at 1045A69E / 104597CA, not just
a success byte.

| Timing / input | Query mode/job | Pair (hex) | Additional rejection |
|---|---|---|---|
| Omit mode tail | 7/9 | 0,80000001 | 40000100 mask lacks 2 |
| Run tail, 1906 queued | 7/9 | 0,1 | neither high-bit branch |
| Deliver 1906 | 7/9 | 0,80000001 | record+A8=1 |
| Deliver, 8 bit | 6/9 | 0,80000001 | same +A8 |
| Deliver, no lane / lane disabled | 29/6 | 0,80000001 | same +A8 in both |
| Deliver, 8 bit **and** no lane | 29/6 | 0,80000001 | same +A8 |

Tail 103EFD5A / 103F147E sets mask 2. Original batch caller
103D4EC0 / 103D4090 publishes 1906=1. Scheduler timing distinguishes
a live value from snapshot +168 (1045B1E4 / 1045A310) and +A8.
Different OR sites (10459D50 / 10458E7C versus 10459DA0 / 10458ECC)
produce the same mask. Assign no menu or device meaning to 1906.
Next: track who clears it with a genuinely mounted simulated slot;
include the accepted sink and ordinary profile in the same cold guest.
The separate [cold guest](avc-w8-full-movie.md#full-start) has storage;
the [pin-only guest](https://github.com/Findefor/Z6ModKit/blob/b07f9469bc64d0ab92126c3760d50a9f463cfefd/docs/experiments/avc-hdmi-hpd.md#hpd-result)
does not get a sink report. A fresh combined cold run is **BLOCKED**:
the pinned Linux guest runner image is not installed locally and the
pin-only model lacks a DDC responder. No download or device fallback.

<a id="nikon-developed"></a>
## Mode 7 from synthetic RAW to a closed MOV

**Prediction:** a wide pitch should not be mistaken for a packed producer.
Reuse [W8 ownership](../../scripts/avc_w8_owner.py) and the existing
[FE/MIPU model](avc-stop-pending.md#avc-w8-source). Same pinned masters,
ARM little-endian base 10020000. C1.70 / C1.62 **PASS**. Supplied ROM
resource profile 2 and modeled allocation. The host chooses the bounded
reservation window for the selected mode. Original resource 1A supplies
two rotating W8 pairs. At raw rate 4 both modes have 2014×1130 active
and crop (4,4). CONFIG 42190802 copies four records and returns to the
mailbox, not the peer handshake in the older 120p case. START 42190803
reaches 1036C108 / 1036B90C. Both show MIPU +40C=07DE0004.

| Arm | Tag / format | +4C8 pitch | Model written per row | Untouched |
|---|---|---:|---:|---:|
| 8 bit | 2 / 0 | 2016 | 2014 | 2 |
| 10 bit | 1 / 2 | 3024 | 2014 | 1010 |

Check each bus address and all padding. The first job reads 2,260 and
writes 1,699 times. The independent single-frame tests prepare the
encoder directly. The **separate full mode-7 session** runs the lower
opener, not that shortcut. One CPU per preset, supplied phase, scene A,
linear tone and fixed gain. Disable the live peer to require IIP DRAM
reads. One modeled development supplies **one generation**, reused in
15 submissions via rotating W8 pairs, 3,240 ordered transfers each.
W1 descriptor 3 supplies the only IDR. Same edit and timing checks as
above. The same 3,281,107-byte MOV results under STANDARD and NEUTRAL:
`b099773aad71012974cb38693f62a0653f8c7bdad8aecc6b410f5a7431db2f83`.
Distinct converted bytes survive to submission, but the fixed model
tone inputs are **not** populated from them. The identical movies
demonstrate a missing coupling, not equivalent profiles on Nikon hardware.
An independent byte mutation at column 1919 on input 3 breaks freshness;
at column 1920 it leaves the movie unchanged. Legacy W8 controls still
produce the pinned 120-picture digest on both builds.

<a id="nikon-consequences"></a>
## Indirect consequences and open comparisons

The [replay](../nikon/README.md#stock-replay) distinguishes supplied
preferences from forced quality/area, electronic shutter and DX lens
effects. Rematch downstream rules against forced coordinates, including
size and bitrate. Removal of a constraint is not proof of restored hardware
state. Reject simultaneous incompatible active sessions instead of choosing
which stopped. A blocked HDMI request previously masked independent photo
constraints; a stale DX observation and a false roadmap mismatch (6048 vs
3936) were also reproduced and corrected. Before the temporal sweep both profiles had 69 direct writes,
10 contextual transitions, 9 relational outcomes and 9 constraint entries
(counts of rule effects, not camera states). New unclassified next-effects
produce work items. Temporal and combinatorial coverage remain partial. The nearly-full FAT
result is scoped to C1.70 only. Each model witness matches rate and codec;
the clip ceiling, audio and N-Log table are unobserved, not mismatches.

### Temporal controls (host, not firmware)

Would each annotated rule still fire with its trigger withheld? Would a
one-shot edge repeat? Run `python3 scripts/nikon_behavior.py sequence-cases
--build C1.70` and repeat for C1.62. C1.70 **PASS** (1,055 active rules),
C1.62 **PASS** (1,046); each has 8,992 predicate controls and 164 temporal
rows for 117 rule/effect pairs (72 literal, 10 contextual, 9 relational,
26 effective). The 153 distinct three-step inputs cover 109 rule IDs,
not the full state space. In 120 rows the trigger is an edge; the other
44 add a missing premise. Check the named reason and resulting field,
not exclusivity of cause. Retention does not demonstrate a new write;
relative effects do not identify a file or coordinate. Removing an
override does not promise that hardware restored a previous request.

The sweep found a missing reason: both timeout spellings now yield
`passage.125` and `sequence.wb-standby-expiry` at **one** WB anchor.
After HDMI standby, an old ready premise alone previously allowed a
local 8-bit start. Withhold pending wake; even an explicitly renewed
active link leaves the joint card gate open as a question. Additional
controls follow automatic combined AWL → group-only control (SB-500
negative), SB-27 mount → TTL → shutter and self-timer inhibition, b-mode
ISO defaults vs manual selection, and two distinct presses for the
copy-selection prompt. These are replay checks of the cited rules, not
camera operations. The linked question asks for actual wake ordering.

<details>
<summary>Evidence graph · admission and MIPU boundaries</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-boundaries",
  "label":"FHD30 upper refusal and separate conditional wide MIPU scene",
  "anchor":"nikon-admission",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":[
    "scripts/check_nikon_admission.py",
    "scripts/check_nikon_mipu.py",
    "scripts/avc_w8_owner.py",
    "scripts/avc_w8_mipu.py",
    "scripts/check_nikon_wide.py",
    "scripts/check_nikon_joint.py",
    "scripts/check_nikon_profile.py",
    "scripts/check_nikon_output.py",
    "scripts/avc_producer_config.py",
    "scripts/avc_producer_stream.py",
    "scripts/avc_pixel_planes.py",
    "scripts/check_avc_pixels.py",
    "scripts/verify_movie_file.py",
    "scripts/nikon_behavior.py",
    "scripts/nikon_sequence.py"
  ],
  "conditions":"Separate guests: upper request without media; conditional lower OPEN with fixed synthetic FE, tone, DRAM path, resource profile, lane, phase and geometry.",
  "limits":"No joint successful upper START. No inferred 1906 menu identity, packed conversion, physical output or applied PC pixels.",
  "nodes":[
    {"id":"condition.nikon-empty","label":"Native property subscriber with host scheduling and no attached storage. No forced status or lower OPEN.","anchor":"nikon-admission"},
    {"id":"condition.nikon-fixed","label":"One modeled source generation, fixed linear tone, no packed pixel producer. Host-supplied lane, phase, geometry, resources and lower OPEN.","anchor":"nikon-developed"},
    {"id":"object.nikon-upper-request","label":"Original movie request","anchor":"nikon-admission","space":"runtime-code","addresses":{"C1.70":"0x1045A618","C1.62":"0x10459744"}},
    {"id":"object.nikon-inhibit","label":"Admission record+A8 high-bit branch","anchor":"nikon-admission","space":"runtime-code","addresses":{"C1.70":"0x10459DA0","C1.62":"0x10458ECC"}},
    {"id":"object.nikon-wide-start","label":"MIPU START store","anchor":"nikon-developed","space":"runtime-code","addresses":{"C1.70":"0x1036C108","C1.62":"0x1036B90C"}},
    {"id":"claim.nikon-refusal","label":"With no media the upper request remains rejected despite ready=1, FHD30, Off and ordinary STANDARD.","anchor":"nikon-admission","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-inhibit","label":"The additional +A8 rejection after delivery of 1906 requires a 10-bit request or the enabled display template.","anchor":"nikon-admission","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-mipu","label":"Native mode-7 W8 and MIPU select pitch 3024. Modeled MIPU writes 2014 bytes per row and leaves 1010 unchanged.","anchor":"nikon-developed","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-developed","label":"The single developed generation feeds 15 lower submits via W8 DRAM, W1, modeled AVC and the closed 30000/1001 MOV.","anchor":"nikon-developed","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-pc-pixels","label":"The two distinct ordinary preset conversions suffice to change decoded pixels in this fixed-tone model.","anchor":"nikon-developed","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-ack","label":"What changes 1906, snapshot +168 and admission +A8 during a mounted cold recording with a classified sink?","anchor":"nikon-admission","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.nikon-refusal","limited_by","condition.nikon-empty"],
    ["claim.nikon-refusal","depends_on","object.nikon-upper-request"],
    ["claim.nikon-refusal","depends_on","claim.avc-w8-boot-ready"],
    ["claim.nikon-refusal","depends_on","claim.avc-w8-media-ready"],
    ["claim.nikon-refusal","depends_on","claim.nikon-ordinary"],
    ["claim.nikon-inhibit","limited_by","condition.nikon-empty"],
    ["claim.nikon-inhibit","depends_on","object.nikon-inhibit"],
    ["claim.nikon-inhibit","depends_on","claim.nikon-refusal"],
    ["claim.nikon-mipu","limited_by","condition.nikon-fixed"],
    ["claim.nikon-mipu","depends_on","object.nikon-wide-start"],
    ["claim.nikon-mipu","depends_on","claim.avc-w8-source"],
    ["claim.nikon-mipu","depends_on","claim.nikon-lane"],
    ["claim.nikon-developed","limited_by","condition.nikon-fixed"],
    ["claim.nikon-developed","depends_on","claim.nikon-mipu"],
    ["claim.nikon-developed","depends_on","claim.nikon-wide"],
    ["claim.nikon-developed","depends_on","claim.nikon-lower"],
    ["claim.nikon-pc-pixels","limited_by","condition.nikon-fixed"],
    ["claim.nikon-pc-pixels","depends_on","claim.nikon-developed"],
    ["claim.nikon-pc-pixels","depends_on","claim.nikon-ordinary"],
    ["question.nikon-ack","depends_on","question.nikon-mounted"],
    ["question.nikon-ack","depends_on","claim.nikon-refusal"],
    ["question.nikon-ack","depends_on","claim.nikon-inhibit"],
    ["question.nikon-ack","depends_on","claim.avc-w8-full-start"],
    ["question.nikon-ack","depends_on","claim.avc-w8-full-space"]
  ]
}
```
</details>

<a id="nikon-layout"></a>
## What accounts for the extra half-row?

C1.70 **PASS**, C1.62 **PASS** (emulated). Same hashed EG masters as
above, little-endian Thumb, runtime hexadecimal, file offset = PC −
10020000. The following contrasts change inputs, not executable bytes.

| Stock site | C1.70 | C1.62 |
| --- | --- | --- |
| W8 constructor / dimensions | 10308690 / 103088E4 | 10307E58 / 103080AC |
| HDMI constructor | 10308EDA | 103086A2 |
| IIP build / pack | 102B8648 / 103C014A | 102B8294 / 103BF3AE |
| IIP word store / commit | 103C02C4 / 103C02CE | 103BF528 / 103BF532 |

* W8: the two **separate** line sizes both change from 2016 to 3024.
  On the tested dimensions, format 0 uses align16(w), format 2 uses
  align16(floor(3w/2)). At 2014×1130 the C−Y gap grows from 22C2C0
  to 342420, tracking pitch × height, not a third plane. Both resource
  1A reservations stay 1339800 bytes each. A substituted 2027-wide
  record gives 3040 rather than 3056 (round up before alignment);
  1131 lines change the gap. These are sensitivity tests, not menu modes.
* HDMI: 1920 → 2880, but **stored** width matters: 1929 active → 1936
  stored → 2912, not 2896. C−Y remains 33B900 in this FHD allocation,
  even at substituted height 1089. This rules out a generic shared
  plane-offset formula. Neither ordinary alignment nor the ratio of
  total NV12 bytes to luma bytes explains the two widened pitches.
* Four native IIP input records match the two alternating MIPU plane
  pairs. Mode 6 → 7 changes channel 8 word 0 from 09000201 to 09010001,
  both strides and C offset; extent remains 2014×1130. Channel 1 stays
  09000201 at pitch 1920, not the HDMI descriptor. Nine rebuilds with
  poisoned destination fields: at fixed wide pitches, format 2 → 0
  alone gives 09000001; tag 1 → 2 alone gives 09010201. Y/C pitch, width
  and crop X are separate controls. Correction to stage 9: the first seven
  cases checked C−Y in live ports, not by independent substitution. Two
  additional controls move C by 512 bytes: changing the absolute source
  pointer alone has no effect in this isolated builder; changing the
  pre-normalized window +14 changes **only** word 10 by 512. This does
  not trace the earlier producer of that relative address. The original consumer
  **programs** the format independently of pitch. No DMA in this test.
* Eight groups of differences in the MIPU store sequences include
  +404/408/410/42C/E14: (1,1,1,3,0) → (2,0,0,2,1). The pinned
  [upstream developer](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/mipu_model.c#L316-L430)
  uses byte outputs and clamp8, two pixels per quad, so 2×floor(2014/2)
  = 2014 bytes. Pitch advances the row. It does not interpret those
  controls as packing. The [prefix-only model read](#nikon-developed)
  does not measure silicon. A 12-bit container, padded 10-bit groups,
  separate low bits or unused bytes cannot be distinguished by stride.
  A stock byte consumer or known input/output vector is still needed.

<a id="nikon-tables"></a>
## Do low input bits and uploaded RGB banks survive the model?

Independent chart experiment, not the joined movie. Reuse the color bench
and the 663416a2 model, 1920×1080 at pitches 1920 and 3024 (identical
active baseline). XOR one bit at every RGGB12 site, bits 0/1/2/3/6,
checking the packing round trip and repeated rows. On **each build**,
bit 0 changes Y at 52/960 gradient quads with ordinary tables, 45/960
with the HDMI N-Log reference. All three components stay identical at
908 and 914 quads respectively. At 12 color patches any component changes
in 7 and 6. Sensitivity to a low bit is not lossless preservation.
Both pinned color-bench developers also passed the original C1.70 replay.

Separate model intervention: if the uploaded RGB windows suffice to change
the movie, a bank-0-only swap should reproduce a full swap; bank 1 alone
and restoration should not. Stock chooser/store 1036DD70/1036EBD2
(1036D574/1036E3D6 on C1.62), ordinary/reference ROM 11AD965A/11C164AE
(11AC0CCA/11BFDB1E). Use the existing bank experiment, **not** a fitted
curve. The joined run itself made **zero** MIPU0 RGB writes. Copy just six
412-byte windows from the separate uploader after the original START store
and before the modeled developer callback; verify all other registers.

Six fresh lower guests per build, same RAW hash, live Off, mode 7.
Original STANDARD and NEUTRAL conversions are [140,136,132] and
[136,132,130]. At fixed ordinary tables they produce identical decoded
samples. In this Y=R, neutral-chroma fixture the two-bank and bank-0-only
reference change 2,073,600/2,073,600 Y bytes each. Bank 1 only and restore
match baseline. MOV SHA-256 ordinary/reference respectively:
`e57e3b0119bc729432a5034278e2bd91c8af7e776c294ae056f6fe2c648149dc`,
`506ffc7e231e03e91a98aa23ca63f7a105111fc19c470a9e31b0c57048bc9a9b`.
Verify MIPU Y, W1, actual IDR reads from submission 3 and every decoded
picture (15 samples, 30000/1001, 14 skips). Not 15 RAW generations.
Conditional lower OPEN only. **Open:** which active preset or selector
programs the live bank? No native Standard/Neutral → LUT attribution,
full N-Log processing, recorded chroma or precision claim.

<a id="nikon-ddc"></a>
## Can the original driver consume EDID before an upper request?

**PASS in bounded emulation on both builds.** Start from the
[C1.70 HPD-only wait in #60](https://github.com/Findefor/Z6ModKit/blob/b07f9469bc64d0ab92126c3760d50a9f463cfefd/docs/experiments/avc-hdmi-hpd.md#hpd-next).
A shared [C peripheral](../../scripts/nikon_ddc.h) accepts observed byte
writes: device 50, aligned offset, command 04 at 2017F810. Host schedules
the registered interrupt 84 (10481968 / 10480A98), not EDID parser success.
Pending bit 4, echo-to-clear status 2 (error 1), timing and latched lanes
at 2017F880 + 4i are model choices. Both parser input hashes, class and
report checked. 32 commands, 32 responses, 32 acknowledgements and 256
reads with the two-block synthetic sink. Ten controls include silence,
120/128-byte truncation, error, short HPD, different CTA class and delayed
report. The fixture advertises VIC 34; no physical UHD or HLG negotiation.

Seven separate saved-format controls: journal record 1E +4/8/C corresponds
to C01/C02/C03. Batch in RAM, **not** a simulated menu press. C01=1/2
and C02=4 publish 161E/1620/1624=(1/2,4,0) via 1032C43C/1032C5DE/1032CF88
(1032BAC8/1032BC6A/1032C614). Do not supply a guessed UHD quality 2.
C03=2 leaves 1624 at 4. Separate AVC mapper: presets (1,2,0)/(0,2,0),
30000/1001, vs raw rate 5 → 25000/1000 in FHD.

| Requested depth, saved tone | FHD30 mode/job | UHD30 mode/job | Converted fields |
| --- | --- | --- | --- |
| 8, Off / N-Log / HLG | 6/9 | 16/10 | 140,136,132 |
| 10, Off | 7/9 | 17/10 | 140,136,132 |
| 10, N-Log | 21/9 | 23/10 | 128,128,128 |
| 10, HLG | 25/9 | 27/10 | 132,130,130 |

Each of 12 fresh guests per build carries DDC through display state,
profile conversion and upper request. Raw 126D=0 requests 10, 1 requests
8. At 8, saved log/HLG inputs survive but effective flags clear. These
are deliberate incompatible saved requests, **not** menu availability.
The FHD N-Log mode delta does not generalize to UHD (+6, not +14).
No mounted card, ready=1: all reject with 80000001, both no-slot and
1906 → snapshot +168 → record +A8. This does not isolate a profile or
HDMI ban. Compare the earlier separate ready, delivery and slot controls.

<a id="nikon-board"></a>
## Original integration attempt: BLOCKED at 11b74d3

Historical result; see [restored Linux controls](#nikon-cold) for the later PASS.

The local Linux arm64 build/run tags for 663416a2 and BuildKit cache are
missing. The recovered observer volume's HPD-only ELF matches #60
(`cc8e2eef172ec85468d03cb5cfd22d917031848bb90190ab63119ade0769de4c`);
it lacks DDC. Local offline images lack the required runtime/toolchain
(including GLib, JPEG 8, pixman, fdt or gdb-multiarch). No image pull.
Recovered QEMU source archive matches the [9.1.0 recipe](avc-w8-full-movie.md#full-fixture).
Revalidated existing record/absent guests, including FAT and closed 25p
movies **without this sink**. They are not new 30p captures.

The [adapter](../../patches/hdmi-663416a2-ddc.patch) replaces, not stacks
on, the HPD patch. Export the exact upstream git pin, apply with zero fuzz,
build in the isolated environment above. The GIC SPI 84−32 and interrupt
timing are hypotheses. The host runner reuses the original cold defaults,
timed keys, XQD device, FAT, START/STOP and observers. Seven saved
inputs are supplied (replace C02, never append twice). Both cached defaults
passed 94-record journal readback; crossed factories rejected. A clean
source export and stubbed adapter tests **are not a Linux board run**.
Inspect ddc.jsonl alongside events.jsonl; compare pin, silent, partial,
error, low and full, then absent, unformatted, full and record media.
Require the same guest's classified sink, live flags, +168/+A8, slot/free,
admission, START, STOP and verified FAT movie, never a lower OPEN.

```sh
# Private offline; m170 and m162 are the exact local EG masters.
for check in packing saved_format ddc lowbits tone; do
  "$py" "scripts/check_nikon_$check.py" --master-170 "$m170" --master-162 "$m162"
done
# vendor = upstream git checkout at 663416a2; board must not exist.
"$py" scripts/run_nikon_ddc.py board "$vendor" "$board"
"$py" scripts/run_nikon_ddc.py preflight C1.70 "$m170" "$vendor" --factory "$old/defaults/factory.bin"
# In the isolated build container with the verified pristine QEMU source:
bash "$board/qemu/apply_and_build.sh" /opt/qemu-9.1.0
# In a fresh offline runtime per attempt, QEMU set as in the cold recipe:
python3 scripts/run_nikon_ddc.py capture C1.70 "$m170" "$vendor" "$out" \
  --arm full --medium record --size 1080 --depth 10 --tone off
```

Repeat with C1.62 and its own master and defaults. No firmware, vendor
sources, EDID captures, card images or movies are committed.

<details>
<summary>Evidence graph · W8 geometry, channel control and conditional table effects</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-layout",
  "label":"W8 geometry, channel control and conditional table effects",
  "anchor":"nikon-layout",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":[
    "scripts/check_nikon_packing.py",
    "scripts/check_nikon_lowbits.py",
    "scripts/check_nikon_tone.py",
    "scripts/check_nikon_mipu.py",
    "scripts/check_nikon_wide.py",
    "scripts/check_tone_bank_pixels.py",
    "scripts/color_bench.py",
    "scripts/movie_chroma_stock.py",
    "scripts/avc_pixel_planes.py",
    "scripts/check_avc_pixels.py"
  ],
  "conditions":"Separate original register and geometry controls, synthetic chart, then fixed Off lower movies with a host bridge for six uploaded RGB windows.",
  "limits":"No hardware DMA interpretation. No live preset-to-bank selection or chroma fidelity claim.",
  "nodes":[
    {"id":"condition.nikon-bridged","label":"One RAW generation, host table intervention before modeled development and a supplied lower OPEN.","anchor":"nikon-tables"},
    {"id":"object.nikon-iip-pack","label":"Channel control packer","space":"runtime-code","addresses":{"C1.70":"0x103C014A","C1.62":"0x103BF3AE"}},
    {"id":"object.nikon-iip-commit","label":"IIP input commit","space":"runtime-code","addresses":{"C1.70":"0x103C02CE","C1.62":"0x103BF532"}},
    {"id":"claim.nikon-packing","label":"W8 and HDMI widen both strides. IIP channel 8 commits a separate format change at fixed pitch in the one-field control.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-lowbits","label":"XOR bit zero changes some but not all gradient and color samples at the modeled byte outputs.","anchor":"nikon-tables","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-banks","label":"Bank 0 alone reproduces the reference change through W1 and decoded IDR; bank 1 alone and restore match baseline.","anchor":"nikon-tables","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"question.nikon-uploader","label":"Which original active preset and selector supply these bank windows in the same recorded generation?","anchor":"nikon-tables","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.nikon-packing","depends_on","object.nikon-iip-pack"],
    ["claim.nikon-packing","depends_on","object.nikon-iip-commit"],
    ["claim.nikon-packing","depends_on","claim.nikon-mipu"],
    ["claim.nikon-packing","depends_on","claim.nikon-fhd"],
    ["claim.nikon-lowbits","depends_on","claim.mipu-tone-bank0-pixels"],
    ["claim.nikon-banks","limited_by","condition.nikon-bridged"],
    ["claim.nikon-banks","depends_on","claim.nikon-developed"],
    ["claim.nikon-banks","depends_on","claim.mipu-tone-bank0-pixels"],
    ["question.nikon-uploader","depends_on","question.nikon-live-refresh"],
    ["question.nikon-uploader","depends_on","claim.nikon-banks"],
    ["question.nikon-uploader","depends_on","claim.nikon-pc-pixels"],
    ["question.nikon-uploader","depends_on","claim.nikon-ordinary"]
  ]
}
```
</details>

<details>
<summary>Evidence graph · Register-driven EDID and saved format matrix</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-transport",
  "label":"Register-driven EDID and saved format matrix",
  "anchor":"nikon-ddc",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":[
    "scripts/check_nikon_ddc.py",
    "scripts/check_nikon_saved_format.py",
    "scripts/check_nikon_admission.py",
    "scripts/check_nikon_joint.py",
    "scripts/check_nikon_profile.py",
    "scripts/run_nikon_ddc.py",
    "scripts/run_w8_full_movie.py"
  ],
  "conditions":"Fresh guests with synthetic CTA, modeled status, scheduled registered IRQ and unmounted upper request. Separate format and mapper controls.",
  "limits":"No physical timing or card acceptance; saved combinations need not be selectable.",
  "nodes":[
    {"id":"object.nikon-ddc-irq","label":"Registered HDMI interrupt handler","space":"runtime-code","addresses":{"C1.70":"0x10481968","C1.62":"0x10480A98"}},
    {"id":"condition.nikon-sink","label":"Synthetic 256-byte sink. Scheduled IRQ and delivery, not physical negotiation."},
    {"id":"claim.nikon-ddc","label":"Original driver and parser consume both synthetic blocks through 32 acknowledged reads.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-rate","label":"Saved C01 1 or 2 and C02 4 publish FHD/UHD selectors; a separate original mapper returns 30000/1001.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-matrix","label":"At 8-bit requests effective log/HLG flags clear. At 10 the three conversions diverge on FHD and UHD. All 12 upper requests reject without storage.","evidence":["emulated"],"hypothesis":"supported"}
  ],
  "edges":[
    ["claim.nikon-ddc","depends_on","object.nikon-ddc-irq"],
    ["claim.nikon-ddc","limited_by","condition.nikon-sink"],
    ["claim.nikon-ddc","depends_on","claim.nikon-report"],
    ["claim.nikon-matrix","depends_on","claim.nikon-rate"],
    ["claim.nikon-matrix","depends_on","claim.nikon-ddc"],
    ["claim.nikon-matrix","depends_on","claim.nikon-refusal"],
    ["claim.nikon-matrix","depends_on","claim.nikon-inhibit"],
    ["claim.nikon-matrix","limited_by","condition.nikon-sink"]
  ]
}
```
</details>


<details>
<summary>Evidence graph · Cold DDC, original upper START and closed FHD30 MOV</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-mounted",
  "label":"Cold DDC, original upper START and closed FHD30 MOV",
  "anchor":"nikon-cold",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":[
    "scripts/run_nikon_ddc.py",
    "scripts/check_nikon_cold.py",
    "scripts/run_w8_full_movie.py",
    "scripts/check_w8_full_movie.py",
    "scripts/w8_recorded_mov.py",
    "scripts/check_nikon_joint.py",
    "scripts/nikon_differentials.py",
    "scripts/nikon_behavior.py"
  ],
  "conditions":"Fresh factory, virtual XQD, timed lever/REC/REC, stock master, no supplied OPEN. Separate no-cable and 22 s HPD arms. PASS is guest evidence.",
  "limits":"Synthetic sink, modeled I_PCM encoder. Host quit resets reported separately. No wire, physical packing, source pixel identity or universal menu claim.",
  "nodes":[
    {"id":"condition.nikon-cold","label":"One master at reset, synthetic defaults, DDC, scene and XQD; independent observer arms."},
    {"id":"object.nikon-converted","label":"After native converter writes the third output byte","space":"runtime-code","addresses":{"C1.70":"0x10274B4A","C1.62":"0x10274A0E"}},
    {"id":"claim.nikon-cold-file","label":"Low HPD FHD30 Off: stock upper START and STOP close a guest MOV with 30000/1001 video and sowt PCM16.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-cold-join","label":"Post-lever HPD: class 1, effective 10-bit selector, Off, ordinary STANDARD and a successful mounted FHD30 START through MOV closure.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-uhd-mismatch","label":"A 3840x2160 avc1 entry from the UHD8 guest implies 3840x2160 decoded frames in the pinned model.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-early","label":"Classifying the synthetic sink before the lever suffices for the same recording outcome as insertion at 22 s.","builds":["C1.70"],"evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-mounted","label":"Where does the early versus late HPD path first diverge upstream of the original request, and which live inputs veto it?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["question.nikon-mounted","depends_on","claim.nikon-cold-join"],
    ["question.nikon-mounted","depends_on","claim.nikon-matrix"],
    ["claim.nikon-cold-file","depends_on","claim.avc-w8-full-start"],
    ["claim.nikon-cold-file","depends_on","claim.avc-w8-full-closure"],
    ["claim.nikon-cold-join","depends_on","claim.nikon-ddc"],
    ["claim.nikon-cold-join","depends_on","object.nikon-converted"],
    ["claim.nikon-uhd-mismatch","limited_by","condition.nikon-cold"],
    ["claim.nikon-uhd-mismatch","depends_on","claim.avc-w8-full-closure"],
    ["claim.nikon-early","depends_on","claim.nikon-cold-join"],
    ["claim.nikon-cold-file","limited_by","condition.nikon-cold"],
    ["claim.nikon-cold-join","limited_by","condition.nikon-cold"]
  ]
}
```
</details>


<a id="nikon-differentials"></a>
## Can a documentary comparison be promoted to an execution result?

Historical counts for this slice. See [the later exact joins](#nikon-cold).

**No automatic promotion.** Host checks PASS against both scoped rule
sets. [Reproduction and contracts](../nikon/README.md#differential-experiments).
Eleven additions cover Nikon's
[movie i menu](https://onlinemanual.nikonimglib.com/z7II_z6II/en/07_the_i_menu_03.html#frame_size_rate),
[RGB matching policy](https://onlinemanual.nikonimglib.com/z7II_z6II/en/11_connecting_to_computers_and_hdmi_devices_02.html#output_range),
[recording indicators](https://onlinemanual.nikonimglib.com/z7II_z6II/en/04_basic_photography_and_playback_02.html#shooting_movies_auto_mode)
and [silent clip mark](https://onlinemanual.nikonimglib.com/z7II_z6II/en/09_menu_guide_04_23.html#caution_movies_without_sound).
Do not infer eVR actuation from its selection icon, a wire range from
Auto, an exact monitor clock from note 3, or an earlier clip's mic setting
from the current one. Contradicted card indicators are withheld, not STOPs.

| Scope | C1.70 | C1.62 |
| --- | ---: | ---: |
| Active documentary rules | 1066 | 1057 |
| Mapped to local comparison peers | 56 | 55 |
| Reviewed exact original-execution joins | 0 | 0 |
| Focused witnesses, including three negative baselines | 211 | 210 |
| Missing-premise controls | 487 | 484 |
| Alternatives / no single alternative found | 384 / 103 | 382 / 102 |
| Alternatives changing multiple effective inputs | 75 | 75 |

9,051 predicate controls and 164 temporal cases per build; no formal
overlaps with conflicting effects. The two lower MOV witnesses each
match file rate and codec. Three other rules lack comparable observations.
An unknown setting or timing is not a contradiction. Replaying all 12
generated saved requests per build gave byte-identical result JSON to
the separate fixed matrix, including four deliberately invalid menu
pairs. The retained upper refusal is not evidence of an HDMI ban.

[Ten pinned claims](../nikon/peers.json) from #55, #58, #59 and #60
were parsed from the local main revision, not reimplemented. Compare
saved vs live state, notice vs dispatch, and HPD vs EDID. The HPD-only
result is C1.70 only. #59's observer sensitivity is build-specific:
repeat the same record input with `--observer plain` (no additional
observers), `stock` (original card probes) and `ddc` (also transport).
All six journal preflights pass. Do not stitch different guests or treat
the presence of an observer as proof of neutrality.

<details>
<summary>Evidence graph · documentary contrasts, not firmware findings</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-contrasts",
  "label":"Host documentary contrasts with versioned stock comparisons",
  "anchor":"nikon-differentials",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/nikon_behavior.py","scripts/nikon_sequence.py","scripts/nikon_differentials.py","scripts/check_nikon_ddc.py","scripts/run_nikon_ddc.py"],
  "conditions":"Versioned documentary rules, separate graph peers and one-input controls. Replay the generated 30p saved grid in the bounded DDC fixture.",
  "limits":"Only the transport matrix executes firmware. No new mounted replay, sensor observation or exact documentary confirmation.",
  "nodes":[
    {"id":"question.nikon-observer","label":"With identical saved settings and media, which live rate, sink and picture observations survive removal of transport and card stops?","evidence":["unverified"],"hypothesis":"open"},
    {"id":"question.nikon-vr","label":"Can an effective stabilization state be joined to the original timed crop rather than an icon or a BVR string?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["question.nikon-observer","depends_on","question.nikon-mounted"],
    ["question.nikon-observer","depends_on","claim.nikon-rate"],
    ["question.nikon-observer","depends_on","claim.nikon-matrix"],
    ["question.nikon-observer","depends_on","question.nikon-uploader"],
    ["question.nikon-vr","depends_on","question.imu-clip-clock"],
    ["question.nikon-vr","depends_on","claim.imu-movfs-strings"],
    ["question.nikon-vr","depends_on","claim.avc-w8-crop"]
  ]
}
```
</details>

<a id="nikon-ramp"></a>
## Which profile fields actually reach the RGB tables?

**PASS C1.70 / C1.62, bounded emulation.** If the ordinary preset triple
directly identified the RGB bank, the two presets should select different
tables. They do not here. This extends [the fixed-table
experiment](#nikon-tables), not a claim about a live recording.

All code/data addresses below are runtime hex, load base 10020000.
Use the [DDC](#nikon-ddc) driver and capture the FHD30 snapshot
(format 0/1/4, flags 4, job 9). Off uses the ordinary output batch and
saved preset; the overrides supply STANDARD then saved C01/C02. Not a
single-switch trial. Move 2CE6 bytes to a clean instance of the same
master. Run original reader fragments with narrow +52=288 decimal,
+61=1, zero auxiliary records and supplied arguments. Mode switch
10268438 / 102682FC generates the reuse bit. The decision at
102D4BA4 / 102D47F0 selects a new JOB+24 record for 7 and the cached
narrow result for 21/25. Replacing just the cache triple with 19/21/23
changes only the latter two normalized results.

| Snapshot | Mode | Converted | Normalized +E | Serialized +8 / +52 |
|---|---:|---|---|---|
| Off STANDARD | 7 | 140/136/132 | 24/20/24 | 0 / 1 |
| Off NEUTRAL | 7 | 136/132/130 | 20/20/22 | 0 / 1 |
| N-Log override | 21 | 128/128/128 | 12/20/20 | 1 / 0 |
| HLG override | 25 | 132/130/130 | 16/22/22 | 2 / 0 |

Run the wide curve and serializer, poisoning both destinations before
serialization. JOB+604 supplies +52. Changing only normalized +6 from 0
to 1 in Off preserves the triple but changes +52 to 0 and only bank 1.
For Off, producer read 1036254E / 10361A76 selects bank 1 at
11AD965A / 11AC0CCA + 410 decimal × min(uint8(x+1),6); bank 0 stays
at the base. Ten cases: 0…6, FE, FF and poisoned neighbors +51/+53.
Input 1 vs 0 changes 122/410 bytes (63/205 samples) per channel;
different addresses can alias in content. FF wraps before saturation.
The overrides select by +8, **not** by +52. Check the original pointer
at context+3DC4 and six consecutive arrays against ROM:
11C164AE / 11BFDB1E (N-Log), 11C19094 / 11C00704 (HLG).
Refresh supplied as 0 leaves all six poisoned windows untouched; with 1,
invoke the stock chooser separately and check all 618 word stores.

<a id="nikon-color"></a>
## Do adjacent RAW12 inputs remain distinguishable in a color MOV?

Use the [color bench](color-bench.md) and its **663416a2** revision,
not a fitted transfer. Preserve the 960-step gradient and twelve patches.
Insert all 4096 codes at quad rows 500…507, columns 0…511. Cross-check
the Bayer bytes and original code order before quantization (even
4 → 5 can be invisible after quantization). Fixed packed RAW SHA-256
`ecc89132dd2e00bf7ea8f734646d07140f333dceb4c539c976bade4c85521e2c`.

Seven fresh color guests per build. At modeled START transfer the six
RGB windows, fixed ordinary Q9 coefficients and four gain windows. No
other register changes. **All movie guests use lower OPEN, mode 7 Off**;
the NEUTRAL guest uses that preset, all others STANDARD. Overrides are
RGB transplants only. No native MIPU0 RGB writes here. Compare the
independent numeric chart and standalone C output with W8 (2014 active
bytes at pitch 3024), modeled IIP prefix, 3240 ordered transfers per W1
submission, IDR reads from submission 3, I_PCM Y/Cb/Cr including the
padded last row, then all 15 decoded 30000/1001 pictures. One generation,
one IDR plus 14 skips. Maximum component error 0/0/0 for each color arm.
A swapped Cb/Cr expectation fails. This is 8-bit model output.

| Source of RGB only | Different Y/C triples / 2048 even–odd pairs | Decoded planar SHA-256 |
|---|---:|---|
| STANDARD, NEUTRAL or Off bank-1 index 1 | 114 | `ba3ca26551a5f06e3d52ae21e97cc1fc0654c5a1e03d23383a4d694a9396bf3b` |
| N-Log | 94 | `3d3fd34fd83bfd667ef95c6ca9184c57f31adc6598585d9e5e62176a19546601` |
| HLG | 109 | `359f95622399964d7e0d27d9e03064dcd6fa1fa89417f8af8264b15c814d2413` |

Both overrides change all twelve patch triples. Swapping RAW red and blue
preserves the gradient but changes ten patches. XOR bit 0 changes 52/960
gradient Y and seven patches. Three further Y=R controls: ordinary and
reference give 188/193 distinct Y levels, 89/76 changed pairs. Inverting
only G and B reproduces the ordinary MOV. Sensitivity is not bit retention.

```sh
for check in bank_index ramp; do
  "$py" "scripts/check_nikon_$check.py" --master-170 "$m170" --master-162 "$m162"
done
"$py" scripts/trace_profile_readers.py "$m162" --master-170 "$m170"
```

Shared-path regressions passed on both: pixel replay (one and two GOPs),
AVC producer, W8, admission, RAW companion (same blocked F12 lane),
fixed-table movie and legacy readers. No revision-independent color,
uninterrupted preset → upload, actual extra-byte consumption or upper
admission follows. Next compare the active worker's refresh, matrix and
gain writes against the same recorded generation, without the bridges.

<details>
<summary>Evidence graph · Conditional snapshot to RGB and RAW12 to decoded planar color</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-ramp",
  "label":"Conditional snapshot to RGB and RAW12 to decoded planar color",
  "anchor":"nikon-ramp",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":[
    "scripts/check_nikon_ramp.py",
    "scripts/check_nikon_rgb_route.py",
    "scripts/check_nikon_bank_index.py",
    "scripts/check_nikon_tone.py",
    "scripts/trace_profile_readers.py",
    "scripts/check_nikon_ddc.py",
    "scripts/check_tone_bank_pixels.py",
    "scripts/check_avc_pixels.py",
    "scripts/avc_pixel_planes.py",
    "scripts/avc_producer_stream.py",
    "scripts/color_chart.py",
    "scripts/color_bench.py",
    "scripts/nikon_behavior.py"
  ],
  "conditions":"Separate original fragments on each master, forced refresh control, six RGB windows over a fixed color fixture, one synthetic scene in separate Off guests.",
  "limits":"Does not demonstrate native capture binding, physical packing, full profile rendering, ten-bit video or recording admission.",
  "nodes":[
    {"id":"condition.nikon-routed","label":"Host snapshot, synthetic auxiliaries, direct fragment calls and table bridge. No native RGB store in the lower guest."},
    {"id":"object.nikon-rgb-copy","label":"Ordinary RGB producer","space":"runtime-code","addresses":{"C1.70":"0x1036235E","C1.62":"0x10361886"}},
    {"id":"object.nikon-wide-curve","label":"Wide curve builder","space":"runtime-code","addresses":{"C1.70":"0x1038243E","C1.62":"0x10381A96"}},
    {"id":"object.nikon-serialize","label":"Serialize processing settings","space":"runtime-code","addresses":{"C1.70":"0x102D4930","C1.62":"0x102D457C"}},
    {"id":"object.nikon-refresh","label":"Refresh table context","space":"runtime-code","addresses":{"C1.70":"0x10362802","C1.62":"0x10361D2A"}},
    {"id":"claim.nikon-index","label":"For Off the serialized byte +52 selects a capped ROM index for bank 1 after byte increment, not bank 0.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-route","label":"Mode 7 rebuilds distinct normalized triplets with identical RGB uploads. Modes 21 and 25 reuse the cache and select distinct override blocks.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-color","label":"The conditioned STANDARD and NEUTRAL RGB runs decode identically. Each override changes all twelve patch triples at fixed matrix and gains.","anchor":"nikon-color","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-ramp","label":"114, 94 and 109 adjacent even/odd RAW12 pairs differ at decoded 8-bit Y/C for ordinary, N-Log and HLG RGB respectively.","anchor":"nikon-color","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"question.nikon-live-refresh","label":"Does the active recording worker request refresh and commit these exact RGB, matrix and gain windows for the generation read by AVC?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.nikon-index","depends_on","object.nikon-rgb-copy"],
    ["claim.nikon-index","limited_by","condition.nikon-routed"],
    ["claim.nikon-route","depends_on","claim.nikon-index"],
    ["claim.nikon-route","depends_on","claim.nikon-matrix"],
    ["claim.nikon-route","depends_on","claim.nikon-ordinary"],
    ["claim.nikon-route","depends_on","object.nikon-wide-curve"],
    ["claim.nikon-route","depends_on","object.nikon-serialize"],
    ["claim.nikon-route","depends_on","object.nikon-refresh"],
    ["claim.nikon-route","limited_by","condition.nikon-routed"],
    ["claim.nikon-color","depends_on","claim.nikon-route"],
    ["claim.nikon-color","depends_on","claim.nikon-banks"],
    ["claim.nikon-color","limited_by","condition.nikon-routed"],
    ["claim.nikon-ramp","depends_on","claim.nikon-color"],
    ["claim.nikon-ramp","depends_on","claim.nikon-lowbits"],
    ["claim.nikon-ramp","limited_by","condition.nikon-routed"],
    ["question.nikon-live-refresh","depends_on","claim.nikon-route"],
    ["question.nikon-live-refresh","depends_on","claim.nikon-ramp"],
    ["question.nikon-live-refresh","depends_on","question.nikon-mounted"]
  ]
}
```
</details>

<a id="nikon-assist-banks"></a>
## Does the candidate assist gate change local display banks or both outputs?

**PASS C1.70 and C1.62, bounded.** Repeat the [original four
controls](#nikon-assist) and use the generated twelve saved 30p contrasts
per build. A common output switch would change both serialized packets;
a tone-independent local switch would select the same banks.

```sh
"$py" scripts/check_nikon_assist.py --master-170 "$m170" --master-162 "$m162" --ddc --json
"$py" scripts/check_nikon_ddc.py --master-170 "$m170" --master-162 "$m162" --json
```

Per contrast one CPU: register DDC, lane request, then saved 126F=0/1/0.
Check the callback vector, 1689 and snapshot prefix [0,3000 hex) **before**
supplying the same FHD rectangle and allocation to each packet constructor.
This tests UHD *settings*, not UHD display geometry. The first reuse trial
also changed +1864. A 0/0/1/0 control on C1.70 Off showed 12/24/36/48
(hex) there, even on a repeated 0. With the tested prefix cleared before
each original bulk read the four values are all 12. On both masters,
only +470 changes in the four positives; the tested prefix restores exactly.
No size or invariance claim for the rest of the firmware structure.

| Saved tone and depth, each size | Local +2B → +A8 | HDMI +64 → +E8 | Local uploads across toggle |
|---|---|---|---|
| 10 N-Log | 0/1/0 | 0/0/0 | 0/2/0 |
| 10 HLG | 0/2/0 | 1/1/1 | 0/2/0 |
| 10 Off or any 8 request | 0/0/0 | 0/0/0 | 0/0/0 |

HLG refutes treating the local selector as the gate bit: +470 is 1
but the local value is 2. Compare the entire 112-byte record and 252-byte
packet per outlet. No other local changes, no HDMI byte changes within a
toggle. The HDMI HLG field distinguishes the profiles, not the toggle.
Replay those local packets through the existing
[display consumer](../../scripts/trace_display_curves.py) on the same
CPU after the sequence, explicitly entering its cache-miss path.
At 24040100 and 24042100 each active upload is 48 word stores equal to
96 ROM halfwords. First SHA-256 prefix 63351cd71fa9 in both; second
779dbeb961b7 for N-Log vs 2480dadd051a for HLG. Windows start clear each
time. Zero uploads **do not** prove restoration of old hardware contents.

For the three ten-bit FHD cases only, send the first 2CE6 bytes through
the [separate RGB bridge](#nikon-ramp). Within a toggle the normalized
record summary, serialized pair and six RGB hashes agree. No shared frame
identity, recorded pixels, actual screen type or menu resource binding.
Next follow the local and recorded taps for one generation without
supplying cache state.

### Saved-state grid before boot

```sh
"$py" scripts/run_nikon_ddc.py preflight-grid C1.70 "$m170" "$vendor" --factory "$old170/defaults/factory.bin"
"$py" scripts/run_nikon_ddc.py preflight-grid C1.62 "$m162" "$vendor" --factory "$old162/defaults/factory.bin"
```

Per build: all twelve requests produced distinct first-bank journals.
Read back 94 records and seven requested values in each. Four deliberate
8-bit override controls per build remain documentary menu negatives.
This checks the host fixture, **not** guest acceptance. The combined
[initial attempt](#nikon-board) was BLOCKED; see [the later boot](#nikon-cold).

### Picture Control documentation contrast

The EN and RU movie sections refer to the still-image descriptions.
Six rules distinguish **reference intent** from applied processing.
Quick sharp groups sharpening, mid-range sharpening and clarity;
contrast is a separate adjustment. The ordinary-preset differential
changes STANDARD ↔ NEUTRAL before crossing into a custom category.
Neither the descriptions nor the conditional RGB equality predict
relative recorded contrast. In particular, keep the reference visible
as metadata when N-Log makes the actual Picture Control unavailable.

<details>
<summary>Evidence graph · Register-driven assist contrasts and local lookup uploads</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-assist-banks",
  "label":"Register-driven assist contrasts and local lookup uploads",
  "anchor":"nikon-assist-banks",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":[
    "scripts/check_nikon_assist.py",
    "scripts/check_nikon_ddc.py",
    "scripts/run_nikon_ddc.py",
    "scripts/trace_display_curves.py",
    "scripts/compare_hdmi_card.py",
    "scripts/check_nikon_rgb_route.py",
    "scripts/nikon_behavior.py",
    "scripts/nikon_differentials.py"
  ],
  "conditions":"Toggle candidate 126F over twelve saved contrasts per master. Fixed FHD geometry, local cache miss and separate conditional RGB reader.",
  "limits":"Not a menu binding, physical link, matched preview/recorded pixel pair or unconditional bank restoration.",
  "nodes":[
    {"id":"condition.nikon-grid","label":"Twelve distinct 94-record settings journals read back per build on the host. No guest launch."},
    {"id":"condition.nikon-local-cache","label":"Supplied geometry, explicit local cache miss, table windows cleared per packet and no hardware pixel measurement."},
    {"id":"object.nikon-local-select","label":"Local display lookup selector","space":"runtime-code","addresses":{"C1.70":"0x1044A3A2","C1.62":"0x104494E2"}},
    {"id":"claim.nikon-assist-banks","label":"N-Log and HLG gates select 1 and 2 locally with the same first and distinct second display uploads. HDMI packets stay unchanged across the toggle.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-assist-rgb","label":"Three FHD ten-bit snapshot bridges per build retain the RGB route across the toggle.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"question.nikon-pc-render","label":"Where do ordinary presets diverge beyond the tested RGB pair in a matched scene with the same ADL, detail and contrast settings?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.nikon-assist-banks","depends_on","claim.nikon-assist"],
    ["claim.nikon-assist-banks","depends_on","claim.nikon-matrix"],
    ["claim.nikon-assist-banks","depends_on","object.nikon-local-select"],
    ["claim.nikon-assist-banks","limited_by","condition.nikon-local-cache"],
    ["claim.nikon-assist-rgb","depends_on","claim.nikon-route"],
    ["claim.nikon-assist-rgb","depends_on","claim.nikon-assist-banks"],
    ["claim.nikon-assist-rgb","limited_by","condition.nikon-routed"],
    ["question.nikon-pc-render","depends_on","claim.nikon-color"],
    ["question.nikon-pc-render","depends_on","question.nikon-live-refresh"]
  ]
}
```
</details>

<a id="nikon-external"></a>
## External Evidence Integration · 13–20 December 2026

[Cold reruns](#nikon-cold) · [geometry](#nikon-geometry) ·
[color](nikon-color-revisions.md#color-revisions) ·
[RAW](zrv-export-manifest.md#zrv-dec18-streaming).
Independent **Astra xHigh ACCEPT** for the listed bounded results, not
overall PR acceptance. Rechecked both master identities, FAT and MOV
clocks, transfer controls, slot spans, registry and graph. The original
Python EI validation gap was corrected during review. Hardware NO-GO.

Baseline `11b74d3`. Reviewed PRs #51–60 against
[main at b07f946](https://github.com/Findefor/Z6ModKit/tree/b07f9469bc64d0ab92126c3760d50a9f463cfefd).
#51–53 and #55–60 are merged there, not a license to transplant results.
Keep the [existing per-PR comparisons](../nikon/peers.json), reuse
[#53 in the revision test](nikon-color-revisions.md#color-revisions),
and distinguish #59's observer controls and #60's HPD-only trial below.
No outside hardware modifications executed or imported.

[Source registry](../nikon/external.json): inspected branch tips, UTC
commit dates, license source Git blobs, comparison bases and file counts.
Deltas are **since the cited base**, not necessarily all inside the date
window. First pins have no measured prior delta. Scope is the files
examined, not blanket permission to redistribute contents. Follow the
source column to the pinned method, license to the reviewed terms.

| Source · branch | UTC · commit | Prior → commits / paths | License evidence |
| --- | --- | --- | --- |
| [xioi/z6iifw_patch](https://github.com/xioi/z6iifw_patch/blob/a75fcf926debfaaaec7e8fda0fd76dccb80b2467/docs/research-notes.md#L2061-L2072) · master | 2026-12-18 · [a75fcf926](https://github.com/xioi/z6iifw_patch/commit/a75fcf926debfaaaec7e8fda0fd76dccb80b2467) | caa77dd64 → +98 / 57 | [MIT](https://github.com/xioi/z6iifw_patch/blob/a75fcf926debfaaaec7e8fda0fd76dccb80b2467/LICENSE) |
| [abaeyens/qemu-expeed](https://github.com/abaeyens/qemu-expeed/blob/aef38ddeac5491f39560138211c99db9f265bbe2/qemu/mipu_model.c) · main | 2026-12-19 · [aef38ddea](https://github.com/abaeyens/qemu-expeed/commit/aef38ddeac5491f39560138211c99db9f265bbe2) | 2a29e303e → +11 / 28 | [GPL-2.0 text; or-later scope not established by COPYING alone](https://github.com/abaeyens/qemu-expeed/blob/aef38ddeac5491f39560138211c99db9f265bbe2/COPYING) |
| [JKWTCN/z7ii-extensions](https://github.com/JKWTCN/z7ii-extensions/blob/bacc13c0b4c025827201fbbb94c47d93f064ae93/docs/movie-open-gate.md) · main | 2026-12-19 · [bacc13c0b](https://github.com/JKWTCN/z7ii-extensions/commit/bacc13c0b4c025827201fbbb94c47d93f064ae93) | dac7884ad → +14 / 213 | [MIT](https://github.com/JKWTCN/z7ii-extensions/blob/bacc13c0b4c025827201fbbb94c47d93f064ae93/LICENSE) |
| [WonderLantern/wonder-lantern-z30](https://github.com/WonderLantern/wonder-lantern-z30/blob/dc8792aede8234be52189d1c43a9d39da5304ddc/docs/open-gate-32-readout.md#L897-L922) · main | 2026-12-19 · [dc8792aed](https://github.com/WonderLantern/wonder-lantern-z30/commit/dc8792aede8234be52189d1c43a9d39da5304ddc) | e37d9d4de → +43 / 115 | [MIT root with stated sound-file and third-party exclusions](https://github.com/WonderLantern/wonder-lantern-z30/blob/dc8792aede8234be52189d1c43a9d39da5304ddc/LICENSE) |
| [n510z/z50-open-gate](https://github.com/n510z/z50-open-gate/blob/74ac3da4dc3c04c41567052c567fdbee958aaee6/README.md#L239-L256) · main | 2026-12-17 · [74ac3da4d](https://github.com/n510z/z50-open-gate/commit/74ac3da4dc3c04c41567052c567fdbee958aaee6) | first pin | [GPL-3.0-or-later for own material per README; check third-party terms](https://github.com/n510z/z50-open-gate/blob/74ac3da4dc3c04c41567052c567fdbee958aaee6/LICENSE) |
| [n510z/z30-open-gate](https://github.com/n510z/z30-open-gate/blob/22f465466c77ddb82ba355440f6ca07e248c7f32/README.md#L50-L62) · main | 2026-12-17 · [22f465466](https://github.com/n510z/z30-open-gate/commit/22f465466c77ddb82ba355440f6ca07e248c7f32) | first pin | [No root license; NOTICE lists component licenses (MIT, GPL-2.0-or-later, GPL-3; no blanket grant)](https://github.com/n510z/z30-open-gate/blob/22f465466c77ddb82ba355440f6ca07e248c7f32/NOTICE.md) |
| [Miku-Z/z30-direct-isp-tool](https://github.com/Miku-Z/z30-direct-isp-tool/blob/83937ac3e683ea127f851c822338483ed70530c2/README.md#L98-L132) · main | 2026-12-14 · [83937ac3e](https://github.com/Miku-Z/z30-direct-isp-tool/commit/83937ac3e683ea127f851c822338483ed70530c2) | first pin | [MIT root; portions attributed to Wonder Lantern](https://github.com/Miku-Z/z30-direct-isp-tool/blob/83937ac3e683ea127f851c822338483ed70530c2/LICENSE) |
| [wilfredor/qemu-expeed](https://github.com/wilfredor/qemu-expeed/blob/b5d889d3ccb5a506103ff5b7bccc57d72225f5aa/README.md) · z7ii | 2026-12-12 · [b5d889d3c](https://github.com/wilfredor/qemu-expeed/commit/b5d889d3ccb5a506103ff5b7bccc57d72225f5aa) | 663416a2e → +8 / 39 | [GPL-2.0 text; or-later scope not established by COPYING alone](https://github.com/wilfredor/qemu-expeed/blob/b5d889d3ccb5a506103ff5b7bccc57d72225f5aa/COPYING) |
| [Weedn88/Nikon-Z6II-Z7II-Firmware-Research](https://github.com/Weedn88/Nikon-Z6II-Z7II-Firmware-Research/blob/1dba4d1ea72cf3a5042678f94ea5f38270a479aa/hdmi/README.md#L20-L74) · main | 2026-12-15 · [1dba4d1ea](https://github.com/Weedn88/Nikon-Z6II-Z7II-Firmware-Research/commit/1dba4d1ea72cf3a5042678f94ea5f38270a479aa) | first pin | [No root license; README states no repository-wide documentation license](https://github.com/Weedn88/Nikon-Z6II-Z7II-Firmware-Research/blob/1dba4d1ea72cf3a5042678f94ea5f38270a479aa/README.md) |

<a id="nikon-geometry"></a>
### What would count as Open Gate?

**Do not collapse stages.** For a given optical field, first locate actual
sensel coordinates and readout timing. Match a source-generation marker
through Bayer phase, sampled RAW dimensions/stride, MIPU W8 dimensions and
planes, IIP crop and scale. Compare **separate** preview and recording
branches; inspect the AVC SPS including crop, container sample entry,
track dimensions, pixel aspect and final display aspect. Preview is not
necessarily the encoder's input. Skip/binning can preserve field while
reducing detail; a central crop cannot. A scaler can produce the same
coded dimensions from either. For a clean aperture W×H, DAR = W/H × SAR.
Changing only track metadata can undo a squeeze but cannot recover a row.

* **Z7 II** · JKWTCN reports C1.70 2058×1372 at nominal 25/30/50
  (30 = 29.97); vertical seams during pans at 50. Do not mix the former
  2070×1380 padded variant with the current
  [2064 MIPU pitch](https://github.com/JKWTCN/z7ii-extensions/blob/bacc13c0b4c025827201fbbb94c47d93f064ae93/extensions/plugins/movie_open_gate/open_gate_mipu.h).
  A geometry and motion test, not a sensor address map for Z6 II.
* **Z30** · WonderLantern reports a taller view but a 3840×2160
  DSC_1195.MOV, normal standby versus squeezed recording. Changing
  `tkhd` height to 2532 **offline** yielded interpreted SAR 180:211,
  DAR 320:211 without adding rows or a `pasp` entry. Separately, n510z
  C1.20 R23's 3840×2560 / 3216×2160 examples are synthetic; no third
  bank / successful capture demonstrated there. TEST 3 omits the module.
* **Z50** · n510z reports one YA C2.60 body, about 99% field,
  3840×2560, 7/5 decimation, 4000/3976 columns, ISP height crop 2640,
  IMP 3984×2656. Keep these stages distinct. The
  [24 + 8 repeated table tests](https://github.com/n510z/z50-open-gate/blob/74ac3da4dc3c04c41567052c567fdbee958aaee6/sensor-tests/README.md#L17-L28)
  are not proof of atomic changes or Z6 II behavior.
* **Z6 II** · xioi's Dec 16 **plan**, not a working mode: extend
  2022×1138 RAW (3040 pitch) toward 2022×1348, or 3032×1728
  toward 2012–2028 rows. Neither proves full-field sampling, which
  photosites are merged or skipped, or actual accessible blanking.
  Do not equate the 2022-wide frontend with the 2014-wide W8 surface.

**Local discriminator.** `check_nikon_packing.py --gate --json` on
both masters: substitute width/height in the existing dimension read
fixture only, at runtime 103088E4 / 103080AC (C1.70 / C1.62, base
10020000), both format controls. For 1984…2047 × 1130, wide pitch
matches align16(floor(3W/2)); for all 32 even widths, both tight 12
and two samples in three bytes match. On artificial odd widths only
30 and 28 match, respectively. Separate aligned byte and nibble regions
fit 18/32 even widths, exceed 14. Single-byte, packed 10 and three in
four bytes need less space, so padding remains possible. An uncompressed
16-bit word for every sample in the same row exceeds it. This tests
footprints, not semantics, chroma order, sample depth or cross-row carry.
The model's 2014-byte store at 3024 pitch and [IIP format bit](#nikon-layout)
do not establish the missing payload.

| Target as descriptor input only | Native wide pitch / C−Y bytes | Tight RAW10 / RAW12 bytes | RAW12 MB/s at 25 | Square-pixel DAR / SAR for exactly 3:2 | One wide 4:2:2 surface spare bytes |
| --- | ---: | ---: | ---: | --- | ---: |
| 1920×1280 | 2880 / 3686400 | 3072000 / 3686400 | 92.16 | 3:2 / 1:1 | +12785664 |
| 3008×2000 | 4512 / 9024000 | 7520000 / 9024000 | 225.6 | 188:125 / 375:376 | +2110464 |
| 6048×4024 photo-size proxy | 9072 / 36505728 | 30421440 / 36505728 | 912.6432 | 756:503 / 503:504 | −52852992 |

C1.70 PASS; C1.62 PASS. W8 slot reference: 20,158,464 bytes per slot
in the existing mode-7 pool, **not** a RAW allocation. Last column assumes
two full-pitch planes. The first two pass this necessary size check
even at 4:2:2; no scheduler, memory-traffic or codec feasibility follows.
The last fails even before C. One full-size RAW12 pair needs 73,011,456
bytes before padding. Sweep also emits 4:2:0, four-slot and 30/60 budgets.
Targets are not the total physical sensor array. Readout, physical field,
binning, preview transform and encoder results remain unknown; compare
fixed boundary marks and alias patterns against crop-only, resize-only
and metadata-only controls.

### External RAW, color and timing contrasts

[ZRV streaming controls and report provenance](zrv-export-manifest.md#zrv-dec18-streaming)
separate capture attempts, leased memory, generation/slot reuse,
timeline records, written payloads, donors and audio. No fresh stock
RAW capture. [Revision contrast](nikon-color-revisions.md#color-revisions)
compares only the MIPU implementation from 663416a2 and 2a29e303 on
the same input. The newer main's MIPU blob matches the latter; board,
launcher and GPIO changes are **not** included. Miku-Z's grouped Z30 RGB65
Jacobian is a candidate perturbation method, not a replacement for six
205-point uploads. The wilfredor fork's Z7 II still path predates the
window. Weedn88's VIC 95 dedicated vs 96/97 default path concerns timing
selection, not measured link bandwidth. AP-032 totals include 2,666
re-counted cases among 3,306 and no published independent harness.
Keep the same synthetic sink but vary advertised timing before inferring
delivered UHD from the producer or menu.

| Objective | What is feasible in this scope | Missing discriminator |
| --- | --- | --- |
| Internal RAW12 | Modified C1.70 third-party 1080p60: 1600 distinct encoded payloads / 1629 positions; 100p 402/500. At nominal 60, tight uncompressed FHD is 186.624 MB/s. | Not lossless continuity, Z6 II stock operation, or simultaneous MOV. 4K first output allocation failed. Match frame marks, RST omissions, exposure and PCM clocks. |
| RAW10 | Tight FHD 60 minimum 155.52 MB/s (5/6 of RAW12); 10-bit metadata acceptance is not capture. | Require measured source precision, packing, independent decoder and actual pool/queue budget; no scaling of codec timing from this ratio. |
| N-Log 8 bit | A synthetic RGB substitution can be encoded in an 8-bit model file. | Not the Nikon function or a live log route; 8-bit selection suppresses effective log in the saved-grid replay. Compare unfitted exposure and legal/full range before any LUT claim. |
| N-Log 10 bit | Effective N-Log observed with the late class-1 sink; compare matched Off and HLG below. | No demonstrated internal 10-bit AVC, verified HDMI wire data or physical camera reproduction. A wide row and the 8-bit model file cannot supply those missing checks. |



<details>
<summary>Evidence graph · Geometry sweep and external transfer boundaries</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-external",
  "label":"Geometry sweep and external transfer boundaries",
  "anchor":"nikon-geometry",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":[
    "scripts/check_nikon_packing.py",
    "scripts/nikon_differentials.py",
    "scripts/nikon_behavior.py",
    "scripts/zrv_export_manifest.py"
  ],
  "conditions":"Original W8 descriptor on each EG master, isolated dimension substitution. The separate ZRV checks are host tests, not stock firmware runs.",
  "limits":"No cross-body address transfer, actual sensor readout, native RAW writing, simultaneous recording or decoded origin inference.",
  "nodes":[
    {"id":"condition.nikon-transfer","label":"Comparative sources are reports, plans or models. The only build runs here are the W8 descriptor controls."},
    {"id":"claim.nikon-widths","label":"Even-width pitch cannot discriminate packed 12 from paired three-byte units. The photo-size proxy exceeds the tested W8 span.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"question.nikon-gate","label":"Which physical rows, crop, transform and matching encoded aspect result on Z6 II?","evidence":["unverified"],"hypothesis":"open"},
    {"id":"question.nikon-raw-clock","label":"Can independent exposure and audio cues distinguish per-buffer reuse, missing exposures and converter-side duplication?","builds":["C1.70"],"evidence":["hardware-reported","unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.nikon-widths","depends_on","claim.nikon-packing"],
    ["question.nikon-gate","depends_on","claim.nikon-uhd-mismatch"],
    ["question.nikon-gate","depends_on","claim.nikon-widths"],
    ["question.nikon-gate","depends_on","question.open-gate-window"],
    ["question.nikon-raw-clock","depends_on","question.safety-zrv"],
    ["question.nikon-raw-clock","depends_on","question.frontend-slot-owner"],
    ["question.nikon-raw-clock","limited_by","condition.nikon-transfer"],
    ["question.nikon-gate","limited_by","condition.nikon-transfer"]
  ]
}
```
</details>

<a id="nikon-cold"></a>
## Cold Linux board: does the timing of the modeled plug matter?

**Yes in this fixture.** Compare HPD high from boot with one low→high
edge at virtual 22 s, after the lever at 20 s but before REC at 25 s
and 28 s. Predict: if class 1 alone suffices, both should reach the
same selector and admit START. C1.70 refutes that prediction. Test
rank is a guest result, **not** the host's QMP teardown status.

### Recreate without a pre-existing Linux image

Docker Desktop 29.3.1, Linux arm64 VM on Apple Silicon. Native arm64
host tools inside Linux, ARM guest via TCG; not a Darwin-native firmware
run. The recovered #60 HPD-only ELF and original checkout are untouched.
No need for emulation of an x86 build host. Rebuilt two Ubuntu 24.04
images from the official digest; the [recipe](../../scripts/nikon-linux.Dockerfile)
pins 20 direct packages including the ARM binutils and FFmpeg.
Original and pinned rebuild: identical 410-line `dpkg-query -W` SHA-256
`1f113c456045c4d38c1f25b596519e4cd3d3bdc24f1e14e023d8b390d48c109b`.
This checks the resolved set, not bit-identical images; archive retention
can change. Only dependency acquisition uses network. Build from stdin,
never the working tree. Use an empty, distinct volume for each board.

```sh
# Private absolute paths: vendor git pin, QEMU tarball, one master,
# new board directory and private output parent. Pin verified by host tools.
img=z6modkit-pr54:locked
docker build --platform linux/arm64 -t "$img" - < scripts/nikon-linux.Dockerfile
docker run --network=none --pull=never --rm "$img" dpkg-query -W | shasum -a 256
# For the static board omit --edge. Never stack on the HPD-only patch.
"$py" scripts/run_nikon_ddc.py board "$vendor" "$board" --edge
vol=$(docker volume create)
docker run --network=none --pull=never --rm -v "$vol:/opt" \
  -v "$tarball:/src.tar.xz:ro" -v "$board/qemu:/in:ro" "$img" sh -ec '
  cd /opt
  echo "816b7022a8ba7c2ac30e2e0cf973e826f6bcc8505339603212c5ede8e94d7834  /src.tar.xz" | sha256sum -c -
  tar xJf /src.tar.xz
  bash /in/apply_and_build.sh /opt/qemu-9.1.0
  sha256sum qemu-9.1.0/build/qemu-system-arm'
# Use a fresh out parent per capture. Capture process status separately.
mkdir "$out"
docker run --network=none --pull=never --rm --cpus=5 --memory=4500m \
  -v "$vol:/opt:ro" -v "$PWD/scripts:/tools:ro" -v "$vendor/scripts:/vendor/scripts:ro" \
  -v "$master:/master:ro" -v "$out:/out" -e PYTHONDONTWRITEBYTECODE=1 \
  -e QEMU=/opt/qemu-9.1.0/build/qemu-system-arm "$img" \
  python3 /tools/run_nikon_ddc.py capture "$build" /master /vendor /out/replay \
  --arm late --observer fields --size 1080 --depth 10 --tone off >"$out/boot.log" 2>&1
"$py" scripts/check_nikon_cold.py "$out/replay" "$out/boot.log"
```

[QEMU 9.1.0 and tool pin](avc-w8-full-movie.md#full-fixture),
[DDC adapter](../../patches/hdmi-663416a2-ddc.patch),
[optional timed edge](../../patches/hdmi-663416a2-edge.patch).
Reused the compiled base in a second volume and rebuilt only the
changed HDMI unit plus link; checked a clean export against this source.
Observed ARM system ELF hashes: static DDC
`4158f9fcd26a0de88c140ebbdf3f977b12f525e805c12728fb505a85bba33f9c`;
edge `bfbfbd9359a644a5002ddf566ef23bb47f8c2f90740c72bd4cb3898c8a39530a`.
The original [10-bit request is saved, not negotiated](#nikon-ddc).
Both builds use the extracted master hashes and runtime base 10020000
in [the module table](nikon-color-revisions.md#color-revisions); verify
the embedded master at **flash file offset** 20000. Single master,
synthetic parameter banks, scene and exMCU replies, existing host power-on
call, then no guest method calls or live edits. Existing virtual XQD and
original FAT allocation. No lower OPEN. No hardware; **Hardware NO-GO**.

### Same guest, from DDC to a closed file

`emulated` · **C1.70 PASS, C1.62 PASS**. Prior cold attempt was blocked
before execution. New defaults per guest. C01/C02=1/4, C1E/C1F=1/0,
126D/126E/12A4=0/0/0 for the first control. Runtime pairs below are
C1.70 / C1.62. PC minus base is the EG file offset.

1. `full` from boot: C1.70 `plain`, `stock`, `ddc`, `path`, and the
   matched edge ELF `fields` observer produce no MOV. No request in
   probed arms. Full `ddc` C1.62: same negative. Pin-only C1.70:
   29 unsuccessful waits, no MOV. Unlike [#60](https://github.com/Findefor/Z6ModKit/blob/b07f9469bc64d0ab92126c3760d50a9f463cfefd/docs/experiments/avc-hdmi-hpd.md),
   different saved settings, rate, board and probes; not a reversal of
   that 25p result. Early `fields` **does** deliver [1,18], but remains
   16A5=1 with no observed selector change, intent or upper request.
   Both record keys are scheduled and slot 0 reports class 5 with
   1,065,025,536 usable bytes. Not an admission rejection.
2. `late`, `fields`: the same 22 s edge on both masters produces
   32 commands, IRQ 84h, status echoes and 256 data byte reads.
   Each group of 16 completes with R1=800000h and wait return 1.
   Both parser inputs hash to the synthetic base and CTA (VIC 34,
   4:2:2 flag). The initial sink value sampled at the waits is stale.
   Event 4206101E reaches 104DFB4A / 104DC25A with [1,18] and
   class 1. Selector +44 becomes 0 at 106BF3C2 / 106C20DE.
   16A5/1688/16BF then **0/0/0**, i.e. effective ten-bit selection,
   no log, no HLG. Not a measurement of a transmitter.
3. Intent at 103EC07C / 103ED7A0, transition return 1 at
   103EC0AC / 103ED7D0, original trigger state zero at
   1045AB6C / 10459C98. Request 1045A618 / 10459744,
   admission 1045A69E / 104597CA: pair (1,0), 1906, snapshot +168 and
   record +A8 all zero, class 5 with positive space. START writes
   success to the original caller's byte. After enqueue, STOP(0),
   fs_close → switch → moov → join → joined(0) → close(0).
   A close before START is insufficient.
4. Between START and STOP **in this guest**, 122 / 124 observations
   after the converter writes R1+6 (10274B4A / 10274A0E):
   id 1, ordinary STANDARD pointer 119EF678 / 119D6D28,
   **140/136/132** throughout. Both flags stay clear. Earlier id
   1223 LANDSCAPE gives 144/136/132. The N-Log record can also be
   id 1 but has a different pointer; neither id nor a menu name alone
   is a profile witness. Conversion count is not a frame count.
   No claim these fields were rendered into this particular MOV.

| Guest arm | File bytes C1.70 / C1.62 | Distinct IDR pixels | Host quit |
| --- | ---: | --- | --- |
| low, ddc | 13,354,594 / 14,108,847 | 3 / 3 | PASS / PASS |
| late, path | 13,058,229 / 14,818,205 | **1** / 3 | FAIL / FAIL |
| late, fields | 13,657,268 / 14,776,308 | 2 / 3 | FAIL / FAIL |
| late, state (no per-converter stops) | 13,897,850 / 13,099,189 | 3 / 1 | PASS / PASS |
| late, plain (no added probes) | 13,736,277 / not run | 3 / — | PASS / — |

Each listed file: both FAT copies, directory + chains and exact MOV bytes,
1920×1080 AVC, 60 coded × 1001/30000 s, 59 presented after the edit,
96,096 stereo frames of 48 kHz signed 16-bit little-endian PCM (silence).
Independent native reconstruction versus FFmpeg with and without edits.
All 60 C1.70 late `path` pictures are identical. The same holds for
C1.62 late `state` within its own clip. The
[#59 observer warning](https://github.com/Findefor/Z6ModKit/blob/b07f9469bc64d0ab92126c3760d50a9f463cfefd/docs/experiments/avc-observer-phase.md)
matters: do not infer fresh exposures, attach a buffer from a sibling
run, or assign causality to one probe without a matched counterfactual.
The modeled DMA warns about re-entrancy; low C1.62 also logs a refused
1024-byte IIP write at C2D34E80 around 31.915 s. Not a clean DMA claim.

QMP reset on `quit` after VTIME-END is a **host failure**, not a failed
guest close. For the first two late `path` cases the pinned driver exited
before writing run metadata; extracted with mcopy from the same
`card.img@@4194304` after exit and verified independently. The updated
runner records only quit resets, lets the driver reap QEMU, extracts
and writes reports, then still exits nonzero. Other transport failures
propagate. `check_nikon_cold.py` requires complete run metadata. Use
`low/ddc` for the two exact documentary joins: **movie.fps-30** (coded
track clock, not the presentation count) and **movie.mov** (sowt). Only
that specific modeled arm, not an entire rule domain or hardware.
No claim of a physical HDMI connection is used to promote these results.

### Matched mode and negative controls

Vary only the indicated saved inputs on C1.70, same `late/path` board
and writable volume. Compare 161E/1620 separately from 16A5/1688/16BF.
The latter triple is shown at admission or the last post-report
conversion/ready observation for a negative. All deliver class 1. “None”
means **no upper request**, not a failed in-request test.

| 30p request | Live triple | Upper path / file | Host quit |
| --- | --- | --- | --- |
| 1080, 8 Off | 1/0/0 | START → STOP, FHD 60 coded / 59 shown | FAIL |
| 1080, 10 Off | 0/0/0 | START → STOP, FHD 60 / 59 | FAIL |
| 1080, 10 N-Log | 0/1/0 | None; no MOV | PASS |
| 1080, 10 HLG | 0/0/1 | None; no MOV | PASS |
| 2160, 8 Off | 1/0/0 | START → STOP; **geometry FAIL** below | PASS |
| 2160, 10 Off | 0/0/0 | None; no MOV | FAIL |
| 2160, 10 N-Log | 0/1/0 | None; no MOV | FAIL |
| 2160, 10 HLG | 0/0/1 | None; no MOV | FAIL |

* Under HPD high from boot (`full/ddc`), none of those eight C1.70
  saved combinations reached a request; these arms alone do not measure
  final classification. On the timed board, `sham/path` schedules a
  low→low event at 22 s and records without DDC; `drop/path` begins high
  then drops at 22 s, still no request. These are control observations,
  not a theory about a cable latch.
* `late/state` omits all per-conversion stops. Both FHD10 Off hosts
  exit cleanly, both guests close a verified MOV. No conversion observation
  in this observer. C1.62 N-Log FHD and Off UHD at 10 remain pre-request
  negatives with writable media, matching C1.70. For C1.70 FHD10 Off,
  absent (`path`), unformatted and nearly full (`state`) slots instead
  report 1/0, 3/0 and 5/0 (class/usable bytes); no request. All three
  deliver the same EDID report. Separate media from profile, both from
  early-plug timing. No-slot START rejection in the older **invoked**
  slice cannot explain a request never made by this guest.
* For **UHD8 Off**, the live pair is 2/4. The guest writes an
  `avc1` 3840×2160 entry, but `avcC` matches the FHD fixture and
  FFprobe decodes 60 × 1920×1080 8-bit 4:2:0 frames ignoring edits.
  Reproduced with HPD low on C1.70 and late HPD on C1.62 (state).
  All three hosts PASS. SPS: 120 × 68 progressive macroblocks,
  4:2:0 bottom crop 4 units = 8 rows off 1088. The
  [pinned SPS](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_h264.c#L144-L169)
  and [plane reads](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_h264.c#L295-L310)
  use fixed FHD geometry. The strict FHD reader correctly refuses this
  file. Preserve that rejection: `--uhd-mismatch` checks guest flow,
  FAT bytes, sample entry, parameter sets and decoder disagreement,
  **not** valid UHD encoding. Neither a sensor crop nor HDMI downscaling
  follows. The synthetic VIC 34 sink is not proof of UHD wire timing.

For a matched FHD8 positive pass `--depth 8` to capture **and** checker.
For a negative, set capture size/depth/tone/medium and use the checker's
`--negative` on a complete `path`, `fields` or `state` log: it requires
the parser, actual class report, gate, correct media return and no upper
activity, and reports the observed live state, not the desired state.
The `fields` observer samples after R1+6; `path` at converter entry only.
The low/default control uses the static board, `--arm low --observer ddc`.

**Next:** bracket the first state change before intent, keeping cable
timing distinct from mode selection. Independently test non-FHD AVC
input geometry against its SPS and the track. Repeat the boundary marks
through the same frame generation before attributing chroma or precision
to an actual recording. These comparisons rank ahead of adding more rules.
