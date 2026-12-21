<a id="nikon-frame-avc"></a>
# Every picture from the selected input: a diagnostic MOV, not a camera encoder

**C1.70 PASS; C1.62 decisive regression PASS** for the diagnostic.
The prediction that eliminating modeled P_SKIP restores a fresh,
ordered W1 on every frame is **refuted**. Hardware NO-GO.

## Pairing and timing

Use the [six-position ledger](nikon-avc-inputs.md) on the same cold
guest, after matching its native stream and clocks to its #78 control.
No frame, hash, ACK or clock from the baseline is used to supply an
input. The stock path still emits I_PCM / P_SKIP. The sidecar reads
the scheduled position in model RAM at each picture sync, including
the four non-head positions never loaded by the IDR-only model. Like the
[Z50 method](nikon-avc-inputs.md#nikon-avc-inputs), keep bank order;
unlike the Z50 host path, do not gate the guest on input validity,
substitute an epoch or write a host bitstream into the guest.

Use the project's [lossless AVC diagnostic](nikon-codec.md#nikon-codec-host)
on each measured FHD NV12 payload (1920×1080 at 1920-byte Y/C strides,
no crop). Keep zero pairs as measured; never fill a hole from the
newest W1. Verify the SPS, MOV sample entry, SAR/DAR, all packet
PTS/DTS/durations and decoded planar samples. Independently decode
both files as NV12, suppressing the stock edit list and frame-rate
conversion. Count a pixel match only after both full frames have been
verified against the corresponding source. All 24 IDRs match; none
of the other 294 common coded samples match.

Compare the common coded prefix at 1001/30000 s per picture, retaining
the guest's edit-hidden first picture. Stock MOVs have 81/78 coded,
80/77 presented pictures for lever 20/22. The video-only host MOV has
no edit and includes **all** sync inputs: the last two C1.62 lever 22
pictures are verified but outside the 78-sample stock comparison.
320/320 host and 318/318 stock decoded pictures match their respective
sources, not each other. Strict original PCM duration remains **FAIL**
by −8/5 or −24/5 stereo frames respectively; a video counterfactual
does not repair that failure.

## Results by guest

Counts below are per common coded prefix. Current means a matching
developer ordinal at the latest observed W1 completion at that sync,
not the newest RAW, a valid marker or a physical exposure. Age is
from the actual W1 write to this sync, **including** reference reuse.
No age is assigned to an unbound zero input. Reversals compare adjacent
bound developer ordinals only. A gap across an unknown does not count
as a forward jump, a dropped source frame or a reversal.

| Build / lever | distinct stock → host | adjacent repeats stock → host | current stock → host | host unbound | host reversals | max age ms stock → host |
|---|---:|---:|---:|---:|---:|---:|
| 170 / 20 | 6 → 75 | 75 → 0 | 6 → 25 | 7 | 24 | 472.577 → 3775.881 |
| 170 / 22 | 6 → 73 | 72 → 0 | 8 → 25 | 6 | 26 | 472.089 → 2440.919 |
| 162 / 20 | 6 → 78 | 75 → 0 | 5 → 26 | 4 | 23 | 3475.671 → 3008.543 |
| 162 / 22 | 6 → 78 | 72 → 0 | 4 → 19 | 1 | 24 | 741.585 → 374.515 |

The 72/67/76/77 distinct latest-ready developers at the sampled syncs
are the comparison denominator, not all sensor frames. Stock reference
selection omits 66/61/71/72 of them; the host order omits 2/2/2/4.
Even the 78 distinct C1.62 simultaneous pictures include one all-zero
pair without an observed W1. Removing adjacent repeats is not proof
of restored freshness.

| Build / lever | differing Y samples | differing Cb | differing Cr |
|---|---:|---:|---:|
| 170 / 20 | 81,262,530 | 22,838,748 | 23,343,565 |
| 170 / 22 | 75,452,237 | 21,734,827 | 22,085,222 |
| 162 / 20 | 90,622,611 | 23,502,429 | 23,356,305 |
| 162 / 22 | 59,645,078 | 15,642,955 | 15,591,148 |

## Private replay

Use the #83 relinked captures and paired original controls, same masters
and developer checkout. Never write into a guest directory. Use an
absent destination, or add `--verify-existing` to recheck the complete
existing output instead of encoding.

```sh
PYTHONPATH="$pr73/scripts" "$py" scripts/check_nikon_frame_avc.py "$tap" \
  --baseline "$original" --master "$master" --developer "$board/qemu" \
  --destination "$private/diagnostic.mov"
"$py" -m unittest discover -s tests -p test_nikon_frame_avc.py
```

Counterexamples: foreign guest hashes, wrong edit/clock, altered
diagnostic input, wrong IDR source, truncated NV12 and isolated last
Y/Cb/Cr samples. Next: separate rotation-induced order changes from
invalid-target retention before assessing any alternative sampling
schedule. No claim about physical AVC fidelity, throughput or bit depth.

<!-- research-graph -->
```json
{
  "id": "exp.nikon-frame-avc",
  "label": "Matched stock and every-sync diagnostic AVC in four late sessions",
  "anchor": "nikon-frame-avc",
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
    "scripts/check_nikon_frame_avc.py",
    "scripts/check_nikon_avc_inputs.py",
    "scripts/check_nikon_lineage.py",
    "scripts/nikon_codec.py"
  ],
  "conditions": "Single guest at a time; diagnostic NV12 snapshot, host lossless AVC, same time base and independent decoded frame checks.",
  "limits": "Host diagnostic only. Original edit, unbound zero snapshots, PCM failure and unpublished tail kept distinct.",
  "nodes": [
    {
      "id": "claim.nikon-frame-avc-pixels",
      "label": "All 320 diagnostic sync pictures and 318 original coded pictures decode to their respective sources; only 24 common pictures coincide.",
      "hypothesis": "supported",
      "evidence": [
        "emulated"
      ]
    },
    {
      "id": "claim.nikon-frame-avc-order",
      "label": "Sampling every rotating input instead of repeating IDR restores ordered, fresh W1 on all pictures.",
      "hypothesis": "refuted",
      "evidence": [
        "emulated"
      ]
    }
  ],
  "edges": [
    [
      "exp.nikon-frame-avc",
      "depends_on",
      "exp.nikon-avc-inputs"
    ],
    [
      "exp.nikon-frame-avc",
      "depends_on",
      "exp.nikon-codec"
    ],
    [
      "claim.nikon-frame-avc-pixels",
      "depends_on",
      "claim.nikon-input-positions"
    ],
    [
      "claim.nikon-frame-avc-order",
      "depends_on",
      "claim.nikon-frame-avc-pixels"
    ]
  ]
}
```
