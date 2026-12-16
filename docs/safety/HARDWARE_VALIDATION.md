# Stock Z6 II validation plan — no modification

Prepared 15 December 2026 on Z6ModKit base `d06810a`. **C1.70 only** for
the first reference; no C1.62 downgrade or update. The method is prepared,
but physical execution and results are **UNVERIFIED**. L0 analysis of
existing, lawfully supplied original clips is already possible. A new
stock recording (L2) needs a separate user task. This plan excludes
fault injection, camera USB/PTP, experiments with the updater, resets,
downgrades and service functions. No stock or experimental device state
was touched in preparing it.

## What the recording can and cannot tell us

The [Nikon Z 7II/Z 6II specifications → Movie](https://onlinemanual.nikonimglib.com/z7II_z6II/en/15_technical_notes_08.html)
document H.264 in MOV/MP4 (PCM/AAC respectively) and actual frame rates
which may differ from their rounded menu labels (`static`, stock C1.70
document baseline). Nikon [HDMI → N-Log/HDR (HLG)](https://onlinemanual.nikonimglib.com/z7II_z6II/en/11_connecting_to_computers_and_hdmi_devices_02.html)
specifies 10-bit external N-Log; that footage is not saved to the camera
card. An external N-Log capture is an optional color reference, not
evidence of internal N-Log or identical card/HDMI geometry. HDMI RAW
authorization, HDMI N-Log output, encoded precision and a log-shaped
picture are four different properties.

| N-Log-related boundary | Existing evidence on the two masters | Stock file observation and falsifier | Limit / risk if experimental code crosses the boundary |
| --- | --- | --- | --- |
| MIPU → W8 → IIP geometry | `static, emulated`: [W8 source](../experiments/avc-stop-pending.md#avc-w8-source) and [IIP lane 3](../experiments/avc-stop-pending.md#avc-w8-lane3) connect known input and output windows in a specified model. | A locked framing chart with border marks and colored edges measures final crop and luma/chroma phase; the wrong predicted dimension, border order or relative offset falsifies the corresponding output prediction for that mode. | Does not locate crop/phase in MIPU/IIP or prove which physical sensor window supplies it. Wrong pitch or buffer geometry can cause out-of-range writes, stale data or artifacts; ordinary files test only final output. |
| Core B, IPCU, W8 ownership and buffer reuse | `emulated`: [lane 3](../experiments/avc-stop-pending.md#avc-w8-lane3) retains references on one path and can accept a stale event; [IPCU](../experiments/avc-stop-pending.md#avc-w8-port) separately accepts an old reply; [lifetime replay](../experiments/avc-stop-pending.md#avc-w8-lifetime) distinguishes movie close from last-owner retirement. Core B work and joined second clip remain blocked. | A moving, independently timed scene and a distinct second take let us detect repeated, skipped/out-of-order or cross-take pictures. A known-static control cannot disambiguate stale and new exposures; never use uniform frames alone. | A clean clip cannot identify physical buffer generation, release order, IPC deadline or hardware timing; one stale/nonmonotonic sequence flags an output symptom, not the responsible core. Mishandling live references risks corruption or hang. |
| AVC encoder and output | `emulated`: [continuous modeled two-GOP file](../experiments/avc-stop-pending.md#avc-next-idr) distinguishes one true marked transition from stale-content control; the real codec reads and precision are not verified. | Parse AVC profile/SPS/PPS, chroma and sample depth, cadence and keyframes; compare decoded chart/phase to independently known input. Unexpected bit depth, timestamps or GOP boundary refute an exact stock-file prediction. | A 10-bit format alone does not demonstrate more than 8 significant bits, or N-Log. A file cannot show native encoder-bank reads. |
| START/STOP and MOV finalization | `static, emulated`: [teardown](../experiments/avc-stop-pending.md#movie-teardown) can discard unread work; [movie-file backend](../experiments/avc-stop-pending.md#movie-file-backend) verifies 15 expected samples and rejects a corrupt file despite nominal STOP/close. | Two distinct consecutive stock recordings, normal STOP, card write completion, independent full decode and container checks. Missing/invalid tail, wrong scene/chunk binding, broken timestamps or unexpected audio drift falsify file-level completion. | UI/LED is an observation, not sole success. Track duration equality does not prove no lost exposures, and two files do not prove all buffers were released or no slow leak. |
| Tone and color tables | `emulated`: [tone-bank replay](../experiments/mipu-tone-bank-pixels.md#mipu-tone-bank-result) shows a bank-specific Y/C response to synthetic input, with baseline restored after tables are restored. [Host fit](../experiments/host-tone-fit.md) is not in-camera LUT support. | Measure raw decoded code values on a grayscale step wedge and color patches across exposures. A profile effect must be repeatable and differ from an otherwise identical unchanged-profile control. Test the N-Log curve on both branches with held-out exposures only using a separately identified 10-bit N-Log reference. | Changes in exposure, gain, clipping, editor color management, range mapping, dither and compression can resemble a profile effect. Recorded color cannot identify individual bank writes or the implementation. |

## Minimal C1.70 reference, if separately authorized

1. **Before shooting:** confirm stock Z6 II with C1.70 in the setup menu.
   Do not update it if the revision is different; label the input
   out-of-scope instead. Use normal charged battery power and one known-good
   supported, already usable card with free space, not original media
   needed for unrelated work. Record slot and card type/capacity, lens
   identity by model, recording mode and visible status, battery level,
   and any relevant existing configuration; keep private identifiers local.
   Nikon lists [approved media](https://onlinemanual.nikonimglib.com/z7II_z6II/en/15_technical_notes_09.html).
   Use existing settings if they already match; ordinary menu changes for
   an explicitly authorized shot should be limited to what is needed and
   any prior changed values noted. Do not claim that normal shooting writes
   nothing: it writes media and may update ordinary body counters/state.
2. **Capture a paired control:** use one stock MOV mode, e.g. FX 4K UHD
   29.97p High when available, with fixed manual exposure, white balance,
   focus, framing and a stock Picture Control. Log relevant processing
   flags (ADL, noise reduction, VR/eVR and lens corrections). With no
   recorder or camera USB attached, capture a brief clip A with static
   border/gray/color targets, then clip B in the same mode with a distinct
   take marker and a monotonically marked moving target. Keep the known
   scene running over the expected STOP tail. For cadence claims use an
   independently logged optical sequence or motion reference with specified
   temporal error relative to frame interval (an uncharacterized display
   may alias). Use a visible/audio sync cue if testing A/V. Tap normal STOP,
   note recording-indicator and write-lamp transitions, allow writes to
   complete before the next START or removing media, and stop the trial
   on unexpected warnings, hangs or recurring errors. Nikon [movie shooting
   and card access lamp](https://onlinemanual.nikonimglib.com/z7II_z6II/en/04_basic_photography_and_playback_02.html)
   describes normal use; abnormal events go to [recovery triage](RECOVERY.md#hang-service-escalation-and-transfer-limits),
   not forced restarts or retries.
3. **Read back and preserve:** copy both original files from the removed
   card using a card reader, not the body. Compare SHA-256 on card and
   copy; preserve the originals unmodified and use the read-only local
   copies below. Record hashes, byte lengths, anonymized take IDs, camera
   and settings, target geometry/clock, host tool versions and analysis
   parameters. Local raw metadata may include sensitive identifiers; share
   only sanitized summaries and approved artifacts.
4. **Only after the minimal control:** a separate stock 1080/119.88 run
   can compare against the Full HD model's timebase/geometry (not compare
   synthetic byte content). For color, capture repeated Standard/Flat
   runs with identical exposure and lighting; use a fixed, flicker-free
   step chart that covers shadows through highlights, and document code
   range, signal scale and input measurement. If a separate authorized
   optical/HDMI reference is available, bracket exposure and keep both
   branches of [Nikon's N-Log Specification v1.0.0, pp. 3–4](https://download.nikonimglib.com/archive3/deHU500g8zYS03Crat379bMLUc33/N-Log_Specification_%28En%2901.pdf#page=3)
   in the measured and held-out exposures. Disable automatic tone or
   range remapping in analysis; do not force the card or external file
   to a common bit depth before comparing measured precision. Treat HDMI
   geometry, ISO restrictions, recorder/codec mapping and range
   separately. Do not try to record card and 4K 10-bit HDMI N-Log as if
   Nikon supports that combined control.

## Host-only acceptance and negative control

Example diagnostics for an existing local `./reference.MOV` with expected
video and audio, using [ffprobe](https://ffmpeg.org/ffprobe.html) and
[FFmpeg](https://ffmpeg.org/ffmpeg.html). These commands only read the
file; the final command decodes to a null output. If audio was deliberately
disabled, omit the audio map and document it. Do not use the project
[fixture verifier](../../scripts/verify_movie_file.py) as a general stock
validator: it assumes the modeled clips, their exact sample layout and
known compressed data.

```sh
shasum -a 256 ./reference.MOV
ffprobe -v error -show_format -show_streams -of json ./reference.MOV
ffprobe -v error -show_packets -show_entries packet=stream_index,pts,dts,duration,pos,size,flags -of json ./reference.MOV
ffprobe -v error -select_streams v:0 -show_frames -show_entries frame=best_effort_timestamp,pts,pkt_dts,key_frame,pict_type,pix_fmt -of json ./reference.MOV
ffmpeg -nostdin -v error -xerror -i ./reference.MOV -map 0:v:0 -map 0:a:0 -f null -
```

**Host command dry run (L0, synthetic):** FFmpeg 6.0 and ffprobe 4.4 read
a disposable 0.60 s H.264 + PCM MOV (128×72, 30000/1001 fps, 48 kHz audio).
The positive file contained 18 video packets, 18 decoded pictures and
28,800 PCM samples per channel (mono); presentation increments were 1001
ticks at a 1/30000 time base. The 1,024-byte prefix failed decoding. On
ffprobe 4.4 use `best_effort_timestamp` where a decoded frame omits the
`pts` field, and cross-check packet PTS separately. This verifies the
diagnostic commands, not the measurement method on a Nikon file.

* Cross-check stream/container metadata and count video packets and decoded
  pictures, parse the actual AVC sequence headers and compare coded format to
  the decoder rather than infer depth from the extension or tag. Check every
  sample span lies within declared media data and compare the sample/time
  tables and edit list with an independent container parser where possible.
* Inspect monotonic decode order and the **presentation** cadence with the
  proper stream time base and edit mapping. Packet transmission order can
  legitimately differ from presentation with reordered pictures. Count
  distinct time/scene marks and compare to the optical reference. Examine
  the first and last decoded pictures and audio sync; derive tolerances
  from reference accuracy rather than operator button time. Equal track
  durations, repeated static frame hashes or the absence of a decoder
  error alone cannot establish cadence or lack of dropped exposures.
* Run the same checks against a disposable truncated copy of a known-good
  file and apply the B expectation to A as a stale-content control.
  Both must fail their respective acceptance checks even if a decoder reads
  a partial stream. Record the first mismatching observation. A missing or
  ambiguous reference is `BLOCKED` for cadence/precision, not grounds for
  either camera failure or a pass. Review original-file hashes and results
  independently of the recorder or assumed model timeline.

The [stock-writer short-write control](../experiments/hardware-safety-recovery.md#safety-movie-result)
is a concrete acceptance test: 15 declared and 14 decoded without a
decoder error must fail; 15 packets with a short last NAL must also fail.
The expected count for a stock take comes from that take's independent
references, **not** from the fixture's 15.

**Next useful check:** ingest an existing provenance-complete stock C1.70
MOV at L0 and establish the file-level baseline. If none is available, the
minimal pair above is the first candidate for a separate, stock-only hardware
request. Success would validate normal output and the measurement method;
it would not establish [reversibility or emergency recovery](RECOVERY.md).
