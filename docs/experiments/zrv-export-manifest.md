# ZRV v13: source payloads, export copies and PCM positions

## Question

Does a repeated exported frame show a repeated capture? Does preserving WAV
duration preserve the positions of samples from successive audio groups?
A source-record/ordinal check distinguishes separate equal payloads from
artificial copies. Nonzero PCM markers distinguish correct placement from
the same-length WAV with shifted audio.

## Pin and method

[xioi source `553e0c601c907302ef9938492df01014214d9257`](https://github.com/xioi/z6iifw_patch/tree/553e0c601c907302ef9938492df01014214d9257) retains distinct [source records and exported duplicates](https://github.com/xioi/z6iifw_patch/blob/553e0c601c907302ef9938492df01014214d9257/zrv_converter/README.en.md#dropped-frame-compensation): the converter defaults to copying the preceding valid frame into explicit missing positions; leading gaps have no donor, and `skip` emits no copies. Its [`output_frames` / `convert_file`](https://github.com/xioi/z6iifw_patch/blob/553e0c601c907302ef9938492df01014214d9257/zrv_converter/src/lib.rs#L720-L815) plan and count the two categories separately. Equal duration, source payload count and output DNG count are different observations.

The separate [RAW writer `rv_drain_ready` and `rv_stop`](https://github.com/xioi/z6iifw_patch/blob/553e0c601c907302ef9938492df01014214d9257/z62_extensions/sdk/raw12_video.h#L1358-L1415) choose the lowest non-free ordinal and drain only if it is READY; stop closes only after capture is inactive and all slots are FREE. This is a source-specific RAW lifecycle, not evidence that the stock AVC STOP handler follows the same contract. Compare the [actual AVC tail at STOP client return](avc-stop-pending.md#stop-tail).

This is a new source pin, not a new independent recording. The [318/323 count was already recorded here](mipu-tone-bank-pixels.md); xioi [also distinguishes the two kinds of uniqueness](https://github.com/xioi/z6iifw_patch/blob/553e0c601c907302ef9938492df01014214d9257/docs/research-notes.md#L1027-L1071): one earlier C1.70 clip had 204 decodable frames but 98 distinct encoded streams; a later selection recorded 318 valid frames among 323 timeline positions, 318 distinct decoded full-pixel hashes and five gaps. These are `hardware-reported` source results, not independent review of the original files here. They measure notification-relative ordinal positions, not independently established sensor exposure numbers; three samples per frame cannot rule out every local tear. See the [frontend generation question](frontend-owner.md#prepared-owner).

xioi [v0.4.3 release](https://github.com/xioi/z6iifw_patch/releases/tag/v0.4.3),
[commit a8d40f9](https://github.com/xioi/z6iifw_patch/commit/a8d40f959316cc35890f0fd9fac944670357ec5b),
MIT (copyright JKWTCN). Checked function bodies: converter
[`parse_stream`](https://github.com/xioi/z6iifw_patch/blob/a8d40f959316cc35890f0fd9fac944670357ec5b/zrv_converter/src/lib.rs#L311-L463),
[`output_frames` and `convert_file`](https://github.com/xioi/z6iifw_patch/blob/a8d40f959316cc35890f0fd9fac944670357ec5b/zrv_converter/src/lib.rs#L720-L898),
[`export_wav_bytes`](https://github.com/xioi/z6iifw_patch/blob/a8d40f959316cc35890f0fd9fac944670357ec5b/zrv_converter/src/lib.rs#L900-L964)
and the [CLI options](https://github.com/xioi/z6iifw_patch/blob/a8d40f959316cc35890f0fd9fac944670357ec5b/zrv_converter/src/bin/zrv-converter.rs).
Writer references: [record/PCM group](https://github.com/xioi/z6iifw_patch/blob/a8d40f959316cc35890f0fd9fac944670357ec5b/z62_extensions/sdk/raw12_video.h#L553-L638),
[footer](https://github.com/xioi/z6iifw_patch/blob/a8d40f959316cc35890f0fd9fac944670357ec5b/z62_extensions/sdk/raw12_video.h#L735-L753),
[RST counters](https://github.com/xioi/z6iifw_patch/blob/a8d40f959316cc35890f0fd9fac944670357ec5b/z62_extensions/sdk/raw12_video.h#L1030-L1062),
[first-write anchor and stop](https://github.com/xioi/z6iifw_patch/blob/a8d40f959316cc35890f0fd9fac944670357ec5b/z62_extensions/sdk/raw12_video.h#L1358-L1415),
[notification-relative capture ordinal](https://github.com/xioi/z6iifw_patch/blob/a8d40f959316cc35890f0fd9fac944670357ec5b/z62_extensions/sdk/raw12_video.h#L1451-L1498)
and [block-relative PCM trim](https://github.com/xioi/z6iifw_patch/blob/a8d40f959316cc35890f0fd9fac944670357ec5b/z62_extensions/sdk/raw12_video_pcm.h#L127-L156).

The [manifest](../../scripts/zrv_export_manifest.py) reads local finalized
C1.70-target v13 input, hashes payloads, and projects the DNG plan. It does
not decode F0 or write/validate DNG pixels. An optional full converter JSON
report matches the source SHA, mode, output counts, ordinals and stream
summary, then supplies reported paths and hashes. The manifest does not
read those paths; a matched report is not disk or cryptographic readback of
the DNGs. Use the same mode and limit with both tools. Default
`duplicate-previous` starts with the first donor and can fill explicit
trailing records up to the validated footer. `skip` emits only real payloads.
`--limit` counts DNGs including copies; zero means unlimited in the CLI.
RAW files, generated fixtures and converter reports stay local.

ZRV record ordinals start at one; a record's time index is ordinal minus one,
scaled by `frame_step / fps_numerator`. The pinned camera writer normally
rebases the first usable write to record 1. Its explicit loss records are
written while draining a subsequent ready slot; its footer counts written
records, not all prior or subsequent notifications. The synthetic converter
fixture's explicit leading/trailing records exercise parser/export behavior,
not a claim that the pinned writer typically generates those boundaries.

With a paired original `Z62Vnnn.RST`, the optional header check matches
name/index, written-record count, supported header/row/trailer size, and
writer bounds. RST stores a hook-counter origin, first written capture
ordinal, and final hook-counter snapshot. That maps a ZRV time index (i)
to capture ordinal `first_written_capture_ordinal + i`; adding the hook
origin wraps modulo 2³². A v9 fixture crosses that wrap: 11 notifications
relative to origin, the ZRV covers relative positions 4–8, and three
notifications are outside each boundary even with no leading/trailing
missing record. The shutdown snapshot can include notifications after
capture stopped; these counts do not measure sensor exposures or losses.
Diagnostic row count/overflow and successful encoder submissions are
separate. Blocked notifications can appear in the rows; neither the
header's row count nor submission count is a complete capture-attempt
count. That count stays unknown. Pairing is explicit and not cryptographic;
different clips with the same original name and counters can collide. For
capture stages use the [separate pinned RST reader](frontend-owner.md#read-an-external-rst-capture-on-the-host)
within its supported versions.

## Expected and observed

**Host PASS**: Python 3.9.6 on Darwin arm64, released native converter v0.4.3
SHA-256 `9215026d3df67386abd732abe96657fd891dcf9b312e6facdde49a80dcfca4c9`.
The GitHub API digest and separate release checksum agree with the executable.
There was no stock firmware run on either C1.62 or C1.70 in this card
(host scope, not a per-build PASS or FAIL).

| Control | Observed |
| --- | --- |
| Missing 1/3/5; real 2/4, identical F0 payload and decoded pixels | Default DNG plan 2←2, 3←2, 4←4, 5←4. Two real payloads, two synthetic copies. Leading record 1 stays missing. |
| Donor-dependent WB, including an intervening WB update on missing record 3 | Actual DNG `AsShotNeutral` at 2/3 comes from 2; 4/5 comes from 4. Pixel bytes of all four DNGs match, and each DNG's on-disk hash matches its converter report. |
| Skip, limit | Actual converter emits 2/4 in skip and 2/3 with a two-output fill limit. |
| Invalid, interrupted, mismatched inputs | Reject unsupported header, nonconsecutive ordinal, invalid timing/footer, malformed or partial tail, and disagreeing report or RST. Nothing is emitted to stdout for an interrupted ZRV. |
| Three nonzero PCM groups with relative leads 4/7/0 at 24 fps | At 48 kHz, nominal ZRV positions 4/2007/4000; actual WAV markers 4/2004/2007 for default, skip and limit. All three WAV headers declare 10,000 stereo sample frames. |

The audio writer measures the lead from within a PCM group. The converter
compares that lead to its running absolute output cursor and then pads to
`lead + group_duration` without adding the group's time origin. The
manifest therefore lists both nominal block-relative placement on the ZRV
timeline and the converter's projected WAV placement. The converter's
README's duration observation holds for this fixture; preservation of
sample positions is **refuted** in this multi-block case.

## Reproduce

From the repository root, use the [checked public fixture](../../tests/test_zrv_export_manifest.py)
and optionally the named official release binary, already downloaded and
verified against its release checksum. The optional test checks the binary
SHA before invoking it on synthetic input; CI does not need it.

```sh
py=work/.venv/bin/python
"$py" -B -m unittest discover -s tests -p test_zrv_export_manifest.py
XIOI_ZRV_CONVERTER=work/vendor/dec6/xioi_cli/zrv-converter-macos-arm64 \
  "$py" -B -m unittest discover -s tests -p test_zrv_export_manifest.py
"$py" scripts/zrv_export_manifest.py "$ZRV" --dropped-frames skip --limit 20
"$py" scripts/zrv_export_manifest.py "$ZRV" --report "$DNG_REPORT" --rst "$RST"
```

## Evidence, limits and next step

`static`: source fields, writer rebase, missing-record/footer semantics and
host switching rules. Native host fixture and released CLI replay support
the donor classification independently of identical pixels and refute
PCM sample-position preservation for the selected groups. `unverified`:
physical capture, notification-to-image identity and camera A/V sync. No
hardware clip was used, no firmware was run and no camera access is needed.
The [prepared-frame owner trace](frontend-owner.md#prepared-owner) is a
separate scope. Next distinguish hardware and exporter losses only on an
already-collected, paired ZRV/RST with recognizable independent audio timing.
Do not infer native C1.62 applicability from a C1.70-target file type.

## Local PCM timeline fix

**Host PASS — fixed on the tested files.** The
[MIT patch](../../patches/zrv-v043-pcm-timeline.patch) applies to the pinned
xioi source above; the original converter and its reproducing test are
unchanged. In each `ZAV1`, word 3 is the zero-based time index of the first
video record and word 5 is the group's relative lead. The Rust parser now
stores the absolute PCM start as
`floor(first_time_index × 48000 × frame_step / fps_numerator) + lead`.
Both terms are in stereo sample frames, not individual channel samples or
bytes. One stereo frame is two signed 16-bit samples (four bytes). The
exporter advances its byte cursor to each absolute start, inserts zeros
between payloads, and pads through the validated stream end. Invalid group
bounds are rejected before export.

| Native CLI control | Result |
| --- | --- |
| Official release, original fixture | Still reproduces 4/2004/2007 at 10,000 stereo frames. |
| Patched release build, original fixture | L/R markers at 4/2007/4000 at 10,000 stereo frames. WAV is identical across `duplicate-previous`, `skip`, and limits in both modes. |
| Patched WAV-only, six groups at 30000/1001 fps | All 11,211 stereo frames matched: first and last samples of each segment, distinct L/R, nonzero lead after a block boundary, a two-record group, an empty group, silence within PCM and trailing silence. The byte size matches the WAV header. |
| DNG and source provenance | Source payloads at 2/4, holes at 1/3/5. Actual DNGs: 2←2, 3←2, 4←4, 5←4 with duplication; 2←2, 4←4 when skipping; 2←2, 3←2 with fill limit 2; 2←2 with skip limit 1. Pixel bytes and output hashes matched their expected values; `AsShotNeutral` followed each donor. |
| Invalid and interrupted inputs | Invalid frame rate or group timing, a cutoff within PCM, and an incomplete footer were rejected without output in either CLI path. |

Skip and limit do not trim the WAV; its origin stays at ZRV time index zero.
Playing skipped DNGs as a new continuous sequence no longer follows that
timeline. The manifest's `v043_wav_*` fields still describe the **official**
converter's behavior. For a patched WAV, compare payload placement with
`nominal_pcm_start_sample_frame`; no manifest setting or schema change is
needed. The patch changes neither source payload classification nor DNG
donors.

The source is xioi release v0.4.3, copyright JKWTCN (MIT); the complete
upstream notice is included in the patch. The patched library's SHA-256 was
`f232e26378db07f22834e76291b97d5895fbc4937b93d05208e5fcb90cb59211`.
Built and tested with Rust/Cargo 1.90.0, `aarch64-apple-darwin`: all four
upstream Rust library tests passed. The local release CLI SHA-256 was
`b42681c35af28f2050b2dd40bb6312154f2751f50de27503bb146c495fe7204b`.
No C1.62 or C1.70 firmware was executed for this host-only change; hardware
capture and camera A/V sync remain `unverified`.

The stage's isolated Apple Silicon toolchain and locked crate cache remain
under `work/analysis/pcm-rust-env` for offline rebuilding. To select them
in a new shell, run the three exports below. A standard Rust installation
with the same cached dependencies also works. Copy the pinned source and
license into a disposable directory outside the repository:

```sh
repo="$PWD"
export CARGO_HOME="$repo/work/analysis/pcm-rust-env/cargo"
export RUSTUP_HOME="$repo/work/analysis/pcm-rust-env/rustup"
export PATH="$CARGO_HOME/bin:$PATH"
vendor="$repo/work/vendor/dec6/xioi"
build=$(mktemp -d)
out="$repo/work/analysis/pcm-timeline-fix"
cp -R "$vendor/zrv_converter" "$vendor/LICENSE" "$build/"
git -C "$build" apply --check "$repo/patches/zrv-v043-pcm-timeline.patch"
git -C "$build" apply "$repo/patches/zrv-v043-pcm-timeline.patch"
cargo test --manifest-path "$build/zrv_converter/Cargo.toml" --locked --offline --lib
cargo build --manifest-path "$build/zrv_converter/Cargo.toml" --locked --offline --release --bin zrv-converter
mkdir -p "$out"
install -m 755 "$build/zrv_converter/target/release/zrv-converter" "$out/zrv-converter"
XIOI_ZRV_PCM_FIXED_CONVERTER="$out/zrv-converter" \
XIOI_ZRV_CONVERTER="$repo/work/vendor/dec6/xioi_cli/zrv-converter-macos-arm64" \
  work/.venv/bin/python -B -m unittest discover -s tests -p 'test_zrv*.py'
```

The [regression test](../../tests/test_zrv_pcm_fix.py) invokes that Rust
binary on generated files and reads the WAV and DNG bytes back. Both binaries
are optional local inputs to the Python test suite; the project does not
redistribute either executable.

<a id="zrv-dec18-streaming"></a>
## December 16–18: capture losses and the streaming converter

**Question.** Does the latest xioi source remove the distinction between
recorded repeated payloads, gaps and exported copies, or change WAV PCM
placement? Prediction: upstream probe analyzes the whole source even with
a DNG limit; repetition groups may span gaps, but contiguous runs may not.
Export copies are absent from both source-probe counts. A streaming I/O
change alone does not move the PCM markers to their nominal positions.

### Camera reports and allocation boundaries

These are xioi reports for the modified **C1.70** path, not new hardware runs
or a reproduction of xioi's private ZRV/RST inputs. Source pin:
[master at a75fcf9](https://github.com/xioi/z6iifw_patch/tree/a75fcf926debfaaaec7e8fda0fd76dccb80b2467).
Where SHA-256 values are available below they identify the reporter's module,
not independently verified input images.

| Report | What the reported data support |
| --- | --- |
| [Dec 16: 1080p60 v4 and 4K30 diagnostic](https://github.com/xioi/z6iifw_patch/blob/513b3065616cc3b97e307fcbe7129cd46df73172/docs/research-notes.md#L2026) | 1,600 valid / 1,629 timeline records (98.22%), 29 explicit gaps, 1,600 distinct **encoded** payloads. About 27.2 s, `end_reason=2`, 1,289,448 reported stereo PCM frames; RST row cap 512 with 1,120 overflow. CFexpress A, `Suppress MOV=On`: not concurrent native MOV. Module SHA-256 `eb50c411e2b6874150d4199bd7d0d14d221ef834bfacca529389301ae8f425f1`. |
| [Dec 16: 1080p100 after the HFR storage change](https://github.com/xioi/z6iifw_patch/blob/29ca31c88469458b5eca14459d9ebe823413533d/docs/research-notes.md#L2039-L2043) | 402 / 500 records (80.4%), 98 holes, 402 distinct encoded payloads. 36 `0x3307` source/copy failures, five `0x3308` synchronization/boundary failures and 57 skipped positions without trace rows. No `0x3309` ring-full in that clip; xioi infers a capture/DMA bottleneck (DMA median about 8 ms at a 10 ms frame period, NEF callback p95 about 17 ms). Module SHA-256 `65b83d8ef7abdbb582c62dc8d87cb57a7b964b31c8af634003f3249031e44c68`. The suspect 120p attempt failed geometry validation and yielded no ZRV. |
| [Dec 16: 4K30 start](https://github.com/xioi/z6iifw_patch/blob/513b3065616cc3b97e307fcbe7129cd46df73172/docs/research-notes.md#L2026) | `0x3002`, first input allocated, first output allocation failed with about 2.2 MB remaining in the reported pool. No 4K ZRV, no measurement of capture continuity. Parser acceptance of 4K geometry does not resolve this allocation failure. |
| [Dec 17: class-pool change](https://github.com/xioi/z6iifw_patch/commit/29ebcaa4ddc134b78177a948d9c16b84a0aacf61) · [reported model controls](https://github.com/xioi/z6iifw_patch/blob/29ebcaa4ddc134b78177a948d9c16b84a0aacf61/docs/research-notes.md#L2102-L2108) | Four input + four output buffers leased from class 15 in upstream QEMU at 1080p25 with preview-ring checks/capture disabled. With checks enabled, preview mirror/state were not modeled and start was rejected. Upstream Unicorn covers bad metadata, capacity/overlap, generic fallback and release routing. Candidate for 1080p24–60; no claimed physical class-pool pass or 4K fix. |

In [`rv_class_try_allocate`, `rv_allocate_slot`, `rv_free_slot_buffer`](https://github.com/xioi/z6iifw_patch/blob/a75fcf926debfaaaec7e8fda0fd76dccb80b2467/z62_extensions/sdk/raw12_video.h#L334-L422),
the optional backend checks handles/back-pointers, ranges and preview-slot
overlap (the latter **only** with PREVIEW_RING; the ring-off QEMU run
does not exercise it); generic allocation is fallback and the smaller buffers stay generic.
It is a lease contract, not a notification, sensor-generation identifier or
transfer of ownership to stock AVC. In [`rv_preview_source`](https://github.com/xioi/z6iifw_patch/blob/a75fcf926debfaaaec7e8fda0fd76dccb80b2467/z62_extensions/sdk/raw12_video.h#L252-L278),
the FE witness selects the preceding preview slot only with a matching
notification/snapshot phase. That is distinct from the recorder's own four
capture slots. [`rv_drain_ready` and `rv_stop`](https://github.com/xioi/z6iifw_patch/blob/a75fcf926debfaaaec7e8fda0fd76dccb80b2467/z62_extensions/sdk/raw12_video.h#L1633-L1724)
require the oldest non-FREE capture slot to be READY before writing it.
READY does not mean written; WRITING does not mean finalized. STOP waits
for capture inactive and all recorder slots FREE before
[`rv_close` / `rv_release`](https://github.com/xioi/z6iifw_patch/blob/a75fcf926debfaaaec7e8fda0fd76dccb80b2467/z62_extensions/sdk/raw12_video.h#L1350-L1403);
a write failure can prevent the footer. Missing positions here are relative
to the writer's rebased notification ordinal, not directly numbered
exposures. A source-vs-copy sample comparison is not a full pixel check.

The transferable check is to trace acquire → generation witness → each
consumer → last use/release at separate boundaries, with stale notification
and interrupted-write controls. In our [FE owner replay](frontend-owner.md#prepared-owner),
late A can resolve to A₂ after A/B/C/D/A; equal addresses are not generations.
The [W8 lifetime replay](avc-stop-pending.md#avc-w8-lifetime) shows 120 modeled
submits and movie file close without capture-terminal retirement; clearing
owner 2 releases when mask was 2, but retains the frame when mask was 3.
Unlike the RAW writer's ring, W8 holds developed Y/C references and a
separate capture owner. Neither replay confirms that the xioi allocator or
capture contract transfers to stock C1.62 or C1.70.

### Host controls

The manifest's `converter_commit` continues to identify the **v0.4.3**
projection contract, not the binary run for any later comparison. Header
offset 112 now additionally checks optional ZEI1 version, EI/base group,
third-stop index and preview gain against the
[Dec 18 reader](https://github.com/xioi/z6iifw_patch/blob/a75fcf926debfaaaec7e8fda0fd76dccb80b2467/zrv_converter/src/lib.rs#L356-L398).
A zero gain with EI 400, base 100 and offset 6 used to pass the Python
reader but fails Rust. Test it separately from an absent all-zero block.
No preview gain is applied to source-payload identity.

[xioi Dec 18 Rust change](https://github.com/xioi/z6iifw_patch/commit/a75fcf926debfaaaec7e8fda0fd76dccb80b2467):
[`parse_stream`](https://github.com/xioi/z6iifw_patch/blob/a75fcf926debfaaaec7e8fda0fd76dccb80b2467/zrv_converter/src/lib.rs#L492-L638)
indexes spans and validates the footer; [`frame_digests` / `probe_frames`](https://github.com/xioi/z6iifw_patch/blob/a75fcf926debfaaaec7e8fda0fd76dccb80b2467/zrv_converter/src/probe.rs#L54-L134)
hash source payloads in 64 KiB chunks and count equal encoded payloads.
[`convert_file`](https://github.com/xioi/z6iifw_patch/blob/a75fcf926debfaaaec7e8fda0fd76dccb80b2467/zrv_converter/src/lib.rs#L986-L1138)
then loads one donor payload and retains its decoded frame for successive
copies; it still stores metadata and a DNG output plan. It hashes the file
in a separate streamed pass and reads each output back for hashing.
[`export_wav_bytes`](https://github.com/xioi/z6iifw_patch/blob/a75fcf926debfaaaec7e8fda0fd76dccb80b2467/zrv_converter/src/lib.rs#L1140-L1219)
reads one PCM block at a time; it still compares a block-relative lead to
the absolute output cursor. This is bounded file I/O, not live/incomplete
capture import, constant-memory metadata, or transactional multi-file
export if an output write fails mid-run.

The local manifest verifies complete blocks and hashes the entire input
(including ignored/padding bytes) and individual encoded payloads in one
sequential pass on the same descriptor. Read requests are at most 64 KiB.
Opening and closing file metadata are checked for changes; this is not a
snapshot guarantee for a concurrently rewritten input. Metadata, missing
ordinals and the DNG plan remain in memory. The new
`zrv.payload_repetitions` fields both count SHA-256 groups and expose their
ordinals; contiguous runs break at explicit holes. This describes separate
source records with equal encoded hashes, not equal decoded pixels or
repeated exposures. Fill/skip/limit change only the export plan. The
additional `audio.nominal_timeline_sample_frames` is the rational timeline
endpoint, not the number of captured PCM frames; existing `v043_wav_*`
fields still project the legacy exporter. A matching JSON report does not
identify the converter build or independently verify outputs.

**Host PASS** (Python 3.9.6 / Darwin arm64). Source-built Dec 18 Rust CLI,
Rust 1.90.0, locked offline build; seven upstream Rust library tests
passed. The local binary SHA-256 was
`dac581fdb224026bb1c8f91d2ad14af7d8f228be2154d784a372b4247dd4e164`.
All 17 Python ZRV tests passed with the three reviewed offline converter
binaries (v0.4.3, local PCM-fixed v0.4.3 and Dec 18 source). No new stock
firmware runs: C1.62 and C1.70 are **not applicable** to these host fixtures.

| Synthetic control | Observed |
| --- | --- |
| Source 2, 4 equal; missing 1, 3, 5 | Whole-source repeated group [2, 4], no contiguous run. Dec 18 `--probe --limit 1` still reports the full clip. |
| Equal sources 1, 2, 4, 5; missing 3; empty/all-missing controls | Contiguous runs [1, 2] and [4, 5]; no donor for an all-missing stream. |
| Dec 18 fill with limit two | Emits 2←2 and 3←2; source prefix ends at 3 and contains no repeated *source* payload. The source probe still lists [2, 4]. Output hashes matched readback. |
| Dec 18 WAV; nominal 24 fps marker positions 4/2007/4000 | Actual 4/2004/2007 in a WAV declaring 10,000 stereo frames. The streaming change does not fix PCM placement; the earlier local patch still does in its pinned scope. |
| Rational 100000/1001 and 120000/1001 fixtures | Nominal PCM starts 4/487/960 and 4/407/800; video skip/limit leaves the audio origin alone. |
| Controlled short read, invalid block/ordinal/timing/footer, interrupted footer | Host reject with no manifest; Dec 18 probe, WAV-only and DNG paths each reject the pre-existing interrupted input without creating files. |

To reproduce the Dec 18 integration control, use only the converter source
directory and license from the pinned public commit, build in an isolated
directory using the existing offline Rust crate cache, and supply the
resulting binary to the optional test:

```sh
cargo test --manifest-path "$SRC/zrv_converter/Cargo.toml" --locked --offline --lib
cargo build --manifest-path "$SRC/zrv_converter/Cargo.toml" --locked --offline --release --bin zrv-converter
XIOI_ZRV_STREAMING_CONVERTER="$SRC/zrv_converter/target/release/zrv-converter" \
  work/.venv/bin/python -B -m unittest discover -s tests -p test_zrv_export_manifest.py
```

**Outcome.** Source classification and export-scope separation supported
on host fixtures; the claim that streaming also fixes PCM positions is
refuted on the multi-block fixture. Physical frame identity, complete
sensor-loss attribution, class-pool stability across repeated real clips,
successful 4K capture and camera A/V sync stay **open**. Next discriminator
is an already collected paired ZRV/RST with an independent exposure and
audio cue, retaining diagnostics beyond the RST row cap.

<a id="zrv-streaming-pcm-timeline"></a>
## Local fix for the Dec 18 streaming PCM timeline

**Question.** Does the pinned Dec 18 converter preserve PCM start and end
against the source timeline even when the first DNG has a nonzero time
index and later DNGs are filled, skipped or limited? If the clock is the
ZRV's declared rational one, the same source must produce identical WAV
bytes for each DNG policy and WAV-only export. A matching duration is not
enough.

The [MIT patch](../../patches/zrv-a75fcf9-pcm-timeline.patch) applies only to
the [Dec 18 a75fcf9 source](https://github.com/xioi/z6iifw_patch/blob/a75fcf926debfaaaec7e8fda0fd76dccb80b2467/zrv_converter/src/lib.rs#L485-L603);
it is not a change to the original or to the v0.4.3 fix. For a ZAV1 group
starting at zero-based index `i` and covering `count` video positions,
let `S(i) = floor(i × 48000 × fps_denominator / fps_numerator)`. The group
occupies `[S(i), S(i+count))`; if it has payload, the PCM occupies
`[S(i)+lead, S(i)+lead+pcm_frames)`. Calculate both boundaries from the
absolute index, not by accumulating rounded frame durations. Store the
absolute PCM start during parsing; check for contiguous non-overlapping
group indices and payload bounds before export. The WAV writer keeps
seeking the input by block, inserts zeros outside the payload intervals
and ends at `S(footer_record_count)`. Empty PCM groups contribute no PCM.
WAV remains on the original timeline from index zero; it does not start
at the first emitted DNG, nor retime sparse DNG output. If assembling DNGs
into a new clip, use their source time indices rather than assuming a
dense sequence.

The manifest now shows both half-open group and PCM boundaries (null PCM
boundaries for empty payload), the stored stereo frame count and the
nominal zero-fill count. These describe placement on the declared host
timeline, not a sensor or sound-clock measurement; existing v0.4.3
projection fields retain their meaning.

**Host PASS**: Darwin arm64, Rust/Cargo 1.90.0, locked offline release
build; 7 upstream Rust library tests and 21 local ZRV Python tests with
four local converter binaries. Fixed CLI SHA-256
`c809a35129ef2d69437815ea7d1f986cb999c660339d4dbf86c6761ddd1b34f3`.
No C1.62 or C1.70 firmware was executed; neither is a build result here.

| Synthetic control | Observed |
| --- | --- |
| 100000/1001 fps, 5 ZRV positions; first valid DNG at time index 1. Two nonempty PCM intervals, one empty leading group and one empty interior group. | Group boundaries 0/480/1441/1921/2402. Expected PCM intervals [959,962) and [1923,1925); 5 stored stereo frames and 2397 zero-fill frames, including 959 leading and 477 trailing. |
| Original Dec 18 CLI, same source | Declares 2402 frames, but markers appear at 480–482 and 1440–1441. Exact placement is **refuted**. |
| Patched CLI, same source: WAV-only, fill (DNG ordinals 2/3/4/5), skip (2/4), fill limit two (2/3) | All four WAVs have the exact expected RIFF length and stereo payload bytes (markers at 959–961 and 1923–1924, zero elsewhere). Placement is **supported** for the tested host fixture. The stereo channel values and fractional-clock boundaries match. |
| Timing group index gap, overlap, extreme start index, PCM exceeding its group, partial group and partial footer | Python and patched CLI reject; WAV-only and combined DNG/WAV create no outputs for these pre-existing invalid files. Patched WAV-only also rejects an oversized RIFF declaration before creating an output. |

Use the same offline crate cache as above and a scratch copy of the
unchanged Dec 18 converter directory and license, without its `target`
directory. For the commands below choose `$SRC` outside the repository so
`git apply` cannot silently skip paths relative to an enclosing checkout.

```sh
git -C "$SRC" apply --check --verbose "$PWD/patches/zrv-a75fcf9-pcm-timeline.patch"
git -C "$SRC" apply --verbose "$PWD/patches/zrv-a75fcf9-pcm-timeline.patch"
cargo test --manifest-path "$SRC/zrv_converter/Cargo.toml" --locked --offline --lib
cargo build --manifest-path "$SRC/zrv_converter/Cargo.toml" --locked --offline --release --bin zrv-converter
XIOI_ZRV_STREAMING_CONVERTER="$ORIGINAL_STREAMING_CLI" \
XIOI_ZRV_STREAMING_PCM_FIXED_CONVERTER="$SRC/zrv_converter/target/release/zrv-converter" \
  work/.venv/bin/python -B -m unittest discover -s tests -p test_zrv_export_manifest.py
```

**Limit and next discriminator.** This is `static` source inspection and
host replay, not an EG master experiment (no per-build graph record).
It narrows converter-side error for the
[independent RAW clock question](nikon-documented-behavior.md#nikon-geometry),
not physical A/V sync, drift or exposure identity. It neither edits the
source clip nor makes file output transactional if input/output I/O fails
during export. An already-collected ZRV/RST with independent exposure
and audio cues would distinguish the format timeline from the real capture
clocks.
