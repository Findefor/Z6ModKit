# Storage and replay contract

Offline research only. No camera, device discovery, firmware writes or network
inside a guest. Do not publish local paths, runs, images, traces or manifests.

## Three different kinds of checks

1. **Fast** — from a clean checkout run the public tests and graph validation
   in [AGENTS.md](../AGENTS.md). They use synthetic inputs. They do not prove
   that a private capture exists.
2. **Golden** — use the card's original checker and exact build, model, input
   and control set against a saved observation in a fresh output directory.
   Compare return status (including intended negative controls), the full
   report and any independent observations. A changed schema needs a named
   evidence comparison, not a rewritten baseline. Keep guest publication,
   host exit, image identity, freshness and audio criteria separate.
3. **Historical** — only when needed, materialize missing *derived bytes* and
   rerun the checker. A new measurement needs the pinned recipe in a separate
   run, not the materialized copy. Reproducing a conclusion is weaker than
   reproducing a file byte-for-byte. Keep the original on drift, missing
   inputs, or any timing-sensitive result. Missing evidence is BLOCKED.

## Host orchestrator

Use this entry point from any linked checkout, before invoking generators,
including networkless container launchers. An example with a reproducible
scene as the disposable product (Python with the pinned packages on PATH):

```sh
python3 scripts/research_storage.py --stage scene-check --peak-gib 1 \
  --accept ./verify-scene -- ./generate-scene
```

Here the two executable names stand for local job and verifier scripts.
The producer calls `python3 scripts/research_artifacts.py scene "$Z6_SCRATCH/scene.bin"`.
The verifier compares that file with the independently retained scene hash or
bytes. Run in the foreground. Budget all descendants and simultaneous host/VM
writes in whole GiB, rounding **up**. Count peak scratch, copies, logs and
possible loss of sparsity, not just the size after compression. Never detach
a producer. The launcher checks free space minus live reservations against
a 30 GiB floor under a common lock. This is admission control, not a quota
on unrelated programs or an underestimated peak. A child inheriting a lease
keeps it alive. Reusable slots are released on descriptor close, not by PID
or an elapsed-time guess. Use one orchestrator per job; do not re-reserve a
child already included in the estimate. Budget non-shared disks separately.

All linked trees resolve to the main checkout's ignored `work/` via Git.
`Z6_STAGE` holds durable outputs; `Z6_SCRATCH` is a new, private subdirectory.
Only put disposable material there. Without `--accept`, or if either process
fails, scratch stays for diagnosis. An independent verifier must check the
actual products and make sure any required evidence survives outside scratch.
Only its success after producer success triggers automatic cleanup. Do not
put external mounts or irreplaceable files in scratch. The launcher never
prunes old jobs. The JSON line on stderr and in `work/.storage/stages.jsonl`
reports file-count change, allocated byte delta (hard links once, APFS clones
can overlap), system-wide used-space delta and final free space. On overlapping
jobs use one start/end snapshot for the whole stage; do not sum overlapping
deltas. A successful command is not scientific acceptance.

## Collection and reconstruction

Use the pinned [scene generator](../scripts/run_w8_full_movie.py), verifying
the size and full SHA-256. Keep a single validated input per distinct scene;
mount it read-only when the recipe permits. Generate the sparse card and
per-build initial flash through the pinned fixture builders on demand.
A final guest-written FAT image or settings bank is **not** an initial image.
Never use a hard link to share writable state. Preserve sparse regions or
budget for the entire logical size. Do not change timing or omit probes just
to make an old validator pass.

- Default `Z6_CAPTURE=minimal`: no inherited full-dump flags. Record only
  necessary events, settings, run and host witnesses. Use observation filters
  supported by that build. Do not run broad capture behind the wrapper.
- Repeated `--target w1-42.bin --target input-5.bin` names exact retained
  files. Give a narrow event predicate to the producer, not a global trace.
  If hardware-model hooks cannot filter at source, budget the full observation
  in scratch and use the explicit full mode for that job.
- `--full 'why this measurement needs the complete trace'` records the reason.
  Set the required observer flags in that specific recipe; full mode does not
  turn probes on. Historical scripts that explicitly enable every dump must
  be treated as full. The wrapper cannot rewrite a shell or Docker command.
- Inside the job, after both processes exit, run
  `python3 scripts/research_artifacts.py collect "$Z6_SCRATCH" "$Z6_STAGE/arm"`.
  This handles **only** top-level W1, input, register and row files. It writes
  an independent stage-37-style `auxiliary.json` from all observed files plus
  the selected bytes (none by default). Output must not exist. Keep replay,
  logs, event sequence, controls, FAT and MOV separately as required.
  Do not discard rare/unique observations. A manifest is not a substitute
  for a measurement. Check the expected set and all seals before acceptance.
- For a previously sealed set:
  `python3 scripts/research_artifacts.py restore arm/auxiliary.json "$Z6_SCRATCH/view" donor`.
  Pass additional source directories if needed. Every size, type and SHA-256
  must match. The name comes from the original manifest, not from a host PID.
  Run the original validator on the complete reconstructed view, never on a
  previous PASS. Keep reconstruction provenance separate from new captures.

## Retention

Use a compact private manifest alongside the existing graph, not a database:
experiment and claim IDs, card revision, build and master hash, tool/model
revisions and hashes, inputs, argv, environment, ordered events, expected exit,
measured reports, hashes and tolerances, counterexamples and open questions.
Keep the original graph and its negative evidence.

| Class | Decision |
|---|---|
| KEEP | Unique originals, active references, tools, controls, timing anomalies, incomplete or unstable observations. |
| REGENERATE | Named retained inputs, tested recipe, independent expected digest and verified restoration, or a separately labelled conclusion-only replay. Never drop unique bytes on a conclusion-only match. |
| DELETE | Disposable output after successful independent acceptance, or a reviewed obsolete copy with no live dependency. Approval precedes removal of existing research. |
| UNKNOWN | Missing provenance, unclear dependencies or an untested recipe. Keep. |

Check ignored/untracked files, links, scripts, recovery manifests and reachability
before proposing removal of a checkout. Keep Git refs. An unmounted Docker
volume can still be required by a build. Report potential savings by *shared
extent group*; an individual clone normally releases no data blocks.
