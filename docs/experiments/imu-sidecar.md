# Host IMU journal and Gyroflow export

## Question and prediction

Can one finalized movie segment be paired with its raw IMU observations and
exported offline with an auditable time origin? A synthetic journal with known
camera-clock and presentation timestamps predicts specific GCSV timestamps,
axes and scales. A different movie, missing anchors, a clock reset, a missing
sample interval or an incomplete close should prevent publication. Whether
either Z6 II build can produce those observations remains open.

## Z30 transfer evidence

<a id="z30-gyro-wrapper-delta"></a>
[v0.8.0 tree `8ca4ea6b314c337ae1ed24c791512021b0edadaf`](https://github.com/WonderLantern/wonder-lantern-z30/tree/8ca4ea6b314c337ae1ed24c791512021b0edadaf) and `0f57d67ea54718ebc8a221a9dfe16bcf427a72b9` have identical `modules/gyro_evr/gyro_evr.c` (Git blob `4ba4d54f2f0c593b135efdb76f434d7a9e28cf19`). Separate [commit `7073c6690a28f29e91104e9793a6b7cb525f541c`](https://github.com/WonderLantern/wonder-lantern-z30/commit/7073c6690a28f29e91104e9793a6b7cb525f541c) changes the generated startup wrapper in `src/z30_extensions/features/gyro/builtin.py`: it saves/restores `r3-r7` instead of `r4-r7` on success, failure and idle exits. This is a Z30 wrapper change, not a change to the sensor implementation, and supplies no Z6 II ABI, clock or IMU observation.

WonderLantern/wonder-lantern-z30 PR [#51][pr], branch `main` at
`01556324a6312ba5a2e4f0e72fbc862a40f52183`. This study reuses the method of
binding samples to a movie and comparing capture time to presentation time.
Its upstream implementation and the Z6 II host contract are independent.
The cited Z30 files are MIT-licensed. Nikon firmware and the project's
separately licensed third-party files are outside that grant. The
`telemetry-parser` pin is dual licensed MIT/Apache-2.0. [Z30 license][wl-license] ·
[Parser MIT][tp-mit] · [Parser Apache-2.0][tp-apache]

| Boundary | Observed method and transfer condition |
| --- | --- |
| Acquisition | `arm` identifies an I²C ICM-42605 and caches its stock configuration. `imu_setup` selects ±500 °/s at 200 Hz, 65.5 counts/(°/s). `log_tick` dates gyro FIFO packets using its FIFO-count observation and the nominal sample period. Its phase correction, re-anchor and monotonic clamping are estimates. `acc_update` takes the stock acceleration from task state once per polling tick, then `log_sample` repeats that vector across the tick's gyro rows. This establishes neither independent 200 Hz acceleration nor per-packet sensor timestamps. Measure the separate sample timing and scales on the intended source. [Arm][wl-arm] · [Setup][wl-setup] · [Acc state][wl-acc] · [FIFO and dating][wl-fifo] |
| Clock and frames | `imu_frame_hook` saves a 64-bit timestamp after changes to `REC_COUNT`. The author traces the metadata clock to the same microsecond clock sampled by the logger. This does not establish a hardware rollover/reset protocol. `embed_start` reads movie sample count and derives a uniform capture grid from the observed counter span, with a movie timing fallback. `readout_centre` supplies resolution-dependent offsets, and `Clip.centre0` derives the exposure midpoint of the central row. The count can advance by several frames and continue past the last MOV sample. Slow motion has distinct capture and file rates. Z6 II needs its own anchor provenance, clock-domain mapping and mode-specific timing. [Frame hook][wl-frame] · [Timing derivation][wl-frame-study] · [Track setup][wl-track-start] · [Centre0][wl-zero] |
| Lifecycle and failure | `log_poll` requires two consistent observations of a writer path and treats a path change as a possible split. `log_close` queues postprocessing of the temporary log and waits for the final filename. `embed_start` / `embed_frames` explicitly append to MOV. A partial write can leave a valid original prefix with a partial append. `imu_setup` runs all register writes via bitwise AND and only advances its software state on success. A partial set can therefore leave hardware changed while the state still says stock. When the clip ends, `imu_tick` restores only if that state indicates otherwise. A future acquisition design needs a dirty flag set before the first change, verified rollback after any partial failure, and explicit unavailable state if rollback fails. The host tool never applies a device configuration. [Poll][wl-poll] · [Close][wl-close] · [Append][wl-append] · [Setup][wl-setup] · [Restore][wl-restore] |
| Physical and modeled results | The author reports one Z30 C1.20 with lens VR and e-VR off. Five-minute 4K samples at 200 Hz had 6–12 gaps totaling 124–247 ms. The newer reported build observed a 66 ms loss after a 1.3 s card-write stall and FIFO overflow. The optical-flow comparison depends on motion, frame rate and calibration. The offline writer/clip tests used a model, including real MOV inputs with synthesized IMU. The source pin has a report and tools rather than the native sample log for independent timing validation here. [Offline and camera results][wl-tests] |
| Sidecar import | `imu_embedding_track.py:gcsv` derives t=0 from the frame-0 central-row exposure midpoint and may synthesize the first row. It emits millidegrees/s and millig, whereas the documentation's acceleration example uses raw counts. At `telemetry-parser` commit `0c14d5e45c7514f08167375989d0814d0e7a2bd2`, `impl_formats!` tries embedded GyroflowProtobuf before Nikon, reversing the earlier order documented for Gyroflow 1.7.1. A stock MOV recognized by Nikon's `Nikon` and `NCTG` detector still returns before sidecar discovery. Select the GCSV explicitly in Motion Data. The pinned source review does not verify a specific app build or render. [Exporter][wl-gcsv] · [Parser order][tp-order] · [Sidecar fallback][tp-fallback] · [Nikon detector][tp-nikon] |

<a id="imu-static-landmarks"></a>

## Z6 II offline observations

The graph has no registered Z6 II sensor acquisition run. The adjacent two-build card evidence
starts from supplied frames and a modeled timer. It verifies downstream
firmware behavior in that fixture. It leaves physical frame generations and
the mapping from exposures to movie presentation timestamps open.
[Frame generations][frame-generations] · [Frontend ownership][slot-owner]

Both EG masters were checked against their independently recorded SHA-256
values. The table shows matching landmarks verified by Thumb disassembly.
Addresses are runtime addresses at load base `0x10020000`. Subtract that base
for a file offset. The label address and the instruction building its address
are recorded separately. [Master identities][masters]

| Landmark | C1.62 instruction → string | C1.70 instruction → string | Scope |
| --- | --- | --- | --- |
| BVR diagnostic `m_iBVR_inf` | `0x10291840` → `0x102919DC` | `0x10291A6C` → `0x10291C08` | Code formats a word loaded from `[r4,#0x18]` in the C1.70 diagnostic. The BVR service labels are search leads. Sample source, sensor model, physical axes and units are open. |
| `MOVFSEV1` | `0x104DEB50` → `0x104DEC74` | `0x104E2440` → `0x104E2564` | Code passes the string and a structure member to a nearby call. This gives a writer-side search anchor. |
| `MOVFSF1` | `0x10535DD2` → `0x105361B8` | `0x1053988E` → `0x10539C74` | Separate nearby MOVFS landmark. Clip identity and state transitions remain untraced. |
| StartMovieRecInCard failure | `0x10767FD8` → `0x107680F0` | `0x1076AB40` → `0x1076AC58` | Preceding calls `0x103BBCA0` / `0x103BCA40` supply status. Zero follows a separate native path. Successful allocation, naming and opening have yet to be connected. |
| EndMovieRec failure | `0x1076806A` → `0x1076816C` | `0x1076ABD2` → `0x1076ACD4` | Separate control-side error boundary. File flush, close, rename and persistence remain unresolved. |

The AVC registered timer service is a scheduling point. The EX TIM2 trace
addresses a different settings path. Neither identifies a clock common to
stock frame metadata and IMU samples. Use the existing AVC and TIM2 evidence
for their respective controls. The 25p MOVs in the repository research are
references for container inspection from a different firmware revision.
[AVC timer][avc-timer] · [EX TIM2][tim2] · [MOV baseline][mov-baseline]

**Checks.** C1.62 and C1.70 passed SHA-256 and the static address checks.
Acquisition, common clock, actual clip lifecycle and physical stabilization
are `BLOCKED` on both builds. `static` for the upstream and byte-level
observations, `hardware-reported` for the attributed camera data, and
`unverified` for the proposed camera acquisition and synchronization.
The firmware hypothesis remains open. To repeat the static check, use the
hash-verified masters and decode each two-byte Thumb instruction listed
above with Capstone. Resolve `adr` as `((instruction_address + 4) & ~3) +
immediate` and verify the referenced NUL-terminated string at the resulting
file offset.

## Host contract and controls

```sh
imu_demo_dir="$(mktemp -d)/demo"
work/.venv/bin/python scripts/imu_sidecar.py demo "$imu_demo_dir"
work/.venv/bin/python scripts/imu_sidecar.py validate \
  "$imu_demo_dir/demo.imu.jsonl" "$imu_demo_dir/demo.mov"
work/.venv/bin/python scripts/imu_sidecar.py export \
  "$imu_demo_dir/demo.imu.jsonl" "$imu_demo_dir/demo.mov" "$imu_demo_dir/demo.gcsv"
```

The demo produces `demo.mov` and `demo.imu.jsonl`. Those timings and sample
values are synthetic. Record types are `header`, `anchor`, `gyro`, `accel`,
`event` and `final`.

| Record | Fields and meaning |
| --- | --- |
| `header` | `format: "z6modkit-imu"`, `version: 1`, `session_id`, `clip_id`, `segment`, `movie_sha256`, `duration_s`, `capture_fps`, `file_fps`, `sensor`, `calibration_source`, `bias_source` and `orientation`. The latter is a signed Gyroflow axis permutation shared by both sensors. The `clock` object records `id`, `tick_hz`, `modulus` and `reset_id`. `gyro` records `rate_hz`, `scale_rad_s` and a three-count `bias`. `accel` is null or records `rate_hz`, `scale_g` and its own three-count `bias`. Durations and rates are exact rational strings or integers. |
| `anchor` | `tick`, `epoch`, `reset_id`, `frame` and `pts_s`. PTS is relative to the first presented video frame. The capture timestamp has central-row exposure-midpoint semantics. Optional `exposure_s`, `readout_s` and `readout_direction` record known exposure and readout. |
| `gyro` / `accel` | The same `tick`, `epoch`, `reset_id` and a raw integer triplet `xyz`. The exporter writes bias-corrected counts and their scale factors. |
| `event` | A `kind` of `gap`, `loss`, `overflow`, `write_error` or `clock_reset` makes that segment ineligible for export. |
| `final` | `status: "complete"`, `counts` for `anchor`, `gyro`, `accel` and `event`, and the SHA-256 `sha256` of the exact preceding bytes. The exporter checks the finalized MOV itself by hash and inspects video presentation times and duration with ffprobe. |

- One versioned UTF-8 JSONL journal identifies one finalized MOV segment by
  clip ID, segment index and movie identity. Keep it as `<clip>.imu.jsonl` so
  it does not occupy Gyroflow's `<clip>.jsonl` Protobuf sidecar name. Separate
  capture and playback rates. Preserve the declared calibration, units,
  signed axis mapping, timing provenance and independent acceleration.
- Gyro and acceleration belong to a declared capture clock. Native modular
  time requires an explicit epoch and modulus. Unwrapping is arithmetic,
  `epoch × modulus + tick`. Counter rollover and reset have distinct
  representations. A reset or discontinuity invalidates the segment's
  export. Timestamp gaps should remain visible in validation and the
  source journal. GCSV rows must never substitute zeros or repeated gyro
  values across a loss.
- Anchor at least two frame identities on the capture clock and the
  movie presentation timeline, including the first frame's central-row
  exposure midpoint. Check duration, gyro coverage through the last
  presented frame and agreement with a near-nominal affine clock mapping.
  At the selected host export origin, use a measured sample at zero or
  interpolate only within an adjacent, contiguous bracket of measured gyro
  samples. Report the interpolation. Export ends with the last eligible
  measured sample at or before the final anchor. The Gyroflow application
  has not been tested with this policy.
  A lone start marker can fix an offset while hiding drift or clip mismatch.
  In slow motion preserve the capture clock and both rates in the
  journal. This pilot refuses export when the capture and file rates differ.
- GCSV v1.3 scales map `t` to seconds, gyro counts to rad/s and optional
  acceleration counts to g. This exporter writes seconds with `tscale,1`.
  Readout direction is 0 for top to bottom, 1 for bottom to top, 2 for left to right and 3 for right to left.
  Gyro-only output uses `t,gx,gy,gz`. A separate acceleration stream can
  share output rows only when its timestamps and axes are aligned. Include
  readout in milliseconds and its direction only when all anchors agree on
  the measured values. The pinned parser takes metadata from the first 500 bytes.
  [Format][gcsv-spec] · [Detector and reader][tp-gcsv]
- Validate finalization, samples and anchors before atomically publishing
  a separate GCSV. Keep the MOV read-only. Missing, malformed or conflicting
  input and collisions at publication must leave the movie and any
  existing result intact. Test a valid segment, modular wrap, reset,
  loss, mismatched duration/identity and incomplete close. Host controls
  report separately from any firmware runs.

**Measured host result.** A synthetic eight-frame 25 fps MOV (0.32 s) and
sealed JSONL survive a process restart. The independent ffprobe timeline
provides three anchors and 59 samples per sensor including the margins.
Export produces 57 GCSV rows, a measured first sample at 0 s, and a last
sample at 0.28 s (last presented frame). A real counter wrap occurs inside
the fixture. A much slower accelerometer declaration for the same sample times
is rejected. Measured physical freshness of equal sensor values remains a
producer responsibility. Wrong movie, broken seal, trailing/truncated record,
clock reset, missing samples, duration/FPS/PTS mismatch and output collision
are negative controls. Hard-link publication requires a destination filesystem
that supports hard links. The demo needs local ffmpeg; validation and export
use ffprobe. The physical Z6 II producer is still open. Header movie SHA-256, duration and
file rate belong to offline finalization after the MOV has closed. A future
live producer must persist clip/session identity, raw samples, anchors and
loss events as they occur so a host can seal them after close; computing
the MOV hash on the capture path is unnecessary.

Static check commands use the same masters as the frame experiment:

```sh
work/.venv/bin/python -B scripts/check_imu_landmarks.py C1.62 "$MASTER162"
work/.venv/bin/python -B scripts/check_imu_landmarks.py C1.70 "$MASTER170"
work/.venv/bin/python -m unittest discover -s tests -p test_imu_sidecar.py
```

<!-- research-graph -->
```json
{
  "id":"exp.imu-movfs-landmarks","label":"Five per-build static references to BVR and movie-lifecycle diagnostics","anchor":"imu-static-landmarks",
  "runs":{
    "C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"},
    "C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}
  },
  "scripts":["scripts/check_imu_landmarks.py","scripts/analyze_frame_producer.py"],
  "conditions":"Static disassembly of five Thumb ADR instructions and exact NUL-terminated targets in each hash-verified stock EG master.",
  "limits":"Search landmarks only. Device samples, units, hardware clock, per-file open/close semantics and sensor origin of recorded frames are unresolved. Host journal and Z30 model epoch/rollback tests are not Z6 II firmware observations.",
  "nodes":[
    {"id":"claim.imu-movfs-strings","label":"Both masters reference the BVR diagnostic, MOVFSEV1, MOVFSF1 and recording start/end error labels at the listed sites.","evidence":["static"],"hypothesis":"supported"},
    {"id":"question.imu-clip-clock","label":"Which native segment lifecycle, sensor observations and exposure clock bind one physical IMU stream to a finalized movie?","evidence":["unverified"],"hypothesis":"open"},
    {"id":"condition.imu-z30-wrapper","label":"Z30 v0.8.0 has a separate startup-wrapper change, not a new gyro_evr.c or evidence for a Z6 II segment clock.","anchor":"z30-gyro-wrapper-delta"}
  ],
  "edges":[["question.imu-clip-clock","depends_on","claim.imu-movfs-strings"],["question.imu-clip-clock","limited_by","condition.imu-z30-wrapper"]]
}
```

<a id="z30-setup-rollback"></a>

## Z30 setup rollback with an in-memory bus

The [source probe](../../scripts/check_imu_setup.py) compiles the original
`imu_setup`, the recording setup branch from `log_tick`, and the entire
`imu_tick` function from the pinned C source. The clock, clip-open flag,
bus and unrelated task callbacks are fixtures. Task-period handling is
stubbed. For each controlled write failure, the mock identifies the
register and its occurrence number within that register. The result
therefore does not depend on the evaluation order of the operands of
`&`. A failed write is modeled as leaving the register intact.

```sh
work/.venv/bin/python -B scripts/check_imu_setup.py \
  work/vendor/integration-20261204/z30/modules/imu_embedding/imu_embedding.c
```

**PASS** at `-O0` and `-O2` with Apple Clang 21.0.0 on arm64. Mock register
changes are relative to the stock values seeded by the probe.

| Control | Observed |
| --- | --- |
| Successful setup and stop | Stop restores all four persistent registers `GYRO_CONFIG0` (`0x4F`), `FIFO_CONFIG1` (`0x5F`), `FIFO_CONFIG` (`0x16`) and `PWR_MGMT0` (`0x4E`). The stock register restore does not undo the FIFO flush from `SIGNAL_PATH_RESET` (`0x4B`). |
| Fail one setup write, stop before retry | All five setup writes are attempted. Each of the four persistent write failures leaves three other persistent registers changed and one FIFO flush. Failure of the flush leaves all four persistent registers changed and no flush in the mock. `P.cfg` stays 2 in all five cases, so the idle task issues zero restoration writes before or after the retry time. |
| Recover on setup retry and then stop | Following each of the five initial failures, the scheduled successful retry changes `P.cfg` to 0. Stop restores all four persistent registers. |
| Fail either extra write after successful setup | The duplicate gyro configuration write and the second FIFO flush have separate failure cases. Either failure leaves the setup failure count at zero, and stock register restoration still succeeds. |
| Fail one restoration write | Each of the four failure points leaves that register changed and `P.cfg` at 1. The idle retry waits for its deadline. The subsequent successful retry restores the remaining register and returns `P.cfg` to 2. |

This source-level control refutes transactional setup when recording stops
after a partial write and before a successful retry. The FIFO reset is a
side effect, so restoring register values cannot recover discarded FIFO
data. The result covers the C logic with the stated mock bus behavior.
Physical write failures, task periods and both Z6 II builds are outside
the probe. [Setup][wl-setup] · [Recording setup][wl-fifo] · [Idle restoration][wl-restore]

<a id="z30-shared-imu-rate"></a>

## Z30 shared backend: 100 → 200 Hz and partial setup

The [backend consolidation diff][wl-shared-diff] moves e-VR and Gyroflow
feeding into the `EVR_PRODUCT` branch of `gyro_evr.c` and includes the new
`gyroflow_embed.inc`. The two source blobs in the [pinned tree][wl-shared-pin]
match the two diff postimages (Git blobs `4ba4d54…` and `cf112ad…`).
The local diff SHA-256 is
`6eb5e3739bb355fdf83c77bb2f24980ea46de754e44a2fda5b7e8d477386165e`.
The [runner](../../scripts/check_imu_rate.py) verifies both source SHA-256
values before compiling their original bus, setup, arm, drain, timestamp,
e-VR angle-ring and Gyroflow raw-record code with a [host bus](../../scripts/check_imu_rate.c).

```sh
py=work/.venv/bin/python
"$py" -B scripts/check_imu_rate.py work/vendor/dec6/z30
PYTHONPATH=work/vendor/dec6/z30/src "$py" -B -m unittest discover \
  -s work/vendor/dec6/z30/tests -p test_imu_embedding.py -v
```

**Z30 host model PASS**, Apple Clang 21.0.0 on arm64 at `-O0` and `-O2`.
The sensor clock schedules new packets from the **actually written**
`GYRO_CONFIG0` and power/format state, never from `G.odr_us`. A failed
write leaves its register unchanged; a failed reset keeps existing FIFO
packets intact. Each packet has a distinct raw gyro value and an independent
capture time. The fixture starts with a working e-VR owner at 100 Hz,
queues two more 100 Hz packets at `1030000` and `1040000` µs, then
opens Gyroflow logging. The fast transition attempts the rate write and
FIFO reset, ignores both return values, sets the software period to 5000 µs
and clears `G.t_last` and `G.req_cfg`. The transition tick does not
consume FIFO data. [Product tick and transition][wl-shared-tick]

| First logging batch before configuration readback | Physical / software period (µs) | Old / new packets logged | Observed timestamps and later action |
| --- | --- | --- | --- |
| No write failure | 5000 / 5000 | 0 / 4 | Old packets flushed; new stamps match captures `1045000,1050000,1055000,1060000`. No retry. |
| Frequency write fails | 10000 / 5000 | 0 / 2 | Reset succeeds. Actual new captures `1050000,1060000` are stamped `1055000,1060000`. On eligible logging tick 50, register readback finds the mismatch, runs setup once and skips that drain; the next four packets are stamped correctly. Earlier records remain unchanged. |
| FIFO reset fails | 5000 / 5000 | 2 / 4 | Both old packets are retained and logged; `1030000` is stamped `1035000`, and `1040000` is unchanged. The four new samples match their capture times. Register readback matches on eligible logging tick 50, so it does not retry the reset or repair prior records. |

The first logged drain uses one FIFO count read and respectively two,
one or three bounded FIFO data transfers (16 bytes maximum when logging).
Every packet is consumed once. The same decoded sample passes through
`integrate`, then to the e-VR angle ring and, if logging, `log_sample`;
the test checks identical timestamps at both sinks. Closing logging with
e-VR off restores all four stock registers without another FIFO read or
reset. This is a shared task, not two independent FIFO readers.
[Common sample loop][wl-shared-drain] · [Gyroflow sample and check][wl-shared-log]

**Installed tick vs cold arm.** `imu_setup(0,…)` makes `P.dirty=1`
before the first sensor write. It covers rate, FIFO format/mode, reset and
power, but its rollback restores the four saved persistent values, not
the FIFO contents. In the installed-tick control, failing the
`FIFO_CONFIG1` write leaves three registers changed with `P.cfg=2` and
`P.dirty=1`. On stop the idle branch sees the dirty flag despite the idle
state. It waits for the scheduled deadline, retains dirty when a restore
write also fails, then clears dirty only after all four restore writes
succeed on the next retry. In contrast, the same partial failure on cold
`arm()` returns before either hook is installed and before
`context.armed` is set. Three registers stay changed with `P.dirty=1`
through both modeled retry intervals; with no hook there is no timed
rollback on that path. The earlier rollback defect is only partially
addressed. [Setup/dirty][wl-shared-setup] · [Cold arm][wl-shared-arm]

The included source code runs on a host, not on camera firmware. The probe
substitutes sensor transport, clock, stock registers, hook cells (host pointer
width), allocation, clip-open and frame/accel/file operations; it does not
model I²C latency, stock task timing, physical sensor faults or MOV writing.
Upstream's test command ran two payload/preset checks and skipped 13 cases:
the source export has no stock Z30 package at the test's input path and the
ARM cross-compiler is unavailable. The upstream emulator was not used for these
fault controls. Z6 II C1.62 and C1.70 are **PASS only for the separately
replayed static landmarks** [above](#imu-static-landmarks); sensor data,
orientation, timing and installation remain unverified on both builds.

Transferable criterion: commit a new software period only after confirming
the sensor setting and a clean FIFO boundary. If either is unconfirmed,
retry or mark that epoch invalid instead of assigning ambiguous timestamps.
Before a cold setup can return without a recovery worker, restore the saved
stock registers. Keep Z30 register constants, axes and timing out of Z6 II.

<a id="z30-host-epoch-recovery"></a>

### Host policy: confirmed ODR/FIFO epoch and cold rollback

**Question.** On the same pinned Z30 bus and clock, can the host withhold
both sample outputs until the requested rate and a new FIFO boundary are
observed, and restore the original registers before a failed cold `arm()`
returns? The original `imu_tick` first loses the distinction at the two
unchecked writes immediately before updating `G.odr_us`. Cold `arm` first
loses the recovery path at its failure return before hook installation.
[Transition][wl-shared-tick] · [Cold arm][wl-shared-arm]

The default replay now builds the original defect control and an independent
host policy at each optimization level. The runner verifies the same two
source SHA-256 values and substitutes only state-management branches in
temporary host C source. The transport, clock, sample generation, FIFO
decoder, timestamp calculation and two output paths are shared between the
builds. `--suite original` and `--suite policy` can replay them separately.

```sh
work/.venv/bin/python -B scripts/check_imu_rate.py work/vendor/dec6/z30
```

The [host policy](../../scripts/imu_rate_host_policy.h) separates desired ODR,
the last independently read register values (with a validity flag), FIFO
uncertainty and sample epoch. The product branch's only nonzero `G.req_cfg`
assignment is `log_open` requesting 200 Hz, already implied by active
logging; the policy derives intent from current owners instead of reusing
that hint. [Log-open rate request][wl-shared-request] The policy suspends
output before setup, requires the four persistent writes and matching
readback, then requires both reset ACK
and a zero FIFO count before publishing the new period and epoch. The
replay records the transition boundary even when recovery succeeds in the
same tick. After a failure it keeps that break open across retry or stop;
the next confirmed setup closes it without changing earlier records.
This boundary is the time of detection/setup, not a reconstruction of every
discarded sample's time. The marker is host state, not a change to the
camera's raw record format.

**Observed, `emulated`; hypothesis supported for this host model.** Apple
Clang 21.0.0 on arm64, `-O0` and `-O2`: original control and host policy both
**PASS** (the original control asserts the earlier defects below).

| Discriminating control | Original first batch | Host policy first batch |
| --- | --- | --- |
| 100 → 200 Hz, no fault | Earliest capture and stamp `1045000` µs. | New epoch at `1040000`; same first capture and stamp `1045000` µs. |
| Rate write fails | `1050000` stamped `1055000` µs. | No output during transition. Retried at `1140000`; first capture and stamp `1145000` µs. |
| FIFO reset fails with stale packets | Two old packets logged; `1030000` stamped `1035000` µs. | Same retry and first stamp `1145000` µs. Neither old packet reaches either sink. |
| ACK without applying rate or clearing FIFO; rate or FIFO-count read fails | Not injected in the original comparison. | Readback mismatch, nonempty FIFO or missing evidence blocks admission independently of ACK; same successful retry. When the FIFO is physically empty but the count read fails, admission still waits. |

In the forward host-policy cases the first four stamps match independent modeled
captures at actual 5000 µs intervals in the raw log and angle ring, on the
first drain before the 50th logging tick. In the reverse 200 → 100 Hz check,
the log closes but e-VR stays active. The failed reset leaves four stale
200 Hz packets; no affected packet ID reaches the new angle-ring entries.
Retry admits the epoch at `1180000` µs. The first modeled captures and ring
stamps are `1190000` and `1200000` µs. A host side trace records which raw
packet produced each ring entry; the angle-ring layout is unchanged.

A failed periodic readback plus failed reflush also suppresses both outputs
until a new epoch; earlier raw records are byte-identical. Stop while a transition is pending abandons
the active request and attempts restoration; a restore ACK without effect
leaves dirty set until verified recovery. A restart confirms a new FIFO
boundary before draining.

For cold `arm`, the replay checks six pre-write read failures (no mutation),
four setup-write failures, four configuration-read failures, a reset-write
failure and a FIFO-count failure (all four original persistent values
restored before returning). It also injects a failure at each of the four
restoration writes and each of the four restoration readbacks: dirty and
the original snapshot remain even if values happen to be back but could
not be verified. In the combined partial-setup/failed-rollback case the
first retrying `arm` fails recovery again and must not resnapshot the
modified rate; the next `arm` verifies the original stock before admission.
No installed hook or later tick can be the cause of the cold rollback.

The model has instantaneous register changes/reset/count reads, a single
owner, controlled error injection, and phase-aligned tick/capture times
in these comparisons. It cannot establish physical FIFO completion or
lost-packet counts, asynchronous sensor phase, competing writes or actual
camera timing. It does not exercise a frame consumer interpolating across
epochs. The original timestamp estimator and all unrelated FIFO
error paths are outside this change. C1.62 and C1.70 are **PASS only for the
separate static landmarks** [above](#imu-static-landmarks); native IMU
access, calibration and its exposure clock are still open on both builds.

## Next Z6 II experiment

Follow the two native start calls and MOVFS entries above in an isolated
model. Run two successful clips A and B including context reuse. Compare to
a rejected open and a failed finalization. Record the path, generation and
successful close/rename associated with each clip. If success and failure
share the same proposed boundary or A is overwritten by B, that boundary
cannot label sidecar segments on its own. In a separate follow-up, trace
one measured sample and two distinct captured frames to the same verified
clock and test wrap versus reset. Neither test requires booting or attaching
a camera.

For a future journal producer, mark configuration dirty before the first
write and verify recovery on any partial failure. Keep the capture path
nonblocking. An IRQ should publish only a bounded event to a bounded
queue. Only the worker should write the journal. Count losses by cause,
including queue overflow, so the affected segment can be rejected for
export. These are design requirements pending a verified Z6 II producer.

[pr]: https://github.com/WonderLantern/wonder-lantern-z30/pull/51
[wl-license]: https://github.com/WonderLantern/wonder-lantern-z30/blob/01556324a6312ba5a2e4f0e72fbc862a40f52183/LICENSE
[wl-arm]: https://github.com/WonderLantern/wonder-lantern-z30/blob/01556324a6312ba5a2e4f0e72fbc862a40f52183/modules/imu_embedding/imu_embedding.c#L2025-L2057
[wl-setup]: https://github.com/WonderLantern/wonder-lantern-z30/blob/01556324a6312ba5a2e4f0e72fbc862a40f52183/modules/imu_embedding/imu_embedding.c#L140-L159
[wl-shared-diff]: https://github.com/WonderLantern/wonder-lantern-z30/commit/0f57d67ea54718ebc8a221a9dfe16bcf427a72b9
[wl-shared-pin]: https://github.com/WonderLantern/wonder-lantern-z30/tree/838be6f8f956c31408f262bd955314f87c14422d
[wl-shared-setup]: https://github.com/WonderLantern/wonder-lantern-z30/blob/838be6f8f956c31408f262bd955314f87c14422d/modules/gyro_evr/gyro_evr.c#L453-L469
[wl-shared-tick]: https://github.com/WonderLantern/wonder-lantern-z30/blob/838be6f8f956c31408f262bd955314f87c14422d/modules/gyro_evr/gyro_evr.c#L559-L590
[wl-shared-drain]: https://github.com/WonderLantern/wonder-lantern-z30/blob/838be6f8f956c31408f262bd955314f87c14422d/modules/gyro_evr/gyro_evr.c#L591-L689
[wl-shared-request]: https://github.com/WonderLantern/wonder-lantern-z30/blob/838be6f8f956c31408f262bd955314f87c14422d/modules/gyro_evr/gyroflow_embed.inc#L1468-L1472
[wl-shared-log]: https://github.com/WonderLantern/wonder-lantern-z30/blob/838be6f8f956c31408f262bd955314f87c14422d/modules/gyro_evr/gyroflow_embed.inc#L1509-L1542
[wl-shared-arm]: https://github.com/WonderLantern/wonder-lantern-z30/blob/838be6f8f956c31408f262bd955314f87c14422d/modules/gyro_evr/gyro_evr.c#L1182-L1226
[wl-acc]: https://github.com/WonderLantern/wonder-lantern-z30/blob/01556324a6312ba5a2e4f0e72fbc862a40f52183/modules/imu_embedding/imu_embedding.c#L654-L663
[wl-fifo]: https://github.com/WonderLantern/wonder-lantern-z30/blob/01556324a6312ba5a2e4f0e72fbc862a40f52183/modules/imu_embedding/imu_embedding.c#L1776-L1974
[wl-frame]: https://github.com/WonderLantern/wonder-lantern-z30/blob/01556324a6312ba5a2e4f0e72fbc862a40f52183/modules/imu_embedding/imu_embedding.c#L520-L539
[wl-frame-study]: https://github.com/WonderLantern/wonder-lantern-z30/blob/01556324a6312ba5a2e4f0e72fbc862a40f52183/docs/imu-embedding.md#L121-L168
[wl-track-start]: https://github.com/WonderLantern/wonder-lantern-z30/blob/01556324a6312ba5a2e4f0e72fbc862a40f52183/modules/imu_embedding/imu_embedding.c#L1253-L1282
[wl-zero]: https://github.com/WonderLantern/wonder-lantern-z30/blob/01556324a6312ba5a2e4f0e72fbc862a40f52183/research/imu_embedding/imu_embedding_track.py#L299-L313
[wl-poll]: https://github.com/WonderLantern/wonder-lantern-z30/blob/01556324a6312ba5a2e4f0e72fbc862a40f52183/modules/imu_embedding/imu_embedding.c#L1742-L1773
[wl-close]: https://github.com/WonderLantern/wonder-lantern-z30/blob/01556324a6312ba5a2e4f0e72fbc862a40f52183/modules/imu_embedding/imu_embedding.c#L1627-L1677
[wl-append]: https://github.com/WonderLantern/wonder-lantern-z30/blob/01556324a6312ba5a2e4f0e72fbc862a40f52183/modules/imu_embedding/imu_embedding.c#L1290-L1430
[wl-restore]: https://github.com/WonderLantern/wonder-lantern-z30/blob/01556324a6312ba5a2e4f0e72fbc862a40f52183/modules/imu_embedding/imu_embedding.c#L2003-L2023
[wl-tests]: https://github.com/WonderLantern/wonder-lantern-z30/blob/01556324a6312ba5a2e4f0e72fbc862a40f52183/docs/imu-embedding.md#L424-L497
[wl-gcsv]: https://github.com/WonderLantern/wonder-lantern-z30/blob/01556324a6312ba5a2e4f0e72fbc862a40f52183/research/imu_embedding/imu_embedding_track.py#L573-L598
[tp-order]: https://github.com/gyroflow/telemetry-parser/blob/0c14d5e45c7514f08167375989d0814d0e7a2bd2/src/lib.rs#L237-L247
[tp-fallback]: https://github.com/gyroflow/telemetry-parser/blob/0c14d5e45c7514f08167375989d0814d0e7a2bd2/src/lib.rs#L97-L148
[tp-nikon]: https://github.com/gyroflow/telemetry-parser/blob/0c14d5e45c7514f08167375989d0814d0e7a2bd2/src/nikon/mod.rs#L36-L45
[tp-gcsv]: https://github.com/gyroflow/telemetry-parser/blob/0c14d5e45c7514f08167375989d0814d0e7a2bd2/src/gyroflow/gcsv.rs#L38-L182
[tp-mit]: https://github.com/gyroflow/telemetry-parser/blob/0c14d5e45c7514f08167375989d0814d0e7a2bd2/LICENSE-MIT
[tp-apache]: https://github.com/gyroflow/telemetry-parser/blob/0c14d5e45c7514f08167375989d0814d0e7a2bd2/LICENSE-APACHE
[gcsv-spec]: https://docs.gyroflow.xyz/app/technical-details/gcsv-format
[frame-generations]: mipu-avc-frame-identity.md#ev-avc-admission
[slot-owner]: mipu-tone-bank-pixels.md#frontend-generation-next
[masters]: mipu-avc-frame-identity.md#inputs-and-method
[avc-timer]: mipu-avc-frame-identity.md#ev-avc-service
[tim2]: ../RESEARCH.md#region6-tim2-period-and-deferred-application
[mov-baseline]: ../RESEARCH.md#card-movie-baseline-and-n-log-research-priorities
