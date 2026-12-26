# Z6 II · query Nikon's documented behavior

Start with [why Nikon replaces a live graph](../experiments/nikon-decision-graph.md),
[why the second guest picture is absent](../experiments/nikon-stream-boundary.md)
and [profile lifecycle](native-profile-lifecycle.md) for the
current FHD30 result and [pixel delivery](native-nlog-pixel-delivery.md)
for the earlier conditional input test. See [internal N-Log feasibility](internal-nlog-feasibility.md) for the
crosswalk between published behavior, original code and diagnostic models.

Use [the experiment](../experiments/nikon-documented-behavior.md) for what was
actually executed on C1.70 and C1.62. This directory is a **documentary**
layer, not a simulator of the entire camera. No command below contacts a
camera or downloads anything. Run at repository root; JSON goes to stdout.

[Native pipeline and spatial fidelity: external comparison](native-comparison.md) ·
Pinned cross-camera sources, RAW provenance, scoped findings and offline tests.

## Run a control

```sh
python3 scripts/nikon_behavior.py query mode=movie frame_mode=1080p30 hdmi=active depth=10 tone=off pc_request=standard
python3 scripts/nikon_behavior.py step state=ready mode=movie exposure=auto event=movie_button target=card frame_mode=1080p30 hdmi=active depth=10 tone=off pc_request=standard
python3 scripts/nikon_behavior.py step state=recording event=destination_time_zero
python3 scripts/nikon_behavior.py query active_tone=nlog view_assist=on
python3 scripts/nikon_behavior.py query state=raw_recording recorder=ninja_v
python3 scripts/nikon_behavior.py query state=raw_recording recorder=video_assist_5_12g_hdr
python3 scripts/nikon_behavior.py query lens=pz save_zoom=on event=power_off --build C1.62
python3 scripts/nikon_behavior.py query lens=pz save_zoom=on event=power_off --build C1.70
python3 scripts/nikon_behavior.py query mode=photo af_area_mode=auto_area_af_people
```

The first query includes monitor selection and the requested preset's
reference intent, not applied color processing or card permission. The second
withholds the generic recording transition: `joint_card_admission`. Change
the frame mode to `2160p30` to see the explicit card block. The third ends
recording, not a claim that the file was finalized successfully. The two
RAW previews differ (Standard vs N-Log color); neither proves that look
was applied to transmitted RAW. The earlier build has no applicable
power-zoom overlay; absence alone is not a negative runtime test.

| Command | Result |
| --- | --- |
| `rules` | Rule IDs, conditions, consequences, model, eligible builds, documentary evidence, URLs and locators |
| `settings` | Localized baseline menu, linked default paths, parameter references, domains, version additions |
| `matrix` | 60 ordinary-rate scenarios: FHD/UHD × five nominal rates × two depth requests × three tone choices; Standard is a request. `model_compare_only` links the scoped [late REC guests](../experiments/nikon-late-rec.md) without changing documentary effects. |
| `capture` | All 15 Nikon rate rows × FX/DX × two qualities × two lens classes. `forced` means at least one requested setting must change |
| `graph` | Directed triples for premises, consequences, transitions, source, settings and specific firmware comparisons |
| `check`, `cases` | Run or export generated rule witnesses with missing-field and invalid-value controls |
| `sequence-cases` | Run and export three-step temporal controls. Pass a row’s `scenario` to `sequence --observations FILE` |
| `compare --observations FILE` | Evaluate supplied observations separately and create field-level discrepancy tasks |
| `notice --observations FILE` | Read four pinned profile contrasts from the existing stock display-notice replay |
| `tasks` | Overlap witnesses, unresolved HDMI intersections, weakly bounded parameters and missing evidence |
| `coverage` | Distinct page, setting and executable-rule counts. Not a percentage of known behavior |
| `review` | Local audit per page, including indexes, menu/default links, parallel topics and condition candidates without a direct section link |
| `snapshot`, `changes`, `scan` | Local edition inventory, affected sources, heuristic passage review queue |

All build-aware commands default to C1.70; pass `--build C1.62` to regress.
Unversioned statements are projected for comparison, **not** independently
verified on each body. A version floor is inclusive. Historical rows
(`history=1.70`, etc.) identify reported changes or fixes, not deterministic
failures on earlier firmware. Never use a legacy custom-menu position as a
stable ID across revisions. In particular g6 in the old index is highlight
display; the 1.70 supplement introduces power zoom at g6.

## Interpretation and boundaries

* [Source keys](sources.json) give the model, comparison targets and provenance
  inherited by [video](video.json) and [other rules](other.json). For a manual
  locator prepend the manual base and `en/`; for a named source use its URL
  and section after `#` (PDF page numbers count the cover). CLI adds parallel
  Russian HDMI anchors. `parallel_topics` links a translated **topic**;
  only `urls` are rule citations. One English page can map to multiple
  Russian pages. Do not equate topic order with translation identity. [HTML inventory](manual.json) pins both editions by
  byte hash, edition comment and anchors. Pages include contents and indexes.
* `when` is AND; lists are alternatives for one field. Input values are
  strings. `then` gives simultaneous effects, not assignments to the inputs.
  Read `reasons` for rule IDs. Conflicting effects are withheld, never resolved
  by file order. `query` and `step` evaluate one instant; pass the resulting
  state explicitly to the next event. No reverse inference, implicit persistence
  or transitive closure. `ready` assumes prerequisites; an incompatible alert
  can withhold the start. A button or external trigger is not recorder readback.
  An omitted effect, `unknown`, or `no_known_exclusion` never means allowed.
* `depth` and `tone` are HDMI settings, `hdmi=active` a scenario premise,
  `active_tone` a separate premise, and `pc_request` not an observation.
  `size` is selected frame height, `fps` the nominal playback label.
  Prefer `frame_mode` to raw coordinates; raw fields also allow artificial
  controls. Nominal millimeters, angle of view and frame read rates do not
  specify binning, line timing, gyro stream or storage packing.
* [Menu](menu.json) preserves both languages separately. Join baseline rows
  by group and row **within this revision**; null may be a heading, action,
  glyph or unresolved value. Exclude Z7-only rows. The curated
  [domains](domains.json) describe explicit tokens, endpoints or interaction
  types. A range is not a continuous domain. A table token may name a
  subparameter. English IDs are the technical keys. `input`/`mapping` bind
  aliases; `unmodeled_parameters` are not constraints. Some menu actions
  have no executable equivalent. No source lists all compatible tuples.
* `compare_only` references the project's existing graph, **not** a supports
  relation. The descriptor, saved selector, model tone-bank pixels, guest
  admission/closure and upstream RAW slot are different witnesses. In
  particular input RAW ownership is not RAW HDMI, and Y/C destinations
  are not sensor slots. Query `python3 scripts/research_graph.py context
  question.nikon-standard --build C1.70` for the evidence boundary.

### Test a command or a table value

```sh
python3 scripts/nikon_behavior.py step mode=movie remote_controller=mll7 remote_link=connected state=ready event=remote_movie_button airplane_mode=enable
python3 scripts/nikon_behavior.py query mode=movie frame_mode=1080p30 quality=high active_tone=nlog
python3 scripts/nikon_behavior.py query mode=photo reference_test=nikon_ceb_g128_iso100 image_area=fx_36x24 capacity_format=lossless_12 capacity_size=large
```

The first withholds recording despite the supplied link. The second meets
a format condition but excludes Picture Control. The third returns the
Z6 II reference values (20.6 MB, 3,000 frames, 124 in the buffer), not
a guarantee for another scene or card. JPEG rows require `jpeg_priority=size`.
The CIPA battery rows likewise require a named reference test and are
not clip-length limits. A `*_fix=listed_*` value reports history only.

### Compare a local witness

For the [display comparison](../experiments/nikon-documented-behavior.md#nikon-notice)
use the existing `main` trace, pinned to the reviewed revision. From a
clone containing that commit, extract **only** the public observations:

```sh
git show cb735a1b05850d4de58f5d4edcc0d32163ded541:docs/experiments/avc-display-notice.json > work/notice.json
python3 scripts/nikon_behavior.py notice --observations work/notice.json --build C1.70
python3 scripts/nikon_behavior.py notice --observations work/notice.json --build C1.62
```

This adapter checks the combined trace hash and selects the first builder
turn of each control. It does not execute firmware. To regenerate the
input use the [original checker](https://github.com/Findefor/Z6ModKit/blob/cb735a1b05850d4de58f5d4edcc0d32163ded541/docs/experiments/avc-display-notice.md#notice-limits)
with both masters and `--json`. Its `record` field is a byte in the builder,
**not** card status. The graph always retains the pinned source URL; later
firmware graph claims are linked by ID only where present for that build.
Menu parameter nodes use `setting:parameter` so identical names such as
the two file prefixes do not merge. A shared source is not an implication.

For `compare`, supply a JSON array with explicit observations and provenance, for example
this **synthetic counterexample**, not a firmware run:

```json
[{"id":"test","build":"C1.70","provenance":"synthetic mismatch",
  "inputs":{"frame_mode":"2160p60"},"observed":{"fixed_area":"fx","max_mbps":"360"}}]
```

Expect FAIL for FX, PASS for bitrate, BLOCKED where one side is missing.
No comparison promotes a host witness to hardware or native evidence.
Generated predicate checks exercise logic and routing, not the truth of
the source; separate public tests transcribe independent rate and default
controls. Do not feed a descriptor pitch to a wire-depth field.

## Incremental refresh

1. Keep original Nikon files private. Supply local manual snapshots as
   `work/nikon/{en,ru}/<page>.html` with each home saved as `index.html`.
   [EN](https://onlinemanual.nikonimglib.com/z7II_z6II/en/) and
   [RU](https://onlinemanual.nikonimglib.com/z7II_z6II/ru/) have **different**
   filenames. Supply secondary sources as `work/secondary/<key>.pdf` or
   `.html` from the registry. Never commit downloaded bodies.
2. Run `python3 scripts/nikon_behavior.py changes --external work/secondary`
   **before** replacing references. Missing linked HTML fails the snapshot;
   secondary files report missing or changed hashes. Review even changes
   without mapped rules. Compare manifest and menu generated to scratch
   files with `python3 scripts/nikon_behavior.py snapshot > work/pages.json`
   and `python3 scripts/nikon_menu.py work/nikon > work/menu.json`.
   A content or layout change requires inspection, not automatic acceptance.
3. After reviewing the new edition, update the index, catalog, affected
   domains, rule locators and tests together. Run `scan` against the pinned
   snapshot. It identifies candidate condition paragraphs by language,
   anchor and text digest, not a translation or an automatic proof. Counts
   include duplicates and false positives and omit unmarked conditions.
   Existing section links do not mean every paragraph was normalized.
   `changes` reports `parallel_rules` separately. Review the explicit
   `parallel_pages` map when a topic moves, splits or is renamed. Do not
   silently realign the two editions by sorted filename.
   Run `python3 scripts/nikon_behavior.py review` for one row per page.
   Use `python3 scripts/nikon_behavior.py scan --page ru/connecting_to_hdmi_devices_244.html`
   to inspect matching local passages by occurrence. This opt-in output
   includes source text: keep it local. Without `--page`, only candidate
   metadata and digests are emitted. Both commands reject unreviewed hashes.
4. Run both `check` profiles, `tasks`, public tests and graph validation.
   Review the graph impact of shared script edits. Keep reports, private
   inputs and observations outside tracked paths. No hardware decision changes.

The [reference manual](https://downloadcenter.nikonimglib.com/en/products/556/Z_6II.html)
and C1.70 supplement are used together. The early N-Log table is not an
exhaustive modern Z6 II list: firmware 1.10 added 4K 50/60, excluding RAW
at that rate. The generic Log/RAW editing guide does not establish internal
RAW on this body. The [SDK FAQ](https://sdk.nikonimaging.com/information/en/)
lists Z6 II in Remote Module 2.0.0; it does not establish specific command
behavior. No SDK license accepted or commands sent.

## Semantic review

Run from the root (no firmware or network). The last command also requires
the pinned local EN/RU manual tree. Repeat with `--build C1.62`.

```sh
python3 scripts/nikon_behavior.py roadmap --build C1.70
python3 scripts/nikon_behavior.py assist --build C1.70
python3 scripts/nikon_behavior.py sequence --build C1.70 --observations /dev/stdin <<'JSON'
{"initial":{"mode":"movie","frame_mode":"1080p30","hdmi":"active","depth":"10","tone":"off","pc_request":"standard","target":"card","state":"ready","exposure":"auto"},
 "steps":[{"event":"movie_button"},{"set":{"tone":"nlog","view_assist":"on"}},{"event":"movie_button"},{"set":{"view_assist":"off"}},{"unset":["hdmi"]}]}
JSON
python3 scripts/nikon_behavior.py audit --root work/nikon
```

* `review.json` is the frozen **1c26fda, C1.70 EN** no-section-link cohort,
  not a target percentage or a list of all manual sentences. `audit` matches
  section, page occurrence and digest; new unmatched items stay separate.
  C1.62 has three additional candidates in the C1.70-only PZ changes.
  The live `review` still reports unlinked sections independently. `normalized`
  identifies direct rule extractions; `related` is context, not equivalence.
  Ten headings/footnotes needed neighboring lists or table markers.
  Procedure, safety, accessory and editorial rows are classified, not
  automatically asserted as camera transitions. Check the original local
  context via `scan --page en/FILE.html`. Use `changes` before updating the
  fingerprint inventory; stale identities require re-review.
* `settings`: 46 previously unresolved editors/selectors carry structured
  reviews and evidence URLs. A checkbox set is not a single enum. Text
  lengths do not specify an alphabet. Unknown bounds stay unknown.
* `sequence` applies a simultaneous set/unset and optional one-shot event.
  Only explicit transition outputs are committed. Inspect `transition`,
  `after`, `current` and `unknown`, not just the final state. A saved bank
  records a scoped subset, not an entire user profile. Saved focus is opaque;
  changing an upstream premise invalidates dependent observations. A stopped
  camera does not become ready without a new premise. No implicit successful
  link, recorder confirmation, PC application or recovered EVR.
* `check` also executes `sequence-cases`. Each row withholds the trigger,
  applies it, then adds a quiet step. The check names a rule, not the
  only possible cause. Literal postconditions must survive the quiet step.
  Contextual checks seed a prior value where needed; relational checks
  assert the description, never an invented absolute value. A level may
  remain asserted; a consumed edge must not repeat. Counts are by
  rule/effect and premise combination, not distinct camera states.
* `roadmap` recomputes coverage by build, comparative evidence tags, run
  status and hypothesis independently. Priority 0: overlap controls and
  1080p30 joint gate; 1: related video/remote controls; 2: evidence and
  parameter gaps; 3: unmatched rule clusters by section. A missing comparison
  means no reviewed mapping in this pilot, not absent firmware functionality.
  `assist` holds each output scenario fixed and changes only View Assist.

## Stock replay

Use the repository Python environment, both exact local masters and the
[pinned model and local toolchain](../experiments/avc-stop-pending.md#avc-producer)
(compiler, ffmpeg and ffprobe). Define M170 and M162 as paths to the
corresponding masters. No device or network input. Each script accepts
one build alone and optional `--json`. A failing assertion is not a
negative firmware result. Run without Python optimization.

```sh
for probe in joint profile output wide assist admission mipu; do
  python3 "scripts/check_nikon_${probe}.py" --master-170 "$M170" --master-162 "$M162" || break
done
python3 scripts/research_graph.py context claim.nikon-lower --build C1.70
python3 scripts/research_graph.py context question.nikon-wide --build C1.62
```

`joint`: DDC and notice controls; `profile`: ordinary saved profile vs
missing record; `output`: original snapshot filter and lane requests;
`wide`: same CPU, conditional lower card enqueue, byte coverage and a
temporary decoded MOV. `assist` tests a candidate property separately
from documentary predictions. See [scope and controls](../experiments/nikon-documented-behavior.md#nikon-joined).
No output should be imported as actual card permission or real link depth.

`admission` checks upper refusal reasons without a registered medium.
`mipu` follows a modeled scene through the conditional lower path on
separate CPUs. To regenerate the build-specific map using **only**
the two comparable file observables (nominal rate and codec):

```sh
python3 scripts/check_nikon_mipu.py --master-170 "$M170" --witnesses > work/movie170.json
python3 scripts/nikon_behavior.py roadmap --build C1.70 --observations work/movie170.json
python3 scripts/check_nikon_mipu.py --master-162 "$M162" --witnesses > work/movie162.json
python3 scripts/nikon_behavior.py roadmap --build C1.62 --observations work/movie162.json
```

The optional file uses the same schema as `compare`. A mismatch generates
a priority-0 reconciliation task. Missing observations or predictions are
BLOCKED, not contradictions. The evidence map includes the originating
card, conditions, limits, dependency IDs and hypothesis separately from
run status. Negative hypotheses are not automatic disagreements with Nikon.

`query` and `step` remain single-step controls. In `sequence` and observation
comparisons, an explicit forced area, quality, shutter type or DX lens crop
is applied before evaluating dependent outputs. The same bounded rematch
handles combined AWL → group control and inhibited shutter → self-timer.
A selection in the two-card prompt requires a second press; the result
describes UI scope only. An expired standby timer does not demonstrate
readiness for a fresh recording or a restored HDMI link. Inspect `current.forced`
for prior coordinates and rules, `after` for retained premises, and
`released_overrides` for constraints that no longer apply. For example:

```sh
python3 scripts/nikon_behavior.py sequence --observations /dev/stdin <<'JSON'
{"initial":{"mode":"movie","frame_mode":"1080p30","area":"dx","quality":"normal"},
 "steps":[{"set":{"frame_mode":"1080p120"}},{"set":{"frame_mode":"1080p30"}}]}
JSON
```

This tests a requested DX/normal → forced FX/high → released override.
It does not prove that the camera restores a saved setting. Next-effects
without a handler generate explicit classification tasks; relative position
or numbering rules are not concrete identities.

## Differential experiments

```sh
# Private observations optional; see Stock replay for their origin.
python3 scripts/nikon_behavior.py differentials --build C1.70 --observations work/movie170.json
python3 scripts/nikon_behavior.py differentials --build C1.62 --observations work/movie162.json
# Only if the pinned Git object is present locally (no fetch).
python3 scripts/nikon_behavior.py verify-peers
```

The same `transport_cases` drive the native `check_nikon_ddc.py` matrix.
Its request tuple is saved size (1 FHD, 2 UHD), raw depth (0 ten,
1 eight) and requested tone. The scenario's active HDMI and capable
sink are **documentary premises**, not readings. `menu_negative` marks
deliberately excluded combinations. No menu or recording oracle.

Each selected rule has a baseline, its effective premises, the outputs
attributable to it, and controls dropping one premise or changing one
coordinate. Frame coordinates must project onto a Nikon table row. A
partial row is not a complete valid configuration. Do not execute a
blocked baseline as a positive case. `effective_changes` shows when a
single edit changes additional effective coordinates. `unresolved` lists
missing legal contrasts; the alternative may be null. An invariant may
retain the premise. Effect status unknown does not mean denial.

Coverage counts are **not additive**. `mapped` counts local graph peers,
`pinned_rules` the separate version-filtered comparisons in [peers.json](peers.json).
Use `pin_cards(full_commit)` in [nikon_differentials.py](../../scripts/nikon_differentials.py)
to regenerate from the local main history and inspect changes before updating.
A claimed result, a refuted explanation and a BLOCKED run are different.
Witness PASS/FAIL/BLOCKED counts are distinct rule IDs **per status**,
so mixed cases can contribute to multiple columns. Even a matching MOV
witness is not original execution of every premise and consequence.
`REVIEWED_JOINS` requires a build, full rule fingerprint and independently
reviewed, supported original-execution graph claim. Do not populate it
from IDs, output equality or run status alone. The first two approved
joins are clock and PCM sample-entry observations for the [low-HPD
cold arm](../experiments/nikon-documented-behavior.md#nikon-cold), not
proof that all inputs in the nominal row are compatible.

[External contrasts](external.json) are data, never downloaded or run by
the graph. Use one (repo, commit, focus) per comparison; retain separate
rows for a report and a plan at the same commit. To refresh, check the
branch tip, UTC date, license path/blob and section at that SHA, compare
against the last reviewed base and update the discriminator. A first pin
has null comparison. The offline validator checks schema, references,
and build intersections, not remote authenticity. Regenerate `graph`,
`tasks`, `roadmap` and `differentials` per build; `external_contrasts`
counts active contrasts, not repositories or firmware replications.
Keep model observations and author hardware reports separate. Exact
bindings fail closed on rule/peer drift. Cold HPD ordering and sample
entry versus SPS are explicit differential follow-ups.

## RGB and pixel controls

Use the [snapshot and color replay](../experiments/nikon-documented-behavior.md#nikon-ramp)
with the pinned local masters, vendor sources and FFmpeg. `check_nikon_bank_index.py`
isolates the Off selector. `check_nikon_ramp.py` runs the DDC snapshot,
reader, serializer, refresh and upload fragments, then separate movie
guests. Compare `profiles` with `colors.*.source_route` for the upstream
source, and `colors.*.picture` for the actual lower guest. Do not equate
them. `movie.decoded_sha256` hashes a single planar picture checked
against every decoded frame; `movie.sha256` hashes the whole container.
`bit0_changed` counts unequal even–odd triples, not effective precision.
The graph links these controls to documentary questions, not confirmations.

For [View Assist](../experiments/nikon-documented-behavior.md#nikon-assist-banks),
use `check_nikon_assist.py --ddc --json` with the same two master options.
Each `ddc` row records the saved tuple, resolver vectors, snapshot prefix
delta, local selector and bank hashes, the separate HDMI HLG field and
packet hashes. Only FHD ten-bit settings exercise the conditional
`rgb_route`. Zero uploads on the supplied path are not a cache readback.
