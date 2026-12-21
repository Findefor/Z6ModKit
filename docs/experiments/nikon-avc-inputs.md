<a id="nikon-avc-inputs"></a>
# Six AVC positions per sync: which inputs actually reach the model?

[Late lineage](nikon-lineage.md) bound 24 IDR reads, not 318 reads.
Test whether rotating through the six programmed pairs would supply a
fresh measured W1 on every picture. Count actual reads from PX only.
A group receipt does not prove that the codec ever read all three
pictures, or that its owner returned the allocation. Hardware NO-GO.

## Original logs first, then a single-guest test of the missing links

Replay both lever timings separately on each build (FHD30, HDMI 10-bit
request, Off, STANDARD, HPD 22, REC 35/38). TP slot 1084 provides the
individual Y/C address-write times. Each input must have a 0x1ffe00
plane separation. Track both banks at every ordinary sync and check
the first address independently against TP sync. The ending sync has
no picture; the zero is a reset, not a seventh input. No missing
position is supplied from another guest.

The four original #78 logs provide ordered register and W1 histories,
PX reads and BY scope, **not** enqueue packets, status reads or ACKs.
They contain 320 picture syncs, 1,920 resident positions, 24 actual
reads and 296 no-load syncs. Two trailing C1.62 simultaneous P pictures
never reach the file. The four original #78 reports still reproduce
byte for byte. Positions 0,4,8 then 32,36,40 are **candidate** slots,
not proof of six loads. The initial TP histories predict 18 candidate
pictures without an earlier observed W1 to that Y/C pair.

Four separate instrumented cold boots add the #62 queue and bank
observers, the existing RS/RP observers and a read-only diagnostic
snapshot (DI) on each picture. For acceptance require each initial
manifest, DDC, guest events except additional owner fields, TP/PX/VF,
LN/LT, BY, JR seals and MOV bytes to match that run's own unmodified
#78 control. No comparison fills gaps. DI runs at the stock encoder
entry; it does not change its inputs or output. All guest frame
identities, controls, low-level age and SHA evidence stay private.

## What rotates

After six accepts, the initial bank addresses are enqueues **3,1,2**
then **6,4,5**. Validate the packet, stack copy, group snapshot, six
ordered MMIO writes and alternating W1C receipt per complete triple.
For g ≥ 2 refill only after the previous same-bank ACK, before the next
sync. The last incomplete group has no inferred receipt. Each residence
begins with both address words written and ends on the next Y program
or at the end bound. Split it on *every* overlapping W1, including
between syncs. Partial aliases invalidate complete provenance. Report
age from the last observed matching W1 transaction, not exposure age;
the next overlap is within observed W1 only, not a physical lifetime.
A bound residence can disappear by slot replacement without any RAM
overwrite, or be overwritten while the same address remains selected.

**C1.70 PASS; C1.62 PASS (decisive regression)** for paired replay.
Per sync, check the last channel-0 take aimed at the candidate Y.
Validate (turn−1) mod 8 after restarts, the selected row against the
programmed words, and the take against TP's pre-increment and next
counter. In the non-stream case the pinned `iip_model.c:ev_window`
rejects W8 below 0x80000000 or not 128-byte aligned. This test is a
necessary condition, not a sufficient geometry check.

| Build / lever | Sync | Wrote at last target | Retained old pair | No prior pair | Bank ACK | Unread W1 overwritten in residence |
|---|---:|---:|---:|---:|---:|---:|
| 170 / 20 | 81 | 71 | 3 | 7 | 27 | 29 |
| 170 / 22 | 78 | 66 | 6 | 6 | 26 | 29 |
| 162 / 20 | 81 | 76 | 1 | 4 | 27 | 29 |
| 162 / 22 | 80 | 79 | 0 | 1 | 26 | 27 |

The 28 last targets without a new write all had invalid W8 addresses.
Ten pairs still match a previous measured W1, including C1.62 sample
31 (FE55). The other 18 snapshots are all-zero **in both planes**
and all are non-IDR. No black-frame substitution or FE0 assignment.
The 292 successful target writes describe *that address*, not necessarily
the most recent W1 overall. A match of both plane hashes to the DI tap
(302/320) is not evidence that the underlying RAW was current.
The last column counts residence intervals, not pictures. Acknowledging
the bank is not a last-use or caller-release observation. Swapping the
first two enqueue packets or deleting/repeating a bank receipt fails.

## External method, not independent camera confirmation

[n510z, main, 328e9b3b](https://github.com/n510z/z50-qemu-emulator/commit/328e9b3b7a3f1d886d122ba3f71717b3dee3c202),
[reported S189 run](https://github.com/n510z/z50-qemu-emulator/blob/328e9b3b7a3f1d886d122ba3f71717b3dee3c202/workspace-2026-12-16/S189-STATUS-RU.md#L1-L14):
the author's virtual Z50 used cyclic input and reported 189/309/609
pictures. [z50_iip_render and z50_iip_check_input](https://github.com/n510z/z50-qemu-emulator/blob/328e9b3b7a3f1d886d122ba3f71717b3dee3c202/patches/models-2026-12-15/nikon-z50-iip-video.h#L649-L748)
and [z50_h264_input_index and z50_h264_nv12](https://github.com/n510z/z50-qemu-emulator/blob/328e9b3b7a3f1d886d122ba3f71717b3dee3c202/patches/models-2026-12-15/nikon-z50-h264.h#L414-L474)
motivate checking both plane pointers on **every** picture before
host encoding. Both model headers credit Arne Baeyens' qemu-expeed;
this is shared lineage, not independent silicon evidence. The Z6 II
663416a2 model already uses the same slot arithmetic, but only inside
its IDR path. No Z50 code, addresses, timing or geometry imported.
GPL-2.0-or-later model headers; [README](https://github.com/n510z/z50-qemu-emulator/blob/328e9b3b7a3f1d886d122ba3f71717b3dee3c202/README.md#L209-L224)
and file-specific terms, COPYING blob pinned in the external registry.

## Reproduce

Use the existing pinned offline ARM64 Linux environment and #78
journal build, mounted read-only. Reuse #73 at
2111a449673a88c9dc2a81cafe7adbe759b1de2c (including #62). In a
container with no network, working directory /opt/qemu-9.1.0/build,
mount this scripts directory at /tools, patches at /patch, #73
patches at /owner (all read-only), and an empty private /out. Run
`python3 /tools/relink_nikon_inputs.py`. Only three objects are rebuilt
beside the control. Re-link twice and compare SHA-256:
`f71d53cc78dea91e132f5a2928911177c25816ce8355f1ba5888bebcac48ba61`.
For a new #78 cold boot use this binary as QEMU, additionally mount
#73 scripts/run_w8_full_movie.py over the same /tools file (read-only)
and enable LAB_ROWS=1 LAB_ROW_PC=1 LAB_OWNER=1 LAB_INPUTS=1 alongside
#78 options. No new stops. Never reuse /out or the control's log.

```sh
# Original: capture=row guest, baseline=profile. Extended: capture=tap, baseline=row.
PYTHONPATH="$pr73/scripts" "$py" scripts/check_nikon_avc_inputs.py "$capture" \
  --master "$master" --baseline "$baseline" --developer "$board/qemu"
"$py" -m unittest discover -s tests -p test_nikon_avc_inputs.py
```

Review correction: changing just the Y of the last take for C1.70
sample 28 or C1.62 sample 31 used to hide a retained pair by falling
back to the earlier matching address. Match every take to its complete
row and paired RP/RS stores **before** indexing by Y. Both mutations
now fail; measured counts do not change.

Negative controls: swapped slot, late refill, altered terminal sync,
partial alias, equal-tick ambiguity, missing diagnostic, invented skip
read and different IDR owner. Next: identify the stock producer of the 28 invalid W8 words and
distinguish descriptor reuse from an unintended template value.

<!-- research-graph -->
```json
{
  "id": "exp.nikon-avc-inputs",
  "label": "Every AVC input bank, resident W1 generation and actual late IDR read",
  "anchor": "nikon-avc-inputs",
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
    "scripts/check_nikon_avc_inputs.py",
    "scripts/relink_nikon_inputs.py",
    "scripts/check_nikon_late_rec.py",
    "scripts/check_nikon_lineage.py",
    "scripts/check_nikon_fidelity.py"
  ],
  "conditions": "Cold FHD30 Off 10-bit request, lever 20 or 22, HPD 22, REC 35/38. Original and extended boots, separate by build and timing. Validate all row words before indexing by Y.",
  "limits": "Bank W1C is not an owner return. DI is a host observation, not PX, physical AVC, or RAW lineage.",
  "nodes": [
    {
      "id": "claim.nikon-input-positions",
      "label": "Three entries in each bank rotate as 3,1,2 then 6,4,5. The stock model loads the selected pair only at IDR.",
      "hypothesis": "supported",
      "evidence": [
        "static",
        "emulated"
      ]
    },
    {
      "id": "claim.nikon-input-fresh",
      "label": "The hypothetical per-sync input always has an observed prior W1 writer.",
      "hypothesis": "refuted",
      "evidence": [
        "emulated"
      ]
    },
    {
      "id": "question.nikon-input-holes",
      "label": "What prevents a fresh W1 for each empty or old position, before the next programming or overwrite?",
      "hypothesis": "open",
      "evidence": [
        "unverified"
      ]
    }
  ],
  "edges": [
    [
      "exp.nikon-avc-inputs",
      "depends_on",
      "exp.nikon-lineage"
    ],
    [
      "claim.nikon-input-positions",
      "depends_on",
      "claim.nikon-lineage-decoded"
    ],
    [
      "claim.nikon-input-fresh",
      "depends_on",
      "claim.nikon-input-positions"
    ],
    [
      "question.nikon-input-holes",
      "depends_on",
      "claim.nikon-input-fresh"
    ]
  ]
}
```
