# Z6ModKit research workflow

## Storage contract for the orchestrator and every agent

These rules apply to the lead, evidence, research, implementation and review
roles, including worktrees with older instructions. Pass them in assignments.
Read [research storage](docs/research-storage.md) before generating data.
Use `scripts/research_storage.py` **on the host** for every data-producing
job, including historical replay. Budget the whole process tree and concurrent
jobs on the shared volume. Never spend the last 30 GiB. If admission fails,
do not start the job. Report net allocated bytes, file count and free space
at stage close. The ledger is local, not research evidence.

- Evidence agents inventory first. Use existing checks, canonical scenes
  and newly generated sparse device fixtures. Default to minimal observation;
  name exact frame/event targets, or give a research reason for full capture.
- Research and implementation agents preserve primary observations, negative
  controls, anomalies and recipe hashes. Use a fresh scratch path only for
  disposable outputs. Never write into a reference run or hard-link mutable
  images. Legacy launchers with explicit capture flags are full captures.
- Reviewers independently recompute the required assertions. A missing input
  blocks that check. A saved PASS, matching hash or regenerated copy is not
  a new observation. Only clean new one-off scratch after producer **and**
  verifier succeed. No blanket cleanup of old runs, worktrees or Docker.

Start with [STATUS.md](docs/STATUS.md) for the current question and run status,
[RESEARCH.md](docs/RESEARCH.md) for evidence, and [CONTRIBUTING.md](CONTRIBUTING.md)
for evidence tags and publication rules. Use the local audit when available.

- Use Nikon Z6 II C1.70 alone for exploratory research, tracing, hypothesis
  tests, and intermediate controls.
- Run C1.62 only to verify key findings or check for regressions. Once C1.70
  establishes or overturns a mechanism or resolves a blocker, repeat the
  decisive test and its controls on C1.62. For regressions, rerun the affected
  checks against their recorded baselines. Skip duplicate exploratory runs.
- Limit claims and graph entries to the builds tested. If C1.62 verification
  is blocked, record why and keep the C1.70 result scoped to C1.70.
  Verify module hashes, addresses, and conclusions per tested version.
  Record load base and distinguish file offsets from
  runtime addresses. Keep external Z30, Z7 II, and stabilization findings as
  candidates with source URL, commit SHA, transferable method, and the Z6 II
  check still needed. Search results can add candidates to review.
- Keep execution offline. Do not discover or connect cameras, use USB/PTP,
  send service commands, or write firmware. Hardware experiments require a
  separate, specific user task.
- Before an experiment, read STATUS, find the relevant ID with
  `python3 scripts/research_graph.py index <keyword>`, and run
  `context <id> --build C1.70` with the same script. Substitute C1.62
  only for the verification or regression checks above. Open the
  cited card sections. A missing link is a gap in pilot coverage.
- Update the card and its structured relations in the same commit. For a
  shared script, use `python3 scripts/research_graph.py impact scripts/<file>.py`
  to identify registered results to recheck.
- Define a question and a discriminating prediction. Run the smallest control
  and negative control that can resolve it. Review the actual code and results
  before accepting a substantive conclusion or analyzer change.
- Use one substantial research step per branch and future PR. Record it in an
  [experiment card](docs/experiments/TEMPLATE.md) and update the status page.
  Minor editorial changes need no card. Apply the relevant evidence tags from
  CONTRIBUTING and record the hypothesis outcome separately. Keep negative
  results and name the earlier claim when correcting it.
- Finish with a supported or refuted result in the tested scope, a reproducible
  negative result, or the concrete reason the question remains open. Record the
  limits, changed files, commands and actual outcomes, and the next question.
  Stage selected paths, verify the diff, commit locally, and prepare the PR
  scope by inspecting every outgoing commit. Get explicit authorization before
  push, public PR creation, merge, or changes to GitHub settings.

## Checks from the repository root

Use the existing analysis environment with the pinned packages in
[requirements.txt](requirements.txt). Use `.venv/bin/python` below or
`work/.venv/bin/python` in a checkout that already uses that location.

```sh
.venv/bin/python -m pip check
.venv/bin/python scripts/check_repository.py --with-dependencies
.venv/bin/python scripts/research_graph.py validate
.venv/bin/python -m unittest discover -s tests
.venv/bin/python scripts/fw_inspect.py --help
.venv/bin/python scripts/analyze_ptp.py --help
```

GitHub Actions runs these on public inputs. For the two-build regression
replay only, supply the exact masters as documented in the
[MIPU → AVC card](docs/experiments/mipu-avc-frame-identity.md).

```sh
.venv/bin/python scripts/replay_mipu_surface.py \
  --source-162 work/analysis/Z6_2_0162/eg1850_mas_0162a.bin \
  --master-170 work/analysis/Z6_2_0170/eg1850_mas_01700.bin
```

Record `PASS`, `FAIL`, or `BLOCKED` for each requested build. Inspect a changed
field and explain it before changing the reference. Keep firmware, keys, dumps,
and private notes local.
