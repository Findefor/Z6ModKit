<a id="nikon-live-verifier-gates"></a>
# Live recording verifier: process witness and absolute virtual time

## Question and controls

Does the [live recording proof](nikon-live-recording.md) reject an
unsuccessful emulator exit and a coherent displacement of the frame times
independently of the decoded pictures?

- **Host:** the previous checker accepted QMP `internal-error` and
  `shutdown` when `quit_resets=[]`, even with both exit codes recorded as
  zero. It also accepted a missing process witness. New live captures require
  QMP `paused` with `running=false` before quit, an acknowledged quit without
  a reset, and status **0 from each of the actual defaults and record QEMU
  processes**, in that order. A genuine failure is **FAIL**; historical
  captures with no failure but without complete witness are **BLOCKED**.
  The verifier emits the guest report and a nonzero status for both. The
  driver publishes the observed status and exit before reporting a host
  failure when it can finish extracting the guest output.
- **Guest virtual time:** the old queue and coverage checks passed when the
  RAW, stage, sync, take and companion trace times of the C1.70 360-picture
  and C1.62 300-picture captures were all shifted by **+100,000,000 ns**
  without moving the external control anchors. Source generations, hashes,
  ages, order and sample count were unchanged; measured first-sync delay
  moved by 100 ms. Now the complete `TP` sequence must be chronological
  across the independent control records: REC edges rounded to milliseconds,
  modeled HPD and QEMU pauses truncated to milliseconds. The AVC timer
  observer records the programmed first and terminal deadlines separately
  from the callback. Intermediate deadlines use the live TG totals and the
  pinned model's `EXPEED_H264=fe` period calculation, not measured sync gaps.
  The coherent shift fails the absolute clock check even if the recorded
  deadlines are shifted too. Moving just the first sync by **1 ns** fails
  its original timer deadline on both builds. A synthetic regression
  also shifts valid timers and frame timestamps together across a REC edge.
  This is not an absolute clock oracle. A coherent 1 ms translation
  of TP and timer deadlines can stay within the control brackets;
  the standalone clock gate accepted it on both active 300-frame traces.
  Full traffic validation also checks TP against PX and VF witnesses.

## Inputs and result

Static review and offline replay of the archived synthetic boots, **no new
QEMU run**. Baseline checker at `9f3c05b`; pinned qemu-expeed
`663416a2`, archived 8-bit and [10-bit](nikon-depthwriter.md) diagnostic
ELFs and the same original masters as those cards. ARM/Thumb master load
base `0x10020000`. No new firmware offsets. C1.70 master SHA-256
`bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4`;
C1.62 master SHA-256
`cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b`.
Per-build identity and payload lineage are checked as in the original cards.

| Build | Guest | Host PASS | Host BLOCKED (missing evidence) |
| --- | --- | --- | --- |
| C1.70 | 7 recordings in 6 boots | 8-bit 360 | 8-bit 60, 300, 60+30; 10-bit 60, 300 |
| C1.62 | 6 recordings in 5 boots | 8-bit 300; 10-bit 300 | 8-bit 60, 60+30; 10-bit 60 |

The time gate also accepts the four historical long captures with recorded
QMP quit reset (host **FAIL**) and the cold C1.70 short repeat
(host **BLOCKED**). The reset-free C1.70 first barrier repeats are not
process-exit proofs. All recorded syncs, including terminal callbacks,
meet the independently derived deadline exactly in the archived traces.

```sh
"$py" -m unittest discover -s tests -p test_nikon_live.py
# For each private capture, run the matching checker: live, restart, or depthwriter.
"$py" scripts/check_nikon_live.py "$capture" --model "$model" --iip "$iip"
```

Local analyzer environment: macOS arm64, Python 3.9.6, pinned repository
packages, Apple clang 21.0.0, and FFmpeg 6.0. Commands above only
read the original capture and compile the independent render replay into
a temporary directory. Capture controls, archive layout and dependencies are
in the [live recording card](nikon-live-recording.md#private-reproduction).
The fixture report has `host` and `timing` separately from media results;
a measured host failure or a missing exit witness is not a picture failure.

## Evidence and limits

**Static:** the old process and clock predicates are refuted by the negative
controls. **Emulated:** the archived runs support the tightened guest clock
check; complete process evidence only for the three listed boots. All times
are from a single pinned virtual model, not an external oscillator,
source-scene A/V synchronization or resistance to arbitrary log forgery.
No camera, hardware encoding, native internal N-Log or physical timing
claim. Apply independent host and timing checks to future native-path
observations before using their media as evidence.

<details>
<summary>Evidence graph · Live verifier process and clock gates</summary>

<!-- research-graph -->
```json
{
  "id": "exp.nikon-live-verifier-gates",
  "label": "Live verifier process and absolute clock gates",
  "anchor": "nikon-live-verifier-gates",
  "runs": {"C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"}, "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"}},
  "scripts": ["scripts/check_nikon_live.py", "scripts/check_nikon_restart.py", "scripts/check_nikon_depthwriter.py", "scripts/run_nikon_ddc.py", "scripts/run_nikon_live.py"],
  "conditions": "Archived C1.70 and C1.62 synthetic live captures. Valid originals and mutated copies; compare the old verifier with independent post-run and virtual timer checks.",
  "limits": "Clock is model virtual time. PASS refers to verification and negative controls; not every archived host has a process witness. No new boots or physical claims.",
  "nodes": [
    {"id": "claim.nikon-live-verifier-host", "label": "The absence of a quit reset alone establishes a clean paused barrier and successful exits from both QEMU processes.", "evidence": ["static"], "hypothesis": "refuted"},
    {"id": "claim.nikon-live-verifier-clock", "label": "The tested 100 ms common clock displacement preserving frame ages and ordering is rejected against independent control anchors.", "evidence": ["static", "emulated"], "hypothesis": "supported"}
  ],
  "edges": [
    ["claim.nikon-live-verifier-clock", "depends_on", "claim.nikon-preroll-transition"]
  ]
}
```
</details>
