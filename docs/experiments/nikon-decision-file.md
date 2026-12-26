<a id="nikon-decision-file"></a>
# Nikon decision file

## Question and prediction

Was the second IDR in [H1](nikon-stream-boundary.md#stream-off)
only a drain after STOP? With the same stop observer and Off profile,
move only the manual second key from 40 to 40.300 s. The old loads
at 40.263084 / 40.228836 s (C1.70 / C1.62) predict two fresh loads
before STOP if STOP is unnecessary to produce the second picture.
Require two complete sets of 15, one closed file and both sources
presented. This does not predict N-Log admission.

## Method

Offline guest, cold boots, FHD 1920×1080 at 30000/1001. Model
pin 663416a2eebf9ea67c6e4fd3bfe5e05606525975, synthetic sensor
and modeled FE/MIPU/IIP/AVC, stock decisions and writer, virtual FAT.
Use the [producer setup](nikon-producer.md), [stream observer and
input controls](nikon-stream-boundary.md#reproduction-and-controls)
with the original ELF, `LAB_STREAM=stop`, `late off two_gops`,
`run_nikon_decision.py`, 48 s. C1.70 first, C1.62 verification.
For the N-Log regressions use the archived individual captures.
The checker reads no earlier report, and binds the log, fixture,
master, events, probes, scene, register dumps, inputs and MOV in
one boot. The master is loaded at 0x10020000; file offsets are
runtime addresses minus that base. Per-build observer PCs are
checked against the stock probe tables, not shifted by a common delta.

```sh
python3 scripts/check_nikon_decision_file.py "$H" --off --model "$model"
python3 scripts/check_nikon_decision_file.py "$guest" --model "$model"
python3 -m unittest discover -s tests -p test_nikon_decision_file.py
```

For each published IDR, require one full FE ordinal and develop
record, not the low eight bits. An unresolved marker blocks attribution.
Verify the register fingerprint including tables, gains, matrices
and tone, then replay FE and both W8 planes. Match both rings, IIP
row history, W1, actual AVC reads and the corresponding owner packet.
Require START < RAW ≤ W1 < load < STOP. Apply the same gate to Off.
The producer model stores W8 at the job timestamp; that is not a
physical DMA completion measurement.

Read both FAT copies, compare file bytes and check sample intervals,
sync, timing, IDs, VCL and both planes against the actual reads.
Require exact equality of movie, video and PCM duration; do not
trim or pad a mismatch. Compare native I_PCM/skip reconstruction
with FFmpeg before and after the edit, and decode the unedited
sequence again in NV12 against the AVC input hashes. Count shown
samples by their reference IDR, not by whether the IDR itself appears.

## Visibility controls

Synthetic parser fixture: two distinct I_PCM pictures with 14 P_SKIP
each, 30 samples, edit starts at tick 1001. With length 14014 ticks,
the first group contributes 14 shown samples and the second zero.
The coded-pair predicate passes, the visible-pair predicate fails.
Length 29029 gives 14/15 and both pass. Neither proves continuity.
This video-only fixture tests edit and source accounting, not cold
recording, PCM or sensor provenance. The separate strict clock and
decode tests pass. A marker of 1 cannot certify FE257. Mixing O with
W or G's log fails fixture identity even when O and W have identical
MOVs. Both old H1 inputs fail the new schedule check and their PX15
fails the original before-STOP source check.

<a id="n-log-regressions"></a>
## N-Log regressions

**Emulated.** C1.62 O, W and the [cadence capture 162R](nikon-decision-graph.md#decision-active)
separately: host PASS, both QEMU
exits 0, closure PASS. The same MOV `dc6b3cdc4b3e…` contains 15
samples, 24,024 PCM frames and one verified source. FE155 at
37.018221376 s, W1 at 37.044426848, PX0 at 37.051658872, STOP
37.692604248. The source is 33.437496 ms old, W1 7.232024 ms;
latest FE156. PX0 itself is hidden but its 14 skips show FE155.
The model emits 329 NALs, not 329 published samples. The second
group is missing from the file. G and T each exit 0 with no
closed MOV at 48 s: host PASS, closure BLOCKED. Two coded sources,
two visible sources and continuity **FAIL** for all five. Do not
join their evidence.

<a id="off-control"></a>
## Off control

**Emulated · C1.70 PASS.** Host PASS, QEMU defaults/record exits
0/0. START 39.331803576, STOP 40.301540136, close 40.982724184 s.
MOV `f903b08317ba…`: 30 coded, 29 presented, 48048 PCM frames.
Two IDRs, 28 skips. Both coded and visible pairs PASS; continuity
FAIL. The second raw and load precede STOP; the tail still drains
after STOP (sample 30 at 40.730211440 s).

| FE / develop | RAW and W8 (s) | W1 (s) | Load (s) | Latest FE | RAW / W1 age (ms) | Shown |
|---|---:|---:|---:|---:|---:|---:|
| 228 / 231 | 39.429022424 | 39.456101280 | 39.762585888 | 237 | 333.563464 / 306.484608 | 14 |
| 251 / 254 | 40.196467144 | 40.223546000 | 40.263083664 | 252 | 66.616520 / 39.537664 | 15 |

Both loads have 75,090 IIP reads, profile Off, gain 4102 and modeled
exposure 16.765. Differences Y/Cb/Cr: 218564/54284/54284. In the
interior marker window [220,1780) × [410,620), 198240/49560/49560;
the rest lie within the guard band [200,1800) × [380,650) (halve
coordinates for chroma). Zero changes outside. This is a marked
scene, not evidence of changing unmarked content or a physical
camera result.

**Emulated · C1.62 PASS.** Host PASS, QEMU defaults/record exits
0/0. START 39.331036400, STOP 40.301768456, close 40.937350352 s.
MOV `5f77ff54cbaa…`: 30 coded, 29 presented, 48048 PCM frames.
Two IDRs, 28 skips. Coded and visible pairs PASS, continuity FAIL.
Sample 30 arrives at 40.695964064 s, after STOP.

| FE / develop | RAW and W8 (s) | W1 (s) | Load (s) | Latest FE | RAW / W1 age (ms) | Shown |
|---|---:|---:|---:|---:|---:|---:|
| 228 / 231 | 39.428936368 | 39.456101280 | 39.728325456 | 236 | 299.389088 / 272.224176 | 14 |
| 251 / 254 | 40.196381088 | 40.223546000 | 40.228836288 | 251 | 32.455200 / 5.290288 | 15 |

Both loads have 75,090 IIP reads, profile Off, gain 4102 and modeled
exposure 1. Differences Y/Cb/Cr: 221791/54849/54627, same interior
counts as C1.70 and zero outside the guard band. The two builds
independently refute a mandatory post-STOP drain for the second
load; neither establishes N-Log recording.

Additional negatives: a pre-STOP W1 with load at STOP is rejected
for both profiles. A missing second input in a 14/15 timeline
leaves one verified visible source. Substituting the C1.70 log
or the old C1.62 H1 log into the new C1.62 capture fails run or
fixture identity. The pinned cadence observer is restricted to
C1.62 single_162. Its load hashes, RAW, both W8 stores, decoded
output and file match O. These are repeated measurements, not
additional sources within that movie.

Next: test whether the
N-Log withdrawal path can supply a second published group under
the same strict timing and visibility gate.

<details>
<summary>Research graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-decision-file",
  "label":"Before-STOP input, coded groups and visible sources",
  "anchor":"nikon-decision-file",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "conditions":"Manual Off 39/40.300 on both builds; C1.62 O/W/G/T regression. Synthetic edit controls.",
  "limits":"Bounded file audit. No continuity or hardware claim.",
  "scripts":["scripts/check_nikon_decision_file.py","scripts/run_nikon_decision.py","scripts/check_nikon_stream.py","scripts/check_nikon_stream_stop.py","scripts/check_nikon_fidelity.py","scripts/w8_recorded_mov.py"],
  "nodes":[
    {"id":"claim.nikon-decision-off-file","label":"Off: two before-STOP sources, 14 and 15 presentations in a closed MOV.","anchor":"off-control","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-decision-log-file","builds":["C1.62"],"label":"In O/W/G/T or 162R two N-Log sources reach presentation in one closed MOV.","anchor":"n-log-regressions","hypothesis":"refuted","evidence":["emulated"]}
  ],
  "edges":[
    ["claim.nikon-decision-off-file","depends_on","claim.nikon-stream-off"],
    ["claim.nikon-decision-log-file","depends_on","claim.nikon-stream-file"],
    ["claim.nikon-decision-log-file","depends_on","claim.nikon-decision-record"]
  ]
}
```
</details>
