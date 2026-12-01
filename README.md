# Z6ModKit

[![Repository checks](https://github.com/Findefor/Z6ModKit/actions/workflows/checks.yml/badge.svg)](https://github.com/Findefor/Z6ModKit/actions/workflows/checks.yml)
[MIT license](LICENSE)

Offline research into Nikon Z6 II C1.70 firmware, internal video parameters,
the service protocol, and the limits of service-session recovery.

**Internal 10-bit N-Log recording has not been demonstrated. This repository
does not contain an installable patch or a validated recovery procedure.**
It publishes analysis scripts, reproducible experiments, and their results so
other researchers can inspect the evidence and extend or correct it.

По-русски: это открытое офлайн-исследование Nikon Z6 II. Возможность записи
N-Log 10 бит на карту пока не доказана; готовой модификации здесь нет.

- [Detailed research report](docs/RESEARCH.md): methods, addresses, findings,
  limitations, and open questions.
- [Research status](docs/STATUS.md): current question and latest verified checks.
- [Contributing](CONTRIBUTING.md): how to reproduce results and submit evidence.
- [Board-photo comparison](docs/BOARD_MAP.md): package scale, inspection targets,
  and firmware-to-pin constraints; no physical charger identification yet.
- [Recorded results](work/analysis): JSON reports and source-image hashes.

## Quick start

To read the findings, start with the [research report](docs/RESEARCH.md).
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

To install the pinned analysis libraries and check that they work:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scripts/check_repository.py --with-dependencies
```

These checks need no firmware and do not connect to a camera. To reproduce the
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

The current recorded coverage is 264 bitrate checks, 16 service-exit checks,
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

These are research plans. Expanded color controls and custom 3D LUT loading
have not been implemented or validated by this project.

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

Original code, documentation, and analysis reports in this repository are
available under the [MIT License](LICENSE). You may use, modify, and redistribute
them, including commercially, while preserving the copyright and license notice.
They are provided without warranty.

The license does not grant rights to Nikon firmware, third-party photographs,
or other third-party materials referenced by the research. Those materials
remain subject to their respective terms; links and hashes are provided for
attribution and reproducibility.
