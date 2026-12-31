# Stage 49 · Two independent record requests on one preview

<a id="lifecycle49"></a>
**Historical control for the movie_nlog port**, not the plugin. C1.70
only. Synthetic mode 21/job 9, FHD25; the [stage 48](nikon-nef48.md)
unmodified task remains the one-shot reference. The question is whether
the first request changes publication *before* an identical second
request. If not, A and B should select the same words on FE41. No
hardware, camera protocol, HDMI, REC, movie admission or host mux.

<a id="lifecycle49-history"></a>
## Cold controls and boundaries

Precommitted 34.155 s (none or seven frames) then 35.475 s (25).
Identical fresh FAT SHA-256
`c539cd620cb098fee064635763a42e688383bec51a46131a784715803d6bd0ce`;
identical [RAM code](../../scripts/nikon_lifecycle49_guest.py) and
[observation](../../scripts/relink_nikon_lifecycle49.py). Independent
epochs in [SIDE](nikon-side49.md) and [W8](nikon-w849.md).
Both runs finished at 39 s, QEMU exits 0/0 each, not a file criterion.

| Boot · session | File | Count | Consecutive FE | W8 allowed / current (max current run) | First refusal |
| --- | --- | --- | --- | --- | --- |
| A · 2 | none | 0/25 | – | 0 / 0 (0) | 41 W8 C2D37869 |
| B · 1 | FIRST.NLC | 5/7 | 8–12 | 5 / 5 (5) | 13 W2 CFF54400 |
| B · 2 | SECOND.NLC | 8/25 | 41–48 | 8 / 4 (2) | 49 W8 C2D24021 |

Both published segments start with the first RAW after their own
command, not a later qualifying window. Separate SHA-256s:
`c4cb9a255188f48ea7d2f34ee3ee14a6e758d187ef18db0ab12d89f3fe6e3335`
and `1a008df77b41fbadfe20630f34ca3ecc2fa0d6c6cc523bae776b044e12175e9d`.
No physical W8 lease proven. Zero complete W8 pairs fetched through
the W2 evaluator in both: even *all* its reads together are too
small per invocation. Model output comes from before byte reduction.
Both W2 planes intact through private copy 5/5 then 8/8 (max 5,8);
two full NEF transfers per image and decoded sample equality.
No concat. Warm history changes the outcome; it does not guarantee
a clean request. No claim which of copy, NEF and file traffic is
sufficient: the plugin investigation took priority over additional
two-signal boots, including C1.62 replication.

In FE11–128 all selection times match A/B. First differing selected
W2 and W8 values at FE17. FE41 already published at 35.297172592 /
35.299995704, **before** the fixed second signal. Same EBD85600 Y.
A0 FE41,49,57,65 W8 in A: C2D37869, C2D381F9, C2D38B89,
C2D23D79. In B: ED7FAC00, C2D24021, zero, ED7FAC00. Passive
observations after refusal are not captured packets. On FE57 both
gates fail in B. Guest order is tick, W8, W2, geometry. A W8
failure does not execute W2 validation; the independent census does.

<a id="lifecycle49-count"></a>
## Every primary selection, not evaluations of alternate rows

Each cell is **W2 outside / W8 invalid / both : total**. Row is
(FE−1) mod 4, bit 2 selects the bank. Verify actual primary offset,
MMIO writer, new store epoch including equal replacements and next
replacement (or right censoring); no expected-zero predicate.
Raw controls from [47](nikon-nef48-side.md) and [48](nikon-nef48.md).

| Boot | 0 | 1 | 2 | 3 |
| --- | --- | --- | --- | --- |
| 47 170Long100 FE11–167 | 28/4/3:39 | 19/11/2:39 | 0/0/0:40 | 0/0/0:39 |
| 47 162Pool100 FE11–167 | 29/6/3:39 | 17/11/3:39 | 0/0/0:40 | 0/0/0:39 |
| 48 170Owner FE11–128 | 4/1/0:29 | 4/1/1:29 | 0/0/0:30 | 0/0/0:30 |
| 48 162Span25 FE11–128 | 3/1/1:29 | 1/0/0:29 | 0/0/0:30 | 0/0/0:30 |
| 49 170A FE11–128 | 3/12/0:29 | 4/0/0:29 | 0/0/0:30 | 0/0/0:30 |
| 49 170B FE11–128 | 6/12/2:29 | 6/9/1:29 | 0/0/0:30 | 0/0/0:30 |

<a id="lifecycle49-proof"></a>
## Recheck

Runtime EG base 10020000. Two command IDs, one recorder binary,
non-overlapping 256-byte record arenas D1007000..D10078FF and
D1007900..D100DEFF; shared service descriptors start at D100E000.
Busy until the last terminal callback, write and close including fd=0;
no retry or reset. Distinct filenames, disjoint cookies 1…14 / 257…456.
Launch the task in the synthetic preview as in stage 48; place the
selector entry at D1004000 and signal at D1005000. Commands
(0x407,1) for B only and (0x419,2) for both. Snapshot at 38.41 s.
Under the host storage guard run
`scripts/check_nikon_lifecycle49.py DIR MASTER MODEL SCENE --seal HASH`.
SHA-256 of seal manifest (trace, journal, control, inputs, boot and recipe):
A `3acacd9f0e52ca08a5ad18f17c1a7e5329822b10c6bb1113fb8fd895e6d5a695`,
B `71c49c1491f6408a5978d5a9ebc38a391023bf7b85b24f9f3af32b09f98862a1`.
These are run-specific, not regenerated evidence.

[Directory walker](../../scripts/check_nikon_route47_direct.py):
zero ends names, not cluster ownership. Before correction a 2→2 loop,
2→3 cross-link and free next cluster escaped after the terminator.
After: reject all three, accept 2→EOC and 2→4→EOC. Review found one more
false empty result: an EOC **starting** cluster skipped the entire
root or a nested DCIM containing a MOV. Refuse both before following
links; EOC is valid only after a real cluster. No inference of
damaged originals from the bug. See [FAT tests](../../tests/test_nikon_route47_direct.py)
and [request adversaries](../../tests/test_nikon_lifecycle49.py).

<details>
<summary>Evidence graph · Equal late requests after different histories</summary>

<!-- research-graph -->
```json
{
  "id": "exp.nikon-lifecycle49",
  "label": "Equal late requests after different histories",
  "anchor": "lifecycle49",
  "runs": {
    "C1.70": {
      "module": "eg1850_mas_01700",
      "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4",
      "status": "PASS"
    },
    "C1.62": {
      "module": "eg1850_mas_0162a",
      "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b",
      "status": "BLOCKED"
    }
  },
  "scripts": [
    "scripts/check_nikon_lifecycle49.py",
    "scripts/nikon_lifecycle49_guest.py",
    "scripts/relink_nikon_lifecycle49.py",
    "scripts/check_nikon_nef48.py",
    "scripts/check_nikon_route47_direct.py"
  ],
  "conditions": "Two C1.70 offline histories without movie REC. Separate guest commands.",
  "limits": "No joined session, W8 lease or camera claim; C1.62 not repeated for this control.",
  "nodes": [
    {
      "id": "claim.nikon-lifecycle49-history",
      "label": "An early recording changes the later W8 word before the second signal.",
      "anchor": "lifecycle49-history",
      "builds": [
        "C1.70"
      ],
      "evidence": [
        "emulated"
      ],
      "hypothesis": "supported"
    },
    {
      "id": "claim.nikon-lifecycle49-second",
      "label": "The earlier request suffices to deliver all 25 packets from FE41.",
      "anchor": "lifecycle49-history",
      "builds": [
        "C1.70"
      ],
      "evidence": [
        "emulated"
      ],
      "hypothesis": "refuted"
    },
    {
      "id": "claim.nikon-lifecycle49-fat",
      "label": "A directory's first cluster may be EOC, or a zero name may end allocation checks.",
      "anchor": "lifecycle49-proof",
      "builds": [
        "C1.70"
      ],
      "evidence": [
        "static"
      ],
      "hypothesis": "refuted"
    }
  ],
  "edges": [
    [
      "claim.nikon-lifecycle49-history",
      "depends_on",
      "claim.nikon-nef48-late"
    ],
    [
      "claim.nikon-lifecycle49-history",
      "depends_on",
      "claim.nikon-w849-retained"
    ],
    [
      "claim.nikon-lifecycle49-second",
      "depends_on",
      "claim.nikon-lifecycle49-history"
    ],
    [
      "claim.nikon-lifecycle49-second",
      "limited_by",
      "condition.nikon-nef48-tap"
    ],
    [
      "claim.nikon-lifecycle49-second",
      "depends_on",
      "claim.nikon-side49-stale"
    ],
    [
      "claim.nikon-lifecycle49-second",
      "depends_on",
      "claim.nikon-lifecycle49-fat"
    ]
  ]
}
```

</details>
