<a id="nikon-ctts-origin"></a>
# CTTS: prior count word or different offset groups?

**C1.70 PASS (20); C1.62 PASS (20, 22)** for instruction pairing.
**C1.70/22 full comparison FAIL; sparse comparison PASS**, not a
substitute for the missing operations. Lower-OPEN reproduction PASS
on both. Static + emulated; load base 10020000. Hardware NO-GO.
Follow-up to [stock timing](nikon-presentation.md), parent 6629f582.

## Independent read of the second cell

On f21eb7e, changing only the second count snapshot to 12345678
at an increment still yielded first_two_snapshots=True. Reproduced
at all three positions for both seeds (six false accepts). The two
reads at table+8 alias for the second new row and repeat; on the
first new row the independent read must still see the seed. Compare
against **pre**-increment state at every update. All six mutations
now rejected. Replayed both lower controls, three matched cold pairs
and the 170/22 sparse comparison: identical reports; the intrusive
170/22 full trace remains rejected. C1.70 / C1.62 PASS within the
original scope. No attribution of the fill from mirror agreement.

## Distinguishing predictions

Different grouping predicts different multiply operands or a different
new/repeated-offset branch. Instead the observed sequence on both
controls and three matching cold guests is **1001 × (3,0,0)**, new,
new, repeat. No forced counters or pixels. The earliest measured
difference is the existing BE count in the table, already present at
attachment, before row creation. The separate BE number of rows
at context+268 starts at zero in both. Pointer at +26C is native LE.

| Environment | Context / table | First two counts, before → after | Samples / rows / assigned |
|---|---|---|---|
| lower OPEN, both | 93000800 / 932A14A8 | 0,0 → 1,2 | 15 / 10 / 15 |
| cold 20, both | FE125800 / FE3C64A8 | FFFFFFFF,FFFFFFFF → 0,1 | 81 / 54 / 27 |
| cold 22, C1.62 | FE125800 / FE3C64A8 | FFFFFFFF,FFFFFFFF → 0,1 | 78 / 52 / 26 |

Offsets are 3003 then 0 ticks, not the counts. A zero first count
assigns **no** sample; the second assigns just one zero. The remaining
samples have no explicit offset. This explains the [partial CTTS](nikon-presentation.md)
pattern, not actual screen order, new W1 consumption on P_SKIP or the
cause of initialization. No substitution of estimated timestamps.

Runtime Thumb PCs, C1.70 / C1.62:

- Attach 1053D3AA / 105398EE; multiply 10624842 / 10624CD2.
- New cell 10624888 / 10624D18, repeat 106248B4 / 10624D44;
  verify R0 = table + 8 × row, pre-word and offset on every call.
- Helper 10623FC2 / 10624452 assembles four bytes big-endian, adds
  one at 10623FE2 / 10624472, branches to 10623EEE / 1062437E.
  Thus FFFFFFFF + 1 wraps to zero, then a repeat increments to one.
- Post 106248B8 / 10624D48 and header 1053BCFA / 1053823E:
  recheck row count and first two cells. Later cells are checked by
  pre-reads (including repeats), arithmetic and serialized MOV, **not**
  a post-store probe on every word. 47/245/236 observations for
  15/81/78 samples. No evidence yet identifying the earlier fill writer.

## Controls and replay

Use the pinned masters below. Run the kit's retain_mode2.py on both,
then check_nikon_mov_presentation.py with the pinned SHA and
--save-disagreement. Each original probe.MOV reproduced: 3,281,107 bytes,
SHA-256 7ec1fb484ba994425ed741fa72146a6db01d53ded5c598a99a589efe12379e3b.
The instrumented lower control reproduces it too; it is **not** a
fifth stock MOV. The observed estimate disagreement does not invalidate
the real packet timestamps.

Cold: use the #83 input-tap tree a4d91e9e6876250bd395c2d583b346234c2947d4
and its dependencies and factory. In the pinned offline 9.1.0 build,
put its scripts on PYTHONPATH and invoke this branch's
scripts/relink_nikon_ctts.py with origin or sample in **separate**
empty output mounts. Rebuilt ELF hashes in the scripts. Repeat the
#83 late state runs (bars 1, 48 s, after_wide or simultaneous) changing
only observer ELF. No new firmware calls. Compare all prior log lines
except host elapsed time, pin original logs, match input/output
manifest apart from ELF, and verify MOV bytes before interpretation.

    python3 scripts/check_nikon_ctts_origin.py C1.70 --master "$MASTER170"
    python3 scripts/check_nikon_ctts_origin.py C1.70 --pair "$TAP20" "$CT20"
    python3 scripts/check_nikon_ctts_origin.py C1.70 --sample "$TAP22" "$CS22"
    python3 -m unittest discover -s tests -p test_nikon_ctts_origin.py

Repeat master and pair for C1.62 and respective inputs. In C1.70/22
the full tap fails: projected record 22209 (zero based) TP sync
36.991917288 vs TP stop 36.991705256, **81 instead of 78**. Do not
join its operations to the parent. Rerunning the unmodified tap and
sampling only at existing calls both preserve 36,302 projected lines
and the 78-sample MOV. The latter uses addresses from 20, checks the
pointer, and observes 13 snapshots at row counts 0,1,10,11,20,21,30,
31,40,41,50,51,52. All 54 cells first FFFFFFFF in both words, then
(0,3003), then matching prefixes with an untouched suffix. No claim
about individual updates between snapshots. Negative controls reject
foreign addresses, seeds, wrong group, stack, CPU, operation, serialized
rows, self-pair and missing or inconsistent snapshot boundaries.

<!-- research-graph -->
```json
{
  "id": "exp.nikon-ctts-origin",
  "label": "CTTS: prior count word or different offset groups?",
  "anchor": "nikon-ctts-origin",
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
    "scripts/check_nikon_ctts_origin.py",
    "scripts/relink_nikon_ctts.py",
    "scripts/check_nikon_mov_presentation.py",
    "scripts/check_nikon_wide.py"
  ],
  "conditions": "Early FHD30 mode 2 lower OPEN vs paired cold #83 lever 20/22 captures. Separate C1.70/22 sparse observer.",
  "limits": "No assumed allocator cause, physical playback, cold 170/22 operation trace or new P_SKIP read.",
  "nodes": [
    {
      "id": "claim.nikon-ctts-prior",
      "label": "New cells already differ before the common big-endian increment. Group operands match on the three paired instruction traces and both lower controls.",
      "hypothesis": "supported",
      "evidence": [
        "static",
        "emulated"
      ]
    },
    {
      "id": "claim.nikon-ctts-transparent",
      "label": "The added instruction taps preserve all four cold schedules and outputs.",
      "hypothesis": "refuted",
      "evidence": [
        "emulated"
      ]
    },
    {
      "id": "question.nikon-ctts-fill",
      "label": "Which earlier writer defines the table fill before CTTS attachment in each environment?",
      "hypothesis": "open",
      "evidence": [
        "unverified"
      ]
    },
    {
      "id": "claim.nikon-ctts-mirror",
      "label": "The independent second count read agrees before every accepted operation in both controls and three paired guests.",
      "hypothesis": "supported",
      "evidence": [
        "emulated"
      ]
    }
  ],
  "edges": [
    [
      "exp.nikon-ctts-origin",
      "depends_on",
      "exp.nikon-presentation"
    ],
    [
      "claim.nikon-ctts-prior",
      "depends_on",
      "claim.nikon-stock-ctts"
    ],
    [
      "claim.nikon-ctts-mirror",
      "depends_on",
      "exp.nikon-ctts-origin"
    ]
  ]
}
```
