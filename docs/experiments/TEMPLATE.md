# Experiment title

## Question and predicted outcomes

State competing explanations and the observable that distinguishes them.
Describe positive and negative controls.

## Inputs and method

Record model, firmware, source and module SHA-256, acquisition and extraction
provenance, architecture, load base and address basis. Mark unknowns explicitly.
Record tool commit and dependency versions, exact command and parameters, and
initial state. Use a clean revision or attach the reviewed diff for a dirty run.

## Expected and observed

Record expected and observed results and `PASS`, `FAIL`, or `BLOCKED` with a
reason per requested run. Link the smallest useful artefact. For large local
artefacts record a manifest with hashes and provenance.

## Evidence and limits

List stubs, synthetic inputs, unmeasured side effects, alternatives, and where
the result applies. Use [CONTRIBUTING](../../CONTRIBUTING.md#label-the-evidence)
tags. Record the hypothesis as supported or refuted in the tested scope, or
open. Name any earlier claim that this result refines or supersedes.

## Next step

Give the smallest follow-up that would resolve an identified unknown.

## Register the result in the pilot

Copy a collapsed metadata block from the [event controls](mipu-avc-frame-identity.md#ev-event-result)
next to the result in its tracked card. Keep its explicit HTML source anchor stable.
Give the experiment and its claims, objects, conditions and open questions unique IDs.
Record each build's module name, SHA-256 and run status. Validation compares
the recorded identity with the [published module records](../../work/analysis/version_comparison.json).
List the scripts to recheck, fixture conditions and observation limit. Give each
claim its evidence tags and hypothesis outcome. For example, a successful
negative control can have run `PASS`, evidence `emulated` and hypothesis `refuted`.

Each optional edge is a triple `[source ID, relation, target ID]`. Use `supports`,
`refutes`, `depends_on`, `limited_by` or `supersedes`. Membership and the
experiment's support or refutation of its own claims are indexed automatically.
Nodes inherit the source anchor and builds. Override `anchor` for a precise
source. Use `builds` to scope a finding to the builds where it was observed.
Make this scope explicit when run statuses differ. Record differing hypothesis
outcomes on separate, build-scoped claims. Give an addressed object its own ID,
one address space and an address per build. Keep synthetic objects local to their experiment. Stage the
card and any new scripts, then run `python3 scripts/research_graph.py validate`.
