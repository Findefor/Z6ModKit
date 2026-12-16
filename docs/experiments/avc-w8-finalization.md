# Where does IDR 49 stop?

16 December 2026 · [Reduced observations](avc-w8-finalization.json) ·
[Changing source](avc-w8-pixel-audit.md) · [Input bytes](avc-w8-input-bytes.md)

<a id="final-question"></a>
## Question and prediction

In the late-clock files in #40/#41, AVC read five input pairs, but
only four IDRs survived. Is number 49 missing from codec output,
unpublished, rejected by the writer or merely hidden by the edit?
A missing codec result cannot be decoded at its callback. A writer
rejection requires an output bundle. An edit cannot remove a coded
sample from the unedited tables. A minimum tail size instead predicts
that the **same encoded IDR** can survive when enough later results
arrive. Move only the second record key; check **results**, not elapsed
time or input submissions.

<a id="final-method"></a>
## Inputs and method

Base `954a57fa59c42e544354963b74d522eb1c5b178f`. Same [original
EG masters and full-system fixture](avc-w8-full-movie.md#full-fixture),
[hash provenance](mipu-avc-frame-identity.md#inputs-and-method) and
[patched model](avc-w8-input-bytes.md#input-method) as before; no new
model changes. Pinned [qemu-expeed main, 663416a2](https://github.com/abaeyens/qemu-expeed/tree/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu)
`expeed6_h264_encode_frame` and `z6ii_keys_schedule`, serialized TCG,
icount shift 3. Fresh cold machines with the synthetic factory banks,
25p live input, scene bars, **+38 ms on the first codec tick only**,
XQD/FAT32 and stock movie admission. Model switches `v@20,r@25`,
then `r@28`, `r@28.04` or `r@28.12`. No saved-profile override.
The upstream power-on call remains. No later guest call, state change
by the observer, injected callback or manually supplied lower OPEN.

The [probe](../../scripts/run_w8_finalization.py) replaces the earlier
GDB observations, not the code being observed. Thumb runtime PCs and
RAM below (C1.70 / C1.62); image load base `10020000`. A code file
offset is PC minus that base. No physical addresses inferred.

| Observation | C1.70 | C1.62 |
| --- | --- | --- |
| Codec callback / staging copy | `104A4C44 / 104A493E` | `104A3D74 / 104A3A6E` |
| Normal staged count versus configured 12 | `104A4954` | `104A3A84` |
| Staging base / count word | `C1D4A928 / C1D4D718` | `C1D47EA8 / C1D4AC98` |
| STOP probe / inner tail call | `1045B990 / 104A50A0` | `1045AABC / 104A41D0` |
| Tail compare / format call / return | `104A513C / 104A5158 / 104A518A` | `104A426C / 104A4288 / 104A42BA` |
| Output receiver / enqueue return | `10488ADA / 10488B4C` | `10487C0A / 10487C7C` |
| Writer enqueue / FS sample request | `104A88A8 / 104A7F30` | `104A79D8 / 104A7060` |
| Container sample call | `104E1E18` | `104DE528` |

1. At each type-4 callback, read the reported NALs from guest RAM
   before conversion. Parse the type byte, not the whole padded word.
   Reconstruct all IDRs and P skips with the [native reader](../../scripts/w8_recorded_mov.py)
   and compare each decoded frame to FFmpeg on the callback stream.
   Match Y and interleaved C hashes to actual model reads on IDRs.
2. Check those same type/size/address tuples at each staging copy,
   destination and count. Distinguish the normal full-group path from
   the final compare reached after signals 7 and 8. Record the count
   at return, lifecycle notice `420C0001` and close. A later zero or a
   wake alone is not evidence that the pending tail was published.
3. For each `420C0003`, check the spans and both successful enqueues,
   the FS request and exact per-sample records at the container.
   Compare the extracted file to the guest FAT chains. Match **every**
   video sample byte-for-byte to the callback AU after removing SPS/PPS
   and replacing the Annex B start codes with lengths. The reader
   bounds the tables, accounts for all of `mdat` and checks FFmpeg with
   and without edits. The host callback dump is not a second guest file.

<a id="final-result"></a>
## Results

**Static, emulated.** At the ordinary comparison the threshold is
12. The separate shutdown path loads the **staged codec output**
count `n`. Unsigned `n < 3` branches straight to return, without a
format call or count reset. Otherwise `UDIV`, a shifted add and a
store replace it by `3 × floor(n/3)` before formatting, publication
and reset. This is not the earlier [input ring test](avc-stop-pending.md#stop-group)
or a rejection at the [writer](avc-stop-pending.md#avc-output-lane0).

**C1.70 PASS.** All three captures independently decode the five
type-4 IDRs as marks **11, 23, 35, 47, 59**, including the fifth
one at 28,352 virtual ms. The two shorter files equal #41's `good`
file byte-for-byte; the measured read time differs from #40's `late_plain` 28,313
ms. These are new traces, not observations retroactively inserted
into the old run. Within each build the first 49 Annex B AUs match
across STOP schedules.

| Guest / STOP key | Staged when STOP observed | Final staged total | Tail → publication / count at return | Coded / presented |
| --- | ---: | ---: | --- | ---: |
| C1.70 / 28.00 | 40 | 50 | 2 → none / 2 | 48 / 47 |
| C1.70 / 28.04 | 41 | 50 | 2 → none / 2 | 48 / 47 |
| C1.70 / 28.12 | 43 | 53 | 5 → 3 / 0 | 51 / 50 |
| C1.62 / 28.00 | 41 | 50 | 2 → none / 2 | 48 / 47 |
| C1.62 / 28.12 | 44 | 53 | 5 → 3 / 0 | 51 / 50 |

**Negative control.** One extra nominal period moves the STOP
probe by one staged result on C1.70 but does not add a single AU
or a coded sample. The entire callback stream and MOV remain
byte-identical. With two staged results, **49 (IDR) and 50 (skip)**
are absent from any output bundle. The count remains two through
join and its successful close (later close probes see zero). Neither the file writer nor the edit
discarded that fifth IDR.

**Positive control.** Moving the key 120 ms allows another bundle
after four full bundles of 12. It contains **49–51**, not all five
staged entries. Its enqueue succeeds before the lifecycle notice;
the writer enqueue follows the notice. The FS and container accept
the same three spans after sample conversion. The short run's
predicted sample 49 equals the actual bytes of sample 49 in the
longer file. Results 52 and 53 have no samples despite the count
being reset to zero. A reset does not prove a flush. Unlike the
[short-write controls](hardware-safety-recovery.md#safety-movie-result),
these results are missing before the first file request for them.

**C1.62 PASS** for the decisive short/extended pair. The
read-to-callback plane and within-build AU comparisons
pass, with the same tail decisions and sample counts as C1.70. None
of the five C1.62 IDRs per run yields a valid scene mark. This
replicates the shutdown result, **not** C1.70 image freshness.

**Limits.** The short and extended files still have 44 and 46
full skips. The edit omits sample 1, composition runs cover only
16/48 or 17/51, and the final picture repeats an IDR. **FAIL** for
complete timing and one fresh picture per input. The tail mechanism
is supported in these schedules; physical STOP timing, hardware
recording, RAW ownership and a STANDARD/N-Log pair remain unverified.
Next: determine which event fixes the number of codec results after
the upper STOP, rather than assuming a fixed grace period.

<a id="final-replay"></a>
## Reproduce

Public checks with assertions enabled:

```sh
"$py" scripts/check_w8_finalization.py
"$py" -m unittest discover -s tests -p test_w8_finalization.py
```

Private replay: use the [#41 model build](avc-w8-input-bytes.md#input-replay)
and [#39 isolation](avc-w8-full-movie.md#full-fixture): Linux arm64,
Python 3.12, QEMU 9.1.0, gdb-multiarch. Set `QEMU` to that executable.
Run each capture in a separate networkless container with only its
stock master and upstream scripts read-only, no devices, and a
writable private output parent. Use fresh output names. Do not mix
logs between runs.

```sh
capture() {
  export LAB_BARS=1 LAB_BYTES=1 LAB_LATE_CLOCK=1
  python3 -u scripts/run_w8_finalization.py "$1" "$2" "$vendor" "$out/$3" \
    --stop-ms "$4" >"$out/$3.log" 2>&1
}
capture C1.70 "$master170" short170 0
capture C1.70 "$master170" one170 40
capture C1.70 "$master170" extend170 120
capture C1.62 "$master162" short162 0
capture C1.62 "$master162" extend162 120
# Host: Python 3.9.6, FFmpeg 6.0, ffprobe 4.4
"$py" scripts/check_w8_finalization.py --root "$out" --json
```

[Checker](../../scripts/check_w8_finalization.py). `prefix49` hashes
the first 49 concatenated callback AUs. `sample49` is the predicted
length-prefixed AUD/VCL hash, `mov49` the independently read MOV
sample or null. `read49` is [virtual ms, Y SHA-256, interleaved C
SHA-256]. The public data check tests reduced predicates; only private
replay checks the bytes and event order. It also checks both key edges
against the guest log, not just runner metadata. A swapped STOP log or
an identical full stream under the extended schedule fails the audit.
Omit `--json` on replay to require equality with the entire public record.

<details>
<summary>Evidence graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.avc-w8-finalization",
  "label":"Follow actual codec results through the native STOP tail and compare guest MOV samples",
  "anchor":"final-question",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/run_w8_finalization.py","scripts/check_w8_finalization.py","scripts/run_w8_full_movie.py","scripts/check_w8_full_movie.py","scripts/check_w8_pixel_audit.py","scripts/w8_recorded_mov.py","scripts/verify_movie_file.py"],
  "conditions":"Full guest, synthetic 25p scene and startup, single first-tick delay, changing only the STOP key time within each build.",
  "limits":"Only the observed shutdown schedules. Not a complete timeline, source lease, hardware codec or physical STOP timing.",
  "nodes":[
    {"id":"object.avc-w8-tail-compare","label":"Final comparison of staged codec output count against three","anchor":"final-method","space":"runtime-code","addresses":{"C1.70":"0x104A513C","C1.62":"0x104A426C"}},
    {"id":"object.avc-w8-tail-count","label":"Staged type-4 output count, not the input ring depth","anchor":"final-method","space":"runtime-ram","addresses":{"C1.70":"0xC1D4D718","C1.62":"0xC1D4AC98"}},
    {"id":"claim.avc-w8-tail-gate","label":"A two-result tail returns unpublished; a longer tail publishes only its whole triples before the lifecycle notice.","anchor":"final-result","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-tail-idr","label":"IDR 49 is already present in the short guest codec output; a later STOP preserves the same AUD and VCL in the closed MOV.","anchor":"final-result","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-tail-period","label":"Moving the STOP key one nominal frame later necessarily adds a coded sample.","anchor":"final-result","builds":["C1.70"],"evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.avc-w8-tail-schedule","label":"Which event determines how many more codec results arrive between the upper STOP and the tail comparison?","anchor":"final-result","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.avc-w8-finalization","depends_on","exp.avc-w8-full-movie"],
    ["exp.avc-w8-finalization","depends_on","exp.avc-w8-input-bytes"],
    ["claim.avc-w8-tail-gate","depends_on","object.avc-w8-tail-compare"],
    ["claim.avc-w8-tail-gate","depends_on","object.avc-w8-tail-count"],
    ["claim.avc-w8-tail-idr","depends_on","claim.avc-w8-tail-gate"],
    ["claim.avc-w8-tail-idr","limited_by","condition.avc-w8-full-guest"],
    ["claim.avc-w8-tail-period","depends_on","claim.avc-w8-tail-gate"],
    ["question.avc-w8-tail-schedule","depends_on","claim.avc-w8-tail-idr"],
    ["question.avc-w8-tail-schedule","depends_on","question.avc-w8-row-selection"]
  ]
}
```

</details>
