# Z6ModKit

[![Repository checks](https://github.com/Findefor/Z6ModKit/actions/workflows/checks.yml/badge.svg)](https://github.com/Findefor/Z6ModKit/actions/workflows/checks.yml)
[MIT license](LICENSE) · [Third-party notices](#license)

Offline research into the **Nikon Z6 II, firmware C1.62 and C1.70**.
This project runs selected parts of Nikon's original code on a computer
and checks what they read, change and pass to the next task. You can
inspect the traces and run the public tests without a camera.

**This is not installable firmware.** We have not demonstrated internal
10-bit N-Log recording on a camera or a validated recovery procedure.

По-русски: это офлайн-исследование Nikon Z6 II. Код Nikon задаёт адреса
плоскостей Y/C и собирает MOV. AVC из этих пикселей создаёт модель. Запись
10-битного N-Log на карту не подтверждена. Готовой прошивки здесь нет.

Now in the offline model: [one active MIPU and the actual W1
pair](docs/experiments/nikon-handoff.md) feed the diagnostic encoder.
[Software ten-bit transport](docs/experiments/nikon-word-route.md)
uses the modeled IIP. N-Log color retention, buffer selection and
low-bit extensions are model interventions, not a camera modification.
See [status and limits](docs/STATUS.md).

## From AVC output to the movie writer

On **C1.62 and C1.70**, the original movie writer now saves **A then B
in one continuous MOV**. The first 60 pictures show A. Picture 61 changes
to B and the last 59 repeat it. An independent decoder checks every active
pixel in all 120 pictures. No host muxer creates the movie. **This test
opens the lower session separately.** Starting earlier, at the
[upper recording request](docs/experiments/avc-stop-pending.md#avc-w8-upper-start),
does not yet produce a movie.

- **Nikon:** selects a Full HD preset, publishes two input surfaces,
  allocates card slots, programs MIPU, live IIP rows and the encoder, services their
  interrupts, sends two groups of 60 results via `0x420C0003`, builds the
  sample tables and finalizes the MOV.
- **Model:** MIPU crops the modeled RAW input and writes both planes
  that IIP reads. IIP writes the video planes. The
  qemu-expeed H.264 core reads two different Y/C buffers
  and encodes two 8-bit I_PCM IDRs. The 118 P-skip pictures are repeats,
  not new pixel reads. The replay adds command synchronization:
  the unmodified model stalls before the first read.
- **Test inputs:** two marked scenes, frontend settings, neutral color setup, modeled memory, task scheduling
  and a file service backed by real local I/O. The test sets a duration
  before OPEN; the old zero value drops group two. The original 15-sample
  pre-encoded test remains a separate regression, not the new input.
- **Why read the file back:** without the backend, OPEN still returns −1.
  With the file but without the switch to a new segment, STOP reports
  success even though the header overwrote video bytes.
- **What the JPEGs are:** four preview and thumbnail images packed in
  Nikon `NCDT` metadata for the movie's `udta` section. They are not video
  samples. The scaling and chroma fixes are for the offline image model.

[F12: two waits and a late reply](docs/experiments/avc-stop-pending.md#avc-w8-port) ·
[F12 capture graph to the AVC writer](docs/experiments/avc-stop-pending.md#avc-w8-frame30) ·
[From RAW to W8 assignment](docs/experiments/avc-stop-pending.md#avc-w8-companion) ·
[Capture source and RAW lists](docs/experiments/avc-stop-pending.md#avc-w8-raw) ·
[First capture graph](docs/experiments/avc-stop-pending.md#avc-w8-admission) ·
[W8 lifetime and repeat START](docs/experiments/avc-stop-pending.md#avc-w8-lifetime) ·
[W8 refill](docs/experiments/avc-stop-pending.md#avc-w8-refill) ·
[MIPU → live IIP → AVC → MOV](docs/experiments/avc-stop-pending.md#avc-w8-source) ·
[Earlier supplied IIP input](docs/experiments/avc-stop-pending.md#avc-producer) ·
[Two GOPs with supplied planes](docs/experiments/avc-stop-pending.md#avc-next-idr) ·
[Continuous trace](docs/experiments/avc-next-idr-trace.json) ·
[Single GOP](docs/experiments/avc-stop-pending.md#avc-pixel-movie) ·
[Fixture MOV and controls](docs/experiments/avc-stop-pending.md#movie-file-backend) ·
[AVC delivery](docs/experiments/avc-stop-pending.md#avc-output-lane0) ·
[JPEG metadata](docs/experiments/avc-stop-pending.md#movie-jpeg-consumer) ·
[Pixel traces](docs/experiments/avc-pixel-trace.json)

## Project guide

- [Detailed research report](docs/RESEARCH.md): methods, addresses, findings,
  limitations, and open questions.
- [Nikon behavior model](docs/nikon/README.md): documented controls, matrices and offline comparisons.
- [Research status](docs/STATUS.md): current question and latest verified checks.
- [Contributing](CONTRIBUTING.md): how to reproduce results and submit evidence.
- [Board-photo comparison](docs/BOARD_MAP.md): package scale, inspection targets,
  and firmware-to-pin constraints; no physical charger identification yet.
- [Recorded results](work/analysis): JSON reports and source-image hashes.

## Quick start

Start with the [current findings and limits](docs/STATUS.md).
You can inspect all published reports and join
[Discussions](https://github.com/Findefor/Z6ModKit/discussions) without a camera
or firmware files.

To download the project and check its public files, you need Git and Python
3.9 or 3.12. On macOS or Linux:

```sh
git clone https://github.com/Findefor/Z6ModKit.git
cd Z6ModKit
python3 scripts/check_repository.py
```

[GitHub Actions](.github/workflows/checks.yml) runs the full public suite
on Ubuntu with Python 3.12 for every pull request. Updates to the same PR
cancel older runs. Pushing a branch or merging a PR does not start a second
run. Direct pushes to the default branch are covered by the daily run.

- Native sources, shell scripts, Dockerfiles and changes to recognized
  OS or native-library calls in Python also select macOS 15 with Python 3.12.
  Use the manual run for platform-sensitive changes outside those filters.
- Changes to dependency manifests or local actions, the daily run at
  01:17 UTC and manual runs select all three environments, including
  Ubuntu with Python 3.9. Workflow-only PRs run the Ubuntu 3.12 suite.

To run the same public commands locally:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
.venv/bin/python scripts/check_repository.py --with-dependencies
.venv/bin/python scripts/research_graph.py validate
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python scripts/fw_inspect.py --help
.venv/bin/python scripts/analyze_ptp.py --help
```

These checks need no firmware and do not connect to a camera. Tests that
need the optional [RST analyzer](docs/experiments/frontend-owner.md#read-an-external-rst-capture-on-the-host),
[ZRV converters](docs/experiments/zrv-export-manifest.md) or
[FFmpeg tools](docs/experiments/imu-sidecar.md) report skips if absent.
A green CI run does **not** mean that Nikon firmware was run. To reproduce the
firmware experiments, continue with [Reproduce the offline experiments](#reproduce-the-offline-experiments).
For corrections, use [Issues](https://github.com/Findefor/Z6ModKit/issues/new/choose).

## What the evidence currently shows

| Area | Finding and verification boundary |
| --- | --- |
| 4K 24/25/30p bitrate | Matching master/slave tables contain stock maximum/average values of 144/120 Mbps. A 156/140 Mbps candidate was examined in the firmware model; physical encoding, recording reliability, and image quality remain untested. |
| H.264 level selection | At a maximum bitrate of 160 Mbps or above, the examined code selects a parameter corresponding to Level 6.1. Copying the Z30's 200/168 Mbps settings is therefore not a validated Z6 II modification. |
| AVC format path | Master/slave constructor fragments retain a profile-like value 100 independently of bitrate. Register packing and three active special-FHD SPS templates were examined; those templates describe High-profile 8-bit 4:2:0. General encoder input format, ISP routing and hardware 10-bit capability remain unresolved. |
| AVC frame input | The master module passes two addresses per frame entry to the encoder driver. The observed 4K slot spacing is 12,441,600 bytes. Sample packing and the N-Log transfer remain open. [Trace and reproduction](docs/RESEARCH.md#frame-descriptors-at-the-avc-driver-input) |
| 4K frame producer, C1.62 and C1.70 | Both masters construct the same two-plane layouts in the tested cases. The pooled 3840 × 2160 route reserves 13,028,352 bytes per frame. This excludes ordinary uncompressed full-frame 10-bit 4:2:0 in that allocation. Image-processing job 0x10 binds the destination planes before AVC submission. [Addresses, controls and limits](docs/RESEARCH.md#who-supplies-the-4k-frame-planes) |
| HDMI 10-bit N-Log and 4K card recording | A shared job in both masters describes 5760 bytes per Y/C line for HDMI 10-bit and 3984 for the card. The card buffer is already too narrow for linear 10-bit luma before AVC submission. [Formats, plane addresses and branch points](docs/RESEARCH.md#where-hdmi-and-card-recording-diverge-in-4k) |
| Precision on the card branches | In both versions, IIP nodes `10` and `11` post a field of 4 before card output `15`. The corresponding HDMI node posts 0. At fixed 10-bit depth, switching between ordinary video, N-Log and HLG leaves the tested job's 3272-byte settings region identical. [Controls, hardware submission and curve evidence](docs/RESEARCH.md#precision-controls-before-card-output-15) |
| Profile controls and the N-Log transfer | The MIPU driver receives a profile-derived setting and programs the same Y/C addresses that the common IIP job reads. The N-Log scalar reaches PPC registers. At fixed depth the HDMI frame packet is identical with N-Log on or off, while local display tables differ. The pixel transfer itself remains open. [Two-build trace and evidence](docs/RESEARCH.md#profile-controls-on-the-shared-surface) |
| Card movie samples and N-Log | Two published Z6 II MOV samples identify as AVC High, 8-bit 4:2:0. A separate test compares 48 exact N-Log table representations against both C1.70 EG modules. [Results and research priorities](docs/RESEARCH.md#card-movie-baseline-and-n-log-research-priorities) |
| Service exit, `F002` | An outer success response can coexist with a failed lower-level transition. The response alone does not establish recovery. |
| Configuration read, `F02D` | The analyzed path transfers a copy with two bytes masked and has nested error paths. Its output is not a complete recovery image. |
| EX service receiver | Entry refreshes differing eligible configuration regions from flash into working RAM and invokes callbacks. The examined exit handler formats an acknowledgment without performing that refresh. A pending master callback can reject another transition until a reply arrives. |
| Region1 peripheral callback | A transition of field `+0x117` into or out of value `5` programs I²C1 address `0x6B`. Register layout and a distinguishing fault-bit test strongly favor the TI BQ25882 charger. TI documents reset on genuine POR; physical part identity and board-level loss of both BAT/VBUS supplies remain unverified. |
| Region3 peripheral path | Static tracing identifies SPI2 commands `04/0F/10/1C/1D/1E` and software reinitialization. A top-display interpretation is an inference, not an established device identification. |
| Region6 timing path | Isolated execution of the original event worker confirms immediate or deferred settings application and a write to TIM2's auto-reload register. Static tracing finds timer reinitialization. Complete boot and physical recovery remain untested. |

The scripts execute **narrow paths of original ARM/Thumb code in Unicorn**, with
explicit replacements for selected dependencies. They do not emulate an entire
camera, its sensors, external chips, power domains, or USB transport. Stubbed
callbacks and synthetic inputs are identified in the reports. No camera I/O is
performed by the published scripts.

The original C1.70 checks cover 264 bitrate checks, 16 service-exit checks,
18 configuration-access/serialization checks, 14 EX service checks, and
20 EX peripheral checks (9 region1, 8 charger fault-predicate, 3 region6). These counts describe the
included cases, not hardware validation or exhaustive coverage. Region3's
peripheral findings are static analysis.

The video-path pass adds 12 configuration cases, 10 register-packing cases,
30 derived-state callback cases, and 4 SPS-selector cases (three parsed
templates and one invalid index). See the
[scope and findings](docs/RESEARCH.md#avc-configuration-sps-templates-and-derived-video-state).

**Service entry is not established to be free of hardware side effects.**
Neither successful replies nor the absence of flash writes in selected paths
proves that a complete session is harmless. Recovery after a broken transfer,
loss of power, or battery removal has not been established on a physical board.

## Reproduce the offline experiments

The recorded research environment is macOS arm64, Python 3.9, and the pinned
packages in [`requirements.txt`](requirements.txt). CI separately checks public
files and library execution on Linux with Python 3.9/3.12 and macOS with Python
3.12; it does not rerun the firmware experiments. Run commands from the
repository root (skip installation if you completed the quick start):

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

You must supply your own lawfully obtained firmware. Firmware packages,
extracted modules, key tables, device dumps, live USB/PTP clients, and private
research notes are not distributed in this repository.

### Replay the movie path

Use legally obtained, unmodified **EG master** modules from the Nikon
Z6 II update packages. [Package and module SHA-256 values](work/analysis/version_comparison.json)
and the [input notes](docs/experiments/mipu-avc-frame-identity.md#inputs-and-method)
identify the exact builds. The runners reject other masters. Runtime code
addresses use load base `0x10020000`. Set the paths to your local copies:

```sh
py=.venv/bin/python
master162=/path/to/eg1850_mas_0162a.bin
master170=/path/to/eg1850_mas_01700.bin
"$py" scripts/check_movie_file.py C1.62 "$master162" --check-trace --output work/C1.62.MOV
"$py" scripts/check_movie_file.py C1.70 "$master170" --check-trace --output work/C1.70.MOV
"$py" scripts/check_avc_output.py C1.62 "$master162" --check-trace
"$py" scripts/check_avc_output.py C1.70 "$master170" --check-trace
"$py" scripts/replay_mipu_surface.py --source-162 "$master162" --master-170 "$master170"
```

The MOV replay uses `ffprobe` and `ffmpeg` on PATH for readback only.
Without `--output` the MOV stays in a temporary directory.
The earlier AVC replay uses `ffmpeg` to decode its generated test stream.
It does not need a recording or a QEMU checkout. Use `--trace` instead of
`--check-trace` to inspect one build. The [STOP card](docs/experiments/avc-stop-pending.md#avc-output-lane0)
also covers the empty queue, invalid results, budget limits and buffer
release. Examples there use `work/.venv` and sometimes a local C1.62
package; the two extracted masters above avoid the optional package loader.

For the [**pixel-to-MOV replay**](docs/experiments/avc-stop-pending.md#avc-pixel-movie)
also provide a local copy of [expeed6_h264.c at 663416a2](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_h264.c)
and a GNU C11-compatible `cc` (Clang or GCC). The runner verifies the full
source hash before compiling a temporary shared library. It does not fetch files.

```sh
model=/path/to/expeed6_h264.c
"$py" scripts/check_avc_pixels.py C1.62 "$master162" --model "$model" --two-gops --check-trace --output work/avc-next-idr
"$py" scripts/check_avc_pixels.py C1.70 "$master170" --model "$model" --two-gops --check-trace --output work/avc-next-idr

# Earlier single-GOP files and pinned-device startup controls:
"$py" scripts/check_avc_pixels.py C1.62 "$master162" --model "$model" --check-trace --output work/pixel-movies
"$py" scripts/check_avc_pixels.py C1.70 "$master170" --model "$model" --check-trace --output work/pixel-movies
```

The two-GOP commands keep `C1.62-AB.MOV` and `C1.70-AB.MOV`. They also
check a valid A→A file against the A→B expectation and reproduce the
zero-duration discard. Neither control is exported as a successful A→B movie.

For the [live IIP producer replay](docs/experiments/avc-stop-pending.md#avc-producer)
put `expeed6_h264.c` alongside the IIP/JPEG sources below in
`work/vendor/frontend-model-663416a2/`. The checker verifies actual row
transfers and rejects stale bytes even when the guest accepts the slot.

```sh
"$py" scripts/check_avc_producer.py C1.62 "$master162" --check-trace --output work/avc-upstream-producer
"$py" scripts/check_avc_producer.py C1.70 "$master170" --check-trace --output work/avc-upstream-producer
```

For the [upstream W8 replay](docs/experiments/avc-stop-pending.md#avc-w8-source)
also supply the pinned FE, sensor and MIPU sources listed there. The
model generates two different images without host-supplied W8 pixels.
This tests two generations, not sustained MIPU queue turnover.

```sh
"$py" scripts/check_avc_w8.py C1.62 "$master162" --check-trace --output work/avc-w8-source
"$py" scripts/check_avc_w8.py C1.70 "$master170" --check-trace --output work/avc-w8-source
```

The [refill replay](docs/experiments/avc-stop-pending.md#avc-w8-refill)
uses the same private inputs. The pinned stream never requests a new
bank. Two conditional models give identical movies and 29 refills each,
but cannot determine the actual device trigger. Empty queues do not
mean the frame objects were freed. Output names include `-conditional`.

```sh
"$py" scripts/check_w8_refill.py C1.62 "$master162" --check-trace --output work/avc-w8-refill
"$py" scripts/check_w8_refill.py C1.70 "$master170" --check-trace --output work/avc-w8-refill
```

The [lifetime replay](docs/experiments/avc-stop-pending.md#avc-w8-lifetime)
checks the same files and follows the capture tasks through movie STOP.
The first graph waits for another lane; the remaining 119 packets queue.
A second START reaches a missing settings byte before OPEN. Neither
result establishes a memory leak or a fixed pool limit on the camera.

```sh
"$py" scripts/check_w8_lifetime.py C1.62 "$master162" --check-trace
"$py" scripts/check_w8_lifetime.py C1.70 "$master170" --check-trace
```

The [first-graph replay](docs/experiments/avc-stop-pending.md#avc-w8-admission)
starts earlier. The original factory admits a frame. The bench schedules
the move to ready and supplies work. Nikon then selects that frame and
wakes both waiting tasks.
Without published metadata the graph returns **without processing the
image**. With a separate metadata window the worker sees one RAW entry
where it checks for four. Neither case assigns W8 or creates a new MOV.
A separate test identifies the publisher of `1B0C`, not a second recording.

The [source replay](docs/experiments/avc-stop-pending.md#avc-w8-raw)
removes those work and metadata inputs. A second factory call makes
the first frame ready. The original capture callback selects it even
with the supplier queue empty. Nikon publishes both metadata records
and checks a shared RAW list. Seven entries refer to just four buffers.
After alignment the original test stops at a **different** pool with
no entries published to its subscriber. Keep that test as a control.

The [next replay](docs/experiments/avc-stop-pending.md#avc-w8-companion)
includes the omitted pool constructor and runs Nikon's resource selector.
The request builder now copies all four entries. Nikon assigns W8 to frames
12–18. Four companion descriptors recur while older frames still hold
them. Keep this replay as the silent-device control: the first assigned
graph sends a command and waits.

The [IPCU replay](docs/experiments/avc-stop-pending.md#avc-w8-port)
adds the pinned model's signals. Nikon waits twice: once for the mailbox
acknowledgement and again for a reply. A late reply to frame 12 can
satisfy frame 13's second wait. The model does **not** execute the job.
Another wait expires and Nikon clears frame 12's companion, W8 and card
references without reading those pixels. The MOV above starts later,
in a separate guest.
The [recording-field replay](docs/experiments/avc-stop-pending.md#avc-w8-frame30)
continues the live graph through a decoded IDR and five repeats. It uses
a separately opened lower session. Upper START fails and posts STOP;
the six container calls do not produce a saved movie.

The [upper START replay](docs/experiments/avc-stop-pending.md#avc-w8-upper-start)
removes that separate OPEN. Nikon delivers the previously missing setting
but still rejects START. Two distinct images reach the six submit calls;
the inactive encoder accepts none. Six notifications do not mean six
encoded pictures.

The [media replay](docs/experiments/avc-stop-pending.md#avc-w8-media-admission)
follows the slot request to the driver. Reporting a card without an
actual PCI device changes the START error; it does not open a file.
The controls distinguish a missing card, a driver waiting to run and a
driver reply the storage task has not read yet.

For the port, lane, recording-field, upper START and media replays also place
[expeed6_dsp.c at 663416a2](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_dsp.c)
in `work/vendor/frontend-model-663416a2/`. The runner checks its hash
and compiles the IPCU functions in a temporary directory.

```sh
"$py" scripts/check_w8_admission.py C1.62 "$master162" --check-trace
"$py" scripts/check_w8_admission.py C1.70 "$master170" --check-trace
"$py" scripts/check_w8_raw.py C1.62 "$master162" --check-trace
"$py" scripts/check_w8_raw.py C1.70 "$master170" --check-trace
"$py" scripts/check_w8_raw.py C1.62 "$master162" --companion --check-trace
"$py" scripts/check_w8_raw.py C1.70 "$master170" --companion --check-trace
"$py" scripts/check_w8_port.py C1.62 "$master162" --check-trace
"$py" scripts/check_w8_port.py C1.70 "$master170" --check-trace
"$py" scripts/check_w8_lane.py C1.70 "$master170" --check-trace
"$py" scripts/check_w8_lane.py C1.62 "$master162" --check-trace
"$py" scripts/check_w8_frame.py C1.70 "$master170" --check-trace
"$py" scripts/check_w8_frame.py C1.62 "$master162" --check-trace
"$py" scripts/check_w8_upper.py C1.70 "$master170" --check-trace
"$py" scripts/check_w8_upper.py C1.62 "$master162" --check-trace
"$py" scripts/check_w8_media.py C1.70 "$master170" --check-trace
"$py" scripts/check_w8_media.py C1.62 "$master162" --check-trace
```

For the **separate preview replay**, supply the pinned
[qemu-expeed source files and JPEG dependencies](docs/experiments/avc-stop-pending.md#movie-iip-deadline).
The runner checks the model source hashes and patches temporary copies only.
Then run:

```sh
"$py" scripts/check_movie_jpeg_consumer.py C1.62 "$master162" --check-trace
"$py" scripts/check_movie_jpeg_consumer.py C1.70 "$master170" --check-trace
```

Other local inputs and origins are recorded in the
[source inventory](work/vendor/sources.json) and individual experiment
cards. No firmware, camera files or private keys are required for CI.

### Other C1.70 experiments

For the main C1.70 experiments, place the original extracted modules at:

```text
work/analysis/Z6_2_0170/eg1850_mas_01700.bin
work/analysis/Z6_2_0170/eg1850_sla_01700.bin
work/analysis/Z6_2_0170/ex1850_012000.bi.bin
```

Compare their SHA-256 hashes with [`modules.json`](work/analysis/modules.json).
The master/EX inspectors reject unexpected images. Addresses in the reports
refer to these exact modules and their stated load addresses; do not carry
them over to another model or firmware version without re-establishing them.

```sh
.venv/bin/python scripts/analyze_bitrate.py
.venv/bin/python scripts/analyze_video_path.py
.venv/bin/python scripts/analyze_frame_input.py
.venv/bin/python scripts/analyze_frame_producer.py
.venv/bin/python scripts/compare_hdmi_card.py
.venv/bin/python scripts/trace_card_branches.py
.venv/bin/python scripts/trace_card_format.py
.venv/bin/python scripts/trace_nlog_control.py
.venv/bin/python scripts/trace_profile_readers.py
.venv/bin/python scripts/trace_scalar_readers.py
.venv/bin/python scripts/trace_mipu_surface.py
.venv/bin/python scripts/trace_display_curves.py
.venv/bin/python scripts/check_nlog_tables.py
.venv/bin/python scripts/analyze_service_recovery.py
.venv/bin/python scripts/analyze_config_read.py
.venv/bin/python scripts/analyze_ex_service.py
.venv/bin/python scripts/analyze_ex_peripherals.py
.venv/bin/python scripts/analyze_ptp.py
```

The frame-producer, card-branch, terminal-format and N-Log comparisons print their results to stdout.
For the other experiments inspect the resulting JSON files under `work/analysis`,
including their scope, stub lists, inputs, and assertions. The checks run on
local images and modeled inputs. The protocol analysis can run without the
optional private device snapshot.

### Optional extraction and version comparison

[`scripts/recover_and_extract.py`](scripts/recover_and_extract.py) expects
`work/inputs/Z6_2_0170.bin` and `work/inputs/Z_30_0120.bin`. It also requires
`extract_key.py` and `decrypt_firmware.py` from the pinned
[WonderLantern key-tool revision](https://github.com/WonderLantern/nikon-fw-key-tool/tree/33426e892afd329a3b366b73776bcf53b9ac4ee8),
placed in `work/vendor/key/`. Source paths and hashes are recorded in
[`work/vendor/sources.json`](work/vendor/sources.json).

```sh
.venv/bin/python scripts/recover_and_extract.py
```

This helper validates input package/module CRCs and table fingerprints, writes
local extracted modules and a private `work/analysis/key.json`, and regenerates
the public module manifest. It does not write a modified firmware image.

[`scripts/compare_versions.py`](scripts/compare_versions.py) additionally needs
that local key file and the following locally obtained version library:

```text
Библиотека старых прошивок/F-Z6II-V102W.exe
Библиотека старых прошивок/F-Z6II-V110W.exe
Библиотека старых прошивок/F-Z6II-V160W.exe
Библиотека старых прошивок/Z6_2_0162.bin
work/inputs/Z6_2_0170.bin
```

```sh
.venv/bin/python scripts/compare_versions.py
```

The comparison reads EXE archives as data through `tar`; it does not execute
them. Archive support depends on the local `tar` implementation. Firmware,
keys, and extracted binaries remain local and are excluded from version control.

## Research directions and contributions

The goals extend beyond recording bit depth. Planned work includes:

- **Color and custom looks:** investigate Picture Control formats, tone curves,
  and color-processing stages to understand how more flexible user-created
  looks could be applied in the camera.
- **User-supplied LUTs:** investigate whether custom 3D LUTs, including looks
  supplied as `.cube` files, could be loaded and applied in the camera. Establish
  the format, processing, and hardware limits; do not equate Picture Controls
  with arbitrary 3D LUT support.
- **Internal video:** continue studying bitrate, recording bit depth, and
  internal N-Log as separate capabilities.

The [host color tests](docs/experiments/host-tone-fit.md) and
[modeled tone-bank experiment](docs/experiments/mipu-tone-bank-pixels.md)
do not provide in-camera LUT loading or expanded camera controls.

Useful next work includes confirming the BQ25882 inference at I²C `0x6B`
from Z6 II board markings, documenting reset and power-domain wiring from
attributable repair/parts sources, checking callback
dependencies beyond the isolated paths, and tracing the ISP-to-internal-encoder
path for bit depth and N-Log handling. The current evidence does not establish
whether internal 10-bit N-Log is technically achievable.

Submit a [research finding](https://github.com/Findefor/Z6ModKit/issues/new?template=research-finding.yml)
or a [correction / reproducibility issue](https://github.com/Findefor/Z6ModKit/issues/new?template=correction.yml)
with the exact image hash, address basis, evidence type, and verification
boundaries. Use [Discussions](https://github.com/Findefor/Z6ModKit/discussions)
for conceptual questions, related projects, and collaboration.
See [CONTRIBUTING.md](CONTRIBUTING.md) before sharing files or traces.

## Sources

- [Nikon Z6 II downloads and manuals](https://downloadcenter.nikonimglib.com/en/products/556/Z_6II.html).
- [WonderLantern key tool, pinned revision](https://github.com/WonderLantern/nikon-fw-key-tool/tree/33426e892afd329a3b366b73776bcf53b9ac4ee8).
- [WonderLantern Z30, pinned revision](https://github.com/WonderLantern/wonder-lantern-z30/tree/b602735fbcdc47eec6300f0422b30a68110fc237).
- [NikonUnlock PR #1](https://github.com/summershrimp/NikonUnlock/pull/1): an external report of a normal service cycle does not test interrupted-session recovery.
- [Z6 II QEMU research, pinned revision](https://github.com/Fly-beep-256/z62_qemu/tree/1a79b9dbdc7bef89f942baf0335b80cb6ba47e71).
- [ST RM0402](https://www.st.com/resource/en/reference_manual/rm0402-stm32f412-advanced-armbased-32bit-mcus-stmicroelectronics.pdf): MCU reset behavior does not establish reset behavior of unidentified external Nikon peripherals.
- [TI BQ25882](https://www.ti.com/lit/ds/symlink/bq25882.pdf) and [BQ25883](https://www.ti.com/lit/ds/symlink/bq25883.pdf): register fingerprint, distinguishing fault bit, and conditions for charger POR; see the detailed report for the inference boundary.

See the [detailed report](docs/RESEARCH.md) for source-specific reasoning and
remaining gaps. This is independent research and is not affiliated with Nikon.

## License

The [H.264 host shim](scripts/avc_pixel_probe.c),
[IPCU host shim](scripts/w8_ipcu_probe.c) and the two
[IIP/JPEG model patches](docs/experiments/avc-stop-pending.md#movie-iip-deadline)
are based on Arne Baeyens’ qemu-expeed and retain
[GPL-2.0-or-later](patches/COPYING). The [ZRV PCM patch](patches/zrv-v043-pcm-timeline.patch)
retains its upstream MIT notice. These are host changes, not firmware updates.

Original Z6ModKit code, documentation, and analysis reports in this repository are
available under the [MIT License](LICENSE). You may use, modify, and redistribute
them, including commercially, while preserving the copyright and license notice.
They are provided without warranty.

The license does not grant rights to Nikon firmware, third-party photographs,
or other third-party materials referenced by the research. Those materials
remain subject to their respective terms; links and hashes are provided for
attribution and reproducibility.
