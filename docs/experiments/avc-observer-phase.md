# Which observer changes the first usable AVC input?

17 December 2026 · Z6 II · [public witnesses](avc-observer-phase.json)
· [acquisition](../../scripts/run_avc_observer.py) · [reducer](../../scripts/check_avc_observer.py)
· [negative controls](../../tests/test_avc_observer.py)

<a id="phase-question"></a>
## Question and prediction

The [earlier input](avc-w8-selector-input.md#input-media) and
[default-clock witnesses](avc-w8-unshifted.md) differed by about 41 ms.
Does a fixed clock shift of one frame explain that? If only value
collection matters, tag-only stops should remove the effect. If a
particular stop changes which row is ready, adding it alone should
reproduce the effect **and** deleting it from that set should reverse it.
Hold the camera master, settings, timed keys, scene, board replies, boot
image, blank card and model fixed within each contrast. No clock tuning.

**PASS for the measurements.** On C1.70 one watchpoint is sufficient
in two matched contrasts. The fitted one-period delay is **not** the
mechanism. The read is one scheduled IIP turn early relative to the
programmed pair in B; the two runs also target different turns. The
watchpoint result does not transfer as a rule to C1.62.

<a id="phase-method"></a>
## Runs, ownership and instruments

Base `fecdbb9`. Unmodified ARM Thumb masters, runtime base `10020000`,
[inputs](mipu-avc-frame-identity.md#inputs-and-method), hashes below.
Fresh defaults boot then one new recording boot per experiment. Synthetic
direct bars, saved request 1, `v@20,r@25,r@28`, no selector or time
override. These are **not** the separate depth fixtures. Linux arm64,
3 CPU quota, 4 GiB, Python 3.12.3, GDB 15.1, QEMU 9.1.0, serialized
TCG `-icount shift=3,sleep=off`, default round-robin policy. The two
emulated CPU indices in debug records do not establish Core B execution.
No physical inputs, connected camera, hardware timing or recovery test.

* **A**: boot tools and common observers only. No added experiment GDB
  sites. **B**: original #48. **C**: #49–50. **D**: same PC, write
  and access sites as C, emit only the tag. **B0**: likewise for B.
  These shams retain GDB/watchpoint machinery, not necessarily the
  same host work or number of emitted rows. They do not log the
  firmware fields in the stop callback. GDB can still inspect memory.
* **Bpc**: B0 without its single byte write watch on `C181C9C4`.
  **status**: that watch alone, no extra PC sites. **slot**: just
  the C/D access watch on `C1807F9C`. The latter is a negative control
  against treating *any* early stop as sufficient for blank IDRs.
* **A62/C62/status62**: separately verified C1.62 configuration and
  sites, status address `C181C764`. Same blank-card and scene digests
  across builds, not the same firmware, flash or runtime state.
* Prefix **T**: [clock observer](../../patches/qemu-9.1-avc-observer.patch)
  for all eleven arms. **E**: add [input-enable writes](../../patches/qemu-9.1-iip-enable.patch)
  for A/status and Bpc/B0. Unprefixed A–D use the #50 executable.
  Before starting each recording, compare ten SHA-256 values including
  all six board replies. Compare the public-model identity separately.
  The recorder logs are private. The JSON reports comparisons and
  fingerprints, not raw payloads or proof that logs are authentic.
* `TP`: virtual nanoseconds at debug exits, TG stores, SIF/IIP
  callbacks, FE/render, developed result, W1, timer arming, slot writes
  and sync callbacks. These are sampled events; W1 time is after
  the instrumented write, not an IRQ. Read time is the synchronous
  encoder callback containing the actual IDR load. Bind the latest
  `43C` writes to both entries 0/1, the callback's entry 0, actual
  `PX read` address, index, and Y/C hashes, same ordinal I_PCM payload,
  FAT chain and independent decoding. Check the preceding and following
  W1 pair **separately**, including other overlapping logged output
  spans. An equal address does not assign a generation. Non-IDR
  callbacks are not counted as picture reads.
* All 19 checked guests reach the 34 s endpoint. Host exit **FAIL**
  on B, TB, TB0, TBpc, EB0 and EBpc: connection reset in QMP quit
  after `VTIME-END`. The other 13 hosts return zero. For these six,
  re-extract from the unmodified closed image and retain exit 1.
  Outcome of the **guest and media checks**: PASS for all 19. Two FATs,
  file bytes, 51 untrimmed frames, 46 skips, edit hiding the first
  sample, 50 presented and the known timing defects. Not a clean
  shutdown or a timing certificate.

<a id="phase-clock"></a>
## What fires the encoder?

`static` + `emulated` · The original guest writes `+440=02003003`
(bit 0 set). In this **model**, not the physical chip,
`expeed6_h264_write` resets the counter and arms the first callback
for current virtual time plus `expeed6_h264_period`. No `+454` enable
intervenes. `+E10=200C` and the input pairs are programmed **after**
arming and before callback zero. Programming does not fetch Y/C.

The FE timing source at arming has HTOTAL register 30736853 and
VTOTAL 6127. The pinned `expeed6_sif_tg_period` gives
`((30736853 & 65535)+1) × (6127+1) × 1000 // 72 = 40002222 ns`.
The first callback is 2 ns after the deadline, consistent with the
8 ns instruction step. All 50 successive coding intervals are
**40,002,224 ns** (about 24.99861 Hz), not 24 fps and not exactly
the MOV's 40,000,000 ns. Each callback rearms relative to *now*.
The later `+C00=2000` replaces that timer with a 1 ms ending callback,
frame counter 51, no coded sample 52. This is not a new account of
writer drain; see [finalization](avc-w8-finalization.md).

<a id="phase-result"></a>
## Order changes before the first coded picture

All times below in virtual ms. T numbers are **local** IIP turns.
The first FE turn is 1 and its observed develop counter is 3. In the
last column, positive means the read is later than the named W1;
negative means the pair has not yet been filled by that turn.

| Arm | First FE | First W1 | Arm +440 | First read | Last IIP turn | Same-slot W1; read minus write |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| A | 25996.106 | 26031.099888 | 26394.714544 | 26434.716768 | 11 | T11 +3.594640 |
| status | 25876.012 | 25911.080160 | 26315.272248 | 26355.274472 | 12 | T13 −35.832376 |
| Bpc | 25956.951 | 25991.084608 | 26354.952032 | 26394.954256 | 11 | T11 +3.847408 |
| B / B0 | 25875.990 | 25911.080160 | 26314.725296 | 26354.727520 | 12 | T13 −36.379328 |
| C / D | 25956.913 | 25991.071552 | 26355.482320 | 26395.484544 | 11 | T11 +4.390752 |
| slot | 25996.203 | 26031.086832 | 26395.210088 | 26435.212312 | 11 | T11 +4.103240 |
| A62 | 25915.860 | 25951.082384 | 26314.594936 | 26354.597160 | 11 | T4 +283.508104 |
| C62 | 25957.078 | 25991.097664 | 26314.612936 | 26354.615160 | 10 | T3 +283.513048; T11 −36.504744 |
| status62 | 25915.931 | 25951.095440 | 26314.654808 | 26354.657032 | 11 | T4 +283.554920 |

* **B vs C:** B's first programmed Y is `8DCE6000`, not C's
  `8D673000`. B reads 3.622896 ms after IIP T12; that pair is
  scheduled for T13. C reads 4.390752 ms after T11 and sees its
  current pair. The signed phase difference is
  **40.770080 = 40.002224 + (4.390752 − 3.622896) ms**. The absolute
  first-read timestamps differ by **40.757024 ms**, not that number.
  B's first W1 precedes C's by 79.991392 ms. Subtracting integer-ms
  log stamps gave −37 and +4; that is not a calibrated delay.
* **C1.70 content:** A, Bpc, C, D and slot give coded marks
  11/23/35/47/59 and matching W1 Y/C. B, B0 and status instead give
  five zero pairs with no earlier overlapping output in this monitor.
  No claim of global absence of a writer. These are coded indices
  1/13/25/37/49; the first is edited out. Five marks do not imply
  51 independent scenes or an effective picture profile.
* **C1.62 control:** A62 and status62 have matching earlier W1
  pairs 4/16/28/40/52, seven turns behind the current IIP counter,
  **not** five recovered spatial codes. C62 matches T3 first and
  then four zero pairs, with upcoming turns 11/23/35/47/59.
  The first C62 pair has been used before. Same-slot age is not
  independent identification of the original exposure.

<a id="phase-order"></a>
## The first measured divergence and a one-variable test

`emulated` · In B and C the first observed debug exits are at
1.098168 and 0.872824 ms, respectively, at `1002BE98`. Each has a
single-step exit 8 ns later. These **different times in the
access stream** are expected for different watches; they do not
prove the point at which the CPU first changes course. The first
observed TG writes differ by 16 ns (B later). At SIF callback index
353 (zero-based), 11.656733336 s, B already samples VTOTAL 2555,
C still 2553. The next IIP callbacks differ by 13,056 ns. These
are observed intermediates, not an assertion that this particular
register difference is necessary for the later phase.

The stronger contrast uses the **same PC set**, same tag-only
callback and either no watch (Bpc) or just the extra status watch
(B0). Bpc first stops at 185.033120 ms, B0 at 1.098168. The first
TG stores differ by 8 ns but the entire **1,017-entry SIF streams
are equal**. At the same IIP callback 719, 22.111064720 s, the
prior counters are 0/0 vs 1/1. This is not a changed FE period.
A separate monitor of `CH_START` bit 0 and `IN_MODE` low byte at
`2000/2608` (+100/+40 for channel 1, hex) predicts **both** counters
at every tick from the write stream. End of the enable sequence
and the first active channel-0 tick for that interval, virtual ms:

| Stops | After movie switch: both ready → tick | After record request: both ready → W1 T1 |
| --- | --- | --- |
| A | 22115.141952 → 22151.080000 | 25994.812376 → 26031.099888 |
| status | 22074.807968 → 22111.064720 | 25874.874664 → 25911.080160 |
| Bpc | 22114.967384 → 22151.066944 | 25955.662224 → 25991.084608 |
| B0 | 22035.010344 → 22071.062496 | 25874.824872 → 25911.080160 |

Thus in B0 versus Bpc the first W1 moves **two** periods earlier,
while the codec arm moves 40.226736 ms earlier. The selected pair
also changes. The observer changes initialization order **relative
to the ticks**, not just host runtime. Adding only the status watch
to A likewise changes five marked IDRs to blank. The slot watch
changes phase without producing blanks. No monotone relation to
number of stops or CPU load is assumed.

**Instrumentation checks.** B/B0 record 77/2641 tag rows but the
same 5274 debug exits; C/D record 56/130 and the same 240 exits.
Within each pair, the entire ordered TP, PX/BY and MOV fingerprints
agree. Comparing the baseline executable with T on A–D preserves
PX/BY, full event hashes and MOV. The watch counts in the JSON
are [status-write, changed, slot]. Adding the enable observer preserves
the T observations on all four E runs. This does **not** show
invariance to other changes in host scheduling. For example TB/TB0
took 157/152 host seconds for the same 34 guest seconds. These
comparisons isolate a sufficient debugger intervention in this
setup; the first changed guest instruction, cause of the changed
task interleaving and real hardware timings remain unknown.

<a id="phase-replay"></a>
## Replay, exclusions and next question

Use [the earlier construction](avc-w8-input-bytes.md) through
`input` after `bars`, [as in #50](avc-w8-unshifted.md#unshifted-method):
Arne Baeyens, [qemu-expeed main 663416a2](https://github.com/abaeyens/qemu-expeed/tree/663416a2eebf9ea67c6e4fd3bfe5e05606525975),
QEMU 9.1.0 archive SHA-256
`816b7022a8ba7c2ac30e2e0cf973e826f6bcc8505339603212c5ede8e94d7834`.
Keep the baseline executable. In the **assembled QEMU root** apply
`patch -p1 --fuzz=0 < "$repo/patches/qemu-9.1-avc-observer.patch"`,
relink with `ninja -C build -j2 qemu-system-arm`, keep T; repeat with
`qemu-9.1-iip-enable.patch` on top for E. Observers are distributed
under [the upstream terms](../../patches/COPYING). Binary digests
are build-specific. Do not mix in the separate W3 journal patch.

Inside an isolated networkless runner, with the original upstream
tree and masters read-only, `out` empty and absolute, run sequentially:

```sh
set -eu
unset LAB_LATE_CLOCK QEMU_ICOUNT_RR_QUANTUM
export LAB_BYTES=1 LAB_BARS=1
for name in A B C D TC TA TB TD TB0 Tslot TC62 TA62 TBpc Tstatus EA Estatus EBpc EB0 Tstatus62; do
    case "$name" in
      T*) export QEMU="$traced"; arm=${name#T};;
      E*) export QEMU="$enable"; arm=${name#E};;
      *)  export QEMU="$base"; arm=$name;;
    esac
    build=C1.70; image="$master170"; case_dir=nlog_requested
    case "$arm" in *62) arm=${arm%62}; build=C1.62; image="$master162"; case_dir=record;; esac
    rc=0
    python3 -Bu "$repo/scripts/run_avc_observer.py" "$arm" "$image" "$upstream" \
      "$out/$name" --build "$build" > "$out/$name.log" 2>&1 || rc=$?
    echo "$rc" > "$out/$name.rc"
    if [ "$rc" != 0 ]; then
        grep -q 'VTIME-AT 34' "$out/$name.log" || exit "$rc"
        mcopy -i "$out/$name/$case_dir/card.img@@4194304" \
            ::/DCIM/100NZ6_2/DSC_0001.MOV - > "$out/$name.MOV"
    fi
done
```

With the host's analysis environment, FFmpeg and ffprobe:

```sh
python3 scripts/check_avc_observer.py
python3 scripts/check_avc_observer.py --root "$out"
python3 -m unittest discover -s tests -p test_avc_observer.py
```

The first command checks only published witnesses. The second also
re-reads every session, validates exit cause, replays timings and
matches the specific observations. `--json` prints validated results
instead of requiring exact equality. Do not update the reference
without investigating differences. In each read, `iip` means the
most recent active turn (not necessarily a W1 write); `since` is ns
since that tick. `previous/following` are [turn, read minus write ns,
both plane hashes equal]. A null code is not proof of blankness.
Activation triples are [last start write, last mode write, tick].

**External delta, 17 Dec 2026.** Rechecked 18 tracked repositories
during the cycle. Since the earlier check, [mrclark25's D5600 PR #9](https://github.com/iampaulc/open-camera-firmware/pull/9)
landed on iampaulc/open-camera-firmware main at
`ac1d0ae2da64d5b3d03c0ea874930955abdb09d7`. Different body,
package work, no applicable Z6 II timing, recovery or pixel evidence.
Metadata only; no import, execution or inference about this camera.

**Next:** find the earliest differing guest scheduling/input-table
publication event upstream of the channel enables. Hold the probe
set fixed and retain the same-slot older-surface control. This
result qualifies cross-run freshness comparisons; it does not
invalidate same-run reads or establish physical readiness. Hardware
**NO-GO**, emergency recovery **UNVERIFIED**.

<details>
<summary>Evidence graph — clocks and observers</summary>

<!-- research-graph -->
```json
{
  "id":"exp.avc-observer-phase",
  "label":"Default encoder phase with a single added or removed status watch",
  "anchor":"phase-question",
  "runs":{
    "C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},
    "C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}
  },
  "scripts":["scripts/run_avc_observer.py","scripts/check_avc_observer.py","scripts/run_w8_full_movie.py","scripts/run_w8_selector.py","scripts/run_w8_selector_input.py","scripts/run_w8_input_predicate.py","scripts/check_w8_full_movie.py","scripts/check_w8_selector_media.py","scripts/check_w8_selector_input.py","scripts/check_w8_input_bytes.py","scripts/check_w8_pixel_audit.py","scripts/w8_recorded_mov.py"],
  "conditions":"Synthetic bars on separate full guests. TCG shift 3, FE clock. No artificial shift. Six host exits fail at QMP quit after the endpoint.",
  "limits":"Selected model events only. Not a complete CPU trace or a unique writer proof; no physical timing or effective profile.",
  "nodes":[
    {"id":"condition.avc-observer-controls","label":"Within-build startup manifests match; value-free stop and added log controls compared independently.","anchor":"phase-method"},
    {"id":"claim.avc-observer-clock","label":"The model arms on +440 with a 40002222 ns FE period, then codes on 51 ticks spaced 40002224 ns. The ending tick does not code.","anchor":"phase-clock","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-observer-watch","builds":["C1.70"],"label":"Adding only the status watch changes which turn is ready in two contrasts. Removing value logging with the same stops does not remove that effect.","anchor":"phase-order","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-observer-delay","builds":["C1.70"],"label":"The earlier 41 ms magnitude is exactly one fixed frame delay. Turns, selected pairs and residual phases instead differ.","anchor":"phase-result","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.avc-observer-older","builds":["C1.62"],"label":"Minimal and status-only observations read earlier W1 pairs seven turns behind; predicate stops instead give one earlier pair and four blanks.","anchor":"phase-result","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"question.avc-observer-schedule","label":"Which guest task or table publication first changes the channel starts before the first IDR?","anchor":"phase-replay","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.avc-observer-phase","depends_on","exp.avc-w8-unshifted"],
    ["exp.avc-observer-phase","depends_on","exp.safety-frame-chain"],
    ["claim.avc-observer-clock","depends_on","question.avc-w8-unshifted-start"],
    ["claim.avc-observer-clock","limited_by","condition.avc-observer-controls"],
    ["claim.avc-observer-watch","depends_on","claim.avc-observer-clock"],
    ["claim.avc-observer-watch","limited_by","condition.avc-observer-controls"],
    ["claim.avc-observer-delay","depends_on","claim.avc-observer-watch"],
    ["claim.avc-observer-older","depends_on","claim.avc-w8-unshifted-control"],
    ["claim.avc-observer-older","limited_by","condition.avc-observer-controls"],
    ["question.avc-observer-schedule","depends_on","claim.avc-observer-clock"]
  ]
}
```

</details>
