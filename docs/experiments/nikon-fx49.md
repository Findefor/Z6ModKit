# Stage 49 · Can the FHD25 preview supply the movie_nlog SIDE ring?

<a id="nikon-fx49"></a>
**Offline only · Hardware NO-GO. C1.70 PASS · C1.62 PASS** for the
passive checks and isolated cadence replay. **Direct graph-6 port BLOCKED.** The
stock preview selects the expected mode and list, but the two output
banks do not maintain the six addresses required by the plugin.

The [job route](nikon-job-route.md#job-route-selection) predicts
mode 29 and job 6 before REC. Does this also guarantee the ring
assumed by the ARM fixture? A positive result requires all four
positions in both banks to hold eligible bases, not just one FHD
output. The 5→5 list and the initial bank rows are controls.

<a id="fx49-passive"></a>
## Passive preview, not a recording

**Emulated.** Separate C1.70 and C1.62 boots, synthetic RAW input,
FHD25 request (C01=1, C02=5), sham arm, keys
`v@20,m@24,m@31.6`, no REC. Model revision
`663416a2eebf9ea67c6e4fd3bfe5e05606525975`. Both defaults and
record-case guests exited normally; the latter is the harness case
name, not evidence of recording. No movie files. Only lines after
the unique build-specific record marker count. The defaults boot
uses its own clock: the earlier mixed count included four late
defaults stores in C1.70's 22xx bank. The C1.70 34.1 s
UI snapshot was recovered from the same scratch after a copy error
on an extra file and checked against the boot seal. C1.62 was a
separate clean run. No new guest in the checker.

Runtime addresses in hex. For EG code subtract 10020000 for file
offsets; do not subtract it from RAM addresses. The menu table at
C1819614 / C18193B4 has Thumb pointer **1024736F / 10247233** at
+7C in both the snapshot and the original startup copy. No key49
entry was observed. This is a candidate callback, not a tested hook.
The [menu experiment](nikon-menu45.md) is a different control.

The factory emitted 55 mode-29 frames per build. The first has
CFG+AC=0, then 54 have +AC=1. The observed +46C word is 1, frame
+270 is 1. This is the narrow preview, not an enabled N-Log
recording. MC40 reads the linked CFG directly. P49 only supplies
the frame, mode and CFG pointer: its reader covers C2300000 through
C2DFFFFF, **not** the C3… configuration, so its trailing zeros
are not configuration evidence.

FC CPU0 records list arguments (5,2,6) then (5,6,6), followed
by starts 8→6 and submits 6→8 in mode 29. The corresponding SIDE
pool is C235E300 / C235B6C0. CPU1 shows 44 SIDE calls each, 11
groups of four records at J+3F8+68×row, as in the
[SIDE control](nikon-route47-side.md). The port and depth sites
pair on 48 / 47 frames with R0=0. These are register observations,
not inferred bit depth from the menu. R47 gives the actual output
windows and pitches; only successful runs with all expected rows and
zero probe errors count.

| Output / window | Geometry | Y/C pitch | Y/C rows | C1.70 / C1.62 |
| --- | --- | ---: | --- | ---: |
| 49 / W4, BODY-sized | 1024×576 | 1024 | 576/288 | 15 / 15 |
| 54 / W3, SIDE | 1920×1080 | 1920 | 1080/540 | 12 / 11 |
| 55 / W5 | 1024×576 | 1024 | 576/288 | 6 / 8 |

SIDE C−Y is 33B900, but that spacing does not imply the
2880-byte pitch or 12-bit data needed by the plugin. The observed
FHD bases start with slots 0,1,2,3, then **EAD59800** outside the
pool, then slot 5. Slot 4 appears only at the ninth output. The
eligible set is EAA20000 + 677200×i, i=0…5. Only 6/12 and 6/11
successful SIDE outputs use an eligible base; others include
CFDD2200, CFF54400 and D00D6600 on both builds.

<a id="fx49-banks"></a>
## Both banks, port 3

**Emulated.** From the first mode-29 list event, count R47 stores
at the offsets below, relative to register base 20100000.
Match each generation-2 channel-0 take to the last
preceding store, including earlier stores inherited at the boundary.
All eight rows agree in 49 / 48 snapshots. Every successful W3
base matches at least one row at its timestamp. This is not a
unique selection: the fifth W3 output matches 230C, 234C and 238C.

| Offset | C1.70 writes / zero / foreign nonzero | C1.62 writes / zero / foreign nonzero |
| --- | --- | --- |
| 220C | 6 / 3 / 2 | 6 / 2 / 3 |
| 224C | 6 / 3 / 1 | 6 / 3 / 2 |
| 228C | 6 / 0 / 0 | 6 / 0 / 0 |
| 22CC | 6 / 0 / 0 | 6 / 0 / 0 |
| 230C | 6 / 1 / 5 | 6 / 2 / 2 |
| 234C | 6 / 0 / 4 | 6 / 3 / 2 |
| 238C | 6 / 0 / 0 | 6 / 0 / 0 |
| 23CC | 6 / 0 / 0 | 6 / 0 / 0 |

The initial 22xx bank has slots 0–3. The other bank still
contains EAD59800 three times and EB093000 once. Later both
contain zeros or foreign addresses. C1.62 also has C2D047F1
and C2D04809 in the stores. No allocator origin is inferred.

<a id="fx49-list"></a>
## What does the factor change?

**Static + emulated.** Use the same startup copies as
`check_nikon_job_route.rom`. The two BL targets are independently
decoded on each master. The FC factor result for 5→6 is 18 hex.

| Site | C1.70 | C1.62 |
| --- | --- | --- |
| List entry | 10266478 | 1026633C |
| Factor BL → function | 10266494 → 102B44DA | 10266358 → 102B4126 |
| Bit BL → function | 102664C6 → 102B44AC | 1026638A → 102B40F8 |
| Table | C2BA8338 | C2BA818C |
| Caller branch through readout | 102664CA…102664E4 | 1026638E…102663A8 |

Each table pair is at base + 8×(7×source + target). The predicate
tests bit (step−1) mod period. Original caller code dispatches
1 to pop/requeue, 0 to peek. The replay executes the original
predicate and branch up to the queue call, not the queue helpers.
On each build, 5→5 has period/mask 1/1 and 144 pop decisions.
5→6 has 18/7FFFFF hex and 138 pop decisions, with peeks at
24,48,72,96,120,144. Six input records times 24 gives 144 list
positions. FE34 reports the change to 1516×854; it does not
identify one list position per FE. **No 144-frame cadence or
causal explanation of the bad bases is established.**

<a id="fx49-arm"></a>
## Separate ARM fixture

**Emulated, not Nikon firmware.** The attached lab's 31/31
upstream files match [JKWTCN movie_nlog and SDK, MIT](https://github.com/JKWTCN/z7ii-extensions/tree/83b73185aa3d680e2e541e27642f8d8341dd7355/extensions/plugins/movie_nlog).
The five model/license blobs match
[qemu-expeed, GPL-2.0-or-later](https://github.com/abaeyens/qemu-expeed/tree/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu);
the bridge uses the same license. The separate
[decoder, MIT](https://github.com/Findefor/Z6ModKit/blob/baaa8a57a338db6630d73891d7862a0a39b3f433/scripts/check_nikon_nlc48.c)
matches byte for byte. No upstream or lab files are distributed here.

The supplied recipe pins Unicorn 2.1.4, pyelftools 0.32 and
ziglang 0.13.0. On arm64 macOS the offline adapter used Unicorn
2.1.4, Apple clang 21.0.0, Thumb Cortex-A7, Rust LLD 20.1.8
and a minimal ELF32 reader instead of Zig and pyelftools.
The JIT required host permission. The unmodified `run.py` ran
without `--save`. Both address fixtures passed 43/43 probes,
25 packets, 50 decoded planes, 75,161,600 bytes per stream,
SHA-256 `29bb849e2adc7b053d99e57fe42f4ab11379375f2b3d41fc76c82c49a6f865f3`.
The 17 SDK symbols match. **Exact JSON FAIL:** clang also emitted
`__aeabi_llsl`, supplied separately for the 64-bit shift.
After excluding only that compiler symbol, all fields matched.
The reference and observed JSON hashes are respectively
`3d28fa3c30acaaf7c66c93d0f6d4f7ebe05c66fc914a644ee54631bc2c597578`
and `d697d5f8f7f19d00019716276c442a0f22fbddeb3afb9b475a734373a8468881`.

The fixture stubs three buffer and three F2 functions. Settings
save/select, diagnostics, inline install/restore, movie hook,
mode claim/release, options, RAW input and picture ID remain
unverified. Its chart, synthetic DMA, clocks, NEF bridge and
in-memory file service do not establish native integration,
allocation lifetime, FAT, real-time capture or color quality.
Next: associate each list position with an actual bank write and
owner before testing any change to the routing.

## Reproduction

Use the [checker](../../scripts/check_nikon_fx49.py) with the
private master and sealed FX directory, not a new boot. The
checker verifies all nine boot entries and their pinned seal.
Use the main checkout's host storage guard, substituting the
three arguments for each build. The acceptance pass rechecks the
passive records, reopens and hashes the master, and repeats the
startup callback check and both Thumb replays. All ROM fields
must agree, including the callback.

```sh
export PYTHONDONTWRITEBYTECODE=1
build=C1.70
master=work/analysis/Z6_2_0170/eg1850_mas_01700.bin
root=work/lifecycle49/170FX
.venv/bin/python -B scripts/research_storage.py --stage lifecycle49 --peak-gib 2 \
  --accept .venv/bin/python scripts/check_nikon_fx49.py verify "$build" "$master" "$root" \
  -- sh -c '.venv/bin/python -B scripts/check_nikon_fx49.py run "$@" > "$Z6_SCRATCH/report"' \
  fx49 "$build" "$master" "$root"
```

For C1.62 use `C1.62`, `work/analysis/Z6_2_0162/eg1850_mas_0162a.bin`
and `work/lifecycle49/162FX`. Both replays passed. The
[seven synthetic checks](../../tests/test_nikon_fx49.py) cover
inherited and ambiguous positions, zero and foreign bases, stale
or absent values, duplicate rows, interruption, boot isolation,
missing or foreign masters and altered ROM results.

<details>
<summary>Evidence graph · FHD25 preview and list cadence</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-fx49",
  "label":"FHD25 mode 29: native SIDE list cadence and both output banks",
  "anchor":"nikon-fx49",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_fx49.py","scripts/check_nikon_job_route.py","scripts/trace_mipu_wait.py","scripts/trace_mipu_registration.py"],
  "conditions":"Offline passive synthetic RAW FHD25 preview, no REC. Separate original Thumb startup and list predicate replay, 144 positions for each of two pairs.",
  "limits":"No live queue execution in the replay, no FE-to-list bijection, no physical camera or recorder integration. The independent ARM fixture is not a Nikon build.",
  "nodes":[
    {"id":"claim.nikon-fx49-list","label":"The original 5 to 6 list predicate peeks every 24th position, unlike the 5 to 5 control.","anchor":"fx49-list","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-fx49-bank","label":"All eight port-3 positions remain within the six SIDE bases in stock mode-29 preview.","anchor":"fx49-banks","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-fx49-owner","label":"Which list positions, owners and writes account for the foreign SIDE bases?","anchor":"fx49-banks","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.nikon-fx49","depends_on","exp.nikon-job-route"],
    ["question.nikon-fx49-owner","depends_on","claim.nikon-fx49-bank"],
    ["question.nikon-fx49-owner","depends_on","claim.nikon-fx49-list"]
  ]
}
```

</details>
