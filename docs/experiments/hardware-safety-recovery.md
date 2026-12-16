# Hardware safety: what survives a short movie write?

15 December 2026 · Z6 II · [Decision and readiness](../safety/STATUS.md) ·
[Per-build observations](movie-short-write.json).
C1.70 **PASS**, then C1.62 **PASS** for the same discriminating
controls. All four failed recordings per build **fail** complete-file
acceptance. This is a storage-boundary experiment, not a camera restore.

<a id="safety-short-write"></a>
## Question and predicted outcomes

Does a reported write failure identify how much usable data survived?
Does a clean decoder exit establish a complete take? The earlier
[backend](avc-stop-pending.md#movie-file-backend) already showed a zero
STOP with corrupted bytes when SWITCH was absent, and a first-write
error with *zero* transferred bytes. Those controls do not distinguish a
partial last sample, a completely missing sample and intact media without
a header. We left that experiment unchanged.

* Predict a clean 15-sample control. Stop the first transfer exactly
  one byte short versus exactly one **sample** short. If framing alone
  explains decoder failure, removing a complete last unit can end
  cleanly despite unchanged declared count. Verify actual byte coverage,
  packets and pictures separately.
* Hold all media bytes fixed. Shorten the 8-byte media-size rewrite to
  four bytes, or allow the rewrite but transfer zero header bytes. If
  file validity is independent of sample survival, these failures can
  leave all 15 compressed samples but no playable MOV. Check whether an
  output digest uniquely identifies the failed stage.

## Inputs and method

Base `d06810afca58b1f14c03aed3bcee7c9d8f8a2291`; runner and reference
pinned by the commit containing this card. [Stock input provenance and
package hashes](mipu-avc-frame-identity.md#inputs-and-method).
The offline ARM Thumb guest uses Unicorn with EG runtime base
`0x10020000`. Executed masters are verified independently before use:

| Build | EG master | SHA-256 |
| --- | --- | --- |
| C1.70 | `eg1850_mas_01700` | `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` |
| C1.62 | `eg1850_mas_0162a` | `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` |

[Runner](../../scripts/check_movie_short_write.py), [public controls](../../tests/test_movie_short_write.py).
macOS arm64, Python 3.9.6, NumPy 2.0.2, Capstone distribution 5.0.9,
Unicorn 2.1.4, FFmpeg 6.0 and ffprobe 4.4. Use the
[existing local inputs](../../README.md#replay-the-movie-path):

```sh
"$py" scripts/check_movie_short_write.py C1.70 "$master170" --check-trace
"$py" scripts/check_movie_short_write.py C1.62 "$master162" --check-trace
"$py" -m unittest discover -s tests -p test_movie_short_write.py
```

Use `--trace` instead of `--check-trace` to print one build's observations.
The separate [firmware-free policy](../safety/FAILURE_SCENARIOS.md)
is not part of this guest execution. Its tests require neither master.

Each run starts a fresh [original writer fixture](../../scripts/check_movie_file.py)
(`execute`, `main`): OPEN, one delayed STOP, 15 synthetic Annex B units
from `check_avc_output.vectors`, 64 MiB limit, 128 KiB extent alignment,
scheduled tasks and interrupts, modeled memory and DMA. No firmware
changes. The first request writes a provisional zero-size `mdat` and
486,210 bytes of length-prefixed samples. Its size rewrite precedes the
new header extent. The [local backend](../../scripts/movie_file_backend.py)
joins extents and performs host flush/close, **not** a card or a mounted
Nikon filesystem.

`ShortWrite` temporarily replaces the backend module's OS binding only.
One numbered write at file position zero transfers the specified prefix
to a new private temporary file. The unchanged backend sees the actual
short count and reports −1. No guest status or instruction is patched.
The guest continues through finalization and STOP. Compare output to
independent sample hashes, strict [fixture parsing](../../scripts/verify_movie_file.py),
packet positions and lengths, and `ffmpeg -xerror` frame hashes.
No failed file is repaired or spliced to the control. Per-sample
identification assumes known data and offset, not a general recovery tool.

<a id="safety-movie-result"></a>
## Expected and observed

Before each cut: 15 accepted, writer error 0, same AVC input and
source record. After each fault: writer error 1, phase-10 result 1,
upper state idle and local close 0. For the control, writer and phase
are both 0. These are **not** four false-success STOPs. Each row matched
on C1.70 and C1.62. FS columns are drain / finalizer / final FS status;
write lengths and positions below are decimal bytes.

| Case and delivered / requested | FS | File size | Exact consecutive samples | Independent readback |
| --- | --- | ---: | ---: | --- |
| Control, all three writes full | 0 / 0 / 0 | 617,290 | 15 | 15 declared, 15 packets, 15 decoded with matching hashes |
| Last byte: 486,217 / 486,218 | 4 / 0 / 1 | 617,289 | 14 | 15 declared, 15 packets; last has 32,413 not 32,414 bytes; strict decode rejects |
| Last sample: 453,804 / 486,218 | 4 / 0 / 1 | 584,876 | 14 | 15 declared, 14 packets, **14 decoded, exit 0** |
| Size only: 4 / 8 | 0 / 5 / 4 | 486,218 | 15 | Media alone; no `moov`; demux and decode reject |
| No prefix: 0 / 131,072 | 0 / 5 / 4 | 486,218 | 15 | Identical media alone; same rejection |

In the first two faults the header equals the control's first 131,072
bytes, including the 15,015-tick duration at 30,000 Hz. Media size remains
zero in the box (extends to EOF); actual bytes end at different positions.
In the last two faults the original `mdat` type bytes were already present.
Writing the four size bytes is sufficient for the **media extent** to
match, although the operation still returns an error. Both outputs equal
the byte slice of the verified control starting at file offset 131,072,
SHA-256 `0d232f6f72e8a053424212ea23495aaa0db66d19c7a4e8504e749e165e552b52`.
Neither contains the MOV prefix. A changed sample before an intact tail
must stop the contiguous comparison at the change; the public swapped
sample control checks that it does.

| First writer-error store, runtime PC (master file offset) | C1.70 | C1.62 |
| --- | --- | --- |
| Drain failure | `0x104A7834` (`0x487834`) | `0x104A6964` (`0x486964`) |
| Final FS failure | `0x104A8BF2` (`0x488BF2`) | `0x104A7D22` (`0x487D22`) |

The observed 0→1 stores target the writer latch at state +0x18. An
independent static check at each PC confirms a Thumb store at that
offset. The address pairs differ; the recorded files and status sequences
do not. The traces also distinguish the actual write ordinals even when
the surviving extent and error store are identical.

<a id="safety-recovery-boundary"></a>
## Evidence and limits

* `static`, `emulated` — **supported**: these specific short transfers
  reach two distinct error stores with the above status and byte outcomes.
  A non-latched cut, different write sequence or byte mismatch would
  refute the corresponding trace.
* `emulated` with host file analysis — **refuted**: decoder success and
  declared count alone prove completeness; one packet per declared frame
  proves complete samples; a failed movie necessarily lost sampled bytes;
  the surviving bytes uniquely identify the failed write. Test full
  readback **and** the expected sequence against independent evidence.
* The media are synthetic equal-gray IDRs distinguished in compressed
  data. This does not measure exposures, hardware codec reads, failure
  likelihood, card atomicity, directory persistence, thermal limits,
  reentrancy, a second START, boot recovery or physical reversibility.
  Tool versions can change error diagnostics; investigate mismatches
  rather than silently accepting a new reference.
* The [separate synthetic policy](../safety/FAILURE_SCENARIOS.md) shows
  why local reinitialization cannot be equated to an independent reset.
  No synthetic schema, deadline or camera-free run is attributed to an
  EG build. The [Z6 II claim and other models](../safety/EXTERNAL_EVIDENCE.md)
  do not satisfy the [recovery criteria](../safety/RECOVERY.md).

## Next step

Can the same identified writer failure be distinguished from **loss
after an acknowledged write** using a separate durable-state observer?
Compare a fresh-open readback with a cached success reply in a bounded
host model. For the body, look for exact-build independent evidence
of domain coverage and recovery without a working experimental feature.
No attempt to induce a fault on hardware is warranted.

<details>
<summary>Evidence graph: stock guest and host-file boundary only</summary>

<!-- research-graph -->
```json
{
  "id": "exp.safety-short-write",
  "label": "Hardware safety: partial movie writes, complete sample survival and independent readback",
  "anchor": "safety-short-write",
  "runs": {
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}
  },
  "scripts": ["scripts/check_movie_short_write.py","scripts/check_movie_file.py","scripts/movie_file_backend.py","scripts/verify_movie_file.py","scripts/movie_mode2_upper.py","scripts/movie_mode2_work.py","scripts/movie_tail_inventory.py","scripts/check_avc_output.py","scripts/avc_output_source.py","scripts/check_movie_jpeg_consumer.py","scripts/movie_jpeg_consumer.py","scripts/check_movie_teardown.py","scripts/movie_mux_worker.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_card_format.py","scripts/trace_iip_completion.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py","scripts/trace_frame_identity.py"],
  "conditions": "Fresh stock movie fixture for each run. 15 supplied AVC units, local split extents, original OPEN and STOP, one shortened host write at position zero or none. Compare parser, packets and strict decode.",
  "limits": "Modeled storage and scheduler, synthetic AVC. No physical timing, media, durability, independent reset or hardware recovery. Separate policy-only controls have no EG build.",
  "nodes": [
    {"id":"object.safety-drain-latch","label":"Writer drain failure store PC","anchor":"safety-movie-result","space":"runtime-code","addresses":{"C1.70":"0x104A7834","C1.62":"0x104A6964"}},
    {"id":"object.safety-final-latch","label":"Writer final FS failure store PC","anchor":"safety-movie-result","space":"runtime-code","addresses":{"C1.70":"0x104A8BF2","C1.62":"0x104A7D22"}},
    {"id":"claim.safety-short-write","label":"The four cuts latch writer error and return phase 10 result 1 despite local close 0; drain and final FS failures use different store PCs.","anchor":"safety-movie-result","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.safety-decode-complete","label":"A clean strict decoder exit and a header declaring 15 pictures guarantee all 15. Removing the last whole sample instead decodes 14 without error.","anchor":"safety-movie-result","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.safety-movie-survivors","label":"A short size rewrite and a zero-byte prefix write leave the same full 15-sample media extent with no moov. The failed write is not identifiable from those bytes alone.","anchor":"safety-movie-result","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"condition.safety-file-only","label":"Known synthetic sample identity, host short counts and local extent join; no electrical interruption or physical camera recovery.","anchor":"safety-recovery-boundary"},
    {"id":"condition.safety-reset-limits","label":"Z6 II C1.70: documented menu update and a reported ordinary OFF/ON do not establish failed-boot recovery, rail coverage or restoration of specimen-specific data.","anchor":"safety-recovery-boundary","builds":["C1.70"]},
    {"id":"question.safety-recovery","label":"Can Z6 II C1.70 recover from a stated interruption independently of the failed component, including any affected per-unit state and retained peers?","anchor":"safety-recovery-boundary","builds":["C1.70"],"evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["exp.safety-short-write","depends_on","exp.movie-file-backend"],
    ["claim.safety-short-write","depends_on","claim.movie-file-saved"],
    ["claim.safety-short-write","limited_by","condition.movie-file-model"],
    ["claim.safety-decode-complete","limited_by","condition.safety-file-only"],
    ["claim.safety-movie-survivors","limited_by","condition.safety-file-only"],
    ["question.safety-recovery","limited_by","condition.safety-file-only"],
    ["question.safety-recovery","limited_by","condition.safety-reset-limits"],
    ["question.safety-recovery","depends_on","claim.avc-w8-port-late"],
    ["question.safety-recovery","depends_on","claim.avc-w8-disposal"]
  ]
}
```

</details>
