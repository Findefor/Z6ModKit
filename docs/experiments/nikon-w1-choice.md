<a id="nikon-w1-choice"></a>
# First-sync readiness versus W1 choice

C1.70 **PASS**, C1.62 **PASS** (host replay). Hardware NO-GO.
If the second pair only becomes usable between choices, its exact
generation cannot already be complete on the first sync. If the
permutation alone explains staleness, undoing it should improve both
ordering and latest-ready hits. Neither prediction holds.

## Reproduction

Use the [four #89 input triples, SHA-256s and capture conditions](nikon-w1-order.md)
with the all-segment and target validation at `670aaa10d590e4a9f28ccdc29aa0528d0cc76841`.
No change to the stock modules (load base `0x10020000`), logs or media.

```sh
PYTHONPATH="$PR73/scripts" python3 scripts/check_nikon_w1_choice.py \
  --pair "$F/result170.json" "$I/result170.json" "$I/tap170" \
  --pair "$F/result22.json" "$I/result22.json" "$I/tap22" \
  --pair "$F/result162.json" "$I/result162.json" "$I/tap162" \
  --pair "$F/result22162.json" "$I/result22162.json" "$I/tap22162"
python3 -m unittest discover -s tests -p 'test_nikon_w1_choice.py'
```

F and I are the private #85 and #83 report roots. Each case lists
both snapshots of both slots, Y/C bases, last overlapping completion,
writer, developer ordinal, age and next overlap. A changed complete
generation, partial alias, missing W1 or unidentified slot is not a hit.
On consecutive coded, bound, non-retained edges by enqueue rank,
3→1 has 82/89 reversals, 1→2 has 6/82, 2→3 across banks has 0/88.
**82/82** had both exact pairs at the first sync, neither changed by
the second; zero unresolved. Example C1.70/20 sync 1 at 35.724489416 s:
rank 3 slot 0 `9b82c000/9ba2be00` dev 118 at 35.719039904 s and rank
1 slot 4 `9b1b9000/9b3b8e00` dev 116 at 35.652312960 s. At sync 2
(35.757859416 s) the pairs persist but the global latest is 119.

## Counterfactual, not a MOV reorder

On all 106 complete triples including retained targets, look up the
rank in its own enqueue group among the six #83 positions **at the
original sync time**. No requeue, future writes, gap bridging, or
cross-guest edges. Exclude two uncoded positions. The 294 P_SKIP
labels are inherited clocks, not new stock reads.

| Build / lever | ready 3→1 cases | reversals 312 | reversals 123 |
|---|---:|---:|---:|
| C1.70 / 20 | 22 | 24 | 3 |
| C1.70 / 22 | 20 | 26 | 4 |
| C1.62 / 20 | 22 | 23 | 1 |
| C1.62 / 22 | 18 | 24 | 19 |

| Measure | observed 312 | fixed sync 123 |
|---|---:|---:|
| reversals / bound edges | 97/278 | 27/279 |
| within triple | 95/184 | 19/187 |
| across triples | 2/94 | 8/92 |
| forward gaps / total intervening ordinals | 111 / 1078 | 27 / 802 |
| complete / no W1 / partial | 300 / 18 / 0 | 300 / 18 / 0 |
| latest / older | 95 / 205 | 2 / 298 |
| mean age over complete pairs, ms | 168.802 | 170.470 |

Both select the same 300 distinct run-scoped generations available
in those groups; none omitted. Ordinal jumps are not missing pictures.
Order improves overall but **latest hits collapse**; C1.62/22 alone
retains 19 reversals. Neither policy establishes pixel reads, fresh
exposure or causality. Parent PCM failures are unchanged. Negative
controls include delayed, substituted and partial pairs, a missing
sync, repeated run and conflicting overlap. Next distinguish enqueue
timing from producer assignment in the remaining reversals.

<!-- research-graph -->
```json
{
  "id": "exp.nikon-w1-choice",
  "label": "Exact W1 readiness and fixed-sync choice",
  "anchor": "nikon-w1-choice",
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
    "scripts/check_nikon_w1_choice.py",
    "scripts/check_nikon_w1_order.py",
    "scripts/check_nikon_frame_avc.py",
    "scripts/check_nikon_avc_inputs.py"
  ],
  "conditions": "Four validated late input histories, original six positions at each sync.",
  "limits": "Counterfactual address binding, not stock reads or hardware.",
  "nodes": [
    {
      "id": "claim.nikon-w1-ready",
      "label": "Both exact generations are present at first sync on 82 of 82 non-retained rank 3 to 1 reversals.",
      "hypothesis": "supported",
      "evidence": [
        "emulated"
      ]
    },
    {
      "id": "claim.nikon-w1-choice",
      "label": "Selecting 123 instead of 312 at fixed syncs improves both order and latest hits.",
      "hypothesis": "refuted",
      "evidence": [
        "emulated"
      ]
    }
  ],
  "edges": [
    [
      "exp.nikon-w1-choice",
      "depends_on",
      "exp.nikon-w1-order"
    ],
    [
      "claim.nikon-w1-ready",
      "depends_on",
      "claim.nikon-w1-history"
    ],
    [
      "claim.nikon-w1-choice",
      "depends_on",
      "claim.nikon-w1-order-rank"
    ]
  ]
}
```
