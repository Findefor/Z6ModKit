<a id="nikon-presentation"></a>
# W1 display order versus stock composition coverage

**C1.70 PASS; C1.62 PASS** for the rejoin, projection and four video
readbacks (lever 20/22). Host analysis only. The late stock transfer
hypothesis is **refuted**. Historical [mode 2](nikon-documented-behavior.md)
used supplied lower OPEN; its exact 15-picture file (7ec1fb48…) is locally
**BLOCKED** for fresh playback, not a fifth observation. #85's separate
PCM duration **FAIL** is unchanged. Hardware NO-GO.

## Original DI at two hypothetical display times

Parent [fixed sync choice](nikon-w1-choice.md) 0c5e2c14. Do **not**
reselect W1. The supplied w1_ctts_probe.py (SHA-256
`24611b711535f8d2e871894d9f48c65596684fe6dfaec4a5b19286ec457fb032`)
passed 7 self-tests and four [byte pins](nikon-w1-order.md). Independent
replay checks *both* #85/#83 hashes there and each guest ledger, preserves
guest/sample/DI digest, slot pair, writer, sync and W1 finish. All shared
probe metrics agree. Two unpublished C1.62/22 syncs excluded. W1 generations
are local to a guest. No claim that P_SKIP reads DI.

| Build/lever | coded / gaps | unique latest at sync / also picked / when current | linear → CTTS reversals | comparable | full triples / reversals |
|---|---:|---:|---:|---:|---:|
| 170/20 |81/7|72/70/25|24/66 → 3/67|21→3 /59|20 · 21→3 /56|
| 170/22 |78/6|67/65/25|26/65 → 4/65|22→4 /59|20 · 22→4 /55|
| 162/20 |81/4|76/74/26|23/72 → 1/72|23→1 /68|23 · 23→1 /65|
| 162/22 |78/1|77/73/19|24/75 → 19/75|24→19 /74|25 · 24→18 /73|

318 coded; 300 distinct bound picks. Of 292 distinct latest-at-sync
generations, 10 are never picked and 187 are picked but never when current.
95 current hits are invariant. No adjacent repeats. Compare literal adjacent
display ticks, never connect across a hole. Comparable = both endpoints
bound on both clocks at that tick edge (90→27 /260); full = all three
bound, retaining edges between consecutive intact groups (86→26 /249).
All bound edges: 97/278 → 27/279, including **2→8** across group boundaries.
With the stock edit visibility mask alone, linear is 94/274. Removing the
whole first group still gives 94/268 → 25/269.

Zero-based index i: linear i×1001; mode-2 candidate adds [3003,0,0]
then subtracts 1001, ordering samples 2,3,1 … **by time**. No generation
sort. Minimum start = max(0, sync relative to first − PTS), zero decode
cost; common start is the larger minimum for that run. Age is common
start + first sync + PTS − completed W1 time, not sensor or screen delay.
Nearest-rank quantiles, ms (rounded, integer arithmetic before reporting).

| Build/lever | linear / candidate min | linear p50 / p95 / max | candidate p50 / p95 / max |
|---|---|---|---|
|170/20|0.007 / 33.373|138.919 / 138.929 / 3809.260|105.555 / 105.562 / 3775.893|
|170/22|0.257 / 33.623|138.445 / 1807.085 / 2474.355|105.152 / 1773.719 / 2440.989|
|162/20|0.003 / 33.370|139.009 / 139.019 / 3041.917|105.646 / 105.652 / **3108.651**|
|162/22|0.253 / 33.620|141.042 / 408.058 / 408.112|107.722 / 374.718 / 374.758|

The order benefit survives full groups, not a general latency benefit:
176 become one tick younger and 88 two ticks older. Mean on intact groups
is **exactly unchanged**. An ordered synthetic input gets worse.

## What was actually stored?

The first visible divergence is already CTTS run 1, not edit origin,
stts cadence or slot rotation. In verify_movie_file.fhd30_timing the
15-picture control requires counts/offsets (1,3003),(2,0) ×5.
Each late MOV instead stores v0 **(0,3003),(1,0)** per group. Zero
count assigns nothing. Expanded sequentially there are only 27/81
or 26/78 explicit zeros, then 54 or 52 **unassigned** (total 106/318).
No active nonzero. This is neither absent CTTS nor complete zero CTTS.
Grouping by three survives in the row pairs, not the sample counts.
No mux-writer PC was captured here; trace the two run lengths before
serialization next, without inferring an internal variable from the file.

In both builds stts = (N,1001), clocks 30000, elst = (N×1001,1001,1,0).
Strict PTS unknown for the uncovered suffix. With ffprobe 4.4's observed
zero extension, DTS=PTS=i×1001; with edit subtract 1001, first packet
discarded, 80/77 shown, last duration 2002 vs stored 1001. Both modes
agree on every packet position, size, hash, clock and visible decoded
order; 318 before / 314 after. The pinned AVC slices yield POC
0,2,…,28 per 15-picture GOP, last GOP truncated. This matches the
[model](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_h264.c#L190-L210)
and demux order, **not** the hypothetical DI permutation. Uses original
NAL parsing, not decoded pixel equality as an ordering oracle.

## Local reproduction

Use the original per-guest captures and master identities below (load
base 0x10020000); never the diagnostic movie as the stock input.

```sh
set --
for s in 170 22 162 22162; do
  set -- "$@" --pair "$F/result$s.json" "$I/result$s.json" "$I/tap$s"
done
PYTHONPATH="$PR73/scripts" python3 scripts/check_nikon_presentation.py "$@" --private "$new_rows" > "$summary"
# For each s use stock_mov from the corresponding pinned summary.
python3 scripts/check_nikon_mov_presentation.py "$I/tap$s/replay/record/DSC_0001.MOV" --sha256 "$hash" --output "$report"
python3 -m unittest discover -s tests -p 'test_nikon*present*.py'
```

Negative controls include monotone groups, gaps, unpinned reports,
missing packets, malformed coverage and wrong hashes. No capture,
MOV rewrite, guest timing change or hardware inference.

<!-- research-graph -->
```json
{
  "id": "exp.nikon-presentation",
  "label": "W1 display order versus stock composition coverage",
  "anchor": "nikon-presentation",
  "runs": {
    "C1.70": {
      "module": "eg1850_mas_01700",
      "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4",
      "status": "PASS"
    },
    "C1.62": {
      "module": "eg1850_mas_0162a",
      "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b",
      "status": "PASS"
    }
  },
  "scripts": [
    "scripts/check_nikon_presentation.py",
    "scripts/check_nikon_mov_presentation.py",
    "scripts/check_nikon_w1_order.py",
    "scripts/verify_movie_file.py",
    "scripts/w8_recorded_mov.py"
  ],
  "conditions": "Pinned #83/#85 replay; lever 20/22, same DI samples and four original MOVs.",
  "limits": "Host projection; partial CTTS. No measured latency, extra native reads or hardware.",
  "nodes": [
    {
      "id": "claim.nikon-presentation",
      "label": "At common start, intact DI triplets reduce reversals without lowering their mean age.",
      "hypothesis": "supported",
      "evidence": [
        "emulated"
      ]
    },
    {
      "id": "claim.nikon-stock-ctts",
      "label": "The four late MOVs apply the full early mode-2 composition pattern.",
      "hypothesis": "refuted",
      "evidence": [
        "emulated"
      ]
    }
  ],
  "edges": [
    [
      "exp.nikon-presentation",
      "depends_on",
      "exp.nikon-w1-choice"
    ],
    [
      "claim.nikon-presentation",
      "depends_on",
      "claim.nikon-w1-order-rank"
    ],
    [
      "claim.nikon-stock-ctts",
      "depends_on",
      "exp.nikon-frame-avc"
    ]
  ]
}
```
